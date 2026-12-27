# SPDX-License-Identifier: GPL-3.0-or-later
"""The BIM engine behind the model (core/bim_link.py): walls drawn, undone,
moved, saved and opened again, and the levels that carry them. Against the
real engine; skipped where it is not installed."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtGui import QVector3D

from core import bim_engine, bim_link, bim_types, bim_walls, levels
from core.group import copy_group
from core.history import (DeleteGroupCommand, History, InsertGroupCommand,
                          MoveGroupCommand, RenameMaterialCommand,
                          ReshareInstanceCommand, RotateGroupCommand,
                          SetPluginDataCommand)
from core.scene import Scene
from formats import igz

# The suite's own LOCALAPPDATA is an empty folder.
os.environ.setdefault(bim_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
pytestmark = pytest.mark.skipif(bim_engine.find_engine() is None,
                                reason="the BIM engine is not installed")


def _levels(top: float, *more, house: float = 0.2, ground: float = 0.0):
    return SetPluginDataCommand(levels.KEY, levels.payload(
        [{"id": "g", "name": "Ground", "z": ground},
         {"id": "h", "name": "House", "z": house},
         {"id": "s", "name": "Slab", "z": top}, *more]))


def _kill(scene):
    scene.bim._engine._process.kill()
    scene.bim._engine._process.wait()


@pytest.fixture
def model():
    """A scene with three levels and a 5 m wall on the second."""
    scene = Scene()
    history = History(scene)
    history.notices = []
    history.on_notice = history.notices.append
    history.execute(_levels(3.05))
    assert history.execute(bim_walls.add_wall((0, 0), (5, 0), 0.2))
    yield scene, history
    bim_link.close(scene)


def _box(group):
    pts = [v.position for v in group.mesh.vertices]
    return tuple(round(f(getattr(p, k)() for p in pts), 3)
                 for f in (min, max) for k in "xyz")


def _walls(scene):
    """The engine's walls: their ends."""
    link = scene.bim
    if link is None:
        return []
    link.ready()
    out = []
    for n, row in link.project["elements"].items():
        if row["category"] == "wall":
            a, b = bim_walls.axis_of(link, link.id_of(int(n)))
            out.append([round(v, 4) for v in (*a.tolist(), *b.tolist())])
    return sorted(out)


def _heights(scene):
    return [round(lv["z"], 4) for lv in scene.bim.levels()]


def _brick(thickness):
    return [{"material": "Brick", "color": (0.7, 0.3, 0.2),
             "thickness": thickness, "function": "Structure"}]


def _add_wall(link, y):
    """A wall told straight to the engine, inside a command."""
    return link.run("wall_create", level=link.levels()[0]["id"],
                    type=bim_types.next_type(link, "wall"),
                    start=[0.0, float(y)], end=[5.0, float(y)], height=3.0)


def test_a_wall_goes_from_its_level_to_the_next_in_layers(model):
    scene, history = model
    wall, = scene.groups
    assert _box(wall) == (0, -0.075, 0.2, 5, 0.075, 3.05)
    kind = bim_types.of(scene.bim, _id(wall))
    assert [lay["material"] for lay in kind["layers"]] == [
        "Plaster", "Masonry", "Plaster"]
    assert {f.attrs["mat"] for f in wall.mesh.faces} == {"Plaster"}
    history.undo()
    assert scene.groups == [] and not _walls(scene)
    history.redo()
    assert scene.groups == [wall] and _walls(scene) == [[0, 0, 5, 0]]


def test_the_top_level_and_a_near_level_do_not_flatten_a_wall(model):
    scene, history = model
    # The pavement at 0.20 is no ceiling for a wall on the ground.
    history.execute(bim_walls.add_wall((0, 5), (5, 5), 0.0))
    assert _box(scene.groups[-1])[2::3] == (0, 3.05)
    # Over the last level there is nothing to go up to.
    history.execute(bim_walls.add_wall((0, 9), (5, 9), 3.05))
    assert _box(scene.groups[-1])[2::3] == (3.05, 6.05)


def test_a_level_raised_takes_the_walls_with_it_in_one_undo(model):
    scene, history = model
    history.execute(_levels(3.4))
    assert _box(scene.groups[0])[5] == 3.4
    history.undo()
    assert _box(scene.groups[0])[5] == 3.05
    assert _heights(scene) == [0, 0.2, 3.05]


def test_moved_turned_copied_and_erased_with_the_common_tools(model):
    scene, history = model
    wall = scene.groups[0]
    history.execute(MoveGroupCommand(wall, QVector3D(0, -2, 0)))
    assert _walls(scene) == [[0, -2, 5, -2]]
    history.execute(RotateGroupCommand(
        wall, QVector3D(0, -2, 0), QVector3D(0, 0, 1), 90))
    assert _walls(scene) == [pytest.approx([0, -2, 0, 3], abs=1e-4)]
    history.undo()
    history.execute(InsertGroupCommand(copy_group(wall, QVector3D(0, 6, 0))))
    assert _walls(scene) == [[0, -2, 5, -2], [0, 4, 5, 4]]
    assert len({bim_link.element_id(g) for g in scene.groups}) == 2
    history.execute(DeleteGroupCommand(wall))
    assert _walls(scene) == [[0, 4, 5, 4]]
    history.undo()
    history.undo()
    history.undo()
    assert _walls(scene) == [[0, 0, 5, 0]]
    assert _box(wall) == (0, -0.075, 0.2, 5, 0.075, 3.05)
    assert not history.notices


def test_a_wall_reshaped_by_hand_becomes_a_plain_group(model):
    scene, history = model
    from core.history import ReplaceGroupMeshCommand
    from core.mesh import Mesh
    other = Mesh()
    other.add_face([QVector3D(0, 0, 0), QVector3D(1, 0, 0),
                    QVector3D(1, 1, 0)])
    wall = scene.groups[0]
    history.execute(ReplaceGroupMeshCommand(wall, other))
    assert bim_link.element_id(wall) is None and not _walls(scene)
    assert history.notices
    history.undo()
    assert bim_link.element_id(wall) and _walls(scene) == [[0, 0, 5, 0]]


@pytest.mark.parametrize("fmt", ("auto", "json"))
def test_saved_and_opened_again(model, tmp_path, fmt):
    scene, history = model
    history.execute(bim_walls.add_wall((5, 0), (5, 4), 0.2))
    igz.save_scene(scene, tmp_path / "house.igz", fmt=fmt)
    other = Scene()
    igz.load_into(other, tmp_path / "house.igz")
    try:
        assert [_box(g) for g in other.groups] == [
            _box(g) for g in scene.groups]
        again = History(other)
        # The engine is asleep until the levels need it.
        assert not other.bim.awake
        again.execute(_levels(3.4))
        assert [_box(g)[5] for g in other.groups] == [3.4, 3.4]
        assert _walls(other) == _walls(scene)
        again.undo()
        assert [_box(g)[5] for g in other.groups] == [3.05, 3.05]
    finally:
        bim_link.close(other)


def test_an_engine_that_stops_comes_back_with_its_undo(model):
    scene, history = model
    history.execute(bim_walls.add_wall((5, 0), (5, 4), 0.2))
    _kill(scene)
    history.undo()
    assert _walls(scene) == [[0, 0, 5, 0]]
    history.undo()
    assert not _walls(scene) and not scene.groups
    history.redo()
    history.redo()
    assert _walls(scene) == [[0, 0, 5, 0], [5, 0, 5, 4]]
    assert {str(bim_link.number(_id(g))) for g in scene.groups} <= set(
        scene.bim.project["elements"])


def test_without_the_engine_the_wall_is_refused_and_says_why(monkeypatch):
    monkeypatch.setenv(bim_engine.ENV, "nowhere")
    scene = Scene()
    history = History(scene)
    assert not history.execute(bim_walls.add_wall((0, 0), (5, 0), 0.0))
    assert "not installed" in history.last_rejected
    assert not scene.groups and not history.undo_stack


def test_the_engines_table_measures_the_wall(model):
    scene, history = model
    made = bim_link.BimCommand(lambda link, _scene: link.run(
        "view_create", kind="schedule", category="wall", name="Q"))
    assert history.execute(made)
    table = scene.bim.ask("schedule", view=made.result["id"])
    assert "2.137" in str(table) or "2.138" in str(table)


# ---- the engine and the model never part -------------------------------------

def test_an_engine_that_dies_halfway_through_a_change_forgets_it(model):
    scene, history = model

    def work(link, _scene):
        _add_wall(link, 8)
        _kill(_scene)
        _add_wall(link, 9)
    assert not history.execute(bim_link.BimCommand(work))
    assert history.execute(bim_walls.add_wall((0, 4), (5, 4), 0.2))
    assert _walls(scene) == [[0, 0, 5, 0], [0, 4, 5, 4]]
    assert len(scene.groups) == 2
    history.undo()
    assert _walls(scene) == [[0, 0, 5, 0]] and len(scene.groups) == 1


def test_without_its_engine_a_document_saves_and_undo_waits(
        model, tmp_path, monkeypatch):
    scene, history = model
    history.execute(bim_walls.add_wall((5, 0), (5, 4), 0.2))
    _kill(scene)
    with monkeypatch.context() as gone:
        gone.setenv(bim_engine.ENV, "nowhere")
        steps = list(history.undo_stack)
        assert not history.undo() and history.undo_stack == steps
        assert "not installed" in history.notices[-1]
        # Moved without the engine: it is told when there is one.
        history.execute(MoveGroupCommand(scene.groups[0],
                                         QVector3D(0, -2, 0)))
        igz.save_scene(scene, tmp_path / "house.igz")
    other = Scene()
    igz.load_into(other, tmp_path / "house.igz")
    try:
        assert History(other).execute(_levels(3.4))
        assert _walls(other) == [[0, -2, 5, -2], [5, 0, 5, 4]]
        assert [_box(g)[5] for g in other.groups] == [3.4, 3.4]
    finally:
        bim_link.close(other)
    history.undo()
    history.undo()
    assert _walls(scene) == [[0, 0, 5, 0]]


def test_a_level_is_itself_whatever_its_name_and_height(model):
    scene, history = model
    # All of them up by three at once: the wall goes with its own.
    history.execute(_levels(6.05, house=3.2, ground=3.0))
    assert _heights(scene) == [3, 3.2, 6.05]
    assert _box(scene.groups[0])[2::3] == (3.2, 6.05)
    history.undo()
    # Its level deleted and another made: it stays where it stands.
    history.execute(SetPluginDataCommand(levels.KEY, levels.payload(
        [{"id": "g", "name": "Ground", "z": 0.0},
         {"id": "n", "name": "New", "z": 1.0},
         {"id": "s", "name": "Slab", "z": 3.05}])))
    assert _box(scene.groups[0])[2::3] == (0.2, 3.05)


def test_what_was_painted_on_a_wall_stays_when_it_is_drawn_again(model):
    scene, history = model
    side = max(scene.groups[0].mesh.faces, key=lambda f: f.area())
    side.attrs.pop("mat")
    side.attrs["color"] = (1.0, 0.0, 0.0)
    history.execute(_levels(3.4))
    red = [f for f in scene.groups[0].mesh.faces
           if f.attrs.get("color") == (1.0, 0.0, 0.0)]
    assert len(red) == 1 and red[0].area() == pytest.approx(5 * 3.2, abs=1e-3)


def test_a_face_erased_makes_the_wall_a_plain_group(model):
    scene, history = model
    wall = scene.groups[0]
    wall.mesh.remove_face(max(wall.mesh.faces, key=lambda f: f.area()))
    history.execute(MoveGroupCommand(wall, QVector3D(1, 0, 0)))
    assert bim_link.element_id(wall) is None and not _walls(scene)
    assert "plain group" in history.notices[-1]


def test_a_material_renamed_is_renamed_in_the_engine(model):
    scene, history = model
    kind = bim_types.of(scene.bim, _id(scene.groups[0]))
    history.execute(bim_types.change_type(scene, kind["id"], kind["name"],
                                          kind["layers"]))
    history.execute(RenameMaterialCommand("Plaster", "Render"))
    history.execute(_levels(3.4))
    assert {f.attrs["mat"] for f in scene.groups[0].mesh.faces} == {"Render"}
    names = {m["name"] for m in scene.bim.project["materials"]}
    assert "Render" in names and "Plaster" not in names


def test_a_wall_pasted_in_another_document_is_a_wall_there(model):
    scene, _history = model
    other = Scene()
    history = History(other)
    pasted = copy_group(scene.groups[0], QVector3D(0, 3, 0))
    try:
        history.execute(InsertGroupCommand(pasted))
        assert _walls(other) == [[0, 3, 5, 3]]
        assert bim_link.element_id(pasted) in other.bim.shown
        assert _walls(scene) == [[0, 0, 5, 0]]
    finally:
        bim_link.close(other)
    # One no open document knows is a plain group, and says so.
    stray = copy_group(scene.groups[0])
    stray.ext = {bim_link.KEY: {"id": "nobody"}}
    history = History(Scene())
    said = []
    history.on_notice = said.append
    history.execute(InsertGroupCommand(stray))
    assert bim_link.element_id(stray) is None and "another" in said[0]


def test_a_document_that_lost_its_bim_files_says_so(model, tmp_path):
    scene, _history = model
    igz.save_scene(scene, tmp_path / "house.igz", fmt="json")
    (tmp_path / "house.assets" / bim_link.PROJECT).unlink()
    other = Scene()
    igz.load_into(other, tmp_path / "house.igz")
    assert other.bim_lost and other.bim is None
    assert bim_link.element_id(other.groups[0]) is None


def test_a_wall_drawn_while_a_component_is_open_undoes_with_it(model):
    from PySide6.QtGui import QMatrix4x4
    from core.group import Group
    from core.mesh import Mesh
    scene, history = model
    proto = Mesh()
    proto.add_face([QVector3D(0, 0, 0), QVector3D(1, 0, 0),
                    QVector3D(1, 1, 0)])
    chair = Group(proto)
    chair.xform = QMatrix4x4()
    scene.groups.append(chair)
    drawn = bim_walls.add_wall((0, 6), (5, 6), 0.2)
    history.execute(drawn)
    # What leaving the component does with the steps of its session.
    history.undo_stack.remove(drawn)
    history.execute(ReshareInstanceCommand(
        chair, proto, chair.xform, proto, [drawn]))
    history.undo()
    assert _walls(scene) == [[0, 0, 5, 0]] and len(scene.groups) == 2
    history.redo()
    assert _walls(scene) == [[0, 0, 5, 0], [0, 6, 5, 6]]
    assert len(scene.groups) == 3


def test_a_wall_open_for_editing_and_drawn_again_keeps_its_editor(model):
    scene, history = model
    wall = scene.groups[0]
    scene.begin_group_edit(wall)
    history.execute(_levels(3.4))
    assert scene.mesh is wall.mesh
    history.undo()
    assert scene.mesh is wall.mesh
    scene.end_group_edit()


def test_far_from_the_origin_a_wall_still_turns_as_a_wall(model):
    scene, history = model
    history.execute(bim_walls.add_wall((5000, 5000), (5005, 5000), 0.2))
    history.execute(RotateGroupCommand(
        scene.groups[-1], QVector3D(5000, 5000, 0), QVector3D(0, 0, 1), 30))
    assert bim_link.element_id(scene.groups[-1]) and not history.notices
    assert _walls(scene)[-1] == pytest.approx(
        [5000, 5000, 5004.3301, 5002.5], abs=2e-3)


def test_an_engine_that_breaks_while_starting_is_an_error_not_a_wait(
        monkeypatch):
    def broken(_engine):
        raise KeyError("x")
    monkeypatch.setattr(bim_link, "Engine", broken)
    scene = Scene()
    history = History(scene)
    assert not history.execute(bim_walls.add_wall((0, 0), (5, 0), 0.0))
    assert "KeyError" in history.last_rejected


# ---- types, blocks and copies ------------------------------------------------

def _id(group):
    return bim_link.element_id(group)


def _block(scene, walls=((0, 6, 8, 6.2), (0, 6.2, 0.15, 9))):
    """A modelled block of plain boxes, 2.85 m tall, painted red outside."""
    from shapely.geometry import box
    from shapely.ops import unary_union

    from core.group import Group
    from core.mesh import Mesh
    mesh = Mesh()
    bim_walls._prism(mesh, unary_union([box(*w) for w in walls]), 0.2, 3.05)
    for face in mesh.faces:
        if face.normal().y() < -0.9:
            face.attrs["color"] = (1.0, 0.0, 0.0)
    block = Group(mesh)
    block.layer = "Walls"
    scene.groups.append(block)
    return block


def _convert(*groups, but=()):
    """Every wall of the groups but the ones numbered in ``but``."""
    out = []
    for block in bim_walls.blocks_in(groups):
        found = bim_walls.read(block)
        walls = [w for k, w in enumerate(found.walls) if k not in but]
        out.append((block, [(w, None) for w in walls],
                    bim_walls.leftover(block, found, walls)))
    return bim_walls.convert(out)


def test_a_block_gives_way_to_walls_and_comes_back(model):
    from core.solids import solid_volume
    scene, history = model
    block = _block(scene)
    size = solid_volume(block)
    assert history.execute(_convert(block))
    made = [g for g in scene.groups if _id(g)][1:]
    link = scene.bim
    assert len(made) == 2 and {g.layer for g in made} == {"Walls"}
    assert {bim_types.of(link, _id(g))["name"] for g in made} == {
        "Masonry 20 cm", "Masonry 15 cm"}
    assert bim_walls.measure(link, [_id(g) for g in made])[
        "volume"] == pytest.approx(size, abs=1e-3)
    # What was modelled is kept, out of sight; its paint is on the wall.
    assert block in scene.groups and not scene.layer(block.layer).visible
    red = [f for g in made for f in g.mesh.faces
           if f.attrs.get("color") == (1.0, 0.0, 0.0)]
    assert sum(f.area() for f in red) == pytest.approx(8 * 2.85, abs=1e-2)
    history.undo()
    assert block.layer == "Walls" and len(scene.groups) == 2
    assert scene.layer("Original model") is None and len(_walls(scene)) == 1
    history.redo()
    assert len(_walls(scene)) == 3


def test_the_openings_of_a_block_are_openings_of_the_wall(model):
    from core.wall_trace import Wall
    import numpy as np
    scene, history = model
    wall = Wall(np.array((0.0, 6.0)), np.array((5.0, 6.0)), 0.2, 0.2, 3.05,
                [(1.4, 0.0, 0.8, 2.1), (3.5, 1.1, 1.2, 1.0)])
    block = _block(scene)
    assert history.execute(bim_walls.convert([
        (*bim_walls.blocks_in([block]), [(wall, None)], None)]))
    made = [_id(g) for g in scene.groups if _id(g)][1:]
    m = bim_walls.measure(scene.bim, made)
    assert m["openings"] == 2 and m["open"] == pytest.approx(0.8 * 2.1 + 1.2)
    assert m["area"] == pytest.approx(5 * 2.85 - 0.8 * 2.1 - 1.2)
    assert not any("oncre" in name for name, *_r in m["materials"])


def test_the_layers_of_a_type_change_in_all_its_walls(model):
    scene, history = model
    history.execute(bim_walls.add_wall((0, 4), (5, 4), 0.2))
    link = scene.bim
    kind = bim_types.of(link, _id(scene.groups[0]))
    assert bim_types.count(link, kind["id"]) == 2
    layers = [{"material": "Concrete block", "color": (0.6, 0.6, 0.6),
               "thickness": 0.14, "function": "Structure"},
              {"material": "Gypsum plaster", "color": (0.9, 0.9, 0.9),
               "thickness": 0.01, "function": "Finish"}]
    side = max(scene.groups[0].mesh.faces, key=lambda f: f.area())
    side.attrs.update(color=(1.0, 0.0, 0.0), mat="Mine")
    assert history.execute(bim_types.change_type(scene, kind["id"], "Block",
                                                 layers))
    now = bim_types.of(link, _id(scene.groups[0]))
    assert now["name"] == "Block" and [
        (lay["material"], lay["thickness"], lay["function"])
        for lay in now["layers"]] == [("Concrete block", 0.14, "Structure"),
                                      ("Gypsum plaster", 0.01, "Finish")]
    # The new layers show on both; what the user painted is still there
    # only where the side stands on the same plane.
    assert {f.attrs["mat"] for f in scene.groups[1].mesh.faces} == {
        "Concrete block", "Gypsum plaster"}
    m = bim_walls.measure(link, [_id(g) for g in scene.groups])
    assert [r[0] for r in m["materials"]] == ["Concrete block",
                                              "Gypsum plaster"]
    history.undo()
    assert bim_types.of(link, _id(scene.groups[0])) == kind
    # Only one of them: a type of its own.
    history.execute(bim_types.new_type(scene, kind["id"], "Block", layers,
                                       [scene.groups[0]]))
    assert bim_types.of(link, _id(scene.groups[1])) == kind
    history.execute(bim_types.set_type([scene.groups[0]], kind["id"]))
    assert bim_types.count(link, kind["id"]) == 2


def test_a_wall_split_keeps_its_paint_on_both(model):
    scene, history = model
    wall = scene.groups[0]
    for f in wall.mesh.faces:
        if f.normal().y() > 0.9:
            f.attrs.update(color=(1.0, 0.0, 0.0), mat="Mine")
    assert history.execute(bim_walls.split(scene.bim, wall, (2, 0.4)))
    assert _walls(scene) == [[0, 0, 2, 0], [2, 0, 5, 0]]
    m = bim_walls.measure(scene.bim, [_id(g) for g in scene.groups])
    assert dict(m["painted"])["Mine"] == pytest.approx(5 * 2.85, abs=1e-2)
    history.undo()
    assert _walls(scene) == [[0, 0, 5, 0]] and scene.groups == [wall]


def test_the_parts_of_a_split_wall_keep_its_layer_and_its_holder(model):
    from core.group import Group
    scene, history = model
    wall = scene.groups.pop()
    wall.layer = "Walls"
    room = Group(name="Room")
    room.adopt([wall])
    room.component = False
    scene.groups.append(room)
    room.xform.translate(0, 1, 0)
    history.execute(MoveGroupCommand(room, QVector3D(0, 0, 0)))
    assert _walls(scene) == [[0, 1, 5, 1]]
    assert history.execute(bim_walls.split(scene.bim, wall, (2, 1)))
    assert scene.groups == [room] and len(room.children) == 2
    assert {c.layer for c in room.children} == {"Walls"}
    assert _walls(scene) == [[0, 1, 2, 1], [2, 1, 5, 1]]
    history.execute(_levels(3.05))         # nothing left to catch up
    assert _walls(scene) == [[0, 1, 2, 1], [2, 1, 5, 1]]


def test_after_the_engine_stops_every_wall_command_still_knows_its_wall(
        model):
    scene, history = model
    wall = scene.groups[0]
    layers = _brick(0.15)
    history.execute(bim_types.new_type(scene, bim_types.next_type(
        scene.bim, "wall"), "Thin", layers))
    kind = scene.bim.next["wall"]
    set_, cut = bim_types.set_type([wall], kind), bim_walls.split(
        scene.bim, wall, (2, 0))
    _kill(scene)
    assert history.execute(set_)
    assert bim_types.of(scene.bim, _id(wall))["name"] == "Thin"
    _kill(scene)
    assert history.execute(cut) and len(_walls(scene)) == 2
    _kill(scene)
    assert history.execute(bim_walls.let_go([wall]))
    assert _walls(scene) == [[2, 0, 5, 0]]
    assert history.execute(bim_walls.add_wall((0, 4), (5, 4), 0.2))
    assert len(_walls(scene)) == 2 and len(scene.groups) == 3


def test_what_the_model_could_not_take_the_engine_does_not_keep(model):
    scene, history = model
    broken = bim_walls.add_wall((0, 4), (5, 4), 0.2)
    broken._then = lambda *_a: 1 / 0
    assert not history.execute(broken)
    assert _walls(scene) == [[0, 0, 5, 0]] and len(scene.groups) == 1
    assert history.execute(bim_walls.add_wall((0, 6), (5, 6), 0.2))
    assert _walls(scene) == [[0, 0, 5, 0], [0, 6, 5, 6]]


def test_a_block_that_was_an_object_is_counted_once(model):
    from core.bim import tag_group
    scene, history = model
    block = _block(scene)
    tag_group(block, "IfcWall", "P1")
    history.execute(_convert(block))
    assert block.ifc is None
    history.undo()
    assert block.ifc["name"] == "P1"


def test_a_block_in_a_container_takes_its_layer_and_paint(model):
    from core.group import Group
    scene, history = model
    block = _block(scene)
    scene.groups.remove(block)
    for f in block.mesh.faces:
        f.attrs.pop("color", None)
    block.layer = None
    house = Group(name="House")
    house.adopt([block])
    house.component, house.layer = False, "Masonry"
    house.material = {"color": (0.0, 0.0, 1.0)}
    scene.groups.append(house)
    assert history.execute(_convert(house))
    made = [g for g in scene.groups if _id(g)][1:]
    assert {g.layer for g in made} == {"Masonry"}
    assert all(any(f.attrs.get("color") == (0.0, 0.0, 1.0)
                   for f in g.mesh.faces) for g in made)


def test_a_wall_left_unchecked_stays_modelled_without_overlap(model):
    from core.solids import solid_volume
    scene, history = model
    block = _block(scene)
    size = solid_volume(block)
    assert history.execute(_convert(block, but=(1,)))
    left = next(g for g in scene.groups if g.name == block.name
                and g is not block)
    made = [_id(g) for g in scene.groups if _id(g)][1:]
    assert len(made) == 1
    assert solid_volume(left) + bim_walls.measure(scene.bim, made)[
        "volume"] == pytest.approx(size, abs=1e-3)


@pytest.mark.parametrize("walls", (
    # a tee, a cross, a thickness changing where a wall crosses
    ((0, 6, 8, 6.2), (3, 6.2, 3.15, 9)),
    ((0, 6, 8, 6.2), (3, 4, 3.15, 9)),
    ((0, 6, 4, 6.2), (4, 4, 4.15, 9), (4.15, 6, 8, 6.15))))
def test_the_walls_make_the_volume_of_the_block(model, walls):
    from core.solids import solid_volume
    scene, history = model
    block = _block(scene, walls)
    assert history.execute(_convert(block))
    made = [_id(g) for g in scene.groups if _id(g)][1:]
    assert bim_walls.measure(scene.bim, made)["volume"] == pytest.approx(
        solid_volume(block), rel=5e-3)


def test_a_type_takes_a_free_name_and_its_materials_a_new_colour(model):
    scene, history = model
    link = scene.bim
    kind = bim_types.of(link, _id(scene.groups[0]))
    history.execute(bim_types.new_type(scene, kind["id"], "Other",
                                       kind["layers"]))
    red = [dict(lay, color=(1.0, 0.0, 0.0)) if lay["material"] ==
           "Plaster" else lay for lay in kind["layers"]]
    assert history.execute(bim_types.change_type(scene, link.next["wall"],
                                                 kind["name"], red))
    names = [t["name"] for t in link.types("wall")]
    assert len(set(names)) == len(names) and f"{kind['name']} (2)" in names
    assert scene.materials["Plaster"].color == (1.0, 0.0, 0.0)
    paint = next(m for m in link.project["materials"]
                 if m["name"] == "Plaster")
    assert paint["color"] == [255, 0, 0]
    history.undo()
    assert scene.materials["Plaster"].color != (1.0, 0.0, 0.0)


def test_what_the_engine_refuses_is_said_and_changes_nothing(model):
    scene, history = model
    assert not history.execute(bim_link.BimCommand(lambda link, _s: link.run(
        "element_split", id=bim_link.number(_id(scene.groups[0])),
        point=[-3.0, 0.0])))
    assert history.last_rejected.startswith("BIM engine: ")
    assert _walls(scene) == [[0, 0, 5, 0]] and len(history.undo_stack) == 2


def test_two_files_that_were_one_do_not_mix_their_walls(model, tmp_path):
    scene, history = model
    igz.save_scene(scene, tmp_path / "a.igz")
    other = Scene()
    igz.load_into(other, tmp_path / "a.igz")
    try:
        theirs = History(other)
        said = []
        theirs.on_notice = said.append
        kind = bim_types.of(scene.bim, _id(scene.groups[0]))["id"]
        theirs.execute(bim_types.change_type(other, kind, "Thick",
                                             _brick(0.3)))
        theirs.execute(DeleteGroupCommand(other.groups[0]))
        theirs.execute(InsertGroupCommand(copy_group(
            scene.groups[0], QVector3D(0, 3, 0))))
        assert _walls(other) == [[0, 3, 5, 3]] and not said
        assert _box(other.groups[0])[1::3] == (2.925, 3.075)
    finally:
        bim_link.close(other)


def test_a_wall_let_go_is_a_plain_group(model):
    scene, history = model
    wall = scene.groups[0]
    history.execute(bim_walls.let_go([wall]))
    assert _id(wall) is None and not _walls(scene) and wall in scene.groups
    history.undo()
    assert _id(wall) and _walls(scene) == [[0, 0, 5, 0]]


def test_cut_and_pasted_a_wall_is_a_wall_again(model):
    scene, history = model
    wall = scene.groups[0]
    clip = copy_group(wall)
    history.execute(DeleteGroupCommand(wall))
    history.execute(InsertGroupCommand(copy_group(clip, QVector3D(1, 2, 0))))
    assert _walls(scene) == [[1, 2, 6, 2]] and not history.notices
    history.execute(InsertGroupCommand(copy_group(clip,
                                                  QVector3D(0, 5, 2.85))))
    assert _walls(scene) == [[0, 5, 5, 5], [1, 2, 6, 2]]
    assert _box(scene.groups[-1])[2] == 3.05
    history.undo()
    history.undo()
    history.undo()
    assert _walls(scene) == [[0, 0, 5, 0]]


def test_a_component_with_a_wall_has_one_in_each_copy(model):
    from PySide6.QtGui import QMatrix4x4
    from core.group import Group
    scene, history = model
    wall = scene.groups.pop()
    room = Group(name="Room")
    room.adopt([wall])
    room.component = True
    scene.groups.append(room)
    history.execute(MoveGroupCommand(room, QVector3D(0, 1, 0)))
    assert _walls(scene) == [[0, 1, 5, 1]]
    twin = copy_group(room)
    twin.xform = QMatrix4x4()
    twin.xform.translate(0, 7, 0)
    history.execute(InsertGroupCommand(twin))
    assert _walls(scene) == [[0, 1, 5, 1], [0, 7, 5, 7]]
    assert _id(room.children[0]) != _id(twin.children[0])
    assert not history.notices
    history.undo()
    assert _walls(scene) == [[0, 1, 5, 1]]


# ---- the tool ----------------------------------------------------------------

@pytest.fixture
def tool(model):
    from types import SimpleNamespace

    from PySide6.QtCore import QPointF, Qt

    from tools.base import ToolContext
    from tools.wall import WallTool
    scene, history = model
    said = []
    viewport = SimpleNamespace(scene=scene, history=history, said=said,
                               update=lambda: None, flash_status=said.append)
    wall = WallTool()
    wall.on_activate(viewport)

    def at(event, x, y, z=0.2):
        getattr(wall, event)(ToolContext(
            viewport, QVector3D(x, y, z), QPointF(0, 0), Qt.NoModifier, None))
    return wall, viewport, at


def test_walls_chain_on_their_level_by_clicks_and_by_lengths(tool, model):
    scene, history = model
    wall, viewport, at = tool
    at("on_click", 0, 2, 0.9)          # over the level: on it
    at("on_hover", 3, 2, 1.7)
    assert wall.on_value(viewport, 4.0)
    at("on_hover", 4, 9, 1.7)
    assert wall.on_value(viewport, (0.0, 3.0, 5.0))
    at("on_click", 0, 5, 2.0)
    assert _walls(scene) == [[0, 0, 5, 0], [0, 2, 4, 2], [4, 2, 4, 5],
                             [4, 5, 0, 5]]
    assert {_box(g)[2::3] for g in scene.groups} == {(0.2, 3.05)}
    # Ctrl+Z in the middle: one wall back, and on from there.
    assert wall.on_undo(viewport)
    at("on_click", 4, 8)
    assert _walls(scene)[-1] == [4, 5, 4, 8]


def test_the_open_floor_plan_says_the_level(tool, model):
    from core.section import PlanCut
    scene, _history = model
    _wall, _viewport, at = tool
    scene.plan_cut = PlanCut(0.0, 1.2, 0)
    at("on_click", 0, 2, 2.0)
    at("on_click", 5, 2, 2.0)
    assert _box(scene.groups[-1])[2::3] == (0, 3.05)


def test_a_wall_that_fails_ends_the_chain_and_says_why(tool, monkeypatch):
    wall, viewport, at = tool
    at("on_click", 0, 2)
    monkeypatch.setattr(bim_types, "next_type", lambda *_a: 1 / 0)
    at("on_click", 5, 2)
    assert "division" in viewport.said[-1] and wall.start_point is None


def test_a_name_of_the_user_stays_when_the_wall_is_drawn_again(model):
    scene, history = model
    wall = scene.groups[-1]
    wall.name = "Kitchen"
    assert history.execute(MoveGroupCommand(wall, QVector3D(0, 1, 0)))
    assert history.execute(_levels(3.5))
    assert history.execute(_levels(3.2))
    assert wall.name == "Kitchen"

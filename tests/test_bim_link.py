# SPDX-License-Identifier: GPL-3.0-or-later
"""The BIM engine behind the model (core/bim_link.py): walls drawn, undone,
moved, saved and opened again, and the levels that carry them. Against the
real engine; skipped where it is not installed."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtGui import QVector3D

from core import bim_engine, bim_link, levels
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
    assert history.execute(bim_link.add_wall((0, 0), (5, 0), 0.2))
    yield scene, history
    bim_link.close(scene)


def _box(group):
    pts = [v.position for v in group.mesh.vertices]
    return tuple(round(f(getattr(p, k)() for p in pts), 3)
                 for f in (min, max) for k in "xyz")


def _walls(scene):
    """The engine's walls: their ends."""
    return sorted([n["props"]["start"] + n["props"]["end"]
                   for n in scene.bim.nodes.values()
                   if n["type"] == "IfcWall"])


def _heights(scene):
    return [s["z"] for s in bim_link._storeys(scene.bim.nodes)]


def test_a_wall_goes_from_its_level_to_the_next_in_layers(model):
    scene, history = model
    wall, = scene.groups
    assert _box(wall) == (0, -0.1, 0.2, 5, 0.1, 3.05)
    assert {f.attrs["mat"] for f in wall.mesh.faces} == set(scene.materials)
    assert len(scene.materials) == 4
    history.undo()
    assert scene.groups == [] and not scene.materials and not _walls(scene)
    history.redo()
    assert scene.groups == [wall] and _walls(scene) == [[0, 0, 5, 0]]


def test_the_top_level_and_a_near_level_do_not_flatten_a_wall(model):
    scene, history = model
    # The pavement at 0.20 is no ceiling for a wall on the ground.
    history.execute(bim_link.add_wall((0, 5), (5, 5), 0.0))
    assert _box(scene.groups[-1])[2::3] == (0, 3.05)
    # Over the last level there is nothing to go up to.
    history.execute(bim_link.add_wall((0, 9), (5, 9), 3.05))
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
    assert _box(wall) == (0, -0.1, 0.2, 5, 0.1, 3.05)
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
    history.execute(bim_link.add_wall((5, 0), (5, 4), 0.2))
    igz.save_scene(scene, tmp_path / "house.igz", fmt=fmt)
    other = Scene()
    igz.load_into(other, tmp_path / "house.igz")
    try:
        assert [_box(g) for g in other.groups] == [
            _box(g) for g in scene.groups]
        again = History(other)
        # The engine is asleep until the levels need it.
        assert other.bim.nodes == {}
        again.execute(_levels(3.4))
        assert [_box(g)[5] for g in other.groups] == [3.4, 3.4]
        assert _walls(other) == _walls(scene)
        again.undo()
        assert [_box(g)[5] for g in other.groups] == [3.05, 3.05]
    finally:
        bim_link.close(other)


def test_an_engine_that_stops_comes_back_with_its_undo(model):
    scene, history = model
    history.execute(bim_link.add_wall((5, 0), (5, 4), 0.2))
    _kill(scene)
    history.undo()
    assert _walls(scene) == [[0, 0, 5, 0]]
    history.undo()
    assert not _walls(scene) and not scene.groups
    history.redo()
    history.redo()
    assert _walls(scene) == [[0, 0, 5, 0], [5, 0, 5, 4]]
    assert {bim_link.element_id(g) for g in scene.groups} <= set(
        scene.bim.nodes)


def test_without_the_engine_the_wall_is_refused_and_says_why(monkeypatch):
    monkeypatch.setenv(bim_engine.ENV, "nowhere")
    scene = Scene()
    history = History(scene)
    assert not history.execute(bim_link.add_wall((0, 0), (5, 0), 0.0))
    assert "not installed" in history.last_rejected
    assert not scene.groups and not history.undo_stack


def test_the_engines_table_measures_the_wall(model):
    scene, history = model
    made = bim_link.BimCommand(lambda link, _scene: link.run(
        "architecture.createSchedule", kind="quantities", name="Q"))
    history.execute(made)
    row = scene.bim._engine.call("doc.query", name="schedule.csv", args={
        "id": made.result["id"]}).split("\n")[1]
    assert float(row.split(",")[-1]) == pytest.approx(5 * 2.85 * 0.2)


# ---- the engine and the model never part -------------------------------------

def test_an_engine_that_dies_halfway_through_a_change_forgets_it(model):
    scene, history = model

    def work(link, _scene):
        link.run("architecture.addWall", x1=0, y1=8, x2=5, y2=8)
        _kill(_scene)
        link.run("architecture.addWall", x1=0, y1=9, x2=5, y2=9)
    assert not history.execute(bim_link.BimCommand(work))
    assert history.execute(bim_link.add_wall((0, 4), (5, 4), 0.2))
    assert _walls(scene) == [[0, 0, 5, 0], [0, 4, 5, 4]]
    assert len(scene.groups) == 2
    history.undo()
    assert _walls(scene) == [[0, 0, 5, 0]] and len(scene.groups) == 1


def test_without_its_engine_a_document_saves_and_undo_waits(
        model, tmp_path, monkeypatch):
    scene, history = model
    history.execute(bim_link.add_wall((5, 0), (5, 4), 0.2))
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
        assert _walls(other) == [[0, -2, 5, -2], [5, -2, 5, 4]]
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
    history.execute(RenameMaterialCommand("Ceramic brick", "Block"))
    history.execute(_levels(3.4))
    assert "Block" in {f.attrs["mat"] for f in scene.groups[0].mesh.faces}
    names = {n["name"] for n in scene.bim.nodes.values()
             if n["type"] == "IfcMaterial"}
    assert "Block" in names and "Ceramic brick" not in names


def test_a_wall_pasted_in_another_document_is_a_plain_group(model):
    scene, _history = model
    other = Scene()
    history = History(other)
    history.on_notice = lambda text: said.append(text)
    said = []
    pasted = copy_group(scene.groups[0])
    history.execute(InsertGroupCommand(pasted))
    assert bim_link.element_id(pasted) is None and "another" in said[0]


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
    drawn = bim_link.add_wall((0, 6), (5, 6), 0.2)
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
    history.execute(bim_link.add_wall((5000, 5000), (5005, 5000), 0.2))
    history.execute(RotateGroupCommand(
        scene.groups[-1], QVector3D(5000, 5000, 0), QVector3D(0, 0, 1), 30))
    assert bim_link.element_id(scene.groups[-1]) and not history.notices
    assert _walls(scene)[-1] == pytest.approx(
        [5000, 5000, 5004.3301, 5002.5], abs=2e-3)


def test_an_engine_that_breaks_while_starting_is_an_error_not_a_wait(
        monkeypatch):
    def broken(_engine):
        raise KeyError("x")
    monkeypatch.setattr(bim_link, "_rehearse", broken)
    scene = Scene()
    history = History(scene)
    assert not history.execute(bim_link.add_wall((0, 0), (5, 0), 0.0))
    assert "KeyError" in history.last_rejected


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
    monkeypatch.setattr(bim_link, "_wall_type", lambda *_a: 1 / 0)
    at("on_click", 5, 2)
    assert "division" in viewport.said[-1] and wall.start_point is None

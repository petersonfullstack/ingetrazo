# SPDX-License-Identifier: GPL-3.0-or-later
"""The engine's walls laid in blocks (core/bim_blocks.py), against the real
engine; skipped where it is not installed."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtGui import QVector3D

from core import (bim_blocks, bim_engine, bim_link, bim_sheet, bim_types,
                  bim_walls, levels)
from core.history import History, MoveGroupCommand, SetPluginDataCommand
from core.masonry import Block
from core.scene import Scene
from formats import igz

os.environ.setdefault(bim_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
pytestmark = pytest.mark.skipif(bim_engine.find_engine() is None,
                                reason="the BIM engine is not installed")


@pytest.fixture
def model():
    scene = Scene()
    history = History(scene)
    history.execute(SetPluginDataCommand(levels.KEY, levels.payload(
        [{"id": "g", "name": "Ground", "z": 0.0},
         {"id": "s", "name": "Slab", "z": 3.0}])))
    yield scene, history
    bim_link.close(scene)


def _wall(model, a, b):
    scene, history = model
    command = bim_walls.add_wall(a, b, 0.0)
    assert history.execute(command), history.last_rejected
    return scene.bim.shown[command.result].group


def _do(model, command) -> None:
    assert model[1].execute(command), (model[1].last_rejected
                                       or model[1].last_error)


def _id(group) -> str:
    return bim_link.element_id(group)


def _box(group) -> list:
    points = np.array([v.position.toTuple() for v in group.mesh.vertices])
    return [*points.min(0).round(3).tolist(), *points.max(0).round(3).tolist()]


def _boxes(link, group) -> list:
    """The blocks in the world, as ``(z, box in plan)``."""
    from shapely.geometry import Polygon
    i = _id(group)
    f, work = bim_blocks.frame(link, i), bim_blocks.laid(link, i)
    half = work.block.width / 2
    return [(round(p.z0 + f.foot, 3), Polygon(f.world(
        np.array((p.s0, p.s1, p.s1, p.s0)),
        f.core + half * np.array((-1, -1, 1, 1)), np.zeros(4))[:, :2]))
        for p in work.pieces]


def test_a_wall_shows_its_blocks_and_back(model) -> None:
    scene, history = model
    wall = _wall(model, (0, 0), (19.8, 0))
    finished = wall.mesh
    _do(model, bim_blocks.set_blocks([wall]))
    n = bim_blocks.takes(scene.bim, [_id(wall)])
    assert (n["whole"], n["half"], n["cut"]) == (735, 15, 0)
    # The blocks, their beds and the joints between them.
    assert len(wall.mesh.faces) == (750 + 15 + 735) * 6
    assert _box(wall) == [0, -0.07, 0, 19.8, 0.07, 3]
    # The engine's wall is the same: its plan and its quantities.
    assert scene.bim.params(_id(wall))["derived"]["volume"] == pytest.approx(
        19.8 * 3 * 0.15)
    history.undo()
    assert wall.mesh is finished and bim_blocks.of(wall) is None
    history.redo()
    assert bim_blocks.bare(wall) and len(wall.mesh.faces) > 4000
    _do(model, bim_blocks.set_blocks([wall], shown=False))
    assert _box(wall) == [0, -0.075, 0, 19.8, 0.075, 3]
    assert bim_blocks.takes(scene.bim, [_id(wall)])["whole"] == 735
    _do(model, bim_blocks.take_off([wall]))
    assert bim_blocks.of(wall) is None


def test_the_paint_of_the_finished_wall_waits_for_it(model) -> None:
    wall = _wall(model, (0, 0), (4, 0))
    for f in wall.mesh.faces:
        if f.normal().y() < -0.9:
            f.attrs.clear()
            f.attrs.update(color=(1.0, 0.0, 0.0), mat="Red")
    _do(model, bim_blocks.set_blocks([wall]))
    _do(model, MoveGroupCommand(wall, QVector3D(0, 2, 0)))
    _do(model, bim_blocks.set_blocks([wall], shown=False))
    red = [f for f in wall.mesh.faces if f.attrs.get("mat") == "Red"]
    assert len(red) == 1 and red[0].normal().y() < -0.9
    assert red[0].vertices[0].y() == pytest.approx(2 - 0.075, abs=1e-4)


def test_a_corner_is_tied_and_a_tee_stops(model) -> None:
    scene = model[0]
    walls = [_wall(model, (0, 0), (5, 0)), _wall(model, (5, 0), (5, 4)),
             _wall(model, (2, 0), (2, 4))]
    _do(model, bim_blocks.set_blocks(walls))
    link, all_of = scene.bim, []
    for w in walls:
        all_of.append(_boxes(link, w))
    for k, mine in enumerate(all_of):
        for theirs in all_of[k + 1:]:
            for z, one in mine:
                assert not any(z == y and one.intersection(two).area > 1e-6
                               for y, two in theirs)
    # The outer corner is of one wall and of the other, by turns.
    from shapely.geometry import Point
    corner = Point(5.069, -0.069)
    first = [z for z, b in all_of[0] if b.covers(corner)]
    second = [z for z, b in all_of[1] if b.covers(corner)]
    assert len(first) == 8 and len(second) == 7
    assert min(b.bounds[1] for _z, b in all_of[2]) == pytest.approx(0.08)


def test_the_blocks_follow_the_wall(model) -> None:
    scene, history = model
    wall, other = _wall(model, (0, 0), (4, 0)), _wall(model, (4, 0), (4, 3))
    _do(model, bim_blocks.set_blocks([wall, other]))
    before = other.mesh
    link = scene.bim
    _do(model, bim_link.BimCommand(lambda link, _s: link.run(
        "element_move_end", id=bim_link.number(_id(wall)), end="start",
        point=[-1.0, 0.0])))
    assert _box(wall)[0] == -1
    assert other.mesh is before           # nothing of it changed
    _do(model, bim_link.BimCommand(lambda link, _s: link.run(
        "elements_delete", ids=[bim_link.number(_id(wall))])))
    assert other.mesh is not before       # it lost its corner
    assert not any(b.bounds[1] < -0.01 for _z, b in _boxes(link, other))
    history.undo()
    assert other.mesh is before


def test_an_opening_leaves_its_place_and_has_its_channels(model) -> None:
    scene, _history = model
    wall = _wall(model, (0, 0), (6, 0))
    link = scene.bim
    _do(model, bim_link.BimCommand(lambda link, _s: link.run(
        "wall_opening_create", wall=bim_link.number(_id(wall)), offset=3.0,
        sill=1.0, width=1.2, height=1.2)))
    _do(model, bim_blocks.set_blocks([wall]))
    work = bim_blocks.laid(link, _id(wall))
    assert len(work.openings) == 1
    hole = work.openings[0]
    n = bim_blocks.takes(link, [_id(wall)])
    assert n["channel_whole"] > 0
    assert not any(p.s1 > hole.s0 + 1e-4 and p.s0 < hole.s1 - 1e-4
                   and p.z1 > hole.sill + 1e-4 and p.z0 < hole.head - 1e-4
                   for p in work.pieces)


def test_the_run_is_between_the_columns(model) -> None:
    """20 m of wall with a 20 cm column at each end: 19.80 m of blocks."""
    scene, _history = model
    wall = _wall(model, (0, 0), (20, 0))
    link = scene.bim
    kind = min(t["id"] for t in link.types("column"))

    def work(link, _scene):
        level = link.levels()[0]["id"]
        for x in (0.0, 20.0):
            link.run("column_create", level=level, type=kind,
                     position=[x, 0.0])
    _do(model, bim_link.BimCommand(work))
    wide = [np.ptp(s.points[:, 0]) for i, s in link.shown.items()
            if link.row(i)["category"] == "column"]
    assert wide == pytest.approx([0.2, 0.2], abs=1e-5)
    _do(model, bim_blocks.set_blocks([wall]))
    n = bim_blocks.takes(link, [_id(wall)])
    assert (n["whole"], n["half"], n["cut"]) == (735, 15, 0)


def test_a_wall_divided_is_two_in_blocks(model) -> None:
    scene, _history = model
    wall = _wall(model, (0, 0), (6, 0))
    _do(model, bim_blocks.set_blocks([wall]))
    _do(model, bim_walls.split(scene.bim, wall, (2, 0)))
    walls = [s.group for s in scene.bim.shown.values()]
    assert len(walls) == 2 and all(map(bim_blocks.bare, walls))
    assert sorted(_box(w)[3] for w in walls) == pytest.approx([2, 6], abs=0.02)


def test_the_core_takes_the_width_of_the_block(model) -> None:
    scene, _history = model
    wall = _wall(model, (0, 0), (4, 0))
    _do(model, bim_blocks.set_blocks([wall]))
    link = scene.bim
    assert any("11" in t and "14" in t for t in bim_blocks.notices(
        link, _id(wall)))
    _do(model, bim_blocks.fit_core([wall]))
    assert bim_blocks.notices(link, _id(wall)) == []
    assert bim_types.thickness_of(bim_types.of(link, _id(wall))
                                  ) == pytest.approx(0.18)
    assert bim_blocks.bare(wall)


def test_the_properties_change_the_blocks(model) -> None:
    scene, _history = model
    wall = _wall(model, (0, 0), (4, 0))

    def rows():
        return {r.name: r for s in bim_sheet.sections(scene.bim, scene, [
            wall]) if s.key == "blocks" for r in s.rows}
    assert rows() == {}
    _do(model, bim_blocks.set_blocks([wall]))
    known = rows()
    assert known["Whole"].value == "143"
    _do(model, known["Horizontal joint"].change(0.015))
    assert bim_blocks.of(wall)["bed"] == 0.015
    assert rows()["Courses"].value == "14"
    _do(model, rows()["Shown as"].change(False))
    assert not bim_blocks.bare(wall)


def test_the_blocks_are_in_the_file(model, tmp_path) -> None:
    scene, _history = model
    wall = _wall(model, (0, 0), (4, 0))
    _do(model, bim_blocks.set_blocks([wall], block=Block(
        "Mine", 0.09, 0.19, 0.29)))
    igz.save_scene(scene, tmp_path / "a.igz")
    other = Scene()
    igz.load_into(other, tmp_path / "a.igz")
    try:
        again = other.groups[0]
        assert bim_blocks.block_of(bim_blocks.of(again)).name == "Mine"
        history = History(other)
        assert history.execute(bim_blocks.set_blocks([again], shown=False))
        assert _box(again) == [0, -0.075, 0, 4, 0.075, 3]
    finally:
        bim_link.close(other)


def test_the_table_has_each_block_and_each_wall(model) -> None:
    scene, _history = model
    walls = [_wall(model, (0, 0), (4, 0)), _wall(model, (0, 2), (4, 2))]
    _do(model, bim_blocks.set_blocks(walls))
    known = bim_blocks.table(scene.bim, map(_id, walls))
    assert [r["whole"] for r in known["walls"]] == [143, 143]
    assert known["blocks"][0]["whole"] == 286
    assert known["blocks"][0]["walls"] == 2


# ---- what an independent review found ------------------------------------------

def _covers(link, group, x: float, y: float) -> int:
    from shapely.geometry import Point
    return sum(b.buffer(1e-6).covers(Point(x, y)) for _z, b in _boxes(
        link, group))


@pytest.mark.parametrize("what", (
    {"block": Block("Low", 0.14, 0.09, 0.39)}, {"bed": 0.012}))
def test_a_corner_of_unlike_courses_is_filled_and_told(model, what) -> None:
    scene = model[0]
    walls = [_wall(model, (0, 0), (5, 0)), _wall(model, (5, 0), (5, 4))]
    _do(model, bim_blocks.set_blocks(walls))
    _do(model, bim_blocks.set_blocks(walls[1:], **what))
    link = scene.bim
    assert _covers(link, walls[0], 5.06, -0.06) == 15
    assert _covers(link, walls[1], 5.06, -0.06) == 0
    assert any("bond" in t for t in bim_blocks.notices(link, _id(walls[0])))


def test_four_walls_meet_without_a_hole(model) -> None:
    link_walls = [_wall(model, a, b) for a, b in (
        ((-3, 0), (0, 0)), ((0, 0), (3, 0)), ((0, 0), (0, 3)),
        ((0, -3), (0, 0)))]
    _do(model, bim_blocks.set_blocks(link_walls))
    link = model[0].bim
    assert sum(_covers(link, w, 0.03, 0.03) for w in link_walls) == 15


def test_a_low_wall_is_met_no_higher_than_it_goes(model) -> None:
    scene = model[0]
    link = scene.bim
    tall, low = _wall(model, (0, 0), (5, 0)), _wall(model, (2.5, -2),
                                                    (2.5, 2))
    end = _wall(model, (5, 0), (5, 4))
    link = scene.bim

    def lower(link, _s):
        for g in (low, end):
            link.run("element_set", id=bim_link.number(_id(g)), params={
                "top": "Unconnected", "height": 1.0})
    _do(model, bim_link.BimCommand(lower))
    _do(model, bim_blocks.set_blocks([low, end, tall]))
    boxes = _boxes(link, tall)
    above = [b for z, b in boxes if z > 1.0]
    from shapely.geometry import Point
    assert sum(b.buffer(0.012).covers(Point(2.5, 0)) for b in above) >= 9
    assert max(b.bounds[2] for b in above) == pytest.approx(5, abs=0.011)


def test_a_column_at_the_corner_stops_both(model) -> None:
    scene = model[0]
    walls = [_wall(model, (0, 0), (5, 0)), _wall(model, (5, 0), (5, 4))]
    link = scene.bim
    kind = min(t["id"] for t in link.types("column"))
    _do(model, bim_link.BimCommand(lambda link, _s: link.run(
        "column_create", type=kind, position=[5.0, 0.0],
        level=link.levels()[0]["id"]) and None))
    _do(model, bim_blocks.set_blocks(walls))
    assert max(b.bounds[2] for _z, b in _boxes(link, walls[0])) <= 4.901
    assert min(b.bounds[1] for _z, b in _boxes(link, walls[1])) >= 0.099


def test_a_wall_demolished_leaves_its_corner(model) -> None:
    from core import bim_phases
    walls = [_wall(model, (0, 0), (5, 0)), _wall(model, (5, 0), (5, 4))]
    link = model[0].bim
    first = bim_phases.phases(link)[0]["id"]
    _do(model, bim_phases.set_phase([bim_link.number(_id(w)) for w in walls],
                                    created=first))
    _do(model, bim_blocks.set_blocks(walls))
    _do(model, bim_phases.demolish(walls[1:]))
    assert max(b.bounds[2] for _z, b in _boxes(link, walls[0])
               ) == pytest.approx(5, abs=0.011)


def test_a_wall_that_curves_takes_no_blocks_any_more(model) -> None:
    wall = _wall(model, (0, 0), (5, 0))
    for f in wall.mesh.faces:
        f.attrs.update(color=(1.0, 0.0, 0.0), mat="Red")
    _do(model, bim_blocks.set_blocks([wall]))
    _do(model, bim_link.BimCommand(lambda link, _s: link.run(
        "element_set", id=bim_link.number(_id(wall)), params={"bulge": 0.4}
    ) and None))
    assert bim_blocks.of(wall) is None and len(wall.mesh.faces) < 400
    model[1].undo()
    assert bim_blocks.bare(wall)


def _paint(wall, y: float) -> int:
    n = 0
    for f in wall.mesh.faces:
        if f.normal().y() * y > 0.9 and f.attrs.get("mat") != "Mortar":
            f.attrs.clear()
            f.attrs.update(color=(0.0, 1.0, 0.0), mat="Green")
            n += 1
    return n


def _green(wall) -> list:
    return [f for f in wall.mesh.faces if f.attrs.get("mat") == "Green"]


def test_what_is_painted_on_the_blocks_stays(model) -> None:
    wall = _wall(model, (0, 0), (4, 0))
    _do(model, bim_blocks.set_blocks([wall]))
    n = _paint(wall, -1)
    _do(model, bim_blocks.set_blocks([wall], head=0.012))
    assert len(_green(wall)) > 0.9 * n
    _do(model, bim_blocks.set_blocks([wall], shown=False))
    green, = _green(wall)
    assert green.normal().y() < -0.9


def test_the_paint_keeps_its_side_when_the_wall_is_flipped(model) -> None:
    wall = _wall(model, (0, 0), (4, 0))
    _paint(wall, -1)
    _do(model, bim_blocks.set_blocks([wall]))
    _do(model, bim_link.BimCommand(lambda link, _s: link.run(
        "wall_flip", walls=[bim_link.number(_id(wall))]) and None))
    _do(model, bim_blocks.set_blocks([wall], shown=False))
    green, = _green(wall)
    assert green.normal().y() < -0.9


def test_a_mirrored_copy_is_in_blocks_too(model) -> None:
    from core import bim_pair
    wall, axis = _wall(model, (0, 2), (4, 2)), _wall(model, (0, 0), (4, 0))
    _do(model, bim_blocks.set_blocks([wall], bed=0.012))
    before = set(model[0].bim.shown)
    _do(model, bim_pair.alone("mirror", _id(axis), (1, 0), [wall],
                              {"copy": True}))
    new, = set(model[0].bim.shown) - before
    group = model[0].bim.shown[new].group
    assert bim_blocks.bare(group) and bim_blocks.of(group)["bed"] == 0.012
    assert len(group.mesh.faces) > 500


def test_only_what_changed_is_worked_out_again(model, monkeypatch) -> None:
    walls = [_wall(model, (0, 3 * k), (4, 3 * k)) for k in range(6)]
    _do(model, bim_blocks.set_blocks(walls))
    asked = []
    real = bim_blocks._frame
    monkeypatch.setattr(bim_blocks, "_frame", lambda link, i: (
        asked.append(i), real(link, i))[1])
    _wall(model, (20, 0), (24, 0))
    assert len(asked) <= 1


def _textures(wall) -> set:
    return {Path(f.attrs["texture"]["path"]).name for f in wall.mesh.faces
            if f.attrs.get("texture")}


def test_the_blocks_are_bricks_of_five_tones(model) -> None:
    wall = _wall(model, (0, 0), (4, 0))
    _do(model, bim_blocks.set_blocks([wall]))
    assert _textures(wall) == {f"clay_{k}.png" for k in range(1, 6)}
    assert all(Path(f.attrs["texture"]["path"]).is_file()
               for f in wall.mesh.faces if f.attrs.get("texture"))
    _do(model, bim_blocks.set_blocks([wall], look="red"))
    assert _textures(wall) == {f"red_{k}.png" for k in range(1, 6)}
    _do(model, bim_blocks.set_blocks([wall], look=bim_blocks.COUNT))
    assert not _textures(wall)
    assert {"Block", "Half block", "Mortar"} <= {
        f.attrs.get("mat") for f in wall.mesh.faces}


def test_a_brick_of_the_library_is_one_brick_to_each_block(model) -> None:
    assert bim_blocks.skin_of({"texture": {
        "path": "C:/x/library/brick/brick_red.png", "sw": 1.0}}) == "red"
    wall = _wall(model, (0, 0), (4, 0))
    oak = bim_blocks.skin_of({"color": (0.5, 0.3, 0.1), "mat": "Oak"})
    _do(model, bim_blocks.set_blocks([wall], look=oak))
    sides = [f for f in wall.mesh.faces if f.attrs.get("mat") == "Oak"]
    assert len(sides) == 157 * 6
    # It is how the wall looks and no paint of its own: it goes with it.
    _do(model, bim_blocks.set_blocks([wall], look="clay"))
    assert not any(f.attrs.get("mat") == "Oak" for f in wall.mesh.faces)
    _do(model, bim_blocks.set_blocks([wall], shown=False))
    assert not any(f.attrs.get("mat") == "Oak" for f in wall.mesh.faces)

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
    assert len(wall.mesh.faces) == 750 * 6 + 6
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

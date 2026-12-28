# SPDX-License-Identifier: GPL-3.0-or-later
"""What the BIM tabs place and do (core/bim_place.py), against the real
engine: everything in the table is made, undone, and says why when it cannot
be."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from core import (bim_engine, bim_link, bim_place, bim_types, bim_walls,
                  calc_criteria)
from core.history import History
from core.scene import Scene
from views import engine_report

os.environ.setdefault(bim_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
pytestmark = pytest.mark.skipif(bim_engine.find_engine() is None,
                                reason="the BIM engine is not installed")

POINTS = {"point": [(20, 1)], "host": [(2, 0)], "line": [(20, 0), (28, 0)],
          "chain": [(20, 0), (24, 0)], "way": [(20, 5), (22, 5)],
          "measure": [(0, 0), (5, 0), (2, -1)],
          "path": [(20, 0), (24, 0), (24, 3)],
          "outline": [(1, 1), (3, 1), (3, 3), (1, 3)]}


@pytest.fixture
def house():
    """Four walls of 5 m round (0, 0)-(5, 5)."""
    scene = Scene()
    history = History(scene)
    for a, b in (((0, 0), (5, 0)), ((5, 0), (5, 5)), ((5, 5), (0, 5)),
                 ((0, 5), (0, 0))):
        assert history.execute(bim_walls.add_wall(a, b, 0.0))
    yield scene, history
    bim_link.close(scene)


def _plan(scene):
    return next(v["id"] for v in scene.bim.query("views_list")
                if v["category"] == "floor_plan")


def _put(house, key, points=None, **values):
    scene, history = house
    what = bim_place.PLACES[key]
    given = {o.key: o.default for o in what.options} | values
    host = None
    if what.host:
        link = scene.bim
        host = next(i for i in link.shown
                    if link.row(i)["category"] == what.host)
    if key == "note":
        given["text"] = "A note"
    view = _plan(scene) if what.drawn else None
    command = bim_place.place(what, points or POINTS[what.gesture], 0.0,
                              given, host=host, view=view)
    assert history.execute(command), (key, history.last_rejected)
    return command.result


def _do(house, name):
    scene, history = house
    command = bim_place.act(name, scene, 0.0)
    assert not isinstance(command, str), command
    assert history.execute(command), (name, history.last_rejected)
    return command.result


def _pick(house, ids):
    scene, _history = house
    scene.selection.clear()
    scene.selection.update(scene.bim.shown[i].group for i in ids)


# What works on something selected makes no element: test_form_code.py.
@pytest.mark.parametrize("key", sorted(
    k for k, what in bim_place.PLACES.items() if not what.on))
def test_each_thing_is_placed_and_undone(house, key):
    scene, history = house
    if key == "valve":
        _put(house, "pipe", [(0, 0), (4, 0)])
    before = set(scene.bim.project["elements"])
    views = len(scene.bim.query("views_list"))
    made = _put(house, key, {"interior": [(2, 2)],
                             "platform": [(0, 0), (4, 3)],
                             "callout": [(0, 0), (3, 2)]}.get(key))
    if key in ("callout", "interior"):    # what they make is a view
        assert len(scene.bim.query("views_list")) > views
    else:
        assert made and all(str(bim_link.number(i)) in scene.bim.project[
            "elements"] for i in made)
    history.undo()
    assert set(scene.bim.project["elements"]) == before


def test_columns_and_beams_come_in_the_material_chosen(house):
    link = house[0].bim
    for sort in ("Steel", "Timber", "Concrete"):
        for key in ("column", "beam"):
            i, = _put(house, key, sort=sort)
            kind = link.row(i)["type"]
            assert next(t["sort"] for t in link.project["types"]
                        if t["id"] == kind) == sort


def test_a_pipe_takes_the_system_of_its_series(house):
    link = house[0].bim
    for name, kind in (("soldável", "cold_water"), ("esgoto", "sanitary")):
        link.next["pipe"] = next(
            t["id"] for t in link.types("pipe") if bim_types.read(
                link, t["id"])["params"]["series"].endswith(
                    "SOLD" if name == "soldável" else "ESG-N"))
        i, = _put(house, "pipe")
        system = link.params(i)["derived"]["systems"][0]["id"]
        assert next(s["kind"] for s in link.query("systems_list")
                    if s["id"] == system) == kind


def test_a_frame_on_grids_with_its_footings_bars_and_marks(house):
    link = house[0].bim
    for x in (20, 24, 28):
        _put(house, "grid", [(x, -1), (x, 9)])
    for y in (0, 8):
        _put(house, "grid", [(19, y), (29, y)])
    columns = _do(house, "columns_at_grids")
    assert len(columns) == 6 and len(_do(house, "beams_on_grids")) == 7
    assert len(_do(house, "footings_under")) == 6
    # Bars come by the criteria of the project: none before them.
    scene, history = house
    assert isinstance(bim_place.act("rebar_typical", scene, 0.0), str)
    history.execute(calc_criteria.keep(scene, calc_criteria.Criteria()))
    assert len(_do(house, "rebar_typical")) > 12
    _do(house, "number_marks")
    assert {link.row(i)["mark"][:1] for i in columns} == {"P"} or {
        link.row(i)["mark"][:1] for i in columns} == {"C"}
    assert len(_do(house, "strips_under")) == 4


def test_a_column_takes_its_place_out_of_the_wall_by_itself(house):
    from core.history import DeleteGroupCommand, MoveGroupCommand
    from core.solids import solid_volume
    from PySide6.QtGui import QVector3D
    scene, history = house
    assert history.execute(bim_walls.add_wall((0, 20), (20, 20), 0.0))
    link = scene.bim
    wall = list(link.shown)[-1]

    def left():
        return round(solid_volume(link.shown[wall].group), 3)
    assert left() == 9.0                  # 20 x 0.15 x 3 m
    _put(house, "column", [(0, 20)])
    last, = _put(house, "column", [(20, 20)])
    middle, = _put(house, "column", [(10, 20)])
    # Half of each 20 cm column at the ends, all of the one between.
    assert left() == pytest.approx(9.0 - 0.45 * 0.4, abs=1e-3)
    history.execute(MoveGroupCommand(link.shown[middle].group,
                                     QVector3D(0, 3, 0)))
    assert left() == pytest.approx(9.0 - 0.45 * 0.2, abs=1e-3)
    history.execute(DeleteGroupCommand(link.shown[last].group))
    assert left() == pytest.approx(9.0 - 0.45 * 0.1, abs=1e-3)
    history.undo()
    history.undo()
    assert left() == pytest.approx(9.0 - 0.45 * 0.4, abs=1e-3)
    # The wall drawn after the column, too.
    _put(house, "column", [(0, 30)])
    assert history.execute(bim_walls.add_wall((0, 30), (20, 30), 0.0))
    wall = list(link.shown)[-1]
    assert left() == pytest.approx(9.0 - 0.45 * 0.1, abs=1e-3)


def test_what_needs_a_selection_asks_for_it(house):
    scene, _history = house
    assert isinstance(bim_place.act("tie_beams", scene, 0.0), str)
    a, b = (_put(house, "pile_cap", [(x, 0)])[0] for x in (20, 24))
    _pick(house, [a])
    assert isinstance(bim_place.act("tie_beams", scene, 0.0), str)
    _pick(house, [a, b])
    assert len(_do(house, "tie_beams")) == 1


def test_a_fixture_is_connected_and_its_pipes_are_sized(house):
    scene, _history = house
    _put(house, "pipe", [(1, 1), (4, 1)])
    _pick(house, _put(house, "fixture", [(2, 2)]))
    assert _do(house, "connect")
    single, tables = engine_report.read(scene.bim.query("mep_sizing"))
    names = [t[0] for t in tables]
    assert len(names) == 1 and single
    _title, fields, rows = tables[0]
    assert "required_mm" in fields and len(rows) >= 2
    assert all(len(row) == len(fields) for row in rows)


def test_every_word_has_its_place_and_its_icon():
    from views import ribbon_icons
    assert set(bim_place.WORDS) == set(bim_place.PLACES)
    assert set(bim_place.ACTION_WORDS) == set(bim_place.ACTIONS)
    for icon, *_rest in (*bim_place.WORDS.values(),
                         *bim_place.ACTION_WORDS.values()):
        assert (ribbon_icons.FOLDER / f"{icon}.svg").exists(), icon


def test_a_column_stands_on_the_level_chosen_and_as_high(house):
    link = house[0].bim
    ground, upper = (lv["id"] for lv in link.levels()[:2])
    one, = _put(house, "column", [(1, 1)], level=upper)
    assert link.row(one)["level"] == upper
    two, = _put(house, "column", [(1, 2)], level=ground, height=2.5)
    points = link.shown[two].points
    assert points[:, 2].max() - points[:, 2].min() == pytest.approx(2.5)
    three, = _put(house, "column", [(1, 3)])
    assert link.row(three)["level"] == ground


def test_a_wall_goes_up_to_the_level_or_the_height_chosen(house):
    scene, history = house
    made = bim_walls.add_wall((8, 0), (9, 0), 0.0, height=1.1)
    assert history.execute(made)
    points = scene.bim.shown[made.result].points
    assert points[:, 2].max() == pytest.approx(1.1)


def test_a_column_finds_the_corner_of_the_walls(house):
    from core import bim_fit
    lines = bim_fit.lines(house[0].bim, 0.0)
    assert len(lines) == 4
    got = bim_fit.fit(lines, (4.99, 0.02), (0.2, 0.2))
    assert got.point and got.at == pytest.approx((5, 0), abs=1e-3)

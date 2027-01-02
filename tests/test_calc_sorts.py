# SPDX-License-Identifier: GPL-3.0-or-later
"""What the criteria say of one sort of piece — walls, stairs, slabs with
ribs, caps — reaches its concrete, its cover and its bars in the design."""
from __future__ import annotations


import numpy as np
import pytest

from core import calc_criteria, calc_design, calc_footings, form_code
from core import nbr6118 as code
from core import rebar_check as rc
from core.calc_checks import FAIL, PASS, UNVERIFIED
from tests.test_calc_model import House, room, solved
from tests.test_calc_run import keep
from tests.test_calc_stairs import stair
from tests.test_calc_walls import basement
from tests.test_rebar_check import _set
from tests.test_steel_code import real


def told(h, **change):
    h.run(calc_criteria.keep(h.scene, calc_criteria.changed(
        calc_criteria.of(h.scene), **change)[0]))


def planned(h, kind):
    keep(h)
    whole = calc_design.read(h.scene)
    mine = [g for g in whole.groups if g.kind == kind]
    return whole, mine, calc_design.Arming(whole, mine).work()


@solved
@real
def test_the_ribs_of_a_slab_have_their_own_bars_and_cover():
    h = House(lambda link, level: room(
        link, level, ring=((0, 0), (4, 0), (4, 4), (0, 4)),
        type=form_code.slab_type(link, "waffle", {
            **form_code.sizes_of("waffle"), "fill": .16})))
    told(h, bars={"rib_low": [["CA-50", .0125]]}, cover={"ribbed": .03},
         grade={"ribbed": 30})
    _whole, (g,), plan = planned(h, "slabs")
    (f,) = g.of.fields
    assert f.concrete.grade == 30 and f.cover[0] == .03
    (_g, d), = plan.slabs
    assert {s.d for s in d.sheets if s.use == "joist" and s.face == "low"
            } == {.0125}


@solved
@real
def test_a_stair_has_its_own_cover_and_bars():
    h = stair("straight")
    told(h, cover={"stair": .035}, bars={"stair": [["CA-50", .010]]},
         grade={"stair": 35})
    _whole, (g,), plan = planned(h, "stairs")
    assert (g.of.cover, g.of.concrete.grade) == (.035, 35)
    design = next(d for some in vars(plan).values() if isinstance(some, list)
                  for d in (x[1] for x in some if isinstance(x, tuple))
                  if hasattr(d, "rods"))
    assert {r.d for r in design.rods} == {.010}


@solved
@real
def test_a_wall_has_its_bars_up_and_level():
    h = basement(door=False)
    told(h, bars={"wall_up": [["CA-50", .0125]], "wall_level": [[
        "CA-50", .008]]}, grade={"wall": 30})
    from core import calc_walls
    _whole, mine, _plan = planned(h, "walls")
    w = mine[0].of
    assert w.concrete.grade == 30
    d = calc_walls.design(w, calc_criteria.of(h.scene))
    ways = {abs(np.ptp(np.array(line)[:, 2])) > 1.0: r.d for r in d.rods
            for line in r.lines if r.use in ("up", "along")}
    assert ways == {True: .0125, False: .008}


@solved
@real
def test_what_is_said_of_one_foundation_or_of_caps_alone():
    def make(link, level):
        c = [link.run("column_create", position=(x, 0), level=level[0],
                      height=3)["id"] for x in (0, 4)]
        link.run("beam_create", start=(0, 0), end=(4, 0), level=level[1],
                 top_offset=0)
        return {"f": link.run("footings_under_columns", columns=c,
                              type=link.run("footing_type_create", width=1.4,
                                            length=1.2, thickness=.50)[
                                                "type"])}
    h = House(make)
    h.run(calc_criteria.keep_values(h.scene, "soil", pressure=200))
    c = calc_criteria.of(h.scene)
    one, two = (int(n) for n, r in h.link.project["elements"].items()
                if r["category"] == "foundation")
    h.run(calc_criteria.keep(h.scene, calc_criteria.with_piece(
        c, "foundation", one, grade=40, cover=.06)))
    _whole, mine, _plan = planned(h, "footings")
    by = {g.pieces[0]: g.of for g in mine}
    assert (by[one].concrete.grade, by[one].cover) == (40, .06)
    assert (by[two].concrete.grade, by[two].cover) == (25, .03)
    assert calc_criteria.of(h.scene).sorts == {}


@solved
@real
def test_a_class_of_the_walls_rules_their_cracks_against_earth():
    h = basement(door=False)
    told(h, exposures={"wall": 4})
    _whole, mine, _plan = planned(h, "walls")
    assert all(g.of.widest == pytest.approx(2e-4) for g in mine)


def test_a_cap_whose_stirrups_are_not_enough_says_so():
    """1 m wide it takes 7.5 cm² a metre in each face: ø 6.3 every 5 cm has
    6.2, ø 10 every 10 has 7.9."""
    from shapely.geometry import box

    from tests.test_calc_footings import cap, named
    b = cap([(-.5, 0), (.5, 0)], 620, (.30, .20), .50, .80)
    b.plan = box(-.85, -.50, .85, .50)
    for hoops, result in ((("CA-60", .005), ("CA-50", .0063)), FAIL), ((
            ("CA-50", .0063), ("CA-50", .010)), PASS):
        b.hoops = hoops
        row, = named(calc_footings.design(b, calc_criteria.Criteria()
                                          ).verdict.rows,
                     "Stirrups of the cap, in each face")
        assert row.result == result and row.limit == pytest.approx(7.5e-4)


@solved
@real
def test_the_tool_for_the_bars_of_walls_takes_theirs():
    from core import rebar_code
    from core.bim_bars import bar_sets
    h = basement(door=False)
    told(h, bars={"wall_up": [["CA-50", .0125]], "wall_level": [[
        "CA-50", .010]]})
    w = h.ids["w0"]
    h.run(rebar_code.others(h.scene, "wall_rebar_create", [w]))
    got = {abs(np.ptp(b.points[:, 2])) > 1: s.diameter
           for s in bar_sets(h.link, [w]) for b in s.bars}
    assert got == {True: .0125, False: .010}


@real
def test_the_ribs_of_a_deck_are_where_the_model_has_them():
    """Against what the engine draws, with the beams of the room under it."""
    from core import bim_members
    from tests.test_calc_model import ROOM

    def make(link, level):
        return room(link, level, type=form_code.slab_type(
            link, "deck", form_code.sizes_of("deck")))
    h = House(make, (0, 3))
    m = next(m for m in bim_members.read(h.link).all.values()
             if m.kind == "slab")
    assert m.deck["kind"] == "SteelDeck" and len(ROOM) == 4
    # Along X, 27.4 cm apart, from one side of the room to the other.
    ys = sorted(r[1] for r in m.ribs)
    assert all(r[1] == pytest.approx(r[3]) for r in m.ribs)
    assert np.diff(ys) == pytest.approx(.274, abs=2e-3) and len(ys) >= 20
    assert all(abs(r[2] - r[0]) > 3.5 for r in m.ribs)
    c = calc_criteria.of(h.scene)
    bar = _set("r", {"SlabStraight": {"top": False, "angle_deg": 0}}, [[
        (m.ribs[3][0], m.ribs[3][1], m.z[0] + .025),
        (m.ribs[3][2], m.ribs[3][3], m.z[0] + .025)]], .010)
    assert "Cover beside the sheet" in {
        r.name for r in rc._in_deck(m, [bar], c)}


@solved
@real
def test_the_report_says_what_is_of_the_walls_alone():
    from core import calc_report
    h = basement(door=False)
    told(h, grade={"wall": 35}, exposures={"wall": 3})
    whole, _mine, _plan = planned(h, "walls")
    words = calc_report._summary(whole, whole.structure, None)
    assert "concrete walls C35" in words and "concrete walls III" in words
    assert "concrete walls 4.0 cm" in words


def test_the_window_says_why_it_does_not_take_them():
    from PySide6.QtWidgets import QApplication

    from tests.test_calc_dialogs import _Views
    from views import criteria_dialog
    QApplication.instance() or QApplication([])
    h = House(lambda link, level: room(link, level), (0, 3))
    n = h.ids["v0"] if "v0" in h.ids else h.ids["c0"]
    told(h, exposure=1)
    h.run(calc_criteria.keep(h.scene, calc_criteria.with_piece(
        calc_criteria.of(h.scene), "beam", n, grade=20)))
    d = criteria_dialog.CriteriaDialog(_Views(h.scene, h.history))
    was = calc_criteria.of(h.scene).data
    d.of_program()                        # back to class II, C20 is too low
    assert "7.1" in d.wrong.text()
    assert calc_criteria.of(h.scene).data == was
    d.close()


def test_a_stirrup_of_smooth_steel_is_worth_its_strength():
    worth = calc_footings._hoop_worth
    assert worth("CA-50", .010) == code.area(.010) == worth("CA-60", .010)
    assert worth("CA-25", .010) == pytest.approx(code.area(.010) / 2)


def test_the_cover_of_a_slab_on_a_deck():
    """The mesh under the weather; a bar in a rib over and beside the
    sheet."""
    m = rc.Slab(id=1, kind="slab", group="slab", name="L1", z=(3.0, 3.14),
                boundary=np.array([(0, 0), (4, 0), (4, 3), (0, 3)]),
                deck={"fill": .075, "rib": .12, "rib_top": .18,
                      "sheet": .0008}, ribs=((0, .5, 4, .5), (0, .8, 4, .8)))
    quiet = calc_criteria.Criteria(sorts={"1": "deck"})
    c, _ = calc_criteria.changed(quiet, cover={"deck_low": .015,
                                               "deck_side": .015})
    mesh = _set("m", {"SlabStraight": {"top": True, "angle_deg": 0}}, [
        [(0, 1, 3.11), (4, 1, 3.11)]], .006)

    def rib(y, z):
        return _set("r", {"SlabStraight": {"top": False, "angle_deg": 0}}, [
            [(0, y, z), (4, y, z)]], .010)
    got = {r.name: r for r in rc._in_deck(m, [mesh, rib(.5, 3.025)], c)}
    assert got["Cover on top of the slab"].value == pytest.approx(.027)
    assert got["Cover over the sheet"].value == pytest.approx(.0192)
    half = (.12 + .06 * .025 / .075) / 2
    assert got["Cover beside the sheet"].value == pytest.approx(
        half - .005 - .0008)
    assert all(r.result == PASS for r in got.values())
    # No code gives it: until it is said nobody verifies it.
    got = {r.name: r for r in rc._in_deck(m, [rib(.5, 3.025)], quiet)}
    assert {r.result for r in got.values()} == {UNVERIFIED}
    near = {r.name: r for r in rc._in_deck(m, [rib(.555, 3.018)], c)}
    assert near["Cover over the sheet"].result == FAIL
    assert near["Cover beside the sheet"].result == FAIL
    more, _ = calc_criteria.changed(c, cover={"deck": .03, "deck_low": .025})
    worse = {r.name: r for r in rc._in_deck(m, [mesh, rib(.5, 3.025)], more)}
    assert worse["Cover on top of the slab"].result == FAIL
    assert worse["Cover over the sheet"].result == FAIL

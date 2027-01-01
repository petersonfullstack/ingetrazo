# SPDX-License-Identifier: GPL-3.0-or-later
"""The concrete in a fire (core/fire_strength.py, core/calc_fire.py): the
tables of NBR 15200, the temperatures against Annex A of EN 1992-1-2, the
examples of Almeida (UFU, 2018) and of the UFMG (2013), and every kind of
piece of a building."""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from core import (calc_criteria, calc_design, calc_fire, calc_memo, calc_report,
                  calc_run, fire_strength)
from core import nbr6118 as code
from core.calc_checks import FAIL, PASS, UNVERIFIED
from tests.test_calc_lifts import lift
from tests.test_calc_model import House, solved
from tests.test_calc_run import keep
from tests.test_steel_code import real

CA50 = code.YIELD["CA-50"]
MM = 1e-3


def mm(value):
    return pytest.approx(value * MM, abs=6e-5)


# ---- the tables ---------------------------------------------------------------------------

@pytest.mark.parametrize("minutes,b,continuous,c1", [
    (60, .19, False, 30), (60, .14, False, 37.5), (90, .245, False, 42.5),
    (120, .19, True, 45), (60, .14, True, 21.286), (30, .80, False, 15)])
def test_the_bars_of_a_beam(minutes, b, continuous, c1):
    assert fire_strength.beam(minutes, b, continuous, 2).c1 == mm(c1)


def test_the_corners_of_a_narrow_beam_are_hotter():
    assert fire_strength.beam(60, .14, False).corner == mm(47.5)
    assert fire_strength.beam(60, .25, False).corner == mm(27.273)
    assert fire_strength.beam(60, .11, False).c1 is None


def test_slabs_ribs_and_walls():
    slab = fire_strength.slab
    assert slab(90, "simple", 1.4).c1 == mm(15)
    assert slab(90, "simple", 1.6).c1 == mm(20)
    assert slab(90, "simple", 2.1).c1 == mm(30)
    assert slab(120, "continuous").size == mm(120)
    assert slab(60, "flat").size == mm(180)
    assert fire_strength.rib(60, .11, "one").c1 == mm(42.5)
    assert fire_strength.rib(60, .09, "one").c1 is None
    # Steel to spare brings the bars of a slab of one way nearer the fire.
    assert fire_strength.spare(.7, 1) == mm(7.35)
    assert fire_strength.spare(1, 1) == pytest.approx(0, abs=1e-9)
    half = fire_strength.wall(120, .525)
    assert (half.size, half.c1) == (mm(190), mm(30))
    assert fire_strength.wall(120, .75) is None
    one = fire_strength.wall(180, .35, 1)
    assert (one.size, one.c1) == (mm(180), mm(40))


@pytest.mark.parametrize("minutes,ratio,load,slender,off,b,c1,side", [
    (60, .1, .5, 50, .010, .30, .025, .250),
    (60, .1, .5, 60, .010, .30, .0325, .275),
    (60, .3, .5, 50, .010, .30, .025, .250),
    (120, .5, .3, 40, .075, .30, .025, .550),
    (120, .5, .3, 40, .0425, .30, .025, .400),
    (30, 1.0, .7, 30, .150, .30, .030, .500),
    # As of 2024, where the edition of 2012 had a softer 200 mm.
    (120, .1, .15, 40, .010, .30, .025, .250)])
def test_the_general_tables_of_columns(minutes, ratio, load, slender, off, b,
                                       c1, side):
    """By hand, from the cells of Annex E."""
    got = fire_strength.column(minutes, ratio, load, slender, off, b, c1)
    assert got.size == pytest.approx(side)


def test_what_the_tables_of_columns_do_not_reach():
    def at(ratio=.5, load=.3, slender=40, off=.02):
        return fire_strength.column(60, ratio, load, slender, off, .30, .04)
    assert at(ratio=.05) == "steel" and at(load=.8) == "load"
    assert at(slender=85) == "length" and at(off=.16) == "eccentricity"
    # Over 60 cm: no less than that, and of one as wide a study of its own.
    assert at(ratio=.1, load=.7, slender=80, off=.15).size == mm(600)
    got = fire_strength.column(90, .1, .505, 80, .0145, .58, .04)
    assert got == "side"
    assert fire_strength.column(90, .1, .505, 80, .0135, .54, .04
                                ).size > .54


def test_how_long_the_column_of_ufu_stands():
    """Almeida, Annex B: 25 x 30, six bars, 2.80 m, plaster of lime: 166
    minutes, as TQS has it."""
    got = fire_strength.stands(53.2 / 123.1, .05435, 2.80, .25, .30, .075, 6,
                               .016 * .075, .014)
    assert got.minutes == pytest.approx(166, abs=.5)
    assert fire_strength.stands(.4, .05, 2.8, .25, .30, .075, 6, .0012,
                                .039) == "eccentricity"


# ---- how hot it gets --------------------------------------------------------------------------

@pytest.mark.parametrize("minutes,read", [
    (30, {10: 500, 20: 340, 30: 230, 40: 157}),
    (60, {10: 680, 20: 515, 30: 395, 40: 300, 50: 230}),
    (90, {20: 615, 30: 497, 40: 397, 50: 320}),
    (120, {20: 690, 30: 568, 40: 470, 50: 390}),
    (180, {20: 790, 30: 680, 40: 580, 50: 492})])
def test_a_slab_gets_as_hot_as_the_eurocode_says(minutes, read):
    """EN 1992-1-2, Figure A.2, read off its curves."""
    field = fire_strength.heated(1.0, .20, "b", minutes)
    for depth, want in read.items():
        got = float(fire_strength.at(field, 0, -.10 + depth * MM)[0])
        assert got == pytest.approx(want, abs=13)


@pytest.mark.parametrize("w,h,faces,minutes,at,want", [
    (.16, .30, "lrb", 60, (40, 41), 500), (.30, .30, "lrbt", 60, (40, 38),
                                           500),
    (.30, .30, "lrbt", 90, (43, 44), 600), (.30, .30, "lrbt", 120, (62, 62),
                                            500)])
def test_a_corner_gets_as_hot_as_the_eurocode_says(w, h, faces, minutes, at,
                                                   want):
    """Figures A.4 and A.12 to A.14, where the lines are marked."""
    field = fire_strength.heated(w, h, faces, minutes)
    got = float(fire_strength.at(field, -w / 2 + at[0] * MM, -h / 2 + at[1]
                                 * MM)[0])
    assert got == pytest.approx(want, rel=.035)


def test_the_hot_section_of_ufmg(monkeypatch):
    """Example 1: 20 x 20, C25, four bars of 10 mm, 30 minutes, 300 kN bent
    both ways at once; of dry concrete, with its 0.85 and γc of 1.2: 9.89 kNm
    each way, 9.40 by its sums by hand."""
    monkeypatch.setattr(fire_strength, "DAMP", 900.0)
    fire_strength.heated.cache_clear()
    bars = [(x * .065, y * .065, code.area(.010)) for x in (-1, 1)
            for y in (-1, 1)]
    hot = fire_strength.Hot.of(code.Concrete(25), "CA-50", CA50, .20, .20,
                               bars, "lrbt", 30)
    fire_strength.heated.cache_clear()
    same = replace(hot, left=hot.left * .85 / 1.2)
    assert same.takes(300, (1, 1)) / math.sqrt(2) == pytest.approx(9.89,
                                                                   rel=.04)
    assert hot.hot.max() == pytest.approx(353, rel=.06)
    # As the code has it, without them, it takes more.
    assert hot.takes(300, (1, 1)) > same.takes(300, (1, 1))


def test_a_cold_section_is_the_one_of_every_day():
    """With the fire only just lit, the hot section is that of NBR 6118 with
    its coefficients of 1.0."""
    bars = [(x * .10, y * .16, code.area(.016)) for x in (-1, 1)
            for y in (-1, 1)]
    hot = fire_strength.Hot.of(code.Concrete(30), "CA-50", CA50, .30, .40,
                               bars, "lrbt", .001)
    plain = calc_fire.cs.Cut.rectangle(code.Concrete(30, 1.0), CA50, .30,
                                       .40, bars)
    for n in (0, 800, 2000):
        # No 0.85 in the hot one.
        part = hot.takes(n, (0, 1)) / plain.takes(n, (0, 1))
        assert 1.0 <= part < (1.10 if n < 1000 else 1.45)


def test_what_a_strip_takes():
    """Cold, the hand: T·(d − T / 2·fck)."""
    field = fire_strength.heated(1.0, .12, "b", .001)
    pull = 5e-4 * CA50
    got = calc_fire.strip(code.Concrete(25), .12, .095, pull, field, False)
    assert got == pytest.approx(pull * (.095 - pull / 25e3 / 2), rel=.01)


# ---- a column by itself ------------------------------------------------------------------------

def burnt(size, n, foot, long, many=(2, 2), d=.016, minutes=60, cover=.03,
          **more):
    one = lift(size, n, foot, (0, 0), long, cover=cover)
    for k, v in {"calm": np.array([True]), "sways": 1.0, **more}.items():
        setattr(one, k, v)
    from core.calc_lifts import Arm, stands
    bars = stands(one, Arm("CA-50", d, many))
    return calc_fire.column(one, bars, "CA-50", calc_fire.Fire(minutes))


def test_a_column_by_each_method():
    (row,) = burnt((.30, .30), 900, (0, 0), 2.8)
    assert row.name == calc_fire.STANDS and row.result == PASS
    assert row.value > 60
    # Bent more than the formula reaches: Annex E, which asks for 22 cm.
    (row,) = burnt((.19, .40), 500, (20, 0), 2.8, (2, 3))
    assert row.name == calc_fire.SIDE and row.result == FAIL
    assert row.limit == pytest.approx(.2206, abs=1e-3)
    assert "0.15 of the side" in row.note
    (row,) = burnt((.19, .40), 1000, (20, 0), 2.8, (2, 3), minutes=120)
    assert row.name == calc_fire.STANDS and row.result == FAIL
    assert "no less than" in row.note
    # A wall: Table 13.
    (row,) = burnt((.20, 1.20), 900, (0, 0), 2.8, (2, 8), .0125)
    assert "Table 13" in row.clause and row.result == PASS


def test_the_hot_section_is_not_of_columns():
    """8.3.1 as of 2024: what 8.3.2 and Annex E do not reach is not verified;
    one that is pulled is a tie."""
    for row, why in ((burnt((.30, .30), 60, (25, 0), 2.8), "half of the"),
                     (burnt((.30, .30), 900, (0, 0), 2.8, sways=1.4), "γz")):
        assert [c.result for c in row] == [UNVERIFIED]
        assert why in row[0].note and "8.4" in row[0].note
    (row,) = burnt((.30, .30), -100, (0, 0), 2.8)
    assert row.name == calc_fire.HOT and row.result == PASS
    assert "8.3.1" in row.clause


def test_what_one_combination_refuses_is_not_hidden_by_another():
    """19 x 40: 500 kN and 20 kNm ask for 22 cm; 60 kN and 7 kNm are out of
    the reach of the tables."""
    from core.calc_lifts import Arm, stands
    one = lift((.19, .40), 500, (20, 0), (0, 0), 2.8, cover=.03)
    for n, m in (((500., 60.), (20, 7)), ((60., 500.), (7, 20))):
        one.n, one.names = np.array(n), ["N1", "N2"]
        one.ends = np.array([[[v, 0], [0, 0]] for v in m], float)
        one.shear, one.twist = np.zeros((2, 2)), np.zeros(2)
        one.calm, one.told = np.ones(2, bool), None
        (row,) = calc_fire.column(one, stands(one, Arm("CA-50", .016, (2, 3))
                                              ), "CA-50", calc_fire.Fire(60))
        assert row.result == FAIL and row.limit == pytest.approx(.2206,
                                                                 abs=1e-3)


def test_a_wall_of_a_stack_in_table_13():
    """Its top is held; γz is not of this table; slender ties are ties."""
    one = lift((.20, 1.20), 900, (0, 0), (0, 0), 2.8, cover=.03, why="free")
    one.calm = np.array([True])
    from core.calc_lifts import Arm, stands
    bars = stands(one, Arm("CA-50", .0125, (2, 8)))
    (row,) = calc_fire.column(one, bars, "CA-50", calc_fire.Fire(60))
    assert row.result == UNVERIFIED and "no slab holds" in row.note
    (row,) = burnt((.20, 1.20), 900, (0, 0), 2.8, (2, 8), .0125, sways=1.35)
    assert row.result == PASS and "Table 13" in row.clause
    assert fire_strength.wall(60, .7015).size == mm(140)
    (row,) = burnt((.15, .15), -100, (0, 0), 4.5, d=.0125)
    assert row.name == calc_fire.HOT and row.result == PASS


def test_the_web_of_a_beam_by_the_hot_section():
    """8.2.2: 14 cm at 180 minutes where the floors keep the fire in."""
    from types import SimpleNamespace

    from core.calc_beams import Rod
    x = np.linspace(0, 6, 61)
    span = SimpleNamespace(a=0, b=6, middle=3, left=None, right=None,
                           held=True)
    run = SimpleNamespace(
        width=np.full(61, .12), height=np.full(61, .50), x=x, spans=[span],
        above=(np.full(61, .12), np.full(61, .10)), at=lambda v: 30,
        under=(np.zeros(61), np.zeros(61)),
        concrete=code.Concrete(25), calm=np.array([True]),
        m=np.sin(x / 6 * math.pi)[None] * .5, n=np.zeros((1, 61)))
    rods = [Rod(v, .055, 0, 6, (0, 0), .016, "CA-50") for v in (-.02, .02)]
    works = np.full(61, 2 * code.area(.016))
    rows = [calc_fire._span(run, rods, span, 30, calc_fire.Fire(
        180, parts), works, works) for parts in (True, False)]
    assert rows[0].name == calc_fire.THICK and rows[0].result == FAIL
    assert rows[0].limit == mm(140) and rows[1].name == calc_fire.HOT
    # 1 cm of plaster on each side is of its width; with no slab it parts
    # nothing from nothing.
    f = calc_fire.Fire(180, True, .01)
    assert calc_fire._span(run, rods, span, 30, f, works, works
                           ).name == calc_fire.HOT
    run.above = (np.full(61, .12), np.zeros(61))
    assert calc_fire._span(run, rods, span, 30, calc_fire.Fire(180), works,
                           works).name == calc_fire.HOT


def test_a_lift_between_two_storeys_is_half_as_long():
    (alone,) = burnt((.30, .30), 900, (0, 0), 2.8)
    (between,) = burnt((.30, .30), 900, (0, 0), 2.8, place="between")
    (swaying,) = burnt((.30, .30), 900, (0, 0), 2.8, place="between",
                       sways=1.2)
    assert between.value > alone.value
    assert swaying.value == pytest.approx(alone.value)


def test_the_wind_is_left_out():
    one = lift((.30, .30), 900, (0, 0), (0, 0), 2.8, cover=.03)
    one.n = np.array([900.0, 1500.0])
    one.ends = np.zeros((2, 2, 2))
    one.shear, one.twist = np.zeros((2, 2)), np.zeros(2)
    one.names, one.calm = ["N1", "V1"], np.array([True, False])
    from core.calc_lifts import Arm, stands
    bars = stands(one, Arm("CA-50", .016, (2, 2)))
    (row,) = calc_fire.column(one, bars, "CA-50", calc_fire.Fire(60))
    (same,) = burnt((.30, .30), 900, (0, 0), 2.8)
    assert row.value == pytest.approx(same.value, rel=1e-3)


# ---- a building ----------------------------------------------------------------------------------

def asked(h, **fire):
    """The building with that fire in its criteria, read again."""
    c = calc_criteria.of(h.scene)
    h.run(calc_criteria.keep(h.scene, calc_criteria.changed(c, fire=fire)[0]))
    return calc_design.read(h.scene)


def hot(whole, kind):
    return [(g.name, c) for g in whole.groups if g.kind == kind
            for rows in whole.look(g).checks.values() for c in rows
            if c.name in calc_fire.NAMES]


def armed(make, *kinds) -> House:
    h = House(make) if callable(make) else make
    if getattr(h.scene, "calc_results", None) is None:
        keep(h)
    whole = calc_design.read(h.scene)
    h.run(calc_design.put(h.scene, whole, calc_design.Arming(whole, [
        g for g in whole.groups if not kinds or g.kind in kinds]).work()))
    return h


@pytest.fixture(scope="module")
def built():
    from tests.test_calc_design import two_rooms
    return armed(two_rooms)


@real
@solved
def test_nothing_is_said_until_the_time_is_given(built):
    whole = calc_design.read(built.scene)
    assert whole.criteria["fire"]["time"] is None
    assert not [r for k in ("beams", "columns", "slabs")
                for r in hot(whole, k)]
    page = calc_memo.of(whole, whole.groups[0])
    assert "Fire is not verified." in page
    s, answer, _late = calc_run.answer_of(built.scene)
    assert "was not given" in calc_report.report(whole, s, answer,
                                                 ("summary",))


@real
@solved
def test_a_building_in_a_fire(built):
    whole = asked(built, time=60)
    for kind in ("beams", "slabs"):
        rows = hot(whole, kind)
        assert rows and all(c.result == PASS for _n, c in rows), rows
    # Light and bent, its columns are off by more than 8.3.2 takes: those
    # below need more than 19 cm, those above are out of Annex E too.
    rows = [c for _n, c in hot(whole, "columns")]
    assert {(c.name, c.result) for c in rows} == {
        (calc_fire.SIDE, FAIL), (calc_fire.HOT, UNVERIFIED)}
    assert "Fire is not verified." not in calc_memo.of(whole, whole.groups[0])
    whole = asked(built, time=120)
    assert any(c.result == FAIL for _n, c in hot(whole, "beams"))
    thick = [c for _n, c in hot(whole, "slabs") if c.name == calc_fire.THICK]
    assert all(c.result == FAIL and c.limit == mm(120) for c in thick)
    # A slab of 10 cm with 2 cm of mortar over it keeps the fire below.
    whole = asked(built, floor=.02)
    assert all(c.result == PASS for _n, c in hot(whole, "slabs"))
    # Plaster takes the bars of the beams away from the fire.
    worst = max(c.used for _n, c in hot(whole, "beams"))
    whole = asked(built, plaster={"beam": .02, "column": 0, "slab": 0})
    assert max(c.used for _n, c in hot(whole, "beams")) < .8 * worst
    asked(built, time=None, floor=0.0, plaster={"beam": 0, "column": 0,
                                                "slab": 0})


@real
@solved
def test_a_piece_may_have_a_time_of_its_own(built):
    n = built.ids["a1"]
    c = calc_criteria.changed(calc_criteria.of(built.scene),
                              fire={"time": 30})[0]
    built.run(calc_criteria.keep(built.scene, calc_criteria.with_piece(
        c, "beam", n, fire=90)))
    whole = calc_design.read(built.scene)
    times = {c.note.split(" · ")[0] for g in whole.groups if n in g.pieces
             for c in whole.look(g).checks[n] if c.name in calc_fire.NAMES}
    assert times == {"TRRF 90 min"}
    with pytest.raises(calc_criteria.Refused):
        calc_criteria.changed(c, fire={"time": 45})
    asked(built, time=None)


@real
@solved
def test_a_slab_on_columns():
    from tests.test_calc_slabs import on_columns
    h = armed(on_columns, "slabs")
    rows = hot(asked(h, time=60), "slabs")
    assert {c.name for _n, c in rows} == {calc_fire.THICK, calc_fire.AXIS}
    assert all("Table 8" in c.clause and c.result == PASS for _n, c in rows)


@real
@solved
@pytest.mark.parametrize("sort,sizes,table", [
    ("waffle", {"solid_column": 1.2, "fill": .28}, "Table 9"),
    ("clay", {"fill": .16}, "Table 6")])
def test_a_floor_of_ribs(sort, sizes, table):
    from core import form_code
    from tests.test_calc_model import room
    long = 7 if sort == "waffle" else 4

    def make(link, level):
        kind = form_code.slab_type(link, sort, {
            **form_code.sizes_of(sort), **sizes})
        return room(link, level, ring=((0, 0), (long, 0), (long, long),
                                       (0, long)), type=kind)
    h = armed(make, "slabs")
    rows = hot(asked(h, time=30), "slabs")
    thick = [c for _n, c in rows if c.name == calc_fire.THICK]
    assert thick and all(table in c.clause for c in thick)
    other = [c for _n, c in rows if c.name != calc_fire.THICK]
    assert other and all(c.result == PASS for c in other), other
    # What is hotter takes less.
    late = [c for _n, c in hot(asked(h, time=120), "slabs")
            if c.name == calc_fire.HOT]
    assert late and max(c.used for c in late) > 1


@real
@solved
def test_a_stair_and_the_walls_of_a_basement():
    from tests.test_calc_stairs import stair
    from tests.test_calc_walls import basement
    h = armed(stair("straight_landing", waist=.15), "stairs")
    (_n, row), = hot(asked(h, time=60), "stairs")
    assert row.result == PASS
    (_n, late), = hot(asked(h, time=180), "stairs")
    assert late.name == calc_fire.HOT and late.used > 1
    h = armed(basement(floor=True))
    # Only what is under the ground is asked to stand as long.
    whole = asked(h, time=30, below=120)
    rows = hot(whole, "walls")
    assert len({n for n, _c in rows}) == 4
    assert all(c.note.startswith("TRRF 120") for _n, c in rows)
    assert all(c.used < 1.5 for _n, c in rows)
    slab = [c for _n, c in hot(whole, "slabs")]
    assert slab and all(c.note.startswith("TRRF 120") for c in slab)
    wall = next(g.of for g in whole.groups if g.kind == "walls")
    assert sorted(wall.heated) == [False, True]


def test_exempt_is_not_verified():
    c = calc_criteria.changed(calc_criteria.Criteria(), fire={"time": 0})[0]
    assert calc_fire.of(c, "beam", 1) is None
    assert "exempt" in calc_fire.words(c)
    c = calc_criteria.changed(c, fire={"time": 60, "below": 90})[0]
    assert calc_fire.of(c, "beam", 1, True).minutes == 90
    assert calc_fire.of(c, "beam", 1).minutes == 60
    lime = calc_criteria.changed(c, fire={"mortar": "lime", "plaster": {
        "beam": .015, "column": 0, "slab": 0}})[0]
    assert calc_fire.of(lime, "beam", 1).plaster == pytest.approx(.01005)
    gypsum = calc_criteria.changed(lime, fire={"mortar": "gypsum"})[0]
    assert calc_fire.of(gypsum, "beam", 1).plaster == pytest.approx(.0375)


@real
@solved
def test_the_adjustment_makes_it_stand():
    """A slab that is thick enough for every day is not for two hours."""
    from core import calc_adjust
    from tests.test_calc_adjust import house
    h = house((.20, .30), (.20, .40), .10)
    c = calc_criteria.changed(calc_criteria.of(h.scene), fire={"time": 120})[0]
    h.run(calc_criteria.keep(h.scene, c))
    twin, history = calc_adjust.copied(h.scene)
    got = calc_adjust.Adjusting(twin, history, kinds=("slab",)).work()
    (slab,) = got.cases
    assert slab.first > 1 and slab.size[0] == pytest.approx(.12)


# ---- what the review found --------------------------------------------------------------------

def test_a_column_bent_both_ways_goes_by_both():
    """35 x 35, 800 kN, 12 cm off each way: 17 cm in all."""
    one = lift((.35, .35), 800, (96, 96), (96, 96), 2.8, cover=.035)
    one.calm = np.array([True])
    from core.calc_lifts import Arm, stands
    rows = calc_fire.column(one, stands(one, Arm("CA-50", .020, (3, 3))),
                            "CA-50", calc_fire.Fire(120))
    assert rows[0].limit > .39 and rows[0].result == FAIL
    # 4.4 cm each way is 6.2 cm, over 0.15 of 30 cm.
    rows = burnt((.30, .30), 900, (40, 40), 2.8)
    assert all(c.name != calc_fire.STANDS for c in rows)


def test_bars_on_two_sides_alone_are_not_even():
    """E.2: 2 % and over, 90 minutes and over."""
    got = np.array([(x, y, 3.14e-4) for x in (-.10, .10)
                    for y in np.linspace(-.25, .25, 6)])
    assert not calc_fire.even(got)
    more = np.array([*got, (0, -.25, 3.14e-4), (0, .25, 3.14e-4)])
    assert calc_fire.even(more)


def test_a_pulled_beam_takes_less():
    from types import SimpleNamespace

    from core.calc_beams import Rod
    rods = [Rod(v, z, 0, 6, (0, 0), .016, "CA-50")
            for v in (-.06, .06) for z in (.045, .455)]
    x = np.linspace(0, 6, 61)
    run = SimpleNamespace(
        width=np.full(61, .20), height=np.full(61, .50), x=x,
        above=(np.full(61, .20), np.zeros(61)),
        concrete=code.Concrete(25))
    f = calc_fire.Fire(60)
    steel = 2 * code.area(.016)
    alone = calc_fire._beam_used(run, rods, 30, f, True, "lrb", steel, 50.0,
                                 0.0)
    pulled = calc_fire._beam_used(run, rods, 30, f, True, "lrb", steel, 50.0,
                                  100.0)
    assert pulled > 1.15 * alone


def test_what_the_report_says_of_the_fire():
    def said(**fire):
        return calc_fire.words(calc_criteria.changed(
            calc_criteria.Criteria(), fire=fire)[0])
    assert "was not given" in said()
    only = said(below=60)
    assert "under the ground, 60 min" in only and "was not given" in only
    assert "under the ground, exempt" in said(time=60, below=0)
    assert "one storey" in said(time=60) != said(time=60, parts=False)
    c = calc_criteria.changed(calc_criteria.Criteria(), fire={"time": 60})[0]
    c = calc_criteria.with_piece(c, "beam", 7, fire=0)
    c = calc_criteria.with_piece(c, "beam", 9, fire=120)
    assert "[7] exempt" in calc_fire.words(c)
    assert "[9] 120 min" in calc_fire.words(c)


def test_the_edition_is_told():
    assert "2024" in fire_strength.EDITION


def test_half_and_a_quarter_are_as_the_whole():
    """By symmetry, and the same as without it."""
    for faces in ("lrbt", "lrb"):
        x, y, q = fire_strength.heated(.20, .30, faces, 60)
        assert np.allclose(q, q[:, ::-1]) and q.shape == (len(y), len(x))
        assert np.allclose(x, -x[::-1]) and np.allclose(np.diff(x), x[1]
                                                        - x[0])
    x, y, q = fire_strength.heated(.20, .30, "lrbt", 60)
    assert np.allclose(q, q[::-1])


@real
@solved
def test_a_deck_a_beam_on_a_wall_and_the_mesh_of_a_topping():
    from types import SimpleNamespace
    deck = SimpleNamespace(why="", deck=object(), joists=[])
    (row,) = calc_fire.slab(None, deck, [], calc_fire.Fire(60))
    assert row.result == UNVERIFIED
    on = SimpleNamespace(wall=True, spans=[SimpleNamespace(middle=1.0)],
                         fires={3: calc_fire.Fire(60)}, stretch=lambda x:
                         SimpleNamespace(member=SimpleNamespace(id=3)))
    ((_x, row),) = calc_fire.beam(on, [])
    assert row.result == UNVERIFIED


@real
@solved
def test_the_mesh_of_a_topping():
    from core import form_code
    from tests.test_calc_model import room

    def make(link, level):
        kind = form_code.slab_type(link, "clay", {
            **form_code.sizes_of("clay"), "fill": .16})
        return room(link, level, ring=((0, 0), (4, 0), (4, 4), (0, 4)),
                    type=kind)
    h = armed(make, "slabs")
    rows = [c for _n, c in hot(asked(h, time=30), "slabs")
            if c.name == calc_fire.MESH]
    assert rows and all(c.result in (PASS, FAIL) for c in rows)


@real
@solved
def test_long_bars_on_top_for_a_long_fire(built):
    """Figure 9: as far as 0.3 of the span, a quarter of them still there."""
    from core import calc_beams
    whole = calc_design.read(built.scene)
    g = next(q for q in whole.groups if q.kind == "beams"
             and len(q.of.spans) > 1)
    run, span = g.of, g.of.spans[0]
    j = run.at(span.b)
    full = np.full(len(run.x), 1e-2)
    assert calc_fire._support_steel(run, [], span, j, 1, full)
    short = np.where(np.abs(run.x - span.b) < .1 * (span.b - span.a), full,
                     0.0)
    assert not calc_fire._support_steel(run, [], span, j, 1, short)
    assert calc_beams.worth(run, [], False).max() == 0


def test_a_wall_that_is_mostly_pressed_goes_by_table_13():
    """20 cm, 3 m high, 800 kN on a metre, 10 mm at 15 cm on both faces;
    bent instead, it goes by its hot section."""
    from core import calc_walls
    from tests.test_calc_walls import bare

    def row(minutes, heated=(True, True), **forces):
        w = bare(**forces)
        w.heated, w.calm = heated, np.array([True])
        rods = [r for off in (.06, -.06) for r in calc_walls._run(
            w, w.parts[0], "up", off, "CA-50", .010, .15, .45, "up", None)]
        (got,) = calc_fire.wall(w, rods, calc_fire.Fire(minutes))
        return w, got
    w, got = row(120, n=800)
    assert "Table 13" in got.clause and got.result == PASS
    mu = float(got.note.split("μfi = ")[1].replace(",", "."))
    # NRd of the strip with what it leans: by hand, N and M to its contour.
    _s, more, least = calc_walls.leans(w, w.parts[0])
    steel = code.area(.010) / .15 / 4
    cut = calc_fire.cs.Cut.rectangle(w.concrete, code.fyd("CA-50"), 1.0, .20, [
        (x, y, steel) for x in (-.375, -.125, .125, .375)
        for y in (-.058, .058)])
    top = 800 / calc_fire._times(cut, np.array([800.0]), np.zeros(1),
                                 np.array([float((least + more).max())]))
    assert mu == pytest.approx(.7 * top / 800, rel=.05)
    # One face heated asks for less.
    _w, one = row(120, (True, False), n=800)
    assert one.limit < got.limit or one.used < got.used
    assert row(180, n=800)[1].result == FAIL
    _w, bent = row(60, (False, True), moment=20, n=50)
    assert bent.name == calc_fire.HOT and "8.3.1" in bent.clause
    w.calm = np.array([False])
    assert calc_fire.wall(w, [], calc_fire.Fire(60))[0].result == UNVERIFIED


def test_a_wall_lightly_pressed_or_pulled_in_part():
    """12 cm, 90 minutes: Table 13 asks for 14 however little presses it, and
    the wind does not make it a bent one; what pulls a stretch of it goes by
    the hot section too; and which face has more steel counts."""
    from core import calc_walls
    from tests.test_calc_walls import bare

    def made(t=.20, left=(.010, .15), right=(.010, .15), **forces):
        w = bare(t=t, **forces)
        w.heated, w.calm = (True, True), np.array([True])
        off = t / 2 - .04
        return w, [r for z, (d, a) in ((off, left), (-off, right))
                   for r in calc_walls._run(w, w.parts[0], "up", z, "CA-50",
                                            d, a, .45, "up", None)]
    w, rods = made(.12, n=100)
    (row,) = calc_fire.wall(w, rods, calc_fire.Fire(90))
    assert row.result == FAIL and row.limit == mm(140)
    # With the wind it bends; a fire has none.
    part = w.parts[0]
    part.f = np.concatenate([part.f, part.f])
    part.f[1, :, 1] = 10
    part.names, w.calm = ["N1", "V1"], np.array([True, False])
    (row,) = calc_fire.wall(w, rods, calc_fire.Fire(90))
    assert row.result == FAIL and row.limit == mm(140)
    w, rods = made(n=400)
    w.parts[0].f[0, w.parts[0].at[:, 0] > 2.9, 6] = 440
    pressed, pulled = calc_fire.wall(w, rods, calc_fire.Fire(120))
    assert pressed.result == PASS and "Table 13" in pressed.clause
    assert pulled.name == calc_fire.HOT and pulled.result == FAIL

    def mu(moment):
        w, rods = made(.14, right=(.016, .10), n=350, moment=moment)
        part = w.parts[0]
        row = calc_fire._part(w, part, calc_walls.mats(w, rods, part),
                              calc_fire.Fire(60), "tb")
        return float(row.note.split("μfi = ")[1].replace(",", "."))
    assert mu(18) > 1.2 * mu(-18)

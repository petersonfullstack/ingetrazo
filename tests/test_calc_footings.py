# SPDX-License-Identifier: GPL-3.0-or-later
"""Foundations held against what stands on them and given their bars
(core/calc_footings.py): the worked examples of P. S. Bastos (*Sapatas*, 2023,
and *Blocos de Fundação*, 2023) through the whole of it, and the foundations
of a building."""
from __future__ import annotations

import math

import numpy as np
import pytest
import shapely
from shapely.geometry import Point, Polygon, box

from core import (bim_link, calc_criteria, calc_design, calc_footings,
                  calc_run, calc_slabs, calc_strips, form_code, rebar_check)
from core.calc_checks import FAIL, FORCE, PASS, UNVERIFIED
from core.calc_footings import Base, Pile, Post
from core.nbr6118 import Concrete
from tests.test_calc_beams import solved
from tests.test_calc_model import House, solid
from tests.test_calc_run import keep
from tests.test_steel_code import real

CM2 = 1e-4


def post(n, side, at=(0, 0), m=(0, 0), h=(0, 0), name="P1", piece=1) -> Post:
    a, b = side
    x, y = at
    f = np.array([[*h, n, *m]], float)
    turn = np.array([(sx * (a / 2 - .04), sy * (b / 2 - .04), .016)
                     for sx in (-1, 1) for sy in (-1, 1)])
    turn[:, :2] += at
    return Post(piece, name, box(x - a / 2, y - b / 2, x + a / 2, y + b / 2),
                1.4 * f, f, .8 * n, turn, "CA-50", 0.0, Concrete(25),
                asked=.7)


def base(posts, plan, h, *, grade=25, cover=.04, edge=None, **more) -> Base:
    if not isinstance(plan, Polygon):
        a, b = plan
        plan = box(-a / 2, -b / 2, a / 2, b / 2)
    soil = more.pop("soil", {"pressure": 260})
    return Base(more.pop("kind", "footing"), "S1", (9,), plan, (-h, 0.0),
                edge or h, posts, ["N1"], np.array([False]), Concrete(grade),
                cover, soil, 0.0, .019, **more)


def named(rows, name):
    return [c for c in rows if c.name == name]


def test_a_footing_in_the_middle():
    """Example 1: 1,250 kN on 265 by 205, 70 high."""
    b = base([post(1250, (.80, .20))], (2.65, 2.05), .70, edge=.25)
    d = calc_footings.design(b, calc_criteria.Criteria())
    assert not d.verdict.fails
    along, across = (d.verdict.told[k] for k in ("along", "across"))
    assert (along.m_low, across.m_low) == pytest.approx((360.5, 389.2),
                                                        rel=2e-3)
    assert along.low / CM2 == pytest.approx(15.01, rel=.02)
    assert across.low / CM2 == pytest.approx(16.20, rel=.03)
    row, = named(d.verdict.rows, "Struts at the face of the column")
    assert row.value == pytest.approx(4340, rel=2e-3)
    assert row.limit == pytest.approx(1350, rel=.02)
    on, = named(d.verdict.rows, "Pressure on the ground")
    # With its own weight, never under 5 % of the permanent load (5.6).
    own = max(b.weight, .05 * .8 * 1250)
    assert on.value == pytest.approx((1250 + own) / (2.65 * 2.05))
    # 20 ø 10 each way in the book.
    kg = sum(r.kg for r in d.rods if r.use == "mesh")
    assert 60 < kg < 100


def test_a_footing_with_a_moment():
    """Example 3: 1,600 kN and 100 kNm on 300 by 220."""
    b = base([post(1600, (1.0, .20), m=(100, 0))], (3.0, 2.2), .80, edge=.30,
             soil={"pressure": 300})
    d = calc_footings.design(b, calc_criteria.Criteria())
    assert d.verdict.told["along"].m_low == pytest.approx(540.6, rel=5e-3)
    assert d.verdict.told["across"].m_low == pytest.approx(540.1, rel=5e-3)
    assert not d.verdict.fails


def test_a_footing_too_small_is_told():
    b = base([post(1250, (.80, .20))], (1.6, 1.4), .50)
    rows = calc_footings.design(b, calc_criteria.Criteria()).verdict.rows
    assert named(rows, "Pressure on the ground")[0].result == FAIL
    away = base([post(200, (.30, .20), m=(150, 0))], (1.2, 1.2), .50)
    rows = calc_footings.design(away, calc_criteria.Criteria()).verdict.rows
    assert named(rows, "The footing turns over")[0].result == FAIL


def test_without_the_report_of_the_ground_nothing_is_supposed():
    b = base([post(1250, (.80, .20), h=(20, 0))], (2.65, 2.05), .70, soil={})
    rows = calc_footings.design(b, calc_criteria.Criteria()).verdict.rows
    for name in ("Pressure on the ground", "Sliding"):
        assert named(rows, name)[0].result == UNVERIFIED


def test_the_wind_lets_the_ground_take_more():
    b = base([post(1250, (.80, .20))], (2.45, 1.85), .70)
    calm = calc_footings.verify(b, [])
    b.windy = np.array([True])
    windy = calc_footings.verify(b, [])
    a, w = (named(v.rows, "Pressure on the ground")[0] for v in (calm,
                                                                windy))
    assert w.limit == pytest.approx(1.15 * a.limit)
    # A tower up high, as its engineer says (6.3.2).
    b.soil = {**b.soil, "gust": 1.30}
    high, = named(calc_footings.verify(b, []).rows, "Pressure on the ground")
    assert high.limit == pytest.approx(1.30 * a.limit)
    assert (a.result, w.result) == (FAIL, PASS)


def test_sliding_and_turning_over():
    b = base([post(300, (.30, .30), h=(40, 0))], (1.6, 1.6), .50, soil={
        "pressure": 300, "friction": .5})
    rows = calc_footings.verify(b, []).rows
    slide, = named(rows, "Sliding")
    held = (300 + max(b.weight, .05 * 240)) / 1.2
    assert slide.limit == pytest.approx(held * .5 / 1.4)
    assert slide.value == pytest.approx(56)
    turn, = named(rows, "Turning over")
    assert turn.value == pytest.approx(1.4 * 40 * .5 / (held * .8))


def test_a_flexible_footing_against_punching():
    """Example 5: the footing of example 3 with 60 cm."""
    b = base([post(1600, (1.0, .20), m=(100, 0))], (3.0, 2.2), .60, edge=.30,
             soil={"pressure": 300})
    rows = calc_footings.design(b, calc_criteria.Criteria()).verdict.rows
    assert named(rows, "The footing is flexible")
    punch, = named(rows, "Punching of the footing")
    # 291.3 kN on 8.683 m, and 0.8·140 kNm on Wp at 1.00 m from the column,
    # 8.24 m²: the book takes Wp at twice as far and has 153.
    assert punch.limit == pytest.approx(291.3 / (8.683 * .25) + .8 * 140 / (
        8.24 * .25), rel=.01)
    assert named(rows, "Shear of the footing without stirrups")


def test_a_footing_under_two_columns():
    """Example 9: 900 and 1,560 kN 6.10 m apart on 8.10 by 2.10."""
    b = base([post(900, (.30, .45), at=(-3.875, 0)), post(
        1560, (.40, .40), at=(2.225, 0), name="P2", piece=2)], (8.10, 2.10),
        .85, grade=20, soil={"pressure": 191.5})
    d = calc_footings.design(b, calc_criteria.Criteria())
    along = d.verdict.told["along"]
    assert along.m_high == pytest.approx(1646.5, rel=.02)
    top, = named(d.verdict.rows, "Top steel of the footing")
    assert top.result == PASS and top.limit / CM2 == pytest.approx(
        49.39, rel=.03)
    # Across it at the second column: 375.8 kNm from its axis in the book.
    strips = {p.name: need for p, _lo, _hi, need in calc_footings.bands_of(
        b, d.verdict.told["across"])}
    d_across = d.verdict.told["across"].d
    assert strips["P2"] * .85 * d_across * 500e3 / 1.15 == pytest.approx(
        375.8, rel=5e-3)
    hoops, = named(d.verdict.rows, "Stirrups of the footing")
    assert hoops.limit / CM2 == pytest.approx(18.56, rel=.01)
    assert not d.verdict.fails


def test_a_footing_at_the_boundary():
    """Example 8: 550 kN, the inner column 4 m away with 850."""
    first = post(550, (.30, .20), at=(.175, 0))
    inner = post(850, (.30, .30), at=(4.175, 0), name="P2", piece=2)
    plan = box(0, -1.30, 1.35, 1.30)
    b = base([first], plan, .75, grade=20, soil={"pressure": 200},
             kind="strap")
    b.straps = [(7, (.1, 0), (4.175, 0), .35, .75, inner, None)]
    x, v, m = calc_footings.strap_forces(b, b.straps[0])
    # The book leaves out the 2.5 cm to the boundary: 410.3 and 242.34.
    p = 628.57 / 1.35
    assert v.min() == pytest.approx(-1.4 * (550 - .325 * p), rel=1e-3)
    far = 550 / p
    assert m.min() == pytest.approx(1.4 * (p * far ** 2 / 2 - 550 * (
        far - .175)), rel=2e-3)
    assert m.min() == pytest.approx(-1.4 * 242.34, rel=.06)
    d = calc_footings.design(b, calc_criteria.Criteria())
    top, = named(d.verdict.rows, "Top steel of the strap beam")
    assert top.limit / CM2 == pytest.approx(12.12, rel=.07)
    hoops = named(d.verdict.rows, "Stirrups of the strap beam")
    assert hoops[0].limit / CM2 == pytest.approx(14.97, rel=.08)
    assert not d.verdict.fails
    # What is on the ground is N1·z/(z - e), with the weight of it.
    on, = named(d.verdict.rows, "Pressure on the ground")
    assert on.value == pytest.approx((628.6 + b.weight) / plan.area, rel=5e-3)


def test_a_footing_in_the_corner():
    """Two strap beams share what leans it, each its own way; what they lift
    of an inner column that brings little is held by its footing."""
    first = post(400, (.30, .30), at=(.15, .15))
    right = post(500, (.30, .30), at=(4.15, .15), name="P2", piece=2)
    up = post(20, (.30, .30), at=(.15, 5.15), name="P3", piece=3)
    plan = box(0, 0, 1.60, 1.60)
    b = base([first], plan, .60, soil={"pressure": 250}, kind="strap")
    inner = base([up], box(-.35, 4.65, .65, 5.65), .40)
    b.straps = [(7, (.8, .15), (4.15, .15), .30, .60, right, None),
                (8, (.15, .8), (.15, 5.15), .30, .60, up, inner)]
    along, across = calc_footings._brought(b, "rare")[0]
    assert along == pytest.approx(400 * .65 / (4 - .65))
    assert across == pytest.approx(400 * .65 / (5 - .65))
    rows = calc_footings.design(b, calc_criteria.Criteria()).verdict.rows
    ground, = named(rows, "Pressure on the ground")
    assert ground.value == pytest.approx(
        (400 + along + across + b.weight) / 2.56, rel=5e-3)
    # Each beam bends by its own share: the ground against the column.
    for strap, more, lever in zip(b.straps, (along, across), (4, 5)):
        x, v, _m = calc_footings.strap_forces(b, strap)
        assert abs(v[0, x > 1.7]).max() == pytest.approx(1.4 * more, rel=.01)
    held, = named(rows, "The inner footing holds what lifts it")
    assert held.limit == pytest.approx(1.4 * (across - 20), rel=1e-3)
    assert held.result == FAIL


def cap(piles, n, side, h, spacing, size=.30, m=(0, 0), grade=25, embed=.05,
        kind="PrecastDriven", **more) -> Base:
    at = np.array(piles, float) * spacing
    plan = Polygon(np.array(Polygon(at).convex_hull.buffer(
        size / 2 + .20, join_style="mitre").exterior.coords)) if len(
            at) > 2 else box(at[:, 0].min() - .35, -.25, at[:, 0].max()
                             + .35, .25)
    b = base([post(n, side, m=m)], plan, h, grade=grade, cover=.03,
             kind="cap", soil={}, **more)
    b.piles = [Pile(20 + k, tuple(p), size, True, 10.0, kind, 0.0, (
        -h - 10 + embed, -h + embed)) for k, p in enumerate(at)]
    b.embedment = embed
    b.soil["piles"] = {calc_criteria.pile_key(b.piles[0]): {"pile": 400}}
    return b


def test_each_pile_of_a_cap_by_its_own_load():
    """One that is square is not the round one as wide; what is known of one
    counts though nothing is known of the other."""
    b = cap([(-.5, 0), (.5, 0)], 620, (.30, .20), .50, .80, m=(10, 0))
    b.piles[1].round = False
    round_, square = map(calc_criteria.pile_key, b.piles)
    assert round_ != square
    b.soil["piles"] = {square: {"pile": 250}}

    def loads():
        return named(calc_footings.verify(b, []).rows, "Load of a pile")
    (row,) = loads()
    assert (row.result, row.limit) == (FAIL, 250)
    b.soil["piles"] = {square: {"pile": 500}}
    (row,) = loads()
    assert row.result == UNVERIFIED and "ø 30 cm" in row.note
    b.soil["piles"] = {square: {"pile": 250}}
    b.soil["piles"][round_] = {"pile": 400}
    (row,) = loads()
    assert (row.result, row.limit) == (FAIL, 250)


def test_a_cap_on_two_piles():
    """Blocos, example 1: 620 kN and 10 kNm, piles of 30 cm 80 apart."""
    b = cap([(-.5, 0), (.5, 0)], 620, (.30, .20), .50, .80, m=(10, 0),
            embed=.015)
    d = calc_footings.design(b, calc_criteria.Criteria())
    band = max(d.verdict.told["bands"].values())
    assert band / 434.8e3 == pytest.approx(8.79e-4, rel=.05)
    assert named(d.verdict.rows, "Load of a pile")[0].value == \
        pytest.approx(328.7, rel=.02)
    uses = {r.use for r in d.rods}
    assert {"band", "side", "hoop", "top", "starter"} <= uses
    assert not d.verdict.fails


@pytest.mark.parametrize("piles", [
    [(-.5, 0), (.5, 0)],
    [(math.cos(a) / math.sqrt(3), math.sin(a) / math.sqrt(3)) for a in
     np.radians((90, 210, 330))],
    [(x, y) for x in (-.5, .5) for y in (-.5, .5)],
    [(0, 0), *((x, y) for x in (-.5, .5) for y in (-.5, .5))],
    [(.8507 * math.cos(a), .8507 * math.sin(a)) for a in np.radians(
        (90, 162, 234, 306, 18))],
    [(math.cos(a), math.sin(a)) for a in np.radians(range(0, 360, 60))],
    [(0, 0), *((math.cos(a), math.sin(a)) for a in np.radians(
        range(0, 360, 60)))],
    [(x, y) for x in (-1, 0, 1) for y in (-.5, .5)],
    [(x, 0) for x in (-1, 0, 1)]])
def test_caps_of_every_kind_have_bars_that_pass(piles):
    b = cap(piles, 300 * len(piles) * .9, (.40, .40), .95 if len(
        piles) > 4 else .75, 1.0 if len(piles) == 5 else .90)
    d = calc_footings.design(b, calc_criteria.Criteria())
    assert [c.name for c in d.verdict.fails if c.name
            != "Struts of the cap, degrees"] == []
    ends = [np.asarray(v)[:, :2] for r in d.rods if r.use == "band"
            for v in r.lines]
    assert all(b.plan.buffer(1e-3).contains(Point(p)) for v in ends
               for p in v)


def test_a_moment_the_piles_in_a_row_do_not_hold():
    b = cap([(-.5, 0), (.5, 0)], 500, (.30, .20), .60, .90, m=(0, 12))
    rows = calc_footings.design(b, calc_criteria.Criteria()).verdict.rows
    row, = named(rows, "Moment the piles in a line do not hold")
    assert row.result == UNVERIFIED and row.value == pytest.approx(12)


def test_piles_that_are_pulled():
    """100 kN and 150 kNm on two piles 80 cm apart: one of them holds the cap
    down, and the top of the cap and the bars of the pile are for that."""
    b = cap([(-.5, 0), (.5, 0)], 100, (.30, .20), .60, .80, m=(150, 0),
            kind="Bored")
    d = calc_footings.design(b, calc_criteria.Criteria())
    assert not d.verdict.fails, d.verdict.fails
    pull = -float(calc_footings._reactions(b, "ultimate").min())
    assert pull == pytest.approx(1.4 * (150 / .8 - 50 - b.weight / 2),
                                 rel=.02)
    top, = named(d.verdict.rows,
                 "Top bars of the cap over the piles that are pulled")
    # At the face of the column, 25 cm from the pile.
    assert calc_footings._hogs(b, np.array((1.0, 0))) == pytest.approx(
        pull * .25, rel=.08)
    assert named(d.verdict.rows, "Pull on a pile")[0].result == UNVERIFIED
    held, = named(d.verdict.rows, "Bars of the pile that is pulled")
    assert held.limit == pytest.approx(pull / 434.78e3, rel=1e-3)

    def fails(use):
        return {c.name for c in calc_footings.verify(b, [
            r for r in d.rods if r.use != use]).fails}
    assert top.name in fails("top")
    assert {held.name, "Bars of the pile"} <= fails("pile")


def test_a_cap_with_a_moment_works_as_if_all_piles_had_the_most():
    b = cap([(-.5, 0), (.5, 0)], 400, (.30, .20), .60, .80, m=(30, 0))
    most = 400 / 2 + 30 / .8
    same = cap([(-.5, 0), (.5, 0)], 2 * most, (.30, .20), .60, .80)
    got, want = (max(calc_footings._bands(x)[1].values()) for x in (b, same))
    assert got == pytest.approx(want, rel=.01)


def test_what_goes_sideways_into_the_piles_is_told():
    b = cap([(-.5, 0), (.5, 0)], 400, (.30, .20), .60, .80)
    b.posts = [post(400, (.30, .20), h=(20, 0))]
    row, = named(calc_footings.design(b, calc_criteria.Criteria()
                                      ).verdict.rows,
                 "Push on the piles of the cap")
    assert row.result == UNVERIFIED and row.value == pytest.approx(10)


def test_the_ground_round_the_piles_is_said():
    name = "Ground that settles round the piles, or leaves them free"
    b = cap([(-.5, 0), (.5, 0)], 400, (.30, .20), .60, .80, kind="Bored")
    said = calc_footings.design(b, calc_criteria.Criteria()).verdict.rows
    assert named(said, name)[0].result == UNVERIFIED
    b.soil["sound"] = True
    said = calc_footings.design(b, calc_criteria.Criteria()).verdict.rows
    assert not named(said, name)


def test_bars_longer_than_those_sold_are_lapped():
    line = [(0, 0, .5), (0, 0, 0), (30, 0, 0), (30, 0, .5)]
    parts = calc_footings.lapped(line, 12.0, .60)
    long = [float(np.linalg.norm(np.diff(np.array(p, float), axis=0),
                                 axis=1).sum()) for p in parts]
    assert len(parts) == 3 and max(long) <= 12.0 + 1e-6
    assert sum(long) == pytest.approx(31 + 2 * .60)
    for p, q in zip(parts, parts[1:]):
        assert np.array(p)[-1][0] - np.array(q)[0][0] == pytest.approx(.60)
    assert calc_footings.lapped(line[1:3], 40, .60) == [line[1:3]]


def test_lapped_bars_are_read_back_as_one():
    line = [(0, 0, .5), (0, 0, 0), (13.9, 0, 0), (13.9, 0, .5)]
    other = [tuple(np.add(p, (0, .15, 0))) for p in line]
    parts = [p for v in (line, other) for p in calc_footings.lapped(
        v, 12.0, .60)]
    assert len(parts) == 4
    back = calc_footings.joined(parts[::-1])
    assert len(back) == 2
    assert {round(float(np.linalg.norm(np.diff(v, axis=0), axis=1).sum()), 3)
            for v in back} == {14.9}
    # Two that only end near one another are two.
    apart = [[(0, 0, 0), (5, 0, 0)], [(4.6, .15, 0), (9, .15, 0)]]
    assert len(calc_footings.joined(apart)) == 2


def test_the_base_of_a_caisson():
    b = base([post(1500, (.40, .40))], Point(0, 0).buffer(.40, 24), 8.0,
             kind="caisson", soil={"pressure": 600})

    def rows(height):
        b.piles = [Pile(9, (0, 0), .80, True, 8.0, "Caisson", 2.0, (
            -8.0, 0.0), {"diameter": 2.0, "height": height, "foot": .20})]
        return calc_footings.design(b, calc_criteria.Criteria()).verdict.rows
    lean = "Lean of the base of the caisson, degrees"
    assert named(rows(.60), lean)[0].result == FAIL
    assert named(rows(1.30), lean)[0].result == PASS
    assert named(rows(2.0), "Height of the base of the caisson"
                 )[0].result == FAIL


def test_a_caisson():
    b = base([post(1500, (.40, .40))], Point(0, 0).buffer(.40, 24), 8.0,
             kind="caisson", soil={"pressure": 600})
    b.piles = [Pile(9, (0, 0), .80, True, 8.0, "Caisson", 2.0, (-8.0, 0.0))]
    d = calc_footings.design(b, calc_criteria.Criteria())
    on, = named(d.verdict.rows, "Pressure under the caisson")
    assert on.value == pytest.approx((1500 + 25 * math.pi * .16 * 8)
                                     / math.pi, rel=1e-3)
    shaft, = named(d.verdict.rows, "The shaft itself")
    assert shaft.result == PASS
    bars = next(r for r in d.rods if r.use == "pile")
    assert bars.area >= .004 * math.pi * .16 - 1e-9


# ---- those of a building ------------------------------------------------------------------------------

@real
@solved
def test_the_foundations_of_a_building():
    """Six kinds under two storeys: designed with the rest, placed, read back
    and verified."""
    from tests.test_calc_run import keep

    def make(link, level):
        for t in link.types("column"):
            link.run("type_set", type=t["id"], params={"section": {
                "Rectangular": {"width": .30, "depth": .20}}})
        beam = link.types("beam")[0]["id"]
        link.run("type_set", type=beam, params={"width": .20, "height": .45})
        feet = []
        for k in range(2):
            for x in (0, 4, 8, 12):
                for y in (0, 4):
                    n = link.run("column_create", position=(x, y),
                                 level=level[k], height=3)["id"]
                    if not k:
                        feet.append(n)
            for y in (0, 4):
                link.run("beam_create", start=(0, y), end=(12, y),
                         level=level[k + 1], top_offset=0)
            for x in (0, 4, 8, 12):
                link.run("beam_create", start=(x, 0), end=(x, 4),
                         level=level[k + 1], top_offset=0)
            link.run("floor_create", boundary=((0, 0), (12, 0), (12, 4), (
                0, 4)), level=level[k + 1], structural=True, **solid(
                    link, .12))
        return {"c": feet}
    h = House(make, (0, 3, 6))
    link, c = h.link, h.ids["c"]

    def under(sort, columns, sizes=None, **more):
        h.run(form_code.make_footing(sort, {
            **form_code.FOOTINGS[sort].sizes, **(sizes or {})}, columns,
            **more))
    under("eccentric", [c[1]], {"left": .3, "right": .5, "down": .5,
                                "up": .5, "thickness": .5})
    under("combined", [c[2], c[3]], {"margin": .4, "thickness": .6})
    under("strap", [c[4], c[6]], {"width": 1.2, "length": 1.8,
                                  "beam_width": .35})
    for sort, key, column, sizes, more in (
            ("pyramid", "foundation:Pad", c[0], {
                "width": 1.4, "length": 1.3, "thickness": .45, "edge": .20,
                "top_width": .40, "top_length": .30}, {}),
            ("cap", "foundation:PileCap", c[5], {
                "spacing": .90, "edge_distance": .40, "thickness": .70},
             {"layout": "triangle"}),
            ("caisson", "pile", c[7], {"diameter": .80, "bell": 1.50}, {})):
        under(sort, [column], sizes, **more)
        kind = link.next[key]
        at = link.query("element_get", id=column)["params"]["position"]
        h.run(bim_link.BimCommand(lambda link, _s, sort=sort, kind=kind,
                                  at=at, column=column: link.run(
            "pile_create", position=at, type=kind, length=8, cut_off=0)
            if sort == "caisson" else link.run(
                "pile_caps_under_columns" if sort == "cap" else
                "footings_under_columns", columns=[column], type=kind)))
    h.run(calc_criteria.keep_values(h.scene, "soil", pressure=300))
    keep(h)
    w = calc_design.read(h.scene)
    groups = [g for g in w.groups if g.kind == "footings"]
    assert sorted(g.of.kind for g in groups) == [
        "caisson", "cap", "footing", "footing", "footing", "footing",
        "strap"]
    plan = calc_design.Arming(w, w.groups).work()
    assert not plan.left and not plan.short
    h.run(calc_design.put(h.scene, w, plan))
    w = calc_design.read(h.scene)
    for g in w.groups:
        if g.kind == "footings":
            found = w.look(g)
            assert not [x.name for x in found.all if x.result == FAIL]
            # The bars of the columns are there now, and held.
            assert not [x for x in found.all if x.name == "Bars of the "
                        "column held in the foundation" and x.result != PASS]
    reports = rebar_check.check(link, w.criteria, None, w.checks())
    assert not [(r.name, x.name) for r in reports for x in r.checks
                if x.result in (FAIL, FORCE)]


# ---- rafts ----------------------------------------------------------------------------------

def raft_house(boundary, thickness=.45, **soil) -> House:
    def make(link, level):
        for t in link.types("column"):
            link.run("type_set", type=t["id"], params={"section": {
                "Rectangular": {"width": .30, "depth": .30}}})
        for x in (0, 5, 10):
            for y in (0, 5):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3)
        for y in (0, 5):
            link.run("beam_create", start=(0, y), end=(10, y),
                     level=level[1], top_offset=0)
        for x in (0, 5, 10):
            link.run("beam_create", start=(x, 0), end=(x, 5),
                     level=level[1], top_offset=0)
        link.run("floor_create", boundary=((0, 0), (10, 0), (10, 5), (0, 5)),
                 level=level[1], structural=True, **solid(link, .12))
        kind = next(t["id"] for t in link.types("foundation")
                    if t["name"].startswith("Raft"))
        link.run("type_set", type=kind, params={"thickness": thickness})
        return {"raft": link.run("foundation_slab_create", level=level[0],
                                 type=kind, boundary=boundary)["id"]}
    h = House(make, (0, 3))
    h.run(calc_criteria.keep_values(h.scene, "soil", **soil))
    keep(h)
    return h


def raft_in(h):
    return next(g for g in calc_design.read(h.scene).groups
                if g.kind == "footings")


@solved
def test_a_raft_on_its_springs():
    out = ((-1, -1), (11, -1), (11, 6), (-1, 6))
    b = raft_in(raft_house(out, spring=20000, pressure=150)).of
    whole = sum(p.rare[:, 2] for p in b.posts)
    # The ground gives back what comes down, and the weight under it.
    mean = b.press.mean(1)
    assert mean == pytest.approx(whole / 84 + 25 * .45, rel=.05)
    # Across a cut between the columns: the ground of one side less its
    # columns.
    at, cut = b.field.at, 2.5
    k = int(b.net.max(1).argmax())
    xs, ys = np.linspace(-1, cut, 36), np.linspace(-1, 6, 36)
    spots = np.array([(x, y) for x in xs for y in ys])
    press = calc_slabs.near(at, b.net[k], spots).reshape(36, 36)
    ground = np.trapezoid(np.trapezoid(press, ys, axis=1) * (cut - xs), xs)
    columns = sum(p.ultimate[k, 2] * (cut - p.at[0]) - p.ultimate[k, 3]
                  - p.ultimate[k, 0] * b.h for p in b.posts
                  if p.at[0] < cut)
    moment = np.trapezoid(calc_slabs.near(at, b.field.m[0, k], np.column_stack(
        [np.full(36, cut), ys])), ys)
    assert moment == pytest.approx(ground - columns, abs=.04 * abs(columns))


@solved
def test_a_raft_gets_its_bars_and_an_outline_with_a_corner_in():
    out = ((-1, -1), (11, -1), (11, 6), (4, 6), (4, 6.5), (-1, 6.5))
    h = raft_house(out, thickness=.40, spring=20000, pressure=150, water=.2)
    whole = calc_design.read(h.scene)
    plan = calc_design.Arming(whole, whole.groups).work()
    assert not plan.left and not plan.short
    h.run(calc_design.put(h.scene, whole, plan))
    whole = calc_design.read(h.scene)
    found = whole.look(raft_in(h))
    assert found.result == PASS, [c for c in found.all if c.result != PASS]
    names = {c.name for c in found.all}
    assert {"The raft stays on the ground", "Raised by the water",
            "Punching of the footing", "Bottom steel", "Top steel"} <= names
    report = rebar_check.check(h.link, whole.criteria, None, whole.checks())
    assert not [(r.name, c.name) for r in report for c in r.checks
                if c.result in (FAIL, FORCE) and r.kind == "raft"]


@solved
def test_a_raft_with_no_spring_of_the_ground_says_so():
    g = raft_in(raft_house(((-1, -1), (11, -1), (11, 6), (-1, 6))))
    assert "Coefficient" in g.why or g.why
    assert not calc_footings.design(g.of, calc_criteria.Criteria()).rods


@solved
def test_what_no_foundation_takes_is_told():
    """A strip under two of three columns: they are its load, and the third
    one and what it brings down are told."""
    def make(link, level):
        out = {}
        for k, x in enumerate((0, 4, 8)):
            out[f"c{k}"] = link.run("column_create", position=(x, 0),
                                    level=level[0], height=3)["id"]
        out["b"] = link.run("beam_create", start=(0, 0), end=(8, 0),
                            level=level[1], top_offset=0)["id"]
        return {**out, "at": level[0]}
    h = House(make, (0, 3))
    h.run(form_code.make_footing("strip", {"width": 1.2, "thickness": .40}))
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "strip_footing_create", level=h.ids["at"], start=(-.6, 0),
        end=(4.6, 0), type=next(
            t["id"] for t in link.types("foundation") if link.query(
                "type_get", type=t["id"])["params"]["kind"] == "Strip"
            and abs(link.query("type_get", type=t["id"])["params"][
                "width"] - 1.2) < 1e-6))))
    keep(h)
    groups = [g for g in calc_design.read(h.scene).groups
              if g.kind == "footings"]
    strip = next(g for g in groups if g.of is not None)
    names = h.now().names()
    s, a, _late = calc_run.answer_of(h.scene)
    feet = {f["piece"]: f["f"][:, 2].sum() for f in a.feet()}
    on = strip.of.rare[:, :, 0].max(0)
    assert on.max() > 0 and not strip.why
    assert on.max() == pytest.approx(max(
        feet[h.ids["c0"]], feet[h.ids["c1"]]), rel=.30)
    assert set(strip.of.columns) == {names[h.ids["c0"]],
                                     names[h.ids["c1"]]}
    rows = calc_strips.design(strip.of, calc_criteria.of(h.scene)
                              ).verdict.rows
    row, = named(rows, "Columns on the strip: bending along it and punching")
    assert row.result == UNVERIFIED
    (lost,) = [g for g in groups if g.of is None]
    assert names[h.ids["c2"]] in lost.name and lost.why
    assert lost.pieces == (h.ids["c2"],)


def _ruled(b, **rules):
    b.rules = {**b.rules, **rules}
    return b


def test_a_footing_of_plain_concrete():
    """300 kN on 120 by 120, by hand: 291.7 kN/m2 bend the 45 cm past the
    column with 35.4 kNm and cut them with 157.5 kN."""
    def made(h, **more):
        return calc_footings.design(_ruled(base([post(300, (.30, .30))], (
            1.2, 1.2), h, **more), plain=True), calc_criteria.Criteria())
    d = made(.80)
    assert not d.verdict.fails
    assert {r.use for r in d.rods} <= {"starter", "ring"}
    pull = named(d.verdict.rows, "Pull in the concrete of the footing")[0]
    assert pull.limit == pytest.approx(35.44 / (1.2 * .80 ** 2 / 6), rel=.01)
    assert pull.value == pytest.approx(.85 * .7 * .3 * 25 ** (2 / 3) * 1000
                                       / 1.68, rel=1e-3)
    cut = named(d.verdict.rows, "Shear in the concrete of the footing")[0]
    takes = .30 * .7 * .3 * 25 ** (2 / 3) * 1000 / 1.68 * 1.2 * .80
    assert (cut.limit, cut.value) == pytest.approx((157.5, takes), rel=.01)
    # Under 60 degrees from the column to the edge it is no such block.
    low = made(.60)
    assert [c.name for c in low.verdict.fails] == [
        "Slope from the column to the edge, degrees"]
    # Cast against the ground its lowest 5 cm do not count.
    bare = _ruled(base([post(300, (.30, .30))], (1.2, 1.2), .80), plain=True,
                  laid=False)
    worse = named(calc_footings.verify(bare, []).rows,
                  "Pull in the concrete of the footing")[0]
    assert worse.used / pull.used == pytest.approx((.80 / .75) ** 2, rel=.01)


def test_the_section_of_a_plain_footing_that_slopes():
    """Of a trapezoid on a rectangle, by its own middle."""
    b = _ruled(base([post(300, (.30, .30))], (1.2, 1.2), .80, edge=.40,
                    flat=box(-.2, -.2, .2, .2)), plain=True)
    area, low, high = calc_footings._cut_through(b, np.array((1.0, 0.0)),
                                                 .15)
    a, c = 1.2 * .4, (1.2 + .4) / 2 * .4
    up = .4 + .4 / 3 * (1.2 + .8) / 1.6
    y = (a * .2 + c * up) / (a + c)
    inner = .4 ** 3 * (1.2 ** 2 + 4 * 1.2 * .4 + .4 ** 2) / (36 * 1.6)
    i = 1.2 * .4 ** 3 / 12 + a * (y - .2) ** 2 + inner + c * (up - y) ** 2
    assert area == pytest.approx(a + c)
    assert (low, high) == pytest.approx((i / y, i / (.8 - y)))


def test_a_mesh_on_top_bars_round_and_straight_ends():
    c = calc_criteria.Criteria()
    size = [post(1250, (.80, .20))], (2.65, 2.05), .70
    usual = calc_footings.design(base(*size), c)
    d = calc_footings.design(_ruled(base(*size), top=True, belt=True), c)
    uses = {r.use for r in d.rods} - {r.use for r in usual.rods}
    assert uses == {"top", "side"} and not d.verdict.fails
    tops = [r for r in d.rods if r.use == "top"]
    assert len(tops) == 2 and all(r.apart <= .20 + 1e-6 for r in tops)
    room = box(-1.325, -1.025, 1.325, 1.025).buffer(-.039)
    for r in d.rods:
        if r.use in ("top", "side"):
            for v in r.lines:
                p = np.array(v)
                assert room.contains(shapely.LineString(p[:, :2]))
                assert -.70 + .039 < p[:, 2].min() and p[:, 2].max() < -.039

    def legs(d):
        return {round(float(np.ptp(np.array(v)[:, 2])), 3) for r in d.rods
                if r.use == "mesh" for v in r.lines}
    assert min(legs(usual)) > .5
    assert legs(calc_footings.design(_ruled(base(*size), bend=.15), c)) \
        == {.15}
    straight = calc_footings.design(_ruled(base(*size), bend=0.0), c)
    assert legs(straight) == {0.0}
    assert "Bars held at the edge of the footing" in [
        c.name for c in straight.verdict.fails]


def test_the_limits_of_a_free_outline():
    plan = Polygon([(-1.2, -1), (1.2, -1), (1.0, 1), (-1.2, 1)])
    b = base([post(400, (.30, .30))], plan, .50)
    b.angle = calc_footings._sharpest(plan)
    rows = calc_footings.verify(b, []).rows
    assert not named(rows, "Sharpest corner of the footing, degrees")
    rows = calc_footings.verify(_ruled(b, corner=88.0, side=2.1), []).rows
    assert named(rows, "Sharpest corner of the footing, degrees")[
        0].result == UNVERIFIED
    assert named(rows, "Least side of a footing")[0].result == FAIL
    with pytest.raises(calc_criteria.Refused):
        calc_criteria.changed(calc_criteria.Criteria(), footing={"side": .5})


def test_a_strap_beam_that_is_a_tie_past_its_half():
    """Fewer bars on top where the moment has fallen, and still enough there;
    what is left has to do by itself."""
    first = post(550, (.30, .20), at=(.175, 0))
    inner = post(850, (.30, .30), at=(5.175, 0), name="P2", piece=2)
    b = base([first], box(0, -1.30, 1.35, 1.30), .75, grade=20, soil={
        "pressure": 200}, kind="strap")
    b.straps = [(7, (.1, 0), (5.175, 0), .35, .75, inner, None)]
    c = calc_criteria.Criteria()
    whole = calc_footings.design(b, c)
    d = calc_footings.design(_ruled(b, halves=True), c)
    assert not d.verdict.fails
    tops, = [r for r in d.rods if r.use == "strap_top"]
    ends = [max(p[0] for p in v) for v in tops.lines]
    short = [u for u in ends if u < max(ends) - .30]
    assert 0 < len(short) <= len(ends) - 2
    assert min(short) > (.175 + 5.175) / 2
    assert d.kg < whole.kg
    half, = named(d.verdict.rows, "Top steel of the half that only ties")
    assert half.result == PASS
    # With one alone that goes on, it is told.
    keep_ = [v for v, u in zip(tops.lines, ends) if u in short]
    tops.lines = keep_ + [v for v in tops.lines if v not in keep_][:1]
    rows = calc_footings.verify(b, d.rods).rows
    assert named(rows, "Top steel of the half that only ties")[
        0].result == FAIL


@real
@solved
def test_a_footing_of_the_building_is_made_plain():
    """Said of one alone: it loses its mesh, is verified as plain concrete,
    and the others keep theirs."""
    from PySide6.QtWidgets import QApplication

    from tests.test_calc_dialogs import _Views
    from views import slab_dialogs

    def make(link, level):
        for t in link.types("column"):
            link.run("type_set", type=t["id"], params={"section": {
                "Rectangular": {"width": .40, "depth": .40}}})
        feet = [link.run("column_create", position=p, level=level[0],
                         height=3)["id"] for p in ((0, 0), (4, 0))]
        link.run("beam_create", start=(0, 0), end=(4, 0), level=level[1],
                 top_offset=0)
        kind = link.run("footing_type_create", width=1.0, length=1.0,
                        thickness=.70)["type"]
        return {"f": link.run("footings_under_columns", columns=feet,
                              type=kind)}
    h = House(make)
    h.run(calc_criteria.keep_values(h.scene, "soil", pressure=200))
    keep(h)
    w = calc_design.read(h.scene)
    h.run(calc_design.put(h.scene, w, calc_design.Arming(w, w.groups).work()))
    QApplication.instance() or QApplication([])
    h.window = _Views(h.scene, h.history)
    d = slab_dialogs.PiecesDialog(h.window)
    g = d._group()
    assert g.of.kind == "footing" and not g.of.plain
    h.run(calc_criteria.keep(h.scene, calc_criteria.with_piece(
        d.criteria, "foundation", g.pieces[0], footing={"plain": True})))
    d.refresh()
    d._again()
    assert d._group().of.plain
    assert {r.use for r in d._design.rods} == {"starter", "ring"}
    d._put("footings")
    d._changed = False
    d.close()
    w = calc_design.read(h.scene)
    plain, other = sorted((g for g in w.groups if g.kind == "footings"),
                          key=lambda g: not g.of.plain)
    assert plain.of.plain and not other.of.plain
    found = w.look(plain)
    assert {(x.name, x.note) for x in found.all if x.result != PASS} == set()
    assert any(x.name == "Pull in the concrete of the footing" for x in found.all)


def test_a_plain_footing_by_the_width_at_each_face():
    """Of an outline that narrows, the side where it is narrow is cut more;
    and the column presses no more than the concrete under it takes."""
    plan = Polygon([(-1.1, -1.1), (1.1, -.55), (1.1, .55), (-1.1, 1.1)])
    b = _ruled(base([post(1200, (.40, .40), at=(-.1, 0))], plan, 1.9, soil={
        "pressure": 500}), plain=True)
    way = np.array((1.0, 0.0))
    rows = calc_footings._at_faces(b, way, calc_footings._pressed(b))
    wide = [area / 1.9 for *_f, (area, _u, _o) in rows]
    assert wide == pytest.approx([1.1 + 1.1 * 1.0 / 2.2, 1.1 + 1.1 * 1.4
                                  / 2.2], abs=1e-6)
    small = _ruled(base([post(900, (.20, .20))], (1.1, 1.1), .80, grade=20,
                        soil={"pressure": 900}), plain=True)
    row = named(calc_footings.verify(small, []).rows,
                "Concrete pressed under the column")[0]
    assert row.value == pytest.approx(.04 * 3.3 * 20000 / 1.68, rel=1e-3)
    assert row.limit == pytest.approx(1260) and row.result == PASS
    small.posts[0].ultimate = small.posts[0].ultimate * 2
    assert named(calc_footings.verify(small, []).rows,
                 "Concrete pressed under the column")[0].result == FAIL


@pytest.mark.parametrize("plan, edge, flat", [
    ((2.6, 2.0), .15, box(-.25, -.20, .25, .20)),
    ((2.6, 2.0), .20, box(-.25, -.20, .25, .20)),
    (Point(0, 0).buffer(1.2, 2), .60, None)])
def test_the_ends_and_the_bars_round_stay_in_the_concrete(plan, edge, flat):
    c = calc_criteria.Criteria()
    for rules in ({}, {"bend": .15}, {"belt": True, "top": True}, {
            "bend": [0.0, .10, -1.0, .20]}):
        b = _ruled(base([post(600, (.30, .30))], plan, .60, edge=edge,
                        flat=flat), **rules)
        d = calc_footings.design(b, c)
        for r in d.rods:
            if r.use in ("starter", "ring"):
                continue
            for x, y, z in (p for v in r.lines for p in v):
                top = b.z[0] + calc_footings._top_at(b, x, y)
                assert z + r.d / 2 <= top - b.cover + 2e-3, (rules, r.use)
                assert z - r.d / 2 >= b.z[0] + b.cover - 2e-3
    # Those round go inside the upright ends of the mesh.
    b = _ruled(base([post(1250, (.80, .20))], (2.65, 2.05), .70), belt=True)
    rods = calc_footings.design(b, c).rods
    legs = {(round(x, 4), round(y, 4)) for r in rods if r.use == "mesh"
            for v in r.lines for x, y, _z in v}
    ring, = [r for r in rods if r.use == "side"]
    big = max(r.d for r in rods if r.use == "mesh")
    line = shapely.LineString([p[:2] for p in ring.lines[0]])
    assert min(line.distance(Point(p)) for p in legs) >= (
        big + ring.d) / 2 - 1e-4


def test_each_end_of_the_bottom_bars_as_it_is_said():
    b = _ruled(base([post(1250, (.80, .20))], (2.65, 2.05), .70),
               bend=[0.0, .10, .20, 0.0])
    rods = [r for r in calc_footings.design(b, calc_criteria.Criteria()).rods
            if r.use == "mesh"]
    got = []
    for r in rods:
        v = np.array(r.lines[0])
        k = int(np.hypot(*np.diff(v[:, :2], axis=0).T).argmax())
        got += [float(np.ptp(v[:k + 1, 2])), float(np.ptp(v[k + 1:, 2]))]
    assert got == pytest.approx([0.0, .10, .20, 0.0])


def test_the_first_size_of_a_plain_footing_stands():
    from core import presize
    rules = {**calc_criteria.SUGGESTED["footing"], "plain": True}
    for kn in (150, 500, 900):
        w, length, h = presize.footing(kn, 200, (.30, .30), rules)
        b = _ruled(base([post(kn, (.30, .30))], (length, w), h, soil={
            "pressure": 200}), plain=True)
        assert not [x.name for x in calc_footings.verify(b, []).fails
                    if x.name != "Sliding"], kn


def test_the_adjustment_makes_a_plain_footing_higher():
    """What lacks slope gets height and keeps its ground."""
    from core import calc_adjust
    from core.i18n import tr
    c = calc_adjust.Case("footing", "P1", (1,), (1.2, 1.2, .6), (
        1.2, 1.2, .6), used=1.3, rules=tr(calc_footings.BY_HEIGHT[0]),
        column=(.3, .3))
    new = calc_adjust._larger(c)
    assert new[:2] == (1.2, 1.2) and new[2] >= .9 * 3 ** .5 / 2
    c.size, c.used = (1.6, 1.6, 1.2), .5
    less = calc_adjust._smaller(c, .9)
    assert less[0] < 1.6 and less[2] >= (less[0] - .3) * 3 ** .5 / 2 - 1e-6


def test_a_loose_plain_footing_comes_down():
    """3 x 3 m under 300 kN: its ground counts, not its slope, which is at
    its limit in any of them."""
    from core import calc_adjust
    c = calc_adjust.Case("footing", "P1", (1,), (3.0, 3.0, 1.0), (
        3.0, 3.0, 1.0), column=(.3, .3))
    for _n in range(30):
        w, length, h = c.size
        b = _ruled(base([post(300, (.30, .30))], (length, w), h, soil={
            "pressure": 200}), plain=True)
        used: dict = {}

        def put(n, much, rules, fails, used=used) -> None:
            old = used.get(n, (0.0, "", False))
            used[n] = (max(much, old[0]), rules if much > old[0]
                       else old[1], old[2] or fails)
        for row in calc_footings.verify(b, []).rows:
            if row.name != "Sliding":     # this one has nothing on the ground
                calc_adjust._count(put, -1, row)
        calc_adjust._read([c], used)
        new = calc_adjust.stepped(c, calc_adjust.GOAL)
        if new is None:
            break
        c.size = new
    assert max(c.size[:2]) <= 1.60 and c.used <= 1.0, c
    assert c.used > .5 or c.stops


def test_a_document_of_before_has_the_bars_of_its_beams():
    """Its strap beams had those; the piles go into the cap as far as they
    did."""
    old = {**calc_criteria.SUGGESTED, "bars": {
        k: v for k, v in calc_criteria.SUGGESTED["bars"].items()
        if k != "foundation_beam"}}
    old["bars"]["beam_main"] = [["CA-50", .016]]
    c = calc_criteria.Criteria(old)
    assert c.bars("foundation_beam") == [("CA-50", .016)]
    assert c["bars"]["foundation_beam"] == [["CA-50", .016]]
    own = calc_criteria.changed(c, bars={"foundation_beam": [
        ["CA-50", .020]]})[0]
    assert own.bars("beam_main") == [("CA-50", .016)]
    assert own.bars("foundation_beam") == [("CA-50", .020)]
    sizes = form_code.FOOTINGS["cap"].sizes
    assert sizes["embedment"] == .10 and "embut" not in form_code.foot_name(
        "cap", sizes, "pair") and "piles" not in form_code.foot_name(
            "cap", sizes, "pair").lower().replace("2 piles", "")


def test_the_ground_holds_a_footing_by_its_adhesion_too():
    def takes(**soil):
        b = base([post(400, (.30, .30), h=(60, 0))], (2.0, 2.0), .50, soil={
            "pressure": 300, "friction": .40, **soil})
        row, = named(calc_footings.verify(b, []).rows, "Sliding")
        return row.limit
    assert takes(grip=10.0) - takes() == pytest.approx(10 * 4.0 / 1.4,
                                                       rel=.02)

# SPDX-License-Identifier: GPL-3.0-or-later
"""Columns held against their forces and given their bars
(core/calc_lifts.py): the corner columns of P. S. Bastos, "Pilares de Concreto
Armado" (Unesp Bauru, 2024), cases by hand, and the columns of a building."""
from __future__ import annotations

import math

import numpy as np
import pytest

from core import bim_members, calc_criteria, calc_lifts, calc_wind
from core import concrete_strength as cs
from core import nbr6118 as code
from core.bim_members import Column
from core.calc_answer import Answer
from core.calc_checks import FAIL, PASS, UNVERIFIED
from core.calc_columns import Buckling
from core.calc_criteria import Criteria
from core.calc_lifts import Arm, Lift
from core.nbr6118 import Concrete
from tests.test_calc_beams import solved
from tests.test_calc_model import House, solid
from tests.test_steel_code import real

CM2 = 1e-4


def lift(size, n, foot, top, long, *, grade=25, cover=.025, shear=(0, 0),
         by="curvature", why="code", round=False, height=None) -> Lift:
    """One combination: ``foot`` and ``top`` are the moments across its width
    and along its depth."""
    m = Column(id=1, kind="column", group="column", name="P1", at=np.zeros(2),
               size=size, round=round, z=(0.0, height or 3.0))
    turn = [s / (4 if round else math.sqrt(12)) for s in size]
    rows = tuple(Buckling(long, long / r, height or 3.0, why) for r in turn)
    return Lift("P1", "s", 1, m, np.array([float(n)]), np.array(
        [[foot, top]], dtype=float), np.array([shear], dtype=float),
        np.zeros(1), ["N1"], rows, Concrete(grade), cover, .019, by)


def named(checks, name):
    return next(c for c in checks if c.name == name)


@pytest.mark.parametrize("args, grade, want", [
    # 13.3.1: λx 67.3 past 66.7 and M1d,min + M2d = 58.75; y stays at 37.50.
    (((.18, .50), 1250, (30, 20), (-30, -20), 3.50), 25, (58.75, 37.50)),
    # 13.3.2: the same with a moment that does not turn: 63.25.
    (((.18, .50), 1250, (30, 20), (30, -20), 3.50), 25, (63.25, 37.50)),
    # 13.2.3: 48.05 and 22.68 across the 15 cm; 13.2.4: 35.45 and 35.00.
    (((.15, .40), 840, (35, 0), (20, 0), 2.80), 30, (48.05, 22.68)),
    (((.15, .40), 840, (0, 35), (0, 35), 2.80), 30, (35.45, 35.00)),
    # 13.1.2: an inner column, 99.40 across it.
    (((.20, .50), 1400, (0, 0), (0, 0), 4.80), 30, (99.40, 42.00))])
def test_the_whole_moments_of_the_book(args, grade, want):
    k = lift(*args, grade=grade)
    _all, told = calc_lifts.points(k)
    assert [t.whole for t in told] == pytest.approx(want, rel=.006)


def test_the_corner_column_of_the_book():
    """13.3.1: both whole moments at once ask for 30.52 cm², read off the
    charts, along its two long sides."""
    k = lift((.18, .50), 1250, (30, 20), (-30, -20), 3.50, cover=.0325)
    arm = Arm("CA-50", .0197, (2, 5))              # 30.5 cm²
    bars = calc_lifts.stands(k, arm)
    assert arm.area / CM2 == pytest.approx(30.5, abs=.1)
    # His chart is the one of 0.25 of the width, 4.5 cm, and 5 cm along it.
    bars[:, :2] *= (.045, .20) / np.abs(bars[:, :2]).max(0)
    used = calc_lifts.cut_of(k, bars, "CA-50").used(1250, 58.75, 37.5)
    assert used == pytest.approx(1.0, abs=.07)
    # By 11.3.3.4.3 the least moments go round an ellipse, not both at once:
    # it asks for less.
    checks = calc_lifts.verify(k, bars, "CA-50", ("CA-60", .005, .15, (5, 2)))
    assert named(checks, "Axial force and bending both ways").used < used


def test_the_points_of_a_column():
    k = lift((.20, .40), 600, (10, 60), (-10, -30), 3.0)
    all_, _t = calc_lifts.points(k)
    assert [p.where for p in all_[:3]] == ["foot", "top", "middle"]
    assert (all_[0].mx[0], all_[0].my[0]) == (10, 60)
    assert (all_[1].mx[0], all_[1].my[0]) == (-10, -30)
    least = [p for p in all_ if p.where == "least"]
    # Along each axis alone, and in between on the ellipse.
    a, b = least[0].mx[0], least[-1].my[0]
    assert b == pytest.approx(600 * (.015 + .012))
    assert a == pytest.approx(cs.second_order(
        600, 600 * .021, .20, .08, 3.0, 51.96, Concrete(25)))
    for p in least:
        assert (p.mx[0] / a) ** 2 + (p.my[0] / b) ** 2 == pytest.approx(1)


def test_a_free_top_bends_the_foot():
    k = lift((.30, .30), 300, (20, 0), (0, 0), 6.0, why="free")
    all_, _t = calc_lifts.points(k)
    want = cs.second_order(300, 20, .30, .09, 6.0, 69.3, Concrete(25))
    assert all_[0].mx[0] == pytest.approx(want, rel=1e-3)


def test_the_axial_force_asks_for_the_least_steel():
    k = lift((.20, .30), 1500, (0, 0), (0, 0), 2.0)
    bars = calc_lifts.stands(k, Arm("CA-50", .010, (2, 2)))
    c = named(calc_lifts.verify(k, bars, "CA-50", (
        "CA-60", .005, .12, (2, 2))), "Least main steel by the axial force")
    assert c.limit == pytest.approx(.15 * 1500 / code.fyd("CA-50"))
    assert c.result == FAIL


def test_shear_and_its_stirrups():
    """17.4.2.2: what the axial force adds to Vc, and past it stirrups no
    farther apart than those of a beam (18.4.3)."""
    k = lift((.19, .40), 300, (0, 40), (0, -40), 3.0, shear=(0, 45))
    arm = Arm("CA-50", .016, (2, 2))
    bars = calc_lifts.stands(k, arm)
    hoop = ("CA-60", .005, .15, (2, 2))
    checks = calc_lifts.verify(k, bars, "CA-50", hoop)
    c = named(checks, "Shear the concrete takes by itself")
    d = .20 + bars[:, 1].max()
    vc0 = .6 * k.concrete.fctd * .19 * d
    more = 1 + 300 / 1.4 / .076 * (.19 * .40 ** 2 / 6) / 40
    assert c.limit == pytest.approx(vc0 * more, rel=1e-3)
    k = lift((.19, .40), 300, (0, 40), (0, -40), 3.0, shear=(130, 0))
    checks = calc_lifts.verify(k, bars, "CA-50", hoop)
    apart = named(checks, "Distance between stirrups, shear")
    assert apart.result == FAIL
    assert apart.limit == pytest.approx(.6 * (.095 + bars[:, 0].max()))
    arms = calc_lifts.options(k, Criteria())
    assert arms and all(a.spacing <= apart.limit for a in arms)


def test_too_slender_it_is_told():
    k = lift((.19, .40), 300, (0, 0), (0, 0), 5.2)
    bars = calc_lifts.stands(k, Arm("CA-50", .016, (2, 2)))
    (c,) = calc_lifts.verify(k, bars, "CA-50", ("CA-60", .005, .15, (2, 2)))
    assert c.result == UNVERIFIED and not calc_lifts.options(k, Criteria())
    k = lift((.19, .40), 300, (0, 0), (0, 0), 12)
    assert calc_lifts.verify(k, bars, "CA-50", (
        "CA-60", .005, .15, (2, 2)))[0].result == FAIL


def test_a_wall_is_looked_at_in_strips():
    k = lift((.19, 1.60), 2500, (0, 300), (0, -300), 2.8)
    assert k.wall
    arms = calc_lifts.options(k, Criteria())
    assert arms
    bars = calc_lifts.stands(k, arms[0])
    hoop = (*arms[0].hold, arms[0].spacing, (arms[0].count[1], 2))
    checks = calc_lifts.verify(k, bars, "CA-50", hoop)
    assert named(checks, "Second order of the parts of the wall"
                 ).result == PASS
    lying = named(checks, "Lying bars of the wall")
    assert lying.limit == pytest.approx(.25 * bars[
        bars[:, 0] > 0, 2].sum() / 1.60)


def test_a_round_column():
    k = lift((.40, .40), 900, (30, 20), (-10, 5), 3.0, round=True)
    arms = calc_lifts.options(k, Criteria())
    assert arms and all(a.many >= 6 for a in arms)
    assert arms[0].cost() == min(a.cost() for a in arms)


def test_what_serves_is_in_the_code():
    """Every arrangement offered passes, with its least and most steel and
    room for its laps."""
    k = lift((.20, .50), 1400, (12, 70), (-8, -40), 3.0, grade=30)
    arms = calc_lifts.options(k, Criteria())
    assert len(arms) > 4
    for a in arms:
        assert a.used <= 1.002
        assert .004 * .10 <= a.area <= .04 * .10
        assert a.d <= .20 / 8 and a.hold[1] >= a.d / 4 - 1e-9
        for n, s in zip(a.count, k.size):
            apart = (s - 2 * (.025 + a.hold[1]) - a.d) / (n - 1)
            assert apart <= .40 + 1e-9
            assert apart - 2 * a.d >= code.clear_between(a.d, .019) - 1e-3
    assert calc_lifts.options(lift((.14, .26), 3000, (0, 0), (0, 0), 2.8),
                              Criteria()) == []


def test_how_much_its_lap_hands_on():
    pressed = lift((.20, .40), 900, (0, 20), (0, -20), 3.0)
    bars = calc_lifts.stands(pressed, Arm("CA-50", .016, (2, 2)))
    assert calc_lifts.pulled(pressed, bars, "CA-50") == 0
    bent = lift((.20, .40), 50, (0, 50), (0, -20), 3.0)
    part = calc_lifts.pulled(bent, bars, "CA-50")
    need = cs.flexure(Concrete(25), code.fyd("CA-50"), 50, .20,
                      .20 + bars[:, 1].max(), n=-50, arm=bars[:, 1].max())[0]
    # The parabola of the concrete leaves a shorter arm than its rectangle.
    whole = float(need) / (2 * code.area(.016))
    assert whole < part < 1.08 * whole


def test_the_corner_bar_is_pulled_by_both_ways():
    """30 × 30, 50 kN and 60 + 60 kNm: 71 % of the strength of the corner
    bar by the whole section, against 58 % one way at a time."""
    k = lift((.30, .30), 50, (60, 60), (0, 0), 3.0)
    bars = calc_lifts.stands(k, Arm("CA-50", .025, (3, 3)))
    both = calc_lifts.pulled(k, bars, "CA-50")
    k.ends[:, 0, 1] = 0
    one = calc_lifts.pulled(k, bars, "CA-50")
    assert both > 1.15 * one
    assert both <= 1.0


def test_the_shear_is_verified_both_ways():
    """19 × 60 with 160 kN across it: the stirrups do not hold it, whatever
    goes along the other way."""
    hoop = ("CA-60", .005, .15, (2, 2))
    bars = calc_lifts.stands(lift((.19, .60), 300, (5, 5), (5, 5), 3.0),
                             Arm("CA-50", .016, (2, 4)))
    for along in (0, 200):
        k = lift((.19, .60), 300, (5, 5), (5, 5), 3.0, shear=(160, along))
        rows = calc_lifts.verify(k, bars, "CA-50", hoop)
        assert named(rows, "Stirrups, shear").result == FAIL
        assert named(rows, "Distance between stirrups, shear").result == FAIL


@real
@solved
def test_the_columns_of_a_building():
    """Four storeys with wind: each stack with bars that go on up, no thinner
    and no fewer below, and all of them pass."""
    from tests.test_calc_run import results

    def make(link, level):
        for t in link.types("column"):
            link.run("type_set", type=t["id"], params={"section": {
                "Rectangular": {"width": .19, "depth": .40}}})
        for k in range(4):
            for x in (0, 5):
                for y in (0, 5):
                    link.run("column_create", position=(x, y),
                             level=level[k], height=3)
            for y in (0, 5):
                link.run("beam_create", start=(0, y), end=(5, y),
                         level=level[k + 1], top_offset=0)
                link.run("beam_create", start=(y, 0), end=(y, 5),
                         level=level[k + 1], top_offset=0)
            link.run("floor_create", boundary=(
                (0, 0), (5, 0), (5, 5), (0, 5)), level=level[k + 1],
                structural=True, **solid(link, .10))
    h = House(make, (0, 3, 6, 9, 12))
    h.run(calc_wind.keep(h.scene, "wind", speed=40))
    s = h.now()
    a = Answer(s, results(s))
    crit = calc_criteria.of(h.scene)
    rows, left = calc_lifts.lifts(s, a, bim_members.read(h.link), crit,
                                  h.scene)
    assert len(rows) == 16 and not left
    stack = [k for k in rows if k.name == rows[0].name]
    assert [k.top is None for k in stack] == [True, True, True, False]
    assert [k.most for k in stack] == sorted([k.most for k in stack],
                                             reverse=True)
    arms = calc_lifts.stacked(stack, crit)
    for low, high in zip(arms, arms[1:]):
        assert low.d >= high.d and all(
            p >= q for p, q in zip(low.count, high.count))
    assert all(a.used <= 1.002 for a in arms)


@real
@solved
def test_a_beam_half_way_up_does_not_arm_a_column_twice():
    """The beam of a landing cuts its columns in two for the analysis; each
    is one lift still, for the forces of both parts."""
    from tests.test_calc_run import results

    def make(link, level):
        for k in range(2):
            for p in ((0, 0), (5, 0), (5, 5), (0, 5)):
                link.run("column_create", position=p, level=level[k],
                         height=3)
            for a, b in (((0, 0), (5, 0)), ((0, 5), (5, 5)), (
                    (0, 0), (0, 5)), ((5, 0), (5, 5))):
                link.run("beam_create", start=a, end=b, level=level[k + 1],
                         top_offset=0)
            link.run("beam_create", start=(5, 0), end=(5, 5),
                     level=level[k + 1], top_offset=-1.5)
            link.run("floor_create", boundary=(
                (0, 0), (5, 0), (5, 5), (0, 5)), level=level[k + 1],
                structural=True, **solid(link, .10))
    h = House(make)
    s = h.now()
    a = Answer(s, results(s))
    assert max(len(a.lifts(k)) for k in s.stacks) == 4     # two parts each
    rows, left = calc_lifts.lifts(s, a, bim_members.read(h.link),
                                  calc_criteria.of(h.scene), h.scene)
    assert not left and len(rows) == 8 == len({k.piece for k in rows})
    at = {st.key: pytest.approx(st.z, abs=.1) for st in s.storeys}
    for name in {k.name for k in rows}:
        low, high = [k for k in rows if k.name == name]
        assert [at[k.storey] for k in (low, high)] == [3, 6]
        assert low.z == pytest.approx((0, 3), abs=.2) and low.top is None
        assert (low.place, high.place) == ("first", "last") and high.top
        assert all(len(v) == len(low.n) for v in (
            low.ends, low.shear, low.twist, low.names, low.calm))


@pytest.mark.parametrize("arm, bad", [
    (("CA-50", .032, (2, 4), ("CA-60", .005), .15), "Diameter of the stirrups"),
    (("CA-50", .010, (2, 3), ("CA-60", .005), .20), "Distance between stirrups"),
    (("CA-50", .025, (2, 3), ("CA-50", .0063), .15),
     "Most main steel, laps counted (8 %)")])
def test_bars_by_hand_are_held_to_the_detailing_too(arm, bad):
    k = lift((.20, .30), 200, (0, 0), (0, 0), 2.8)
    _arm, checks = calc_lifts.by_hand(k, Criteria(), calc_lifts.Arm(*arm))
    assert bad in {c.name for c in checks if c.result == FAIL}


def test_the_least_and_the_most_steel_agree():
    with pytest.raises(calc_criteria.Refused):
        calc_criteria.changed(Criteria(), column={"least": .02, "most": .03})

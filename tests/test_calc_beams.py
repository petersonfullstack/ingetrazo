# SPDX-License-Identifier: GPL-3.0-or-later
"""Beams held against their forces and given their bars (core/calc_beams.py,
core/calc_beam_bars.py): beam VS1 of P. S. Bastos, "Vigas de Concreto Armado"
(Unesp Bauru, 2024), whole, simple cases by hand, and lines of a building."""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from core import (bim_members, calc_beam_bars, calc_beams, calc_criteria,
                  calc_engine)
from core import concrete_strength as cs
from core import nbr6118 as code
from core.bim_members import Beam
from core.calc_answer import Answer
from core.calc_beam_bars import Bars, Loops
from core.calc_beams import Hold, Hung, Run, Span, Stretch
from core.calc_checks import FAIL, PASS, UNVERIFIED
from core.calc_criteria import Criteria
from core.nbr6118 import Concrete
from tests.test_calc_model import House, solid
from tests.test_steel_code import real

CM2 = 1e-4
solved = pytest.mark.skipif(calc_engine.find_calc() is None,
                            reason="the analysis is not installed")


def run(spans, load, ends, *, b=.19, h=.60, grade=30, cover=.02, use=.2312,
        gamma=1.4, faces=.15, flange=None, exposure=1, how=None, twist=0.0,
        points=()) -> Run:
    """Spans under an even ``load`` (kN/m, characteristic) with the moments
    ``ends`` over the supports, ``use`` of it all being of use; ``points``
    are forces ``(x, kN)`` of the beams that rest on it."""
    x, v, m, at = [], [], [], 0.0
    holds = [Hold(0.0, -faces, faces, "column", "P1")]
    for k, long in enumerate(spans):
        u = np.linspace(0, long, int(round(long / .05)) + 1)
        a, c = ends[k], ends[k + 1]
        up = load * long / 2 + (c - a) / long
        shear, bend = up - load * u, a + up * u - load * u * u / 2
        for p, kn in points:
            if at < p < at + long:
                q = p - at
                shear += np.where(u < q, kn * (1 - q / long), -kn * q / long)
                bend += np.where(u < q, kn * (1 - q / long) * u, kn * q * (
                    1 - u / long))
        x.append(at + u)
        v.append(shear)
        m.append(bend)
        at += long
        holds.append(Hold(at, at - faces, at + faces, "column", f"P{k + 2}"))
    x, v, m = (np.concatenate(q) for q in (x, v, m))
    ones = np.ones(len(x))
    beam = Beam(id=1, kind="beam", group="beam", name="VS1", at=np.array(
        (0.0, 0.0, 0.0)), along=np.array((1.0, 0.0)), length=at + 2 * faces,
        width=b, height=h)
    beam = Beam(**{**vars(beam), "at": np.array((-faces, 0.0, 0.0))})
    parts = [Span(holds[k].x, holds[k + 1].x, holds[k].high,
                  holds[k + 1].low, holds[k], holds[k + 1],
                  (k > 0, k < len(spans) - 1)) for k in range(len(spans))]
    wide = flange or (b, 0.0)
    out = Run(
        "VS1", "s", [Stretch(beam, -faces, 1, 1.0)], holds, parts,
        [Hung(p, "V9", gamma * kn, 1.0, "N1") for p, kn in points], x,
        b * ones, h * ones, (wide[0] * ones, wide[1] * ones),
        (b * ones, 0 * ones), 0 * m[None], gamma * v[None], gamma * m[None],
        twist * gamma * np.ones((1, len(x))), 0 * m[None], ["N1"],
        {k: (m[None] * (1 - use * (1 - psi)), ["S1"]) for k, psi in (
            ("quasi", .3), ("frequent", .4), ("rare", 1.0))},
        0 * m[None], (m * use)[None], Concrete(grade, rock="basalt"), cover, exposure, .019,
        135.0, {**calc_criteria.SUGGESTED["design"], "loaded": 5.0,
                "flange": False, **(how or {})})
    return out


@pytest.fixture
def vs1():
    """After his redistribution (19.7.4), kN and m."""
    return run((7.19, 7.19), 22.62, (-11.71, -115.07, -32.22))


def armed(r, low, high, loops=((.005, .20),)):
    """The bars of the example, straight from end to end."""
    bars = [Bars("low", "CA-50", d, n, a, b, (.15, .15)) for d, n, a, b in
            low] + [Bars("high", "CA-50", d, n, a, b, (.45, .45), layer)
                    for d, n, a, b, layer in high]
    rods = calc_beam_bars.rods_of(r, bars, loops[0][0])
    end = float(r.x[-1])
    hoops = calc_beam_bars.hoops_of(r, [Loops(
        "CA-60", d, 2, s, .15, end - .15, 1.52) for d, s in loops])
    return calc_beams.verify(r, rods, hoops)


def of(verdict, name, k=0):
    return [c for c in verdict.checks if c.name == name][k]


def test_the_beam_of_the_book(vs1):
    r = vs1
    end = 14.38
    got = armed(r, [(.0125, 4, -.12, end + .12)], [
        (.0125, 3, -.12, end + .12, 0), (.0125, 3, 4.9, 9.4, 1)])
    a = got.asked
    # 5.15 and 4.32 cm² in the spans, 7.32 over P2 (d of 57 and 55 cm).
    assert r.m.max() / 1.4 == pytest.approx(87.35, rel=.004)
    left = r.x < 7.19
    assert a.low[left].max() / CM2 == pytest.approx(5.15, rel=.02)
    # He reads 73.28 kNm off the program where statics give 75.45.
    assert r.m[0][~left].max() / 1.4 == pytest.approx(75.45, rel=.002)
    assert a.low[~left].max() / CM2 == pytest.approx(
        4.32 * 75.45 / 73.28, rel=.02)
    assert a.d_high[r.at(7.19)] == pytest.approx(.552, abs=.002)
    # He takes the moment at the axis; over 30 cm of column it is rounded.
    peak = cs.flexure(r.concrete, code.fyd("CA-50"), 161.1, .19, .55)[0]
    assert peak / CM2 == pytest.approx(7.32, rel=.02)
    assert .90 * peak < a.high.max() < peak
    # The least stirrups are enough: 1.84 cm²/m.
    assert a.least_hoops.max() / CM2 == pytest.approx(1.84, abs=.01)
    assert a.hoops.max() < a.least_hoops.max()
    assert of(got, "Stirrups, shear and torsion").result == PASS
    assert a.shift == pytest.approx([.552] * 2, abs=.02)
    # 2.16 cm² to hold at P1, by 93.7 kN.
    end_ = of(got, "Bottom steel held at the last support")
    assert end_.limit / CM2 == pytest.approx(2.16, rel=.01)
    # A third of the steel of the span at P1, a quarter at P2.
    carried = [c for c in got.checks
               if c.name == "Bottom steel carried into the supports"]
    assert carried[0].limit == pytest.approx(a.low[left].max() / 3)
    assert carried[1].limit == pytest.approx(a.low[left].max() / 4)


def test_the_sag_and_the_crack_of_the_book(vs1):
    r = vs1
    end = 14.38
    got = armed(r, [(.0125, 4, -.12, end + .12)], [
        (.010, 2, -.12, end + .12, 0), (.0125, 1, 4.9, 9.4, 0),
        (.0125, 3, 4.9, 9.4, 1)])
    # 0.60 cm at once and 1.09 in time, with one stiffness for the whole
    # span; by its parts (Figure 17.3) the ends, less cracked, are stiffer.
    m, _n = r.service["quasi"]
    whole = np.full(len(r.x), 51508.0)
    one = calc_beams._bend(r, m[0], whole)
    assert one[r.x < 7.19].max() == pytest.approx(.0062, abs=2e-4)
    assert got.sags[0]["now"] == pytest.approx(.0060, abs=.0008)
    assert got.sags[0]["whole"] / got.sags[0]["now"] == pytest.approx(
        1.8195, abs=.006)
    assert of(got, "Sag in time (l/250)").result == PASS
    # 0.11 mm over P2, a little less for the rounded moment.
    r2 = run((7.19, 7.19), 22.62, (-11.71, -115.07, -32.22), faces=.001)
    got = armed(r2, [(.0125, 2, -.12, end + .12)], [
        (.0125, 3, -.12, end + .12, 0), (.0125, 3, 4.9, 9.4, 1)])
    crack = of(got, "Cracks at the top")
    assert crack.value == pytest.approx(.112e-3, abs=.006e-3)
    assert crack.limit == .4e-3


def test_the_simple_beam_of_the_sag():
    """V 16.12: 1.57 cm and 3.64 in time, against 4.00."""
    r = run((10.0,), 20.0, (0.0, 0.0), b=.20, h=.80, grade=20, use=.5,
            how={"loaded": 1.0})
    got = armed(r, [(.020, 4, -.12, 10.12)], [(.005, 2, -.12, 10.12, 0)])
    assert got.sags[0]["now"] == pytest.approx(.0157, rel=.015)
    assert got.sags[0]["whole"] == pytest.approx(.0364, abs=.0008)
    walls = of(got, "Sag after the walls are up (l/500 and 10 mm)")
    assert walls.result == FAIL and walls.limit == .010


def test_a_cantilever_goes_down_with_the_span_it_goes_on_from():
    """By statics: u = θ·a + q·a⁴/8EI down at the tip, the span lifting
    it."""
    r = run((4.0, 1.5), 10.0, (0.0, -11.25, 0.0))
    r.spans[1].right = None
    r.spans[1].high = 5.5
    r.holds.pop()
    ei = np.full(len(r.x), 20000.0)
    m, _n = r.service["rare"]
    down = calc_beams._bend(r, m[0], ei)
    turn = 10 * 4 ** 3 / 24 / 20000 - 11.25 * 4 / 3 / 20000
    want = 10 * 1.5 ** 4 / 8 / 20000 - turn * 1.5
    assert down[-1] == pytest.approx(want, rel=2e-3)
    assert down[r.at(2.0)] == pytest.approx(
        5 / 384 * 10 * 256 / 20000 - 11.25 * 16 / 16 / 20000, rel=2e-3)


def test_the_steel_grows_from_ten_diameters_past_its_end():
    r = run((6.0,), 10.0, (0.0, 0.0))
    rod = calc_beams.Rod(0.0, .03, 1.0, 5.0, (0, 0), .0125, "CA-50")
    got = calc_beams.worth(r, [rod], True)
    lb = code.basic_anchorage(r.concrete, "CA-50", .0125, True)
    at = [r.at(x) for x in (1.0, 1.125, 3.0)]
    assert got[at] / rod.area == pytest.approx([0, 0, 1], abs=.03)
    j = r.at(1.0 + (.125 + lb) / 2)
    assert got[j] / rod.area == pytest.approx(.5, abs=.08)
    # With a hook and concrete beside it, 0.7 of the length.
    hooked = calc_beams.Rod(0.0, .03, 1.0, 5.0, (.15, 0), .0125, "CA-50")
    assert calc_beams.holding_of(r, hooked, 0) == pytest.approx(.7 * lb)
    corner = calc_beams.Rod(.06, .03, 1.0, 5.0, (.15, 0), .0125, "CA-50")
    assert calc_beams.holding_of(r, corner, 0) == pytest.approx(lb)


def test_what_hangs_another_beam():
    """C 5.18: 420 kN of design ask for 9.66 cm² over the depth, on top of
    what the shear asks for there."""
    r = run((10.0,), 0.001, (0.0, 0.0), b=.40, h=1.20, points=((5.0, 300.0),),
            cover=.025)
    got = armed(r, [(.025, 6, -.12, 10.12)], [(.0125, 2, -.12, 10.12, 0)], (
        (.008, .10),))
    c = of(got, "Hanging steel where other beams rest on it")
    a = got.asked
    need = max(a.hoops[r.at(5.0)], a.least_hoops[r.at(5.0)]) * 1.20
    assert (c.limit - need) / CM2 == pytest.approx(9.66, rel=.01)
    crit = Criteria()
    d = calc_beam_bars.design(r, crit)
    assert of(d.verdict, "Hanging steel where other beams rest on it"
              ).result == PASS
    near = [k for k in d.loops if k.a < 5.0 < k.b]
    assert near[0].spacing < max(k.spacing for k in d.loops)


def test_torsion_puts_bars_on_every_side():
    """T 14.3: 4.01 cm² on each side and 2.51 above and below, at 38
    degrees with a wall of 10 cm; here the wall is the whole A/u."""
    r = run((1.65,), 4.375, (-92.42, 0.0), b=.35, h=.50, grade=25,
            cover=.025, twist=48.63, how={"model": 2, "angle": 38.0})
    a = calc_beams.asked(r)
    t = cs.Torsion.of(Concrete(25), .35, .50, .025 + .010, 38.0)
    along = 68.08 / (2 * t.inside * code.fyd("CA-50") * t.tan)
    assert a.sides.max() == pytest.approx(along * t.sides[1], rel=1e-3)
    plain = calc_beams.asked(run(
        (1.65,), 4.375, (-92.42, 0.0), b=.35, h=.50, grade=25, cover=.025,
        how={"model": 2, "angle": 38.0}))
    assert a.high.max() - plain.high.max() == pytest.approx(
        along * t.sides[0], rel=.01)
    # Below, the bending presses more than the torsion pulls.
    assert a.low[0] == 0
    assert a.leg.max() == pytest.approx(68.08 * t.tan / (
        2 * t.inside * 435 * code.MPA), rel=1e-3)


@pytest.mark.parametrize("spans, load, ends", [
    ((5.0,), 25.0, (-15.0, -15.0)), ((7.19, 7.19), 22.62, (
        -11.71, -115.07, -32.22)), ((4.0, 6.5, 3.0), 30.0, (
            -8.0, -90.0, -85.0, -5.0)), ((8.0,), 45.0, (-60.0, -60.0)),
    ((2.8, 5.2), 18.0, (0.0, -45.0, 0.0))])
@pytest.mark.parametrize("twist", [0.0, 4.0])
def test_the_bars_it_is_given_pass(spans, load, ends, twist):
    r = run(spans, load, ends, twist=twist)
    found = calc_beam_bars.three(r, Criteria())
    assert set(found) == {"least", "plain", "best"}
    for d in found.values():
        assert not calc_beam_bars.short(d), [
            (c.name, c.value, c.limit) for c in d.verdict.fails]
        for b in d.bars:
            assert b.length <= 12.0 + 1e-6
            if b.layer:
                assert b.d >= max(o.d for o in d.bars if o.face == b.face
                                  and o.layer == 0) - 1e-6
    assert found["least"].kg <= min(d.kg for d in found.values()) + 1e-6
    assert len(found["plain"].sizes) == 1


def test_what_does_not_fit_is_not_offered():
    r = run((7.0,), 90.0, (-150.0, -150.0), b=.12, h=.30)
    d = calc_beam_bars.design(r, Criteria())
    assert d is None or calc_beam_bars.short(d) or d.verdict.fails


def test_a_lattice_girder_in_place_of_stirrups():
    """Diagonals that lean take Asw/s·0.9·d·fywd·(cotg α + 1)·sen α."""
    r = run((4.0,), 8.0, (0.0, 0.0), b=.20, h=.32, grade=25, cover=.025)
    g = calc_beam_bars.Lattice("TR 25856", 1, .18, 3.82)
    d = calc_beam_bars.Design([Bars("low", "CA-50", .010, 2, -.12, 4.12, (
        .15, .15)), Bars("high", "CA-50", .008, 2, -.12, 4.12, (.12, .12))],
        [], g)
    v = calc_beam_bars.judge(r, d)
    turn = math.atan2(.25, .10)
    webs = 2 * code.area(.005) / .20
    want = webs * (1 / math.tan(turn) + 1) * math.sin(turn)
    assert v.hoops[r.at(2.0)] == pytest.approx(want, rel=1e-6)
    # Its bottom chords work with the bars.
    assert v.low[r.at(2.0)] == pytest.approx(
        2 * code.area(.010) + 2 * code.area(.006), rel=1e-6)
    apart = of(v, "Distance between stirrups")
    assert apart.clause == "18.3.3.3.2" and apart.value == pytest.approx(.20)
    # Its steel: a chord, two chords and two diagonals that go up and down.
    long = 3.64
    web = 2 * 2 * math.hypot(.25, .10, .045) / .20
    assert g.kg == pytest.approx(7850 * long * (
        code.area(.008) + 2 * code.area(.006) + web * code.area(.005)))
    # It does not take torsion, nor serve in a beam much deeper.
    v = calc_beam_bars.judge(run((4.0,), 8.0, (0.0, 0.0), b=.20, h=.32,
                                 grade=25, cover=.025, twist=2.0), d)
    assert of(v, "Torsion with a lattice girder").result == FAIL
    v = calc_beam_bars.judge(run((4.0,), 8.0, (0.0, 0.0), b=.20, h=.50,
                                 grade=25, cover=.025), d)
    assert of(v, "The girder reaches the top of the beam").result == FAIL


# ---- what a review found, each by a small structure --------------------------------------------

def porch(link, level, *, tip=2.0, high=.50, widths=(.19,), grade=None,
          post=None, turn=0.0) -> dict:
    """A span of 6 m that goes on as a cantilever, under a slab; the beam in
    as many pieces as there are ``widths``."""
    kinds = {}
    base = link.types("beam")[0]["id"]
    for w in dict.fromkeys(widths):
        kinds[w] = link.run("type_duplicate", type=base, name=f"V{w}")["id"]
        link.run("type_set", type=kinds[w], params={
            "width": w, "height": high})
    out = {}
    for y in (0, 4):
        for x in (0, 6):
            link.run("column_create", position=(x, y), level=level[0],
                     height=3, rotation=turn)
        cuts = np.linspace(0, 6 + tip, len(widths) + 1) if len(
            widths) == 1 else (0, 2.5, 6 + tip)
        out[y] = [link.run("beam_create", start=(a, y), end=(b, y),
                           level=level[1], type=kinds[w], top_offset=0)["id"]
                  for a, b, w in zip(cuts, cuts[1:], widths)]
    for x in (0, 6, 6 + tip):
        link.run("beam_create", start=(x, 0), end=(x, 4), level=level[1],
                 type=kinds[widths[0]], top_offset=0)
    link.run("floor_create", boundary=((0, 0), (6 + tip, 0), (6 + tip, 4),
                                       (0, 4)), level=level[1],
             structural=True, **solid(link, .10))
    if post:
        link.run("column_create", position=(post, 0), level=level[1],
                 height=3)
        link.run("column_create", position=(post, 4), level=level[1],
                 height=3)
        for y in (0, 4):
            link.run("beam_create", start=(post, y), end=(post + 2, y),
                     level=level[2], type=kinds[widths[0]], top_offset=0)
    return out


def lines_of(make, how=None, criteria=None, use="home.living"):
    """The lines of beams of a structure, ready to be looked at."""
    from core import calc_loads
    from tests.test_calc_run import keep
    h = House(make, (0, 3, 6))
    if use != "home.living":
        for k in (1, 2):
            h.run(calc_loads.keep(h.scene, "storeys", f"n{k}", use=use))
    a = keep(h)
    s = a.s
    c = criteria or calc_criteria.of(h.scene)
    if how:
        c = Criteria({**c.data, "design": {**c["design"], **how}})
    members = bim_members.read(h.link)
    out = {}
    for line in s.lines:
        try:
            out[line.name] = calc_beams.run_of(s, a, line, members, c)
        except calc_beams.Unfit as why:
            out[line.name] = str(why)
    return out, c


@real
@solved
def test_a_cantilever_is_given_bars_that_pass_and_keeps_its_moment():
    runs, c = lines_of(porch)
    k = runs["V101"]
    assert [s.held for s in k.spans] == [True, False]
    got = calc_beam_bars.design(k, c)
    assert not got.verdict.fails
    root = k.m[:, k.at(6.0)].min()
    less, _c = lines_of(porch, {"redistribute": .75})
    # What hangs has no other way to go (14.6.4.3).
    assert less["V101"].m[:, k.at(6.0)].min() == pytest.approx(root)
    assert abs(less["V101"].m[:, -1]).max() < .5


def test_what_is_brought_down_stays_out_of_the_service():
    k = run((5, 5), 20, (0, -62.5, 0))
    k.how["redistribute"] = .8
    rare = k.service["rare"][0].copy()

    class Still:
        sway, cases = {}, []
    top = k.m.min()
    calc_beams._redistribute(k, Still())
    assert k.m.min() == pytest.approx(.8 * top)
    assert np.array_equal(k.service["rare"][0], rare)


@real
@solved
def test_a_short_end_with_a_load_is_a_corbel():
    runs, _c = lines_of(lambda link, level: porch(link, level, tip=.45))
    k = runs["V101"]
    assert k.corbels and "22.5.1" in k.corbels[0][1]
    d = calc_beam_bars.design(k, _c)
    told = [q for q in d.verdict.checks if q.name == "Corbel at its end"]
    assert told and told[0].result == UNVERIFIED


@real
@solved
def test_a_column_that_stands_on_a_beam_does_not_hold_it():
    runs, c = lines_of(lambda link, level: porch(link, level, post=3.0))
    k = runs["V101"]
    assert [round(h.x, 2) for h in k.holds] == [0, 6]
    (x, force), = [p for p in k.points if abs(p[0] - 3) < .1]
    assert force.max() > 5
    # The most moment is under it, and its bars go by.
    assert abs(k.x[k.m.max(0).argmax()] - 3) < .6


def test_a_force_beside_the_face_counts_by_how_far_it_is():
    k = run((6,), 10, (0, 0), h=.60, points=((.35, 200),))
    k.hung = []
    k.points = [(.35, np.array([1.4 * 200]))]
    d = np.full(len(k.x), .55)
    near = calc_beams._near_supports(k, d)[0, k.at(.16)]
    whole = abs(k.v[0, k.at(.16)])
    even = abs(k.v[0, k.at(.15 + .275)])
    # What goes to the other support is already off past the force.
    far = .35 / 6
    assert near == pytest.approx(even + 280 * (far + (1 - far) * .35 / 1.1),
                                 rel=.02)
    assert near < whole


@real
@solved
def test_each_place_by_its_own_section_and_the_weakest_concrete():
    def two(link, level):
        return porch(link, level, widths=(.12, .25), high=.45)
    runs, c = lines_of(two)
    k = runs["V101"]
    want = calc_beams.asked(k)
    i = k.at(.40)
    s = calc_beams.shear_of(k, .45 - .025 - .0125, .12)
    alone = float(np.abs(k.v[:, i]).max() / s.strut)
    assert want.struts[i] >= .9 * alone
    ids = [q.member.id for q in k.stretches]
    data = {**c.data, "pieces": {str(ids[0]): {"grade": 40}}}
    mixed, _c = lines_of(two, criteria=Criteria(data))
    assert mixed["V101"].concrete.grade == c.grade("beam", ids[1])


def test_pulled_all_over_the_concrete_takes_no_shear():
    k = run((4,), 43.75 / 1.4, (0, 0))
    k.n[:] = 400
    want = calc_beams.asked(k)
    k.n[:] = 0
    free = calc_beams.asked(k)
    i = k.at(.5)
    d = float(want.d_low[i])
    v = float(calc_beams._near_supports(k, np.full(len(k.x), d))[0, i])
    assert want.hoops[i] == pytest.approx(v / (.9 * d * 435e3), rel=.03)
    assert free.hoops[i] == 0


def test_a_sag_that_goes_up_is_held_to_the_same():
    k = run((1.0, 8.0), 30, (0, -240, 0), h=.35)
    bars = [Bars("low", "CA-50", .020, 4, 0, 9), Bars(
        "high", "CA-50", .020, 4, 0, 9)]
    got = calc_beam_bars.judge(k, calc_beam_bars.Design(bars, [Loops(
        "CA-60", .005, 2, .10, .2, 8.8)]))
    up = [c for x, c in got.rows if c.name == "Sag in time (l/250)"
          and x < 1]
    assert up and up[0].value > 0 and up[0].used > 0


@real
@solved
def test_a_gym_has_to_be_steady():
    runs, c = lines_of(porch, use="club.gym")
    assert runs["V101"].steady == ("gym",)
    rows = calc_beam_bars.design(runs["V101"], c).verdict.rows
    assert [r.limit for _x, r in rows if r.clause == "23.3"][0] == \
        pytest.approx(1.2 * 8)
    homes, _c = lines_of(porch)
    assert homes["V101"].steady == ()


def test_hooks_that_open_do_not_take_torsion():
    k = run((5,), 25, (0, 0), twist=6.0)
    rods = calc_beam_bars.rods_of(k, [Bars("low", "CA-50", .016, 3, 0, 5),
                                      Bars("high", "CA-50", .010, 2, 0, 5)],
                                  .008)
    hoops = calc_beam_bars.hoops_of(k, [Loops("CA-50", .008, 2, .10, .2,
                                              4.8)])
    assert not [c for c in calc_beams.verify(k, rods, hoops).checks
                if c.name.startswith("Hooks")]
    for h in hoops:
        h.hook = 90.0
    assert [c for c in calc_beams.verify(k, rods, hoops).checks
            if c.name.startswith("Hooks") and c.result == FAIL]


def test_without_its_flange_a_slab_still_holds_a_beam():
    k = run((8,), 20, (0, 0), b=.12)
    rows: list = []
    calc_beams._slender(k, rows)
    assert rows and rows[0][1].result == UNVERIFIED
    k.braced = np.ones(len(k.x), bool)
    rows = []
    calc_beams._slender(k, rows)
    assert not rows


@real
@solved
def test_bars_stay_in_a_column_that_is_turned():
    runs, c = lines_of(lambda link, level: porch(link, level, turn=30))
    k = runs["V101"]
    hold = k.holds[0]
    assert hold.within[0] > hold.low + .02
    got = calc_beam_bars.design(k, c)
    first = min(b.a for b in got.bars if b.face == "low")
    assert first >= hold.within[0] + k.cover - 1e-3


def test_bars_alike_side_by_side_are_one():
    k = run((4, 4, 3), 20, (0, -30, -30, 0))
    got = calc_beam_bars.design(k, Criteria())
    low = [b for b in got.bars if b.face == "low" and b.base]
    assert len(low) == 1 and low[0].length <= 12.0 + 1e-6
    assert not calc_beam_bars.short(got)


def test_the_axial_force_opens_the_cracks():
    k = run((5,), 12, (0, 0))
    rods = calc_beam_bars.rods_of(k, [Bars("low", "CA-50", .010, 3, 0, 5),
                                      Bars("high", "CA-50", .010, 2, 0, 5)],
                                  .005)
    rows: list = []
    calc_beams._cracks(k, rows, rods)
    before = max((c.value for _x, c in rows), default=0)
    k.pull = {"frequent": np.full(k.m.shape, 120.0)}
    rows = []
    calc_beams._cracks(k, rows, rods)
    assert max(c.value for _x, c in rows) > before


def test_the_engineer_may_accept_a_little_less_steel():
    k = run((5,), 40, (0, 0))
    i = k.at(2.5)
    whole = float(calc_beams.asked(k).low[i])
    k.how["short"] = .03
    want = calc_beams.asked(k)
    assert float(want.low[i]) == pytest.approx(.97 * whole)
    # Never under the least of the code.
    light = run((5,), 4, (0, 0))
    least = float(calc_beams.asked(light).low.max())
    light.how["short"] = .03
    assert float(calc_beams.asked(light).low.max()) == pytest.approx(least)


@pytest.mark.parametrize("m, want", [(185.32, 7.13), (157.47, 6.06)])
def test_the_second_beam_of_the_book(m, want):
    """VS2, 14 × 70: the steel of its two spans and what cracks it (20.7 and
    20.8.1)."""
    c = Concrete(30, rock="basalt")
    a, _p, x = cs.flexure(c, code.fyd("CA-50"), m, .14, .65)
    assert float(a) / CM2 == pytest.approx(want, rel=.02)
    assert float(x) < cs.DEEPEST
    mr = cs.cracking(c, .14 * .70 ** 3 / 12, .35, "rect", for_sag=True)
    assert mr == pytest.approx(49.74, rel=2e-3)


def test_one_size_all_over_is_not_always_cheaper():
    """V-206 of the class: 2 ø 10 from end to end weigh 1.2 kg (28 %) more
    than 2 ø 8 and one more in the middle, and save 0.03 h."""
    plain = calc_beam_bars.Design([Bars("low", "CA-50", .010, 2, 0, 4.45)],
                                  [])
    least = calc_beam_bars.Design([
        Bars("low", "CA-50", .008, 2, 0, 4.45),
        Bars("low", "CA-50", .008, 1, 1.23, 3.21, base=False)], [])
    more = plain.kg - least.kg
    assert more == pytest.approx(1.2, abs=.05)
    assert more / least.kg == pytest.approx(.28, abs=.01)
    assert least.hours - plain.hours == pytest.approx(.03, abs=.01)


def test_the_beam_over_a_garage_of_the_book():
    """25 × 65 of C45 (Vigas, 21.6 and 21.7): the steel over its support, the
    least of it and the moment that cracks it."""
    c = Concrete(45)
    a, _p, x = cs.flexure(c, code.fyd("CA-50"), 276.91, .25, .61)
    assert float(a) / CM2 == pytest.approx(11.08, rel=.02)
    assert float(x) < cs.DEEPEST
    assert code.least_ratio(c) * .25 * .65 / CM2 == pytest.approx(3.15,
                                                                  abs=.02)
    assert cs.cracking(c, .25 * .65 ** 3 / 12, .325, "rect", for_sag=True) \
        == pytest.approx(100.34, rel=3e-3)


@real
@solved
def test_a_beam_at_the_foot_of_the_columns_is_held_by_them():
    def ground(link, level):
        kind = link.types("beam")[0]["id"]
        link.run("type_set", type=kind, params={"width": .19, "height": .40})
        for x in (0, 5, 10):
            for y in (0, 4):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3)
        for lv in level[:2]:
            for y in (0, 4):
                link.run("beam_create", start=(0, y), end=(10, y), level=lv,
                         top_offset=0)
            for x in (0, 5, 10):
                link.run("beam_create", start=(x, 0), end=(x, 4), level=lv,
                         top_offset=0)
        link.run("floor_create", boundary=((0, 0), (10, 0), (10, 4),
                                           (0, 4)), level=level[1],
                 structural=True, **solid(link, .10))
    runs, _c = lines_of(ground)
    foot = [r for r in runs.values() if isinstance(r, Run)
            and r.steady is None and r.length > 9]
    assert len(foot) == 2
    assert all([round(h.x) for h in r.holds] == [0, 5, 10] for r in foot)


@real
@solved
def test_a_load_at_the_tip_is_held_there():
    runs, c = lines_of(porch)
    k = runs["V101"]
    got = calc_beam_bars.design(k, c)
    tip = next(q for q in got.verdict.checks
               if q.name == "Top steel held at the tip")
    assert tip.result == PASS and tip.limit > 0
    alone, _c = lines_of(lambda link, level: porch(link, level, tip=.40))
    assert alone["V101"].corbels


def test_the_flange_over_a_support_is_as_wide_as_what_it_pulls():
    k = run((6,), 25, (-40, -40), flange=(.99, .10))
    k.braced[:] = True
    wide = calc_beams._over_supports(k)
    x = k.x[k.m[0] < 0]
    far = 2 * x[x < 3].max()
    assert wide[k.at(.2)] == pytest.approx(.19 + .2 * far, abs=.02)
    assert wide[k.at(.2)] < .99
    least = calc_beams._least(k, "CA-50", False, .55)
    assert least[k.at(.2)] > code.least_ratio(k.concrete) * .19 * .60


# ---- what the criteria say of the bars ------------------------------------------------------------

def bent(r, **rules):
    """The beam given its bars by those rules, which pass but for what hangs
    on its section."""
    r.rules = {**r.rules, **rules}
    d = calc_beam_bars.design(r, Criteria())
    assert d is not None and not calc_beam_bars.short(d), [
        c.name for c in d.verdict.fails]
    return d


def tops(d, base=None):
    return sorted((b for b in d.bars if b.face == "high" and base in (
        None, b.base)), key=lambda b: b.a)


def test_bars_that_only_hold_the_stirrups(vs1):
    """Between those over the supports, 20 cm beside them and no shorter than
    they are asked to be."""
    d = bent(vs1, hangers="lapped", shortest=2.0)
    over, hang = tops(d, False), tops(d, True)
    assert over and hang and all(b.count >= 2 for b in over if not b.layer)
    first = [b for b in over if not b.layer]
    for h in hang:
        assert h.b - h.a >= 2.0 - 1e-6
        ends = [q for b in first for q in (b.a, b.b)]
        assert h.legs[0] or min(abs(h.a + .20 - q) for q in ends) < .011 \
            or h.b - h.a < 2.02
    # Something is at the top all along.
    x = np.linspace(.2, 14.1, 200)
    assert all(any(b.a <= u <= b.b for b in (*over, *hang)) for u in x)


def test_the_part_the_bars_from_end_to_end_take(vs1):
    few = bent(vs1)
    many = bent(vs1, part_low=1.0, part_top=.5)
    assert not [b for b in many.bars if b.face == "low" and not b.base
                and b.b - b.a < 5]
    assert max(b.count for b in many.bars if b.base and b.face == "low"
               ) > max(b.count for b in few.bars if b.base and b.face
                       == "low") or few.bars != many.bars
    for b in many.bars:
        if b.face == "low" and not b.layer:
            assert len(set(b.across or range(b.count))) == b.count


def test_bars_between_those_from_end_to_end(vs1):
    """Three from corner to corner: what is put between goes in the gaps."""
    got = calc_beam_bars.spots(vs1, .30, .005, .016, 3, 3)
    half = .15 - vs1.cover - .005 - .008
    assert got == pytest.approx((-2 * half / 3, -half / 3, half / 2), abs=1e-3)
    assert calc_beam_bars.spots(vs1, .30, .005, .016, 2, 2) == pytest.approx(
        (-half / 3, half / 3), abs=1e-3)


def test_a_single_span_alike_at_its_ends_and_what_reinforces_it_centred():
    r = run((7.0,), 30, (-80, -95))
    d = bent(r)
    e = bent(run((7.0,), 30, (-80, -95)), alike=.30, centred=True)
    ends = [[(round(b.b - b.a, 2), b.count, b.d) for b in tops(e, False)
             if (b.a + b.b > 7.0) == k] for k in (False, True)]
    assert ends[0] == ends[1] and ends[0]
    for b in e.bars:
        if b.face == "low" and not b.base and not any(b.legs):
            assert (b.a + b.b) / 2 == pytest.approx(3.5, abs=.02)
    assert e.kg >= d.kg - .5


def test_hooks_and_bends_of_the_criteria(vs1):
    d = bent(vs1, top=.75, low=.25)
    assert max(b.legs[0] for b in tops(d)) == pytest.approx(.75)
    low = [b for b in d.bars if b.face == "low" and b.legs[0]]
    assert low and all(b.legs[0] >= .25 - 1e-9 for b in low)


def test_stirrups_by_the_criteria():
    def made(**rules):
        r = run((6.0,), 60, (-60, -160), b=.25, h=.50)
        r.rules = {**r.rules, **rules}
        d = calc_beam_bars.design(r, Criteria())
        return r, d
    _r, d = made()
    _r, even = made(even=True)
    gaps = [round(q.spacing, 2) for q in even.loops]
    assert gaps[0] == pytest.approx(gaps[-1], abs=.011)
    # Into the supports: to their axis, and to near their far side.
    reach = {}
    for how in ("face", "axis", "out"):
        r, e = made(column=how)
        reach[how] = e.loops[0].a
    hold = r.spans[0].left
    assert reach["face"] > hold.high > reach["axis"] > hold.x - 1e-6 \
        > reach["out"] > hold.low
    # A stretch may be as short as it is let.
    assert len(made(run=.10)[1].loops) >= len(made(run=1.5)[1].loops)
    # Thicker ones where thin ones would stand too near.
    r = run((6.0,), 85, (-60, -260), b=.25, h=.60)
    r.rules = {**r.rules, "sizes": True}
    want = calc_beams.asked(r, [], ("CA-60", .005))
    loops = calc_beam_bars.stirrups(r, want, "CA-60", .005, [
        ("CA-50", .008), ("CA-50", .010)])
    assert len({q.d for q in loops}) > 1
    assert all(q.spacing >= .10 - 1e-6 for q in loops if q.d > .005)


def _heavy(**rules):
    r = run((6.0,), 60, (-60, -160), b=.25, h=.50)
    return r, bent(r, **rules)


def test_how_far_the_reinforcement_goes_by_the_criteria(vs1):
    """The top one past each face and that of the bottom along the span; of
    both sides of a support alike; of two supports as one."""
    r, d = _heavy(past=[.35, .30, .30], under=[.75, .70])
    for b in d.bars:
        if b.base or b.face == "sides" or b.across is None:
            continue
        past = (.35, .30)[min(b.layer, 1)]
        if b.face == "high":
            into = 5.85 - b.a if b.legs[1] else b.b - .15
            assert into >= past * 5.70 - 1e-3
        elif not any(b.legs):
            assert b.b - b.a >= (.75, .70)[min(b.layer, 1)] * 5.70 - 1e-3
    mid = vs1.holds[1]
    for b in tops(bent(vs1, over=1.0), False):
        if b.a < mid.low and b.b > mid.high and not any(b.legs):
            assert mid.low - b.a == pytest.approx(b.b - mid.high, abs=2e-3)
    _r, one = _heavy(join=.10)
    assert any(b.legs[0] and b.legs[1] for b in tops(one, False)) \
        or not tops(one, False)


def test_layers_rows_and_the_needle_by_the_criteria():
    _r, d = _heavy()
    _r, e = _heavy(row=[[3, .25]])
    for face in ("high", "low"):
        assert max(b.count for b in e.bars if b.face == face) <= 3
    r = run((6.0,), 40, (-40, -80), b=.30, h=.50)
    assert all(not b.layer for b in bent(r, layers=[[1, .55]]).bars)
    r = run((6.0,), 60, (-60, -160), b=.25, h=.50)
    some = [calc_beam_bars.per_layer(replace(r, rules={
        **r.rules, "needle": n}), .25, .0063, .016, True)
        for n in (.02, .035, .06)]
    assert some[0] >= some[1] > some[2]


def test_hooks_anchorages_and_whole_lengths_by_the_criteria():
    _r, d = _heavy(down=.60)
    assert all(leg >= .44 for b in tops(d) for leg in b.legs if leg)
    assert min(leg for b in tops(_heavy()[1]) for leg in b.legs if leg) < .2
    _r, d = _heavy(step=.25)
    free = [b for b in d.bars if b.face in ("high", "low") and not all(
        b.legs)]
    assert free and all(abs((b.b - b.a + sum(b.legs)) / .25 - round((
        b.b - b.a + sum(b.legs)) / .25)) < 1e-2 for b in free)
    # In a column of 1.40 m they are held straight from its near face.
    r = run((6.0,), 40, (-60, -60), b=.25, h=.50, faces=.70)
    d = bent(r, inside=.50)
    first = tops(d, True)[0]
    assert first.legs == (0.0, 0.0) and first.a > r.holds[0].low + .10
    assert r.spans[0].low - first.a >= calc_beam_bars.code.basic_anchorage(
        r.concrete, first.steel, first.d, False) - 1e-3
    short = _heavy(hold=1.0)[1]
    assert sum(b.b - b.a for b in short.bars) > sum(
        b.b - b.a for b in _heavy()[1].bars)


def test_stretches_of_stirrups_and_skin_by_the_criteria():
    _r, d = _heavy(run=.10, run_part=.30)
    assert all(q.b - q.a >= .30 * 5.70 - .35 for q in (
        d.loops[0], d.loops[-1]))
    _r, d = _heavy(run=.10, run_middle=.95)
    assert len(d.loops) <= len(_heavy(run=.10)[1].loops)

    def skin(**rules):
        r = run((6.0,), 50, (-60, -60), b=.25, h=.60)
        r.rules = {**r.rules, "skin": {**r.rules["skin"], **rules}}
        return calc_beam_bars._sides_for(r, calc_beams.asked(
            r, [], ("CA-50", .0063)), Criteria(), .0063, 1.0)
    assert not skin()                     # 60 cm high, and no higher
    (usual,), (near,), (much,) = (skin(**{"from": .50, **more}) for more in (
        {}, {"apart": .08}, {"least": .003}))
    assert near.count > usual.count
    assert much.count * calc_beam_bars.code.area(much.d) >= .003 * .15


def test_the_least_moments_of_the_criteria():
    """60 kN/m on 6 m held hard at both ends: P·L²/20 in the middle and /32
    over the supports, the rest as it was."""
    r = run((6.0,), 60, (-250, -10), b=.25, h=.50)
    was, whole = r.m.copy(), 1.4 * 60 * 36
    r.rules = {**r.rules, "least_low": 20.0, "least_top": 32.0}
    calc_beams._at_least(r)
    mid = r.at(3.0)
    assert r.m[0, mid] == pytest.approx(max(was[0, mid], whole / 20), rel=.01)
    assert r.m[0, -1] == pytest.approx(-whole / 32, rel=.01)
    assert r.m[0, 0] == pytest.approx(was[0, 0])
    s = r.x / 6
    same = (s > .76) & (s < .80) | (s > .2) & (s < .24)
    assert r.m[0, same].max() <= was[0, same].max() + 1e-6


def test_side_by_side_ties_and_clips():
    """Two stirrups at a place are worth two; each bar with no leg beside it
    gets a tie; a clip holds as two bars with hooks."""
    r = run((6.0,), 40, (-60, -60), b=.40, h=.50)
    one = calc_beam_bars.hoops_of(r, [Loops("CA-60", .005, 2, .20, .1, 5.9,
                                            1.7)])
    two = calc_beam_bars.hoops_of(r, [Loops("CA-60", .005, 2, .20, .1, 5.9,
                                            1.7, group=2)])
    a, b = (calc_beams.stirrups_at(r, h)[0][r.at(3.0)] for h in (one, two))
    assert b == pytest.approx(2 * a)
    d = calc_beam_bars.Design([Bars("low", "CA-50", .016, 4, 0, 6)], [
        Loops("CA-60", .005, 2, .20, .1, 5.9, 1.7)])
    d.ties = calc_beam_bars.tied(r, d, .005)
    assert len(d.ties) == 2 * d.loops[0].count
    clip = Bars("clip", "CA-50", .010, 2, 0, .60, (.3, 0.0), base=False)
    rods = calc_beam_bars.rods_of(r, [clip], .005)
    assert len(rods) == 4 and all(q.legs[0] > 0 == q.legs[1] for q in rods)
    assert clip.length == pytest.approx(1.5)


def test_the_moments_multiplied_apart():
    m = np.array([[-100.0, -50, 0, 40, 80]])
    rules = {**calc_criteria.SUGGESTED["beam"], "more_top": 1.2,
             "more_low": 1.1}
    got = calc_beams._amplified(m, rules)
    assert got == pytest.approx(np.array([[-120, -60, 0, 44, 88]]))
    got = calc_beams._amplified(m, {**rules, "peaks": True})
    assert got == pytest.approx(np.array([[-120, -55, 0, 42, 88]]))


def test_alike_at_ends_held_by_columns_of_two_widths():
    """Each end as far into the span from its own face, and inside the column
    that is there."""
    r = run((7.0,), 30, (-80, -95))
    wide = replace(r.holds[1], low=6.70, high=7.30)
    r.holds[1] = wide
    r.spans[0] = replace(r.spans[0], high=6.70, right=wide)
    d = bent(r, alike=.30)
    left, right = sorted(tops(d, False), key=lambda b: b.a)
    span = r.spans[0]
    assert left.b - span.low == pytest.approx(span.high - right.a, abs=2e-3)
    assert left.a == pytest.approx(r.holds[0].low + r.cover + left.d / 2)
    assert right.b == pytest.approx(wide.high - r.cover - left.d / 2)
    assert left.legs[0] and right.legs[1]


def test_the_other_spans_as_one(vs1):
    """What is over the middle column stays there; what ends in a column has
    its hook there alone, inside the beam."""
    d = calc_beam_bars.design(vs1, calc_criteria.Criteria())
    first = vs1.spans[0]
    own = [Bars("high", "CA-50", .0125, 2, -.12, 1.6, (.45, 0.0), base=False),
           Bars("high", "CA-50", .0125, 2, 5.4, 9.1, (0.0, 0.0), base=False),
           Bars("low", "CA-50", .010, 1, -.12, 5.0, (.15, 0.0), base=False)]
    bars = [b for b in d.bars if b.base] + own
    high = [b for b in calc_beam_bars.as_span(vs1, bars, first, "high")
            if b.face == "high" and not b.base]
    assert len(high) == 3
    last = max(high, key=lambda b: b.b)
    end = vs1.spans[-1]
    assert last.b <= end.right.high - vs1.cover and last.legs[1] \
        and not last.legs[0]
    assert end.high - last.a == pytest.approx(1.6 - first.low, abs=2e-3)
    low = [b for b in calc_beam_bars.as_span(vs1, bars, first, "low")
           if b.face == "low" and not b.base]
    assert len(low) == 2
    assert low[1].legs == (0.0, 0.0) and low[1].a == pytest.approx(
        end.left.x - .05)
    back = [b for b in calc_beam_bars.as_span(vs1, [replace(
        own[2], a=low[1].a, b=14.5, legs=(0.0, .15))], end, "low")]
    assert back[1].b == pytest.approx(7.19 + .05)
    assert back[1].legs[0] and not back[1].legs[1]


def test_no_bars_nearer_than_the_code_lets():
    """Of every beam the criteria arm from end to end with a part of its
    steel; and what is put by hand too near is told."""
    for load in range(30, 75, 9):
        for part in (.34, .5, .7):
            r = run((6.0,), load, (-20, -20), b=.25, h=.50)
            d = bent(r, part_low=part, part_top=part)
            assert not [c for c in d.verdict.fails
                        if c.name == "Clear distance between bars"], (
                load, part)
    d.bars.append(Bars("low", "CA-50", .0125, 1, 1.0, 5.0, across=(
        d.bars[0].across[0] + .016 if d.bars[0].across else -.07,),
        base=False))
    calc_beam_bars.judge(r, d)
    assert [c for c in d.verdict.fails
            if c.name == "Clear distance between bars"]


@pytest.mark.parametrize("d, layers", [(.016, 1), (.020, 2), (.025, 1)])
def test_clips_lie_over_the_bars_of_the_bottom(d, layers):
    r = run((6.0,), 30, (-40, -40), b=.25)
    bars = [Bars("low", "CA-50", d, 2, -.12, 6.12, (.2, .2), k, (), not k)
            for k in range(layers)]
    clip = Bars("clip", "CA-50", .0125, 2, -.12, .60, (.2, 0.0), base=False)
    rods = calc_beam_bars.rods_of(r, [*bars, clip], .0063)
    assert not calc_beam_bars._too_near(r, rods)
    low = max(q.z for q in rods if q.d == d)
    assert min(q.z for q in rods if q.d == .0125) - low >= (
        d + .0125) / 2 + max(d, .02) - 1e-6


def test_each_peak_is_multiplied_whole():
    rules = {**calc_criteria.SUGGESTED["beam"], "more_top": 1.2, "peaks": True}
    m = np.array([[-100.0, -50, 0, 60, 0, -40, -20, 0, 50, 0, -20]])
    got = calc_beams._amplified(m, rules) / np.where(m, m, 1)
    assert got[0, [0, 5, 10]] == pytest.approx(1.2)
    assert got[0, 1] == pytest.approx(1.1) and got[0, 3] == 1


def test_a_cut_keeps_its_lap():
    b = Bars("low", "CA-50", .0125, 2, 0.0, 6.0, (.15, .15))
    one, two = calc_beam_bars.cut(b, 5.9, .60, "after")
    assert one.b - two.a == pytest.approx(.60) and two.b == 6.0
    assert one.legs == (.15, 0.0) and two.legs == (0.0, .15)
    assert calc_beam_bars.cut(replace(b, b=.9), .4, .60, "middle") is None


@pytest.mark.parametrize("ends", [(-20, -200), (-60, -160), (-10, -220)])
def test_stirrups_the_same_from_both_ends(ends):
    r = run((6.0,), 65, ends, b=.25, h=.50)
    d = bent(r, even=True)
    at = [h.x for h in calc_beam_bars.hoops_of(r, d.loops)]
    whole = r.spans[0].low + r.spans[0].high
    assert at == pytest.approx([whole - x for x in reversed(at)], abs=2e-3)
    assert not [c for c in d.verdict.fails if "irrup" in c.name]


def test_ties_hold_the_bars_of_the_top_too():
    r = run((6.0,), 60, (-60, -160), b=.40, h=.50)
    bars = [Bars("low", "CA-50", .016, 2, -.1, 6.1),
            Bars("high", "CA-50", .010, 2, -.1, 6.1),
            Bars("high", "CA-50", .016, 2, 4.5, 6.1, base=False, across=(
                -.05, .05))]
    d = calc_beam_bars.Design(bars, [Loops("CA-50", .0063, 2, .15, .2, 5.8,
                                           1.6)])
    ties = calc_beam_bars.tied(r, d, .0063)
    assert {v for _x, v, *_z in ties} == {-.05, .05}
    assert min(x for x, *_r in ties) >= 4.5


def test_the_stirrups_go_up_to_every_support():
    """5 cm from the face, or less, however the stretches of a span fall; and
    no gap between them wider than they are apart."""
    for long in np.arange(3.6, 5.4, .15):
        r = run((float(long), 3.9), 28.0, (-20.0, -52.0, -25.0), b=.20, h=.60,
                grade=25, cover=.03, faces=.25, twist=1.5)
        d = calc_beam_bars.design(r, Criteria())
        at = np.array([h.x for h in calc_beam_bars.hoops_of(r, d.loops)])
        for span in r.spans:
            here = at[(at > span.low) & (at < span.high)]
            assert here[0] - span.low < .055 and span.high - here[-1] < .055
            assert np.diff(here).max() < .205, long
        assert not [c.name for c in d.verdict.fails if "Stirrups" in c.name]


def test_a_hook_in_a_thin_beam_that_goes_on():
    """12 cm that hold a beam: 10 cm are not there for the least of 9.4.2.5,
    but with concrete all about the hook and loads of homes the hook alone
    does (18.3.2.4.1)."""
    r = run((2.0,), 12.0, (0.0, 0.0), b=.12, h=.40, grade=25, cover=.03,
            faces=.06)
    rods = calc_beam_bars.rods_of(r, [Bars("low", "CA-50", .010, 2, -.025,
                                           2.025, (.15, .15))], .005)
    name = "Bars that go in the last support"

    def found():
        rows: list = []
        calc_beams._ends(r, rows, calc_beams.asked(r), rods, r.spans[0],
                         "CA-50")
        return {c.name: c.result for _x, c in rows}
    import core.calc_beams as beams
    kept, beams.concrete_beside = beams.concrete_beside, lambda *_a: .5
    try:
        assert found()[name] == FAIL
        r.homes = True
        got = found()
    finally:
        beams.concrete_beside = kept
    assert name not in got
    assert got["Bottom steel held at the last support"] == PASS


def test_a_narrow_beam_that_nothing_braces_is_told():
    """15.10 is a way to be sure, and not the limit."""
    r = run((2.5,), 10.0, (0.0, 0.0), b=.12, h=.40, grade=25, cover=.03)
    r.braced = r.x < 0
    rows: list = []
    calc_beams._slender(r, rows)
    assert rows[0][1].result == UNVERIFIED and rows[0][1].limit \
        == pytest.approx(.16)

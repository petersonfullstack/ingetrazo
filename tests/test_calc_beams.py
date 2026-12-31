# SPDX-License-Identifier: GPL-3.0-or-later
"""Beams held against their forces and given their bars (core/calc_beams.py,
core/calc_beam_bars.py): beam VS1 of P. S. Bastos, "Vigas de Concreto Armado"
(Unesp Bauru, 2024), whole, simple cases by hand, and lines of a building."""
from __future__ import annotations

import math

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
from core.calc_checks import FAIL, PASS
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
    assert of(v, "The girder reaches the top of the beam").result == PASS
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

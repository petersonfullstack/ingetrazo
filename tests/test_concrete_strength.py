# SPDX-License-Identifier: GPL-3.0-or-later
"""What sections resist (core/concrete_strength.py), against the worked
examples of P. S. Bastos, Unesp Bauru: "Flexão Normal Simples" (FS), "Força
Cortante" (FC), "Torção" (T), "Vigas" (V) and "Pilares" (P)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from core import concrete_strength as cs
from core import nbr6118 as code
from core.nbr6118 import MPA, Concrete

FY = code.fyd("CA-50")
CM2 = 1e-4


@pytest.mark.parametrize("grade, m, b, d, d2, flange, pulled, pressed, x", [
    (25, 219.80, .20, .45, .03, None, 13.41, 2.10, .45),       # FS 8.3, 1
    (30, 259.00, .14, .54, .04, None, 13.17, 1.82, .45),       # FS 8.3, 2 (2.03, off a table)
    (20, 210.00, .20, .45, .03, (1.00, .08), 11.23, 0, .11),   # FS 9.2.4, 1
    (20, 350.00, .20, .77, .03, None, 12.27, 0, .35),          # V 16.12
    (30, 161.10, .19, .55, .03, None, 7.32, 0, .21),           # V 19.7.3
    (30, 122.29, .19, .57, .03, None, 5.15, 0, .15),           # V 19.7.6
    (25, 129.39, .35, .46, .03, None, 7.03, 0, .16)])          # T 14.3.2
def test_bending(grade, m, b, d, d2, flange, pulled, pressed, x):
    a, c, at = cs.flexure(Concrete(grade), FY, m, b, d, d2=d2, flange=flange)
    # His tables round the coefficients to two digits.
    assert a / CM2 == pytest.approx(pulled, rel=.025)
    assert c / CM2 == pytest.approx(pressed, abs=.12)
    assert at == pytest.approx(x, abs=.011)


def test_a_neutral_axis_in_the_web():
    """FS 9.2.4, 2: M1 of the wings 61.68 kNm, x = 11.2 cm at x/d = 0.45."""
    c = Concrete(25)
    a, pressed, at = cs.flexure(c, FY, 112.0, .18, .25, flange=(.45, .07))
    assert at == pytest.approx(.448, abs=.003) and pressed < .05 * CM2
    push = .85 * c.fcd * (.27 * .07 + .18 * .8 * at * .25)
    assert a == pytest.approx(push / FY, rel=1e-6)


def test_bending_with_an_axial_force_by_statics():
    """A pull through the middle moves to the pulled steel, and a section
    pulled all over shares it between the two faces."""
    c = Concrete(25)
    d, h = .45, .50
    a0 = cs.flexure(c, FY, 100.0 - 50 * (d - h / 2), .2, d)[0]
    a, _p, _x = cs.flexure(c, FY, 100.0, .2, d, n=50.0, arm=d - h / 2)
    assert a == pytest.approx(a0 + 50 / FY)
    a, far, _x = cs.flexure(c, FY, 4.0, .2, d, d2=.05, n=100.0,
                            arm=d - h / 2)
    assert (a + far) * FY == pytest.approx(100)
    assert (a - far) * FY * .20 == pytest.approx(4.0)
    assert cs.flexure(c, FY, 100.0, .2, d, n=-50.0, arm=d - h / 2)[0] < \
        cs.flexure(c, FY, 100.0, .2, d)[0]


def test_the_fibres_and_the_block_agree():
    """17.2.2 e: the two diagrams give nearly the same."""
    c = Concrete(25)
    for m in (40.0, 120.0, 180.0):
        a, _p, _x = cs.flexure(c, FY, m, .20, .45)
        cut = cs.Cut.rectangle(c, FY, .20, .50, [(0, -.20, a)], cells=60)
        assert cut.takes(0.0, (0, 1)) == pytest.approx(m, rel=.02)


def test_a_section_pressed_or_pulled_evenly():
    c = Concrete(30)
    bars = [(x, y, 2e-4) for x in (-.06, .06) for y in (-.16, .16)]
    cut = cs.Cut.rectangle(c, FY, .20, .40, bars)
    assert cut.presses == pytest.approx(
        .85 * c.fcd * (.08 - 8e-4) + 8e-4 * 420 * MPA)
    assert cut.pulls == pytest.approx(8e-4 * FY)
    assert cut.used(cut.presses * 1.1, 0, 0) == pytest.approx(1.1)
    ns = cut.surface[0]
    assert (np.diff(ns, axis=1) > -1e-6).all()
    # The same both ways round, and less aslant than along its depth.
    assert cut.takes(500, (0, 1)) == pytest.approx(cut.takes(500, (0, -1)),
                                                   rel=1e-6)
    assert cut.takes(500, (1, 0)) < cut.takes(500, (1, 1)) < cut.takes(
        500, (0, 1))


@pytest.mark.parametrize("grade, v, b, d, angle, strut, alone, steel", [
    (25, 153.0, .14, .46, None, 279.5, 49.6, 5.73),      # FC 5.15.1.1
    (25, 153.0, .14, .46, 30, 242.0, 49.6, 4.17),        # FC 5.15.1.2
    (25, 2800., 1.00, 2.15, None, 9329, 1654, 13.59),    # FC 5.17.1
    (25, 2800., 1.00, 2.15, 45, 9329, 1654, 16.55),      # FC 5.17.2
    (30, 770.0, .40, 1.13, None, 2305, 393, 8.58)])      # FC 5.18
def test_shear(grade, v, b, d, angle, strut, alone, steel):
    s = cs.Shear(Concrete(grade), b, d, angle or 45, angle is not None)
    assert s.strut == pytest.approx(strut, rel=.006)
    assert s.alone == pytest.approx(alone, rel=.005)
    got = float(s.stirrups(v, "CA-50"))
    assert got / CM2 == pytest.approx(steel, rel=.012)
    assert s.takes(got, "CA-50") == pytest.approx(v, rel=1e-6)
    # CA-60 is counted on as CA-50 (17.4.2.2 b).
    assert s.stirrups(v, "CA-60") == pytest.approx(got, rel=1e-3)


def test_how_far_the_moments_go_along():
    """V 19.11: the whole d where the concrete alone takes the shear, and
    never less than half of it."""
    s = cs.Shear(Concrete(30), .19, .57)
    assert s.alone == pytest.approx(94.2, rel=.003)
    assert s.shift(93.7) == .57 and s.shift(134.0) == .57
    assert s.shift(450.0) == pytest.approx(.5 * .57 * 450 / (450 - s.alone))
    assert cs.Shear(Concrete(30), .19, .57, 30, True).shift(300) <= .57


def test_what_pressing_adds_to_the_concrete():
    assert cs.boost(0, 50, .08, .4 ** 2 * .2 / 6) == 1
    assert cs.boost(200, 50, .08, .032 / 6) == pytest.approx(
        1 + 200 / .08 * .032 / 6 / 50)
    assert cs.boost(5000, 50, .08, .032 / 6) == 2


def test_torsion():
    c = Concrete(25)                                     # T 14.3.6
    t = cs.Torsion.of(c, .35, .50, .04125, 38, wall=.10)
    assert t.inside == pytest.approx(.10) and t.around == pytest.approx(1.3)
    assert t.strut == pytest.approx(77.97, rel=.001)
    assert t.leg(68.08, "CA-50") / CM2 == pytest.approx(6.12, rel=.002)
    assert t.along(68.08, "CA-50") / CM2 == pytest.approx(10.02, rel=.002)
    assert t.least_along("CA-50") / CM2 == pytest.approx(1.03, abs=.01)
    assert cs.Torsion.of(c, .35, .50, .04125).wall == pytest.approx(
        .175 / 1.7)
    c = Concrete(30)                                     # T 15.2.9
    t = cs.Torsion.of(c, .19, .40, .03925)
    assert t.wall == pytest.approx(.064, abs=.0005)
    # He rounds twice the 3.925 cm to 7.9.
    assert t.inside == pytest.approx(.03563, rel=.007)
    assert t.around == pytest.approx(.864, rel=.004)
    assert t.strut == pytest.approx(21.50, rel=.015)
    assert t.along(14.36, "CA-60") / CM2 == pytest.approx(4.63, rel=.007)


def test_sag_of_a_simple_beam():
    """V 16.12: 1.57 cm at once and 3.64 cm in time."""
    c = Concrete(20, rock="basalt")
    assert c.ecs / MPA == pytest.approx(25545, rel=1e-3)
    ratio = code.E_S / c.ecs
    gross = .20 * .80 ** 3 / 12
    mr = cs.cracking(c, gross, .40, "rect", for_sag=True)
    assert mr == pytest.approx(70.72, rel=.002)
    x, second = cs.cracked(.20, .77, 12.6e-4, ratio)
    # He writes 22.58 cm, which is not the root of his x² + 10.358x - 797.5;
    # the inertia is the same.
    assert x == pytest.approx(.2353, rel=.001)
    assert second == pytest.approx(383483e-8, rel=.002)
    ei = cs.stiffness(c, 162.50, mr, gross, second)
    assert ei == pytest.approx(107854, rel=.002)
    now = 5 / 384 * 13.0 * 10 ** 4 / ei
    assert now == pytest.approx(.0157, rel=.002)
    assert now * (1 + cs.grows(1)) == pytest.approx(.0364, abs=2e-4)
    # Nothing is cracked under the moment that cracks it.
    assert cs.stiffness(c, 70, mr, gross, second) == c.ecs * gross


def test_the_creep_of_the_table():
    """Table 17.1."""
    for months, want in ((.5, .54), (1, .68), (2, .84), (5, 1.12),
                         (10, 1.36), (40, 1.89), (70, 2.0)):
        assert cs.creep(months) == pytest.approx(want, abs=.01)


def test_a_cracked_tee():
    """V 17.1: a bridge girder, x = 30.9 cm, I = 24 928 131 cm4 and a crack
    of 0.10 mm."""
    c = Concrete(40)
    x, i = cs.cracked(.25, 1.865, 137.2e-4, 6.56, pressed=16e-4, d2=.05,
                      flange=(3.25, .20))
    assert x == pytest.approx(.309, abs=1e-3)
    assert i == pytest.approx(24928131e-8, rel=.002)
    stress = 5477.5 * (1.865 - x) / i * 6.56
    assert stress / MPA == pytest.approx(224.3, rel=.003)
    assert cs.crack(.025, "CA-50", stress, .07264, c) == pytest.approx(
        .10e-3, abs=.005e-3)
    assert cs.cracking(c, .38958, 1.491, "tee", for_sag=False) \
        == pytest.approx(771.32, rel=.005)


def test_a_crack_over_a_support():
    """V 19.9: 0.11 mm. He takes 41.31 cm from the neutral axis to the bars
    where 55 - 13.89 is 41.11: 261.6 MPa, not 262.9."""
    c = Concrete(30)
    x, i = cs.cracked(.19, .55, 7.5e-4, 6.52, pressed=2.5e-4, d2=.03)
    stress = 99.11 * (.55 - x) / i * 6.52
    assert stress / MPA == pytest.approx(261.6, rel=.001)
    assert cs.crack(.0125, "CA-50", stress, .024983, c) == pytest.approx(
        .114e-3, abs=.003e-3)


#: N, h of the way, area, length, the first moment and the wholes by the
#: curvature and by κ: the examples of P 13.
SLENDER = [
    (30, 1400, .20, .100, 2.80, 29.40, 53.20, 44.53),     # 13.1.1
    (30, 1400, .20, .100, 4.80, 29.40, 99.40, 91.80),     # 13.1.2
    (30, 1960, .20, .100, 2.80, 41.16, 68.41, 62.35),     # 13.1.3
    (25, 385, .14, .042, 2.80, 7.39, 18.03, None),        # 13.1.4
    (25, 1554, .20, .140, 2.80, 32.63, 59.83, 49.43),     # 13.2.1
    (25, 1554, .20, .140, 4.60, 32.63, 106.02, 94.50),    # 13.2.2
    (30, 840, .15, .060, 2.80, 29.05, 48.14, 46.86),      # 13.2.3
    (30, 840, .15, .060, 2.80, 16.38, 35.45, 31.62),      # 13.2.4
    (25, 1250, .18, .090, 3.50, 30.00, 63.25, 60.42),     # 13.3.2
    (30, 588, .15, .045, 3.00, 11.47, 27.35, 24.19)]      # 13.3.3


@pytest.mark.parametrize("grade, n, h, area, long, first, curve, kappa",
                         SLENDER)
def test_the_second_order_of_a_column(grade, n, h, area, long, first, curve,
                                      kappa):
    c, slender = Concrete(grade), math.sqrt(12) * long / h
    args = (n, first, h, area, long, slender, c)
    assert cs.second_order(*args) == pytest.approx(curve, rel=.004)
    if kappa:
        assert cs.second_order(*args, by="stiffness") == pytest.approx(
            kappa, rel=.012)


def test_from_when_a_column_is_slender():
    """P 13.2.2, 13.2.3, 13.3.1 and 13.3.3."""
    assert cs.least_first(1400, .20) == pytest.approx(29.40)
    assert cs.end_factor(70, 35, 55.94) == pytest.approx(.8)
    assert cs.end_factor(35, 20, 16.38) == pytest.approx(.83, abs=.005)
    assert cs.end_factor(30, -30, 25.5) == pytest.approx(.4)
    assert cs.end_factor(20, -20, 37.5) == 1.0
    assert cs.end_factor(30, -30, 25.5, free=True) == 1.0
    assert cs.slender_from(.024, .18, .4) == pytest.approx(66.7, abs=.1)
    assert cs.slender_from(3500 / 588 / 100, .30, .4) == pytest.approx(
        68.7, abs=.2)
    assert cs.slender_from(0, .2, 1.0) == 35


#: The steel by the charts of Venturini, half on each of the two long faces.
CHARTS = [(30, .20, .50, .04, 1400, 53.20, 10.84),
          (30, .20, .50, .04, 1400, 99.40, 31.03),
          (30, .20, .50, .04, 1960, 68.41, 29.56),
          (25, .20, .70, .04, 1554, 106.02, 31.03),
          # Bars 4 cm deep, read on the chart of 0.25 h.
          (30, .15, .40, .0375, 840, 48.05, 24.83),
          (30, .15, .40, .0375, 840, 35.45, 15.67)]


@pytest.mark.parametrize("grade, h, b, d2, n, m, steel", CHARTS)
def test_the_steel_of_a_column(grade, h, b, d2, n, m, steel):
    c = Concrete(grade)
    low, high = 0.0, 80e-4
    for _k in range(14):
        a = (low + high) / 2
        bars = [(x, s * (h / 2 - d2), a / 8) for s in (-1, 1)
                for x in (-.3 * b, -.1 * b, .1 * b, .3 * b)]
        if cs.Cut.rectangle(c, FY, b, h, bars).used(n, 0, m) > 1:
            low = a
        else:
            high = a
    # Read off a chart to two digits.
    assert high / CM2 == pytest.approx(steel, abs=1.6)


def test_a_round_section():
    c = Concrete(25)
    turn = np.arange(8) * math.tau / 8
    bars = np.column_stack([.16 * np.cos(turn), .16 * np.sin(turn),
                            np.full(8, 2e-4)])
    cut = cs.Cut.circle(c, FY, .40, bars)
    assert cut.area == pytest.approx(math.pi * .04)
    ring = cut.contour(800)
    size = np.hypot(*ring.T)
    assert size.max() / size.min() < 1.03

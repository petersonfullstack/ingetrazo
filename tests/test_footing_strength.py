# SPDX-License-Identifier: GPL-3.0-or-later
"""Foundations against the worked examples of Bastos (UNESP): *Sapatas de
Fundação*, 1 to 9, and *Blocos de Fundação*, 1 to 3."""
import math

import numpy as np
import pytest
from shapely.geometry import Polygon, box

from core import footing_strength as foot
from core.nbr6118 import MPA, Concrete

C20, C25 = Concrete(20), Concrete(25)


def base(a, b):
    return box(-a / 2, -b / 2, a / 2, b / 2)


def moments(under, ap, bp):
    """At the sections within the column, along x and along y."""
    return tuple(foot.bending(under, way, c / 2 - .15 * c)[1]
                 for way, c in (((1, 0), ap), ((0, 1), bp)))


def test_a_footing_in_the_middle():
    # Example 1: 1,250 kN, 265 by 205, column 80 by 20.
    under = foot.pressure(base(2.65, 2.05), 1.4 * 1250)
    m = moments(under, .80, .20)
    assert m == pytest.approx((360.53, 389.24), rel=1e-3)
    assert foot.tie(m[0], .65) == pytest.approx(15.01e-4, rel=2e-3)
    assert foot.tie(m[1], .65) == pytest.approx(16.20e-4, rel=2e-3)
    assert foot.rigid(.70, 2.65, .80) and not foot.rigid(.60, 2.65, .80)


def test_a_footing_with_a_moment():
    # Example 3: 1,600 kN and 100 kNm, 300 by 220, column 100 by 20.
    under = foot.pressure(base(3.0, 2.2), 1.4 * 1600, 1.4 * 100)
    assert under.most == pytest.approx(381.8, rel=1e-3)
    assert float(under.at(-1.5, 0)) == pytest.approx(297.0, rel=1e-3)
    m = moments(under, 1.0, .20)
    assert m == pytest.approx((540.59, 540.10), rel=2e-3)
    assert foot.tie(m[0], .75) == pytest.approx(19.50e-4, rel=2e-3)


def test_a_footing_that_lifts_at_a_corner():
    # Example 4, second try: 591 kN/m² read off a chart.
    under = foot.pressure(base(2.2, 2.0), 1144, 1144 * .27, 1144 * .183)
    assert under.most == pytest.approx(591, rel=2e-2)
    assert 0.8 < under.part < 1
    whole = under.over(under.base)
    assert whole == pytest.approx((1144, 1144 * .27, 1144 * .183), rel=1e-6)


def test_a_footing_out_of_its_core():
    # Along one way: 2N / 3B(A/2 - e) (example c of 1.6.7.1).
    a, b, n, e = 3.0, 2.0, 500.0, .8
    under = foot.pressure(base(a, b), n, n * e)
    assert under.most == pytest.approx(2 * n / (3 * b * (a / 2 - e)))
    assert under.part == pytest.approx(3 * (a / 2 - e) / a)
    assert foot.pressure(base(a, b), n, n * 1.6) is None
    assert foot.pressure(base(a, b), -1) is None


def test_a_base_of_any_outline():
    # A trapezoid, its middle where the formula has it (1.12.3).
    b1, b2, a = 3.0, 1.5, 6.0
    shape = Polygon([(0, -b1 / 2), (a, -b2 / 2), (a, b2 / 2), (0, b1 / 2)])
    x = a / 3 * (b1 + 2 * b2) / (b1 + b2)
    under = foot.pressure(shape, 900, 900 * x)
    assert under.most == pytest.approx(900 / shape.area)
    turned = foot.pressure(shape, 900, 900 * (x + .4), 60)
    assert turned.over(shape) == pytest.approx((900, 900 * (x + .4), 60))


def test_a_strip_by_struts_and_by_bending():
    # Example 7: 200 kN on a metre, 190 wide, wall of 20.
    x = np.linspace(-.95, .95, 381)
    v, m = foot.along(x, [(-.95, .95, 200 / 1.9), (-.10, .10, -200 / .2)])
    assert m.max() == pytest.approx(42.50, rel=1e-3)
    assert abs(v).max() == pytest.approx(89.5, rel=1e-3)


def test_a_strap_beam():
    # Example 8: 550 kN on the edge, 4 m from the other column.
    e = 1.35 / 2 - .30 / 2 - .025
    r = 550 * 4.0 / (4.0 - e)
    assert e == pytest.approx(.50) and r == pytest.approx(628.6, rel=1e-4)
    x = np.linspace(0, 1.35, 2701)
    v, m = foot.along(x, [(0, 1.35, r / 1.35), (0, .30, -550 / .30)])
    assert v.min() == pytest.approx(-410.3, rel=1e-3)
    assert v[-1] == pytest.approx(78.6, rel=1e-3)
    assert m.min() == pytest.approx(-242.34, rel=1e-3)
    assert m[-1] == pytest.approx(-235.71, rel=1e-3)


def test_a_footing_under_two_columns():
    # Example 9: 900 and 1,560 kN 6.10 m apart on 8.10 m.
    x = np.linspace(0, 8.10, 16201)
    v, m = foot.along(x, [(0, 8.10, 303.7)], [
        (.175, -900), (6.275, -1560)])
    assert m.min() == pytest.approx(-1176.05, rel=1e-3)
    # Theirs is from the other end, and the resultant is 5 mm off.
    assert m.max() == pytest.approx(505.75, rel=4e-2)
    assert abs(v).max() == pytest.approx(1005.7, rel=1e-3)


def test_a_cap_on_two_piles():
    # Blocos, example 1, with what the moment puts on one of them.
    piles = [(-.40, 0), (.40, 0)]
    each = foot.shared(piles, 1.02 * 620, 10.0)
    assert each.max() == pytest.approx(328.7, rel=1e-3)
    n = 1.4 * 2 * each.max()
    got = foot.struts(piles, [n / 2] * 2, box(-.15, -.10, .15, .10), .45,
                      .30)
    assert got.angles[0] == pytest.approx(54.16, abs=.05)
    (_a, _b, f), = got.ties
    assert 1.15 * f / (500 * MPA / 1.15) == pytest.approx(8.79e-4, rel=3e-3)
    assert got.pile == pytest.approx(9.9 * MPA, rel=1e-2)
    assert got.column == pytest.approx(23.3 * MPA, rel=1e-2)
    assert foot.strut_most(C25, 2)[0] == pytest.approx(23.75 * MPA, rel=1e-3)
    with pytest.raises(foot.Unheld):
        foot.shared(piles, 620, 0, 4.4)


def test_a_cap_on_three():
    # Example 2: 5,000 kN on shafts of 70 cm, 250 apart.
    r = 2.5 / math.sqrt(3)
    piles = [(r * math.cos(a), r * math.sin(a)) for a in np.radians(
        (90, 210, 330))]
    n, a, d = 1.4 * 1.05 * 5000, .65, 1.48
    got = foot.struts(piles, [n / 3] * 3, base(a, a), d, .70)
    assert got.angles == pytest.approx([49.9] * 3, abs=.6)
    want = math.sqrt(3) * n * (2.5 * math.sqrt(3) - .9 * a) / (27 * d)
    assert len(got.ties) == 3
    for _p, _q, f in got.ties:
        assert f == pytest.approx(want, rel=2e-2)
    assert got.pile == pytest.approx(10.9 * MPA, rel=2e-2)


def test_a_cap_on_four():
    # Example 3, its column made square.
    piles = [(x, y) for x in (-.4, .4) for y in (-.4, .4)]
    side = math.sqrt(.20 * .75)
    got = foot.struts(piles, [1888.5 / 4] * 4, base(side, side), .54, .30,
                      1.4 * 1303)
    assert got.angles == pytest.approx([51.55] * 4, abs=.05)
    assert len(got.ties) == 4
    for _p, _q, f in got.ties:
        assert f / (500 * MPA / 1.15) == pytest.approx(6.10e-4, rel=5e-3)
    assert got.pile == pytest.approx(10.9 * MPA, rel=1e-2)
    assert got.column == pytest.approx(19.8 * MPA, rel=1e-2)


@pytest.mark.parametrize("sides, centre", [(5, 0), (5, 1), (6, 0), (6, 1)])
def test_caps_on_five_to_seven(sides, centre):
    # 9.3, 10.1 and 10.2: the pull along the sides.
    e, a, d, n = .90, .40, .75, 2000.0
    r = e / 2 / math.sin(math.pi / sides)
    piles = [(r * math.cos(t), r * math.sin(t)) for t in
             np.arange(sides) * 2 * math.pi / sides] + [(0, 0)] * centre
    each = n / len(piles)
    got = foot.struts(piles, [each] * len(piles), base(a, a), d, .30)
    want = each * (r - .25 * a) / d / (2 * math.cos(
        math.radians(90 - 180 / sides)))
    assert len(got.ties) == sides
    for _p, _q, f in got.ties:
        assert f == pytest.approx(want, rel=2e-2)
    # That of the pentagon as it is printed.
    if sides == 5:
        assert want == pytest.approx(.725 * each / d * (e - a / 3.4),
                                     rel=1e-2)


def test_a_cap_in_rows():
    # Six piles, three by two: the pushes along each row and each column.
    piles = [(x, y) for y in (-.45, .45) for x in (-.9, 0, .9)]
    column = base(.40, .40)
    got = foot.struts(piles, [200.0] * 6, column, .8, .30)
    long = [f for a, b, f in got.ties if abs(piles[a][1] - piles[b][1]) < .1]
    across = [f for a, b, f in got.ties if abs(piles[a][0] - piles[b][0])
              < .1]
    assert len(long) == 4 and len(across) == 3
    # No less than the moment at the section within the column asks for.
    assert sum(long) / 2 >= 400 * (.9 - .35 * .4) / .8 * .9
    assert sum(across) >= 600 * (.45 - .35 * .4) / .8 * .9


def test_what_each_pile_takes():
    # Six piles under 1,300 kN and 100 kNm (the example of 13).
    piles = [(x, y) for y in (0, .95) for x in (-.95, 0, .95)]
    got = foot.shared(piles, 1.1 * 1300, 100)
    assert got[:3] == pytest.approx((212.0, 238.3, 264.6), abs=.4)


def test_the_pile_itself():
    # Bored, 30 cm, C25, with 3.1 on the concrete: 346 kN in service.
    assert foot.pile_takes(.30, 25, 3.1) / 1.4 == pytest.approx(346, abs=1)
    area = math.pi * .09 / 4
    assert foot.pile_steel("bored_dry", .30, 400, 25, 3.1) == pytest.approx(
        (.004 * area, 2.0))
    steel, long = foot.pile_steel("bored_dry", .30, 700, 25, 3.1)
    assert long == 0
    assert foot.pile_takes(.30, 25, 3.1, steel) == pytest.approx(700)

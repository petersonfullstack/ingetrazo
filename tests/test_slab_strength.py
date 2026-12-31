# SPDX-License-Identifier: GPL-3.0-or-later
"""Plates of concrete against the worked examples of Bastos (UNESP, *Lajes de
Concreto* and *Sapatas de Fundação*, 2023) and, for punching, against the
closed forms of NBR 6118, 19.5."""
import math

import numpy as np
import pytest
from shapely.geometry import Point, box

from core import slab_strength as slab
from core.nbr6118 import MPA, Concrete

C25 = Concrete(25)


@pytest.mark.parametrize("d, steel, whole, takes", [
    (.10, 6.25e-4, 1.0, 69.73), (.065, 2.22e-4, 1.0, 42.86)])
def test_shear_without_stirrups(d, steel, whole, takes):
    # Lajes, 3.17.7: L1 and L4.
    got = slab.shear_alone(C25, d, steel / d, kept=whole)
    assert got == pytest.approx(takes, rel=4e-3)


def test_shear_with_little_of_the_steel_at_the_support():
    full = slab.shear_alone(C25, .10, .005)
    half = slab.shear_alone(C25, .10, .005, kept=.5)
    assert full / half == pytest.approx(1.5)


def test_the_twisting_moment_asks_for_steel():
    # Both signs, by the rules of Wood: below, and one way alone.
    assert np.allclose(slab.wood(10, 4, 3), (13, 7))
    assert np.allclose(slab.wood(10, -4, 3), (10 + 9 / 4, 0))
    assert np.allclose(slab.wood(-10, 4, 3), (0, 4 + 9 / 10))
    assert np.allclose(slab.wood(-10, -4, 3), (0, 0))
    # A pure twist asks for as much both ways, on both faces.
    assert np.allclose(slab.wood(0, 0, 5), (5, 5))
    assert np.allclose(slab.wood(0, 0, -5), (5, 5))


def test_no_direction_is_left_short():
    rng = np.random.default_rng(3)
    for mx, my, mxy in rng.uniform(-20, 20, (60, 3)):
        x, y = slab.wood(mx, my, mxy)
        for a in range(0, 180, 5):
            asked = float(slab.turned((mx, my, mxy), a)[0])
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            assert x * c * c + y * s * s >= asked - 1e-9


def test_turning_the_axes_keeps_the_moments():
    mx, my, mxy = slab.turned((10, 2, 1), 90)
    assert np.allclose((mx, my, mxy), (2, 10, -1))
    assert sum(slab.turned((10, 2, 1), 33)[:2]) == pytest.approx(12)


def test_punching_at_a_column_inside():
    d, a, b = .16, .40, .20
    big = box(-5, -5, 5, 5)
    round_ = slab.about(box(-a / 2, -b / 2, a / 2, b / 2), big, d)
    assert round_.place == "inside"
    assert round_.length == pytest.approx(
        2 * (a + b) + 4 * math.pi * d, rel=1e-3)
    # Wp of 19.5.2.2.
    wp = a * a / 2 + a * b + 4 * b * d + 16 * d * d + 2 * math.pi * d * a
    assert round_.modulus((1, 0)) == pytest.approx(wp, rel=1e-3)
    f, m = 400.0, 30.0
    assert round_.stress(f, (m, 0)) == pytest.approx(
        f / (round_.length * d) + .70 * m / (wp * d), rel=2e-3)


def test_punching_under_a_round_column():
    d, wide = .16, .40
    got = slab.about(Point(0, 0).buffer(wide / 2, 32), box(-5, -5, 5, 5), d)
    assert got.modulus((0, 1)) == pytest.approx((wide + 4 * d) ** 2,
                                                rel=3e-3)
    assert got.stress(100, (0, 10)) == pytest.approx(
        100 / (got.length * d) + .6 * 10 / (got.modulus((0, 1)) * d))


def test_punching_at_an_edge():
    d, c1, c2 = .16, .30, .50
    plate = box(0, -5, 8, 5)
    got = slab.about(box(0, -c2 / 2, c1, c2 / 2), plate, d)
    assert got.place == "edge"
    assert np.allclose(got.edges[0], (-1, 0))
    lean = min(1.5 * d, .5 * c1)
    u = 2 * lean + c2 + 2 * math.pi * d
    assert got.length == pytest.approx(u, rel=2e-3)
    w1 = c1 * c1 / 2 + c1 * c2 / 2 + 2 * c2 * d + 8 * d * d + math.pi * d * c1
    w2 = c2 * c2 / 4 + c1 * c2 + 4 * c1 * d + 8 * d * d + math.pi * d * c2
    assert got.modulus((1, 0)) == pytest.approx(w1, rel=3e-3)
    assert got.modulus((0, 1)) == pytest.approx(w2, rel=3e-3)
    # How far in the shorter contour is.
    at = c1 / 2 + 2 * d
    e = (c2 * at + 2 * (math.pi * d * c1 / 2 + 4 * d * d)
         + 2 * lean * (c1 / 2 - lean / 2)) / u
    assert -got.off((-1, 0)) == pytest.approx(e, rel=5e-3)
    f = 200.0
    # A moment that pushes the inner side is less by F·e*, to nothing.
    assert got.stress(f, (f * e * .5, 0)) == pytest.approx(
        f / (u * d), rel=3e-3)
    more = got.stress(f, (f * e + 20, 0)) - f / (u * d)
    assert more == pytest.approx(slab.passed(c1 / c2) * 20 / (w1 * d),
                                 rel=2e-2)
    assert got.stress(f, (-20, 0)) > got.stress(f, (20, 0))
    along = got.stress(f, (0, 15)) - got.stress(f, (0, 0))
    assert along == pytest.approx(slab.passed(c2 / 2 / c1) * 15 / (w2 * d),
                                  rel=1e-2)


def test_punching_at_a_corner():
    d, c = .16, .40
    got = slab.about(box(0, 0, c, c), box(0, 0, 8, 8), d)
    assert got.place == "corner"
    lean = min(1.5 * d, .5 * c)
    assert got.length == pytest.approx(2 * lean + math.pi * d, rel=3e-3)


def test_a_column_well_within_is_of_no_edge():
    d = .16
    got = slab.about(box(2.0, 2.0, 2.3, 2.3), box(0, 0, 8, 8), d)
    assert got.place == "inside"


def test_an_opening_takes_part_of_the_contour():
    d, plate = .16, box(-5, -5, 5, 5)
    column = box(-.2, -.2, .2, .2)
    whole = slab.about(column, plate, d)
    # As wide as the column, .3 m from it: seen from its middle under
    # 2·atan(.2/.5).
    cut = slab.about(column, plate, d, [box(.5, -.2, .9, .2)])
    assert cut.length < whole.length - .4
    far = slab.about(column, plate, d, [box(3, -.2, 3.4, .2)])
    assert far.length == pytest.approx(whole.length)


def test_what_punching_is_held_against():
    # Sapatas, example 1 and example 5: τRd2, and τRd1 before the 2d/a* of
    # the footings.
    assert slab.strut(C25) == pytest.approx(4.34 * MPA, rel=2e-3)
    assert slab.alone(C25, .25, .00104) * 2 * .25 / 1.0 == pytest.approx(
        .169 * MPA, rel=2e-2)
    # The size of thin plates counts up to 2.
    assert slab.alone(C25, .10, .01) == pytest.approx(
        .13 * 2 * 25 ** (1 / 3) * MPA)
    ring = slab.with_rings(C25, .16, .01, 6e-4, .12, 3.0, 250 * MPA)
    assert ring == pytest.approx(slab.alone(C25, .16, .01) / 1.3 + 1.5
                                 * .16 / .12 * 6e-4 * 250 * MPA / 3 / .16)
    assert slab.stirrup_stress(.15) == 250 * MPA
    assert slab.stirrup_stress(.25) == pytest.approx(342.5 * MPA)

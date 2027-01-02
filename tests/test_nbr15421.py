# SPDX-License-Identifier: GPL-3.0-or-later
"""The tables and the equivalent forces of NBR 15421:2023, by hand."""
from __future__ import annotations

import pytest

from core import nbr15421 as code


def test_zones_and_what_they_ask_for():
    assert [code.zone(a) for a in (.02, .025, .04, .05, .08, .10, .12, .15)
            ] == [0, 0, 1, 1, 2, 2, 3, 4]
    assert [code.category(a) for a in (.025, .05, .10, .12, .15)] == [
        "A", "A", "B", "C", "C"]


def test_the_ground_makes_it_stronger():
    assert code.amplified(.08, "D") == (1.6, 2.4)
    assert code.amplified(.15, "D") == (1.5, 2.2)
    assert code.amplified(.125, "D") == pytest.approx((1.55, 2.3))
    assert code.grounds(.10, "C") == pytest.approx((.12, .1275))


def test_the_spectrum_goes_on_with_no_step():
    """Ground C, 0.10 g: Cv/Ca = 1.4167; flat from 0.057 to 0.425 s."""
    def sa(t):
        return code.spectrum(t, .10, "C")
    assert sa(0) == pytest.approx(.12) and sa(.2) == pytest.approx(.30)
    assert sa(1.0) == pytest.approx(.1275)
    k = 1.7 / 1.2
    for t in (.04 * k, .3 * k, 2 * k):
        assert sa(t - 1e-6) == pytest.approx(sa(t + 1e-6), rel=1e-3)
    assert sa(4.0) == pytest.approx(2 * k * .1275 / 16)


def test_what_pushes_a_building_of_concrete():
    """Ten storeys, 30 m, frames, ground D, 0.10 g, category I. Ta = 0.0466 ·
    30^0.9 = 0.995 s; Cs = 0.18/(0.995 · 3) = 0.0603, under 2.5 · 0.16/3;
    k = (0.995 + 1.5)/2."""
    got = code.push(.10, "D", 1, "frames", 30.0)
    assert got.about == got.period == pytest.approx(.9949, abs=1e-3)
    assert got.part == pytest.approx(.18 / (.9949 * 3), rel=1e-3)
    assert got.power == pytest.approx(1.2475, abs=1e-3)
    # By the modes it is slower, up to 1.7 times.
    assert code.push(.10, "D", 1, "frames", 30.0, 3.0).period \
        == pytest.approx(1.7 * .9949, abs=2e-3)
    # A low one is on the flat of the spectrum; a hospital takes half more.
    low = code.push(.10, "D", 1, "frames", 6.0)
    assert low.part == pytest.approx(2.5 * .16 / 3) and low.power == 1
    assert code.push(.10, "D", 3, "frames", 6.0).part == pytest.approx(
        1.5 * low.part)
    assert code.push(.03, "A", 1, "both", 200.0).part == code.LEAST


def test_each_floor_by_its_weight_and_its_height():
    assert code.shared([(100, 3), (100, 6)], 1.0) == pytest.approx(
        [1 / 3, 2 / 3])
    assert code.shared([(100, 3), (50, 6)], 2.0) == pytest.approx(
        [1 / 3, 2 / 3])
    assert code.upright(.10, "D") == pytest.approx(.08)
    assert code.unstable(2.5) == pytest.approx(.20)
    assert code.unstable(1.25) == .25

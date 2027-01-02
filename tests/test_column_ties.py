# SPDX-License-Identifier: GPL-3.0-or-later
"""The stirrups and the ties of a column in its section
(core/column_ties.py), by hand."""
from __future__ import annotations

import numpy as np
import pytest

from core import column_ties
from core.column_ties import corners, held, laid


def bars(w, h, nx, ny, off=.045):
    """So many on the sides across the width and along the depth."""
    x, y = w / 2 - off, h / 2 - off
    return np.array([(a, s * y) for s in (-1, 1) for a in np.linspace(-x, x, nx)]
                    + [(s * x, b) for s in (-1, 1)
                       for b in np.linspace(-y, y, ny)[1:-1]])


def ends(shapes):
    return [s for s in shapes if not s.main]


def test_what_the_corners_of_a_stirrup_hold():
    """20 x 60 with four on the long sides, stirrup of 5: 17 cm apart, out of
    the 10 cm; of 10, within 20 cm."""
    p = bars(.20, .60, 2, 4)
    at = p[corners(p)]
    assert len(at) == 4
    assert held(p, at, .10).sum() == 4 and held(p, at, .20).sum() == 8
    # Three in the stretch are too many.
    p = bars(.20, .60, 2, 9)
    assert held(p, at, .20).sum() == 4


@pytest.mark.parametrize("rules,many", [
    ({}, 3), ({"each": 2}, 1), ({"each": 3}, 1), ({"each": 0}, 3),
    ({"each": 2, "free": .10}, 3)])
def test_which_bars_are_tied(rules, many):
    """20 x 80 with five on the long sides, 18 cm apart: the code asks for
    every one with a stirrup of 5; with one of 10 it asks for the middle."""
    p = bars(.20, .80, 2, 5)
    thin = ends(laid((.20, .80), p, .016, .005, rules))
    assert len(thin) == 3
    thick = ends(laid((.20, .80), p, .016, .010, rules))
    assert len(thick) == (many if rules.get("each") != 0 else 1)


def test_the_forms_of_a_tie():
    """From bar to bar 11 cm apart across 20 cm, in the middle of the 40."""
    p = bars(.20, .40, 2, 3)
    got = {}
    for form in column_ties.FORMS:
        main, tie = laid((.20, .40), p, .016, .005, {"form": form})
        assert main.main and main.closed and tie.closed == (form == "closed")
        assert column_ties.legs([tie], 0) == (2 if form == "closed" else 1)
        got[form] = tie
        # It goes round both bars: past them and on both sides of each.
        q = np.array(tie.points)
        assert np.abs(q[:, 0]).max() == pytest.approx(.055 + .0105, abs=1e-6)
    leg = 2 * (.055 + .0105)
    assert got["180"].long == pytest.approx(leg + 4 * .0105 + 2 * (
        .0105 + .05), abs=1e-6)
    # In S its ends are on opposite sides of it.
    tips = [np.array(got[f].points)[[0, -1], 1] - 0 for f in ("S", "180")]
    assert tips[0][0] * tips[0][1] < 0 < tips[1][0] * tips[1][1]


def test_the_legs_that_take_a_shear():
    """Those a cut anywhere meets: of two that lap, one alone; the short side
    of a loop, none."""
    p = bars(.20, .80, 2, 6)
    over = laid((.20, .80), p, .016, .005, {"over": True, "each": 0})
    assert column_ties.legs([s for s in over if s.main], 1) == 2
    assert column_ties.legs([s for s in over if s.main], 0) == 4
    p = bars(.30, 1.20, 2, 9)
    loops = laid((.30, 1.20), p, .016, .0063, {"loops": True})
    assert any(s.closed and not s.main for s in loops)
    assert column_ties.legs(loops, 1) == 2
    assert column_ties.legs(loops, 0) > 2


def test_bars_of_two_sizes_touch_the_same_stirrup():
    """25 at the corners and 10 between, 30 mm of cover and a stirrup of 6.3:
    its line is 3.3 cm from the face, and the corners are told apart."""
    w, h, c, t = .30, .60, .030, .0063
    rows = []
    for d, spots in ((.032, [(-1, -1), (1, -1), (1, 1), (-1, 1)]), (
            .010, [(-1, -.3), (1, -.3), (-1, .3), (1, .3)])):
        x, y = w / 2 - c - t - d / 2, h / 2 - c - t - d / 2
        rows += [(a * x, b * y, np.pi * d * d / 4) for a, b in spots]
    at = corners(rows)
    assert at.tolist() == [True] * 4 + [False] * 4
    got = laid((w, h), rows, .032, t, {})
    far = np.abs([q for s in got for q in s.points]).max(0)
    assert far == pytest.approx((w / 2 - c - t / 2, h / 2 - c - t / 2),
                                abs=1e-6)
    assert column_ties.holds(got, rows, 20 * t).all()


def test_a_stirrup_round_the_bars_the_user_picks():
    p = bars(.40, .40, 4, 4)
    free = laid((.40, .40), p, .016, .005, {"each": 0}, [(1, 2, 5, 6), (1, 5)])
    ring, tie = free[-2:]
    assert ring.closed and len(ring.points) == 4 and not tie.closed


def test_a_stirrup_comes_back_from_its_line():
    """With its hooks it is open, and it is read as what it goes round."""
    for form in ("closed", "S", "180"):
        for shape in laid((.20, .40), bars(.20, .40, 2, 3), .016, .005, {
                "form": form}):
            line = np.array([(*q, 1.0) for q in shape.drawn(.005)])
            assert np.linalg.norm(line[0] - line[-1]) > .004
            back = column_ties.read(line, False)
            assert back.closed == shape.closed
            assert np.allclose(back.points, shape.points)


def test_two_stirrups_that_lap_and_a_diamond_and_loops():
    p = bars(.20, .80, 2, 6)                     # every 14.2 cm
    two = [s for s in laid((.20, .80), p, .016, .005, {"over": True})
           if s.main]
    assert len(two) == 2
    spans = sorted((min(q[1] for q in s.points), max(q[1] for q in s.points))
                   for s in two)
    assert spans[0][0] == pytest.approx(-.3655) and spans[1][1] \
        == pytest.approx(.3655)
    assert .20 <= spans[0][1] - spans[1][0] <= .50
    # Not in one that is not long, nor with no bar where they would end.
    assert sum(s.main for s in laid((.30, .40), bars(.30, .40, 3, 3), .016,
                                    .005, {"over": True})) == 1
    p = bars(.50, .50, 3, 3)
    main, ring = laid((.50, .50), p, .020, .0063, {"diamond": True})
    assert ring.closed and column_ties.legs([ring], 0) == 0
    assert not ends(laid((.20, .60), bars(.20, .60, 3, 3), .016, .005, {
        "diamond": True}))[0].closed
    p = bars(.60, .60, 4, 4)
    got = ends(laid((.60, .60), p, .020, .0063, {"loops": True}))
    assert len(got) == 2 and all(s.closed for s in got)
    assert held(p, [c for s in got for c in np.array(s.points) * (
        1 - .0132 / np.abs(np.array(s.points)))], .126).sum() == 8


def test_the_limits_of_each_way_are_those_of_the_criteria():
    """20 x 80 takes two stirrups that lap; not when only longer sides may.
    50 x 50 takes a diamond; not from 60 cm on. A loop round two bars alone."""
    p = bars(.20, .80, 2, 5)
    both = [sum(s.main for s in laid((.20, .80), p, .016, .005, {
        "over": True, "limits": {"over": of}})) for of in (
            {}, {"from": .90}, {"ratio": 5.0}, {"least": .45, "most": .46})]
    assert both == [2, 1, 1, 1]
    p = bars(.50, .50, 3, 3)
    assert [len([s for s in laid((.50, .50), p, .020, .0063, {
        "diamond": True, "limits": {"diamond": of}}) if s.closed
        and not s.main]) for of in ({}, {"from": .60})] == [1, 0]
    p = bars(.60, .60, 4, 4)
    closed = [sum(s.closed for s in ends(laid((.60, .60), p, .020, .0063, {
        "loops": True, "limits": {"loops": of}}))) for of in (
            {}, {"side": .50})]
    assert closed == [2, 0]

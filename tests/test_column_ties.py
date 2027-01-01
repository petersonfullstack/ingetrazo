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
        assert tie.legs(0) == (2 if form == "closed" else 1)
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
    assert ring.closed and ring.legs(0) == 0
    assert not ends(laid((.20, .60), bars(.20, .60, 3, 3), .016, .005, {
        "diamond": True}))[0].closed
    p = bars(.60, .60, 4, 4)
    got = ends(laid((.60, .60), p, .020, .0063, {"loops": True}))
    assert len(got) == 2 and all(s.closed for s in got)
    assert held(p, [c for s in got for c in np.array(s.points) * (
        1 - .0132 / np.abs(np.array(s.points)))], .126).sum() == 8

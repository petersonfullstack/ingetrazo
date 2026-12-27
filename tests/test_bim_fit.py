# SPDX-License-Identifier: GPL-3.0-or-later
"""Columns that find their place on a wall (core/bim_fit.py)."""
from __future__ import annotations

import numpy as np
import pytest

from core.bim_fit import Line, at_distance, fit


def _line(a, b, half=0.075, grid=False) -> Line:
    a, b = np.array(a, float), np.array(b, float)
    size = float(np.hypot(*(b - a)))
    return Line(a, (b - a) / size, size, half, grid)


CORNER = [_line((0, 0), (5, 0)), _line((5, 0), (5, 4))]


@pytest.mark.parametrize("cursor, place", (
    ((4.98, 0.02), (5, 0)),               # on the lines of both walls
    ((5.2, -0.2), (5.025, -0.025)),       # inside corners level
    ((4.8, 0.2), (4.975, 0.025))))        # outer faces level
def test_a_column_goes_to_the_corner_as_the_cursor_says(cursor,
                                                        place) -> None:
    got = fit(CORNER, cursor, (0.2, 0.2))
    assert got.point and got.at == pytest.approx(place)


def test_it_slides_along_the_wall_by_whole_steps() -> None:
    got = fit(CORNER, (1.337, 0.03), (0.2, 0.4))
    assert not got.point and got.at[1] == pytest.approx(0)
    near, far = got.gaps()
    assert near[2] == pytest.approx(1.25) and far[2] == pytest.approx(3.55)
    level = fit(CORNER, (1.337, -0.3), (0.2, 0.4))
    assert level.at[1] == pytest.approx(-0.125)   # a face with the wall's
    typed = at_distance(got, 1.2)
    assert typed.gaps()[0][2] == pytest.approx(1.2)


def test_the_free_end_of_a_wall_takes_it() -> None:
    tip = fit(CORNER, (0.02, 0.0), (0.2, 0.2))
    assert tip.point and tip.at == pytest.approx((0, 0))
    inside = fit(CORNER, (0.12, 0.0), (0.2, 0.2))
    assert inside.point and inside.at == pytest.approx((0.1, 0))


def test_it_turns_with_a_wall_at_an_angle() -> None:
    wall = _line((0, 0), (3, 3))
    got = fit([wall], (1.5, 1.52), (0.2, 0.4))
    assert got.angle == pytest.approx(45)
    s, t = wall.local(got.at)
    assert t == pytest.approx(0, abs=1e-6)


def test_grid_lines_cross_under_it() -> None:
    grid = [_line((0, 0), (9, 0), 0, True), _line((4, -3), (4, 3), 0, True)]
    got = fit(grid, (4.2, 0.1), (0.2, 0.2))
    assert got.point and got.at == pytest.approx((4, 0))


def test_far_from_everything_it_is_free() -> None:
    assert fit(CORNER, (2, 2), (0.2, 0.2)) is None


def test_it_goes_over_the_column_below() -> None:
    from core.bim_fit import Fit
    got = fit(CORNER, (5.1, -0.1), (0.2, 0.2), over=[Fit((5.02, -0.02),
                                                         30.0)])
    assert got.at == (5.02, -0.02) and got.angle == 30


# ---- against the real engine ---------------------------------------------------

@pytest.mark.parametrize("section", (
    {"Rectangular": {"width": 0.15, "depth": 0.40}},
    {"Rectangular": {"width": 0.20, "depth": 0.60}},
    {"Round": {"diameter": 0.30}}))
@pytest.mark.parametrize("a, b", (
    ((0, 0), (5, 0)), ((0, 0), (0, 5)), ((5, 5), (0, 0))))
@pytest.mark.parametrize("turn", (0.0, 90.0))
def test_the_real_column_stands_as_the_ghost_says(section, a, b,
                                                  turn) -> None:
    import os
    from pathlib import Path

    from core import bim_engine, bim_fit, bim_link, bim_place, bim_types
    from core import bim_walls
    from core.history import History
    from core.scene import Scene
    os.environ.setdefault(bim_engine.ENV, str(
        Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
    if bim_engine.find_engine() is None:
        pytest.skip("the BIM engine is not installed")
    scene = Scene()
    history = History(scene)
    try:
        assert history.execute(bim_walls.add_wall(a, b, 0.0))
        link = scene.bim
        like = min(t["id"] for t in link.types("column"))
        made = bim_types.new_type(scene, like, "Mine", section=section)
        assert history.execute(made), history.last_rejected
        kind = link.next["column"]
        size = bim_fit.size_of(link, kind)
        lines = bim_fit.lines(link, 0.0)
        for mode in ("line", "face"):
            middle = (np.array(a) + np.array(b)) / 2 + (0.03, 0.04)
            got = bim_fit.fit(lines, middle, size, turn, mode=mode)
            put = bim_place.place(bim_place.PLACES["column"], [got.at], 0.0,
                                  {"sort": "Concrete"}, angle=got.angle)
            assert history.execute(put), history.last_rejected
            wall = lines[0]
            points = link.shown[put.result[0]].points
            local = np.array([wall.local(p) for p in points[:, :2]])
            low, high = local.min(0), local.max(0)
            assert (high[0] - low[0]) / 2 == pytest.approx(got.half,
                                                           abs=2e-3)
            if mode == "line":
                assert low[1] + high[1] == pytest.approx(0, abs=2e-3)
            else:                         # a face with a face of the wall
                assert min(abs(low[1] + wall.half),
                           abs(high[1] - wall.half)) < 2e-3
            history.undo()
    finally:
        bim_link.close(scene)

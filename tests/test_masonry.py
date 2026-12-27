# SPDX-License-Identifier: GPL-3.0-or-later
"""Walls laid in blocks (core/masonry.py): the courses, the openings and the
count."""
from __future__ import annotations

import pytest
from shapely.geometry import Polygon, box

from core.masonry import Block, End, count, lay

BLOCK = Block("14 x 19 x 39", 0.14, 0.19, 0.39)


def _courses(laid) -> list:
    rows: dict = {}
    for p in laid.pieces:
        rows.setdefault(round(p.z0, 4), []).append(p)
    return [sorted(rows[z], key=lambda p: p.s0) for z in sorted(rows)]


def _joints(row) -> list:
    return [(p.s1 + q.s0) / 2 for p, q in zip(row, row[1:])
            if q.s0 - p.s1 < 0.03]


def _sound(laid) -> None:
    """No block over another, no joint over a joint, none out of the wall."""
    rows = _courses(laid)
    for row in rows:
        for p, q in zip(row, row[1:]):
            assert q.s0 - p.s1 > 0.007
    for low, high in zip(rows, rows[1:]):
        for j in _joints(high):
            assert all(abs(j - u) > 0.09 for u in _joints(low))
    for p in laid.pieces:
        assert laid.body.buffer(1e-6).contains(p.outline())


def test_the_wall_between_two_columns_takes_no_cut_block() -> None:
    laid = lay(box(0, 0, 19.80, 3.00), BLOCK)
    n = count([laid])
    assert laid.courses == 15
    assert (n["whole"], n["half"], n["cut"]) == (735, 15, 0)
    assert laid.gap == pytest.approx(0)
    assert n["loss"] == 0
    _sound(laid)
    odd, even = _courses(laid)[:2]
    assert (odd[0].kind, odd[-1].kind) == ("whole", "half")
    assert (even[0].kind, even[-1].kind) == ("half", "whole")
    # The centimetre left over is in the joints.
    assert odd[-1].s1 == pytest.approx(19.80)
    assert odd[1].s0 - odd[0].s1 == pytest.approx(0.01 + 0.01 / 49)


def test_the_mortar_is_what_the_blocks_leave() -> None:
    laid = lay(box(0, 0, 19.80, 3.00), BLOCK)
    blocks = 735 * 0.39 * 0.19 + 15 * 0.19 * 0.19
    assert laid.mortar == pytest.approx(0.14 * (19.80 * 3 - blocks))


@pytest.mark.parametrize("length", (0.60, 1.0, 1.27, 2.35, 3.33, 4.87, 7.777))
def test_a_run_starts_uncut_and_is_cut_at_most_once(length) -> None:
    laid = lay(box(0, 0, length, 2.80), BLOCK)
    _sound(laid)
    for row in _courses(laid):
        assert row[0].kind != "cut" and row[0].s0 == 0
        assert sum(p.kind == "cut" for p in row) <= 1
        assert length - row[-1].s1 < 0.011


def test_the_cut_pieces_share_their_blocks() -> None:
    laid = lay(box(0, 0, 4.87, 2.80), BLOCK)
    n = count([laid])
    pieces = sum(p.length for p in laid.pieces if p.kind == "cut")
    assert n["cut"] == 14
    assert pieces / 0.39 <= n["buy"] - n["whole"] < n["cut"]


def test_a_window_and_a_door_get_their_channels() -> None:
    wall = box(0, 0, 6, 2.80).difference(box(1.2, 1.0, 2.4, 2.2)).difference(
        box(4, 0, 4.8, 2.1))
    laid = lay(wall, BLOCK, bearing=0.2)
    _sound(laid)
    window, door = laid.openings
    assert (window.door, door.door) == (False, True)
    assert not any(p.s1 > o.s0 + 1e-6 and p.s0 < o.s1 - 1e-6
                   and p.z1 > o.sill + 1e-6 and p.z0 < o.head - 1e-6
                   for p in laid.pieces for o in laid.openings)
    rows = {round(p.z0, 2) for p in laid.pieces if p.channel}
    assert rows == {0.81, 2.21}          # under the window, over both
    over = [p for p in laid.pieces if p.channel and p.z0 > 2 and p.s0 < 3]
    assert min(p.s0 for p in over) <= 1.01 and max(p.s1 for p in over) >= 2.59
    # The door ends 10 cm under its course: concrete.
    assert laid.concrete == pytest.approx(0.14 * 0.8 * 0.1)


def test_the_height_left_over_is_told() -> None:
    laid = lay(box(0, 0, 2, 2.95), BLOCK)
    assert laid.courses == 14
    assert laid.gap == pytest.approx(0.15)


def test_a_gable_is_cut_along_its_slope() -> None:
    laid = lay(Polygon([(0, 0), (6, 0), (6, 1), (3, 2.2), (0, 1)]), BLOCK)
    gable = Polygon([(0, 0), (6, 0), (6, 1), (3, 2.2), (0, 1)]).buffer(1e-6)
    assert all(gable.contains(p.outline()) for p in laid.pieces)
    assert any(p.shape is not None for p in laid.pieces)
    assert sum(p.outline().area for p in laid.pieces) > 0.85 * 9.6


def test_the_courses_of_a_corner_take_turns() -> None:
    laid = lay(box(0, 0, 4, 2.8), BLOCK, start=End(
        0.0, ((0.0, 2.8, -0.07, 0.08),)))
    _sound(laid)
    odd, even = _courses(laid)[:2]
    assert odd[0].s0 == pytest.approx(-0.07)
    assert even[0].s0 == pytest.approx(0.08)


def test_what_goes_through_is_left_out() -> None:
    laid = lay(box(0, 0, 4, 2.8), BLOCK, blocked=[(1.9, 2.1, 0.0, 9.0)])
    _sound(laid)
    assert not any(p.s1 > 1.9 + 1e-6 and p.s0 < 2.1 - 1e-6
                   for p in laid.pieces)
    assert not laid.openings


def test_another_wall_is_met_only_as_high_as_it_goes() -> None:
    laid = lay(box(0, 0, 4, 2.8), BLOCK, start=End(
        0.0, ((0.0, 1.0, 0.08, 0.08),)), blocked=[(1.9, 2.1, 0.0, 1.0)])
    for row in _courses(laid):
        low = row[0].z0 < 1.0
        assert row[0].s0 == pytest.approx(0.08 if low else 0.0)
        assert low != any(p.s0 < 2.0 < p.s1 or 0 < q.s0 - p.s1 < 0.02
                          and p.s1 < 2.0 < q.s0
                          for p, q in zip(row, row[1:]))


@pytest.mark.parametrize("wall", (
    Polygon([(0, 0), (6, 0.6), (6, 3), (0, 3)]),
    Polygon([(0, 0), (3, 0), (3, 0.5), (6, 0.5), (6, 3), (0, 3)])))
def test_a_foot_that_steps_or_slopes_is_no_door(wall) -> None:
    laid = lay(wall, BLOCK)
    assert laid.openings == [] and laid.concrete == 0
    assert not any(p.channel for p in laid.pieces)


def test_a_window_up_to_the_top_has_its_sill_and_is_told() -> None:
    laid = lay(box(0, 0, 4, 3).difference(box(1, 1, 2.2, 3)), BLOCK)
    assert len(laid.openings) == 1 and laid.unlinteled == 1
    assert {round(p.z0, 2) for p in laid.pieces if p.channel} == {0.81}


@pytest.mark.parametrize("length", (0.81, 1.62, 3.97, 5.96, 9.94))
def test_the_odd_courses_begin_whole_and_the_even_ones_half(length) -> None:
    rows = _courses(lay(box(0, 0, length, 0.8), BLOCK))
    assert [r[0].kind for r in rows[:2]] == ["whole", "half"]


def test_joints_that_cannot_be_broken_are_told() -> None:
    assert lay(box(0, 0, 19.8, 3), BLOCK).stacked == 0
    worst = [lay(box(0, 0, cm / 100, 2.8), BLOCK) for cm in range(60, 300)]
    for laid in worst:
        rows = _courses(laid)
        seen = any(abs(j - u) < 0.0925 for low, high in zip(rows, rows[1:])
                   for j in _joints(high) for u in _joints(low))
        assert bool(laid.stacked) == seen


def test_the_loss_counts_what_a_slope_cuts_off() -> None:
    n = count([lay(Polygon([(0, 0), (5, 0), (5, 3), (0, 2)]), BLOCK)])
    assert 0.02 < n["loss"] < 0.12


def test_no_joint_lets_the_blocks_overlap() -> None:
    laid = lay(box(0, 0, 3.89, 0.4), BLOCK, head=0.0)
    for row in _courses(laid):
        assert all(q.s0 - p.s1 > -1e-9 for p, q in zip(row, row[1:]))


def test_the_mortar_fills_what_is_between_the_blocks() -> None:
    from shapely import union_all
    laid = lay(box(0, 0, 4, 2.8).difference(box(1, 1, 2.2, 2.2)), BLOCK)
    joints = union_all([g for g, _bed in laid.joints])
    blocks = union_all([p.outline() for p in laid.pieces])
    assert joints.intersection(blocks).area < 1e-6
    assert joints.area + blocks.area == pytest.approx(laid.body.area)
    assert 0.14 * joints.area == pytest.approx(laid.mortar, rel=1e-3)

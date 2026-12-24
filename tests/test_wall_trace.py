# SPDX-License-Identifier: GPL-3.0-or-later
"""The walls read off a modelled block (core/wall_trace.py)."""
from __future__ import annotations

import numpy as np
import pytest
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from core import bim_walls
from core.mesh import Mesh
from core.wall_trace import trace


def _block(*layers) -> list:
    """The faces of a block given as ``(z0, z1, plan)`` one over another."""
    mesh = Mesh()
    for z0, z1, plan in layers:
        for poly in getattr(plan, "geoms", (plan,)):
            bim_walls._prism(mesh, poly, z0, z1)
    return bim_walls.faces_of(mesh, None)


def _read(faces):
    out = trace(faces)
    return out, sorted((tuple(sorted([tuple(w.a.round(3).tolist()),
                                      tuple(w.b.round(3).tolist())])),
                        round(w.thickness, 3), round(w.base, 3),
                        round(w.top, 3)) for w in out.walls)


def test_a_box_of_walls_with_one_between_joins_on_the_axes():
    plan = unary_union([box(0, 0, 6, 4).difference(box(.2, .2, 5.8, 3.8)),
                        box(2.9, .2, 3.05, 3.8)])
    out, walls = _read(_block((0, 3, plan)))
    assert walls == [
        (((0.1, 0.1), (0.1, 3.9)), 0.2, 0, 3),
        (((0.1, 0.1), (5.9, 0.1)), 0.2, 0, 3),
        (((0.1, 3.9), (5.9, 3.9)), 0.2, 0, 3),
        (((2.975, 0.1), (2.975, 3.9)), 0.15, 0, 3),
        (((5.9, 0.1), (5.9, 3.9)), 0.2, 0, 3)]
    assert out.volume == pytest.approx(plan.area * 3) and out.left == 0


def test_a_door_and_a_window_are_openings_of_the_one_wall():
    wall, door, window = box(0, 0, 5, .2), box(1, 0, 1.8, .2), box(
        3, 0, 4.2, .2)
    out, walls = _read(_block(
        (0, 1.1, wall.difference(door)),
        (1.1, 2.1, wall.difference(unary_union((door, window)))),
        (2.1, 3, wall)))
    assert walls == [(((0, 0.1), (5, 0.1)), 0.2, 0, 3)]
    middle = [tuple(np.round(o, 3)) for o in out.walls[0].openings]
    # Along from either end: the axis has no way of its own.
    if out.walls[0].a[0] > 1:
        middle = [(round(5 - m, 3), *rest) for m, *rest in middle]
    assert sorted(middle) == [(1.4, 0, 0.8, 2.1), (3.6, 1.1, 1.2, 1.0)]
    assert out.left == 0


def test_two_heights_are_two_walls_and_a_gap_parts_them():
    _out, walls = _read(_block((0, 1, box(0, 0, 4, .15)),
                               (1, 3, box(0, 0, 2, .15)),
                               (0, 3, box(5, 0, 8, .15))))
    assert walls == [(((0, 0.075), (2, 0.075)), 0.15, 0, 3),
                     (((2, 0.075), (4, 0.075)), 0.15, 0, 1),
                     (((5, 0.075), (8, 0.075)), 0.15, 0, 3)]


def test_a_slanted_wall_in_plan_is_a_wall():
    turn = np.array(((np.cos(.5), -np.sin(.5)), (np.sin(.5), np.cos(.5))))
    plan = Polygon(np.array(((0, 0), (4, 0), (4, .2), (0, .2))) @ turn.T)
    out, walls = _read(_block((0, 3, plan)))
    assert len(walls) == 1 and walls[0][1] == 0.2
    assert out.walls[0].length == pytest.approx(4, abs=2e-3) and out.left == 0


def test_a_thick_block_and_a_round_one_are_no_walls():
    from shapely.geometry import Point
    slab, ring = box(0, 0, 3, 3), Point(9, 0).buffer(2).difference(
        Point(9, 0).buffer(1.8))
    out, _walls = _read(_block((0, 3, slab), (0, 3, ring)))
    assert out.left > 0.9 * out.volume


def test_what_slopes_stays_modelled():
    mesh = Mesh()
    from PySide6.QtGui import QVector3D as V
    side = [(0, 0), (6, 0), (6, 3), (3, 4.5), (0, 3)]
    front = [V(x, 0, z) for x, z in side]
    back = [V(x, .2, z) for x, z in side]
    mesh.add_face(front)
    mesh.add_face(back[::-1])
    for k in range(5):
        n = (k + 1) % 5
        mesh.add_face([front[n], front[k], back[k], back[n]])
    out, walls = _read(bim_walls.faces_of(mesh, None))
    assert walls == [(((0, 0.1), (6, 0.1)), 0.2, 0, 3)] and out.sloped
    assert out.left == pytest.approx(6 * 1.5 / 2 * .2)
    from core.group import Group
    from core.solids import solid_volume
    left = bim_walls.leftover(Group(mesh), None, out, out.walls)
    assert solid_volume(left) == pytest.approx(6 * 1.5 / 2 * .2, abs=1e-3)

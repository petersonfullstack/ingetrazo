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
    left = bim_walls.leftover(bim_walls.Block(Group(mesh), None, None, None),
                              out, out.walls)
    assert solid_volume(left) == pytest.approx(6 * 1.5 / 2 * .2, abs=1e-3)


W15, W20, W30 = box(0, .075, 5, .225), box(0, .05, 5, .25), box(0, 0, 5, .3)


@pytest.mark.parametrize("layers, base, top, left", (
    # A footing, a beam, a coping: they stay; the wall is the wall.
    (((-.3, 0, W30), (0, 2.2, W15)), 0, 2.2, .3 * 1.5),
    (((0, 2.4, W15), (2.4, 2.8, W30)), 0, 2.4, .4 * 1.5),
    (((0, 2, W15), (2, 2.05, W30)), 0, 2, .05 * 1.5)))
def test_what_is_thicker_over_or_under_a_wall_is_not_the_wall(
        layers, base, top, left):
    out, walls = _read(_block(*layers))
    assert walls == [(((0, 0.15), (5, 0.15)), 0.15, base, top)]
    assert out.left == pytest.approx(left)


def test_behind_its_skirting_the_wall_goes_down_to_the_floor():
    out, walls = _read(_block((0, .1, box(0, .055, 5, .245)), (.1, 3, W15)))
    assert walls == [(((0, 0.15), (5, 0.15)), 0.15, 0, 3)]
    assert out.left == pytest.approx(.1 * 5 * .04)


def test_what_stands_in_an_opening_stays_modelled():
    wall = box(0, 0, 5, .25)
    niche, glass = box(1, .1, 2, .25), box(3, 0, 4, .12)
    out, walls = _read(_block(
        (0, 1, wall), (1, 2, wall.difference(unary_union((
            niche, glass, box(3, .13, 4, .25))))), (2, 3, wall)))
    assert len(walls) == 1 and len(out.walls[0].openings) == 2
    # The back of the niche and the glass, 1 cm thick.
    assert out.left == pytest.approx(1 * .1 + 1 * .01)


def test_an_open_block_is_refused():
    from core.wall_trace import NotAWall
    faces = _block((0, 3, unary_union((W15, box(0, 2, 5, 2.2)))))
    end = next(k for k, (o, _h) in enumerate(faces)
               if (abs(o[:, 0]) < 1e-6).all() and o[:, 1].min() > 1)
    with pytest.raises(NotAWall, match="open"):
        trace(faces[:end] + faces[end + 1:])


def test_two_rooms_of_different_height_do_not_overlap():
    plan = unary_union([box(0, 0, 4, .2), box(3.8, .2, 4, 3)])
    out, walls = _read(_block((0, 2.5, plan.union(box(4, 0, 8, .2))),
                              (2.5, 3, plan)))
    assert out.left == 0
    line = sorted((x for x in walls if x[0][0][1] == x[0][1][1]))
    assert [(x[2], x[3]) for x in line] == [(0, 3), (0, 2.5)]
    assert line[0][0][1][0] <= line[1][0][0][0] + 1e-6

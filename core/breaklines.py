# SPDX-License-Identifier: GPL-3.0-or-later
"""Breaklines: lines at their own heights that the ground must pass through —
the top and the foot of a bank, a ditch, a wall — put into a terrain that is
there already. Drape cuts a line into the ground at the ground's height; this
takes the ground to the line's."""
from __future__ import annotations

import numpy as np
import shapely
from PySide6.QtGui import QVector3D

from core.history import Command


def bend(mesh, lines) -> int:
    """The ground ``mesh`` through the ``lines`` (lists of (x, y, z) in its
    space). How many of its points moved."""
    from core.terrain_mesh import imprint_segments
    moved = 0
    for line in lines:
        points = [QVector3D(*map(float, p)) for p in line]
        edges = imprint_segments(mesh, list(zip(points, points[1:])))
        if not edges:
            continue
        shape = shapely.LineString([p[:2] for p in line])
        along = np.array([shape.project(shapely.Point(p[:2]))
                          for p in line])
        high = np.array([p[2] for p in line], dtype=float)
        order = np.argsort(along, kind="stable")
        for v in {v for e in edges for v in (e.v0, e.v1)}:
            p = v.position
            s = shape.project(shapely.Point(p.x(), p.y()))
            z = float(np.interp(s, along[order], high[order]))
            if abs(z - p.z()) > 1e-6:
                mesh.place_vertex(v, QVector3D(p.x(), p.y(), z))
                moved += 1
    return moved


class BreaklineCommand(Command):
    """``lines`` put into a ``terrain``; what is built in it is laid again
    on the ground as it now is. ``result``: how many points moved."""

    keeps_paint = True

    def __init__(self, terrain, lines) -> None:
        self.terrain, self.lines, self.result = terrain, lines, 0
        self._before = self._after = None

    def do(self, scene) -> None:
        from core import terrain_platform as tp
        t = self.terrain
        if self._after is None:
            self._before = t.mesh.capture_state(), tp._ext_state(t)
            if tp.has_base(t):
                base = tp.base_mesh(t)
                self.result = bend(base, self.lines)
                tp._set_entry(t, base=tp._pack(base), sig=None)
            else:
                self.result = bend(t.mesh, self.lines)
            self._after = t.mesh.capture_state(), tp._ext_state(t)
        t.mesh.restore_state(self._after[0])
        t.ext = tp._ext_state_copy(self._after[1])
        tp._dirty(scene)

    def undo(self, scene) -> None:
        from core import terrain_platform as tp
        self.terrain.mesh.restore_state(self._before[0])
        self.terrain.ext = tp._ext_state_copy(self._before[1])
        tp._dirty(scene)


def chains(edges) -> list:
    """Edges as lines, end to end, each a list of places."""
    near: dict = {}
    for a, b in edges:
        for p, q in ((a, b), (b, a)):
            near.setdefault(_at(p), (p, []))[1].append(q)
    left = {frozenset((_at(a), _at(b))) for a, b in edges}
    out = []
    # (from the ends first, then what closes on itself)
    for key in sorted(near, key=lambda k: len(near[k][1]) != 1):
        while True:
            start = next((q for q in near[key][1]
                          if frozenset((key, _at(q))) in left), None)
            if start is None:
                break
            line, now = [near[key][0]], start
            left.discard(frozenset((key, _at(start))))
            while True:
                line.append(now)
                here = _at(now)
                onward = [q for q in near[here][1]
                          if frozenset((here, _at(q))) in left]
                if len(near[here][1]) != 2 or not onward:
                    break
                left.discard(frozenset((here, _at(onward[0]))))
                now = onward[0]
            out.append(line)
    return out


def _at(p) -> tuple:
    return tuple(round(c, 4) for c in p)

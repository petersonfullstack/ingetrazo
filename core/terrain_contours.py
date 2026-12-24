# SPDX-License-Identifier: GPL-3.0-or-later
"""A terrain's contour lines and its colours by height.

The lines are worked out from the triangles whenever they are drawn, never
drawn into the model. How far apart they are is the terrain's own setting
(``ext["terrain"]["contours"]``): metres, ``"auto"`` for a round distance that
suits its relief, or nothing — then they show only while it is sculpted."""
from __future__ import annotations

import copy
import math

import numpy as np

from core.history import Command

AUTO = "auto"
#: Every so many lines, one is stronger and says its height.
MAJOR = 5
#: About how many lines ``"auto"`` aims at, and the most ever drawn.
AIM, MOST = 14, 400


def setting(group):
    """``None``, ``"auto"`` or the metres between lines."""
    ext = getattr(group, "ext", None)
    entry = ext.get("terrain") if isinstance(ext, dict) else None
    return entry.get("contours") if isinstance(entry, dict) else None


def interval(heights, wanted=AUTO) -> float:
    """The metres between lines over ``heights``; 0 for a level ground."""
    relief = float(np.ptp(heights)) if len(heights) else 0.0
    if relief < 1e-6:
        return 0.0
    if wanted in (None, AUTO):
        rough = relief / AIM
        ten = 10.0 ** math.floor(math.log10(rough))
        return ten * next(k for k in (1.0, 2.0, 5.0, 10.0)
                          if k * ten >= rough * 0.75)
    return max(float(wanted), relief / MOST)


def lines(points, tris, step: float):
    """``(ends, level)``: the contour lines every ``step`` metres as
    segments ``(k, 2, 3)``, and the number of the line each belongs to (its
    height is ``level * step``)."""
    none = np.empty((0, 2, 3)), np.empty(0, dtype=np.int64)
    if step <= 0.0 or not len(tris):
        return none
    # A hair above the round height: no corner is ever exactly on a line.
    z = points[:, 2] / step - 1e-6
    corner = z[tris]
    first = np.ceil(corner.min(1)).astype(np.int64)
    count = np.maximum(np.floor(corner.max(1)).astype(np.int64) - first + 1, 0)
    rows = np.repeat(np.arange(len(tris)), count)
    if not len(rows):
        return none
    level = first[rows] + (np.arange(len(rows))
                           - np.repeat(np.cumsum(count) - count, count))
    # A level stretch at a round height is no slope: the line round it only
    # followed the corners of its triangles.
    even = np.zeros(len(points), dtype=bool)
    even[tris[np.ptp(corner, axis=1) < 1e-5]] = True
    on = even[tris[rows]] & (np.abs(corner[rows] - level[:, None]) < 1e-4)
    rows, level = rows[~on.any(1)], level[~on.any(1)]
    ends = np.empty((len(rows), 2, 3))
    have = np.zeros(len(rows), dtype=np.int64)
    for k in range(3):
        a, b = tris[rows, k], tris[rows, (k + 1) % 3]
        low = z[a] < level
        cut = np.flatnonzero((low != (z[b] < level)) & (have < 2))
        t = (level[cut] - z[a[cut]]) / (z[b[cut]] - z[a[cut]])
        ends[cut, have[cut]] = (points[a[cut]] + t[:, None]
                                * (points[b[cut]] - points[a[cut]]))
        have[cut] += 1
    good = have == 2
    return ends[good], level[good]


def tags(ends, level, step: float) -> list:
    """``[(height, (x, y, z)), ...]``: where the stronger lines say their
    height, all toward the same side of the ground."""
    out = []
    middle = ends.mean(1)
    side = middle[:, 0] - middle[:, 1]
    for n in np.unique(level[level % MAJOR == 0]).tolist():
        of = np.flatnonzero(level == n)
        out.append((n * step, middle[of[int(side[of].argmax())]]))
    return out


def tinted(base, heights, size: float):
    """The colour of each point: ``base`` (r, g, b) on a level ground,
    towards blue in its lowest parts and red in its highest — the scale the
    point clouds have. ``size`` is how wide the ground is."""
    from georef.pointcloud import elevation_ramp
    low, relief = float(heights.min()), float(np.ptp(heights))
    if relief < 1e-6:
        return np.tile(np.asarray(base, dtype=np.float32), (len(heights), 1))
    ramp = elevation_ramp((heights - low) / relief) / 255.0
    much = 0.8 * min(relief / max(size * 0.01, 1e-9), 1.0)
    return (np.asarray(base) * (1.0 - much) + ramp * much).astype(np.float32)


class SetContoursCommand(Command):
    """How far apart the contour lines of some terrains are, or none."""

    keeps_paint = True

    def __init__(self, groups, value) -> None:
        self.groups = list(groups)
        self.value = value
        self._before = None

    def do(self, scene) -> None:
        self._before = [copy.deepcopy(g.ext) for g in self.groups]
        for g in self.groups:
            ext = dict(g.ext or {})
            entry = {k: v for k, v in (ext.get("terrain") or {}).items()
                     if k != "contours"}
            if self.value is not None:
                entry["contours"] = self.value
            ext["terrain"] = entry
            g.ext = ext
        scene.version += 1

    def undo(self, scene) -> None:
        for g, ext in zip(self.groups, self._before or ()):
            g.ext = ext
        scene.version += 1

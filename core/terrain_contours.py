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
AIM, MOST = 30, 400
#: How far over its height a line is really taken, in steps.
HAIR = 0.02

#: The colours of a relief map, low to high: meadow, sand, earth, rock; and
#: of what is under zero, shallow to deep.
LAND = ((0x9f, 0xd3, 0x9c), (0xcb, 0xe0, 0x9a), (0xf3, 0xe0, 0x9f),
        (0xe2, 0xb4, 0x74), (0xbc, 0x82, 0x52), (0x86, 0x56, 0x42))
WATER = ((0xb9, 0xe6, 0xee), (0x74, 0xc3, 0xe0), (0x3a, 0x92, 0xc8),
         (0x1d, 0x5f, 0x9f))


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
                          if k * ten >= rough * 0.65)
    return max(float(wanted), relief / MOST)


def lines(points, tris, step: float):
    """``(ends, level)``: the contour lines every ``step`` metres as
    segments ``(k, 2, 3)``, and the number of the line each belongs to (its
    height is ``level * step``)."""
    none = np.empty((0, 2, 3)), np.empty(0, dtype=np.int64)
    if step <= 0.0 or not len(tris):
        return none
    # A hair above the round height: a stretch left level at it is under its
    # line all over, not half in and half out.
    z = points[:, 2] / step - HAIR
    corner = z[tris]
    first = np.ceil(corner.min(1)).astype(np.int64)
    count = np.maximum(np.floor(corner.max(1)).astype(np.int64) - first + 1, 0)
    rows = np.repeat(np.arange(len(tris)), count)
    if not len(rows):
        return none
    level = first[rows] + (np.arange(len(rows))
                           - np.repeat(np.cumsum(count) - count, count))
    # The foot of it all is the outline itself.
    drop = np.abs(level - z.min()) < 2.0 * HAIR
    rows, level = rows[~drop], level[~drop]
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


def _joined(count, pairs):
    """The number of the group each of ``count`` things is in, joined by
    ``pairs``."""
    label = np.arange(count)
    if not len(pairs):
        return label
    a, b = pairs[:, 0], pairs[:, 1]
    while True:
        low = np.minimum(label[a], label[b])
        new = label.copy()
        np.minimum.at(new, a, low)
        np.minimum.at(new, b, low)
        new = new[new]
        if np.array_equal(new, label):
            return label
        label = new


def tags(ends, level, step: float) -> list:
    """``[(height, (x, y, z)), ...]``: where the stronger lines say their
    height — each closed line once, all toward the same side."""
    strong = level % MAJOR == 0
    ends, level = ends[strong], level[strong]
    if not len(ends):
        return []
    _p, corner = np.unique(ends.reshape(-1, 3).round(4), axis=0,
                           return_inverse=True)
    pairs = corner.reshape(-1, 2)
    line = _joined(len(_p), pairs)[pairs[:, 0]]
    middle = ends.mean(1)
    side = middle[:, 0] - middle[:, 1]
    long = np.linalg.norm(ends[:, 1] - ends[:, 0], axis=1)
    out = []
    for n in np.unique(line).tolist():
        of = np.flatnonzero(line == n)
        if long[of].sum() > 0:
            at = of[int(side[of].argmax())]
            out.append((level[at] * step, middle[at], float(long[of].sum())))
    longest = max(t[2] for t in out)
    return [t[:2] for t in out if t[2] > longest * 0.03]


def tops(points, edges, rim, step: float) -> list:
    """``[(height, (x, y, z), "top" or "bottom"), ...]`` of every hill and
    hollow: the parts between two contour lines with only lower, or only
    higher, ground round them. The low ground at the outline (``rim``, its
    points) is no hollow."""
    if step <= 0.0 or not len(edges):
        return []
    band = np.floor(points[:, 2] / step + 1e-4).astype(np.int64)
    same = band[edges[:, 0]] == band[edges[:, 1]]
    part = _joined(len(points), edges[same])
    a, b = edges[~same].T
    up = np.zeros(len(points), dtype=bool)
    down, out_of = up.copy(), up.copy()
    for x, y in ((a, b), (b, a)):
        up[part[x[band[y] > band[x]]]] = True
        down[part[x[band[y] < band[x]]]] = True
    out_of[part[rim]] = True
    out = []
    for n in np.flatnonzero((down & ~up) | (up & ~down & ~out_of)).tolist():
        of = np.flatnonzero(part == n)
        z = points[of, 2]
        end = float(z.max() if down[n] else z.min())
        flat = of[np.abs(z - end) < step * 0.05]
        middle = points[flat].mean(0)
        at = flat[int(np.hypot(*(points[flat, :2] - middle[:2]).T).argmin())]
        out.append((round(end, max(1 - math.floor(math.log10(step)), 0)),
                    points[at], "top" if down[n] else "bottom"))
    return out


def _ramp(colours, t):
    at = np.linspace(0.0, 1.0, len(colours))
    return np.column_stack([np.interp(t, at, [c[k] / 255.0 for c in colours])
                            for k in range(3)])


def bands(heights, step: float) -> list:
    """``[(low, high, colour), ...]`` from the lowest: the legend of a relief
    map, a band from one strong contour line to the next, green to brown
    above zero and light to deep blue under it."""
    if step <= 0.0 or not len(heights):
        return []
    wide = step * MAJOR
    first = math.floor(float(heights.min()) / wide + 1e-6)
    last = max(math.ceil(float(heights.max()) / wide - 1e-6), first + 1)
    ground = max(first, 0)
    out = []
    for k in range(first, last):
        if k < 0:
            colour = _ramp(WATER, [(-k - 0.5) / -first])[0]
        else:
            colour = _ramp(LAND, [(k - ground) / max(last - ground - 1, 1)])[0]
        out.append((k * wide, (k + 1) * wide, tuple(colour.tolist())))
    return out


def tinted(base, heights, size: float, legend) -> np.ndarray:
    """The colour of each point by ``legend`` (:func:`bands`), one band
    running into the next but for the shore; ``base`` (r, g, b) on a ground
    as good as level. ``size`` is how wide the ground is."""
    plain = np.tile(np.asarray(base, dtype=np.float64), (len(heights), 1))
    relief = float(np.ptp(heights))
    if not legend or relief < 1e-6:
        return plain.astype(np.float32)
    out = plain.copy()
    for under in (True, False):
        rows = [b for b in legend if (b[1] <= 0) == under]
        of = (heights < 0) == under
        if rows and of.any():
            middle = [(b[0] + b[1]) / 2 for b in rows]
            for k in range(3):
                out[of, k] = np.interp(heights[of], middle,
                                       [b[2][k] for b in rows])
    much = min(relief / max(size * 0.002, 1e-9), 1.0)
    return (plain * (1.0 - much) + out * much).astype(np.float32)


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

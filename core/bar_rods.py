# SPDX-License-Identifier: GPL-3.0-or-later
"""The bars of the model as they are — round, as thick as they are, bent on
the pin of the code and with the hooks of the stirrups — for the 3D view
(:meth:`views.viewport.render.RenderMixin._draw_bars`)."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from core import nbr6118 as code
from core.piece_look import COLORS

#: The bars that go round the others, and those of no piece of the structure.
AROUND, OTHER = (.56, .60, .64), (.35, .38, .42)
#: Straight parts a bend is drawn with, and the floats of a part: its two
#: ends, how thick it is at each, its colour.
PARTS, WIDE = 4, 11


@dataclass
class Rods:
    """``lines``: ends by pairs of ``x, y, z, r, g, b``, for what is far;
    ``rods``: the parts; of each piece, ``lows``, ``highs`` and the thickest
    bar, and where its parts begin (one more at the end)."""

    lines: np.ndarray
    rods: np.ndarray
    lows: np.ndarray
    highs: np.ndarray
    thick: np.ndarray
    starts: np.ndarray


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def hooked(p: np.ndarray, d: float, steel: str, angle: float, tail: float
           ) -> np.ndarray:
    """The closed stirrups ``p`` (bars by corners) as the bar goes: from the
    tip of a hook, all round, to the tip of the other, beside it."""
    a, b = _unit(p[:, 1] - p[:, 0]), _unit(p[:, -1] - p[:, 0])
    # Past the corner the bar turns ``angle`` from the way it came.
    k = math.radians(angle)
    bend = (code.stirrup_pin(steel, d) + d) / 2 * math.tan(min(k, 2.5) / 2)
    long = tail + bend
    first = p[:, 0] + long * _unit(-a * math.cos(k) + b * math.sin(k))
    last = p[:, 0] + long * _unit(-b * math.cos(k) + a * math.sin(k))
    beside = _unit(np.cross(a, b)) * d
    return np.concatenate([first[:, None], p, (p[:, 0] + beside)[:, None],
                           (last + beside)[:, None]], 1)


def rounded(p: np.ndarray, pin: float, d: float) -> np.ndarray:
    """The bars ``p`` (bars by points) with their bends round, on ``pin``."""
    if p.shape[1] < 3:
        return p
    radius = (pin + d) / 2
    into, out = p[:, 1:-1] - p[:, :-2], p[:, 2:] - p[:, 1:-1]
    room = np.minimum(np.linalg.norm(into, axis=2),
                      np.linalg.norm(out, axis=2)) * .499
    a, b = _unit(into), _unit(out)
    turn = np.arccos(np.clip((a * b).sum(2), -1, 1))
    t = np.minimum(radius * np.tan(np.minimum(turn, 3.0) / 2), room)
    at = np.linspace(0, 1, PARTS + 1)[None, None, :, None]
    one = (p[:, 1:-1] - a * t[..., None])[:, :, None]
    two = (p[:, 1:-1] + b * t[..., None])[:, :, None]
    # An arc of a circle, as the weighted curve of its three points.
    w = np.cos(turn / 2)[..., None, None]
    mid = p[:, 1:-1][:, :, None]
    k1, k2, k3 = (1 - at) ** 2, 2 * at * (1 - at) * w, at ** 2
    arc = (k1 * one + k2 * mid + k3 * two) / (k1 + k2 + k3)
    return np.concatenate([p[:, :1], arc.reshape(len(p), -1, 3),
                           p[:, -1:]], 1)


def parts(p: np.ndarray, d: float, color) -> np.ndarray:
    """The straight parts of the bars ``p``, with a lid at each tip."""
    a, b = p[:, :-1].reshape(-1, 3), p[:, 1:].reshape(-1, 3)
    way, r = b - a, d / 2
    long = np.linalg.norm(way, axis=1)
    here = long > 1e-5
    a, b, u = a[here], b[here], way[here] / long[here, None]
    # A little into one another, or the bends would show gaps.
    rows = [(a - u * r * .2, b + u * r * .2, r, r)]
    for tip, way in ((p[:, 0], p[:, 0] - p[:, 1]),
                     (p[:, -1], p[:, -1] - p[:, -2])):
        u = _unit(way)
        rows.append((tip + u * r * .2, tip + u * r * .3, r, 0.0))
    return np.concatenate([np.hstack([a, b, np.tile(
        (r1, r2, *color), (len(a), 1))]) for a, b, r1, r2 in rows]).astype(
            "f4")


def rods(sets, kinds: dict) -> Rods | None:
    """The bars of ``sets`` (:func:`core.bim_bars.bar_sets`), piece by piece;
    ``kinds``: the category of each piece."""
    hosts: dict = {}
    for s in sets:
        hosts.setdefault(s.host, []).append(s)
    lines, out, lows, highs, thick, starts = [], [], [], [], [], [0]
    for host, some in hosts.items():
        mine = []
        for s in some:
            steel = s.grade if s.grade in code.YIELD else "CA-50"
            layout = (s.set or {}).get("layout")
            layout = next(iter(layout.values()), None) if isinstance(
                layout, dict) else None
            hooks = (layout or {}).get("hooks") if isinstance(
                layout, dict) else None
            same: dict = {}
            for b in s.bars:
                if len(b.points) > 1:
                    same.setdefault((b.closed, len(b.points)), []).append(
                        b.points)
            for (closed, _n), rows in same.items():
                p, d = np.array(rows, float), s.diameter
                color = AROUND if closed else COLORS.get(kinds.get(host), OTHER)
                if closed and hooks:
                    # Of a beam, they close at the top.
                    p = np.roll(p, -int((p[0, :, 2] > p[0, :, 2].max()
                                         - 1e-3).argmax()), 1)
                    p = hooked(p, d, steel, hooks["angle"], max(
                        hooks["tail"] * d, .05))
                elif closed:
                    p = np.concatenate([p, p[:, :1]], 1)
                ends = np.stack([p[:, :-1], p[:, 1:]], 2).reshape(-1, 3)
                lines.append(np.hstack([ends, np.tile(color, (len(ends), 1))]))
                mine.append(parts(rounded(p, code.stirrup_pin(
                    steel, d) if closed else code.pin(steel, d), d), d,
                                  color))
        if not mine:
            continue
        mine = np.concatenate(mine)
        out.append(mine)
        ends = mine[:, :6].reshape(-1, 3)
        lows.append(ends.min(0))
        highs.append(ends.max(0))
        thick.append(2 * float(mine[:, 6].max()))
        starts.append(starts[-1] + len(mine))
    if not out:
        return None
    return Rods(np.concatenate(lines).astype("f4"), np.concatenate(out),
                np.array(lows), np.array(highs), np.array(thick),
                np.array(starts))


def near(rods: Rods, mvp: np.ndarray, high: int, least: float = 1.5,
         most: int = 500_000) -> np.ndarray:
    """Which pieces are seen with their bars round: those in the picture,
    ``high`` pixels tall, whose thickest bar is ``least`` pixels wide, the
    nearest first, up to ``most`` parts."""
    lo, hi = rods.lows, rods.highs
    at = np.stack([np.stack([(lo, hi)[i][:, 0], (lo, hi)[j][:, 1],
                             (lo, hi)[k][:, 2], np.ones(len(lo))], 1)
                   for i in (0, 1) for j in (0, 1) for k in (0, 1)], 1)
    q = at @ mvp.T
    w = q[..., 3:]
    seen = ~((q[..., :2] > w).all(1) | (q[..., :2] < -w).all(1)).any(1) & (
        w[..., 0] > 0).any(1)
    # How many pixels a metre is, at the corner that is nearest.
    close = np.maximum(w[..., 0].min(1), 1e-3)
    wide = rods.thick * np.linalg.norm(mvp[1, :3]) * high / 2 / close
    some = np.flatnonzero(seen & (wide >= least))
    some = some[np.argsort(close[some])]
    return some[np.cumsum(rods.starts[some + 1] - rods.starts[some]) <= most]

# SPDX-License-Identifier: GPL-3.0-or-later
"""Rain running over a grid of heights, in numpy: the local inertial form of
the shallow-water equations (Bates, Horritt and Fewtrell, 2010) as CivilCraft's
``rain.js`` has it, where a program of its own would take a hundred times as
long. Metres and seconds; what falls off the edges is gone."""
from __future__ import annotations

import numpy as np

G = 9.80665
#: Water thinner than this does not run.
THIN = 1e-5


def run(z, cell: float, rain: float, lasts: float, end: float,
        loss: float = 0.0, n: float = 0.035, wall=None) -> dict:
    """``z``: heights ``(rows, columns)``, NaN where there is no ground;
    ``rain`` and ``loss`` in m/s; ``wall``: where nothing gets in. ``{depth
    (the greatest), last, volumes, hydrograph [(t, flow out)], peak}``."""
    z = np.asarray(z, float)
    dry = np.isnan(z) if wall is None else np.isnan(z) | wall
    closed = np.zeros_like(dry) if wall is None else wall
    ny, nx = z.shape
    pad = np.full((ny + 2, nx + 2), np.nan)
    pad[1:-1, 1:-1] = np.where(dry, np.nan, z)
    shut = np.zeros((ny + 2, nx + 2), bool)
    shut[1:-1, 1:-1] = closed
    h = np.zeros_like(pad)
    out_x, out_y = _edge_falls(pad, shut, cell)
    qx, qy = np.zeros((ny + 2, nx + 1)), np.zeros((ny + 1, nx + 2))
    live = ~np.isnan(pad)
    area = cell * cell
    t, deep = 0.0, np.zeros_like(h)
    vol = dict.fromkeys(("rain", "loss", "out"), 0.0)
    graph, every, following = [], max(1.0, end / 400), 0.0
    ground = np.where(live, pad, 0.0)
    while t < end - 1e-9:
        dt = min(20.0, 0.7 * cell / np.sqrt(G * max(h.max(), 0.01)),
                 end - t)
        if t < lasts:
            dt = min(dt, lasts - t)
        dt = float(dt)
        for q, axis, falls in ((qx, 1, out_x), (qy, 0, out_y)):
            a = (slice(None), slice(None, -1)) if axis else (
                slice(None, -1), slice(None))
            b = (slice(None), slice(1, None)) if axis else (
                slice(1, None), slice(None))
            level = ground + h
            both = live[a] & live[b]
            hf = np.maximum(level[a], level[b]) - np.maximum(
                ground[a], ground[b])
            wet = both & (hf > THIN)
            safe = np.where(wet, hf, 1.0)
            new = (q - G * safe * dt * (level[b] - level[a]) / cell) / (
                1 + G * dt * n * n * np.abs(q) / safe ** (7 / 3))
            most = safe * np.sqrt(G * safe)
            q[:] = np.where(wet, np.clip(new, -most, most), 0.0)
            for side, sign, slope in falls:        # over the edges
                here = h[a] if side else h[b]
                run_off = slope > 0
                go = np.where(run_off & (here > THIN), np.minimum(
                    here ** (5 / 3) * np.sqrt(np.maximum(slope, 0)) / n,
                    here * np.sqrt(G * here)), 0.0)
                q += sign * go
        falling = (rain if t < lasts else 0.0) * dt
        have = h + np.where(live, falling, 0.0)
        taken = np.minimum(have, loss * dt)
        have -= taken
        leaving = np.zeros_like(h)
        leaving[:, :-1] += np.maximum(qx, 0)
        leaving[:, 1:] += np.maximum(-qx, 0)
        leaving[:-1] += np.maximum(qy, 0)
        leaving[1:] += np.maximum(-qy, 0)
        give = leaving * dt / cell
        # No cell gives more than it has.
        share = np.where(give > have, have / np.maximum(give, 1e-30), 1.0)
        qx *= np.where(qx > 0, share[:, :-1], share[:, 1:])
        qy *= np.where(qy > 0, share[:-1], share[1:])
        h = have
        h[:, :-1] -= qx * dt / cell
        h[:, 1:] += qx * dt / cell
        h[:-1] -= qy * dt / cell
        h[1:] += qy * dt / cell
        gone = float(h[~live].sum()) * area
        h[~live] = 0.0
        np.maximum(h, 0.0, out=h)
        np.maximum(deep, h, out=deep)
        vol["rain"] += falling * live.sum() * area
        vol["loss"] += float(taken[live].sum()) * area
        vol["out"] += gone
        t += dt
        if t >= following:
            graph.append((float(t), gone / dt))
            following += every
    vol["stored"] = float(h.sum()) * area
    peak = max(graph, key=lambda g: g[1], default=(0.0, 0.0))
    return {"depth": deep[1:-1, 1:-1], "last": h[1:-1, 1:-1],
            "volumes": vol, "hydrograph": graph,
            "peak": {"t": peak[0], "q": peak[1]}}


def _edge_falls(pad, shut, cell: float) -> tuple:
    """The faces where the ground ends, for each way: ``[(whether the water
    is before the face, the sign of what leaves, its slope)]``."""
    live = ~np.isnan(pad)
    out = []
    for axis in (1, 0):
        z, on, no = ((m if axis else m.T) for m in (pad, live, shut))
        with np.errstate(invalid="ignore"):
            down = (z[:, :-1] - z[:, 1:]) / cell       # falls going up in x
        ahead = np.zeros((z.shape[0], z.shape[1] - 1))
        back = ahead.copy()
        ahead[:, 1:] = np.nan_to_num(down[:, :-1])
        back[:, :-1] = np.nan_to_num(-down[:, 1:])
        before = on[:, :-1] & ~on[:, 1:] & ~no[:, 1:]
        after = ~on[:, :-1] & on[:, 1:] & ~no[:, :-1]
        faces = [(True, 1.0, np.where(before, np.maximum(ahead, 1e-3), 0)),
                 (False, -1.0, np.where(after, np.maximum(back, 1e-3), 0))]
        out.append([(side, sign, s if axis else s.T)
                    for side, sign, s in faces])
    return tuple(out)

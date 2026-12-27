# SPDX-License-Identifier: GPL-3.0-or-later
"""The circle a slope would slide on, looked for among thousands at once: the
simplified method of slices (Bishop, 1955) in numpy, and the ordinary one
(Fellenius, 1936). The same as CivilCraft's ``geotech.js`` tells of one
circle, and a slope may slide out at its foot."""
from __future__ import annotations

import numpy as np

WATER = 9.81                  # kN/m³


def safety(ground, soils, circles, water=None, quake: float = 0.0,
           floor: float = -1e9, slices: int = 24, steps: int = 160) -> tuple:
    """``(factor, by the ordinary method, from, to)`` of each of the
    ``circles`` ``(N, 3)`` (centre and radius); infinite for those that cut
    no slice off. ``soils``: from the top, with
    ``from``, ``gamma``, ``c`` and ``phi``, each as deep under the ground
    everywhere."""
    gx, gz = np.asarray(ground, float).T
    xc, zc, r = np.asarray(circles, float).T
    out, plain = np.full(len(xc), np.inf), np.full(len(xc), np.inf)
    starts_at, ends_at = np.zeros(len(xc)), np.zeros(len(xc))
    low, high = np.maximum(xc - r, gx[0]), np.minimum(xc + r, gx[-1])
    t = np.linspace(0, 1, steps)
    x = low[:, None] + (high - low)[:, None] * t
    under = zc[:, None] - np.sqrt(np.maximum(
        r[:, None] ** 2 - (x - xc[:, None]) ** 2, 0))
    inside = np.interp(x, gx, gz) - under > 1e-6
    # The longest stretch the arc is under the ground, both ends out of it.
    first, last, best = (np.zeros(len(xc), int) for _k in range(3))
    run = np.zeros(len(xc), int)
    for k in range(steps):
        run = np.where(inside[:, k], run + 1, 0)
        longer = run > best
        best = np.where(longer, run, best)
        last = np.where(longer, k, last)
    first = last - best + 1
    good = (best > 3) & (first > 0) & (last < steps - 1) & (
        zc - r > floor - 1e-6)
    if not good.any():
        return out, plain, starts_at, ends_at
    n = np.flatnonzero(good)
    a, b = x[n, first[n] - 1], x[n, last[n] + 1]
    wide = ((b - a) / slices)[:, None]
    mid = a[:, None] + wide * (np.arange(slices) + 0.5)
    base = zc[n, None] - np.sqrt(np.maximum(
        r[n, None] ** 2 - (mid - xc[n, None]) ** 2, 1e-9))
    top = np.interp(mid, gx, gz)
    deep = np.maximum(top - base, 0)
    starts = np.array([s["from"] for s in soils])
    ends = np.append(starts[1:], 1e9)
    gamma, cohesion, friction = (np.array([s[k] for s in soils]) for k in (
        "gamma", "c", "phi"))
    weight = sum(g * np.clip(deep - p, 0, q - p)
                 for g, p, q in zip(gamma, starts, ends)) * wide
    which = np.clip(np.searchsorted(starts, deep, side="right") - 1, 0,
                    len(soils) - 1)
    c = cohesion[which]
    tan = np.tan(np.radians(friction[which]))
    lean = (mid - xc[n, None]) / r[n, None]
    drive = (weight * lean).sum(1)
    way = np.where(drive < 0, -1.0, 1.0)[:, None]
    lean, drive = lean * way, np.abs(drive)
    drive = drive + quake * (weight * (zc[n, None] - (top + base) / 2)
                             / r[n, None]).sum(1)
    level = np.sqrt(np.maximum(1 - lean ** 2, 1e-9))
    press = 0.0
    if water is not None:
        wx, wz = np.asarray(water, float).T
        press = WATER * np.maximum(np.interp(mid, wx, wz) - base, 0)
    hold = c * wide + np.maximum(weight - press * wide, 0) * tan
    fs = np.ones(len(n))
    for _k in range(25):
        m = np.maximum(level + lean * tan / fs[:, None], 0.2)
        fs = (hold / m).sum(1) / np.maximum(drive, 1e-9)
    out[n] = np.where(drive > 1e-6, fs, np.inf)
    # (each slice by itself: what presses on its base, along it)
    along = c * wide / level + np.maximum(
        weight * level - press * wide / level, 0) * tan
    plain[n] = np.where(drive > 1e-6, along.sum(1) / np.maximum(
        drive, 1e-9), np.inf)
    starts_at[n], ends_at[n] = a, b
    return out, plain, starts_at, ends_at


def worst(ground, soils, floor: float, water=None, quake: float = 0.0):
    """The circle the slope is least safe on: ``{circle, fs, ordinary, xl,
    xr}``, or None."""
    gx, gz = np.asarray(ground, float).T
    tall = max(float(np.ptp(gz)), 0.5)
    if np.ptp(gz) < 0.2:
        return None
    x0, x1 = gx[0], gx[-1]
    z0, z1 = gz.max() + 0.02 * tall, gz.max() + 2.5 * tall
    best, found = np.inf, None
    for turn in range(6):
        xs = np.linspace(x0, x1, 24 if not turn else 9)
        zs = np.linspace(z0, z1, 16 if not turn else 9)
        share = np.linspace(0.02, 1.0, 26)
        xc, zc, s = (q.ravel() for q in np.meshgrid(xs, zs, share))
        # From one that only grazes the ground to one down to the floor.
        near = np.maximum(zc - np.interp(xc, gx, gz), 0.02)
        far = zc - floor
        grazes = np.min(np.hypot(
            xc[:, None] - np.linspace(gx[0], gx[-1], 60)[None],
            zc[:, None] - np.interp(np.linspace(gx[0], gx[-1], 60), gx,
                                    gz)[None]), axis=1)
        r = grazes + (far - grazes) * s
        ok = (r > 0.05) & (near > 0)
        circles = np.column_stack([xc, zc, r])[ok]
        fs = safety(ground, soils, circles, water, quake, floor)[0]
        k = int(np.argmin(fs))
        if fs[k] < best:
            best, found = float(fs[k]), circles[k]
        if found is None:
            return None
        wide, high = (x1 - x0) / (24 if not turn else 5), (z1 - z0) / (
            16 if not turn else 5)
        x0, x1 = found[0] - wide, found[0] + wide
        z0 = max(found[1] - high, gz.max() + 0.01 * tall)
        z1 = found[1] + high
    fs, plain, a, b = (float(v[0]) for v in safety(
        ground, soils, [found], water, quake, floor, 120, 1200))
    return {"circle": found.tolist(), "fs": fs, "ordinary": plain,
            "xl": a, "xr": b}

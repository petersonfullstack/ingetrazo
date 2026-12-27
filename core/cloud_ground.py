# SPDX-License-Identifier: GPL-3.0-or-later
"""The bare ground in a point cloud that has trees and houses in it: the
progressive morphological filter of Zhang and others (2003), as CivilCraft has
it, over a grid of the lowest points."""
from __future__ import annotations

import numpy as np


def _slid(z, reach: int, how) -> np.ndarray:
    """The least or the most of ``z`` in a square of ``2 reach + 1`` cells."""
    for axis in (0, 1):
        n = z.shape[axis]
        out = z.copy()
        done = 0
        while done < reach:              # doubling what is looked at
            step = min(done + 1, reach - done)
            wider = out.copy()
            for sign in (1, -1):
                k = min(step, n)
                a, b = [slice(None)] * 2, [slice(None)] * 2
                a[axis] = slice(k, None) if sign > 0 else slice(None, n - k)
                b[axis] = slice(None, n - k) if sign > 0 else slice(k, None)
                wider[tuple(b)] = how(wider[tuple(b)], out[tuple(a)])
            out, done = wider, done + step
        z = out
    return z


def bare(points, cell: float, building: float, slope: float = 0.3,
         over: float | None = None) -> tuple:
    """``(ground points, {"cells", "objects", "strays"})``: the lowest point
    of each cell, without what rises from the ground — nothing wider than
    ``building`` is ground, and no ground is steeper than ``slope``."""
    points = np.asarray(points, float)
    points = points[np.isfinite(points).all(1)]
    over = cell * 0.3 if over is None else over
    if not len(points):
        return points, {"cells": 0, "objects": 0, "strays": 0}
    low = points[:, :2].min(0)
    at = ((points[:, :2] - low) / cell).astype(int)
    nx, ny = at.max(0) + 1
    if int(nx) * int(ny) > 20_000_000:
        raise ValueError("fine")
    key = at[:, 1] * nx + at[:, 0]
    order = np.lexsort((points[:, 2], key))
    first = order[np.concatenate([[True], np.diff(key[order]) > 0])]
    z = np.full(nx * ny, np.nan)
    z[key[first]] = points[first, 2]
    z = z.reshape(ny, nx)
    has = ~np.isnan(z)
    # a point far under those round it is a stray one
    wide = np.pad(z, 1, constant_values=np.nan)
    round_ = np.stack([wide[1 + j:ny + 1 + j, 1 + i:nx + 1 + i]
                       for j in (-1, 0, 1) for i in (-1, 0, 1) if i or j])
    enough = (~np.isnan(round_)).sum(0) >= 4
    middle = np.full(z.shape, np.nan)
    middle[enough] = np.nanmedian(round_[:, enough], 0)
    stray = has & enough & (middle - z > slope * cell * 3 + 3 * over)
    # the empty cells as the nearest that has a point
    full = np.where(stray, np.nan, z)
    while np.isnan(full).any():
        wide = np.pad(full, 1, constant_values=np.nan)
        near = np.stack([wide[:-2, 1:-1], wide[2:, 1:-1], wide[1:-1, :-2],
                         wide[1:-1, 2:]])
        known = ~np.isnan(near)
        fill = np.isnan(full) & known.any(0)
        if not fill.any():
            break
        pick = known.argmax(0)
        full[fill] = np.take_along_axis(near, pick[None], 0)[0][fill]
    thing = np.zeros(z.shape, bool)
    before, k = 1, 1
    while True:
        window = 2 ** k + 1
        reach = window // 2
        opened = _slid(_slid(full, reach, np.minimum), reach, np.maximum)
        most = min(cell * 6, slope * (window - before) * cell + over)
        thing |= has & ~stray & (full - opened > most)
        full, before, k = opened, window, k + 1
        if window * cell >= building or window > max(nx, ny):
            break
    rows, columns = np.divmod(key[first], nx)
    keep = ~thing[rows, columns] & ~stray[rows, columns]
    return points[first[keep]], {"cells": int(has.sum()), "objects": int(
        thing.sum()), "strays": int(stray.sum())}


def points_of(scene) -> np.ndarray:
    """The points of the clouds that are in sight (or the selected ones)."""
    clouds = [c for c in scene.point_clouds if not c.streamed and c.visible]
    chosen = [c for c in clouds if c in scene.selection] or clouds
    return np.concatenate([np.zeros((0, 3)), *(
        c.to_world(c.positions) for c in chosen)])


def terrain_command(points, name: str):
    """The command that lays a terrain through the ground found."""
    from core.site_studies.survey import terrain_through
    return terrain_through(None, points.tolist(), name)

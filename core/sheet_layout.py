# SPDX-License-Identifier: GPL-3.0-or-later
"""How the drawings go on a sheet: in rows, the small ones one over another
beside the large, each in its cell; and the model seen in 3D on them, whole or
some of its pieces, from a corner and as large as its cell."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from core.composition import DesenhoItem, MarcoVista

#: From where the building is looked at, degrees.
YAW, PITCH = -52.0, 24.0
#: A row is made no higher than this over what it needs, mm.
LOOSE = 45.0


@dataclass
class Block:
    """What takes a cell: how large it is, with its title."""

    w: float
    h: float
    item: object
    #: Those with the same are in a row by themselves.
    row: str = ""


def arrange(blocks: list, wide: float, high: float) -> tuple:
    """Where each block goes, ``[(x, y, w, h)]``, the room that is left
    shared out, and how high they all are; ``(None, …)`` when one is too
    wide."""
    if any(b.w > wide + .01 for b in blocks):
        return None, 1e9
    n = range(len(blocks))
    best = None
    for order in (list(n), sorted(n, key=lambda i: -blocks[i].h), sorted(
            n, key=lambda i: (-blocks[i].w, -blocks[i].h))):
        rows = _rows(blocks, order, wide)
        tall = sum(r[0] for r in rows)
        if best is None or tall < best[0] - 1:
            best = tall, rows
    if best is None:
        return [], 0.0
    tall, rows = best
    more = min(max(high - tall, 0.0) / max(len(rows), 1), LOOSE)
    out: list = [None] * len(blocks)
    y = 0.0
    for h, cols in rows:
        h += more
        free = (wide - sum(c[0] for c in cols)) / len(cols)
        x = 0.0
        for w, pile in cols:
            w += free
            each = (h - sum(blocks[i].h for i in pile)) / len(pile)
            v = y
            for i in pile:
                out[i] = x, v, w, blocks[i].h + each
                v += blocks[i].h + each
            x += w
        y += h
    return out, tall


def _rows(blocks, order, wide: float) -> list:
    """``[(height, [(width, [blocks one over another])])]``."""
    left, out = list(order), []
    while left:
        row = blocks[left[0]].row
        mine = [i for i in left if blocks[i].row == row]
        h = blocks[mine[0]].h if not row else max(blocks[i].h for i in mine)
        x, cols = 0.0, []
        while True:
            i = next((i for i in mine if i in left and blocks[i].w
                      <= wide - x + .01 and blocks[i].h <= h + .01), None)
            if i is None:
                break
            left.remove(i)
            w, pile, used = blocks[i].w, [i], blocks[i].h
            while not row:
                k = next((k for k in mine if k in left and blocks[k].w <= max(
                    w * 1.04, min(w * 1.25, wide - x)) and blocks[k].h
                    <= h - used + .01), None)
                if k is None:
                    break
                left.remove(k)
                pile.append(k)
                used += blocks[k].h
                w = max(w, blocks[k].w)
            cols.append((w, pile))
            x += w
        out.append((h, cols))
    return out


# ---- the model on a sheet ------------------------------------------------------------------------------

@dataclass
class View:
    """Some pieces of the building: of which kinds (:data:`KINDS`), from and
    to which heights and, in plan, within which box."""

    title: str
    z: tuple = (-1e6, 1e6)
    kinds: tuple = ()
    xy: tuple | None = None
    style: str = "Colours by piece"
    yaw: float = YAW

    @property
    def spec(self) -> dict:
        return {"kinds": list(self.kinds), "z": [round(float(v), 3)
                                                 for v in self.z],
                **({"xy": [round(float(v), 3) for v in self.xy]}
                   if self.xy else {})}


def boxes(whole) -> list:
    """The pieces of the structure as boxes: ``(kind, lowest corner, highest
    corner)``."""
    s, out = whole.structure, []
    for c in s.read.columns:
        a, b, c_, d = c.outline().bounds
        out.append(("column", (a, b, c.z[0]), (c_, d, c.z[1])))
    for st in s.storeys:
        for b in st.beams:
            p = np.array([v[:2] for v in b.path], float)
            w, h = b.section.size[:2]
            top = st.z
            out.append(("beam", (*(p.min(0) - w / 2), top - h), (
                *(p.max(0) + w / 2), top)))
    for x in s.panels:
        a, b, c_, d = x.area.bounds
        out.append(("floor", (a, b, x.slab.top - x.slab.thickness), (
            c_, d, x.slab.top)))
    for w in s.shells:
        p = np.array([w.a, w.b], float)
        t = w.thickness / 2
        out.append(("wall", (*(p.min(0) - t), w.z[0]), (*(p.max(0) + t),
                                                       w.z[1])))
    for g in whole.groups:
        if g.kind == "footings" and getattr(g.of, "plan", None) is not None:
            a, b, c_, d = g.of.plan.bounds
            out.append(("foundation", (a, b, g.of.z[0]), (c_, d,
                                                          g.of.z[1])))
        elif g.kind == "stairs" and g.of is not None:
            q = np.vstack([np.asarray(p.ring, float)
                           for p in g.of.piece.plates])
            out.append(("stair", tuple(q.min(0)), tuple(q.max(0))))
    return out


def within(spec: dict, kind: str, low, high) -> bool:
    """Whether a piece is one of those a view shows."""
    kinds, z, xy = spec.get("kinds"), spec.get("z"), spec.get("xy")
    if kinds and kind not in kinds:
        return False
    if z and not (low[2] >= z[0] - .12 and high[2] <= z[1] + .12):
        return False
    return not xy or (min(high[0], xy[2]) > max(low[0], xy[0])
                      and min(high[1], xy[3]) > max(low[1], xy[1]))


def framed(view: View, some: list, x: float, y: float, w: float, h: float,
           number: str = "") -> MarcoVista | None:
    """A view in a cell of the sheet, as large as it goes over its title;
    None with nothing to see."""
    spec = view.spec
    mine = [(a, b) for kind, a, b in some if within(spec, kind, a, b)]
    if not mine:
        return None
    a, e = math.radians(view.yaw), math.radians(PITCH)
    eye = np.array((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a),
                    math.sin(e)))
    right = np.cross(-eye, (0, 0, 1.0))
    right = right / np.linalg.norm(right)
    up = np.cross(right, -eye)
    at = np.array([[u, v, t] for lo, hi in mine for u in (lo[0], hi[0])
                   for v in (lo[1], hi[1]) for t in (lo[2], hi[2])], float)
    u, v, t = at @ right, at @ up, at @ eye
    wide, high = max(w - 10, 10.0), max(h - 22, 10.0)
    scale = 1.03 * max(np.ptp(u) / wide, np.ptp(v) / high) * 1000
    target = right * (u.min() + u.max()) / 2 + up * (
        v.min() + v.max()) / 2 + eye * float(t.mean())
    return MarcoVista(
        x_mm=round(x + 5, 2), y_mm=round(y + 4, 2), w_mm=round(wide, 2),
        h_mm=round(high, 2), scale_n=round(float(scale), 2),
        view_key="std:iso", style=f"style:{view.style}", paper_bg=True,
        annotations=False, show_title=True, title_source="custom",
        title_text=view.title, title_scale=False, title_style="badge",
        title_number=number, cam_target=[round(float(c), 4) for c in target],
        cam_yaw=a, cam_pitch=e, pieces=spec)

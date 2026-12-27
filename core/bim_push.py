# SPDX-License-Identifier: GPL-3.0-or-later
"""Push/Pull on the BIM engine's elements: the face pulled says what of the
element changes — a wall's height, its length or where it stands, an edge of
a slab's or a roof's outline, a column's height, a beam's reach. It stays the
element it was, with its type."""
from __future__ import annotations

import numpy as np

from core.bim_link import BimCommand, number
from core.bim_walls import square_off


def push(link, i: str, normal, point, distance: float) -> BimCommand | None:
    """The command that takes the face of the element ``i`` at ``point``,
    looking to ``normal``, ``distance`` out (negative: in); None when that
    face of such an element is not to be pulled."""
    category = link.row(i)["category"]
    known = link.params(i)["params"]
    n = np.array(normal, dtype=float)
    up = abs(n[2]) > 0.9
    at = np.array(point, dtype=float)
    d = round(float(distance), 5)
    rise = d if n[2] > 0 else -d
    if category in ("wall", "column"):
        if up or (known.get("profile") and abs(n[2]) > 0.3):
            return _set(i, _taller(known, d) if n[2] > 0
                        else _deeper(known, d))
        if category == "wall" and not known.get("bulge"):
            end = _end(known, n, at)
            if end is not None:
                return _stretch(i, known, end, d)
        return _move(i, n, d)
    if category == "beam":
        if up:
            return _set(i, {"top_offset": _sum(known["top_offset"], rise)})
        end = _end(known, n, at)
        return (_stretch(i, known, end, d) if end is not None
                else _move(i, n, d))
    if category in ("floor", "ceiling", "roof"):
        if abs(n[2]) > 0.3:               # a sloped side is pulled up, too
            field = "base_offset" if category == "roof" else "height_offset"
            return _set(i, {field: _sum(known[field], rise)})
        field = "footprint" if category == "roof" else "boundary"
        outline = _edge_out(known[field], n, at, d,
                            known.get("overhang", 0.0))
        return _set(i, {field: outline}) if outline else None
    if category == "foundation":
        if up:
            return _set(i, {"top_offset": _sum(known["top_offset"], rise)})
        slab = known["shape"].get("Slab")
        if slab:
            outline = _edge_out(slab["boundary"], n, at, d)
            return _set(i, {"shape": {"Slab": {
                **slab, "boundary": outline}}}) if outline else None
    return None


def _sum(a: float, b: float) -> float:
    return round(a + b, 5)


def _set(i: str, params: dict) -> BimCommand:
    def work(link, _scene):
        if link.row(i)["category"] == "wall":
            square_off(link, number(i))
        link.run("element_set", id=number(i), params=params)
    return BimCommand(work)


def _move(i: str, n, d: float) -> BimCommand:
    return BimCommand(lambda link, _scene: link.run(
        "elements_move", ids=[number(i)], delta=[
            round(float(n[0]) * d, 5), round(float(n[1]) * d, 5)]))


def _taller(known: dict, d: float) -> dict:
    top = known["top"]
    if isinstance(top, dict) and "Level" in top:
        level = top["Level"]
        return {"top": {"Level": {**level,
                                  "offset": _sum(level["offset"], d)}}}
    return {"height": _sum(known["height"], d)}


def _deeper(known: dict, d: float) -> dict:
    """Its foot goes down and its top stays."""
    out = {"base_offset": _sum(known["base_offset"], -d)}
    if known["top"] == "Unconnected":
        out["height"] = _sum(known["height"], d)
    return out


def _end(known: dict, n, at) -> str | None:
    """Which end of a straight element the face is: the one it looks away
    from; None for one of its sides."""
    a, b = np.array(known["start"][:2]), np.array(known["end"][:2])
    way = (b - a) / (np.linalg.norm(b - a) or 1.0)
    along = float(n[:2] @ way)
    if abs(along) < 0.7:
        return None
    return "end" if along > 0 else "start"


def _stretch(i: str, known: dict, end: str, d: float) -> BimCommand:
    a, b = np.array(known["start"][:2]), np.array(known["end"][:2])
    way = (b - a) / np.linalg.norm(b - a)
    to = b + way * d if end == "end" else a - way * d
    return BimCommand(lambda link, _scene: link.run(
        "element_move_end", id=number(i), end=end,
        point=to.round(5).tolist()))


def _edge_out(outline, n, at, d: float, beyond: float = 0.0) -> list | None:
    """The outline with the edge that makes the face at ``at`` moved out by
    ``d``, its neighbours drawn out or in to meet it."""
    points = np.array(outline, dtype=float)
    size = len(points)
    n = n[:2] / np.linalg.norm(n[:2])
    best, edge = None, None
    for k in range(size):
        a, b = points[k], points[(k + 1) % size]
        way = (b - a) / (np.linalg.norm(b - a) or 1.0)
        if abs(way @ n) > 0.02:
            continue
        off = abs(float((at[:2] - a) @ n) - beyond)
        along = float((at[:2] - a) @ way)
        off += max(0.0, -along, along - float(np.linalg.norm(b - a)))
        if best is None or off < best:
            best, edge = off, k
    if edge is None:
        return None
    out = points.copy()
    for k, other in ((edge, (edge - 1) % size),
                     ((edge + 1) % size, (edge + 2) % size)):
        way = points[k] - points[other]
        reach = float(way @ n)
        # A neighbour along the same line has nothing to be drawn along.
        out[k] = points[k] + (way * (d / reach) if abs(reach) > 1e-6
                              else n * d)
    return out.round(5).tolist()

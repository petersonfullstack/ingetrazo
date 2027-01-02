# SPDX-License-Identifier: GPL-3.0-or-later
"""The drawings of the project on a sheet (:class:`core.composition
.DesenhoItem`) on the canvas and on paper: how they are painted, the points a
dimension holds to and the words of the bars, taken by the mouse."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF

from core import calc_sheets, drafting
from views import draft_paint
from views.drawing_paint import Drawing

_drawn: dict = {}
_points: dict = {}


def drawing_of(link, view: int) -> Drawing | None:
    """A view of the project as the engine draws it, once for each state of
    it; None when it is gone or the engine is not up."""
    if link is None or not link.awake:
        return None
    now = id(link), link.project["revision"]
    kept = _drawn.get(view)
    if kept is None or kept[0] != now:
        try:
            made = Drawing(link.ask("drawing", view=view))
        except Exception:                 # noqa: BLE001 — refused: it is gone
            made = None
        _drawn[view] = kept = now, made
    return kept[1]


def scale_of(item) -> float:
    return float(item.scale.partition(":")[2].split()[0] or 100) \
        if ":" in item.scale else 100.0


def paint(painter, item, comp, link=None) -> None:
    """A drawing of the structure, a view of the project or a table."""
    painter.save()
    draft_paint.paint(painter, calc_sheets.strokes(comp, item))
    if item.role == "view":
        d = drawing_of(link, item.key[1])
        if d is not None and d.box is not None:
            metre = 1000.0 / scale_of(item)
            x, y = item.inset
            d.paint(painter, metre, QPointF(
                x - d.box[0] * metre, y + d.box[3] * metre), 1.0)
    painter.restore()


def marks_of(item, link) -> list:
    """A view of the project as strokes of :mod:`core.drafting`, from the
    corner of its item: for the files of a CAD."""
    d = drawing_of(link, item.key[1])
    if d is None or d.box is None:
        return []
    metre, out = 1000.0 / scale_of(item), drafting.Draft()

    def at(p) -> tuple:
        return (item.inset[0] + (p[0] - d.box[0]) * metre,
                item.inset[1] + (d.box[3] - p[1]) * metre)
    for run in d.runs:
        if run[0] == "fills":
            for ring, color in zip(run[1], run[3]):
                out.path([at(p) for p in ring.tolist()], "", 0, True,
                         color.name())
    for run in d.runs:
        if run[0] == "lines":
            _kind, lines, _of, width, color, dashes = run
            for a, b in lines.tolist():
                out.path([at(a), at(b)], color.name(), width, dash="dash"
                         if dashes else "")
        elif run[0] == "text":
            t = run[1]
            x, y = at(t["at"])
            down = t["size"] / 2 if t["anchor"] == "middle" else 0.0
            out.text(x, y + down, t["text"], t["size"], "#%02x%02x%02x" %
                     tuple(t["color"][:3] if t["color"] else (30, 90, 170)),
                     {"left": "left", "right": "right"}.get(
                         t["anchor"], "center"), angle=-np.degrees(
                             t["angle"]))
    return out.marks


def points(item, link=None) -> np.ndarray:
    """The ends and the corners of what it draws, on the sheet, mm, always in
    the same order."""
    d = drawing_of(link, item.key[1]) if item.role == "view" else None
    if item.role not in ("drawing", "view"):
        return np.zeros((0, 2))
    key = (id(d), item.scale) if d is not None else (id(item.marks), len(
        item.marks))
    kept = _points.get(id(item))
    if kept is None or kept[0] != key:
        kept = _points[id(item)] = key, _ends(item, d)
    at = item.inset or (0, calc_sheets.OVER)
    return kept[1] + (item.x_mm + at[0], item.y_mm + at[1])


def _ends(item, d) -> np.ndarray:
    out = [np.zeros((0, 2))]
    if d is not None:
        if d.box is None:
            return out[0]
        metre = 1000.0 / scale_of(item)
        for run in d.runs:
            if run[0] == "lines":
                p = run[1].reshape(-1, 2)
                out.append(np.column_stack([(p[:, 0] - d.box[0]) * metre,
                                            (d.box[3] - p[:, 1]) * metre]))
    for m in item.marks:
        # Of the pieces and their bars: not the dimensions, nor the arrows
        # and the marks of the heights, that are as large on any scale.
        if m[0] in ("line", "cut") and len(m[1]) and m[2] not in (
                drafting.DIM, drafting.THIN) and not (
                    m[0] == "line" and m[2] == drafting.INK and m[3] < .25):
            out.append(np.asarray(m[1], float).reshape(-1, 2))
        elif m[0] == "circle":
            out.append(np.array([[m[1], m[2]]], float))
    return np.vstack(out)


def nearest(items, x: float, y: float, reach: float, link=None) -> tuple | None:
    """The point of a drawing nearest to a place of the sheet: ``(x, y, [its
    place among them, how many they are, 0], item)``."""
    best, found = reach, None
    for item in items:
        if item.hidden or not (item.x_mm - reach <= x <= item.x_mm + item.w_mm
                               + reach and item.y_mm - reach <= y
                               <= item.y_mm + item.h_mm + reach):
            continue
        p = points(item, link)
        if not len(p):
            continue
        far = np.hypot(p[:, 0] - x, p[:, 1] - y)
        i = int(far.argmin())
        if far[i] < best:
            best = float(far[i])
            found = (float(p[i, 0]), float(p[i, 1]), [i, len(p), 0], item)
    return found


def held(item, at, was: tuple, link=None) -> tuple | None:
    """Where the point ``at`` of a drawing (:func:`nearest`) is now; drawn
    anew with others, the nearest to where it was."""
    p = points(item, link)
    i, n = int(at[0]), int(at[1])
    if n == len(p):
        return tuple(map(float, p[i]))
    if not len(p):
        return None
    far = np.hypot(p[:, 0] - was[0], p[:, 1] - was[1])
    i = int(far.argmin())
    if far[i] > 3.0:
        return None
    at[0], at[1] = i, len(p)
    return tuple(map(float, p[i]))


def word_at(item, x: float, y: float) -> str | None:
    """The name of the words of a bar under a place of the item, mm from its
    corner."""
    dx, dy = item.inset or (0, calc_sheets.OVER)
    for name, m in reversed(calc_sheets.words_of(item)):
        by = (item.own.get("moved") or {}).get(name) or (0, 0)
        x0, y0, x1, y1 = drafting.bounds([m])
        if x0 - .6 <= x - dx - by[0] <= x1 + .6 \
                and y0 - .6 <= y - dy - by[1] <= y1 + .6:
            return name
    return None

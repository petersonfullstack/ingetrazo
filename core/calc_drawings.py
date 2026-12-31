# SPDX-License-Identifier: GPL-3.0-or-later
"""The drawings of the structure for whoever builds it: each line of beams,
stack of columns, floor, foundation, concrete wall and stair with the bars the
model has in it, and the plans of the formwork and of the foundation with its
loads. Bars alike — steel, size and shape — have one number (N) in a piece.
Strokes are those of :mod:`core.drafting`; core/calc_sheets.py lays them on
sheets. Metres in, millimetres of paper out."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPoint, Point, Polygon
from shapely.ops import unary_union

from core import calc_footings
from core.drafting import (BAR, BEYOND, DIM, FACE, HOOP, INK, THIN, Draft,
                           num, text_width)
from core.i18n import tr
from core.units import localized

#: The scales a drawing may have.
SCALES = (10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 500)
#: How many lengths a set of bars has before it is said to vary.
MANY = 4


@dataclass
class Drawing:
    """A drawing ready to be laid on a sheet."""

    #: The group of :mod:`core.calc_design` it is of, and which part.
    key: tuple
    title: str
    scale: str
    marks: list
    w: float
    h: float
    #: ``{n, steel, d, count, cut, total}``: d in mm, cut and total in cm;
    #: ``cut`` is None when it varies.
    steel: list = field(default_factory=list)
    #: ``(name of the piece, class of the concrete, m³, m² of formwork)``.
    amounts: list = field(default_factory=list)
    pieces: tuple = ()


# ---- bars alike ----------------------------------------------------------------------------------------

def _corners(bar) -> np.ndarray:
    """A bar without the points in the middle of its straight parts."""
    p = np.asarray(bar.points, float)
    keep = [p[0]]
    for a, b in zip(p[1:], p[2:]):
        u, v = a - keep[-1], b - a
        if np.linalg.norm(np.cross(u, v)) > 1e-4 * max(
                np.linalg.norm(u) * np.linalg.norm(v), 1e-9):
            keep.append(a)
    if len(p) > 1:
        keep.append(p[-1])
    return np.array(keep)


def _shape(bar) -> tuple:
    """The lengths of its parts, cm, whichever end it is read from."""
    p = _corners(bar)
    if bar.closed:
        p = np.vstack([p, p[:1]])
    parts = tuple(round(float(v) * 100) for v in np.linalg.norm(np.diff(
        p, axis=0), axis=1))
    return tuple(sorted(parts)) if bar.closed else min(parts, parts[::-1])


class Marks:
    """The numbers of the bars of a piece."""

    def __init__(self) -> None:
        self.rows: list = []
        self._known: dict = {}
        self._shapes: dict = {}

    def of(self, s, bars=None) -> dict:
        """The numbers of the bars of a set: ``{n: bars}``."""
        bars = list(s.bars if bars is None else bars)
        shapes = [self._like(s, b, _shape(b)) for b in bars]
        varies = len(set(shapes)) > MANY
        out: dict = {}
        for b, shape in zip(bars, shapes):
            key = (s.grade, round(s.diameter * 1000, 1), b.closed,
                   ("varies", s.id, len(shape)) if varies else shape)
            n = self._known.get(key)
            if n is None:
                n = self._known[key] = len(self.rows) + 1
                self.rows.append({
                    "n": n, "steel": s.grade, "d": key[1], "count": 0,
                    "cut": None if varies else round(b.length * 100),
                    "total": 0})
            row = self.rows[n - 1]
            row["count"] += 1
            row["total"] += round(b.length * 100)
            out.setdefault(n, []).append(b)
        return out

    def _like(self, s, bar, shape: tuple) -> tuple:
        """The shape there is already that is within a centimetre of it."""
        seen = self._shapes.setdefault((s.grade, round(s.diameter, 4),
                                        bar.closed, len(shape)), [])
        for o in seen:
            if max(abs(a - b) for a, b in zip(o, shape)) <= 1:
                return o
        seen.append(shape)
        return shape

    def words(self, n: int, count: int | None = None, apart: float = 0.0,
              cut: bool = False) -> str:
        """``12 N3 ø10 c/15 C=498``."""
        r = self.rows[n - 1]
        text = f"{'' if count is None else f'{count} '}N{n} ø{num(r['d'])}"
        if apart:
            text += f" c/{num(apart * 100)}"
        if cut:
            text += "  C=" + (tr("varies") if r["cut"] is None
                              else str(r["cut"]))
        return text


def _apart(places) -> float:
    """The distance between equal bars; 0 for one alone."""
    at = np.unique(np.round(np.sort(places), 3))
    return round(float(np.median(np.diff(at))) / .005) * .005 \
        if len(at) > 1 else 0.0


def fitted(long: float, high: float, room: tuple, scales) -> int | None:
    """The first of the scales at which so many metres fit in the room."""
    return next((s for s in scales if long * 1000 / s <= room[0]
                 and high * 1000 / s <= room[1]), None)


def _drawing(key, title, scale, d: Draft, marks: Marks | None = None,
             amounts=(), pieces=()) -> Drawing:
    strokes, w, h = d.trimmed()
    return Drawing(tuple(key), title, scale, strokes, w, h,
                   marks.rows if marks else [], list(amounts), tuple(pieces))


def _heading(d: Draft, x, y, words, scale) -> None:
    """The name of a figure within a drawing."""
    d.text(x, y, words, 2.4, INK, bold=True)
    d.text(x, y + 3.2, scale, 1.8, THIN)


def _bent_dims(d: Draft, at, points, width=.5, color=BAR) -> None:
    """A bar by itself with the length of its bends."""
    d.path(at, color, width)
    middle = np.mean(at, 0)
    lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
    k = int(lengths.argmax())
    for i, (a, b, v) in enumerate(zip(at, at[1:], lengths)):
        if i == k or v < .02:
            continue
        x, y = (np.array(a) + b) / 2
        side = -1 if x < middle[0] else 1
        d.text(x + side * 1.0, y + .8, num(v * 100, 0), 1.7, THIN,
               "right" if side < 0 else "left")


def _ring(d: Draft, x, y, points, scale, words) -> tuple:
    """A stirrup by itself, open at its hooks; how big it is."""
    p = np.asarray(points, float)
    p = (p - p.min(0)) * scale
    p[:, 1] = p[:, 1].max() - p[:, 1]
    w, h = p.max(0)
    d.path(p + (x, y), HOOP, .45, True)
    k = max(.06 * scale * .7, 2.0)
    d.line(x, y + 1, x + k, y + 1 + k, HOOP, .45)
    d.line(x + 1, y, x + 1 + k, y + k, HOOP, .45)
    d.text(x + w / 2, y - 1, num(w / scale * 100), 1.8, DIM, "center")
    d.text(x - 1, y + h / 2, num(h / scale * 100), 1.8, DIM, "center",
           angle=-90)
    d.text(x + w / 2, y + h + 3.6, words, 2.0, HOOP, "center")
    return max(w, text_width(words, 2.0)), h + 4


def _spread(at: list, gap: float) -> list:
    """Places for words side by side, as near as may be to ``at``."""
    order = sorted(range(len(at)), key=lambda i: at[i])
    out = [0.0] * len(at)
    last = -1e9
    for i in order:
        last = out[i] = max(at[i], last + gap)
    if out and order:
        back = (max(out) - max(at)) / 2
        out = [v - back for v in out]
    return out


def _lane(lanes: list, a: float, b: float, gap: float = 5.0) -> int:
    """The first line where nothing is from ``a`` to ``b``."""
    for k, taken in enumerate(lanes):
        if all(b + gap <= u or a >= v + gap for u, v in taken):
            taken.append((a, b))
            return k
    lanes.append([(a, b)])
    return len(lanes) - 1


# ---- in three dimensions ----------------------------------------------------------------------------

def cage(sets, boxes, size: float, clip=(), turn=-38.0, lean=24.0) -> Draft:
    """The bars of some pieces in their concrete, seen from a corner, as big
    as ``size`` mm. ``boxes`` are ``(x0, y0, z0, x1, y1, z1)``; ``clip``
    ``(axis, from, to)`` keeps what is between."""
    a, e = math.radians(turn), math.radians(lean)
    look = np.array([[math.cos(a), math.sin(a), 0], [
        math.sin(e) * math.sin(a), -math.sin(e) * math.cos(a),
        -math.cos(e)]])
    corners = [np.array([[x, y, z] for x in (b[0], b[3]) for y in (
        b[1], b[4]) for z in (b[2], b[5])]) for b in boxes]
    flat = np.vstack(corners) @ look.T
    low, wide = flat.min(0), np.ptp(flat, axis=0)
    scale = size / max(wide.max(), 1e-6)

    def seen(p):
        return (np.asarray(p, float) @ look.T - low) * scale
    d = Draft()
    for c in corners:
        q = seen(c)
        for face in ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6),
                     (0, 2, 6, 4), (1, 3, 7, 5)):
            d.path([q[i] for i in face], "#8d969e", .12, True)

    def kept(p, q):
        for axis, u, v in clip:
            way = q[axis] - p[axis]
            if abs(way) < 1e-9:
                if not u <= p[axis] <= v:
                    return None
                continue
            t = sorted(((u - p[axis]) / way, (v - p[axis]) / way))
            t0, t1 = max(t[0], 0.0), min(t[1], 1.0)
            if t0 >= t1:
                return None
            p, q = p + (q - p) * t0, p + (q - p) * t1
        return p, q
    for s in sorted(sets, key=lambda s: not s.bars[0].closed):
        for b in s.bars:
            p = np.vstack([b.points, b.points[:1]]) if b.closed else b.points
            for u, v in zip(p, p[1:]):
                got = kept(np.asarray(u, float), np.asarray(v, float))
                if got is not None:
                    d.path(seen(got), HOOP if _tied(s) else BAR, max(
                        .2, min(s.diameter * scale, .6)))
    return d


def _tied(s) -> bool:
    """Whether a set is of stirrups or of ties."""
    layout = (s.set or {}).get("layout")
    kind = layout if isinstance(layout, str) else next(iter(layout or {}), "")
    use = str((s.set or {}).get("partition") or "")
    return s.bars[0].closed or kind in ("Stirrups", "Ties") or use in (
        "tie", "ring", "hoop", "pile_ring", "strap_hoop", "foot_hoop")


# ---- a line of beams -----------------------------------------------------------------------------------

def beam(whole, g, room=(560.0, 380.0), three: bool = True) -> list[Drawing]:
    """A line of beams: its elevation with its bars pulled out, its sections
    and its stirrups."""
    run = g.of
    marks, d = Marks(), Draft()
    low = min(s.ends[0] for s in run.stretches)
    high = max(s.ends[1] for s in run.stretches)
    low = min([low, *(h.low for h in run.holds)])
    high = max([high, *(h.high for h in run.holds)])
    scale = fitted(high - low, 0, (room[0] - 40, room[1]),
                   (50, 75, 100, 125)) or 150
    k = 1000.0 / scale
    tops, bottoms, rows = [], [], []

    def along(s, p):
        """Where points of a stretch are on the line."""
        a, b = s.member.along
        return s.start + s.way * ((p[:, 0] - s.member.at[0]) * a + (
            p[:, 1] - s.member.at[1]) * b)
    for s in run.stretches:
        m = s.member
        long = m.length / math.hypot(1.0, m.rise)
        z0, z1 = m.at[2], m.at[2] + m.rise * long
        tall = m.height * math.hypot(1.0, m.rise)
        x0, x1 = s.x(0.0), s.x(long)
        bottoms.append(((x0, z0), (x1, z1)))
        tops.append(((x0, z0 + tall), (x1, z1 + tall)))
        for row in whole.sets.get(m.id, ()):
            rows.append((s, row))
    # The stirrups first, then the bars below and those on top.
    def face(item) -> int:
        s, row = item
        z = float(np.mean([_level(b.points) for b in row.bars]))
        x = float(along(s, row.bars[0].points).mean())
        return 0 if _tied(row) else 1 if z < _between(bottoms, tops, x) else 2
    rows.sort(key=face)
    numbers = [(s, row, face((s, row)), marks.of(row)) for s, row in rows]
    highest = max(z for t in tops for _x, z in t)
    lowest = min(z for t in bottoms for _x, z in t)

    def X(x):
        return (x - low) * k

    def Y(z):
        return (highest - z) * k
    base = Y(lowest)
    # The concrete and what holds it.
    for (a, b), (c, e) in zip(tops, bottoms):
        d.path([(X(a[0]), Y(a[1])), (X(b[0]), Y(b[1])), (X(e[0]), Y(e[1])), (
            X(c[0]), Y(c[1]))], INK, .4, True, FACE)
    past = 9.0
    for h in run.holds:
        x0, x1 = X(h.low), X(h.high)
        if h.kind == "beam":
            y0, y1 = Y(_at(tops, h.x)), Y(_at(bottoms, h.x))
            ring = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            d.path(ring, INK, .35, True, "#ffffff")
            d.hatch(ring, INK, .9)
            d.text((x0 + x1) / 2, y1 + 3.4, h.name, 2.0, INK, "center", True)
            continue
        d.box(x0, -past, x1 - x0, base + 2 * past, "", 0, BEYOND)
        for x in (x0, x1):
            d.line(x, -past, x, base + past, INK, .35)
        d.broken((x0, -past), (x1, -past))
        d.broken((x0, base + past), (x1, base + past))
        d.text((x0 + x1) / 2, base + past - 2, h.name, 2.0, INK, "center",
               True)
    for a, b in (*tops, *bottoms):
        d.line(X(a[0]), Y(a[1]), X(b[0]), Y(b[1]), INK, .4)
    hoops, long_ = [], {1: [], 2: []}
    for s, row, side, found in numbers:
        for n, bars in found.items():
            if side == 0:
                xs = sorted(float(along(s, b.points).mean()) for b in bars)
                for b, x in zip(bars, (float(along(s, b.points).mean())
                                       for b in bars)):
                    d.line(X(x), Y(b.points[:, 2].max()), X(x), Y(
                        b.points[:, 2].min()), HOOP, .18)
                hoops += [(n, some) for some in _zones(xs)]
                continue
            alike: dict = {}
            for b in bars:
                p = _corners(b)
                q = np.column_stack([along(s, p), p[:, 2]])
                d.path([(X(x), Y(z)) for x, z in q], BAR, .28)
                alike.setdefault((round(float(q[:, 0].min()), 2), round(
                    float(q[:, 0].max()), 2)), []).append(q)
            long_[side] += [(n, len(v), v[0]) for v in alike.values()]
    # Those pulled out, over it and under it.
    _pulled(d, marks, long_[2], X, k, -past - 5.0, -1)
    dims = base + past + 5.0
    _chain(d, run, X, dims, base + past)
    y = dims + 8.0
    lanes: list = []
    for n, xs in sorted(hoops, key=lambda h: (h[1][0], h[0])):
        a, b = X(xs[0]), X(xs[-1])
        words = marks.words(n, len(xs), _apart(xs))
        wide = text_width(words, 1.9)
        mid = (a + b) / 2
        row = _lane(lanes, min(a, mid - wide / 2), max(b, mid + wide / 2), 2)
        at = y + row * 5.0
        if b - a > .5:
            d.dim((a, at), (b, at), words, None, HOOP)
        else:
            d.text(mid, at, words, 1.9, HOOP, "center")
    under = y + len(lanes) * 5.0 + 5.0
    under = _pulled(d, marks, long_[1], X, k, under, 1)
    # Its height and the level of its top.
    first = min(bottoms, key=lambda b: min(b[0][0], b[1][0]))
    x = min(first[0][0], first[1][0])
    d.dim((-7, Y(_at(tops, x))), (-7, Y(_at(bottoms, x))), num(
        (_at(tops, x) - _at(bottoms, x)) * 100), -1)
    d.line(X(high) + 3, 0, X(high) + 9, 0, INK, .2)
    d.level(X(high) + 6, 0, _height(highest))
    cuts = _cuts(run, numbers, along, tops, bottoms)
    size = 20 if max(c["h"] for c in cuts) > .80 else 10
    y = under + 14.0
    x = 0.0
    tall = 0.0
    for name, c in zip("ABCDEFGH", cuts):
        for at in (Y(_at(tops, c["x"])) - 3.6,
                   Y(_at(bottoms, c["x"])) + 3.6):
            d.line(X(c["x"]), at - 1.6, X(c["x"]), at + 1.6, INK, .5)
            d.text(X(c["x"]) + .9, at + .9, name, 2.2, INK, bold=True)
        _heading(d, x, y, tr("Section") + f" {name}-{name}", f"1:{size}")
        wide, deep = _section(d, marks, x + 9, y + 9, c, 1000.0 / size)
        x += wide + 20
        tall = max(tall, deep + 9)
    for n in sorted({n for n, _xs in hoops}):
        s, b = next((s, f[n][0]) for s, _r, _q, f in numbers if n in f)
        p = s.member.local(b.points)[:, 1:]
        if not b.closed:
            continue
        _heading(d, x, y, tr("Stirrup") + f" N{n}", f"1:{size}")
        wide, deep = _ring(d, x + 5, y + 9, p, 1000.0 / size, marks.words(
            n, marks.rows[n - 1]["count"], cut=True))
        x += wide + 14
        tall = max(tall, deep + 9)
    if three and run.holds:
        d3 = _joint(whole, run, [r for _s, r in rows])
        if d3 is not None and x + 75 < max(X(high) + 20, room[0]):
            _heading(d, x, y, d3[1], tr("not to scale"))
            d.add(d3[0], x + 4, y + 7)
    names = sorted({(round(s.member.width * 100), round(s.member.height
                                                        * 100))
                    for s in run.stretches})
    title = f"{tr('Beam')} {g.name} ({', '.join(f'{num(b)}x{num(h)}' for b, h in names)})"
    return [_drawing((g.kind, g.name, g.storey, 0), title,
                     f"1:{scale} / 1:{size}", d, marks, [bulk_row(whole, g)],
                     g.pieces)]


def _level(points) -> float:
    """The height of the longest part of a bar."""
    k = int(np.linalg.norm(np.diff(points, axis=0), axis=1).argmax())
    return float(points[k, 2] + points[k + 1, 2]) / 2


def _between(bottoms, tops, x: float) -> float:
    return (_at(bottoms, x) + _at(tops, x)) / 2


def _at(lines, x: float) -> float:
    """The height of the line over ``x``; that of the nearest past them."""
    best = min(lines, key=lambda t: max(min(t[0][0], t[1][0]) - x, x - max(
        t[0][0], t[1][0]), 0.0))
    (x0, z0), (x1, z1) = best
    t = (x - x0) / (x1 - x0) if abs(x1 - x0) > 1e-9 else 0.0
    return z0 + (z1 - z0) * min(max(t, 0.0), 1.0)


def _height(z: float) -> str:
    return ("+" if z > 1e-4 else "−" if z < -1e-4 else "±") + localized(
        f"{abs(z):.2f}")


def _zones(xs) -> list:
    """Places in a row, split where the distance between them changes."""
    out, last = [[xs[0]]], None
    for a, b in zip(xs, xs[1:]):
        gap = b - a
        if gap < 1e-3:
            out[-1].append(b)
            continue
        if last is not None and abs(gap - last) > .02:
            out.append([b])
            last = None
            continue
        out[-1].append(b)
        last = gap
    return out


def _pulled(d: Draft, marks: Marks, some, X, k, y: float, way: int) -> float:
    """Bars drawn out of a beam, each group on a line of its own when they
    would run over one another; ``way`` -1 goes up. Where it ends."""
    lanes: list = []
    kept = []
    some = sorted(some, key=lambda b: (-np.ptp(b[2][:, 0]),
                                       b[2][:, 0].min()))
    laps = _laps([q for _n, _c, q in some])
    for i, (n, count, q) in enumerate(some):
        a, b = X(q[:, 0].min()), X(q[:, 0].max())
        words = marks.words(n, count, cut=True)
        mid, wide = (a + b) / 2, text_width(words, 2.1, True)
        lap = tr("lap {cm}", cm=num(laps[i] * 100, 0)) if i in laps else ""
        kept.append((_lane(lanes, min(a - 4, mid - wide / 2), max(
            b + 4 + (text_width(lap, 1.7) if lap else 0.0), mid + wide / 2)),
            lap, words, q, a, b))
    tall = [0.0] * len(lanes)
    for lane, _n, _w, q, _a, _b in kept:
        tall[lane] = max(tall[lane], float(np.ptp(q[:, 1])) * k)
    at, row = y, []
    for t in tall:
        at += way * (4.0 + (t if way < 0 else 0.0))
        row.append(at)
        at += way * (4.0 + (0.0 if way < 0 else t))
    for lane, lap, words, q, a, b in kept:
        # The long part of it lies on its line, the bends towards the beam.
        main = float(q[int(np.abs(np.diff(q[:, 0])).argmax()), 1])
        base = row[lane]
        flat = [(X(x), base + (main - z) * k) for x, z in q]
        _bent_dims(d, flat, q)
        d.text((a + b) / 2, base - .9, words, 2.1, BAR, "center", True)
        d.text((a + b) / 2, base + 2.9, num(np.ptp(q[:, 0]) * 100, 0), 1.7,
               THIN, "center")
        if lap:                           # by its end, over the next one
            d.text(b + 1.2, base + .6, lap, 1.7, DIM)
    return at


def _laps(some) -> dict:
    """How much each bar goes over the one that follows it in line, m."""
    rows = [(q[:, 0].min(), q[:, 0].max(), float(q[int(np.abs(np.diff(
        q[:, 0])).argmax()), 1])) for q in some]
    out: dict = {}
    for i, (a0, a1, z) in enumerate(rows):
        for b0, b1, w in rows:
            if .15 < a1 - b0 < 1.6 and b1 > a1 + .5 and a0 < b0 - .5 \
                    and abs(z - w) < .03:
                out[i] = max(out.get(i, 0.0), float(a1 - b0))
    return out


def _chain(d: Draft, run, X, y: float, start: float) -> None:
    """The widths of what holds a line and what is between them."""
    cuts = sorted({round(v, 3) for h in run.holds if h.kind != "beam"
                   for v in (h.low, h.high)} | {
                       round(v, 3) for s in run.stretches for v in (
                           min(s.ends), max(s.ends))})
    kept = [cuts[0]]
    for v in cuts[1:]:
        if v - kept[-1] > .02:
            kept.append(v)
    inside = [(h.low - 1e-3, h.high + 1e-3) for h in run.holds]
    kept = [v for v in kept if not any(a + .01 < v < b - .01
                                       for a, b in inside)]
    for a, b in zip(kept, kept[1:]):
        d.dim((X(a), y), (X(b), y), num((b - a) * 100), start)
        if b - a > .8:
            j = int(np.abs(run.x - (a + b) / 2).argmin())
            d.text((X(a) + X(b)) / 2, y + 3.0,
                   f"{num(run.width[j] * 100)}x{num(run.height[j] * 100)}",
                   1.8, DIM, "center")


def _cuts(run, numbers, along, tops, bottoms) -> list[dict]:
    """Where a line is cut: at the middle of its spans and beside what holds
    it, once for each that is not like another."""
    places = [s.middle for s in run.spans] + [
        v for h in run.holds for v in (h.low - .10, h.high + .10)]
    out, seen = [], set()
    for x in places:
        s = next((s for s in run.stretches if s.ends[0] + .02 < x
                  < s.ends[1] - .02), None)
        if s is None:
            continue
        m = s.member
        base = _at(bottoms, x)
        bars, rings = [], []
        for own, row, side, found in numbers:
            for n, some in found.items():
                for b in some:
                    v = own.member.local(b.points)[:, 1] * own.way
                    u = along(own, b.points)
                    if side == 0:
                        if own is s and abs(float(u.mean()) - x) < .30 and \
                                b.closed:
                            rings.append((abs(float(u.mean()) - x), n,
                                          np.column_stack([
                                              v, b.points[:, 2] - base])))
                        continue
                    for i in range(len(u) - 1):
                        if min(u[i], u[i + 1]) < x < max(u[i], u[i + 1]):
                            t = (x - u[i]) / (u[i + 1] - u[i])
                            z = b.points[i, 2] + t * (
                                b.points[i + 1, 2] - b.points[i, 2]) - base
                            bars.append((v[i] + t * (v[i + 1] - v[i]), z, n,
                                         row.diameter))
        near = min((r[0] for r in rings), default=None)
        rings = {n: p for far, n, p in rings if far <= near + .01} \
            if rings else {}
        key = (round(m.width, 3), round(m.height, 3), tuple(sorted(Counter(
            (n, round(z, 2)) for _v, z, n, _d in bars).items())))
        if key in seen or not bars:
            continue
        seen.add(key)
        out.append({"x": x, "b": m.width, "h": _at(tops, x) - base,
                    "bars": bars, "rings": rings})
        if len(out) == 6:
            break
    return out or [{"x": run.spans[0].middle if run.spans else run.x[0],
                    "b": float(run.width[0]), "h": float(run.height[0]),
                    "bars": [], "rings": {}}]


def _section(d: Draft, marks: Marks, x, y, c: dict, k: float) -> tuple:
    """A cut with its bars called by their numbers; how big it is."""
    w, h = c["b"] * k, c["h"] * k
    d.cut([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])

    def at(v, z):
        return x + w / 2 + v * k, y + h - z * k
    for p in c["rings"].values():
        d.path([at(v, z) for v, z in p], HOOP, .4, True)
    for some in c.get("ties", {}).values():
        for p in some:
            d.path([at(v, z) for v, z in p], HOOP, .4)
    groups: dict = {}
    for v, z, n, size in c["bars"]:
        px, py = at(v, z)
        d.circle(px, py, max(.5, size * k / 2), BAR, .1, BAR)
        groups.setdefault((n, round(z, 2)), []).append((px, py))
    calls = [(max(p for p in some), marks.words(n, len(some)), BAR)
             for (n, _z), some in groups.items()]
    for n, p in c["rings"].items():
        rx = max(at(v, z)[0] for v, z in p)
        calls.append(((rx, y + h / 2), marks.words(n), HOOP))
    for n, some in c.get("ties", {}).items():
        p = max(some, key=lambda p: p[:, 0].max())
        calls.append((at(*p[int(p[:, 0].argmax())]), marks.words(n), HOOP))
    spots = _spread([p[1] for p, _w, _c in calls], 4.6)
    tx = x + w + 7
    for (p, words, color), ty in zip(calls, spots):
        d.leader(*p, tx, ty, words, color, 1.9)
    d.dim((x, y + h + 6), (x + w, y + h + 6), num(c["b"] * 100), y + h + 1)
    d.dim((x - 5, y), (x - 5, y + h), num(c["h"] * 100), x - 1)
    wide = max((text_width(w_, 1.9) for _p, w_, _c in calls), default=0.0)
    return w + 9 + wide, h + 10


def _joint(whole, run, rows) -> tuple | None:
    """The joint at the middle support in three dimensions."""
    holds = [h for h in run.holds if h.kind == "column"
             and h.piece in whole.members.all]
    if not holds:
        return None
    h = holds[len(holds) // 2]
    c = whole.members.all[h.piece]
    s = min(run.stretches, key=lambda s: max(s.ends[0] - h.x, h.x
                                             - s.ends[1], 0.0))
    m = s.member
    way = np.array(m.along) * s.way
    axis = int(abs(way[1]) > abs(way[0]))
    if min(abs(way)) > .02 or m.rise:     # only square to the axes
        return None
    top = float(m.at[2]) + m.height
    mid = np.array(m.at[:2]) + way * (h.x - s.start)
    half = .75
    low, high = mid.copy(), mid.copy()
    low[axis] -= half
    high[axis] += half
    low[1 - axis] -= m.width / 2
    high[1 - axis] += m.width / 2
    plan = c.plan()
    boxes = [(*low, top - m.height, *high, top),
             (*plan.min(0), top - m.height - .25, *plan.max(0), top + .30)]
    near = [n for n in whole.members.all if whole.members.all[n].kind
            == "column" and np.hypot(*(np.array(
                whole.members.all[n].at) - c.at)) < .05]
    sets = [*rows, *(r for n in near for r in whole.sets.get(n, ()))]
    clip = [(axis, low[axis], high[axis]), (2, top - m.height - .25,
                                            top + .30)]
    return cage(sets, boxes, 62.0, clip), tr("Joint of {name} in 3D",
                                             name=h.name)


# ---- columns ----------------------------------------------------------------------------------------------

def column(whole, groups, room=(560.0, 380.0), three: bool = True
           ) -> list[Drawing]:
    """A stack of columns, or some that are alike: its elevation by lifts,
    the bars pulled out, a section for each arrangement."""
    g = groups[0]
    lifts = g.of
    out = []
    scale = next((s for s in (25, 50, 75) if max(
        k.member.height for k in lifts) * 1000 / s <= room[1] - 30), 100)
    k = 1000.0 / scale
    parts, tall = [[]], 0.0
    for lift in lifts:                    # as many as fit one over another
        high = lift.member.height * k
        if parts[-1] and tall + high > room[1] - 30:
            parts.append([])
            tall = 0.0
        parts[-1].append(lift)
        tall += high
    names = " = ".join(o.name for o in groups)
    marks = Marks()
    for p, some in enumerate(parts):
        before = [dict(r) for r in marks.rows]
        d = Draft()
        _stack(d, whole, some, marks, k, three)
        rows = []
        for r in marks.rows:              # what this part adds
            old = next((b for b in before if b["n"] == r["n"]), None)
            new = {**r, "count": r["count"] - (old["count"] if old else 0),
                   "total": r["total"] - (old["total"] if old else 0)}
            if new["count"]:
                rows.append({**new, "count": new["count"] * len(groups),
                             "total": new["total"] * len(groups)})
        sizes = sorted({tuple(round(v * 100, 1) for v in lift.size)
                        for lift in some})
        text = ", ".join(f"ø{num(a)}" if some[0].member.round
                         else f"{num(a)}x{num(b)}" for a, b in sizes)
        title = f"{tr('Structural column')} {names} ({text})" + (f" · {p + 1}/{len(parts)}"
                                       if len(parts) > 1 else "")
        amounts = [(names, some[0].concrete.grade, *(
            len(groups) * sum(v) for v in zip(*map(lift_bulk, some))))]
        got = _drawing((g.kind, g.name, "", p), title, f"1:{scale} / 1:10",
                       d, None, amounts, tuple(n for o in groups
                                               for n in o.pieces))
        got.steel = rows
        out.append(got)
    return out


def _stack(d: Draft, whole, lifts, marks: Marks, k: float, three) -> None:
    top = lifts[-1].member.z[1]
    wide = max(lift.size[0] for lift in lifts) * k

    def Y(z):
        return (top - z) * k
    sections, seen = [], {}
    pulled = []
    x_hoop = wide / 2 + 7
    for j, lift in enumerate(lifts):
        m = lift.member
        w = lift.size[0] * k
        d.box(-w / 2, Y(m.z[1]), w, m.height * k, INK, .4, FACE)
        storey = whole.storeys.get(lift.storey, "")
        d.line(-wide / 2 - 44, Y(m.z[1]), -w / 2 - 1, Y(m.z[1]), THIN, .13,
               "axis")
        d.level(-wide / 2 - 40, Y(m.z[1]), _height(m.z[1]), storey)
        if j == 0:
            d.line(-wide / 2 - 44, Y(m.z[0]), -w / 2 - 1, Y(m.z[0]), THIN,
                   .13, "axis")
            d.level(-wide / 2 - 40, Y(m.z[0]), _height(m.z[0]))
        rows = sorted(whole.sets.get(lift.piece, ()), key=lambda s: (
            not s.bars[0].closed, not _tied(s)))
        here: list = []
        lane = 0
        for s in rows:
            for n, bars in marks.of(s).items():
                if _tied(s):
                    zs = sorted(float(b.points[:, 2].mean()) for b in bars)
                    for b in bars:
                        p = m.local(b.points)[:, 0] * k
                        y = Y(float(b.points[:, 2].mean()))
                        d.line(p.min(), y, p.max(), y, HOOP, .18)
                    for some in _zones(sorted(set(np.round(zs, 3)))):
                        many = sum(some[0] - 1e-3 <= z <= some[-1] + 1e-3
                                   for z in zs)
                        a = x_hoop + lane * 5.5
                        d.dim((a, Y(some[-1])), (a, Y(some[0])), marks.words(
                            n, many, _apart(some)), None, HOOP, 1.8)
                    lane += 1
                else:
                    for b in bars:
                        p = m.local(b.points)
                        d.path([(x * k, Y(z + m.z[0])) for x, _y, z in p],
                               BAR, .3)
                    pulled.append((n, bars, m))
                here.append((n, s, bars))
        key = (tuple(round(v, 3) for v in lift.size), tuple(
            (n, len(b)) for n, _s, b in here if not _tied(_s)))
        sections.append((lift, here))
        seen.setdefault(key, []).append(len(sections) - 1)
    x = x_hoop + 5.5 * 4 + 4
    for lift in lifts:
        m = lift.member
        d.dim((x, Y(m.z[1])), (x, Y(m.z[0])), num(m.height * 100), x - 3)
    x += 8
    lanes: list = []
    ends = []
    for n, bars, m in pulled:
        by: dict = {}
        for b in bars:
            by.setdefault((round(float(b.points[:, 2].min()), 2), round(
                float(b.points[:, 2].max()), 2)), []).append(b)
        for (z0, z1), some in by.items():
            row = _lane(lanes, Y(z1), Y(z0), -.01)
            at = x + row * 9
            p = _corners(some[0])
            q = m.local(p)
            flat = [(at + (u - q[:, 0].mean()) * k if np.ptp(
                q[:, 0]) > .02 and len(q) > 2 else at, Y(z)) for u, z in zip(
                    q[:, 0], p[:, 2])]
            d.path(flat, BAR, .55)
            d.text(at - 1.0, (Y(z0) + Y(z1)) / 2, marks.words(
                n, len(some), cut=True), 2.1, BAR, "center", True, -90)
            ends.append((z0, z1, at))
    ends.sort()
    x += len(lanes) * 9 + 1
    for lift in lifts[1:]:                # the laps over each floor
        z = lift.member.z[0]
        up = [e for e in ends if e[0] < z - .3 and z + .1 < e[1]
              < z + lift.member.height * .7]
        if up:
            most = max(e[1] for e in up)
            d.dim((x, Y(most)), (x, Y(z)), tr("lap {cm}", cm=num(
                (most - z) * 100, 0)), x - 4, height=1.7)
    x += 14
    y, size = 6.0, 10 if max(max(v.size) for v in lifts) <= .8 else 20
    scale = 1000.0 / size
    limit = max(Y(lifts[0].member.z[0]), 120.0)
    right = x
    for idx in reversed(seen.values()):   # as they stand in the elevation
        lift, here = sections[idx[0]]
        m = lift.member
        names = [whole.storeys.get(sections[i][0].storey, "") or _height(
            sections[i][0].member.z[1]) for i in idx]
        c = _column_cut(m, here)
        need = c["h"] * scale + 22
        if y + need > limit and y > 6.0:
            x, y = right + 8, 6.0
        _heading(d, x, y, ", ".join(names[:3]) + ("…" if len(names) > 3
                                                  else ""), f"1:{size}")
        got = _section(d, marks, x + 9, y + 9, c, scale)
        right = max(right, x + 9 + got[0])
        y += got[1] + 14
    known = set()
    for lift, here in sections:
        for n, s, bars in here:
            if n in known or not _tied(s):
                continue
            known.add(n)
            p = lift.member.local(bars[0].points)[:, :2]
            wide_, high_ = (np.ptp(p, axis=0) * scale)
            if y + high_ + 16 > limit and y > 6.0:
                x, y = right + 8, 6.0
            words = marks.words(n, marks.rows[n - 1]["count"], cut=True)
            _heading(d, x, y, (tr("Stirrup") if bars[0].closed else tr(
                "Tie")) + f" N{n}", f"1:{size}")
            if bars[0].closed:
                got = _ring(d, x + 5, y + 9, p, scale, words)
            else:
                q = (p - p.min(0)) * scale
                q[:, 1] = q[:, 1].max() - q[:, 1]
                d.path(q + (x + 5, y + 9), HOOP, .45)
                d.text(x + 5, y + 13 + high_, words, 2.0, HOOP)
                got = max(wide_, text_width(words, 2.0)), high_ + 4
            right = max(right, x + 5 + got[0])
            y += got[1] + 14
    if three and len(lifts) > 1 and not lifts[0].member.round:
        a, b = lifts[0].member, lifts[1].member
        z = b.z[0]
        plan = np.vstack([a.plan(), b.plan()])
        box = (*plan.min(0), z - .30, *plan.max(0), z + 1.0)
        d3 = cage([s for lift in lifts[:2] for s in whole.sets.get(
            lift.piece, ())], [box], 62.0, [(2, z - .30, z + 1.0)], lean=22)
        if y + 80 > limit and y > 6.0:
            x, y = right + 8, 6.0
        _heading(d, x, y, tr("Lap in 3D"), tr("not to scale"))
        d.add(d3, x + 6, y + 7)


def _column_cut(m, here) -> dict:
    """The section of a column with its bars, as :func:`_section` has it."""
    w, h = m.size
    bars, rings = [], {}
    for n, s, some in here:
        for b in some:
            p = m.local(b.points)
            if _tied(s):
                if n not in rings and b.closed:
                    rings[n] = np.column_stack([p[:, 0], p[:, 1] + h / 2])
                continue
            k = int(np.abs(np.diff(p[:, 2])).argmax())
            bars.append((float(p[k, 0]), float(p[k, 1] + h / 2), n,
                         s.diameter))
    ties: dict = {}
    for n, s, some in here:
        if _tied(s) and not some[0].closed:
            z = min(float(b.points[:, 2].min()) for b in some)
            ties[n] = [m.local(b.points)[:, :2] + (0, h / 2) for b in some
                       if b.points[:, 2].min() < z + .02]
    return {"b": w, "h": h, "bars": bars, "rings": rings, "ties": ties}


def alike(whole, groups) -> list[list]:
    """The stacks with the same sizes, heights and bars, together."""
    out: dict = {}
    for g in groups:
        rows = []
        for lift in g.of:
            m = lift.member
            rows.append((tuple(round(v, 3) for v in m.size), tuple(round(
                v, 2) for v in m.z), tuple(sorted((
                    s.grade, round(s.diameter, 4), len(s.bars), _shape(
                        s.bars[0])) for s in whole.sets.get(m.id, ())))))
        out.setdefault(tuple(rows), []).append(g)
    return list(out.values())


# ---- floors -------------------------------------------------------------------------------------------------

def _rings(shape) -> list:
    """The outlines of a shape, holes and all."""
    return [np.array(r.coords)[:, :2] for g in shapely.get_parts(shape)
            if g.geom_type == "Polygon" for r in (g.exterior, *g.interiors)]


class _Plan:
    """A plan of a storey on paper."""

    def __init__(self, whole, s, st, shape, room, scales=(50, 75, 100, 125)
                 ) -> None:
        self.whole, self.s, self.st = whole, s, st
        x0, y0, x1, y1 = shape.bounds
        self.scale = fitted(x1 - x0, y1 - y0, (room[0] - 40, room[1] - 40),
                            scales) or 200
        self.k = 1000.0 / self.scale
        self.x0, self.y1 = x0, y1
        self.w, self.h = (x1 - x0) * self.k, (y1 - y0) * self.k
        self.d = Draft()

    def at(self, p) -> tuple:
        return (float(p[0]) - self.x0) * self.k, (self.y1 - float(p[1])) \
            * self.k

    def ring(self, points, *look, **more) -> None:
        self.d.path([self.at(p) for p in points], *look, closed=True, **more)

    def columns(self, fill=INK, called=True) -> list:
        """The columns that hold the storey, and those that begin on it."""
        out = []
        names = self.s.names()
        for c in self.s.read.columns:
            if not c.z[0] - .10 < self.st.z <= c.z[1] + .10:
                continue
            ring = np.array(c.outline().exterior.coords)
            self.ring(ring, INK, .35, fill=fill)
            out.append(c)
            if called:
                x, y = self.at(ring.max(0))
                self.d.text(x + .8, y - .6, names.get(c.id, ""), 2.0, INK,
                            bold=True, backed=True)
        return out

    def edges(self) -> None:
        """The edges of the slabs where no beam is."""
        held = unary_union([LineString(b.path).buffer(
            b.section.size[0] / 2 + .01) for b in self.st.beams])
        for x in self.s.panels:
            if x.storey == self.st.key:
                for g in shapely.get_parts(x.area.boundary.difference(held)):
                    if g.length > .02:
                        self.d.path([self.at(p) for p in g.coords], INK, .2)

    def beams(self, names: bool = True, width=.3) -> list:
        """The beams of the storey, seen from under: ``(line, shape)``."""
        rows = []
        held = unary_union([c.outline() for c in self.s.read.columns
                            if c.z[0] - .10 < self.st.z <= c.z[1] + .10])
        for b in self.st.beams:
            wide, high = b.section.size
            line = LineString(b.path)
            rows.append((b, line.buffer(wide / 2, cap_style="flat"), wide,
                         high))
        solid = unary_union([r[1] for r in rows]) if rows else Polygon()
        for ring in _rings(solid):
            self.ring(ring, INK, width)
        if names:
            seen = set()
            for line in self.s.lines:
                if line.storey != self.st.key or line.name in seen:
                    continue
                seen.add(line.name)
                b = max((r for r in rows if r[0].id in line.pieces),
                        key=lambda r: LineString(r[0].path).length,
                        default=None)
                if b is None:
                    continue
                free = max(shapely.get_parts(LineString([
                    v[:2] for v in b[0].path]).difference(held)),
                    key=lambda g: g.length, default=None)
                if free is None or free.is_empty:
                    continue
                p, q = (np.array(v, float) for v in (
                    free.coords[0], free.coords[-1]))
                a = self.at(p)
                e = self.at(q)
                turn = math.degrees(math.atan2(e[1] - a[1], e[0] - a[0]))
                turn = (turn + 90) % 180 - 90
                if turn > 89.9:
                    turn = -90.0
                r = math.radians(turn)
                off = b[2] / 2 * self.k + .8
                x = (a[0] + e[0]) / 2 + off * math.sin(r)
                y = (a[1] + e[1]) / 2 - off * math.cos(r)
                self.d.text(x, y, f"{line.name} {num(b[2] * 100)}x"
                            f"{num(b[3] * 100)}", 1.9, INK, "center", True,
                            turn, True)
        return rows

    def axes(self, xs, ys) -> None:
        """Dimensions from axis to axis over it and at its left."""
        for some, level in ((xs, True), (ys, False)):
            at = _near(some)
            for a, b in zip(at, at[1:]):
                words = num((b - a) * 100)
                if level:
                    y = -9.0
                    self.d.dim((self.at((a, 0))[0], y), (self.at((b, 0))[0],
                                                        y), words, -3.0)
                else:
                    x = -9.0
                    self.d.dim((x, self.at((0, b))[1]), (x, self.at((0, a))[
                        1]), words, -3.0)
            if len(at) > 2:
                words = num((at[-1] - at[0]) * 100)
                if level:
                    self.d.dim((self.at((at[0], 0))[0], -15.0), (self.at((
                        at[-1], 0))[0], -15.0), words, -10.0)
                else:
                    self.d.dim((-15.0, self.at((0, at[-1]))[1]), (
                        -15.0, self.at((0, at[0]))[1]), words, -10.0)


def _near(values, gap: float = .10) -> list:
    """The different values, in order."""
    out: list = []
    for v in sorted(values):
        if not out or v - out[-1] > gap:
            out.append(v)
    return out


def _outline(s, st):
    """All there is of a storey in plan."""
    parts = [p.area for p in s.panels if p.storey == st.key]
    parts += [LineString(b.path).buffer(b.section.size[0] / 2,
                                        cap_style="flat") for b in st.beams]
    parts += [c.outline() for c in s.read.columns
              if c.z[0] - .10 < st.z <= c.z[1] + .10]
    return unary_union(parts) if parts else Polygon()


def forms(whole, s, st, room=(560.0, 380.0)) -> list[Drawing]:
    """The plan of the formwork of a storey: its beams and slabs with their
    names and sizes, its columns — those that go on up hatched, those that end
    empty — and the distances between their axes."""
    shape = _outline(s, st)
    if shape.is_empty:
        return []
    p = _Plan(whole, s, st, shape, room)
    d = p.d
    holes = [h for x in s.panels if x.storey == st.key
             for h in x.slab.outline.interiors]
    p.edges()
    beams = p.beams()
    for h in holes:
        ring = [p.at(q) for q in h.coords]
        d.path(ring, INK, .3, True)
        x0, y0 = np.min(ring, 0)
        x1, y1 = np.max(ring, 0)
        d.line(x0, y0, x1, y1, INK, .13)
        d.line(x0, y1, x1, y0, INK, .13)
    columns = p.columns("#ffffff")
    for c in columns:
        ring = [p.at(q) for q in c.outline().exterior.coords]
        if any(abs(o.z[0] - st.z) < .30 and o.outline().intersects(
                c.outline()) for o in s.read.columns if o is not c) \
                or c.z[1] > st.z + .30:
            d.hatch(ring, INK, .8)
        else:
            d.line(*ring[0], *ring[2], INK, .13)
    spots = [Point(c.at) for c in columns]
    for x in s.panels:
        if x.storey != st.key:
            continue
        c = x.area.representative_point()
        if any(c.distance(q) < .4 for q in spots):
            c = x.area.centroid
        u, v = p.at((c.x, c.y))
        d.text(u, v - 1, x.name, 2.6, INK, "center", True)
        d.text(u, v + 2.6, f"h={num(x.slab.thickness * 100)}", 2.0, INK,
               "center")
        if x.angle is not None:
            a = math.radians(x.angle)
            w = np.array((math.cos(a), -math.sin(a))) * 9
            q = np.array((u, v + 6.5))
            d.line(*(q - w), *(q + w), INK, .25)
            for sign in (1, -1):
                tip = q + w * sign
                for turn in (2.7, -2.7):
                    e = tip + np.array((math.cos(turn) * w[0] - math.sin(
                        turn) * w[1], math.sin(turn) * w[0] + math.cos(turn)
                                        * w[1])) * sign / 9 * 2.2
                    d.line(*tip, *e, INK, .25)
    xs = [c.at[0] for c in columns] or [shape.bounds[0], shape.bounds[2]]
    ys = [c.at[1] for c in columns] or [shape.bounds[1], shape.bounds[3]]
    p.axes([*xs, *(v for b, _g, _w, _h in beams for v in (
        b.path[0][0], b.path[-1][0]) if abs(b.path[0][0] - b.path[-1][0])
        < .01)], [*ys, *(b.path[0][1] for b, _g, _w, _h in beams if abs(
            b.path[0][1] - b.path[-1][1]) < .01)])
    d.level(p.w + 8, 4, _height(st.z))
    names = s.names()
    first = {names.get(c.id, ""): c for c in sorted(
        columns, key=lambda c: -c.z[0])}
    rows = [[name, f"ø{num(c.section.size[0] * 100)}"
             if c.round else "x".join(num(v * 100) for v in c.section.size)]
            for name, c in sorted(first.items(), key=lambda r: _order(
                r[0]))]
    if rows:
        d.table(p.w + 8, 14, tr("Structural columns").upper(), [tr("Name"), tr(
            "Size (cm)")], rows, [20, 24])
    return [_drawing(("forms", st.name, st.key, 0), tr(
        "Formwork of {storey}", storey=st.name), f"1:{p.scale}", d)]


def _order(name: str) -> tuple:
    """P2 before P10."""
    digits = "".join(c if c.isdigit() else " " for c in name).split()
    return name.rstrip("0123456789"), int(digits[-1]) if digits else 0


def _overlap(a, b) -> float:
    return max(min(a[2], b[2]) - max(a[0], b[0]), 0.0) * max(
        min(a[3], b[3]) - max(a[1], b[1]), 0.0)


def _on_plan(d: Draft, at, marks: Marks, n: int, bars, taken: list) -> None:
    """A set of equal bars in plan: one of them with its words, where they
    fall on no others (``taken``: the boxes there are), and how far the rest
    goes to each side of it."""
    mids = np.array([(b.points[:, :2].min(0) + b.points[:, :2].max(0)) / 2
                     for b in bars])
    p = _corners(bars[0])
    j = int(np.linalg.norm(np.diff(p, axis=0), axis=1).argmax())
    way = p[j + 1, :2] - p[j, :2]
    way = way / max(np.hypot(*way), 1e-9)
    beside = np.array((-way[1], way[0]))
    order = np.argsort(mids @ beside)
    many = len(bars)
    words = marks.words(n, many, _apart((mids @ beside).tolist()), True)
    go = np.array(at(mids[0] + way)) - np.array(at(mids[0]))
    k_ = float(np.hypot(*go))             # mm of paper a metre
    turn = (math.degrees(math.atan2(go[1], go[0])) + 90) % 180 - 90
    if turn > 89.9:
        turn = -90.0
    r = math.radians(turn)
    along, up = (np.array((math.cos(r), math.sin(r))),
                 np.array((math.sin(r), -math.cos(r))))

    def tried(f, side, shift):
        """The cost of the words there, and where that is."""
        k = order[min(int(many * f), many - 1)]
        long = float(np.ptp(bars[k].points[:, :2] @ way)) * k_
        size = min(2.0, max(1.6, 2.0 * long / text_width(words, 2.0)))
        wide = text_width(words, size)
        c = np.array(at(mids[k]))
        base = c + along * shift * max(long - wide, 0.0) + up * (.8 if side > 0 else -.8 - size)
        corners = np.array([base + along * u + up * v for u in (
            -wide / 2, wide / 2) for v in (-.3, size + .2)])
        box = (*corners.min(0), *corners.max(0))
        a, e = c - along * long / 2, c + along * long / 2
        bar = (*(np.minimum(a, e) - .4), *(np.maximum(a, e) + .4))
        cost = sum(_overlap(box, t) + 3 * _overlap(bar, t) for t in taken)
        return cost + abs(f - .5) * .4 + (side < 0) * .05 + abs(
            shift) * .05, k, base, size, box
    _cost, k, base, size, box = min((tried(f, side, shift) for f in (
        .5, .4, .6, .3, .7, .2, .8, .1, .9) for side in (1, -1)
        for shift in (0, .3, -.3, .45, -.45)), key=lambda t: t[0])
    taken.append(box)
    b = bars[k]
    q = _corners(b)
    line = [np.array(at(v)) for v in q]
    # Its bends are drawn lying, towards the side the others go to.
    side = np.array(at(mids[order[-1]])) - np.array(at(mids[order[0]]))
    side = side / max(np.hypot(*side), 1e-9)
    flat = [line[0]]
    for u, v, a, e in zip(line, line[1:], q, q[1:]):
        drop = abs(e[2] - a[2])
        flat.append(flat[-1] + (v - u) + (side * min(max(drop * 60, 1.5), 4)
                                          * (1 if e[2] > a[2] else -1)
                                          if drop > .02 else 0))
    d.path(flat, BAR, .5)
    d.text(*base, words, size, BAR, "center", True, turn, True)
    if many < 2:
        return
    long = float(np.ptp(b.points[:, :2] @ way)) * k_
    a, e = (np.array(at(mids[order[i]])) for i in (0, -1))
    middle = np.array(at(mids[k]))
    off = min(((abs(f) * .01 + sum(_overlap((*np.minimum(
        a + along * long * f, e + along * long * f), *np.maximum(
            a + along * long * f, e + along * long * f) + .3), t)
        for t in taken), f) for f in (.32, -.32, .42, -.42, .2, -.2)))[1]
    off = along * long * off
    a, e = a + off, e + off
    d.line(*a, *e, BAR, .13)
    s_ = (e - a) / max(np.hypot(*(e - a)), 1e-9)
    t = np.array((-s_[1], s_[0]))
    for tip, sign in ((a, 1), (e, -1)):
        d.path([tip, tip + s_ * sign * 1.8 + t * .5, tip + s_ * sign * 1.8
                - t * .5], BAR, .1, True, BAR)
    d.circle(*(middle + off), .5, BAR, .2)


def slab(whole, g, s, room=(560.0, 380.0)) -> list[Drawing]:
    """The bars of the slabs of a storey: those below on one plan, those on
    top on another, with one number for bars alike on both."""
    floor = g.of
    st = next(st for st in s.storeys if st.key == g.storey)
    marks = Marks()
    out = []
    shape = _outline(s, st)
    rows = [r for n in g.pieces for r in whole.sets.get(n, ())]

    def high(r) -> bool:
        if (r.set or {}).get("layout") == "slab_top":
            return True
        low, up = floor.z[int(r.host)]
        return float(np.mean([_level(b.points) for b in r.bars])) > (
            low + up) / 2
    faces = {False: [r for r in rows if not high(r)],
             True: [r for r in rows if high(r)]}
    for top, some in faces.items():
        if not some:
            continue
        before = {r["n"]: dict(r) for r in marks.rows}
        p = _Plan(whole, s, st, shape, room)
        d = p.d
        p.edges()
        p.beams(names=False, width=.2)
        p.columns()
        taken: list = []
        for x in s.panels:
            if x.storey == st.key:
                c = x.area.centroid
                u, v = p.at((c.x, c.y))
                d.circle(u, v, 4.2, INK, .25)
                d.text(u, v + .9, x.name, min(2.2, 2.2 * 7.4 / max(
                    text_width(x.name, 2.2, True), 1e-6)), INK, "center",
                    True)
                taken.append((u - 4.2, v - 4.2, u + 4.2, v + 4.2))
        for c in s.read.columns:
            x0, y0, x1, y1 = c.outline().bounds
            taken.append((*p.at((x0, y1)), *p.at((x1, y0))))
        for r in sorted(some, key=lambda r: r.bars[0].length):
            studs = _tied(r) or str((r.set or {}).get(
                "partition")) == "ring"
            for n, bars in marks.of(r).items():
                if studs:
                    for b in bars:
                        d.circle(*p.at(b.points[:, :2].mean(0)), .35, HOOP,
                                 .2)
                    q = p.at(np.max([b.points[:, :2].max(0) for b in bars],
                                    0))
                    d.leader(*q, q[0] + 6, q[1] - 6, marks.words(
                        n, len(bars), cut=True), HOOP)
                    continue
                for group in _patches(bars):
                    _on_plan(d, p.at, marks, n, group, taken)
        names = ", ".join(sorted({f"h={num(f.h * 100)}"
                                  for f in floor.fields}))
        got = _drawing((g.kind, g.name, g.storey, int(top)), (tr(
            "Slabs of {storey}, top bars", storey=st.name) if top else tr(
                "Slabs of {storey}, bottom bars", storey=st.name))
            + f" ({names})", f"1:{p.scale}", d, None,
            [] if out else [bulk_row(whole, g)], g.pieces)
        got.steel = _added(marks, before)
        out.append(got)
    return out


def mat(whole, g, s, room=(560.0, 380.0)) -> list[Drawing]:
    """A raft: the bars of its bottom on a plan, those of its top on
    another."""
    b = g.of
    marks, out = Marks(), []
    rows = [r for n in g.pieces for r in whole.sets.get(n, ())]
    middle = (b.z[0] + b.z[1]) / 2
    for top in (False, True):
        some = [r for r in rows if (float(np.mean([_level(x.points)
                for x in r.bars])) > middle) == top]
        if not some:
            continue
        before = {r["n"]: dict(r) for r in marks.rows}
        p = _Plan(whole, s, None, b.plan, room)
        d, taken = p.d, []
        for ring in _rings(b.plan):
            p.ring(ring, INK, .4)
        for q in b.posts:
            ring = np.array(q.plan.exterior.coords)
            p.ring(ring, INK, .3, fill=INK)
            u, v = p.at(ring.max(0))
            d.text(u + .8, v - .6, q.name, 2.0, INK, bold=True, backed=True)
            taken.append((*p.at((ring[:, 0].min(), ring[:, 1].max())),
                          *p.at((ring[:, 0].max(), ring[:, 1].min()))))
        for r in sorted(some, key=lambda r: r.bars[0].length):
            for n, bars in marks.of(r).items():
                if _tied(r):
                    continue
                for group in _patches(bars):
                    _on_plan(d, p.at, marks, n, group, taken)
        x0, y0, x1, y1 = b.plan.bounds
        d.dim((0, p.h + 7), (p.w, p.h + 7), num((x1 - x0) * 100), p.h + 1)
        d.dim((-7, 0), (-7, p.h), num((y1 - y0) * 100), -1)
        got = _drawing((g.kind, g.name, g.storey, int(top)), g.name + ", " + (
            tr("top bars") if top else tr("bottom bars"))
            + f" (h={num(b.h * 100)})", f"1:{p.scale}", d, None,
            [] if out else [bulk_row(whole, g)], g.pieces)
        got.steel = _added(marks, before)
        out.append(got)
    return out


def _solid(f) -> float:
    """How thick a slab would be if it were solid."""
    if f.system is None:
        return f.h
    from core.calc_model import ribbed
    return float(ribbed(f.system, f.h, 1.0)[0])


def _added(marks: Marks, before: dict) -> list:
    """What the last drawing adds to the bars there were before it."""
    out = []
    for r in marks.rows:
        old = before.get(r["n"], {"count": 0, "total": 0})
        if r["count"] > old["count"]:
            out.append({**r, "count": r["count"] - old["count"],
                        "total": r["total"] - old["total"]})
    return out


def _patches(bars) -> list[list]:
    """Equal bars side by side, apart from those that lie elsewhere or go
    another way."""
    if len(bars) < 2:
        return [list(bars)] if bars else []
    left = list(bars)
    out = []
    while left:
        first = left.pop(0)
        group, edge = [first], [first]
        while edge:
            b = edge.pop()
            m = (b.points[0, :2] + b.points[-1, :2]) / 2
            w = b.points[-1, :2] - b.points[0, :2]
            w = w / max(np.hypot(*w), 1e-9)
            near = [o for o in left if _beside(o, m, w)]
            gone = {id(o) for o in near}
            left = [o for o in left if id(o) not in gone]
            group += near
            edge += near
        out.append(group)
    return out


def _beside(o, m, w) -> bool:
    c = (o.points[0, :2] + o.points[-1, :2]) / 2
    v = o.points[-1, :2] - o.points[0, :2]
    v = v / max(np.hypot(*v), 1e-9)
    return abs(float(v @ w)) > .99 and np.hypot(*(c - m)) < .55 and abs(
        float((c - m) @ w)) < .30


# ---- foundations, walls and stairs -----------------------------------------------------------------------

def outlines(g) -> tuple:
    """The outlines of a foundation or a stair from above, the way it is seen
    along, and its outlines from that side and across."""
    b = g.of
    if g.kind == "stairs":
        plates = [np.asarray(p.ring, float) for p in b.piece.plates]
        way = b.piece.plates[0].way
        out = np.array((-way[1], way[0]))
        sides = []
        for axis in (way, out):
            rows = []
            for r in plates:
                n = np.cross(r[1] - r[0], r[2] - r[1])
                n = n / (np.linalg.norm(n) or 1) * b.h / 2
                both = np.concatenate([r + n, (r - n)[::-1]])
                flat = np.column_stack([both[:, :2] @ axis, both[:, 2]])
                hull = MultiPoint(flat).convex_hull
                if hull.geom_type == "Polygon":
                    rows.append(np.array(hull.exterior.coords))
            sides.append(rows)
        return [r[:, :2] for r in plates], way, sides
    if getattr(b, "kind", "") == "strip":
        way, half = b.left, b.width / 2
        a, e = np.array(b.a), np.array(b.b)
        ring = np.array([a - way * half, e - way * half, e + way * half,
                         a + way * half])
        rings = [ring]
        posts, piles = [], []
    else:
        ring = np.array(b.plan.exterior.coords)
        way = calc_footings.ways_of(b)[0] if b.posts else np.array((1.0, 0))
        posts, piles = b.posts, b.piles
        rings = [ring, *(np.array(p.plan.exterior.coords) for p in posts),
                 *(np.array(Point(p.at).buffer(p.size / 2).exterior.coords)
                   for p in piles)]
    out, sides = np.array((-way[1], way[0])), []
    for axis in (way, out):
        u = ring @ axis
        rows = [np.array([(u.min(), b.z[0]), (u.max(), b.z[0]), (
            u.max(), b.z[1]), (u.min(), b.z[1])])]
        for p in posts:
            v = np.array(p.plan.exterior.coords) @ axis
            rows.append(np.array([(v.min(), b.z[1]), (v.max(), b.z[1]), (
                v.max(), b.z[1] + .8), (v.min(), b.z[1] + .8)]))
        for p in piles:
            c = float(np.array(p.at) @ axis)
            low = max(p.z[0], b.z[0] - 1.5)
            rows.append(np.array([(c - p.size / 2, low), (c + p.size / 2,
                                                          low), (
                c + p.size / 2, p.z[1]), (c - p.size / 2, p.z[1])]))
        sides.append(rows)
    return rings, way, sides


def _figure(d: Draft, marks: Marks, x, y, bar, n: int, size: float = 34.0
            ) -> tuple:
    """A bar by itself in its own plane with the length of each part; how big
    it is."""
    p = _corners(bar)
    if bar.closed:
        p = np.vstack([p, p[:1]])
    c = p - p.mean(0)
    go = np.diff(p, axis=0)
    long = go[int(np.linalg.norm(go, axis=1).argmax())]
    long = long / np.linalg.norm(long)    # its longest part lies level
    rest = go - np.outer(go @ long, long)
    beside = rest[int(np.linalg.norm(rest, axis=1).argmax())]
    beside = beside / max(np.linalg.norm(beside), 1e-9)
    flat = c @ np.array([long, beside]).T
    # The upright parts upright: up is up.
    up = c[:, 2] @ flat[:, 1]
    if up < 0:
        flat[:, 1] *= -1
    parts = np.linalg.norm(np.diff(p, axis=0), axis=1)
    k = min(size / max(float(np.ptp(flat[:, 0])), 1e-6), 16.0 / max(float(
        np.ptp(flat[:, 1])), 1e-6))
    flat = (flat - flat.min(0)) * k
    # What is too short to be seen is made longer.
    high = float(flat[:, 1].max())
    flat[:, 1] = high - flat[:, 1]
    color = HOOP if bar.closed else BAR
    top = y + 5
    at = flat + (x + 4, top)
    d.path(at, color, .5)
    mid = at.mean(0)
    for (a, b), v in zip(zip(at, at[1:]), parts):
        if v * k < 1.6 and v < .04:
            continue
        m = (a + b) / 2
        level = abs(b[0] - a[0]) > abs(b[1] - a[1])
        if level:
            d.text(m[0], m[1] + (2.6 if m[1] >= mid[1] and high > 2 else
                                 -.8), num(v * 100, 0), 1.7, DIM, "center")
        else:
            left = m[0] < mid[0]
            d.text(m[0] + (-.8 if left else .8), m[1] + .7, num(
                v * 100, 0), 1.7, DIM, "right" if left else "left")
    words = marks.words(n, marks.rows[n - 1]["count"], cut=True)
    d.text(x, top + high + 5.6, words, 2.0, color, bold=True)
    return max(float(flat[:, 0].max()) + 12, text_width(words, 2.0, True)
               + 4), high + 13


def _figures(d: Draft, marks: Marks, x, y, firsts: dict, wide: float) -> None:
    """Every bar of a piece by itself, in rows."""
    at, high = x, 0.0
    for n, bar in sorted(firsts.items()):
        trial = Draft()
        w, h = _figure(trial, marks, 0, 0, bar, n)
        if at > x and at + w > x + wide:
            at, y, high = x, y + high + 2, 0.0
        d.add(trial, at, y)
        at += w + 4
        high = max(high, h)


def _seen(d: Draft, marks: Marks, numbers, axis, normal, place, sides,
          k: float, corner) -> None:
    """The bars in a cut looked at square to ``normal``: what lies in it as
    lines, what goes through it as points, each called once. ``place`` is
    ``(where the cut is, how far to its sides counts)``, or None to see all
    of it."""
    u0, z1 = corner

    def on(p):
        return np.array(((float(p[:2] @ axis) - u0) * k, (z1 - float(
            p[2])) * k))
    called: list = []
    for n, s, bars in numbers:
        lines, dots = [], []
        for b in bars:
            p = _corners(b)
            if b.closed:
                p = np.vstack([p, p[:1]])
            for q, e in zip(p, p[1:]):
                go = e - q
                long = float(np.linalg.norm(go))
                across = float(go[:2] @ normal)
                if abs(across) > .9 * long:       # through it
                    if place is None:
                        dots.append(on((q + e) / 2))
                        continue
                    t = (place[0] - float(q[:2] @ normal)) / across
                    if 0 <= t <= 1:
                        dots.append(on(q + go * t))
                elif abs(across) < .3 * long and (place is None or abs(
                        float((q + e)[:2] @ normal) / 2 - place[0])
                        < place[1]):
                    lines.append(np.array([on(q), on(e)]))
        color = HOOP if _tied(s) else BAR
        drawn = set()
        for q in lines:
            key = tuple(np.round(q, 0).ravel())
            if key not in drawn:
                drawn.add(key)
                d.path(q, color, .32)
        for q in dots:
            key = tuple(np.round(q * 2, 0))
            if key not in drawn:
                drawn.add(key)
                d.circle(*q, max(.45, s.diameter * k / 2), color, .1, color)
        if n in {c[1] for c in called}:
            continue
        if lines:
            q = max(lines, key=lambda q: float(np.linalg.norm(q[1] - q[0])))
            if not dots or np.linalg.norm(q[1] - q[0]) > 8:
                called.append((q[0] * .3 + q[1] * .7, n, s, color))
                continue
        if dots:
            called.append((max(dots, key=lambda q: q[0]), n, s, color))
    if not called:
        return
    right = max(float((r[:, 0].max() - u0) * k) for r in sides) + 7
    spots = _spread([float(p[1]) for p, *_r in called], 4.4)
    for (p, n, s, color), y in zip(called, spots):
        apart = float((s.set or {}).get("spacing") or 0.0)
        d.leader(*p, right, y, marks.words(n, None, apart), color)


def base(whole, g, room=(560.0, 380.0)) -> list[Drawing]:
    """A foundation or a stair: from above, cut along and across, with every
    bar by itself."""
    rows = [r for n in g.pieces for r in whole.sets.get(n, ())]
    marks = Marks()
    numbers = []
    for r in sorted(rows, key=lambda r: (_tied(r), -r.diameter)):
        for n, bars in marks.of(r).items():
            numbers.append((n, r, bars))
    rings, way, sides = outlines(g)
    side = np.array((-way[1], way[0]))
    plan = np.vstack(rings)
    # Turned so that it is seen along the sheet.
    u, v = plan @ way, plan @ side
    size = max(np.ptp(u), np.ptp(v), 1e-6)
    heights = np.vstack([r for some in sides for r in some])[:, 1]
    scale = next((x for x in (20, 25, 50, 75, 100) if (
        2 * size + .5) * 1000 / x < room[0] - 60 and (np.ptp(v) + np.ptp(
            heights)) * 1000 / x < room[1] - 60), 125)
    k = 1000.0 / scale
    d = Draft()

    def above(p):
        return (float(p[:2] @ way) - u.min()) * k, (v.max() - float(
            p[:2] @ side)) * k
    for i, ring in enumerate(rings):
        d.path([above(q) for q in ring], INK, .4 if i == 0 else .25, True)
    taken: list = []
    flat_ = {}
    for n, r, bars in numbers:
        if not _tied(r) and float(np.ptp(_corners(bars[0])[:, :2],
                                         axis=0).max()) > .25:
            flat_.setdefault(n, []).extend(bars)
    for n, bars in flat_.items():
        # Those one over the other are drawn once.
        low = {}
        for x in bars:
            key = tuple(np.round((x.points[0, :2] + x.points[-1, :2]) / 2,
                                 2))
            low.setdefault(key, x)
        for group in _patches(list(low.values())):
            _on_plan(d, above, marks, n, group, taken)
    w0, h0 = np.ptp(u) * k, np.ptp(v) * k
    d.dim((0, h0 + 7), (w0, h0 + 7), num(np.ptp(u) * 100), h0 + 1)
    d.dim((-7, 0), (-7, h0), num(np.ptp(v) * 100), -1)
    _heading(d, 0, -9, tr("From above"), f"1:{scale}")
    x = w0 + 26
    cuts = ((tr("Section") + " A-A", way, side, sides[0]), (
        tr("Section") + " B-B", side, way, sides[1]))
    for name, axis, across, some in cuts[:1 if g.kind == "stairs" else 2]:
        low = min(r[:, 0].min() for r in some)
        z1 = max(r[:, 1].max() for r in some)
        part = Draft()
        for i, ring in enumerate(some):
            q = [((p[0] - low) * k, (z1 - p[1]) * k) for p in ring]
            if i == 0 or g.kind == "stairs":
                part.cut(q, width=.4)
            else:
                part.path(q, INK, .3, True)
        middle = float((plan @ across).min() + (plan @ across).max()) / 2
        _seen(part, marks, numbers, axis, across, None if g.kind == "stairs"
              else (middle, max(.16, .1 * float(np.ptp(plan @ across)))),
              some, k, (low, z1))
        _heading(part, 0, -9, name, f"1:{scale}")
        first = some[0]
        y0, y1 = (z1 - first[:, 1].max()) * k, (z1 - first[:, 1].min()) * k
        if g.kind != "stairs":
            part.dim((-6, y0), (-6, y1), num(np.ptp(first[:, 1]) * 100), -1)
            part.line(-14, y0, -8, y0, INK, .2)
            part.level(-11, y0, _height(float(first[:, 1].max())))
        x0, _y0, x1, _y1 = part.bounds
        d.add(part, x - x0, 0)
        x += x1 - x0 + 10
    _x0, _y0, x1, y1 = d.bounds
    firsts = {}
    for n, _r, bars in numbers:
        firsts.setdefault(n, bars[0])
    _figures(d, marks, 0, y1 + 8, firsts, max(x1, 160.0))
    title = f"{tr('Stair')} {g.name}" if g.kind == "stairs" else g.name
    return [_drawing((g.kind, g.name, g.storey, 0), title, f"1:{scale}", d,
                     marks, [bulk_row(whole, g)], g.pieces)]


def bulk_row(whole, g) -> tuple:
    """``(name, class of the concrete, m³, m² of formwork)``."""
    return g.name, *bulk(whole, g)


def lift_bulk(lift) -> tuple:
    """m³ and m² of a lift of a column."""
    around = math.pi * lift.size[0] if lift.member.round \
        else 2 * sum(lift.size)
    return lift.area * lift.member.height, around * lift.member.height


def bulk(whole, g) -> tuple:
    """The class of the concrete of a group, its m³ and its m² of formwork.
    Beams go from column to column with all their height and slabs lie between
    them, so nothing counts twice."""
    if g.kind == "beams":
        run = g.of
        clear = sum(max(s.high - s.low, 0.0) for s in run.spans)
        wide, high = (float(np.mean(v)) for v in (run.width, run.height))
        slabs = [o.of for o in whole.groups if o.kind == "slabs"
                 and o.storey == g.storey and o.of is not None]
        beside = sum(s.long * f.field(n).h for f in slabs for s in f.sides
                     if s.beam == g.name for n in (s.left, s.right) if n)
        return run.concrete.grade, wide * high * clear, max(
            (wide + 2 * high) * clear - beside, 0.0)
    if g.kind == "columns":
        rows = [lift_bulk(k) for k in g.of]
        return g.of[0].concrete.grade, *(sum(v) for v in zip(*rows))
    if g.kind == "slabs":
        fields = g.of.fields
        return max(f.concrete.grade for f in fields), sum(
            f.clear.area * _solid(f) for f in fields), sum(
                f.clear.area for f in fields)
    if g.kind == "walls":
        area = sum(p.outline.area for p in g.of.parts)
        return g.of.concrete.grade, area * g.of.t, 2 * area
    return g.of.concrete.grade, *_bulk(g)


def _bulk(g) -> tuple:
    """m³ of concrete and m² of formwork of a foundation or a stair."""
    b = g.of
    if g.kind == "stairs":
        area = sum(Polygon(p.ring[:, :2]).area * p.climb
                   for p in b.piece.plates)
        return area * b.h, area
    if getattr(b, "kind", "") == "strip":
        return b.width * b.h * b.long, 2 * b.h * b.long
    piles = sum(math.pi * p.size ** 2 / 4 * p.long if p.round
                else p.size ** 2 * p.long for p in b.piles)
    if b.kind == "caisson":
        return piles, 0.0
    return b.plan.area * b.h + piles, b.plan.length * min(getattr(
        b, "edge", b.h), b.h)


def wall(whole, g, room=(560.0, 380.0)) -> list[Drawing]:
    """A concrete wall: each stretch from outside with the bars of its two
    faces, its cut and its bars by themselves."""
    w = g.of
    rows = [r for n in g.pieces for r in whole.sets.get(n, ())]
    marks = Marks()
    out = []
    for i, p in enumerate(w.parts):
        s = p.shell
        before = {r["n"]: dict(r) for r in marks.rows}
        mine = []
        for r in sorted(rows, key=lambda r: (_tied(r), -r.diameter)):
            some = [b for b in r.bars if _of_part(w, i, b)]
            if some:
                mine += [(n, r, bars) for n, bars in marks.of(
                    r, some).items()]
        d = Draft()
        scale = fitted(2 * s.long + 2.0, p.high + 1.0, (room[0] - 60,
                                                        room[1] - 60),
                       (25, 50, 75, 100)) or 125
        k = 1000.0 / scale
        x = 0.0
        for face, title in ((1, tr("Outer face")), (-1, tr("Inner face"))):
            part = Draft()

            def at(q):
                return float((np.asarray(q)[0] - 0.0)) * k, (
                    p.high - float(np.asarray(q)[1])) * k
            for ring in _rings(p.outline):
                part.path([at(q) for q in ring], INK, .4, True, None)
            taken: list = []
            for n, r, bars in mine:
                if _tied(r):
                    continue
                here = []
                for b in bars:
                    q = _corners(b)
                    j = int(np.linalg.norm(np.diff(q, axis=0),
                                           axis=1).argmax())
                    off = float(((q[j, :2] + q[j + 1, :2]) / 2 - s.a)
                                @ s.left)
                    if off * face > 0:
                        flat = np.column_stack([(q[:, :2] - s.a) @ s.way,
                                                q[:, 2] - s.z[0], (
                                                    q[:, :2] - s.a)
                                                @ s.left * -face])
                        here.append(_Flat(flat))
                for group in _patches(here):
                    _on_plan(part, at, marks, n, group, taken)
            _heading(part, 0, -14, title, f"1:{scale}")
            part.dim((0, -4), (s.long * k, -4), num(s.long * 100), -1)
            part.dim((-8, 0), (-8, p.high * k), num(p.high * 100), -1)
            x0, _y0, x1, _y1 = part.bounds
            d.add(part, x - x0, 0)
            x += x1 - x0 + 10
        # Cut at its middle.
        part = Draft()
        t = w.t
        size = min(scale, 25)
        kk = 1000.0 / size
        if p.high * kk > room[1] - 60:
            kk, size = k, scale
        part.cut([(0, 0), (t * kk, 0), (t * kk, p.high * kk), (
            0, p.high * kk)], width=.4)
        # Where no opening is, the nearest to its middle.
        middle = min((u for u in np.arange(.30, s.long - .29, .10) if not any(
            a - .15 < u < e + .15 for (a, e), _z in s.holes)),
            key=lambda u: abs(u - s.long / 2), default=s.long / 2)
        _seen(part, marks, mine, -s.left, np.array(s.way), (float(
            np.array(s.a) @ s.way) + middle, .14), [np.array(
                [(0, 0), (t, 0)]) + (float(np.array(s.a) @ -s.left) - t / 2,
                                     0)], kk, (float(np.array(
                                         s.a) @ -s.left) - t / 2, s.z[1]))
        part.dim((0, p.high * kk + 6), (t * kk, p.high * kk + 6), num(
            t * 100))
        _heading(part, 0, -14, tr("Section"), f"1:{size}")
        part.level(-6, 0, _height(s.z[1]))
        x0, _y0, x1, _y1 = part.bounds
        d.add(part, x - x0, 0)
        _x0, _y0, x1, y1 = d.bounds
        firsts: dict = {}
        for n, _r, bars in mine:
            firsts.setdefault(n, bars[0])
        _figures(d, marks, 0, y1 + 8, firsts, max(x1, 160.0))
        area = p.outline.area
        title = tr("Concrete wall") + " " + g.name + (f" · {i + 1}/{len(w.parts)}" if len(w.parts) > 1
                          else "") + f" (e={num(t * 100)})"
        got = _drawing((g.kind, g.name, g.storey, i), title, f"1:{scale}", d,
                       None, [(g.name, w.concrete.grade, area * t, 2 * area)
                              ], g.pieces)
        got.steel = _added(marks, before)
        out.append(got)
    return out


class _Flat:
    """A bar in the plane of a wall, as :func:`_on_plan` reads it."""

    def __init__(self, points) -> None:
        self.points, self.closed = points, False


def _of_part(w, i: int, b) -> bool:
    """Whether a bar is of the stretch ``i`` of a wall: the nearest to it."""
    c = LineString(_corners(b)[:, :2]) if np.ptp(b.points[:, :2],
                                                 axis=0).max() > 1e-6 else \
        Point(b.points[0, :2])
    c = c.centroid
    far = [LineString([p.shell.a, p.shell.b]).distance(c) for p in w.parts]
    return int(np.argmin(far)) == i


# ---- the plan of the foundation -------------------------------------------------------------------------

def foundation(whole, s, room=(560.0, 380.0)) -> list[Drawing]:
    """Where each foundation is, with its size and its depth, and what comes
    down on it."""
    groups = [g for g in whole.groups if g.kind == "footings"
              and g.of is not None]
    if not groups:
        return []
    shapes = [Polygon(outlines(g)[0][0]) for g in groups]
    p = _Plan(whole, s, s.storeys[0] if s.storeys else None, unary_union(
        shapes), room)
    d = p.d
    xs, ys, rows = [], [], []
    for g, shape in zip(groups, shapes):
        b = g.of
        rings, _way, _sides = outlines(g)
        p.ring(rings[0], INK, .4)
        for ring in rings[1:]:
            p.ring(ring, INK, .25)
        u, v = p.at(shape.bounds[2:])
        name = g.name
        d.text(u + .8, v - .6, name, 2.0, INK, bold=True, backed=True)
        x0, y0, x1, y1 = shape.bounds
        size = f"ø{num(b.piles[0].size * 100)}" if getattr(
            b, "kind", "") == "caisson" else \
            f"{num((x1 - x0) * 100)}x{num((y1 - y0) * 100)}x" \
            f"{num((b.z[1] - b.z[0]) * 100)}"
        for q in getattr(b, "posts", ()):
            ring = np.array(q.plan.exterior.coords)
            p.ring(ring, INK, .3, fill=INK)
            x, y = p.at(q.at)
            u, v = p.at(ring.max(0))
            if len(b.posts) > 1:
                d.text(u + .8, v - .6, q.name, 2.0, INK, bold=True)
            d.line(x - 5, y, x + 5, y, THIN, .13, "axis")
            d.line(x, y - 5, x, y + 5, THIN, .13, "axis")
            xs.append(q.at[0])
            ys.append(q.at[1])
            n = q.rare[:, 2]
            j, i = int(n.argmax()), int(n.argmin())
            rows.append([q.name, name, size, num(b.z[0], 2), num(n[j], 0),
                         num(n[i], 0), num(float(np.abs(q.rare[:, 3]).max())),
                         num(float(np.abs(q.rare[:, 4]).max())), num(float(
                             np.hypot(*q.rare[:, :2].T).max()))])
        if getattr(b, "kind", "") == "strip":
            n = b.rare[:, :, 0].max() if b.rare.size else 0.0
            rows.append(["—", name, f"{num(b.width * 100)}x"
                         f"{num(b.h * 100)}", num(b.z[0], 2), num(float(n), 0)
                         + "/m", "—", num(float(np.abs(b.rare[:, :, 1]).max())
                                          ) if b.rare.size else "—", "—",
                         num(float(np.abs(b.rare[:, :, 2]).max()))
                         if b.rare.size else "—"])
    if xs:
        p.axes(xs, ys)
    d.table(0, p.h + 12, tr("Loads on the foundation (characteristic)")
            .upper(), [tr("Column"), tr("Foundation"), tr("Size (cm)"), tr(
                "Bottom (m)"), "N (kN)", tr("least N"), "Mx (kNm)",
                "My (kNm)", "H (kN)"], sorted(rows, key=lambda r: _order(
                    r[0])), [16, 40, 30, 20, 18, 18, 18, 18, 18])
    return [_drawing(("foundation", tr("Foundation"), "", 0), tr(
        "Foundation: places and loads"), f"1:{p.scale}", d)]

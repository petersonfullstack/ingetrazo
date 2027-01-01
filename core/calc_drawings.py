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
from contextvars import ContextVar
from dataclasses import dataclass, field, replace

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.ops import polylabel, unary_union

from core import calc_beam_bars, calc_footings, column_ties
from core.drafting import (BAR, BEYOND, DIM, EARTH, FACE, HOOP, INK, SOIL,
                           THIN, Draft, num, text_width)
from core.i18n import tr
from core.rebar_check import layout_of
from core.units import localized

#: The scales a drawing may have.
SCALES = (10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 500)
#: How the sheets are drawn, where the user says nothing else: the scale of
#: each kind (of ``section`` too; none: the one that fits), the formwork seen
#: from ``below``, where the centre of each column is (``coordinates``), the
#: bars pulled out of their piece (``pulled``; without, they are in the list
#: alone), the length of their ``bends`` and, under the formwork, the drawings
#: laid under the storeys (``mask``).
USUAL = {"scales": {}, "below": False, "coordinates": False, "pulled": True,
         "bends": True, "mask": False}
LOOK: ContextVar = ContextVar("look", default={})
#: The drawings under the storeys.
MASK = "#9aa3ad"
#: How many lengths a set of bars has before it is said to vary.
MANY = 8


def said(key: str):
    """How the drawings being made are to be (:data:`USUAL`)."""
    return LOOK.get().get(key, USUAL[key])


def scales_of(kind: str, usual: tuple) -> tuple:
    """The scales to try: the one the user has for a kind of drawing, and
    those after it where that one does not fit; else the ``usual`` ones."""
    n = said("scales").get(kind)
    return (n, *(s for s in SCALES if s > n)) if n else usual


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
    #: ``cut`` is None when it varies, and then ``from``, ``to`` and
    #: ``step`` say how.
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
    """The lengths of its parts, cm, how much it turns at each bend, degrees,
    and whether each bend goes on the way of the one before (1), back (−1) or
    out of its plane (0); the same whichever end it is read from."""
    p = _corners(bar)
    if bar.closed:
        p = np.vstack([p, p[:1]])
    go = np.diff(p, axis=0)
    long = np.linalg.norm(go, axis=1)
    parts = tuple(round(float(v) * 100) for v in long)
    if bar.closed:
        return tuple(sorted(parts)), (), ()
    to = go / np.maximum(long, 1e-9)[:, None]
    turns = tuple(round(math.degrees(math.acos(min(max(float(
        a @ b), -1.0), 1.0)))) for a, b in zip(to, to[1:]))
    out = [np.cross(a, b) for a, b in zip(to, to[1:])]
    sides = tuple(round(float(a @ b) / max(float(np.linalg.norm(
        a) * np.linalg.norm(b)), 1e-9), 1) for a, b in zip(out, out[1:]))
    return min((parts, turns, sides), (parts[::-1], turns[::-1],
                                       sides[::-1]))


def _even(cuts) -> dict:
    """Of many lengths, cm, those that go from one to the next by even steps:
    ``{length: (first, last, step)}``. One that is in no such row, for a hole
    cuts it, has its own number."""
    cuts, out, i = sorted(cuts), {}, 0
    while i < len(cuts):
        j = i + 1
        first = cuts[j] - cuts[i] if j < len(cuts) else 0
        while j + 1 < len(cuts) and abs(cuts[j + 1] - cuts[j] - first) <= 1:
            j += 1
        if j < len(cuts) and j - i >= 4:
            step = round((cuts[j] - cuts[i]) / (j - i))
            out.update(dict.fromkeys(cuts[i:j + 1], (cuts[i], cuts[j],
                                                     step)))
            i = j + 1
        else:
            i += 1
    return out


def cut_text(row: dict) -> str:
    """How long a bar is cut, cm; of those that vary, from which to which."""
    if row["cut"] is not None:
        return str(row["cut"])
    if "from" not in row:                 # of an earlier version
        return tr("varies")
    return tr("{a} to {b}", a=row["from"], b=row["to"])


class Marks:
    """The numbers of the bars of a piece."""

    def __init__(self) -> None:
        self.rows: list = []
        self._known: dict = {}
        self._shapes: dict = {}

    def named(self, s, bar) -> int | None:
        """The number a bar already has."""
        shape = self._like(s, bar, _shape(bar))
        return next((n for key, n in self._known.items() if key[:3] == (
            s.grade, round(s.diameter * 1000, 1), bar.closed)
            and key[4] == shape), None)

    def of(self, s, bars=None, tag: str = "") -> dict:
        """The numbers of the bars of a set: ``{n: bars}``. ``tag``: what they
        are of, said with them."""
        bars = list(s.bars if bars is None else bars)
        shapes = [self._like(s, b, _shape(b)) for b in bars]
        runs = _even({round(b.length * 100) for b in bars}) \
            if len(set(shapes)) > MANY else {}
        out: dict = {}
        for b, shape in zip(bars, shapes):
            run = runs.get(round(b.length * 100))
            key = (s.grade, round(s.diameter * 1000, 1), b.closed, tag,
                   ("varies", s.id, len(shape[0]), *run) if run else shape)
            n = self._known.get(key)
            if n is None:
                n = self._known[key] = len(self.rows) + 1
                self.rows.append({
                    "n": n, "steel": s.grade, "d": key[1], "count": 0,
                    "cut": None if run else round(b.length * 100),
                    "total": 0, **({"tag": tag} if tag else {}), **(dict(
                        zip(("from", "to", "step"), run)) if run else {})})
            row = self.rows[n - 1]
            row["count"] += 1
            row["total"] += round(b.length * 100)
            out.setdefault(n, []).append(b)
        return out

    def _like(self, s, bar, shape: tuple) -> tuple:
        """The shape there is already that is within a centimetre of it and
        bends the same way."""
        seen = self._shapes.setdefault((s.grade, round(s.diameter, 4),
                                        bar.closed, len(shape[0])), [])
        for o in seen:
            if all(max((abs(a - b) for a, b in zip(p, q)), default=0) <= most
                   for p, q, most in zip(o, shape, (1, 6, .5))):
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
            text += "  C=" + cut_text(r)
            if r.get("step"):
                text += " (+" + str(r["step"]) + ")"
        if r.get("tag") and count is not None:
            text += f"  {r['tag']}"
        return text


def wrapped(words: str, height: float, wide: float) -> list[str]:
    """Words in lines no longer than ``wide`` mm."""
    out, line = [], ""
    for w in words.split():
        if line and text_width(f"{line} {w}", height, True) > wide:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return [*out, line]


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
    if not said("bends"):
        return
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
    if len(p) > 8:
        d.text(x + w / 2, y + h / 2 + .7, "ø" + num(w / scale * 100), 1.8,
               DIM, "center")
    else:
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

def cage(sets, boxes, size: float, clip=(), turn=-38.0, lean=24.0,
         concrete: bool = True) -> Draft:
    """The bars of some pieces in their concrete, seen from a corner, as big
    as ``size`` mm. ``boxes`` are ``(x0, y0, z0, x1, y1, z1)``; ``clip``
    ``(axis, from, to)`` keeps what is between; without ``concrete`` they
    only say how big it is."""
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
    for c in corners if concrete else ():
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
        "tie", "free", "ring", "hoop", "pile_ring", "strap_hoop", "foot_hoop",
        "ledge", "ledge_stitch")


# ---- a line of beams -----------------------------------------------------------------------------------

def beam(whole, g, room=(560.0, 380.0), three: bool = True) -> list[Drawing]:
    """A line of beams: its elevation with its bars pulled out, its sections
    and its stirrups."""
    run = g.of
    marks, d = Marks(), Draft()
    flat = _flattened(run)                # on paper it is as seen from the side
    holds = [replace(h, x=flat(h.x), low=flat(h.x) - (h.x - h.low), high=flat(
        h.x) + (h.high - h.x)) for h in run.holds]
    low = min(flat(s.ends[0]) for s in run.stretches)
    high = max(flat(s.ends[1]) for s in run.stretches)
    low = min([low, *(h.low for h in holds)])
    high = max([high, *(h.high for h in holds)])
    scale = said("scales").get("beams") or fitted(high - low, 0, (
        room[0] - 40, room[1]), (50, 75)) or 75
    k = 1000.0 / scale
    tops, bottoms, rows = [], [], []

    def along(s, p):
        """Where points of a stretch are on the line, seen from its side."""
        a, b = s.member.along
        return flat(s.start) + s.way * ((p[:, 0] - s.member.at[0]) * a + (
            p[:, 1] - s.member.at[1]) * b)
    for s in run.stretches:
        m = s.member
        z0, z1 = m.at[2], m.at[2] + m.rise * m.length
        tall = m.height * math.hypot(1.0, m.rise)
        x0 = flat(s.start)
        x1 = x0 + s.way * m.length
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
    lattice = calc_beam_bars.read_back(run, whole.sets).lattice

    def of_what(row) -> str:
        what = layout_of(row)
        if lattice and (what == "Girders" or row.grade == "CA-60" and any(
                abs(row.diameter - d_) < 1e-6 for d_ in lattice.sizes[1:])
                and what != "Stirrups"):
            return lattice.name
        return tr("skin") if what == "Sides" else ""
    numbers = [(s, row, face((s, row)), marks.of(row, tag=of_what(row)))
               for s, row in rows]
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
    for h in holds:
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
                for b in bars:
                    at_, z = along(s, b.points), b.points[:, 2]
                    mid = (z.max() + z.min()) / 2
                    if mid >= z.max():    # it lies across the beam
                        d.circle(X(float(at_.mean())), Y(mid), .2, HOOP, .1,
                                 HOOP)
                        continue
                    d.line(X(float(at_[z > mid].mean())), Y(z.max()), X(float(
                        at_[z <= mid].mean())), Y(z.min()), HOOP, .18)
                hoops += [(n, some) for some in _zones(xs)]
                continue
            alike: dict = {}
            for b in bars:
                p = _corners(b)
                q = np.column_stack([along(s, p), p[:, 2]])
                d.path([(X(x), Y(z)) for x, z in q], BAR, .28)
                if s.member.rise:         # by itself it lies level
                    w = s.member.local(p)
                    q = np.column_stack([q[0, 0] + s.way * (
                        w[:, 0] - w[0, 0]), w[:, 2]])
                alike.setdefault((round(float(q[:, 0].min()), 2), round(
                    float(q[:, 0].max()), 2)), []).append(q)
            long_[side] += [(n, len(v), v[0]) for v in alike.values()]
    # Those pulled out, over it and under it.
    called: list = []
    if said("pulled"):
        _pulled(d, marks, long_[2], X, k, -past - 5.0, -1, called)
    dims = base + past + 5.0
    _chain(d, run, holds, flat, X, dims, base + past)
    y = dims + 8.0
    lean = [s for s in run.stretches if abs(s.member.rise) > 1e-4]
    for s in lean:                        # and how long it is along itself
        a, b = sorted(flat(v) for v in s.ends)
        d.text((X(a) + X(b)) / 2, y, tr(
            "sloping {p} %: {l} along it", p=num(abs(s.member.rise) * 100),
            l=num(s.member.long * 100)), 1.8, DIM, "center")
    y += 4.0 * bool(lean)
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
            called.append((a, b, at - .9, words, 1.9, HOOP))
        else:
            d.text(mid, at, words, 1.9, HOOP, "center")
    under = y + len(lanes) * 5.0 + 5.0
    if said("pulled"):
        under = _pulled(d, marks, long_[1], X, k, under, 1, called)
    # Its height and the level of its top.
    first = min(bottoms, key=lambda b: min(b[0][0], b[1][0]))
    x = min(first[0][0], first[1][0])
    d.dim((-7, Y(_at(tops, x))), (-7, Y(_at(bottoms, x))), num(
        (_at(tops, x) - _at(bottoms, x)) * 100), -1)
    d.line(X(high) + 3, 0, X(high) + 9, 0, INK, .2)
    d.level(X(high) + 6, 0, _height(highest))
    if lean:                              # and that of its lower end
        x_, z = min((p for t in tops for p in t), key=lambda p: p[1])
        side = -1 if x_ < (low + high) / 2 else 1
        at_ = -14.0 if side < 0 else X(high) + 6
        d.line(at_ - 3, Y(z), at_ + 3, Y(z), INK, .2)
        d.level(at_, Y(z), _height(z))
    cuts = _cuts(run, numbers)
    for c in cuts:
        c["x"] = flat(c["x"])
    size = said("scales").get("section") or (
        20 if max(c["h"] for c in cuts) > .80 else 10)
    bits: list = []
    for name, c in zip("ABCDEFGH", cuts):
        for at in (Y(_at(tops, c["x"])) - 3.6,
                   Y(_at(bottoms, c["x"])) + 3.6):
            d.line(X(c["x"]), at - 1.6, X(c["x"]), at + 1.6, INK, .5)
            d.text(X(c["x"]) + .9, at + .9, name, 2.2, INK, bold=True)
        bit = Draft()
        _heading(bit, 0, 0, tr("Section") + f" {name}-{name}", f"1:{size}")
        _section(bit, marks, 9, 9, c, 1000.0 / size)
        bits.append(bit)
    for n in sorted({n for n, _xs in hoops}):
        s, b = next((s, f[n][0]) for s, _r, _q, f in numbers if n in f)
        p = s.member.local(b.points)[:, 1:]
        if not b.closed or not said("pulled"):
            continue
        bit = Draft()
        _heading(bit, 0, 0, tr("Stirrup") + f" N{n}", f"1:{size}")
        _ring(bit, 5, 9, p, 1000.0 / size, marks.words(
            n, marks.rows[n - 1]["count"], cut=True))
        bits.append(bit)
    if not said("pulled"):
        firsts = {n: bars[0] for *_r, found in numbers
                  for n, bars in found.items()}
        bit = Draft()
        _shapes(bit, 0, 0, [(marks.rows[n - 1], b) for n, b
                            in sorted(firsts.items())])
        bits.append(bit)
    if three and run.holds:
        d3 = _joint(whole, run, [r for _s, r in rows])
        if d3 is not None:
            bit = Draft()
            _heading(bit, 0, 0, d3[1], tr("not to scale"))
            bit.add(d3[0], 4, 7)
            bits.append(bit)
    most = room[0] - 40
    parts = _wrapped(d, [X(flat(s.low + .35 * (s.high - s.low)))
                         for s in run.spans], most, called)
    line, at = None, 0.0
    for bit in bits:                      # what is cut, in rows under it
        x0, _y0, x1, _y1 = bit.bounds
        if line is None or at + x1 - x0 > max(most + 40, 100.0):
            line, at = Draft(), 0.0
            parts.append(line)
        line.add(bit, at - x0, 0)
        at += x1 - x0 + 11
    names = sorted({(round(s.member.width * 100), round(s.member.height
                                                        * 100))
                    for s in run.stretches})
    title = f"{tr('Beam')} {g.name} ({', '.join(f'{num(b)}x{num(h)}' for b, h in names)})"
    pages: list = []
    for part in parts:                    # one under the other, as many as fit
        _x0, y0, _x1, y1 = part.bounds
        if not pages or pages[-1][1] + y1 - y0 + 14 > room[1]:
            pages.append([Draft(), -14.0])
        page = pages[-1]
        page[0].add(part, 0, page[1] + 14 - y0)
        page[1] += y1 - y0 + 14
    out = []
    for i, (page, _y) in enumerate(pages):
        out.append(_drawing(
            (g.kind, g.name, g.storey, i), title + (
                f" · {i + 1}/{len(pages)}" if len(pages) > 1 else ""),
            f"1:{scale} / 1:{size}", page, marks if i == 0 else None,
            [bulk_row(whole, g)] if i == 0 else [], g.pieces))
    return out


def _wrapped(d: Draft, places, most: float, called) -> list[Draft]:
    """A long drawing cut in stretches that fit in ``most``, each to go under
    the one before: at the ``places`` it may be, with its broken edges.
    ``called``: ``(from, to, y, words, height, color)`` of the words of what
    is long, said again where it goes on."""
    x0, _y0, x1, _y1 = d.bounds
    if x1 - x0 <= most + 40:
        return [d]
    ends, at = [], 0.0
    while x1 - at > most:
        fit = [p for p in places if at + .3 * most < p <= at + most]
        at = max(fit) if fit else at + most
        ends.append(at)
    out = []
    for a, b in zip([x0 - 1, *ends], [*ends, x1 + 1]):
        part = Draft()
        part.marks = _clipped(d.marks, a, b)
        for u, v, y, words, height, color in called:
            lo, hi = max(u, a), min(v, b)
            if not a <= (u + v) / 2 < b and hi - lo > text_width(
                    words, height, True) + 2:
                part.text((lo + hi) / 2, y, words, height, color, "center",
                          True)
        _x, y0, _x, y1 = part.bounds
        for x in (a, b):
            if x0 < x < x1:               # it goes on
                part.line(x, y0, x, y1, THIN, .13, "axis")
        whole = Draft()
        whole.add(part, -max(a, x0), 0)
        out.append(whole)
    return out


def _clipped(marks, a: float, b: float) -> list:
    """Strokes between two places across the paper; words by where they
    are."""
    band, out = box(a, -1e5, b, 1e5), []
    for m in marks:
        if m[0] in ("text", "circle"):
            if a <= m[1] < b:
                out.append(m)
            continue
        xs = [p[0] for p in m[1]]
        if min(xs) >= a and max(xs) <= b:
            out.append(m)
            continue
        if max(xs) < a or min(xs) > b:
            continue
        closed = m[0] in ("cut", "hatch") or m[4]
        if closed and len(m[1]) > 2:
            got = Polygon(m[1]).buffer(0).intersection(band)
            out += [[m[0], [[round(x, 3), round(y, 3)] for x, y in
                            g.exterior.coords[:-1]], *m[2:]]
                    for g in shapely.get_parts(got)
                    if g.geom_type == "Polygon"]
        else:
            got = LineString(m[1]).intersection(band)
            out += [[m[0], [[round(x, 3), round(y, 3)] for x, y in
                            g.coords], *m[2:]] for g in shapely.get_parts(got)
                    if g.geom_type == "LineString"]
    return out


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


def _pulled(d: Draft, marks: Marks, some, X, k, y: float, way: int,
            called: list) -> float:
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
        if len(q) > 6:                    # the diagonals of a girder
            d.path(flat, BAR, .35)
            base = min(y_ for _x, y_ in flat)
            d.text((a + b) / 2, base - .9, words, 2.1, BAR, "center", True)
            continue
        _bent_dims(d, flat, q)
        d.text((a + b) / 2, base - .9, words, 2.1, BAR, "center", True)
        called.append((a, b, base - .9, words, 2.1, BAR))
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


def _flattened(run):
    """From along a line, with its slopes, to along its plan."""
    rows = sorted((s.ends[0], s.ends[1], s.member.length / s.member.long)
                  for s in run.stretches)
    knots, at = [], rows[0][0]
    for a, b, part in rows:
        if knots:
            at += a - knots[-1][0]
        knots.append((a, at))
        at += (b - a) * part
        knots.append((b, at))
    xs, ps = zip(*knots)

    def flat(x: float) -> float:
        if x <= xs[0]:
            return ps[0] + x - xs[0]
        if x >= xs[-1]:
            return ps[-1] + x - xs[-1]
        return float(np.interp(x, xs, ps))
    return flat


def _chain(d: Draft, run, holds, flat, X, y: float, start: float) -> None:
    """The widths of what holds a line and what is between them, level."""
    cuts = sorted({round(v, 3) for h in holds if h.kind != "beam"
                   for v in (h.low, h.high)} | {
                       round(flat(v), 3) for s in run.stretches
                       for v in s.ends})
    kept = [cuts[0]]
    for v in cuts[1:]:
        if v - kept[-1] > .02:
            kept.append(v)
    inside = [(h.low - 1e-3, h.high + 1e-3) for h in holds]
    at = np.array([flat(float(v)) for v in run.x])
    kept = [v for v in kept if not any(a + .01 < v < b - .01
                                       for a, b in inside)]
    for a, b in zip(kept, kept[1:]):
        d.dim((X(a), y), (X(b), y), num((b - a) * 100), start)
        if b - a > .8:
            j = int(np.abs(at - (a + b) / 2).argmin())
            d.text((X(a) + X(b)) / 2, y + 3.0,
                   f"{num(run.width[j] * 100)}x{num(run.height[j] * 100)}",
                   1.8, DIM, "center")


def _cuts(run, numbers) -> list[dict]:
    """Where a line is cut, square to it: at the middle of its spans and
    beside what holds it, once for each that is not like another."""
    places = [s.middle for s in run.spans] + [
        v for h in run.holds for v in (h.low - .10, h.high + .10)]
    out, seen = [], set()
    for x in places:
        s = next((s for s in run.stretches if s.ends[0] + .02 < x
                  < s.ends[1] - .02), None)
        if s is None:
            continue
        m = s.member
        bars, rings = [], []
        for own, row, side, found in numbers:
            for n, some in found.items():
                for b in some:
                    p = m.local(b.points)
                    u, v, w = s.start + s.way * p[:, 0], p[:, 1] * s.way, \
                        p[:, 2]
                    if side == 0:
                        ring = np.column_stack([v, w])
                        across = "stitch" in str(row.set.get("partition"))
                        if not b.closed and len(ring) > 5:
                            ring = np.array(column_ties.read(ring, False
                                                             ).points)
                        if own is s and abs(float(u.mean()) - x) < .30 and (
                                b.closed or len(b.points) > 5 or across):
                            rings.append((abs(float(u.mean()) - x), n, ring))
                        continue
                    for i in range(len(u) - 1):
                        if min(u[i], u[i + 1]) < x < max(u[i], u[i + 1]):
                            t = (x - u[i]) / (u[i + 1] - u[i])
                            z = w[i] + t * (w[i + 1] - w[i])
                            bars.append((v[i] + t * (v[i + 1] - v[i]), z, n,
                                         row.diameter))
        near = min((r[0] for r in rings), default=None)
        # Those of a ledge stand at other places than those of the web.
        reach = .15 if m.ledge else .01
        rings = {n: p for far, n, p in sorted(
            rings, key=lambda r: -r[0]) if far <= near + reach} \
            if rings else {}
        key = (round(m.width, 3), round(m.height, 3), tuple(sorted(Counter(
            (n, round(z, 2)) for _v, z, n, _d in bars).items())))
        if key in seen or not bars:
            continue
        seen.add(key)
        out.append({"x": x, "b": m.width, "h": m.height,
                    "bars": bars, "rings": rings, **({"ledge": (
                        m.ledge if s.way > 0 else replace(
                            m.ledge, left=m.ledge.right, right=m.ledge.left)
                        )} if m.ledge else {})})
        if len(out) == 6:
            break
    return out or [{"x": run.spans[0].middle if run.spans else run.x[0],
                    "b": float(run.width[0]), "h": float(run.height[0]),
                    "bars": [], "rings": {}}]


def _section(d: Draft, marks: Marks, x, y, c: dict, k: float) -> tuple:
    """A cut with its bars called by their numbers; how big it is."""
    w, h = c["b"] * k, c["h"] * k
    if c.get("round"):
        d.cut([(x + w / 2 * (1 + math.cos(a)), y + h / 2 * (1 + math.sin(a)))
               for a in (2 * math.pi * i / 48 for i in range(48))])
    elif c.get("ledge"):
        from core import ledge
        s = c["ledge"]
        x += s.right * k                  # seen along it, its right is here
        d.cut([(x + w / 2 + v * k, y + h - z * k) for v, z in ledge.outline(
            c["b"], c["h"], s)])
        d.dim((x - s.right * k, y + h + 11), (x + w + s.left * k, y + h + 11),
              num((c["b"] + s.left + s.right) * 100), y + h + 7)
        d.dim((x + w + s.left * k + 4, y + h - s.deep * k), (
            x + w + s.left * k + 4, y + h), num(s.deep * 100),
            x + w + s.left * k + 1)
    else:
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
        low, high = np.ptp(p[:, 1]) < .01, float(p[:, 1].mean())
        calls.append(((rx, at(0.0, high)[1] if low else y + h / 2),
                      marks.words(n), HOOP))
    for n, some in c.get("ties", {}).items():
        p = max(some, key=lambda p: p[:, 0].max())
        calls.append((at(*p[int(p[:, 0].argmax())]), marks.words(n), HOOP))
    spots = _spread([p[1] for p, _w, _c in calls], 4.6)
    tx = x + w + 7 + (c["ledge"].left * k + 6 if c.get("ledge") else 0.0)
    for (p, words, color), ty in zip(calls, spots):
        d.leader(*p, tx, ty, words, color, 1.9)
    d.dim((x, y + h + 6), (x + w, y + h + 6), ("ø" if c.get("round") else "")
          + num(c["b"] * 100), y + h + 1)
    if not c.get("round"):
        past = c["ledge"].right * k if c.get("ledge") else 0.0
        d.dim((x - past - 5, y), (x - past - 5, y + h), num(c["h"] * 100),
              x - past - 1)
    if c.get("turn") is not None:         # which way is X of the plan
        a = c["turn"]
        at_ = np.array((x - 4.0 if c.get("round") else x - 10.5, y + h + 5))
        for words, to in (("X", (math.cos(a), math.sin(a))),
                          ("Y", (-math.sin(a), math.cos(a)))):
            # Out of the plan into the section, and down on the paper.
            v = np.array((to[0], -to[1]))
            d.line(*at_, *(at_ + v * 4), THIN, .2)
            d.text(*(at_ + v * 5.6 + (0, .6)), words, 1.5, THIN, "center")
    wide = max((text_width(w_, 1.9) for _p, w_, _c in calls), default=0.0)
    return tx - x + 2 + wide, h + 10 + 5 * bool(c.get("ledge"))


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
    scale = next((s for s in scales_of("columns", (25, 50, 75)) if max(
        k.member.height for k in lifts) * 1000 / s <= room[1] - 40), 100)
    k = 1000.0 / scale
    parts, tall = [[]], 0.0
    for lift in lifts:                    # as many as fit one over another
        high = lift.member.height * k
        if parts[-1] and tall + high > room[1] - 40:
            parts.append([])
            tall = 0.0
        parts[-1].append(lift)
        tall += high
    names = " = ".join(o.name for o in groups)
    short = names if len(groups) <= 4 else tr(
        "{a} and {n} more alike", a=groups[0].name, n=len(groups) - 1)
    marks = Marks()
    for p, some in enumerate(parts):
        before = [dict(r) for r in marks.rows]
        d = Draft()
        firsts = _stack(d, whole, some, marks, k, three,
                        parts[p - 1][-1] if p else None,
                        parts[p + 1][0] if p + 1 < len(parts) else None)
        rows = []
        for r in marks.rows:              # what this part adds
            old = next((b for b in before if b["n"] == r["n"]), None)
            new = {**r, "count": r["count"] - (old["count"] if old else 0),
                   "total": r["total"] - (old["total"] if old else 0)}
            if new["count"]:
                rows.append({**new, "count": new["count"] * len(groups),
                             "total": new["total"] * len(groups)})
        if not said("pulled"):
            _x0, y0, x1, _y1 = d.bounds
            _shapes(d, x1 + 8, y0, [(r, firsts[r["n"]]) for r in rows])
        sizes = sorted({tuple(round(v * 100, 1) for v in lift.size)
                        for lift in some})
        text = ", ".join(f"ø{num(a)}" if some[0].member.round
                         else f"{num(a)}x{num(b)}" for a, b in sizes)
        title = f"{tr('Structural column')} {short} ({text})" + (
            f" · {p + 1}/{len(parts)}" if len(parts) > 1 else "")
        if short != names:                # all of them, under it
            x0, _y0, x1, y1 = d.bounds
            for i, words in enumerate(wrapped(names, 2.0, max(
                    x1 - x0, 100.0))):
                d.text(x0, y1 + 6 + 3.4 * i, words, 2.0, INK, bold=True)
        amounts = [(short, some[0].concrete.grade, *(
            len(groups) * sum(v) for v in zip(*map(lift_bulk, some))))]
        got = _drawing((g.kind, g.name, "", p), title, f"1:{scale} / 1:10",
                       d, None, amounts, tuple(n for o in groups
                                               for n in o.pieces))
        got.steel = rows
        out.append(got)
    return out


def _stack(d: Draft, whole, lifts, marks: Marks, k: float, three,
           under=None, over=None) -> dict:
    """One lift on another, and the first bar of each number of them; ``under`` and ``over`` are those that come before
    and after them on other drawings, whose laps are seen on both."""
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
        # Those that come through from below are in its section alone.
        for s in whole.lent.get(lift.piece, ()):
            by: dict = {}
            for b in s.bars:
                by.setdefault(marks.named(s, b), []).append(b)
            here += [(n, s, some) for n, some in by.items() if n]
        own = _column_cut(m, here)
        key = (tuple(round(v, 3) for v in lift.size), tuple(sorted((
            n, round(x_, 2), round(y_, 2)) for x_, y_, n, _d in own["bars"])),
               tuple(sorted(own["rings"])), tuple(sorted(own["ties"])))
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
            if not said("pulled"):        # in a table, by their shape
                ends.append((z0, z1, x))
                continue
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
    if under is not None:                 # what comes up from the drawing below
        z = lifts[0].member.z[0]
        tips = []
        for s in whole.sets.get(under.piece, ()):
            for b in () if _tied(s) else s.bars:
                high = float(b.points[:, 2].max())
                if z + .1 < high < z + lifts[0].member.height * .7:
                    u = float(lifts[0].member.local(b.points)[
                        int(b.points[:, 2].argmax()), 0]) * k
                    d.line(u, Y(z), u, Y(high), BAR, .3, "dash")
                    tips.append(high)
        if tips:
            ends.append((z - 1.0, max(tips), 0.0))
    for lift in [*(lifts if under is not None else lifts[1:]), *(
            [over] if over is not None else [])]:   # the laps over each floor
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
            if n in known or not _tied(s) or not said("pulled"):
                continue
            known.add(n)
            p = lift.member.local(bars[0].points)[:, :2]
            wide_, high_ = (np.ptp(p, axis=0) * scale)
            if y + high_ + 16 > limit and y > 6.0:
                x, y = right + 8, 6.0
            words = marks.words(n, marks.rows[n - 1]["count"], cut=True)
            _heading(d, x, y, (tr("Stirrup") if bars[0].closed else tr(
                "Cross tie")) + f" N{n}", f"1:{size}")
            if bars[0].closed:
                got = _ring(d, x + 5, y + 9, p, scale, words)
            else:
                q = (p - p.min(0)) * scale
                q[:, 1] = q[:, 1].max() - q[:, 1]
                q = q + (x + 7, y + 9)
                d.path(q, HOOP, .45)
                # Its hooks go round a bar at each end.
                v = (q[-1] - q[0]) / max(float(np.hypot(*(q[-1] - q[0]))),
                                         1e-9)
                w = np.array((-v[1], v[0]))
                w = w if w[1] > 1e-6 or abs(w[1]) < 1e-6 and w[0] > 0 else -w
                for end, way_ in ((q[0], v), (q[-1], -v)):
                    d.path([end, end + w * 1.4, end + w * 1.4 + way_ * max(
                        .05 * scale, 2.0)], HOOP, .45)
                d.text(*((q[0] + q[-1]) / 2 - w * 1.0), num(float(np.hypot(
                    *(p[-1] - p[0]))) * 100), 1.8, DIM, "center",
                    angle=(math.degrees(math.atan2(v[1], v[0])) + 90) % 180
                    - 90)
                d.text(x + 5, y + 15 + high_, words, 2.0, HOOP)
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
    return {n: bars[0] for _lift, here in sections for n, _s, bars in here}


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
    return {"b": w, "h": h, "bars": bars, "rings": rings, "ties": ties,
            "round": bool(m.round), "turn": _turn(m)}


def _turn(m) -> float:
    """Where X of the plan is seen from the sides of a column, radians."""
    o = np.array([[*m.at[:2], m.z[0]], [m.at[0] + 1, m.at[1], m.z[0]]])
    p = m.local(o)
    return math.atan2(float(p[1, 1] - p[0, 1]), float(p[1, 0] - p[0, 0]))


def _stands(m, s) -> tuple:
    """Where each bar of a set is in a column, to the centimetre."""
    return tuple(sorted(tuple(np.round((m.local(b.points) + 1e-4) * 100)
                              .astype(int).ravel().tolist())
                        for b in s.bars))


def alike(whole, groups) -> list[list]:
    """The stacks with the same sizes, heights and bars, together."""
    out: dict = {}
    for g in groups:
        rows = []
        for lift in g.of:
            m = lift.member
            rows.append((tuple(round(v, 3) for v in m.size), bool(m.round),
                         round(math.degrees(m.turn)) % 180,
                         tuple(round(v, 2) for v in m.z), lift.concrete.grade,
                         tuple(sorted((s.grade, round(s.diameter, 4), _stands(
                             m, s)) for s in whole.sets.get(m.id, ())))))
        out.setdefault(tuple(rows), []).append(g)
    return list(out.values())


# ---- floors -------------------------------------------------------------------------------------------------

def _rings(shape) -> list:
    """The outlines of a shape, holes and all."""
    return [np.array(r.coords)[:, :2] for g in shapely.get_parts(shape)
            if g.geom_type == "Polygon" for r in (g.exterior, *g.interiors)]


class _Plan:
    """A plan of a storey on paper."""

    def __init__(self, whole, s, st, shape, room, kind: str = "forms",
                 below: bool = False) -> None:
        self.whole, self.s, self.st = whole, s, st
        x0, y0, x1, y1 = shape.bounds
        self.scale = fitted(x1 - x0, y1 - y0, (room[0] - 50, room[1] - 50),
                            scales_of(kind, (50, 75, 100, 125, 150, 200,
                                             250))) or 500
        self.k = 1000.0 / self.scale
        #: Seen from under it, left and right change places.
        self.below = below
        self.x0, self.x1, self.y1 = x0, x1, y1
        self.w, self.h = (x1 - x0) * self.k, (y1 - y0) * self.k
        self.d = Draft()

    def at(self, p) -> tuple:
        x = self.x1 - float(p[0]) if self.below else float(p[0]) - self.x0
        return x * self.k, (self.y1 - float(p[1])) * self.k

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
                x = max(self.at(q)[0] for q in ring)
                self.d.text(x + .8, y - .6, names.get(c.id, ""), 2.0, INK,
                            bold=True, backed=True)
        return out

    def masks(self, shape) -> None:
        """The drawings laid under the storey, as far as 1 m around it."""
        from core import drawing_masks
        room = box(*shape.bounds).buffer(1.0, join_style="mitre")
        for rows in drawing_masks.lines(self.whole.scene, self.st.level):
            got = shapely.intersection(shapely.linestrings(rows), room)
            for g in shapely.get_parts(got[~shapely.is_empty(got)]):
                if g.geom_type == "LineString":
                    self.d.line(*self.at(g.coords[0]), *self.at(
                        g.coords[-1]), MASK, .1)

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

    def bubbles(self, xs, ys) -> None:
        """The axes of the columns across the plan, each with its name in a
        circle: numbers from left to right, letters from the top down."""
        def out(places) -> list:
            """How far out each circle is: by turns where they would lie one
            on the other."""
            far: list = []
            for k, u in enumerate(places):
                far.append(25.0 if not k or abs(u - places[k - 1]) > 8.5
                           or far[-1] > 25 else 34.0)
            return far
        at = [self.at((x, 0))[0] for x in _near(xs)]
        for k, (u, far) in enumerate(zip(at, out(at))):
            self.d.line(u, 4 - far, u, self.h + 4, THIN, .1, "axis")
            self.d.circle(u, -far, 4.0, INK, .25, "#ffffff")
            self.d.text(u, 1.1 - far, str(k + 1), 3.0, INK, "center", True)
        at = [self.at((0, y))[1] for y in reversed(_near(ys))]
        for k, (v, far) in enumerate(zip(at, out(at))):
            self.d.line(4 - far, v, self.w + 4, v, THIN, .1, "axis")
            self.d.circle(-far, v, 4.0, INK, .25, "#ffffff")
            self.d.text(-far, v + 1.1, chr(65 + k % 26), 3.0, INK, "center",
                        True)

    def hollows(self) -> dict:
        """The holes of the forms of the slabs with ribs, as they are in the
        model, seen from under: ``{panel: how many}``."""
        out: dict = {}
        link = getattr(self.whole.scene, "bim", None)
        for x in self.s.panels:
            if x.storey != self.st.key or x.slab.system is None \
                    or link is None:
                continue
            shown = link.shown.get(link.id_of(x.slab.id))
            for ring in _hollows(shown.group) if shown is not None else ():
                if x.area.buffer(.02).contains(Polygon(ring).centroid):
                    self.ring(ring, THIN, .13)
                    out[x.name] = out.get(x.name, 0) + 1
        return out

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


def _hollows(group) -> list:
    """The top of each hole under a slab with ribs: the faces that look down
    above its bottom."""
    move = group.xform
    rows = []
    for face in group.mesh.faces:
        p = np.array([(v.position.x(), v.position.y(), v.position.z())
                      for v in face.loop])
        if move is not None:
            m = np.array(move.copyDataTo()).reshape(4, 4)
            p = p @ m[:3, :3].T + m[:3, 3]
        if np.ptp(p[:, 2]) > .002:
            continue
        n = np.cross(p[1] - p[0], p[2] - p[1])
        rows.append((p, float(n[2])))
    if not rows:
        return []
    low = min(float(p[0, 2]) for p, _n in rows)
    high = max(float(p[0, 2]) for p, _n in rows)
    return [p[:, :2] for p, _n in rows
            if low + .03 < p[0, 2] < high - .01]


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
    p = _Plan(whole, s, st, shape, room, below=said("below"))
    d = p.d
    holes = [h for x in s.panels if x.storey == st.key
             for h in x.slab.outline.interiors]
    if said("mask"):
        p.masks(shape)
    p.bubbles(*([c.at[k] for c in s.read.columns if c.z[0] - .10 < st.z
                 <= c.z[1] + .10] for k in (0, 1)))
    hollow = p.hollows()
    p.edges()
    beams = p.beams()
    for h in holes:
        ring = [p.at(q) for q in h.coords]
        d.path(ring, INK, .3, True)
        x0, y0 = np.min(ring, 0)
        x1, y1 = np.max(ring, 0)
        d.line(x0, y0, x1, y1, INK, .13)
        d.line(x0, y1, x1, y0, INK, .13)
        # How big it is, and how far from the first corner of its slab.
        a, b_, c_, e_ = h.bounds
        around = next((x.area.bounds for x in s.panels if x.storey == st.key
                       and x.slab.outline.interiors and x.area.buffer(
                           .05).intersects(Polygon(h))), shape.bounds)
        for u, v, at_, words in (
                ((x0, y1 + 3), (x1, y1 + 3), y1 + .6, c_ - a),
                ((p.at((around[0], 0))[0], y1 + 3), (x0, y1 + 3), None,
                 a - around[0])):
            if words > .02:
                d.dim(u, v, num(words * 100), at_, height=1.6)
        for u, v, at_, words in (
                ((x0 - 3, y0), (x0 - 3, y1), x0 - .6, e_ - b_),
                ((x0 - 3, y1), (x0 - 3, p.at((0, around[1]))[1]), None,
                 b_ - around[1])):
            if words > .02:
                d.dim(u, v, num(words * 100), at_, height=1.6)
    columns = p.columns("#ffffff")
    for c in columns:
        ring = [p.at(q) for q in c.outline().exterior.coords]
        _fate(d, ring, _goes(s, st, c))
    spots = [Point(c.at) for c in columns]
    for x in s.panels:
        if x.storey != st.key:
            continue
        c = x.area.representative_point()
        if any(c.distance(q) < .4 for q in spots):
            c = x.area.centroid
        u, v = p.at((c.x, c.y))
        d.text(u, v - 1, x.name, 2.6, INK, "center", True, backed=True)
        d.text(u, v + 2.6, f"h={num(x.slab.thickness * 100)}", 2.0, INK,
               "center", backed=True)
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
    for name, axis, place in planes(s):   # where it is cut
        x0, y0, x1, y1 = shape.bounds
        ends = ((x0, place), (x1, place)) if axis == 0 else (
            (place, y0), (place, y1))
        if p.below and axis == 0:
            ends = ends[::-1]
        if not (y0 < place < y1 if axis == 0 else x0 < place < x1):
            continue
        to = 1 if p.below else -1         # which way the cut looks
        for (u, v), out in zip(map(p.at, ends), (-1, 1)):
            if axis == 0:
                d.line(u + out * 2, v, u + out * 7, v, INK, .5)
                d.path([(u + out * 7, v), (u + out * 7, v - 3), (
                    u + out * 7 - .8, v - 1.6)], INK, .25)
                d.text(u + out * 5, v + 3.2, name, 2.6, INK, "center", True)
            else:
                d.line(u, v - out * 2, u, v - out * 7, INK, .5)
                d.path([(u, v - out * 7), (u + to * 3, v - out * 7), (
                    u + to * 1.6, v - out * 7 - .8)], INK, .25)
                d.text(u - to * 2.6, v - out * 4.5 + 1, name, 2.6, INK, "center",
                       True)
    d.level(p.w + 14, 4, _height(st.z))
    names = s.names()
    first = {names.get(c.id, ""): c for c in sorted(
        columns, key=lambda c: -c.z[0])}
    where = said("coordinates")
    rows = [[name, f"ø{num(c.section.size[0] * 100)}"
             if c.round else "x".join(num(v * 100) for v in c.section.size),
             *([num(c.at[0], 3), num(c.at[1], 3)] if where else ())]
            for name, c in sorted(first.items(), key=lambda r: _order(
                r[0]))]
    below = 14.0
    if rows:
        below = d.table(p.w + 8, 14, tr("Structural columns").upper(), [
            tr("Name"), tr("Size (cm)"), *(["X (m)", "Y (m)"]
                                           if where else ())], rows, [
            20, 24, *([18, 18] if where else ())]) + 4
        for fate, words in (("on", "goes on"), ("ends", "ends here"),
                            ("begins", "begins here")):
            if any(_goes(s, st, c) == fate for c in columns):
                u = p.w + 8
                ring = [(u, below), (u + 6, below), (u + 6, below + 3), (
                    u, below + 3)]
                d.path(ring, INK, .35, True, "#ffffff")
                _fate(d, ring, fate)
                d.text(u + 8, below + 2.4, tr(words), 2.0, INK)
                below += 5
    _of_slabs(whole, s, st, p, hollow, below + 5)
    return [_drawing(("forms", st.name, st.key, 0), tr(
        "Formwork of {storey}", storey=st.name) + (
            f", {tr('seen from below')}" if p.below else ""),
        f"1:{p.scale}", d)]


def _goes(s, st, c) -> str:
    """Whether a column of a storey goes ``on`` up, ``ends`` or ``begins``
    there."""
    def meets(o, z) -> bool:
        return o is not c and abs(z - st.z) < .30 and o.outline().intersects(
            c.outline())
    if c.z[1] > st.z + .30:
        return "on" if c.z[0] < st.z - .30 or any(
            meets(o, o.z[1]) for o in s.read.columns) else "begins"
    return "on" if any(meets(o, o.z[0]) for o in s.read.columns) else "ends"


def _fate(d: Draft, ring, fate: str) -> None:
    if fate == "on":
        d.hatch(ring, INK, .8)
    else:
        d.line(*ring[0], *ring[2], INK, .13)
        if fate == "begins":
            d.line(*ring[1], *ring[3], INK, .13)


def _of_slabs(whole, s, st, p, hollow: dict, y: float) -> None:
    """The slabs of a storey: how thick, the loads they are for, the camber
    of their forms; and the ribs of those that have them."""
    sags = {}
    for g in whole.groups:
        if g.kind == "slabs" and g.storey == st.key and g.of is not None:
            found = whole.known(g)
            sags = getattr(getattr(found, "verdict", None), "sags", {}) or {}
    rows, ribs = [], []
    for x in s.panels:
        if x.storey != st.key:
            continue
        on = [o for q, _part, o in s.on.get(st.key, ()) if q.id == x.id and o]
        camber = (sags.get(x.name) or {}).get("camber")
        rows.append([x.name, num(x.slab.thickness * 100), num(
            x.slab.weight + (on[0].finish if on else x.slab.laid), 2), num(
                max(o.q for o in on), 2) if on else "—", "—" if camber is None
            else num(camber * 1000)])
        sys_ = x.slab.system
        if sys_ is not None:
            words = tr("Ribs {rib} cm wide, {pitch} cm from axis to axis, "
                       "under {top} cm of topping", rib=num(
                           sys_["rib"] * 100), pitch=num(
                               sys_["spacing"] * 100), top=num(
                                   sys_["topping"] * 100))
            if sys_.get("solid_column") or sys_.get("solid_edge"):
                words += "; " + tr(
                    "solid {a} cm round the columns and {b} cm along the "
                    "beams", a=num((sys_.get("solid_column") or 0) * 100),
                    b=num((sys_.get("solid_edge") or 0) * 100))
            if words not in ribs:
                ribs.append(words)
    if not rows:
        return
    y = p.d.table(p.w + 8, y, tr("Slabs").upper(), [
        tr("Name"), "h (cm)", "g (kN/m²)", "q (kN/m²)", tr("Camber (mm)")],
        sorted(rows, key=lambda r: _order(r[0])), [16, 15, 20, 20, 24]) + 4
    for words in ribs:
        for line in wrapped(words + ".", 2.0, 92):
            p.d.text(p.w + 8, y, line, 2.0, INK)
            y += 3.6


# ---- the formwork cut ---------------------------------------------------------------------

def planes(s) -> list[tuple]:
    """Where the structure is cut, along X and along Y of the plan: ``(name,
    axis, place)``. Beside the row of columns nearest to its middle, so that
    their foundations are cut and they are seen."""
    columns = s.read.columns
    out = []
    for name, axis in (("A", 0), ("B", 1)):
        other = 1 - axis
        if columns:
            at = [c.at[other] for c in columns]
            middle = (min(at) + max(at)) / 2
            rows: dict = {}
            for c in columns:
                rows.setdefault(round(c.at[other], 1), []).append(c)
            _k, row = min(rows.items(), key=lambda r: (abs(
                r[0] - middle) - .3 * len(r[1]), -r[0]))
            box = unary_union([c.outline() for c in row]).bounds
            place = box[other] - .05      # before it, and looking at it
        elif s.shells:
            box = unary_union([Point(p) for w in s.shells for p in (
                w.a, w.b)]).bounds
            place = (box[other] + box[other + 2]) / 2
        else:
            continue
        out.append((name, axis, float(place)))
    return out


def sections(whole, s, room=(560.0, 380.0)) -> list[Drawing]:
    """The structure cut along and across: the concrete that is cut, what is
    seen beyond, the ground, the heights and the sizes."""
    out = []
    for name, axis, place in planes(s):
        got = _cut_through(whole, s, axis, place)
        if not got["cut"]:
            continue
        out.append(_sectioned(whole, s, name, got, room))
    return out


def _through(shape, axis: int, place: float) -> list:
    """Where a shape in plan is cut: ``(from, to)`` along the plane."""
    x0, y0, x1, y1 = shape.bounds
    line = LineString([(x0 - 1, place), (x1 + 1, place)]) if axis == 0 \
        else LineString([(place, y0 - 1), (place, y1 + 1)])
    return [(g.bounds[axis], g.bounds[axis + 2]) for g in shapely.get_parts(
        line.intersection(shape)) if g.length > 1e-3]


def _cut_through(whole, s, axis: int, place: float) -> dict:
    """What a plane cuts and what is beyond it, ``(u, z)`` outlines."""
    cut, seen, words, bases, shafts = [], [], [], [], []
    names = {k: whole.called.get(v, v) for k, v in s.names().items()}

    def spot(u) -> tuple:
        return (u, place) if axis == 0 else (place, u)

    def on(z0, z1, u0, u1) -> Polygon:
        return Polygon([(u0, z0), (u1, z0), (u1, z1), (u0, z1)])
    for p in s.read.slabs:
        called = [x.name for x in s.panels if x.piece == p.id]
        for u0, u1 in _through(p.outline, axis, place):
            z0, z1 = (p.z(*spot(u)) for u in (u0, u1))
            h, deep = p.thickness, p.thickness
            of = p.system or {}
            ribs = p.one_way and of.get("rib") and of.get("spacing")
            if ribs:
                lean = abs(math.cos(math.radians(p.span) - (
                    0 if axis == 0 else math.pi / 2)))
                ribs = lean < .9
                if ribs:                  # its ribs go through the plane
                    deep = max(of.get("topping") or .04, .02)
                    step = of["spacing"] / math.sqrt(1 - lean ** 2)
                    u = u0 + step / 2
                    while u < u1:
                        z = z0 + (z1 - z0) * (u - u0) / (u1 - u0)
                        cut.append(on(z - h, z - deep + .001, u - of[
                            "rib"] / 2, u + of["rib"] / 2))
                        u += step
            cut.append(Polygon([(u0, z0 - deep), (u1, z1 - deep), (u1, z1), (
                u0, z0)]))
            panel = next((x.name for x in s.panels if x.piece == p.id
                          and _through(x.area, axis, place)), None) or (
                              called[0] if called else "")
            panel = whole.called.get(panel, panel)
            words.append(("slab", (u0 + u1) / 2, max(z0, z1),
                          f"{panel}  h={num(h * 100)}".strip()))
    for b in s.read.beams:
        wide, high = b.section.size
        plan = LineString(b.path).buffer(wide / 2, cap_style="flat")
        long = LineString(b.path)

        def top(u, long=long, b=b) -> float:
            t = long.project(Point(spot(u)), normalized=True)
            return b.z[0] + (b.z[1] - b.z[0]) * t
        for u0, u1 in _through(plan, axis, place):
            z0, z1 = top(u0), top(u1)
            cut.append(Polygon([(u0, z0 - high), (u1, z1 - high), (u1, z1), (
                u0, z0)]))
            if u1 - u0 < 2.5 * wide:
                words.append(("beam", u0, min(z0, z1) - high, names.get(
                    b.id, "")))
        # Those that go along it, right behind.
        x0, y0, x1, y1 = plan.bounds
        far = (y0 if axis == 0 else x0) - place
        if 0 <= far < .60 and (x1 - x0 > y1 - y0) == (axis == 0):
            u0, u1 = (x0, x1) if axis == 0 else (y0, y1)
            z0, z1 = top(u0), top(u1)
            seen.append((far, Polygon([(u0, z0 - high), (u1, z1 - high), (
                u1, z1), (u0, z0)]), names.get(b.id, ""), "beam"))
    for c in s.read.columns:
        shape = c.outline()
        for u0, u1 in _through(shape, axis, place):
            cut.append(on(*c.z, u0, u1))
        x0, y0, x1, y1 = shape.bounds
        far = (y0 if axis == 0 else x0) - place
        if 0 <= far < 1.0:
            u0, u1 = (x0, x1) if axis == 0 else (y0, y1)
            seen.append((far, on(*c.z, u0, u1), names.get(c.id, ""),
                         "column"))
    earth: list = []
    for w in s.shells:
        plan = LineString([w.a, w.b]).buffer(w.thickness / 2,
                                             cap_style="flat")
        for u0, u1 in _through(plan, axis, place):
            solid = on(*w.z, u0, u1)
            for (a, e), (z0, z1) in w.holes:
                q = Polygon([np.array(w.a) + w.way * t + w.left * v
                             for t, v in ((a, -1), (e, -1), (e, 1), (a, 1))])
                if _through(q, axis, place):
                    solid = solid.difference(on(w.z[0] + z0, w.z[0] + z1,
                                                u0 - .1, u1 + .1))
            cut.append(solid)
            words.append(("wall", u1, (w.z[0] + w.z[1]) / 2,
                          f"{w.name}  e={num(w.thickness * 100)}"))
            for x in w.against:
                if x["kind"] == "earth":
                    way = w.left if x["side"] == "left" else -w.left
                    earth.append(((u0 + u1) / 2, float(way[axis]) > 0, max(
                        o["top"] for o in x["loads"])))
    for g in whole.groups:
        if g.kind != "footings" or g.of is None:
            continue
        b = g.of
        rings, _way, _sides = outlines(g)
        main = Polygon(rings[0])
        if getattr(b, "kind", "") == "caisson":
            if _through(main, axis, place):   # whole, as it is seen
                x = b.piles[0]
                u0, u1 = (x.at[axis] + v * x.size / 2 for v in (-1, 1))
                cut.append(on(b.z[0], b.z[1], u0, u1))
                shafts.append(b.z[0])
                words.append(("base", u0, b.z[1], f"{g.name} ø"
                              f"{num(x.size * 100)}"))
            continue
        for u0, u1 in _through(main, axis, place):
            low, edge = b.z[0], min(getattr(b, "edge", b.h), b.h)
            flat = getattr(b, "flat", None)
            t = _through(flat, axis, place) if flat is not None else ()
            a, e = t[0] if t else (u0, u1)
            up = b.z[1] if t or flat is None else low + edge
            cut.append(Polygon([(u0, low), (u1, low), (u1, low + edge), (
                e, up), (a, up), (u0, low + edge)]).buffer(0))
            bases.append((u0, u1, low, b.z[1]))
            words.append(("base", u0, b.z[1], g.name))
        for shape, x in _straps(b):
            for u0, u1 in _through(shape, axis, place):
                cut.append(on(b.z[1] - x[4], b.z[1], u0, u1))
        for x in b.piles if getattr(b, "kind", "") != "caisson" else ():
            c, far = x.at[axis], x.at[1 - axis] + x.size / 2 - place
            if far >= 0:
                seen.append((far, on(max(x.z[0], b.z[0] - 1.5), x.z[1], c
                                     - x.size / 2, c + x.size / 2), "",
                             "pile"))
    return {"cut": cut, "seen": seen, "words": words, "bases": bases,
            "earth": earth, "shafts": shafts}


def _sectioned(whole, s, name: str, got: dict, room) -> Drawing:
    solid = unary_union([c.buffer(.0005, join_style=2) for c in got["cut"]])
    every = [solid, *(q[1] for q in got["seen"])]
    x0 = min(q.bounds[0] for q in every)
    x1 = max(q.bounds[2] for q in every)
    ground = calc_footings._ground(s)
    low = min(min(q.bounds[1] for q in every), ground) - .50
    ends = None
    if got["shafts"]:                       # a shaft is not drawn all down
        ends = min([ground, *(b_[2] for b_ in got["bases"])]) - 1.5
        if low < ends - .5:
            low = ends - .30
            solid = solid.intersection(box(x0 - 9, ends, x1 + 9, 1e4))
        else:
            ends = None
    high = max(q.bounds[3] for q in every)
    out_ = max((e[2] for e in got["earth"]), default=ground)
    scale = fitted(x1 - x0 + 3.0, high - low, (room[0] - 50, room[1] - 45),
                   scales_of("cuts", (50, 75, 100, 125, 150, 200, 250))
                   ) or 500
    k = 1000.0 / scale
    d = Draft()

    def at(p) -> tuple:
        return (float(p[0]) - x0) * k, (high - float(p[1])) * k
    # The ground: up to the walls that hold it, and under what is within.
    side = 1.2
    left = [e for e in got["earth"] if not e[1]]
    right = [e for e in got["earth"] if e[1]]
    a = min((e[0] for e in left), default=None)
    b = max((e[0] for e in right), default=None)
    line = [(x0 - side, max((e[2] for e in left), default=out_ if right
                            else ground))]
    if a is not None:
        line += [(a, line[0][1]), (a, s.foot)]
    end = max((e[2] for e in right), default=out_ if left else ground)
    if left or right:
        if a is None:
            line = [(x0 - side, s.foot)]
        if b is not None:
            line += [(b, s.foot), (b, end), (x1 + side, end)]
        else:
            line += [(x1 + side, s.foot)]
    else:
        line.append((x1 + side, ground))
    soil = Polygon([*line, (x1 + side, low), (x0 - side, low)]).buffer(0)
    soil = soil.difference(solid)
    for g in shapely.get_parts(soil):
        if g.geom_type != "Polygon" or g.area < 1e-3:
            continue
        ring = [at(q) for q in g.exterior.coords]
        d.path(ring, EARTH, .05, True, EARTH)
        marks = Draft()
        marks.hatch(ring, SOIL, 9.0)
        for m in marks.marks:             # a few strokes of it, not all
            from core.drafting import strokes
            for i, (p, q) in enumerate(strokes(m)):
                p, q = np.array(p), np.array(q)
                long = float(np.hypot(*(q - p)))
                t = 2.0 + (i * 3.7) % 5
                while t + 2 < long:
                    v = (q - p) / long
                    for o in (0, .9, 1.8):
                        c = p + v * t + (o, 0)
                        d.line(*c, *(c + v * 1.8), SOIL, .1)
                    t += 14.0
    d.path([at(p) for p in line], SOIL, .35)
    for _far, q, words, kind in sorted(got["seen"], key=lambda r: -r[0]):
        rest = q.difference(solid)
        for g in shapely.get_parts(rest):
            if g.geom_type == "Polygon" and g.area > 1e-4:
                d.path([at(v) for v in g.exterior.coords], THIN, .18, True,
                       "#eceff1")
        if words and kind == "column" and not rest.is_empty:
            c = max(shapely.get_parts(rest), key=lambda g: g.area
                    ).representative_point()
            d.text(*at((c.x, c.y)), words, 2.2, INK, "center", True)
    for ring in _rings(solid):
        d.cut([at(p) for p in ring], width=.5)
    for g in shapely.get_parts(solid.intersection(LineString([(
            x0 - 9, ends + .001), (x1 + 9, ends + .001)]))) if ends else ():
        if g.length > .05:
            d.line(*at((g.bounds[0], ends)), *at((g.bounds[2], ends)),
                   "#cfd3d6", .7)
            d.broken(at((g.bounds[0], ends)), at((g.bounds[2], ends)))
    for hole in (r for g in shapely.get_parts(solid) for r in g.interiors):
        d.path([at(p) for p in hole.coords], INK, .5, True, "#ffffff")
        for _far, q, words, kind in got["seen"]:
            part = q.intersection(Polygon(hole))
            for g in shapely.get_parts(part):
                if g.geom_type == "Polygon" and g.area > 1e-4:
                    d.path([at(v) for v in g.exterior.coords], THIN, .18,
                           True, "#eceff1")
            c = part.representative_point() if part.area > 1e-3 else None
            if words and c is not None and kind == "column":
                d.text(*at((c.x, c.y)), words, 2.2, INK, "center", True)
    said = set()
    for kind, u, z, words in got["words"]:
        if not words or (kind, words, round(z, 1)) in said:
            continue
        said.add((kind, words, round(z, 1)))
        x, y = at((u, z))
        if kind == "slab":
            d.text(x, y - 1.4, words, 2.2, INK, "center", True, backed=True)
        elif kind == "beam":
            d.text(x - 1, y + 3.2, words, 2.0, INK, "right", True)
        elif kind == "wall":
            d.text(x + 3.6, y, words, 2.0, INK, "center", True, -90)
        else:
            d.text(x - 1, y - 1.0, words, 2.0, INK, "right", True,
                   backed=True)
    # The heights at its right, from storey to storey and what is founded.
    edge = (x1 - x0 + side) * k + 4
    floors = [(st.z, st.name) for st in s.storeys if not st.alone]
    feet = _near([b_[2] for b_ in got["bases"]], .05)
    for z, words in [*floors, *([(s.foot, "")] if not any(
            abs(z - s.foot) < .05 for z, _w in floors) else [])]:
        y = at((0, z))[1]
        d.line(edge, y, edge + 9, y, INK, .2)
        d.level(edge + 3, y, _height(z), words)
    zs = _near([*(z for z, _w in floors), s.foot, *feet[:1]], .05)
    for z0, z1 in zip(zs, zs[1:]):
        d.dim((edge - 2.5, at((0, z1))[1]), (edge - 2.5, at((0, z0))[1]),
              num((z1 - z0) * 100), edge - 6)
    # And how far apart what stands is, over it and under it.
    faces = _near([v for f, q, _w, kind in got["seen"] if kind == "column"
                   for v in (q.bounds[0], q.bounds[2])], .01)
    for u, v in zip(faces, faces[1:]):
        d.dim((at((u, 0))[0], -9), (at((v, 0))[0], -9), num((v - u) * 100),
              -3)
    if len(faces) > 2:
        d.dim((at((faces[0], 0))[0], -15), (at((faces[-1], 0))[0], -15), num(
            (faces[-1] - faces[0]) * 100), -10)
    under = at((0, low))[1] + 6
    for u, v, z, _top in sorted(set(got["bases"])):
        d.dim((at((u, 0))[0], under), (at((v, 0))[0], under), num((
            v - u) * 100), at((0, z))[1] + 1)
    return _drawing(("cuts", name, "", 0), tr(
        "Formwork section {a}-{a}", a=name), f"1:{scale}", d)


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
    # Square to them, where all of them are: those at the ends may be shorter
    # or begin elsewhere.
    reach = [(float((x.points[:, :2] @ way).min()), float((x.points[
        :, :2] @ way).max())) for x in bars]
    lo, hi = max(r[0] for r in reach), min(r[1] for r in reach)
    own = float(mids[k] @ way)
    if hi - lo < .05:
        lo = hi = own
    first, last = (float(mids[order[i]] @ beside) for i in (0, -1))

    def across(t) -> tuple:
        return tuple(np.array(at(way * t + beside * v)) for v in (
            first, last, float(mids[k] @ beside)))
    spots = [lo + (hi - lo) * f for f in (.5, .82, .18, .7, .3, .92, .08)]
    a, e, middle = across(min(spots, key=lambda t: (sum(_overlap((
        *np.minimum(*across(t)[:2]), *(np.maximum(*across(t)[:2]) + .3)), o)
        for o in taken) + 6 * (abs(t - own) < .04 * (hi - lo) + 1e-6),
        abs(t - own))))
    d.line(*a, *e, BAR, .13)
    s_ = (e - a) / max(np.hypot(*(e - a)), 1e-9)
    t = np.array((-s_[1], s_[0]))
    for tip, sign in ((a, 1), (e, -1)):
        d.path([tip, tip + s_ * sign * 1.8 + t * .5, tip + s_ * sign * 1.8
                - t * .5], BAR, .1, True, BAR)
    d.circle(*middle, .5, BAR, .2)


def on_top(r, z: tuple, f) -> bool:
    """Whether a set of bars is over the middle of its slab, ``z`` its bottom
    and its top where it begins to slope and ``f`` the slab."""
    if (r.set or {}).get("layout") == "slab_top":
        return True
    over = []
    for b in r.bars:
        j = int(np.linalg.norm(np.diff(b.points, axis=0), axis=1).argmax())
        c = (b.points[j] + b.points[j + 1]) / 2
        over.append(float(c[2]) - (f.z(c[0], c[1]) - f.top
                                   if f is not None else 0.0))
    return float(np.mean(over)) > sum(z) / 2


def slab(whole, g, s, room=(560.0, 380.0)) -> list[Drawing]:
    """The bars of the slabs of a storey: those below on one plan, those on
    top on another, with one number for bars alike on both."""
    floor = g.of
    st = next(st for st in s.storeys if st.key == g.storey)
    marks = Marks()
    out = []
    shape = _outline(s, st)
    rows = [r for n in g.pieces for r in whole.sets.get(n, ())]
    slopes = {p.id: p for p in s.read.slabs}

    def high(r) -> bool:
        return on_top(r, floor.z[int(r.host)], slopes.get(int(r.host)))
    faces = {False: [r for r in rows if not high(r)],
             True: [r for r in rows if high(r)]}
    for top, some in faces.items():
        if not some:
            continue
        before = {r["n"]: dict(r) for r in marks.rows}
        p = _Plan(whole, s, st, shape, room, "slabs")
        d = p.d
        p.edges()
        p.beams(names=False, width=.2)
        p.columns()
        taken: list = []
        for x in s.panels:
            if x.storey == st.key:
                holes = unary_union([Polygon(h) for h
                                     in x.slab.outline.interiors])
                c = x.area.centroid if holes.is_empty else polylabel(max(
                    shapely.get_parts(x.area.difference(holes)),
                    key=lambda q: q.area), .10)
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
                _scattered(d, p.at, marks, n, bars, taken)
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
        p = _Plan(whole, s, None, b.plan, room, "footings")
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
        rings_: dict = {}
        for r in sorted(some, key=lambda r: r.bars[0].length):
            for n, bars in marks.of(r).items():
                if _tied(r):              # of the starters, one a column
                    rings_.setdefault(n, []).extend(bars)
                    for x in {tuple(np.round(b_.points[:, :2].mean(0), 1)):
                              b_ for b_ in bars}.values():
                        d.path([p.at(q) for q in x.points], HOOP, .35, True)
                    continue
                _scattered(d, p.at, marks, n, bars, taken)
        for n, bars in rings_.items():
            q = p.at(np.max([x.points[:, :2].max(0) for x in bars], 0))
            d.leader(*q, q[0] + 7, q[1] - 7, marks.words(n, len(bars),
                                                         cut=True), HOOP)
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


def _scattered(d: Draft, at, marks: Marks, n: int, bars, taken: list) -> None:
    """A set of equal bars in plan; small ones that stand apart all over it —
    chairs, the clips of an edge — are drawn where each is and said once."""
    groups = _patches(bars)
    small = max(float(np.ptp(b.points[:, :2], 0).max()) for b in bars) < .80
    if not small or len(groups) < 4:
        for group in groups:
            _on_plan(d, at, marks, n, group, taken)
        return
    spots = []
    for b in bars:
        q = [at(v) for v in _corners(b)]
        d.path(q, BAR, .3)
        spots.append(np.mean(q, 0))
    spots = np.array(spots)
    gaps = [float(np.min(np.linalg.norm((spots - c)[np.arange(len(
        spots)) != i], axis=1))) for i, c in enumerate(spots)]
    go = np.array(at((1.0, 0.0))) - np.array(at((0.0, 0.0)))
    apart = float(np.median(gaps)) / max(float(np.hypot(*go)), 1e-9)
    q = spots[int((spots[:, 0] - spots[:, 1]).argmax())]
    d.leader(*q, q[0] + 9, q[1] - 9, marks.words(
        n, len(bars), round(apart / .05) * .05, True), BAR)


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
            m, w = _lies(b)
            near = [o for o in left if _beside(o, m, w)]
            gone = {id(o) for o in near}
            left = [o for o in left if id(o) not in gone]
            group += near
            edge += near
        out.append(group)
    return out


def _lies(b) -> tuple:
    """The middle of a bar in plan and which way its longest part goes: a U
    comes back on itself."""
    p = b.points[:, :2]
    go = np.diff(p, axis=0)
    long = np.hypot(*go.T)
    w = go[int(long.argmax())] / max(float(long.max()), 1e-9)
    if w[0] < -1e-6 or abs(w[0]) < 1e-6 and w[1] < 0:
        w = -w
    return (p.min(0) + p.max(0)) / 2, w


def _beside(o, m, w) -> bool:
    c, v = _lies(o)
    return abs(float(v @ w)) > .99 and np.hypot(*(c - m)) < .55 and abs(
        float((c - m) @ w)) < .30


def _in_plan(bar) -> bool:
    """Whether a bar is seen from above; the starters of a column, that only
    have their feet there, are not, however long these are."""
    x, y, z = np.ptp(_corners(bar), axis=0)
    return max(x, y) > max(.25, z)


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
    rings += [np.array(r.exterior.coords) for r, _s in _straps(b)]
    out, sides = np.array((-way[1], way[0])), []
    for axis in (way, out):
        u = ring @ axis
        up = min(b.z[0] + getattr(b, "edge", b.h), b.z[1])
        flat = getattr(b, "flat", None)
        t = np.array(flat.exterior.coords) @ axis if flat is not None else u
        rows = [np.array([(u.min(), b.z[0]), (u.max(), b.z[0]), (
            u.max(), up), (t.max(), b.z[1]), (t.min(), b.z[1]), (
                u.min(), up)])]
        for p in posts:
            v = np.array(p.plan.exterior.coords) @ axis
            rows.append(np.array([(v.min(), b.z[1]), (v.max(), b.z[1]), (
                v.max(), b.z[1] + .8), (v.min(), b.z[1] + .8)]))
        for p in piles:
            c = float(np.array(p.at) @ axis)
            low = max(p.z[0], b.z[0] - 2.5)
            r, base_ = p.size / 2, p.bell_ or {}
            if b.kind == "caisson" and p.bell > p.size:
                wide = p.bell / 2         # its base: a foot and a cone
                foot = low + (base_.get("foot") or 0.0)
                neck = low + (base_.get("height") or 0.0)
                rows.append(np.array([
                    (c - wide, low), (c + wide, low), (c + wide, foot), (
                        c + r, neck), (c + r, p.z[1]), (c - r, p.z[1]), (
                            c - r, neck), (c - wide, foot)]))
                continue
            rows.append(np.array([(c - r, low), (c + r, low), (c + r, p.z[
                1]), (c - r, p.z[1])]))
        sides.append(rows)
    return rings, way, sides


def _flat(bar) -> tuple:
    """A bar in its own plane, its longest part level, and how long each part
    is, m."""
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
    return flat, np.linalg.norm(np.diff(p, axis=0), axis=1)


def _figure(d: Draft, marks: Marks, x, y, bar, n: int, size: float = 34.0,
            tall: float = 16.0, words: bool = True) -> tuple:
    """A bar by itself in its own plane with the length of each part; how big
    it is."""
    flat, parts = _flat(bar)
    k = min(size / max(float(np.ptp(flat[:, 0])), 1e-6), tall / max(float(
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
    round_ = bar.closed and len(parts) > 8
    if words and not said("bends"):
        parts = ()
    if round_:
        d.text(*(mid + (0, .7)), "ø" + num(float(np.ptp(flat[:, 0])) / k
                                          * 100, 0), 1.7, DIM, "center")
    for (a, b), v in zip(zip(at, at[1:]), () if round_ else parts):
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
    if not words:
        return float(flat[:, 0].max()) + 12, high + 8
    words = marks.words(n, marks.rows[n - 1]["count"], cut=True)
    d.text(x, top + high + 5.6, words, 2.0, color, bold=True)
    return max(float(flat[:, 0].max()) + 12, text_width(words, 2.0, True)
               + 4), high + 13


def _figures(d: Draft, marks: Marks, x, y, firsts: dict, wide: float) -> None:
    """Every bar of a piece by itself, in rows."""
    if not said("pulled"):
        _shapes(d, x, y, [(marks.rows[n - 1], bar) for n, bar
                          in sorted(firsts.items())])
        return
    at, high = x, 0.0
    for n, bar in sorted(firsts.items()):
        trial = Draft()
        w, h = _figure(trial, marks, 0, 0, bar, n)
        if at > x and at + w > x + wide:
            at, y, high = x, y + high + 2, 0.0
        d.add(trial, at, y)
        at += w + 4
        high = max(high, h)


def _shapes(d: Draft, x, y, rows) -> None:
    """The bars of a piece in a table, each ``(row, bar)`` with its shape: in
    place of bars drawn out of it."""
    if not rows:
        return
    wide, high = (12.0, 14.0, 14.0, 58.0, 30.0), 13.0
    cells = [["N" + str(r["n"]), num(r["d"]), r["count"], "", cut_text(r)]
             for r, _b in rows]
    d.table(x, y, tr("Bars").upper(), ["N", "ø (mm)", tr("COUNT"), tr(
        "SHAPE (cm)"), tr("EACH (cm)")], cells, wide, row=high)
    for k, (_r, bar) in enumerate(rows):
        one = Draft()
        _figure(one, None, 0, 0, bar, 0, 40.0, 5.0, False)
        x0, y0, x1, y1 = one.bounds
        d.add(one, x + sum(wide[:3]) + (wide[3] - x0 - x1) / 2,
              y + 5.6 + high * (k + 1.5) - (y0 + y1) / 2)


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


def _runs(d: Draft, at, words, y, start, along: bool, sign=1) -> None:
    """Dimensions in a row between places on paper: ``along`` the sheet or up
    it. What is too short to be told is left out."""
    for (a, u), (b, v) in zip(zip(at, words), zip(at[1:], words[1:])):
        if abs(v - u) < .005:
            continue
        text = num(abs(v - u) * 100)
        if along:
            d.dim((a, y), (b, y), text, start)
        else:
            d.dim((y, min(a, b)), (y, max(a, b)), text, start)


def _places(ring, axis, others, faces: bool) -> list:
    """Where along ``axis`` an outline ends and what is on it stands: its
    faces, or its middle."""
    u = ring @ axis
    out = [float(u.min()), float(u.max())]
    for o in others:
        v = np.asarray(o) @ axis
        out += [float(v.min()), float(v.max())] if faces else [
            float(v.min() + v.max()) / 2]
    return _near(out, .004)


def _of_foundation(b) -> list[str]:
    """What the drawing of a foundation has to say in words."""
    out = []
    piles = getattr(b, "piles", ())
    if piles:
        p = piles[0]
        size = ("ø" if p.round else "") + num(p.size * 100) + (
            "" if p.round else f"x{num(p.size * 100)}")
        kind = tr("Caisson") if b.kind == "caisson" else tr(
            "{n} piles", n=len(piles))
        out.append(f"{kind} {size}, L = {num(p.long, 2)} m, " + tr(
            "from {a} to {b}", a=_height(p.z[1]), b=_height(p.z[0])))
        if b.kind == "caisson" and p.bell > p.size:
            out.append(tr("Widened base ø{d}, {h} high, its foot {f}", d=num(
                p.bell * 100), h=num(((p.bell_ or {}).get("height") or 0)
                                     * 100), f=num(((p.bell_ or {}).get(
                                         "foot") or 0) * 100)))
    for _r, s in _straps(b):
        out.append(tr("Strap beam {b}x{h} to {name}", b=num(s[3] * 100),
                      h=num(s[4] * 100), name=s[5].name))
    out.append(tr("Top {a}, bottom {b}", a=_height(b.z[1]), b=_height(
        b.z[0])))
    return out


def _of_stair(piece, called: dict) -> list[str]:
    out = []
    climbs = _climbs(piece)
    foot = next((f for f, _z in climbs.values() if len(f) > 1), None)
    if foot:
        out.append(tr("{n} risers of {r}, treads of {t}", n=sum(
            len(f) for f, _z in climbs.values()), r=num(
                piece.riser * 100, 1), t=num((foot[1][0] - foot[0][0]) * 100,
                                             1)))
    elif piece.riser:
        out.append(tr("{n} risers of {r}", n=round((piece.z[1] - piece.z[0])
                                                   / piece.riser),
                      r=num(piece.riser * 100, 1)))
    out.append(tr("Slab h={h}, from {a} to {b}", h=num(piece.waist * 100),
                  a=_height(piece.z[0]), b=_height(piece.z[1])))
    held = list(dict.fromkeys(called.get(e.on, e.on)
                              for e in piece.edges if e.on))
    if held:
        out.append(tr("It leans on: {names}", names=", ".join(held)))
    return out


def alike_bases(whole, groups) -> list[list]:
    """The footings of one size, height and bars, together."""
    def steel(g) -> list:
        return sorted((s.grade, round(s.diameter, 4), len(s.bars), sum(
            x.length for x in s.bars)) for n in g.pieces
            for s in whole.sets.get(n, ()))

    def same(g, o) -> bool:
        p, q = steel(g), steel(o)
        return calc_footings.alike(g.of, o.of) and len(p) == len(q) and all(
            a[:3] == b[:3] and abs(a[3] - b[3]) < .005 * max(a[3], 1.0)
            for a, b in zip(p, q))
    out: list = []
    for g in groups:
        some = next((r for r in out if getattr(g.of, "kind", "")
                     == getattr(r[0].of, "kind", "") == "footing"
                     and same(r[0], g)), None)
        if some is None:
            out.append([g])
        else:
            some.append(g)
    return out


def base(whole, g, room=(560.0, 380.0), three: bool = True
         ) -> list[Drawing]:
    """A foundation or a stair: from above, cut along and across, with every
    bar by itself."""
    rows = [r for n in g.pieces for r in whole.sets.get(n, ())]
    marks = Marks()
    numbers = []
    stair = g.kind == "stairs"
    for r in sorted(rows, key=lambda r: (_tied(r), -r.diameter)):
        for n, bars in marks.of(r).items():
            numbers.append((n, r, bars))
    rings, way, sides = outlines(g)
    side = np.array((-way[1], way[0]))
    plan = np.vstack(rings)
    straps = [] if stair else _straps(g.of)
    # Turned so that it is seen along the sheet.
    u, v = plan @ way, plan @ side
    heights = np.vstack([r for some in sides for r in some])[:, 1]
    scale = next((x for x in scales_of(g.kind, (
        20, 25, 50, 75, 100, 125, 150, 200)) if (
        3 * np.ptp(u) + np.ptp(v) + .5) * 1000 / x < room[0] - 100 and (
            np.ptp(v) + np.ptp(heights)) * 1000 / x < room[1] - 60), 250)
    k = 1000.0 / scale
    d = Draft()

    def above(p):
        return (float(p[:2] @ way) - u.min()) * k, (v.max() - float(
            p[:2] @ side)) * k
    for i, ring in enumerate(rings):
        d.path([above(q) for q in ring], INK, .4 if i == 0 else .25, True)
    if stair:
        _treads(d, g.of.piece, above)
    faces: dict = {False: {}, True: {}}
    half = 0.0 if stair else (g.of.z[0] + g.of.z[1]) / 2
    for n, r, bars in numbers:
        if not _tied(r) and _in_plan(bars[0]):
            for x in bars:
                faces[not stair and _level(_corners(x)) > half].setdefault(
                    n, []).append(x)
    if not faces[False]:
        faces = {False: faces[True], True: {}}

    def meshes(d, some) -> None:
        taken: list = []
        for n, bars in some.items():
            # Those one over the other are drawn once.
            low = {}
            for x in bars:
                key = tuple(np.round((x.points[0, :2] + x.points[-1, :2])
                                     / 2, 2))
                low.setdefault(key, x)
            for group in _patches(list(low.values())):
                _on_plan(d, above, marks, n, group, taken)
    meshes(d, faces[False])
    w0, h0 = np.ptp(u) * k, np.ptp(v) * k
    # What stands on it, where its piles are, and the whole of it.
    b = g.of
    main = rings[0]
    posts = [] if stair else [np.array(p.plan.exterior.coords)
                              for p in getattr(b, "posts", ())]
    piles = [] if stair or b.kind == "caisson" else [
        np.array([p.at]) for p in getattr(b, "piles", ())]
    flat = getattr(b, "flat", None)
    if flat is not None:
        ring = np.array(flat.exterior.coords)
        d.path([above(q) for q in ring], INK, .2, True)
        c = [above(q) for q in main[:-1]]
        for q in c:
            e = min((above(o) for o in ring[:-1]), key=lambda o: math.dist(
                o, q))
            d.line(*q, *e, INK, .13)
    row = 7.0
    for others, whole_ in ((posts, True), (piles, False)):
        if not others:
            continue
        us = _places(main, way, others, whole_)
        vs = _places(main, side, others, whole_)
        _runs(d, [(x - u.min()) * k for x in us], us, h0 + row, h0 + 1, True)
        _runs(d, [(v.max() - x) * k for x in vs], vs, -row, -1, False)
        row += 6.0
    if straps or not (posts or piles) or row > 7.0:
        d.dim((0, h0 + row), (w0, h0 + row), num(np.ptp(u) * 100), h0 + 1)
        d.dim((-row, 0), (-row, h0), num(np.ptp(v) * 100), -1)
    _heading(d, 0, -9, tr("From above, bottom bars") if faces[True]
             else tr("From above"), f"1:{scale}")
    x_, y_, right, under = d.bounds
    for i, words in enumerate(_of_stair(b.piece, whole.called) if stair
                              else _of_foundation(b)):
        d.text(0, under + 5 + 3.4 * i, words, 2.0, INK)
        right = max(right, text_width(words, 2.0))
    x = right + 20
    if faces[True]:                       # those on top, on another plan
        part = Draft()
        for i, ring in enumerate(rings):
            part.path([above(q) for q in ring], INK, .4 if i == 0 else .25,
                      True)
        meshes(part, faces[True])
        _heading(part, 0, -9, tr("From above, top bars"), f"1:{scale}")
        x0, _y0, x1, _y1 = part.bounds
        d.add(part, x - x0 - 8, 0)
        x += x1 - x0 + 10
    on = float((main @ side).min() + (main @ side).max()) / 2
    across_ = float((main @ way).min() + (main @ way).max()) / 2
    if posts:                             # through what stands on it
        on = float(b.posts[0].at @ side)
        across_ = float(b.posts[0].at @ way)
    if piles:                             # and through its piles
        on = min((float(p[0] @ side) for p in piles), key=lambda t: abs(
            t - on))
        across_ = min((float(p[0] @ way) for p in piles), key=lambda t: abs(
            t - across_))
    cuts = [(tr("Section") + " A-A", way, side, sides[0], on, float(np.ptp(
        main @ side))), (tr("Section") + " B-B", side, way, sides[1],
                         across_, float(np.ptp(main @ way)))]
    for shape, s in straps[:1]:           # the beam by itself
        c = np.array(shape.exterior.coords)
        go = s[5].at - b.posts[0].at
        ax, to = (way, side) if abs(float(go @ side)) > abs(float(
            go @ way)) else (side, way)
        ends = sorted(float(o.at @ to) for o in (b.posts[0], s[5]))
        reach = main @ to
        a, e = (float(reach.max()), ends[1]) if float(go @ to) > 0 else (
            ends[0], float(reach.min()))
        z, t = b.z[1], c @ ax
        cuts.append((tr("Section") + " C-C", ax, to, [np.array([
            (t.min(), z - s[4]), (t.max(), z - s[4]), (t.max(), z), (
                t.min(), z)])], (a + e) / 2, .30))
    for name, axis, across, some, middle, wide in cuts[:1 if stair else 3]:
        low = min(r[:, 0].min() for r in some)
        z1 = max(r[:, 1].max() for r in some)
        part = Draft()

        def paper(ring):
            return [((p[0] - low) * k, (z1 - p[1]) * k) for p in ring]
        beam_ = name.endswith("C-C")
        whole_ = unary_union([Polygon(r) for r in some[1 + len(posts):]]) \
            if not stair and b.kind == "caisson" else Polygon(some[0])
        if straps and not beam_:          # the beam and the footing, one cut
            for shape, s in straps:
                t = np.array(shape.exterior.coords) @ axis
                whole_ = whole_.union(Polygon([
                    (t.min(), b.z[1] - s[4]), (t.max(), b.z[1] - s[4]), (
                        t.max(), b.z[1]), (t.min(), b.z[1])]))
        if stair:
            for shape in _solids(b.piece, axis):
                for r in _rings(shape):
                    part.cut(paper(r), width=.4)
        for i, ring in enumerate(some if not stair else ()):
            if i == 0:
                for r in _rings(whole_):
                    part.cut(paper(r), width=.4)
            else:
                part.path(paper(ring), INK, .3, True)
        _seen(part, marks, numbers, axis, across, None if stair
              else (middle, max(.16, .1 * wide)), some, k, (low, z1))
        if not stair:
            _heading(part, 0, -9, name, f"1:{scale}")
        first = some[0]
        y0, y1 = (z1 - first[:, 1].max()) * k, (z1 - first[:, 1].min()) * k
        if not stair:
            part.dim((-6, y0), (-6, y1), num(np.ptp(first[:, 1]) * 100), -1)
            edge = getattr(b, "edge", b.h)
            if flat is not None and not beam_:
                part.dim((-12, y1 - edge * k), (-12, y1), num(edge * 100),
                         -1)
            part.line(-21, y0, -14, y0, INK, .2)
            part.level(-17.5, y0, _height(float(first[:, 1].max())))
            wide_ = paper(np.vstack([some[0], *(some[1 + len(posts):]
                                               if b.kind == "caisson"
                                               else ())]))
            a, e = min(p[0] for p in wide_), max(p[0] for p in wide_)
            _x, _y, _x1, bottom = part.bounds
            part.dim((a, bottom + 6), (e, bottom + 6), num((e - a) / k * 100),
                     y1 + 1)
        else:
            _levels(part, b.piece, axis, paper)
            _heading(part, 0, part.bounds[1] - 6, name, f"1:{scale}")
        x0, _y0, x1, _y1 = part.bounds
        d.add(part, x - x0, 0)
        x += x1 - x0 + 10
    if three and rows and x + 75 < room[0]:
        every = np.vstack([p.points for r in rows for p in r.bars])
        low, high = every.min(0), every.max(0)
        boxes = [(*low, *high)] if stair else [(
            main[:, 0].min(), main[:, 1].min(), b.z[0], main[:, 0].max(),
            main[:, 1].max(), b.z[1])] + [(
                p[:, 0].min(), p[:, 1].min(), b.z[1], p[:, 0].max(),
                p[:, 1].max(), max(float(high[2]), b.z[1])) for p in posts]
        d3 = cage(rows, boxes, 70.0, concrete=not stair)
        _heading(d, x, -9, tr("Bars in 3D"), tr("not to scale"))
        d.add(d3, x, 2)
    _x0, _y0, x1, y1 = d.bounds
    firsts = {}
    for n, _r, bars in numbers:
        firsts.setdefault(n, bars[0])
    _figures(d, marks, 0, y1 + 8, firsts, max(x1, 160.0))
    title = f"{tr('Stair')} {g.name}" if stair else g.name
    return [_drawing((g.kind, g.name, g.storey, 0), title, f"1:{scale}", d,
                     marks, [bulk_row(whole, g)], g.pieces)]


def _treads(d: Draft, piece, above) -> None:
    """The lines of the steps of a stair from above, and which way is up."""
    n, climbs = 0, _climbs(piece)
    for j, p in enumerate(piece.plates):
        if j not in climbs:
            continue
        f = _flight(p, piece)
        ring = Polygon(np.asarray(p.ring, float)[:, :2])
        out = np.array((-p.way[1], p.way[0]))
        c = np.array(ring.centroid.coords[0])
        reach = ring.length
        for at, _z in climbs[j][0]:
            q = c + p.way * (at - float(c @ p.way))
            line = LineString([q - out * reach, q + out * reach]
                              ).intersection(ring)
            if line.is_empty:             # the first is before its slab
                u = np.asarray(p.ring, float)[:, :2] @ out
                line = LineString([q + out * (v - float(c @ out)) for v in (
                    u.min(), u.max())])
            if line.geom_type == "LineString" and not line.is_empty:
                d.path([above(np.array(v)) for v in line.coords], INK, .13)
        a = c - p.way * f["run"] * .35
        e = c + p.way * f["run"] * .35
        up = f["up"] > f["low"]
        a, e = (above(a), above(e)) if up else (above(e), above(a))
        a, e = np.array(a), np.array(e)
        t = (e - a) / max(np.hypot(*(e - a)), 1e-9)
        s = np.array((-t[1], t[0]))
        d.line(*a, *e, THIN, .2)
        d.path([e, e - t * 2.4 + s * .8, e - t * 2.4 - s * .8], THIN, .1,
               True, THIN)
        if n == 0:
            d.text(*(a - t * 1.5 + (0, .7)), tr("up"), 1.8, THIN, "center",
                   backed=True)
        n += 1


def _climbs(piece) -> dict:
    """The steps of each straight flight, by the place of its plate: where
    the foot of each riser is along the way it is walked, ``(u, z)``, and the
    height it lands at. The last riser of a flight is that of its landing."""
    if piece.curved or not piece.riser:
        return {}
    r, z0 = piece.riser, float(piece.z[0])
    last = round((float(piece.z[1]) - z0) / r)
    out, at = {}, 0
    for i, p in enumerate(piece.plates):
        if not p.steps:
            continue
        after = next((round((float(np.mean(q.ring[:, 2])) + piece.waist / 2
                             - z0) / r) for q in piece.plates[i + 1:]
                      if not q.steps), last)
        f = _flight(p, piece)
        if after <= at or f["rise"] < 1e-6:
            continue
        top = f["low"] + piece.waist / 2 * p.climb
        lean = f["run"] / f["rise"]
        out[i] = [(f["from"] + (z0 + r * k - top) * lean, z0 + r * k)
                  for k in range(at, after)], z0 + r * after
        at = after
    return out


def _solids(piece, axis) -> list:
    """The slab of a stair with its steps, cut along ``axis``: ``(u, z)``."""
    climbs, out = _climbs(piece), []
    for i, p in enumerate(piece.plates):
        ring = np.asarray(p.ring, float)
        n = np.cross(ring[1] - ring[0], ring[2] - ring[1])
        n = n / (np.linalg.norm(n) or 1) * piece.waist / 2
        both = np.concatenate([ring + n, (ring - n)[::-1]])
        shape = MultiPoint(np.column_stack([both[:, :2] @ axis, both[
            :, 2]])).convex_hull
        if shape.geom_type != "Polygon":
            continue
        if i in climbs and abs(float(p.way @ axis)) > .95:
            foot, land = climbs[i]
            sign = 1 if float(p.way @ axis) > 0 else -1
            f, r = _flight(p, piece), piece.riser
            over = piece.waist / 2 * p.climb
            lean = f["run"] / max(f["rise"], 1e-9)
            parts = [[(u, z), (u, z + r), (u + r * lean, z + r)] for u, z in (
                foot if any(not q.steps for q in piece.plates[i + 1:])
                else foot[:-1])]
            u, z = foot[0]
            if u < f["from"] - 1e-6:      # what is before its slab, solid
                foot_ = both[both[:, :2] @ p.way < f["from"] + over]
                parts.append(np.array(MultiPoint([(u, z), *(
                    (float(q[:2] @ p.way), float(q[2])) for q in foot_)]
                    ).convex_hull.exterior.coords))
            shape = unary_union([shape, *(Polygon([(
                sign * a, b) for a, b in q]) for q in parts)]).buffer(
                    .004, join_style=2).buffer(-.004, join_style=2)
        out.append(shape)
    return out


def _levels(d: Draft, piece, axis, paper) -> None:
    """The heights of a stair, where it begins, its landings and its top, and
    how thick its slab is."""
    x0, _y0, x1, _y1 = d.bounds
    zs = _near([piece.z[0], piece.z[1], *(
        float(np.mean(np.asarray(p.ring)[:, 2])) + piece.waist / 2
        for p in piece.plates if not p.steps)], .05)
    for z in zs:
        y = paper([(0.0, z)])[0][1]
        d.line(x0 - 8, y, x0 - 2, y, INK, .2)
        d.level(x0 - 5, y, _height(z))
    p = next((p for p in piece.plates if p.steps and abs(float(
        p.way @ axis)) > .95), None)
    if p is not None:
        f = _flight(p, piece)
        u = (f["from"] + f["to"]) / 2 * (1 if float(p.way @ axis) > 0
                                         else -1)
        q = paper([(u, (f["low"] + f["up"]) / 2 - piece.waist / 2)])[0]
        d.leader(*q, q[0] + 10, q[1] + 9, f"h={num(piece.waist * 100)}",
                 DIM)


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
    if g.kind == "steel":
        return 0, 0.0, 0.0
    if g.kind == "beams":
        run = g.of
        clear = sum(max(s.high - s.low, 0.0) for s in run.spans)
        wide, high = (float(np.mean(v)) for v in (run.width, run.height))
        slabs = [o.of for o in whole.groups if o.kind == "slabs"
                 and o.storey == g.storey and o.of is not None]
        beside = sum(s.long * f.field(n).h for f in slabs for s in f.sides
                     if s.beam == g.name for n in (s.left, s.right) if n)
        past, forms = 0.0, 0.0
        if run.ledge is not None:         # its faces, and the top is open
            g_ = run.ledge.shape
            past = (g_.left + g_.right) * g_.deep
            forms = g_.left + g_.right
        return run.concrete.grade, (wide * high + past) * clear, max(
            (wide + 2 * high + forms) * clear - beside, 0.0)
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
    return g.of.concrete.grade, *_bulk(whole, g)


def lean(whole) -> float:
    """m³ of the lean concrete under pads, strips, caps and rafts."""
    out = 0.0
    for g in whole.groups:
        b = g.of
        if g.kind != "footings" or b is None or b.kind == "caisson":
            continue
        out += b.long * b.width if b.kind == "strip" else b.plan.area
    return out * whole.criteria["blinding"]


def _bulk(whole, g) -> tuple:
    """m³ of concrete and m² of formwork of a foundation or a stair."""
    b, known = g.of, whole.volumes
    if g.kind == "stairs":
        area = sum(Polygon(p.ring[:, :2]).area * p.climb
                   for p in b.piece.plates)
        steps = [_flight(p, b.piece) for p in b.piece.plates if p.steps]
        # Under it and the faces of its steps.
        return known.get(b.piece.id) or area * b.h + sum(
            r["run"] * r["wide"] * b.piece.riser / 2 for r in steps), \
            area + sum(r["rise"] * r["wide"] for r in steps)
    edge = min(getattr(b, "edge", b.h), b.h)
    if getattr(b, "kind", "") == "strip":
        return known.get(b.pieces[0]) or b.long * b.width * (
            edge + b.h) / 2, 2 * edge * b.long
    piles = sum(known.get(p.piece) or (
        math.pi * p.size ** 2 / 4 if p.round else p.size ** 2) * p.long
        for p in b.piles)
    if b.kind == "caisson":
        return piles, 0.0
    beams = [(r.difference(b.plan), s_[4]) for r, s_ in _straps(b)]
    return (known.get(b.pieces[0]) or b.plan.area * b.h) + piles + sum(
        r.area * high for r, high in beams), b.plan.length * edge + sum(
            max(r.length / 2, 0.0) * 2 * high for r, high in beams)


def _straps(b) -> list:
    """The strap beams of a footing in plan, from it to the far face of the
    inner column: ``(outline, strap)``."""
    out = []
    for s in getattr(b, "straps", ()):
        way = s[5].at - b.posts[0].at
        way = way / np.hypot(*way)
        side = np.array((-way[1], way[0]))
        at = np.array(b.plan.exterior.coords) @ way
        mid = float(b.posts[0].at @ side)
        a, e = float(at.min()), float(s[5].at @ way) + s[5].sides(way)[0] / 2
        out.append((Polygon([way * u + side * (mid + v * s[3] / 2) for u, v
                             in ((a, -1), (e, -1), (e, 1), (a, 1))]), s))
    return out


def _flight(p, piece) -> dict:
    """The steps of a flight: how long, how wide and how high it is, how many
    risers, and where its slab begins and ends along the way it is
    walked."""
    ring = np.asarray(p.ring, float)
    u = ring[:, :2] @ p.way
    low, high = ring[u < u.mean()], ring[u >= u.mean()]
    rise = abs(float(high[:, 2].mean() - low[:, 2].mean()))
    run = float(np.ptp(u))
    return {"run": run, "wide": p.area / max(run, 1e-9), "rise": rise,
            "many": max(round(rise / max(piece.riser, 1e-6)), 1),
            "from": float(u.min()), "to": float(u.max()), "low": float(
                low[:, 2].mean()), "up": float(high[:, 2].mean())}


def wall(whole, g, room=(560.0, 380.0), three: bool = True
         ) -> list[Drawing]:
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
                       scales_of("walls", (25, 50, 75, 100, 125, 150, 200))
                       ) or 250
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
        shapes), room, "foundation")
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
            j = int(n.argmax())
            least = min(float(n.min()), q.dead)     # with nothing on it
            rows.append([q.name, num(q.at[0], 3), num(q.at[1], 3), name,
                         size, num(b.z[0], 2), num(n[j], 0),
                         num(least, 0), num(float(np.abs(q.rare[:, 3]).max())),
                         num(float(np.abs(q.rare[:, 4]).max())), num(float(
                             np.hypot(*q.rare[:, :2].T).max()))])
        if getattr(b, "kind", "") == "strip":
            n = b.rare[:, :, 0].max() if b.rare.size else 0.0
            rows.append(["—", "—", "—", name, f"{num(b.width * 100)}x"
                         f"{num(b.h * 100)}", num(b.z[0], 2), num(float(n), 0)
                         + "/m", "—", num(float(np.abs(b.rare[:, :, 1]).max())
                                          ) if b.rare.size else "—", "—",
                         num(float(np.abs(b.rare[:, :, 2]).max()))
                         if b.rare.size else "—"])
    if xs:
        p.bubbles(xs, ys)
        p.axes(xs, ys)
    d.table(0, p.h + 12, tr("Loads on the foundation (characteristic)")
            .upper(), [tr("Column"), "X (m)", "Y (m)", tr("Foundation"), tr("Size (cm)"), tr(
                "Bottom (m)"), "N (kN)", tr("least N"), "Mx (kNm)",
                "My (kNm)", "H (kN)"], sorted(rows, key=lambda r: _order(
                    r[0])), [16, 18, 18, 36, 30, 20, 18, 18, 18, 18, 18])
    return [_drawing(("foundation", tr("Foundation"), "", 0), tr(
        "Foundation: places and loads"), f"1:{p.scale}", d)]

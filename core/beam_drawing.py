# SPDX-License-Identifier: GPL-3.0-or-later
"""A line of beams on paper as it is drawn in Brazil: its elevation in thin
lines over grey, the bars pulled out over and under it with what they are and
how long, the stirrups by stretches, a cut for each arrangement and the
stirrup by itself. Beams that are alike are one drawing. Those that slope, that
change their section or that are made of parts are drawn by
:func:`core.calc_drawings.beam`."""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from core import calc_drawings as base
from core.calc_drawings import (Drawing, Marks, _apart, _corners, _cuts,
                                _drawing, _flattened, _lane, _level, _tied,
                                _zones, layout_of)
from core.drafting import (BAR, DIM, FACE, HOOP, INK, THIN, Draft, num,
                           text_width)
from core.i18n import tr
from core.sheet_figures import goes_on, measured, named, spread, stirrup, upright

#: From one pulled bar to the next, and how far the columns are seen past the
#: beam, mm; the lines that come down from the faces of what holds it.
STEP, PAST, PALE = 8.2, 5.5, "#c3c8cc"


@dataclass
class _Bars:
    """Bars of one number from and to the same places."""

    n: int
    many: int
    a: float
    b: float
    #: One of them, ``(along, z)``, and the height of its longest part.
    at: np.ndarray
    z: float
    layer: int = 1
    lane: int = 0

    @property
    def legs(self) -> tuple:
        """The legs at its left and at its right, m."""
        q = self.at
        if len(q) < 3:
            return 0.0, 0.0
        ends = [abs(float(q[i, 1] - q[j, 1])) if abs(
            q[i, 0] - q[j, 0]) < .02 else 0.0 for i, j in ((1, 0), (-1, -2))]
        return tuple(ends[::-1] if q[0, 0] > q[-1, 0] else ends)


@dataclass
class _Read:
    """A line of beams ready to be drawn."""

    run: object
    holds: list
    low: float
    high: float
    z: float
    wide: float
    tall: float
    marks: Marks
    numbers: list
    #: ``(number, places)`` of the stirrups by stretches, and the bars by
    #: their face: 1 below, 2 on top, 3 of the skin.
    hoops: list = field(default_factory=list)
    bars: dict = field(default_factory=lambda: {1: [], 2: [], 3: []})
    along: object = None

    @property
    def key(self) -> tuple:
        """What makes two of them one drawing."""
        def r(v):
            return round(float(v) + 1e-9, 2)
        return (r(self.high - self.low), r(self.tall), r(self.wide), tuple(
            (r(h.low - self.low), r(h.high - self.low), h.kind)
            for h in self.holds), tuple(sorted(
                (n, r(xs[0] - self.low), len(xs)) for n, xs in self.hoops)),
            tuple((k, tuple(sorted((b.n, b.many, r(b.a - self.low), r(
                b.b - self.low)) for b in some)))
                for k, some in self.bars.items()),
            tuple((m["steel"], m["d"], m["count"], m["cut"] or m["total"])
                  for m in self.marks.rows))


def plain(whole, g) -> bool:
    """Whether a line is level, of one section and of one piece with its
    floor: what :func:`beam` draws."""
    run = g.of
    some = [s.member for s in run.stretches]
    m = some[0]
    return bool(base.said("pulled")) and run.ledge is None and all(
        abs(o.rise) < 1e-4 and abs(o.at[2] - m.at[2]) < 1e-3
        and abs(o.height - m.height) < 1e-3 and abs(o.width - m.width) < 1e-3
        for o in some) and base.calc_beam_bars.read_back(
            run, whole.sets).lattice is None


def _read(whole, g) -> _Read:
    run = g.of
    flat = _flattened(run)
    holds = [replace(h, x=flat(h.x), low=flat(h.x) - (h.x - h.low), high=flat(
        h.x) + (h.high - h.x)) for h in run.holds]
    low = min([flat(s.ends[0]) for s in run.stretches] + [
        h.low for h in holds])
    high = max([flat(s.ends[1]) for s in run.stretches] + [
        h.high for h in holds])
    m0 = run.stretches[0].member
    z0, tall = float(m0.at[2]), float(m0.height)

    def along(s, p):
        a, b = s.member.along
        return flat(s.start) + s.way * ((p[:, 0] - s.member.at[0]) * a + (
            p[:, 1] - s.member.at[1]) * b)

    def face(r) -> int:
        if _tied(r):
            return 0
        if layout_of(r) == "Sides":
            return 3
        return 1 if float(np.mean([_level(b.points) for b in r.bars])) \
            < z0 + tall / 2 else 2
    rows = sorted(((s, r) for s in run.stretches for r in whole.sets.get(
        s.member.id, ())), key=lambda q: face(q[1]))
    marks = Marks()
    got = _Read(run, holds, low, high, z0, float(m0.width), tall, marks, [
        (s, r, face(r), marks.of(r)) for s, r in rows], along=along)
    for s, _r, side, found in got.numbers:
        for n, bars in found.items():
            if side == 0:
                got.hoops += [(n, xs) for xs in _zones(sorted(float(along(
                    s, b.points).mean()) for b in bars))]
                continue
            by: dict = {}
            for b in bars:
                p = _corners(b)
                q = np.column_stack([along(s, p), p[:, 2]])
                by.setdefault((round(float(q[:, 0].min()), 2), round(
                    float(q[:, 0].max()), 2)), []).append(q)
            for (a, b_), some in by.items():
                q = some[0]
                j = int(np.abs(np.diff(q[:, 0])).argmax())
                got.bars[side].append(_Bars(n, len(some), a, b_, q, round(
                    float(q[j, 1] + q[j + 1, 1]) / 2, 2)))
    for side in (1, 2):                   # the layers, from the face in
        near: list = []
        for z in sorted({b.z for b in got.bars[side]}, reverse=side == 2):
            if not near or abs(z - near[-1]) > .02:
                near.append(z)
        for b in got.bars[side]:
            b.layer = next(i for i, z in enumerate(near)
                           if abs(z - b.z) <= .02) + 1
    return got


def alike(whole, groups) -> list[list]:
    """The lines of a storey with the same spans, section and bars,
    together."""
    out: dict = {}
    for g in groups:
        key = (g.storey, _read(whole, g).key) if plain(whole, g) else (
            g.storey, g.name)
        out.setdefault(key, []).append(g)
    return list(out.values())


def _stretches(one: _Read) -> list:
    """From one end to the other: ``(from, to, what holds it or None)``."""
    posts = [h for h in one.holds if h.kind != "beam"] or one.holds
    out, at = [], one.low
    for h in sorted(posts, key=lambda h: h.low):
        if h.low - at > .02:
            out.append((at, h.low, None))
        out.append((h.low, h.high, h))
        at = h.high
    if one.high - at > .02:
        out.append((at, one.high, None))
    return out


def _of_stirrups(one: _Read, a: float, b: float) -> list:
    """The stirrups of a span by stretches that fill it: ``(from, to, number,
    how many, apart, alone)``, the last those that stand by themselves
    beside it."""
    zones = sorted(((n, xs) for n, xs in one.hoops if a - .03 <= float(
        np.mean(xs)) <= b + .03), key=lambda z: z[1][0])
    some = [z for z in zones if len(z[1]) > 1] or zones[:1]
    alone: dict = {}
    for z in zones:
        if all(z is not o for o in some):
            k = min(range(len(some)), key=lambda i: abs(float(np.mean(
                some[i][1])) - z[1][0]))
            alone[k] = alone.get(k, 0) + 1
    out = []
    for i, (n, xs) in enumerate(some):
        first = a if i == 0 else (some[i - 1][1][-1] + xs[0]) / 2
        last = b if i == len(some) - 1 else (xs[-1] + some[i + 1][1][0]) / 2
        out.append((first, last, n, len(xs), _apart(xs), alone.get(i, 0)))
    return out


def beam(whole, groups, room=(560.0, 380.0), three: bool = True
         ) -> list[Drawing]:
    """The drawing of a line of beams, or of some that are alike."""
    g = groups[0]
    if not plain(whole, g):
        return base.beam(whole, g, room, three)
    reads = [_read(whole, o) for o in groups]
    one = reads[0]
    for i, h in enumerate(one.holds):     # what holds each of them
        h.name = " = ".join(dict.fromkeys(r.holds[i].name for r in reads))
    scale = base.said("scales").get("beams") or 50
    size = base.said("scales").get("section") or 20
    d = _sheet(one, 1000.0 / scale, 1000.0 / size, size)
    if d.bounds[2] - d.bounds[0] > room[0] and len(groups) == 1:
        return base.beam(whole, g, room, three)
    names = " = ".join(o.name for o in groups)
    words = f"{num(one.wide * 100)}x{num(one.tall * 100)}"
    rows = [(f"{tr('Beams')} {words}", *base.bulk(whole, o)) for o in groups]
    got = _drawing((g.kind, g.name, g.storey, 0), f"{names} ({words})",
                   f"1:{scale} / 1:{size}", d, one.marks, rows, tuple(
                       n for o in groups for n in o.pieces))
    got.steel = [{**r, "count": r["count"] * len(groups),
                  "total": r["total"] * len(groups)} for r in got.steel]
    return [got]


def _laned(some: list, X, marks: Marks) -> int:
    """A line for each pulled bar, so that none lies on another; how many
    lines there are."""
    lanes: list = []
    for b in sorted(some, key=lambda b: (b.layer, -(b.b - b.a))):
        wide = text_width(_said(marks, b), 2.0)
        mid = (X(b.a) + X(b.b)) / 2
        b.lane = _lane(lanes, min(X(b.a), mid - wide / 2), max(
            X(b.b), mid + wide / 2), 4)
    return len(lanes)


def _said(marks: Marks, b: _Bars, skin: bool = False) -> str:
    return marks.words(b.n, b.many, cut=True).replace("  C=", " C=") + (
        f"   ({b.layer}c)" if b.layer > 1 else "") + (
            f"  ({tr('skin').upper()})" if skin else "")


def _sheet(one: _Read, k: float, ks: float, size: int) -> Draft:
    d, marks = Draft(), one.marks

    def X(x):
        return (x - one.low) * k
    tops, lows, skin = (one.bars[i] for i in (2, 1, 3))
    above = _laned(tops, X, marks)
    y0 = above * STEP + 12.5              # the top of the beam
    y1 = y0 + one.tall * k
    spans = _stretches(one)
    under, side = _laned(lows, X, marks), _laned(skin, X, marks)
    dims = y1 + PAST + 5
    hoops = dims + 10.5
    first = hoops + 11.5
    end = first + under * STEP + (side * STEP + 1 if side else 0)
    for a, b, h in spans:                 # where each bar begins and ends
        for x in (a, b) if h is not None else ():
            d.line(X(x), y0 - above * STEP - 7, X(x), end - 4, PALE, .1)
    for b in tops:
        _pull(d, marks, b, X, k, y0 - 13 - (above - 1 - b.lane) * STEP, True)
    # The concrete and what holds it.
    for h in one.holds:
        if h.kind != "beam":
            d.box(X(h.low), y0 - PAST, (h.high - h.low) * k, y1 - y0
                  + 2 * PAST, "", 0, FACE)
    d.box(X(one.low), y0, (one.high - one.low) * k, y1 - y0, "", 0, FACE)
    for a, b, h in spans:
        if h is None:
            for y in (y0, y1):
                d.line(X(a), y, X(b), y, INK, .35)
        elif h.kind != "beam":
            for x in (a, b):
                d.line(X(x), y0 - PAST, X(x), y0, INK, .35)
                d.line(X(x), y1, X(x), y1 + PAST, INK, .35)
            goes_on(d, X(a), X(b), y0 - PAST)
            goes_on(d, X(a), X(b), y1 + PAST)
            d.text(X(b) + 1.4, y1 + 4.4, h.name, 2.3, INK)
    for x in (one.low, one.high):
        d.line(X(x), y0, X(x), y1, INK, .35)
    for _n, xs in one.hoops:
        for x in xs:
            d.line(X(x), y0 + .5, X(x), y1 - .5, HOOP, .15)
    for b in (*tops, *lows, *skin):
        y = y0 + (one.z + one.tall - b.z) * k
        d.line(X(b.a) + .3, y, X(b.b) - .3, y, BAR,
               .15 if b in skin else .3)
    for h in one.holds:
        if h.kind == "beam":
            ring = [(X(h.low), y0), (X(h.high), y0), (X(h.high), y1), (
                X(h.low), y1)]
            d.path(ring, INK, .25, True, "#ffffff")
            d.hatch(ring, THIN, .9)
            d.text((X(h.low) + X(h.high)) / 2, y1 + 3.6, h.name, 2.0, INK,
                   "center")
    d.line(X(one.high) + 4, y0, X(one.high) + 9, y0, INK, .18)
    d.level(X(one.high) + 6, y0, base._height(one.z + one.tall))
    words = f"{num(one.wide * 100)} x {num(one.tall * 100)}"
    for a, b, h in spans:
        measured(d, X(a), X(b), dims, num((b - a) * 100, 0), words
                 if h is None and X(b) - X(a) > 12 else "")
        for p, q, n, many, apart, alone in _of_stirrups(one, a, b) \
                if h is None else ():
            text = f"{many} N{n}" + (f" c/{num(apart * 100)}" if apart
                                     else "") + (f" + {alone} N{n}"
                                                 if alone else "")
            wide = X(q) - X(p)
            measured(d, X(p), X(q), hoops, num((q - p) * 100, 0)
                     if wide > 5 else "", text, 1.9 if wide > 14 else 1.6)
    for b in lows:
        _pull(d, marks, b, X, k, first + b.lane * STEP, False)
    for b in skin:
        _pull(d, marks, b, X, k, first + (under + b.lane) * STEP + 1, False,
              True)
    _cut_out(d, one, X, y0, y1, ks, size)
    return d


def _pull(d: Draft, marks: Marks, b: _Bars, X, k: float, y: float, up: bool,
          skin: bool = False) -> None:
    """A bar pulled out of the beam, its legs towards it."""
    a, e = X(b.a), X(b.b)
    legs, s = b.legs, 1 if up else -1
    at = [(a, y), (e, y)]
    if legs[0]:
        at.insert(0, (a, y + s * min(legs[0] * k, 4.2)))
    if legs[1]:
        at.append((e, y + s * min(legs[1] * k, 4.2)))
    d.path(at, BAR, .5)
    c, long = (a + e) / 2, num((b.b - b.a) * 100, 0)
    d.text(c, y - 1.0 if up else y + 2.9, _said(marks, b, skin), 2.0, BAR,
           "center")
    if not base.said("bends"):
        return
    d.text(c, y + 2.7 if up else y - 1.0, long, 1.8, DIM, "center")
    for x, leg, align in ((a - 1, legs[0], "right"), (e + 1, legs[1],
                                                      "left")):
        if leg:
            d.text(x, y + s * 2.2 + .8, num(leg * 100, 0), 1.7, DIM, align)


def _cut_out(d: Draft, one: _Read, X, y0: float, y1: float, k: float,
             size: int) -> None:
    """Its cuts at the right, one for each arrangement, and its stirrups."""
    flat, marks = _flattened(one.run), one.marks
    kinds: dict = {}
    for c in _cuts(one.run, one.numbers):
        kinds.setdefault(tuple(sorted((round(z, 2), round(dd, 4))
                                      for _v, z, _n, dd in c["bars"])), c)
    x, low = X(one.high) + 20, 12.0
    d.zone(x, -1e3, 1e4, 1e4, size)
    for name, c in zip("ABCDEFG", kinds.values()):
        u = X(flat(c["x"]))
        near = [X(h.high) + text_width(h.name, 2.3) + 4 for h in one.holds
                if h.kind != "beam" and -1 < u - X(h.high) < text_width(
                    h.name, 2.3) + 4]     # clear of the name of a column
        u = max([u, *near])
        for y, s in ((y0 - 2.2, -1), (y1 + 2.2, 1)):
            d.path([(u + 2.2, y + s * 1.6), (u, y + s * 1.6), (
                u, y - s * .4)], INK, .3)
            d.text(u + 2.8, y + s * 1.6 + .9, name, 2.3, INK)
        w, h = c["b"] * k, c["h"] * k
        mid = x + w / 2 + 5
        named(d, mid, 4, f"{tr('Section').upper()} {name}-{name}",
              f"1:{size}")
        left = mid - w / 2
        d.box(left, 12, w, h, INK, .35, FACE)

        def at(v, z):
            return left + w / 2 + v * k, 12 + h - z * k
        ring = next(iter(c["rings"].values()), None)
        if ring is not None:
            p = np.array([at(v, z) for v, z in ring])
            a, b = p.min(0), p.max(0)
            stirrup(d, a[0], a[1], b[0] - a[0], b[1] - a[1], .28)
        rows: dict = {}
        for v, z, _n, dd in c["bars"]:
            d.circle(*at(v, z), max(.55, dd * k / 2), BAR, .1, BAR)
            rows.setdefault((round(z * 50), round(dd * 1000, 1)), []).append(
                at(v, z))
        ys = spread([float(np.mean([p[1] for p in v]))
                     for v in rows.values()], 3.4)
        for ((_z, dd), some), y in zip(rows.items(), ys):
            d.text(left + w + 2, y + .7, f"{len(some)} ø{num(dd)}", 1.8, INK)
        upright(d, left - 4, 12, 12 + h, num(c["h"] * 100))
        measured(d, left, left + w, 12 + h + 4, "", num(c["b"] * 100))
        x, low = left + w + 18, max(low, 12 + h)
    x, y = X(one.high) + 25, low + 13
    for n in sorted({n for n, _xs in one.hoops}):
        s, b = next((s, found[n][0]) for s, _r, _f, found in one.numbers
                    if n in found)
        if not b.closed:
            continue
        w, h = np.ptp(s.member.local(b.points)[:, 1:], axis=0) * k
        stirrup(d, x, y, w, h, .4)
        d.text(x + w + 1.5, y + h / 2 + .8, num(h / k * 100, 0), 1.8, DIM)
        d.text(x + w / 2, y + h + 2.8, num(w / k * 100, 0), 1.8, DIM,
               "center")
        d.text(x + w / 2, y + h + 6.4, marks.words(n, marks.rows[n - 1][
            "count"], cut=True).replace("  ", " "), 2.0, BAR, "center")
        x += max(w + 18, 34)

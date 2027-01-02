# SPDX-License-Identifier: GPL-3.0-or-later
"""A pile cap on paper, or several alike: from above with the bars over its
piles, and with its light meshes; cut, with its piles as far as they matter;
a pile across; and its bars in 3D."""
from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np
from shapely.geometry import Polygon

from core import calc_footings
from core.calc_drawings import (Marks, _drawing, _heading, _height,
                                _of_foundation, _on_plan, _patches,
                                _places, _runs, _seen, bulk_row, cage,
                                outlines)
from core.drafting import FACE, HOOP, INK, THIN, Draft, num
from core.i18n import tr

#: How much of a pile is shown under its cap, and of the column over it, m.
SHAFT, STUB = .70, .45


def _use(s, bar, b, piles: set) -> str:
    """What a bar of a cap is for."""
    if s.host in piles:
        return "spiral" if bar.closed else "pile"
    p = np.asarray(bar.points, float)
    if bar.closed:
        post = b.posts[0].plan.buffer(.02)
        return "hoop" if post.contains(Polygon(p[:, :2]).centroid) and np.ptp(
            p[:, 0]) * np.ptp(p[:, 1]) < 1.2 * b.posts[0].plan.envelope.area \
            else "side" if np.ptp(p[:, 2]) < .02 else "stirrup"
    ends = p[0, 2] - p[-1, 2]
    if len(p) < 3 or abs(ends) > .03:     # up into the column
        return "starter"
    if p[len(p) // 2, 2] > p[0, 2]:       # its ends down
        return "top"
    foot = b.z[0] + max(b.embedment + .02, b.cover)
    return "band" if p[:, 2].min() < foot + .04 - .012 else "mesh"


_ORDER = ("band", "mesh", "top", "side", "stirrup", "starter", "hoop", "pile",
          "spiral")


def _numbered(whole, g) -> tuple:
    """The bars by number, ``[(use, n, set, bars)]``, and their rows. Those
    of a mesh cut each to the edge of the cap have one number a way."""
    b, marks, sorts = g.of, Marks(), {}
    piles = set(g.pieces[1:])
    for n in g.pieces:
        for s in whole.sets.get(n, ()):
            s_ = SimpleNamespace(grade=s.grade, diameter=s.diameter, id=s.id,
                                 set=s.set, host=n)
            for x in s.bars:
                use = _use(s_, x, b, piles)
                way = ""
                if use in ("mesh", "top"):
                    p = np.asarray(x.points, float)[:, :2]
                    go = np.ptp(p, axis=0)
                    way = "x" if go[0] > go[1] else "y"
                key = _ORDER.index(use), way, round(s.diameter, 4), s.grade
                sorts.setdefault(key, (s_, []))[1].append(x)
    out = []
    for key in sorted(sorts):
        s, bars = sorts[key]
        use = _ORDER[key[0]]
        for n, some in marks.of(s, bars, one=use in ("mesh", "top")).items():
            s2 = SimpleNamespace(**{**s.__dict__, "bars": some})
            out.append((use, n, s2, some))
    return out, marks


def _cut_at(bars, low: float) -> list:
    """Bars as far down as ``low``."""
    out = []
    for x in bars:
        p = np.asarray(x.points, float)
        if p[:, 2].max() <= low:
            continue
        if p[:, 2].min() < low and not x.closed:
            p = p.copy()
            p[:, 2] = np.maximum(p[:, 2], low)
        out.append(SimpleNamespace(points=p, closed=x.closed,
                                   length=x.length))
    return out


def drawing(whole, g, _room=None, three: bool = True):
    """The cap ``g`` with all its bars."""
    b = g.of
    numbers, marks = _numbered(whole, g)
    k, scale = 40.0, "1:25"
    way = calc_footings.ways_of(b)[0]
    side = np.array((-way[1], way[0]))
    main = np.array(b.plan.exterior.coords)
    u, v = main @ way, main @ side
    post = np.array(b.posts[0].plan.exterior.coords)
    w0, h0 = np.ptp(u) * k, np.ptp(v) * k

    def above(p):
        return (float(p[:2] @ way) - u.min()) * k, (v.max() - float(
            p[:2] @ side)) * k

    def plan(words, uses) -> Draft:
        d = Draft()
        d.path([above(q) for q in main], INK, .45, True, FACE)
        for q in b.piles:
            x, y = above(np.array(q.at))
            d.circle(x, y, q.size / 2 * k, THIN, .2, "#f4f5f6")
        d.path([above(q) for q in post], INK, .3, True, "#ffffff")
        d.hatch([above(q) for q in post], INK, 1.0)
        taken: list = []
        for use, n, _s, bars in numbers:
            if use not in uses:
                continue
            if use == "band":             # all of them, as they lie
                for x in bars:
                    p = np.asarray(x.points, float)
                    d.path([above(p[p[:, 2].argmin()]), above(p[len(p) - 1 - p[
                        ::-1, 2].argmin()])], HOOP, .2)
            for some in _patches(bars):   # the longest says which way
                _on_plan(d, above, marks, n, sorted(
                    some, key=lambda x: -x.length), taken)
        _heading(d, 0, -9, words, scale)
        return d
    one = plan(tr("From above, bars over the piles"), ("band",))
    spots = [np.array([q.at]) for q in b.piles]
    row = 7.0
    for others, faces in (([post], True), (spots, False)):
        us, vs = (_places(main, a, others, faces) for a in (way, side))
        _runs(one, [(x - u.min()) * k for x in us], us, h0 + row, h0 + 1,
              True)
        _runs(one, [(v.max() - x) * k for x in vs], vs, -row, -1, False)
        row += 6.0
    one.dim((0, h0 + row), (w0, h0 + row), num(np.ptp(u) * 100), h0 + 1)
    one.dim((-row, 0), (-row, h0), num(np.ptp(v) * 100), -1)
    two = plan(tr("From above, meshes at the bottom and on top"), (
        "mesh", "top"))
    under = two.bounds[3]
    lines = _of_foundation(b)
    if grade := _pile_grade(b):
        lines.append(tr("Concrete of the piles C{n}", n=num(grade)))
    for i, words in enumerate(lines):
        two.text(0, under + 5 + 3.4 * i, words, 2.0, INK)

    d = Draft()
    d.add(one)
    _x0, _y0, x1, y1 = one.bounds
    right = x1 + 34.0                     # over its own dimensions
    cut = _section(b, numbers, marks, way, side, main, k, scale)
    d.add(cut, right, 0)
    low = max(y1, cut.bounds[3]) + 18.0
    d.add(two, 0, low)
    pile = _pile(b, numbers, marks)
    x = right - 16.0
    if pile is not None:
        d.add(pile, x, low)
        d.zone(x, low - 9, x + 42, low + 40, 10)
        x += 50.0
    if three:
        bars = [SimpleNamespace(diameter=s.diameter, set=s.set, bars=some)
                for _use_, _n, s, every in numbers
                if (some := _cut_at(every, b.z[0] - SHAFT))]
        boxes = [(u_.min(), v_.min(), b.z[0], u_.max(), v_.max(), b.z[1])
                 for u_, v_ in [main.T]]
        _heading(d, x, low - 9, tr("Bars in 3D"), tr("not to scale"))
        in3d = cage(bars, boxes, 62.0)
        d.add(in3d, x - in3d.bounds[0], low + 1 - in3d.bounds[1])
        d.zone(x, low - 6, x + 75, low + 90, 0)
    return _drawing((g.kind, g.name, g.storey, 0), g.name, scale, d, marks,
                    _amounts(whole, g), g.pieces)


def _pile_grade(b) -> int | None:
    """The class of the concrete of piles made there (NBR 6122, Table 4)."""
    made = calc_footings.CAST.get(b.piles[0].kind)
    return calc_footings._pile_concrete(b, made)[0] if made else None


def _amounts(whole, g) -> list:
    """The concrete of the cap, and that of its piles, of another class."""
    name, grade, solid, forms = bulk_row(whole, g)
    other = _pile_grade(g.of)
    if other is None or other == grade:
        return [(name, grade, solid, forms)]
    piles = sum(whole.volumes.get(p.piece) or math.pi * p.size ** 2 / 4
                * p.long for p in g.of.piles)
    return [(name, grade, solid - piles, forms), (
        f"{name}, {tr('piles')}", other, piles, 0.0)]


def _section(b, numbers, marks, way, side, main, k, scale) -> Draft:
    """The cap cut through its column, and what is seen of its piles."""
    d = Draft()
    low, high = b.z[0] - SHAFT, b.z[1] + STUB
    u = main @ way
    at_ = float(b.posts[0].at @ side)
    on = min((float(np.array(q.at) @ side) for q in b.piles), key=lambda t:
             abs(t - at_))

    def paper(t, z) -> tuple:
        return (t - u.min()) * k, (b.z[1] - z) * k

    def block(t0, t1, z0, z1) -> list:
        return [paper(t0, z0), paper(t1, z0), paper(t1, z1), paper(t0, z1)]
    d.cut(block(u.min(), u.max(), *b.z), width=.45)
    for c, r in sorted({(round(float(np.array(q.at) @ way), 3), q.size / 2)
                        for q in b.piles}):
        d.path(block(c - r, c + r, low, b.z[0] + b.embedment), INK, .25, True,
               "#eceff1")
        d.broken(paper(c - r, low), paper(c + r, low))
    t = np.array(b.posts[0].plan.exterior.coords) @ way
    d.path([paper(t.min(), b.z[1]), paper(t.min(), high), paper(
        t.max(), high), paper(t.max(), b.z[1])], INK, .3)
    d.broken(paper(t.min(), high), paper(t.max(), high))
    shown = []
    for use, n, s, bars in numbers:
        some = _cut_at(bars, low)
        if use in ("starter", "hoop"):    # seen beyond, where its column is
            for x in some:
                x.points = x.points + np.array([*(side * (on - at_)), 0.0])
        if some:
            shown.append((n, s, some))
    _seen(d, marks, shown, way, side, (on, .22), [np.array(
        [(u.min(), 0.0), (u.max(), 0.0)])], k, (u.min(), b.z[1]))
    h = b.h * k
    d.dim((-6, 0), (-6, h), num(b.h * 100), -1)
    d.line(-19, 0, -12, 0, INK, .2)
    d.level(-15.5, 0, _height(b.z[1]))
    top = (STUB * k) + 9.0
    _heading(d, 0, -top, tr("Section") + " A-A", scale)
    out = Draft()
    out.add(d, 0, top - 9.0)
    return out


def _pile(b, numbers, marks) -> Draft | None:
    """A pile across, with its bars, at 1:10."""
    bars = next(((n, s, some) for use, n, s, some in numbers
                 if use == "pile"), None)
    if bars is None:
        return None
    k, d = 100.0, Draft()
    n, s, some = bars
    q = min(b.piles, key=lambda q: min(math.dist(q.at, x.points[0][:2])
                                       for x in some))
    r = q.size / 2 * k
    mine = [x for x in some if math.dist(q.at, np.asarray(
        x.points)[0][:2]) < q.size / 2]
    d.circle(r, r, r, INK, .4, FACE)
    ring = next(((m, t, x) for use, m, t, x in numbers
                 if use == "spiral"), None)
    lines = [f"{len(b.piles)} x " + marks.words(n, len(mine), 0.0, True)]
    if ring is not None:
        m, t, x = ring
        across = float(np.ptp(np.asarray(x[0].points)[:, 0])) / 2 * k
        d.circle(r, r, across, HOOP, max(.3, t.diameter * k / 2))
        zs = sorted({round(float(np.mean(np.asarray(y.points)[:, 2])), 3)
                     for y in x if math.dist(q.at, np.mean(np.asarray(
                         y.points)[:, :2], 0)) < q.size / 2})
        apart = float(np.median(np.diff(zs))) if len(zs) > 1 else 0.0
        lines.append(f"{len(b.piles)} x " + marks.words(
            m, round(len(x) / len(b.piles)), apart, True))
    for x in mine:
        p = (np.asarray(x.points)[0][:2] - q.at) * k
        d.circle(r + p[0], r - p[1], max(s.diameter * k / 2, .5), INK, .1,
                 INK)
    _heading(d, 0, -9, f"{tr('Pile')} ø{num(q.size * 100)}", "1:10")
    for i, words in enumerate(lines):
        d.text(0, 2 * r + 5 + 3.6 * i, words, 2.0, INK)
    return d

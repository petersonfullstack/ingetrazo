# SPDX-License-Identifier: GPL-3.0-or-later
"""The columns of a storey on paper: of each, or of those alike, its two
faces with the bars, one of these by itself with its lap, the cut and the
stirrups. Storeys one over another whose columns are all the same are drawn
once."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from core import calc_drawings as base
from core.calc_drawings import (Drawing, Marks, _apart, _column_cut,
                                _drawing, _height, _tied, _zones, lift_bulk)
from core.drafting import BAR, DIM, FACE, HOOP, INK, Draft, num, text_width
from core.i18n import tr
from core.sheet_figures import measured, stirrup, upright


@dataclass
class Level:
    """The columns from one floor to the next: ``storeys`` are those where
    they are the same, the lowest first."""

    storeys: list
    #: The name of the floor they come from and of that they go to.
    low: str
    high: str
    #: Of each sort, ``(names of the columns, their lifts by storey)``.
    sorts: list = field(default_factory=list)
    z: tuple = (0.0, 0.0)


def _key(whole, lift) -> tuple:
    """What makes two lifts one drawing."""
    m = lift.member
    rows = []
    for sets in (whole.sets.get(lift.piece, ()), whole.lent.get(
            lift.piece, ())):
        rows.append(tuple(sorted((s.grade, round(s.diameter, 4), tuple(sorted(
            tuple((np.round(m.local(b.points) * 50 + .013).astype(int)).ravel()
                  .tolist()) for b in s.bars))) for s in sets)))
    size = tuple(round(v, 3) for v in m.size)
    return size, bool(m.round), round(m.height, 2), lift.concrete.grade, \
        *rows


def levels(whole, stacks) -> list[Level]:
    """The columns by storeys, from the lowest."""
    floors: dict = defaultdict(list)
    for g in stacks:
        for k, lift in enumerate(g.of):
            if whole.sets.get(lift.piece):
                floors[round(lift.member.z[1], 2)].append((g, k, lift))
    out: list = []
    for z, rows in sorted(floors.items()):
        sorts: dict = {}
        for g, _k, lift in rows:
            sorts.setdefault(_key(whole, lift), []).append((g.name, lift))
        g, k, lift = rows[0]
        name = whole.storeys.get(lift.storey, "") or _height(z)
        under = g.of[k - 1] if k else None
        low = tr("Foundation") if under is None else whole.storeys.get(
            under.storey, "") or _height(under.member.z[1])
        same = {key: tuple(n for n, _l in some)
                for key, some in sorts.items()}
        last = out[-1] if out else None
        if last is not None and last[1] == same and under is not None:
            last[0].storeys.append(lift.storey)
            last[0].high, last[0].z = name, (last[0].z[0], z)
            for (_names, by), some in zip(last[0].sorts, (
                    sorts[key] for key in same)):
                by.append([x for _n, x in some])
            continue
        one = Level([lift.storey], low, name, [(list(same[key]), [[
            x for _n, x in some]]) for key, some in sorts.items()],
            (float(lift.member.z[0]), z))
        out.append((one, same))
    return [one for one, _same in out]


def words_of(level: Level) -> str:
    """``N2 to N3``; of many, how many there are."""
    text = tr("{first} to {last}", first=level.low, last=level.high)
    n = len(level.storeys)
    return text if n < 2 else f"{text} ({n}x)"


def drawings(whole, level: Level, room=(560.0, 380.0)) -> list[Drawing]:
    """Those of a level, a drawing for each sort."""
    out = []
    order = sorted(level.sorts, key=lambda s: base._order(s[0][0]))
    for names, by in order:
        lifts = [x for some in by for x in some]
        first = by[0][0]
        d, marks = Draft(), Marks()
        scale = next((x for x in base.scales_of("columns", (50, 75, 100, 125))
                      if first.member.height * 1000 / x <= room[1] - 45), 150)
        size = 20 if max(first.size) < 1.4 else 50
        x = _lift(d, whole, first, marks, level, 1000.0 / scale,
                  1000.0 / size)
        d.zone(x, -1e3, 1e4, 1e4, size)
        text = f"{' = '.join(names)} · {words_of(level)}"
        vol, forms = map(sum, zip(*map(lift_bulk, lifts)))
        got = _drawing(("columns", names[0], level.storeys[0], 0), text,
                       f"1:{scale} / 1:{size}", d, marks, [(tr(
                           "Structural columns"), first.concrete.grade, vol,
                           forms)], tuple(x.piece for x in lifts))
        got.steel = [{**r, "count": r["count"] * len(lifts), "total": r[
            "total"] * len(lifts)} for r in got.steel]
        out.append(got)
    return out


def _lift(d: Draft, whole, lift, marks: Marks, level: Level, k: float,
          kc: float) -> float:
    """Its two faces and its cut; from where on it is at the scale of the
    cut."""
    m = lift.member
    hoops, long, here = [], [], []
    for s in sorted(whole.sets.get(lift.piece, ()), key=lambda s: (
            not s.bars[0].closed, not _tied(s))):
        for n, bars in marks.of(s).items():
            here.append((n, s, bars))
            if _tied(s):
                zs = sorted({round(float(b.points[:, 2].mean()), 3)
                             for b in bars})
                hoops.append((n, bars, zs))
                continue
            by: dict = {}
            for b in bars:
                by.setdefault((round(float(b.points[:, 2].min()), 2), round(
                    float(b.points[:, 2].max()), 2)), []).append(b)
            long += [(n, z, some) for z, some in by.items()]
    through = [(0, s, list(s.bars)) for s in whole.lent.get(lift.piece, ())]
    cut = _column_cut(m, [*here, *through])
    z0, z1 = map(float, m.z)
    turned = cut["b"] > cut["h"]          # its longer side stands in the cut
    wide, tall = sorted((cut["b"], cut["h"]))
    over = max([z[1] for _n, z, _b in long] + [z1]) - z1
    y0 = over * k + 5
    y1 = y0 + (z1 - z0) * k

    def Y(z):
        return y1 - (z - z0) * k
    spots = [(v, u) if turned else (u, v) for u, v, _n, _d in cut["bars"]]
    short = Y(z0) - Y(z1) < 34
    x = 14.5 if len(level.low) > 4 else 10.5
    places = hoops[0][2] if hoops else []

    def face(x, side, at) -> None:
        d.box(x, y0, side * k, y1 - y0, "", 0, FACE)
        for u in (x, x + side * k):
            d.line(u, y0 - 3, u, y1, INK, .3)
        for z in places:
            d.line(x + .5, Y(z), x + side * k - .5, Y(z), HOOP, .15)
        mid = (min(at) + max(at)) / 2 if at else 0.0
        top, foot = (long[0][1][1], long[0][1][0]) if long else (z1, z0)
        for u in sorted({round(v, 3) for v in at}):
            v = x + side * k / 2 + (u - mid) * k
            d.line(v, Y(top), v, Y(foot), BAR, .3)
    face(x, tall, [p[1] for p in spots])
    x += tall * k
    for n, (a, b), some in long:          # by itself, with its lap
        x += 5.5
        d.line(x, Y(b), x, Y(a), BAR, .45)
        if short:
            d.text(x + 1, min(Y(b) - 1.2, y0 - 4.2), marks.words(
                n, len(some)), 1.9, BAR, "center")
        else:
            d.text(x - .9, (Y(a) + Y(b)) / 2, marks.words(
                n, len(some), cut=True).replace("  ", " "), 2.0, BAR,
                "center", angle=-90)
        d.text(x + 2.6, (y0 + y1) / 2, num((z1 - z0) * 100, 0), 1.8, DIM,
               "center", angle=-90)
        if b - z1 > .08:
            d.text(x + 2.6, (y0 + Y(b)) / 2, num((b - z1) * 100, 0), 1.8,
                   DIM, "center", angle=-90)
    x += 5
    face(x, wide, [p[0] for p in spots])
    end = x + wide * k
    x = end + 5
    if hoops:
        n, _bars, zs = hoops[0]
        apart = _apart(max(_zones(zs), key=len))
        upright(d, x, y0, y1, f"{len(zs)} N{n}" + (
            f" c/{num(apart * 100)}" if apart and not short else ""))
    for y, z, name in ((y0, z1, _floor(whole, lift, level)), (
            y1, z0, level.low)):
        d.line(0, y, x + 1.5, y, INK, .2, "dash")
        d.text(0, y - 1, name, 2.0, INK, bold=True)
        d.text(0, y + 2.9, _height(z), 1.8, DIM)
    _cross(d, m, marks, cut, hoops, long, through, turned, x + 8.5,
           max(0.0, y0 - 8), kc, (0.0, y1 + 8.5) if short else None)
    return x + 3.0


def _floor(whole, lift, level: Level) -> str:
    return whole.storeys.get(lift.storey, "") or level.high


def _cross(d: Draft, m, marks: Marks, cut: dict, hoops, long, through,
           turned: bool, x: float, y: float, k: float, words) -> None:
    """Its cut with its stirrup beside it, and what each bar is."""
    b, h = cut["b"], cut["h"]
    w, t = (h * k, b * k) if turned else (b * k, h * k)

    def at(u, v) -> tuple:
        return (x + w / 2 + (v - h / 2) * k, y + t / 2 + u * k) if turned \
            else (x + w / 2 + u * k, y + t / 2 - (v - h / 2) * k)
    if cut["round"]:
        d.circle(x + w / 2, y + t / 2, w / 2, INK, .35, FACE)
    else:
        d.box(x, y, w, t, INK, .35, FACE)
    for ring in cut["rings"].values():
        p = np.array([at(u, v) for u, v in ring])
        a, e = p.min(0), p.max(0)
        if len(p) > 8:
            d.path(p.tolist(), BAR, .28, True)
        else:
            stirrup(d, *a, *(e - a), .28, 2.4)
    for some in cut["ties"].values():
        for p in some:
            d.path([at(u, v) for u, v in p], BAR, .28)
    for u, v, _n, dd in cut["bars"]:
        d.circle(*at(u, v), max(.55, dd * k / 2), BAR, .1, BAR)
    if cut["round"]:
        measured(d, x, x + w, y + t + 2.6, "", "ø" + num(b * 100))
    else:
        upright(d, x - 1.8, y, y + t, num(t / k * 100))
        measured(d, x, x + w, y + t + 2.6, "", num(w / k * 100))
    d.marks[-1][5] = DIM
    ring = next((bars[0] for _n, bars, _z in hoops if bars[0].closed), None)
    if ring is not None:
        s = np.ptp(m.local(ring.points)[:, :2], axis=0)
        s = s[::-1] if turned else s
        u = x + w + 4
        if len(ring.points) > 8:
            d.circle(u + s[0] * k / 2, y + s[1] * k / 2, s[0] * k / 2, BAR,
                     .35)
        else:
            stirrup(d, u, y, s[0] * k, s[1] * k, .35, 2.2)
            d.text(u + s[0] * k + 2.6, y + s[1] * k / 2, num(s[1] * 100, 0),
                   1.7, DIM, "center", angle=-90)
        d.text(u + s[0] * k / 2, y - 1, num(s[0] * 100, 0), 1.7, DIM,
               "center")
    left, v = words or (x - 4, y + t + 9.5)
    for n, bars, _z in hoops:
        text = marks.words(n, len(bars), cut=True).replace("  ", " ")
        d.text(left, v, text, 1.9, BAR)
        if not bars[0].closed:            # a tie, as it is bent
            u = left + text_width(text, 1.9) + 2
            d.path([(u + 1, v - .2), (u, v - .5), (u, v - 1.4), (
                u + 5, v - 1.4), (u + 5, v - .5), (u + 4, v - .2)], BAR, .3)
        v += 3.6
    for n, _z, some in long:
        d.text(left, v, marks.words(n, len(some), cut=True).replace(
            "  ", " "), 1.9, BAR)
        v += 3.6
    for _n, s, bars in through:
        d.text(left, v, tr("{n} ø{d} from the lift below", n=len(bars),
                           d=num(s.diameter * 1000)), 1.9, BAR)
        v += 3.6

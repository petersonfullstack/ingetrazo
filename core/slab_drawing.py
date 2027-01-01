# SPDX-License-Identifier: GPL-3.0-or-later
"""The bars of the slabs of a storey on paper, as they are drawn in Brazil: the
bottom ones on a plan and the top ones on another, over the formwork in thin
lines (P. S. Bastos, "Lajes de Concreto", Unesp Bauru, 2015, 3.15; R. M.
Corrêa, "Apostila de Desenho de Estrutura de Concreto Armado", UFRJ, 6 and
12). One bar stands for all those alike side by side, with its words along it
and the lengths of its parts under it; how far they go is only drawn where
that is not the whole panel. Words lie on nothing else: on the one of the
bars where there is room or, where there is none, aside with a line to it."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import shapely
from shapely.geometry import Polygon
from shapely.ops import polylabel, unary_union

from core.calc_drawings import (Drawing, Marks, _added, _corners, _drawing,
                                _outline, _overlap, _Plan, _tied, bulk_row,
                                cut_text, on_top)
from core.drafting import BAR, DIM, HOOP, INK, num, text_width
from core.i18n import tr

#: Bars of a joist are this near, and one joist from the next no farther, m.
SPOT, NEXT = .045, .82
#: What is under the bars: beams, edges and columns, and the height of the
#: words, mm.
PALE, GREY, WORDS, SMALL = "#a4aaae", "#c9cdd0", 2.0, 1.7


@dataclass
class Group:
    """Equal bars side by side."""

    n: int
    bars: list
    #: The way they go and the way from one to the next, in plan.
    way: np.ndarray
    beside: np.ndarray
    #: Where each is across, in order, and the order.
    at: np.ndarray
    order: list
    #: How many in each joist, and from one place to the next, m.
    each: int = 1
    apart: float = 0.0

    #: The bars are of the ribs of their slab.
    ribs: bool = False

    def words(self, marks: Marks) -> str:
        """``30 N3 ø10 c/20 C=691``; of ribs, how many in each of them:
        ``20 N12 2 ø6.3 c/N C=980``."""
        if self.ribs:
            r = marks.rows[self.n - 1]
            return f"{len(self.bars)} N{self.n} {self.each} " \
                f"ø{num(r['d'])} c/N  C={cut_text(r)}"
        if self.each > 1:
            return f"{self.each}x" + marks.words(
                self.n, len(self.bars) // self.each, self.apart, True)
        return marks.words(self.n, len(self.bars), self.apart, True)


def _way(b) -> np.ndarray:
    """The way the longest part of a bar goes in plan, to the right or up."""
    go = np.diff(b.points[:, :2], axis=0)
    w = go[int(np.hypot(*go.T).argmax())]
    w = w / max(float(np.hypot(*w)), 1e-9)
    return -w if w[0] < -1e-6 or abs(w[0]) < 1e-6 and w[1] < 0 else w


def groups_of(found: dict) -> list[Group]:
    """The bars of each number in each slab, ``{(n, slab): bars}``, by groups
    of those that lie side by side from and to the same line."""
    out = []
    for (n, _host), bars in found.items():
        rows: dict = {}
        for b in bars:
            w = _way(b)
            u = b.points[:, :2] @ w
            key = next((k for k in rows if abs(float(np.dot(k[:2], w))) > .99
                        and abs(k[2] - u.min()) < .16
                        and abs(k[3] - u.max()) < .16), None)
            if key is None:
                key = (float(w[0]), float(w[1]), float(u.min()),
                       float(u.max()))
            rows.setdefault(key, []).append(b)
        for key, some in rows.items():
            w = np.array(key[:2])
            side = np.array((-w[1], w[0]))
            v = np.array([float((b.points[:, :2].min(0) + b.points[:, :2].max(
                0)) @ side / 2) for b in some])
            order = np.argsort(v)
            spots = [[order[0]]]
            for i in order[1:]:
                if v[i] - v[spots[-1][-1]] < SPOT:
                    spots[-1].append(i)
                else:
                    spots.append([i])
            runs: list = []
            for spot in spots:
                c = float(v[spot].mean())
                last = runs[-1] if runs else None
                step = c - last["at"][-1] if last else 0.0
                if last is None or step > NEXT or len(spot) != last["each"] \
                        or len(last["at"]) > 1 and abs(
                            step - last["step"]) > .06:
                    runs.append({"each": len(spot), "at": [c], "step": 0.0,
                                 "who": list(spot)})
                    continue
                last["step"] = step
                last["at"].append(c)
                last["who"] += spot
            for r in runs:
                who = r["who"]
                steps = np.diff(r["at"])
                near = np.diff(sorted(v[who])) if len(who) > 1 else ()
                out.append(Group(
                    n, [some[i] for i in who], w, side, v[who], who,
                    r["each"] if len(r["at"]) > 1 else 1,
                    round(float(np.median(steps if len(steps) else near))
                          / .005) * .005 if len(who) > 1 else 0.0))
    return out


class _Room:
    """What is taken on a plan, mm."""

    def __init__(self) -> None:
        self.hard: list = []              # nothing may lie on these
        self.soft: list = []              # better not on these
        self.said: list = []              # the words, over every line

    def cost(self, box) -> float:
        return sum(_overlap(box, t) for t in self.hard) * 4 + sum(
            _overlap(box, t) for t in self.soft)


def _around(points, gap=.3) -> tuple:
    p = np.array(points)
    return (*(p.min(0) - gap), *(p.max(0) + gap))


def _placed(p: _Plan, marks: Marks, g: Group, room: _Room) -> dict:
    """Which of its bars is drawn, and where its words go."""
    words = g.words(marks)
    wide = text_width(words, WORDS, True)
    go = np.array(p.at(g.way)) - np.array(p.at((0.0, 0.0)))
    k = float(np.hypot(*go))
    turn = (math.degrees(math.atan2(go[1], go[0])) + 90) % 180 - 90
    turn = -90.0 if turn > 89.9 else turn
    r = math.radians(turn)
    along = np.array((math.cos(r), math.sin(r)))
    up = np.array((math.sin(r), -math.cos(r)))
    best = None
    many = len(g.bars)
    ranks = np.argsort(g.at)
    picks = {int(ranks[min(int(many * f), many - 1)]): abs(f - .5) for f in (
        np.linspace(.04, .96, 13) if many > 1 else (.5,))}
    for i, off in picks.items():
        b = g.bars[i]
        q = b.points[:, :2]
        c = np.array(p.at((q.min(0) + q.max(0)) / 2))
        long = float(np.ptp(q @ g.way)) * k
        line = _around([c - along * long / 2, c + along * long / 2], .5)
        bar = room.cost(line) * 1.5
        slide = abs(long - wide) / 2
        # The lengths of its legs go at its ends.
        z = b.points[:, 2]
        legs = [end for end, drop in ((-1, abs(z[1] - z[0])), (1, abs(
            z[-1] - z[-2]))) if drop > .02] if len(b.points) > 2 else []
        if float((q[-1] - q[0]) @ g.way) * float(go @ along) < 0:
            legs = [-e for e in legs]
        marks_ = [_around([c + along * e * (long / 2 + .5), c + along * e * (
            long / 2 + 3.2) + up * 1.2, c + along * e * (long / 2 + .5)
            - up * 1.2], .2) for e in legs]
        past = (long + wide) / 2 + 1.2    # before or after the bar
        for side in (1, -1):
            lift = up * (.8 if side > 0 else -.8 - WORDS)
            for shift in (0, .5, -.5, .9, -.9, 1.2, -1.2) if slide else (0,):
                base = c + along * shift * slide + lift
                spot = _around([base + along * u + up * v for u in (
                    -wide / 2, wide / 2) for v in (0, WORDS)], .25)
                cost = bar + room.cost(spot) + off * .8 + abs(shift) * .1 + (
                    side < 0) * .1 + 3 * sum(_overlap(spot, m)
                                             for m in marks_)
                if best is None or cost < best[0]:
                    best = cost, i, base, spot, line, room.cost(spot)
        for end in (1, -1):
            base = c + along * end * (past + 3.6 * (end in legs)) \
                - up * WORDS / 2
            spot = _around([base + along * u + up * v for u in (
                -wide / 2, wide / 2) for v in (0, WORDS)], .25)
            cost = bar + room.cost(spot) + off * .8 + 1.2
            if best is None or cost < best[0]:
                best = cost, i, base, spot, line, room.cost(spot)
    return {"cost": best[5], "pick": best[1], "base": best[2],
            "box": best[3], "line": best[4], "turn": turn, "words": words,
            "wide": wide, "along": along, "up": up, "scale": k}


def _aside(room: _Room, got: dict, middle, size: tuple) -> tuple | None:
    """A free place for level words near a bar, and the box they take."""
    wide, best = got["wide"], None
    for far in np.arange(5.0, 46.0, 2.5):
        for a in np.arange(0, 2 * math.pi, math.pi / 12):
            c = middle + far * np.array((math.cos(a), math.sin(a)))
            box = (c[0] - wide / 2 - .4, c[1] - WORDS - .4,
                   c[0] + wide / 2 + .4, c[1] + .9)
            if box[0] < -22 or box[2] > size[0] + 22 or box[1] < -16 \
                    or box[3] > size[1] + 16:
                continue
            cost = room.cost(box) * 3 + far * .05
            if best is None or cost < best[0]:
                best = cost, c, box
        if best is not None and best[0] < far * .05 + .05:
            break
    return best


def _drawn(p: _Plan, marks: Marks, g: Group, room: _Room) -> None:
    d, got = p.d, _placed(p, marks, g, room)
    b = g.bars[got["pick"]]
    q = _corners(b)
    line = [np.array(p.at(v)) for v in q]
    small = float(np.ptp(q[:, :2], axis=0).max()) < .36
    # Its bends are drawn lying, towards the side the others go to.
    side = np.array(p.at(g.beside)) - np.array(p.at((0.0, 0.0)))
    side = side / max(float(np.hypot(*side)), 1e-9)
    if g.at[got["pick"]] > float(np.mean(g.at)):
        side = -side
    flat = [line[0]]
    for u, v, a, e in zip(line, line[1:], q, q[1:]):
        drop = abs(e[2] - a[2])
        flat.append(flat[-1] + (v - u) + (side * min(max(
            drop * 60, 1.5), 3) * (1 if e[2] > a[2] else -1)
            if drop > .02 else 0))
    # Its longest part stays where it is.
    j = int(np.hypot(*np.diff(np.array(line), axis=0).T).argmax())
    move = line[j] - flat[j]
    flat = [v + move for v in flat]
    d.path(flat, BAR, .5)
    line = line[j:j + 2]
    room.hard.append(got["line"])
    room.soft.append(_around(flat, .2))
    middle = np.mean(line, 0)
    aside = small or got["cost"] > .9
    if aside and not small:
        _parts(p, q, flat, got, room, j)
    if aside and (spot := _aside(
            room, got, middle, (p.w, p.h))) and (
                small or spot[0] < got["cost"]):
        _cost, c, box = spot
        room.hard.append(box)
        # From the nearer end of the words to the nearest of the bar.
        end = min((np.array((c[0] + s * got["wide"] / 2, c[1] + .5))
                   for s in (-1, 1)), key=lambda e: float(np.hypot(
                       *(e - middle))))
        far = np.hypot(*(line[-1] - line[0])) or 1.0
        t = float(np.clip((end - line[0]) @ (line[-1] - line[0])
                          / far ** 2, .15, .85))
        d.line(*(line[0] + (line[-1] - line[0]) * t), *end, BAR, .13)
        d.line(c[0] - got["wide"] / 2, c[1] + .5, c[0] + got["wide"] / 2,
               c[1] + .5, BAR, .13)
        room.said.append((*c, got["words"], 0.0))
    else:
        room.hard.append(got["box"])
        room.said.append((*got["base"], got["words"], got["turn"]))
    if not aside:                         # of an edge: in its typical detail
        _parts(p, q, flat, got, room, j)
    if len(g.bars) > 1 and not _all_over(p, g):
        _reach(p, g, got, room)


def _parts(p: _Plan, q, flat, got: dict, room: _Room, j: int) -> None:
    """The lengths of the parts of a bar that is bent or that goes over a
    beam: on each side of its axis, and of its legs."""
    d, up, along = p.d, got["up"], got["along"]
    under = -1 if float((got["base"] - flat[j]) @ up) > -.2 else 1
    a, e = flat[j], flat[j + 1]
    if float((e - a) @ along) < 0:
        a, e = e, a
    long = float(np.linalg.norm(q[j + 1, :2] - q[j, :2]))
    cuts = []
    for b in p.st.beams:
        p0, p1 = (np.array(v[:2], float) for v in (b.path[0], b.path[-1]))
        hit = shapely.LineString([q[j, :2], q[j + 1, :2]]).intersection(
            shapely.LineString([p0, p1]))
        if hit.geom_type == "Point" and abs(float((p1 - p0) @ (q[
                j + 1, :2] - q[j, :2]))) < .2 * long * np.hypot(*(p1 - p0)):
            f = float(np.hypot(*(np.array(p.at(hit.coords[0])) - a))
                      / max(np.hypot(*(e - a)), 1e-9))
            if .15 < min(f * long, (1 - f) * long):
                cuts.append(f)
    bent = len(q) > 2
    if not bent and (not cuts or long > 3.5):
        return
    stops = [0.0, *(sorted(cuts) if long < 3.5 and len(cuts) == 1 else ()),
             1.0]
    for x, y in zip(stops, stops[1:]):
        c = a + (e - a) * (x + y) / 2 + up * under * (
            .7 if under > 0 else SMALL + .7)
        words = num((y - x) * long * 100, 0)
        room.said.append((*c, words, got["turn"], SMALL, DIM))
        wide = text_width(words, SMALL)
        room.hard.append(_around([c + along * u + up * v for u in (
            -wide / 2, wide / 2) for v in (0, SMALL)], .2))
    for k, (u, v) in enumerate(zip(q, q[1:])):
        leg = float(np.linalg.norm(v - u))
        if k == j or leg < .02:
            continue
        tip = flat[k] if k < j else flat[k + 1]
        root = flat[k + 1] if k < j else flat[k]
        out = along * (1 if float((root - (a + e) / 2) @ along) > 0 else -1)
        words = num(leg * 100, 0)
        c = (tip + root) / 2 + out * (text_width(words, SMALL) / 2 + .7) \
            - up * SMALL / 2
        room.said.append((*c, words, got["turn"], SMALL, DIM))


def _all_over(p: _Plan, g: Group) -> bool:
    """Whether the bars go all across the panel they are in."""
    b = g.bars[len(g.bars) // 2].points[:, :2]
    c = shapely.Point((b.min(0) + b.max(0)) / 2)
    some = [x.area for x in p.s.panels if x.storey == p.st.key
            and x.area.buffer(.3).contains(c)]
    wide = [float(np.ptp(np.array(a.exterior.coords) @ g.beside))
            for a in some]
    return bool(wide) and float(np.ptp(g.at)) + 2 * max(
        g.apart, .15) > .85 * min(wide)


def _reach(p: _Plan, g: Group, got: dict, room: _Room) -> None:
    """How far the bars go, across them: a line with its arrows."""
    u = [(float((b.points[:, :2] @ g.way).min()), float((
        b.points[:, :2] @ g.way).max())) for b in g.bars]
    lo, hi = max(v[0] for v in u), min(v[1] for v in u)
    b = g.bars[got["pick"]]
    own = float((b.points[:, :2].min(0) + b.points[:, :2].max(0))
                @ g.way / 2)
    if hi - lo < .05:
        lo = hi = own
    first, last = float(min(g.at)), float(max(g.at))
    here = float(g.at[got["pick"]])

    def ends(t) -> tuple:
        return tuple(np.array(p.at(g.way * t + g.beside * v))
                     for v in (first, last, here))

    def cost(t) -> float:
        a, e, _m = ends(t)
        # It goes over the bars that are its own, not over the words.
        return sum(_overlap(_around([a, e], .25), o) for o in room.hard
                   if o is not got["line"]) * 2 + abs(t - own) * .1
    t = min((lo + (hi - lo) * f for f in (
        .5, .42, .58, .34, .66, .25, .75, .17, .83, .1, .9)), key=cost)
    a, e, m = ends(t)
    d = p.d
    d.line(*a, *e, BAR, .13)
    s = (e - a) / max(float(np.hypot(*(e - a))), 1e-9)
    n = np.array((-s[1], s[0]))
    for tip, sign in ((a, 1), (e, -1)):
        d.path([tip, tip + s * sign * 1.8 + n * .5, tip + s * sign * 1.8
                - n * .5], BAR, .1, True, BAR)
    d.circle(*m, .5, BAR, .2, "#ffffff")
    room.soft.append(_around([a, e], .3))


def _under(whole, s, st, shape, room) -> tuple:
    """The plan the bars go on, pale, and what its names take."""
    p = _Plan(whole, s, st, shape, room, "slabs")
    d, taken = p.d, _Room()
    begin = len(d.marks)
    p.edges()
    p.beams(names=False, width=.2)
    for m in d.marks[begin:]:
        m[2] = PALE
    names = s.names()
    for c in s.read.columns:
        if not c.z[0] - .10 < st.z <= c.z[1] + .10:
            continue
        ring = [p.at(q) for q in c.outline().exterior.coords]
        d.path(ring, PALE, .2, True, GREY)
        x0, y0, x1, y1 = _around(ring, 0)
        taken.said.append(((x0 + x1) / 2, (y0 + y1) / 2 + .7, names.get(
            c.id, ""), 0.0, 1.9, INK))
        taken.soft.append((x0, y0, x1, y1))
        taken.hard.append((x0 + 1, y0 + .5, x1 - 1, y1 - .5))
    for x in s.panels:
        if x.storey == st.key:
            holes = unary_union([Polygon(h) for h
                                 in x.slab.outline.interiors])
            c = x.area.centroid if holes.is_empty else polylabel(max(
                shapely.get_parts(x.area.difference(holes)),
                key=lambda q: q.area), .10)
            u, v = p.at((c.x, c.y))
            d.circle(u, v, 4.2, INK, .25, "#ffffff")
            d.text(u, v + .9, x.name, min(2.2, 2.2 * 7.4 / max(
                text_width(x.name, 2.2, True), 1e-6)), INK, "center", True)
            taken.hard.append((u - 4.4, v - 4.4, u + 4.4, v + 4.4))
    return p, taken


def slab(whole, g, s, room=(560.0, 380.0)) -> list[Drawing]:
    """The bars of the slabs of a storey: those below and those on top, and
    each way by itself when they are many; one number for bars alike on all
    of the plans."""
    floor = g.of
    st = next(st for st in s.storeys if st.key == g.storey)
    marks, out = Marks(), []
    shape = _outline(s, st)
    slopes = {p.id: p for p in s.read.slabs}
    faces: dict = {False: [], True: []}
    for n in g.pieces:
        for r in whole.sets.get(n, ()):
            faces[on_top(r, floor.z[int(r.host)], slopes.get(int(
                r.host)))].append(r)
    names = ", ".join(sorted({f"h={num(f.h * 100)}" for f in floor.fields}))
    for top, some in faces.items():
        if not some:
            continue
        studs, ways = [], {0: [], 1: []}
        for r in sorted(some, key=lambda r: r.bars[0].length):
            if _tied(r) or str((r.set or {}).get("partition")) == "ring":
                studs.append(r)
                continue
            for w in (0, 1):
                here = [b for b in r.bars if (abs(_way(b)[0]) < .7) == bool(
                    w)]
                if here:
                    ways[w].append((r, here))
        for i, rows in enumerate([[*ways[0], *ways[1]]]):
            before = {r["n"]: dict(r) for r in marks.rows}
            p, taken = _under(whole, s, st, shape, room)
            areas: dict = {}
            for x in s.panels:
                if x.storey == st.key:
                    areas.setdefault(int(x.piece), {})[x.name] = x.area
            made = groups_of(_numbered(marks, rows, areas))
            ribbed = {f.piece for f in floor.fields if f.joists}
            drawn_ = {id(b) for r, bars in rows if int(r.host) in ribbed
                      and (r.set or {}).get("partition") == "joist"
                      for b in bars}
            for group in made:
                group.ribs = id(group.bars[0]) in drawn_
            # First those with the fewest places to go.
            for group in sorted(made, key=lambda q: (len(q.bars) > 1, float(
                    np.ptp(q.at)) * float(np.ptp(q.bars[0].points[
                        :, :2] @ q.way)))):
                _drawn(p, marks, group, taken)
            for x, y, words, turn, *look in taken.said:
                size, color = look or (WORDS, BAR)
                p.d.text(x, y, words, size, color, "center", not look, turn,
                         True)
            for r in studs if i == 0 else ():
                for n, bars in marks.of(r).items():
                    for b in bars:
                        p.d.circle(*p.at(b.points[:, :2].mean(0)), .35,
                                   HOOP, .2)
                    q = p.at(np.max([b.points[:, :2].max(0) for b in bars],
                                    0))
                    p.d.leader(*q, q[0] + 6, q[1] - 6, marks.words(
                        n, len(bars), cut=True), HOOP)
            words = tr("Slabs of {storey}, top bars", storey=st.name) if top \
                else tr("Slabs of {storey}, bottom bars", storey=st.name)
            got = _drawing((g.kind, g.name, g.storey, int(top)),
                           f"{words} ({names})", f"1:{p.scale}", p.d, None,
                           [] if out else [bulk_row(whole, g)], g.pieces)
            got.steel = _added(marks, before)
            out.append(got)
    return out


def _numbered(marks: Marks, rows, areas) -> dict:
    """The bars of some sets by their number and the panel of their slab
    their middle is in or nearest to, of ``{slab: {panel: area}}``."""
    out: dict = {}
    for r, bars in rows:
        for n, some in marks.of(r, bars).items():
            mids = np.array([(b.points[:, :2].min(0) + b.points[:, :2].max(
                0)) / 2 for b in some])
            own = areas.get(int(r.host)) or {"": Polygon()}
            far = np.array([shapely.distance(a, shapely.points(mids))
                            for a in own.values()])
            for b, k in zip(some, np.nan_to_num(far).argmin(0)):
                out.setdefault((n, list(own)[k] or str(r.host)),
                               []).append(b)
    return out

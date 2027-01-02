# SPDX-License-Identifier: GPL-3.0-or-later
"""The foundation on paper: each footing or cap where it is, with its piles
numbered, and the ground beams that tie one to the next; round the plan, lined
up with it, a cut of the foundation along each side of the building; and the
tables of what comes down and of where each pile goes."""
from __future__ import annotations

import math

import numpy as np
import shapely
from shapely import unary_union
from shapely.geometry import LineString, Polygon, box

from core import calc_footings
from core.calc_drawings import (WEB, _drawing, _height, _near, _order, _Plan,
                                outlines)
from core.drafting import CONCRETE, FACE, INK, THIN, Draft, num, text_width
from core.i18n import tr

#: How far over the foundation the beams that tie it are, at the most, m.
TIES = 1.5
#: How much of the columns and of the piles the cuts show, m.
STUB, SHAFT = .45, 1.10
#: How far from a row a column still is of it, m.
ROW = .45


def ground_beams(s, groups) -> list:
    """The beams of the ground floor, that go from one foundation to the
    next."""
    top = max((g.of.z[1] for g in groups), default=-1e9)
    return [b for b in s.read.beams if top - 1.0 < max(b.z) <= top + TIES]


def piles_of(groups) -> list:
    """The piles by number, as the plan is read: ``(number, pile, group)``."""
    rows = [(p, g) for g in sorted(groups, key=lambda g: _order(
        g.name.rpartition(" ")[2])) if getattr(g.of, "kind", "") == "cap"
            for p in sorted(g.of.piles, key=lambda p: (
                -round(p.at[1], 1), p.at[0]))]
    return [(k + 1, p, g) for k, (p, g) in enumerate(rows)]


def _size(g) -> str:
    """How big a foundation is, cm."""
    b = g.of
    if getattr(b, "kind", "") == "caisson":
        return f"ø{num(b.piles[0].size * 100)}"
    x0, y0, x1, y1 = Polygon(outlines(g)[0][0]).bounds
    return "x".join(num(v * 100, 0) for v in (
        x1 - x0, y1 - y0, b.z[1] - b.z[0]))


def _piles_words(b) -> str:
    if getattr(b, "kind", "") != "cap":
        return ""
    n = len(b.piles)
    return tr("{n} piles ø{d}" if n > 1 else "{n} pile ø{d}", n=n, d=num(
        b.piles[0].size * 100))


def drawings(whole, s, room=(560.0, 380.0)) -> list:
    """Where each foundation is, how big and how deep, tied by its beams, and
    what comes down on it."""
    groups = [g for g in whole.groups if g.kind == "footings"
              and g.of is not None]
    if not groups:
        return []
    beams = ground_beams(s, groups)
    out = [_plan(whole, s, groups, beams, room)]
    out.append(_drawing(("foundation", tr("Foundation"), "", 1), tr(
        "Loads on the foundation (characteristic)"), "", _loads(groups)))
    if piles := piles_of(groups):
        out.append(_drawing(("foundation", tr("Foundation"), "", 2), tr(
            "Where the piles go"), "", _places(piles)))
    return out


# ---- the plan ------------------------------------------------------------------------------

def _plan(whole, s, groups, beams, room):
    shapes = [Polygon(outlines(g)[0][0]) for g in groups]
    plans = [LineString([v[:2] for v in b.path]).buffer(
        b.section.size[0] / 2, cap_style="flat") for b in beams]
    sides = _sides(groups) if beams else []
    about = 110.0 if sides else 0.0
    ground = next((st for st in s.storeys if st.beams and beams and any(
        o.id == beams[0].id for o in st.beams)), None)
    p = _Plan(whole, s, ground or (s.storeys[0] if s.storeys else None),
              unary_union([*shapes, *plans]),
              (room[0] - about, room[1] - about), "foundation")
    d = p.d
    solid = unary_union(plans) if plans else Polygon()
    numbers = {id(q): n for n, q, _g in piles_of(groups)}
    xs, ys, words = [], [], []
    for g, shape in zip(groups, shapes):  # what is under, and the beams over
        b = g.of
        rings = outlines(g)[0]
        p.ring(rings[0], INK, .45, fill=FACE)
        for ring in rings[1 + len(getattr(b, "posts", ())) + len(getattr(
                b, "piles", ())):]:
            p.ring(ring, INK, .25)
        for q in b.piles if b.kind == "cap" else ():
            d.circle(*p.at(q.at), q.size / 2 * p.k, INK, .25, "#ffffff")
    for part in getattr(solid, "geoms", [solid]):
        for piece in _whole(part):
            p.ring(piece, "", 0, fill=WEB)
    for ring in (*_rings(solid), *_holes(solid)):
        p.ring(ring, INK, .3)
    # A foundation as high as its beams, or higher, is not under them.
    for g, shape in zip(groups, shapes):
        if beams and g.of.z[1] > max(max(b.z) for b in beams) - .02:
            p.ring(outlines(g)[0][0], INK, .45, fill=FACE)
    for g, shape in zip(groups, shapes):
        b = g.of
        posts = getattr(b, "posts", ())
        for q in b.piles if b.kind == "cap" else ():
            x, y = p.at(q.at)
            r = q.size / 2 * p.k
            d.circle(x, y, r, INK, .25)
            for dx, dy in ((r + 1, 0), (0, r + 1)):
                d.line(x - dx, y - dy, x + dx, y + dy, THIN, .1, "axis")
            name = f"E{numbers[id(q)]}"
            high = min(1.7, 1.7 * 1.5 * r / text_width(name, 1.7, True))
            d.text(x, y + high / 2, name, high, INK, "center", True,
                   backed=True)
        for q in posts:
            ring = np.array(q.plan.exterior.coords)
            p.ring(ring, INK, .3, fill=INK)
            x, y = p.at(q.at)
            u, v = p.at(ring.max(0))
            if len(posts) > 1:
                d.text(u + .8, v - .6, q.name, 2.0, INK, bold=True)
            xs.append(q.at[0])
            ys.append(q.at[1])
        if len(posts) == 1:               # the column, and what is under it
            m = whole.members.all.get(posts[0].piece)
            size = _size(g).split("x")
            words.append((shape, [
                (posts[0].name, 2.3, True),
                ("x".join(num(c * 100) for c in getattr(m, "size", ())), 1.8,
                 False), (_piles_words(b) or g.name.rpartition(" ")[0], 1.8,
                          False), ("x".join(size[:2]), 1.8, False),
                *([("h=" + size[2], 1.8, False)] if len(size) > 2 else [])]))
    for shape, lines in words:
        _said(p, shape, lines, unary_union([solid, *(
            o for o in shapes if o is not shape)]))
    _names(p, s, beams, unary_union(shapes))
    if xs:
        p.bubbles(xs, ys)
        p.axes(xs, ys)
    _round(whole, s, p, groups, beams, sides)
    return _drawing(("foundation", tr("Foundation"), "", 0), tr(
        "Formwork of the foundation and of its beams" if beams else
        "Foundation: places and loads"), f"1:{p.scale}", d)


def _rings(shape) -> list:
    return [np.array(g.exterior.coords) for g in getattr(
        shape, "geoms", [shape]) if g.geom_type == "Polygon"
            and not g.is_empty]


def _holes(shape) -> list:
    return [np.array(h.coords) for g in getattr(shape, "geoms", [shape])
            if g.geom_type == "Polygon" for h in g.interiors]


def _whole(shape) -> list:
    """An outline with holes in pieces without any, to be filled."""
    if shape.is_empty or shape.geom_type != "Polygon":
        return []
    if not shape.interiors:
        return [np.array(shape.exterior.coords)]
    x0, y0, x1, y1 = shape.bounds
    c = Polygon(shape.interiors[0]).representative_point()
    return [ring for half in (
        box(x0 - 1, y0 - 1, c.x, y1 + 1), box(c.x, y0 - 1, x1 + 1, y1 + 1))
            for g in shapely.get_parts(shape.intersection(half))
            for ring in _whole(g)]


def _said(p, shape, lines, others) -> None:
    """The words of a foundation beside it, at the corner where they lie on
    the least of what else is there."""
    wide = max(text_width(t, h, b) for t, h, b in lines) + .6
    high = 2.9 * len(lines)
    x0, y0, x1, y1 = shape.bounds
    (left, top), (right, low) = p.at((x0, y1)), p.at((x1, y0))
    spots = [(right + .9, top, "left"), (right + .9, low - high, "left"),
             (left - .9, top, "right"), (left - .9, low - high, "right")]

    def on(spot) -> float:
        x, y, side = spot
        x = x if side == "left" else x - wide
        room = Polygon([(p.x0 + u / p.k, p.y1 - v / p.k) for u, v in (
            (x, y), (x + wide, y), (x + wide, y + high), (x, y + high))])
        return round(room.intersection(others).area * p.k ** 2, 0)
    x, y, side = min(spots, key=on)
    for w, (text, size, bold) in enumerate(lines):
        p.d.text(x, y + 2.3 + 2.9 * w, text, size, INK if bold else THIN,
                 side, bold, backed=True)


def _names(p, s, beams, held) -> None:
    """The name and the size of each beam, along its longest free part."""
    seen = set()
    pieces = {b.id: b for b in beams}
    plans = {b.id: LineString([v[:2] for v in b.path]) for b in beams}
    for line in s.lines:
        some = [pieces[n] for n in line.pieces if n in pieces]
        if not some or line.name in seen:
            continue
        seen.add(line.name)
        others = unary_union([held, *(
            q.buffer(.25) for n, q in plans.items() if n not in line.pieces)])
        free = []
        for b in some:
            rest = plans[b.id].difference(others)
            free += [(g, b) for g in getattr(rest, "geoms", [rest])
                     if g.length > 0]
        if not free:
            continue
        g, b = max(free, key=lambda r: r[0].length)
        a, e = p.at(g.coords[0]), p.at(g.coords[-1])
        turn = math.degrees(math.atan2(e[1] - a[1], e[0] - a[0]))
        turn = (turn + 90) % 180 - 90
        if turn > 89.9:
            turn = -90.0
        r = math.radians(turn)
        wide, high = b.section.size
        off = wide / 2 * p.k + .8
        p.d.text((a[0] + e[0]) / 2 + off * math.sin(r), (a[1] + e[1]) / 2
                 - off * math.cos(r), f"{line.name} {num(wide * 100)}x"
                 f"{num(high * 100)}", 1.9, INK, "center", True, turn, True)


# ---- the cuts round it ------------------------------------------------------------------------

def _sides(groups) -> list[tuple]:
    """The rows of columns at the four sides of the building: ``(name, axis
    along it, which side, its place, the groups of the row)``."""
    out = []
    posts = [(q, g) for g in groups for q in getattr(g.of, "posts", ())]
    if len(posts) < 4:
        return []
    for axis, ends in ((0, (max, min)), (1, (min, max))):
        for end in ends:
            edge = end(q.at[1 - axis] for q, _g in posts)
            row = [(q, g) for q, g in posts
                   if abs(q.at[1 - axis] - edge) < ROW]
            if len({id(g) for _q, g in row}) < 2:
                return []
            out.append(("CDEF"[len(out)], axis, end is max, float(np.mean(
                [q.at[1 - axis] for q, _g in row])), list(
                    {id(g): g for _q, g in row}.values())))
    return out


def _round(whole, s, p, groups, beams, sides) -> None:
    """Each side cut and turned down beside the plan, and where it is cut."""
    for name, axis, far, place, row in sides:
        strip, deep = _strip(s, p.k, axis, place, row, beams, name)
        start = p.x0 if axis == 0 else None
        if axis == 0:
            y = -44.0 - deep if far else p.h + 14.0
            p.d.add(strip, -start * p.k, y)
        else:                             # read from the right, as the sheet
            x = p.w + 24.0 if far else -44.0 - deep
            p.d.add(_turned(strip), x, p.y1 * p.k)
        for end in (0, 1):                # the arrows of the cut
            if axis == 0:
                u, v = p.at((p.x0, place))
                u = -3.0 if not end else p.w + 3.0
                out = -1 if not end else 1
                p.d.line(u, v, u + 4 * out, v, INK, .5)
                p.d.path([(u + 4 * out, v), (u + 4 * out, v - 3)], INK, .25)
                p.d.text(u + 2 * out, v + 3.0, name, 2.4, INK, "center", True,
                         backed=True)
            else:
                u, v = p.at((place, p.y1))
                v = -1.5 if not end else p.h + 2.0
                out = -1 if not end else 1
                p.d.line(u, v, u, v + 4 * out, INK, .5)
                p.d.path([(u, v + 4 * out), (u + 3, v + 4 * out)], INK, .25)
                p.d.text(u - 2.4, v + 3.2 * out + 1, name, 2.4, INK, "center",
                         True, backed=True)


def _turned(d: Draft) -> Draft:
    """A drawing turned a quarter, to be read from the right of the sheet."""
    out = Draft()
    for m in d.marks:
        m = list(m)
        if m[0] in ("circle", "text"):
            m[1], m[2] = m[2], -m[1]
            if m[0] == "text":
                m[8] = m[8] - 90.0
        else:
            m[1] = [[y, -x] for x, y in m[1]]
        out.marks.append(m)
    return out


def _strip(s, k: float, axis: int, place: float, row, beams, name) -> tuple:
    """A row of foundations cut along it: the caps and the footings, their
    piles, the beams that tie them and where the columns start; and how high
    it is, mm. Its ``x`` is that of the plan, in metres from nowhere."""
    d = Draft()
    zero = max([max(b.z) for b in beams] + [max(g.of.z[1] for g in row)])
    high = zero + STUB

    def at(u, z) -> tuple:
        return u * k, (high - z) * k

    def block(u0, u1, z0, z1) -> list:
        return [at(u0, z0), at(u1, z0), at(u1, z1), at(u0, z1)]
    lows = []
    for g in row:                         # the piles, as far as they are shown
        b = g.of
        if b.kind != "cap":
            lows.append(b.z[0])
            continue
        end = b.z[0] - SHAFT
        lows.append(end)
        for c, size in sorted({(round(q.at[axis], 3), q.size)
                               for q in b.piles}):
            u0, u1 = c - size / 2, c + size / 2
            d.path(block(u0, u1, end, b.z[0] + b.embedment), "", 0, True,
                   "#eceff1")
            for u in (u0, u1):
                d.line(*at(u, end), *at(u, b.z[0]), INK, .25)
            d.line(*at(c, end - .08), *at(c, b.z[0]), THIN, .1, "axis")
            d.broken(at(u0, end), at(u1, end))
    line = LineString([(-1e4, place), (1e4, place)] if axis == 0 else [
        (place, -1e4), (place, 1e4)])
    across = []
    for b in beams:
        plan = LineString([v[:2] for v in b.path])
        way = np.abs(np.subtract(b.path[-1][:2], b.path[0][:2]))
        top, tall = max(b.z), b.section.size[1]
        if way[axis] > way[1 - axis]:
            if abs(np.mean([v[1 - axis] for v in b.path]) - place) > ROW:
                continue
            u = [v[axis] for v in b.path]
            d.path(block(min(u), max(u), top - tall, top), INK, .3, True, WEB)
        elif plan.buffer(.35).intersects(line):
            c = float(np.mean([v[axis] for v in b.path]))
            across.append((c, b.section.size[0], top, tall))
    for g in row:
        b = g.of
        for q in b.posts:                 # where its column starts
            u = np.array(q.plan.exterior.coords)[:, axis]
            d.path(block(u.min(), u.max(), b.z[1], high), INK, .3, True,
                   "#ffffff")
            d.broken(at(u.min(), high), at(u.max(), high))
            d.text(*at((u.min() + u.max()) / 2, high + .09), q.name, 2.2,
                   INK, "center", True)
    for c, wide, top, tall in across:     # the beams that are cut
        ring = block(c - wide / 2, c + wide / 2, top - tall, top)
        d.path(ring, INK, .35, True, "#ffffff")
        d.hatch(ring, INK, .8)
    for g in row:
        b = g.of
        x0, y0, x1, y1 = b.plan.bounds
        u0, u1 = (x0, x1) if axis == 0 else (y0, y1)
        d.cut(block(u0, u1, *b.z), CONCRETE, .45)
        under = at(0, b.z[0])[1]
        d.text((u0 + u1) / 2 * k, (under + at(0, b.z[1])[1]) / 2 + 1,
               f"{num((u1 - u0) * 100, 0)} x h{num(b.h * 100, 0)}", 1.8, INK,
               "center", False, backed=True)
    # The heights at its end.
    edge = max(g.of.plan.bounds[2 + axis] for g in row) * k + 4.0
    zs = _near([zero, max(g.of.z[1] for g in row), *(g.of.z[0] for g in row)],
               .04)
    low = -1e9
    for z in sorted(zs, reverse=True):
        y = at(0, z)[1]
        low = max(y, low + 2.5)           # one under the other, never on it
        d.path([(edge - 3, y), (edge + 2, y), (edge + 4, low)], INK, .15)
        d.text(edge + 4.6, low + .7, _height(z), 1.8, INK)
    deep = (high - min(lows)) * k
    left = min(g.of.plan.bounds[axis] for g in row) * k
    d.text(left, deep + 5.0, f"{tr('Section {a}-{a}', a=name)}", 2.6, INK,
           "left", True)
    return d, deep + 6.0


# ---- the tables ------------------------------------------------------------------------------

def _loads(groups) -> Draft:
    """What comes down on each foundation."""
    rows = []
    for g in groups:
        b, size = g.of, _size(g)
        for q in getattr(b, "posts", ()):
            n = q.rare[:, 2]
            j = int(n.argmax())
            least = min(float(n.min()), q.dead)     # with nothing on it
            rows.append([
                q.name, num(q.at[0], 3), num(q.at[1], 3), g.name, size, num(
                    b.z[0], 2), num(n[j], 0), num(least, 0), num(float(np.abs(
                        q.rare[:, 3]).max())), num(float(np.abs(
                            q.rare[:, 4]).max())), num(float(np.hypot(
                                *q.rare[:, :2].T).max()))])
        if getattr(b, "kind", "") == "strip":
            n = b.rare[:, :, 0].max() if b.rare.size else 0.0
            rows.append(["—", "—", "—", g.name, f"{num(b.width * 100)}x"
                         f"{num(b.h * 100)}", num(b.z[0], 2), num(float(n), 0)
                         + "/m", "—", num(float(np.abs(b.rare[:, :, 1]).max())
                                          ) if b.rare.size else "—", "—",
                         num(float(np.abs(b.rare[:, :, 2]).max()))
                         if b.rare.size else "—"])
    t = Draft()
    t.table(0, 0, tr("Loads on the foundation (characteristic)").upper(), [
        tr("Column"), "X (m)", "Y (m)", tr("Foundation"), tr("Size (cm)"), tr(
            "Bottom (m)"), "N (kN)", tr("least N"), "Mx (kNm)", "My (kNm)",
        "H (kN)"], sorted(rows, key=lambda r: _order(r[0])), [
            16, 18, 18, 36, 30, 20, 18, 18, 18, 18, 18])
    return t


def _places(piles) -> Draft:
    """Where each pile goes, its size, and the most that comes on it."""
    most = {}
    for _n, _p, g in piles:
        if id(g) not in most:
            got = calc_footings._reactions(g.of, "rare")
            most[id(g)] = {id(q): float(v) for q, v in zip(
                g.of.piles, got.max(0))}
    rows = [[f"E{n}", g.name.rpartition(" ")[2], num(p.at[0], 3), num(
        p.at[1], 3), num(p.size * 100), num(p.long, 2), num(p.z[1], 2), num(
            most[id(g)][id(p)], 0)] for n, p, g in piles]
    t = Draft()
    half = math.ceil(len(rows) / 2) if len(rows) > 16 else len(rows)
    for k in range(0, len(rows), half):
        t.table(k // half * 128, 0, tr("Where the piles go").upper(), [
            tr("Pile"), tr("Cap"), "X (m)", "Y (m)", "ø (cm)", "L (m)", tr(
                "Top (m)"), "N (kN)"], rows[k:k + half], [
                    13, 13, 18, 18, 14, 14, 18, 16])
    return t

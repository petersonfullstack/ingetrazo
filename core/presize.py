# SPDX-License-Identifier: GPL-3.0-or-later
"""First sizes, before anything is worked out: slabs, beams, columns and
footings by the rules of thumb of P. S. Bastos (Unesp): *Lajes*, Eq. 15;
*Vigas*, Eq. 22 and 23; *Pilares*, Eq. 114 and 115; *Sapatas*, Eq. 1.7 and
1.9. They are where the calculation starts from, never its answer, and never
under the least of NBR 6118 and NBR 6122."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

import shapely
from shapely.geometry import LineString, MultiPoint, Point
from shapely.ops import unary_union

from core import calc_criteria, calc_loads
from core import nbr6118 as code
from core.bim_link import BimCommand
from core.calc_model import Structure, _along
from core.i18n import tr
from core.units import localized

#: What a storey weighs, kN/m², before its loads are given (Bastos, Pilares):
#: homes and offices.
STOREY = 10.0


@dataclass(frozen=True)
class Size:
    """What a piece is and what it might be."""

    kind: str
    name: str
    pieces: tuple
    #: Sizes in metres: of a slab its thickness, of a beam or a column its
    #: width and height, of a footing width, length and height.
    now: tuple
    then: tuple
    #: How it was found, in the user's language.
    why: str = ""

    @property
    def changes(self) -> bool:
        return any(abs(a - b) > 1e-4 for a, b in zip(self.now, self.then)) \
            or len(self.now) != len(self.then)

    @property
    def text(self) -> tuple[str, str]:
        def said(size):
            return " x ".join(localized(f"{v * 100:.1f}".rstrip(
                "0").rstrip(".")) for v in size) + " cm" if size else "—"
        return said(self.now), said(self.then)


def up(value: float, step: float = .05) -> float:
    return round(math.ceil(round(value / step, 6)) * step, 4)


# ---- the rules -----------------------------------------------------------------

def slab_depth(short: float, long: float, held: int) -> float:
    """The useful depth of a solid slab of those spans, with ``held`` edges
    that go on into another."""
    return (2.5 - .1 * held) * min(short, .7 * long) / 100


def slab_thickness(short: float, long: float, held: int, cover: float,
                   least: float) -> float:
    """That depth, half a bar of 10 mm and the cover, to the nearest
    centimetre."""
    whole = slab_depth(short, long, held) + cover + .005
    return max(math.floor(whole * 100 + .5) / 100, least)


def beam_height(span: float, goes_on: bool) -> float:
    return max(up(span / (12 if goes_on else 10)), .25)


def column_area(force: float, grade: int, side: float, inner: bool) -> float:
    """m², of a column with ``force`` kN on it as it is, ``side`` its least
    one."""
    design = force * 1.4 * code.thin_column(side)
    return max((1.0 if inner else 1.5) * design / (.05 * grade + .4) / 1e4,
               .036)


def footing(force: float, pressure: float, column: tuple) -> tuple:
    """Width, length and height of a stiff pad under a column of those sides,
    its overhangs alike."""
    area = 1.05 * force / pressure
    b, a = min(column), max(column)
    width = (b - a) / 2 + math.sqrt((b - a) ** 2 / 4 + area)
    width = max(up(width), .60)
    length = max(up(width - b + a), .60)
    high = up(max((length - a) / 3, (width - b) / 3, .25))   # 22.6.1
    return (width, length, high) if column[0] <= column[1] else (
        length, width, high)


# ---- the structure ----------------------------------------------------------------

def _spans(panel) -> tuple[float, float]:
    ring = panel.area.minimum_rotated_rectangle.exterior.coords
    a, b = math.dist(ring[0], ring[1]), math.dist(ring[1], ring[2])
    return min(a, b), max(a, b)


def slabs(s: Structure, scene, criteria) -> list[Size]:
    kept = calc_loads.uses(scene)
    storeys = {st.key: st for st in s.storeys}
    found: dict = defaultdict(list)
    for p in s.panels:
        if p.slab.system is not None:
            continue
        same = [q for q in s.panels if q.storey == p.storey and q is not p]
        beams = unary_union([LineString([b.a, b.b]) for b in s.bars.values()
                             if b.storey == p.storey and b.kind == "beam"]
                            or [Point(1e9, 1e9)])
        rim = p.area.exterior
        if beams.buffer(.01).intersection(rim).length < .45 * rim.length:
            continue                      # it cantilevers, or lies on columns
        held = 0
        corners = list(p.area.exterior.simplify(.01).coords)
        for a, b in zip(corners, corners[1:]):
            side = LineString([a, b])
            if side.length < .3:
                continue
            on = sum(side.buffer(.01).intersection(q.area.exterior).length
                     for q in same)
            held += on >= 2 / 3 * side.length
        use = calc_loads.entry(kept, storeys[p.storey].level, p.piece).get(
            "use") or ""
        sort = "roof" if use.startswith("roof.") else "floor"
        if use.startswith("garage."):
            sort = "cars" if use == "garage.i" else "trucks"
        cover = criteria.cover("slab", p.piece)
        short, long = _spans(p)
        found[p.piece].append((slab_thickness(
            short, long, min(held, 4), cover, code.SLAB_LEAST[sort]),
            short, long, held, p))
    out = []
    for piece, rows in found.items():
        # One slab is of one thickness: that of the panel that asks most.
        thick, short, long, held, p = max(rows, key=lambda r: r[0])
        out.append(Size("slab", ", ".join(r[4].name for r in rows), (piece,),
                        (round(p.slab.thickness, 4),), (thick,), tr(
                            "{name}: {a} x {b} m, {n} edges that go on",
                            name=p.name, a=localized(f"{short:.2f}"),
                            b=localized(f"{long:.2f}"), n=held)))
    return out


def held_at(s: Structure, line) -> list[float]:
    """Where along a line of beams a column, or a beam that carries it,
    holds it."""
    columns = {n for b in s.bars.values() if b.kind == "column"
               for n in (b.i, b.j)}
    stubs: dict = defaultdict(set)
    for m in s.model["members"]:
        if m["kind"] == "stub":
            stubs[m["i"]].add(m["j"])
            stubs[m["j"]].add(m["i"])
    mine = set(line.bars)
    others: dict = defaultdict(list)
    for b in s.bars.values():
        if b.kind == "beam" and b.id not in mine and b.storey == line.storey:
            others[b.i].append(b)
            others[b.j].append(b)
    high = s.bars[line.bars[0]].section.size[1]
    out, at = [], 0.0
    for k, node in enumerate(line.nodes):
        if k:
            at += math.dist(s.nodes[line.nodes[k - 1]], s.nodes[node])
        end = k in (0, len(line.nodes) - 1)
        # Of two beams that cross, the deeper one carries the other.
        if (node in columns or stubs[node] & columns or any(
                end or o.section.size[1] > high + 1e-6 for o in others[node])
                ) and (not out or at - out[-1] > .05):
            out.append(at)
    return out


def beams(s: Structure) -> list[Size]:
    out = []
    for line in s.lines:
        first = s.bars[line.bars[0]]
        if first.section.steel:
            continue
        held = held_at(s, line)
        spans = [b - a for a, b in zip(held, held[1:])]
        if not spans:
            continue
        most = max(spans)
        w, h = first.section.size
        out.append(Size("beam", line.name, tuple(line.pieces), (w, h), (
            max(w, .12), beam_height(most, len(spans) > 1)), tr(
                "span of {a} m, {how}", a=localized(f"{most:.2f}"),
                how=tr("one of several") if len(spans) > 1 else tr(
                    "by itself"))))
    return out


def influence(s: Structure, weights: dict | None = None) -> dict:
    """What comes down on each column, kN, by the area nearest to it in every
    storey it carries: ``{piece: (force, inner)}``. ``weights``: kN/m² of
    each storey, :data:`STOREY` when there is none."""
    of_piece = {n: k for k, st in enumerate(s.stacks) for n in st.pieces}
    tops: dict = {}
    for b in s.bars.values():
        if b.kind == "column":
            tops[b.storey, b.piece] = b
    down: dict = defaultdict(float)
    alone: dict = {}
    out: dict = {}
    for st in reversed(s.storeys):
        here = [(piece, b) for (key, piece), b in tops.items()
                if key == st.key]
        areas = [p.area for p in s.panels if p.storey == st.key]
        if here and areas:
            whole = unary_union(areas)
            points = [Point(b.a) for _p, b in here]
            cells = [whole] if len(points) == 1 else list(
                shapely.voronoi_polygons(MultiPoint(points), extend_to=whole
                                         .envelope.buffer(5)).geoms)
            q = (weights or {}).get(st.key) or STOREY
            for (piece, b), at in zip(here, points):
                cell = next((c for c in cells if c.contains(at)), None)
                if cell is not None:
                    down[of_piece[piece]] += q * cell.intersection(whole).area
                alone[of_piece[piece]] = whole.buffer(.02).contains(
                    at.buffer(.45))
        for piece, _b in here:
            out[piece] = (down[of_piece[piece]],
                          alone.get(of_piece[piece], False))
    return out


def columns(s: Structure, criteria, weights=None) -> list[Size]:
    out, forces = [], influence(s, weights)
    names = s.names()
    floors = {st.key: st.name for st in s.storeys}
    tops = {b.piece: floors.get(b.storey, "") for b in s.bars.values()
            if b.kind == "column"}
    sections = {b.piece: b.section for b in s.bars.values()
                if b.kind == "column"}
    for stack in s.stacks:
        least = 0.0
        for piece in reversed(stack.pieces):   # none thinner than above it
            section = sections.get(piece)
            if section is None or section.steel or piece not in forces:
                continue
            force, inner = forces[piece]
            w, d = section.size
            side = max(min(w, d), .14)
            area = max(column_area(force, criteria.grade("column", piece),
                                   side, inner), least)
            least = area
            long = max(up(area / side), side)
            then = (side, long) if w <= d else (long, side)
            name = names[piece] + (f" · {tops[piece]}" if len(stack.pieces)
                                   > 1 else "")
            out.append(Size("column", name, (piece,), (w, d), then,
                            tr("{n} kN, {where}", n=localized(f"{force:.0f}"),
                               where=tr("inner") if inner else tr(
                                   "at the edge or in a corner"))))
    return out


def footings(s: Structure, scene, weights=None) -> list[Size]:
    """A pad for each column on the ground, by the pressure the soundings
    allow; none without it."""
    pressure = calc_criteria.soil(scene).get("pressure")
    if not pressure:
        return []
    forces, out = influence(s, weights), []
    sections = {b.piece: b.section for b in s.bars.values()
                if b.kind == "column"}
    held = {r["node"] for r in s.model["supports"]}
    for stack in s.stacks:
        first = stack.pieces[0]
        if first not in forces or not any(
                b.piece == first and b.i in held for b in s.bars.values()):
            continue
        out.append(Size("footing", stack.name, (first,), (), footing(
            forces[first][0], pressure, sections[first].size), tr(
                "{n} kN on {p} kN/m²", n=localized(f"{forces[first][0]:.0f}"),
                p=localized(f"{pressure:.0f}"))))
    return out


# ---- in the drawing ----------------------------------------------------------------

def _cm(v: float) -> str:
    return localized(f"{v * 100:.1f}".rstrip("0").rstrip("."))


def _sized(link, category: str, like: int, then: tuple) -> int:
    """The type of a beam or a column of those sizes, made from ``like`` when
    there is none."""
    was = link.query("type_get", type=like)["params"]
    size = {"width": then[0], "height": then[1]} if category == "beam" else {
        "section": {"Rectangular": {"width": then[0], "depth": then[1]}}}

    def same(kind) -> bool:
        params = link.query("type_get", type=kind)["params"]
        return params.get("material") == was.get("material") and params.get(
            "shape", "Solid") == "Solid" and all(
                params.get(k) == v for k, v in size.items())
    found = next((t["id"] for t in link.types(category)
                  if t["sort"] == "Concrete" and same(t["id"])), None)
    if found is not None:
        return found
    word = tr("Beam") if category == "beam" else tr("Column")
    names = {t["name"] for t in link.types(category)}
    stem = f"{word} {_cm(then[0])} x {_cm(then[1])} cm"
    name = next(n for k in range(1, 1000) if (
        n := stem if k == 1 else f"{stem} ({k})") not in names)
    made = link.run("type_duplicate", type=like, name=name)["id"]
    link.run("type_set", type=made, params=size)
    return made


def apply(sizes) -> BimCommand:
    """The sizes put in the model, in one step."""
    from core import form_code

    def work(link, _scene):
        done = []
        rows = link.project["elements"]
        for s in sizes:
            ids = [n for n in s.pieces if str(n) in rows]
            if not ids or not s.changes:
                continue
            if s.kind == "slab":
                kind = _solid(link, rows[str(ids[0])]["type"], s.then[0])
            elif s.kind in ("beam", "column"):
                kind = _sized(link, s.kind, rows[str(ids[0])]["type"], s.then)
            else:
                kind = link.run("footing_type_create", **dict(zip(
                    ("width", "length", "thickness"), s.then)))["type"]
                made = link.run("footings_under_columns", columns=ids,
                                type=kind)["created"]
                if not made:              # it stands on one: another size
                    under = [n for n, r in rows.items() if r["category"]
                             == "foundation"]
                    at = link.query("element_get", id=ids[0])["params"][
                        "position"]
                    made = [int(n) for n in under if math.dist(
                        _pad_at(link, n) or (1e9, 1e9), at) < .05]
                    if made:
                        link.run("elements_set_type", type=kind, ids=made)
                done += made
                continue
            link.run("elements_set_type", type=kind, ids=ids)
            done += ids
        return [link.id_of(n) for n in done]

    def _solid(link, like: int, thickness: float) -> int:
        """The same slab with its concrete that thick, its layers kept."""
        layers = link.query("type_get", type=like)["params"]["layers"]
        core = max((k for k, lay in enumerate(layers) if lay["function"]
                    == "Structure"), key=lambda k: layers[k]["thickness"])
        if len(layers) == 1:
            return form_code.slab_type(link, "solid",
                                       {"thickness": thickness})
        new = [dict(lay, thickness=thickness) if k == core else lay
               for k, lay in enumerate(layers)]
        for t in link.types("floor"):
            params = link.query("type_get", type=t["id"])["params"]
            if params["layers"] == new and not params.get("system"):
                return t["id"]
        names = {t["name"] for t in link.types("floor")}
        stem = f"{tr('Solid Slab')} {_cm(thickness)} + {tr('finish')}"
        name = next(n for k in range(1, 1000) if (
            n := stem if k == 1 else f"{stem} ({k})") not in names)
        made = link.run("type_duplicate", type=like, name=name)["id"]
        link.run("type_set", type=made, params={"layers": new})
        return made
    return BimCommand(work)


def _pad_at(link, n) -> tuple | None:
    pad = link.query("element_get", id=int(n))["params"]["shape"].get("Pad")
    return tuple(pad["position"]) if pad else None


def tie_columns(s: Structure, columns) -> BimCommand:
    """Beams along the ground from each of the ``columns`` to the next in its
    row and in its line, where none is yet."""
    at = {b.piece: b.a for b in s.bars.values() if b.kind == "column"
          and b.piece in set(columns)}
    pairs = set()
    for n, p in at.items():
        for way in ((1, 0), (0, 1)):
            ahead = [(math.dist(p, q), o) for o, q in at.items() if o != n
                     and _ahead(p, q, way)]
            if ahead:
                pairs.add((n, min(ahead)[1]))
    base = {b.piece: b for b in reversed(list(s.bars.values()))
            if b.kind == "column"}

    def work(link, _scene):
        rows, done = link.project["elements"], []
        for one, other in sorted(pairs):
            level = rows[str(one)]["level"]
            z = next(lv["z"] for lv in link.project["levels"]
                     if lv["id"] == level)
            top = s.nodes[base[one].i][2] - z
            there = any(b.kind == "beam" and abs(
                s.nodes[b.i][2] - s.nodes[base[one].i][2]) < .6 and all(
                    -.1 <= _along(b.a, b.b, q)[0] <= b.length + .1 and abs(
                        _along(b.a, b.b, q)[1]) < .3 for q in _between(
                            at[one], at[other])) for b in s.bars.values())
            if not there:
                done += link.run("beam_create", start=list(at[one]),
                                 end=list(at[other]), level=level,
                                 top_offset=top).get("id"),
        return [link.id_of(n) for n in done]
    return BimCommand(work)


def _between(p, q) -> list:
    return [(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
            for t in (.4, .6)]


def _ahead(p, q, way) -> bool:
    """Whether ``q`` is past ``p`` that way, within a fifth of the distance
    to its side."""
    d = (q[0] - p[0], q[1] - p[1])
    along = d[0] * way[0] + d[1] * way[1]
    aside = abs(d[0] * way[1] - d[1] * way[0])
    return along > .3 and aside <= min(.2 * along, .6)

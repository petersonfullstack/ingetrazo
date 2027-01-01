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
from shapely.geometry import LineString, MultiPoint, Point, Polygon
from shapely.ops import unary_union

from core import calc_criteria, calc_loads
from core import nbr6118 as code
from core.bim_link import BimCommand
from core.calc_model import Structure, _along, _off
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
    #: Sizes in metres (of steel, below): of a slab its thickness, of a beam or a column its
    #: width and height (of a round one its diameter), of a footing width,
    #: length and height.
    now: tuple
    then: tuple
    #: How it was found, in the user's language.
    why: str = ""
    round: bool = False
    #: Of steel, whose sizes are kg a metre: the profiles.
    names: tuple = ()

    @property
    def changes(self) -> bool:
        return any(abs(a - b) > 1e-4 for a, b in zip(self.now, self.then)) \
            or len(self.now) != len(self.then)

    @property
    def text(self) -> tuple[str, str]:
        def said(size):
            return "ø " * self.round + " x ".join(localized(
                f"{v * 100:.1f}".rstrip("0").rstrip(".")) for v in size) \
                + " cm" if size else "—"
        return self.names if self.kind == "steel" else (
            said(self.now), said(self.then))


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


def footing(force: float, pressure: float, column: tuple, rules: dict
            | None = None) -> tuple:
    """Width, length and height of a stiff pad under a column of those sides,
    its overhangs alike; of plain concrete, as steep as it has to be."""
    rules = rules or calc_criteria.SUGGESTED["footing"]
    b, a = min(column), max(column)
    # 22.6.1, or NBR 6122, 7.8.2
    part = math.sqrt(3) / 2 if rules["plain"] else 1 / 3
    own = .05 * force
    for _k in range(12):                  # as much as it weighs itself
        area = (force + own) / pressure
        width = (b - a) / 2 + math.sqrt((b - a) ** 2 / 4 + area)
        width = max(up(width), rules["side"])
        length = max(up(width - b + a), rules["side"])
        high = up(max((length - a) * part, (width - b) * part, .25))
        now = max(.05 * force, 25.0 * width * length * high
                  if rules["plain"] else 0.0)
        if now <= own + 1e-6:
            break
        own = now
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
    columns = [(b.storey, Point(b.b)) for b in s.bars.values()
               if b.kind == "column"]
    found: dict = defaultdict(list)
    for p in s.panels:
        if p.slab.system is not None:
            continue
        same = [q for q in s.panels if q.storey == p.storey and q is not p]
        beams = unary_union([LineString([b.a, b.b]) for b in s.bars.values()
                             if b.storey == p.storey and b.kind == "beam"]
                            or [Point(1e9, 1e9)])
        rim = p.area.exterior
        short, long = _spans(p)
        if beams.buffer(.01).intersection(rim).length < .45 * rim.length:
            # The rule is not for these: they only keep to their least.
            flat = any(k == p.storey and p.area.buffer(.01).contains(c)
                       and beams.distance(c) > .30 for k, c in columns)
            found[p.piece].append((
                max(code.SLAB_LEAST["flat" if flat else "cantilever"],
                    p.slab.thickness), p, tr(
                        "{name} lies on columns: not estimated, 16 cm at "
                        "least", name=p.name) if flat else tr(
                        "{name} cantilevers: not estimated, 10 cm at least",
                        name=p.name)))
            continue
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
        found[p.piece].append((slab_thickness(
            short, long, min(held, 4), criteria.cover("slab", p.piece),
            code.SLAB_LEAST[sort]), p, tr(
                "{name}: {a} x {b} m, {n} edges that go on", name=p.name,
                a=localized(f"{short:.2f}"), b=localized(f"{long:.2f}"),
                n=held)))
    out = []
    for piece, rows in found.items():
        # One slab is of one thickness: that of the panel that asks most.
        thick, p, why = max(rows, key=lambda r: r[0])
        out.append(Size("slab", ", ".join(r[1].name for r in rows), (piece,),
                        (round(p.slab.thickness, 4),), (thick,), why))
    return out


def _on_columns(s: Structure, under: bool = False) -> set:
    """The nodes a column holds, by itself or through a stub; with
    ``under``, not those a column only stands on."""
    ground = {r["node"] for r in s.model["supports"]}
    out = {n for b in s.bars.values() if b.kind == "column"
           for n in (b.i, b.j) if not under or n == b.j or n in ground}
    stubs = [(m["i"], m["j"]) for m in s.model["members"]
             if m["kind"] == "stub"]
    return out | {i for i, j in stubs if j in out} | {
        j for i, j in stubs if i in out}


def _ranks(s: Structure, columns: set) -> dict:
    """How far each line of beams is from the columns: 0 of one that stands
    on them, 1 of one that ends on those, and so on."""
    out = {k: 0 for k, line in enumerate(s.lines)
           if columns & set(line.nodes)}
    grew = True
    while grew:
        grew = False
        for k, line in enumerate(s.lines):
            if k in out:
                continue
            ends = [min((out[o] for o in out if end in s.lines[o].nodes),
                        default=None)
                    for end in (line.nodes[0], line.nodes[-1])]
            if None not in ends:
                out[k] = 1 + max(ends)
                grew = True
    return out


def holding(s: Structure) -> tuple:
    """The nodes the columns hold, and how far each line is from them."""
    columns = _on_columns(s, under=True)
    return columns, _ranks(s, columns)


def held_at(s: Structure, line, known=None) -> list[float]:
    """Where along a line of beams a column, or a beam that carries it,
    holds it: at its ends one nearer to the columns — not one that hangs
    from the tips of cantilevers —, between them a deeper one. ``known``:
    what :func:`holding` gives, for who asks for many lines."""
    columns, ranks = known or holding(s)
    own = next(k for k, o in enumerate(s.lines) if o is line)
    high = s.bars[line.bars[0]].section.size[1]
    others: dict = defaultdict(list)
    for k, o in enumerate(s.lines):
        if k != own and o.storey == line.storey:
            for node in o.nodes:
                others[node].append((ranks.get(k, 99), s.bars[
                    o.bars[0]].section.size[1]))
    out, at = [], 0.0
    long = sum(math.dist(s.nodes[p], s.nodes[q])
               for p, q in zip(line.nodes, line.nodes[1:]))
    for k, node in enumerate(line.nodes):
        if k:
            at += math.dist(s.nodes[line.nodes[k - 1]], s.nodes[node])
        # An end is there too where what it comes to goes on a little aside.
        end = min(at, long - at) <= .05 + 1e-6
        if (node in columns or any(
                rank <= ranks.get(own, 99) if end else deep > high + 1e-6
                for rank, deep in others[node])) and (
                    not out or at - out[-1] > .05):
            out.append(at)
    return out


def beams(s: Structure) -> list[Size]:
    out = []
    for line in s.lines:
        first = s.bars[line.bars[0]]
        if first.section.steel or line.storey == "bars":
            continue
        held = held_at(s, line)
        spans = [b - a for a, b in zip(held, held[1:])]
        w, h = first.section.size
        if spans:
            most = max(spans)
            out.append(Size("beam", line.name, tuple(line.pieces), (w, h), (
                max(w, .12), beam_height(most, len(spans) > 1)), tr(
                    "span of {a} m, {how}", a=localized(f"{most:.2f}"),
                    how=tr("one of several") if len(spans) > 1 else tr(
                        "by itself"))))
        whole = sum(s.bars[b].length for b in line.bars)
        past = max(held[0], whole - held[-1]) if held else whole
        if past > .15:
            out.append(Size("beam", line.name, tuple(line.pieces), (w, h),
                            (w, h), tr("cantilever of {a} m: not estimated",
                                       a=localized(f"{past:.2f}"))))
    return out


def influence(s: Structure, weights: dict | None = None) -> dict:
    """What comes down on each column, kN, by the area nearest to it in every
    storey it carries: ``{piece: (force, inner)}``. A column that begins on a
    beam hands its force to those that hold the beam. ``weights``: kN/m² of
    each storey, :data:`STOREY` when there is none."""
    of_piece = {n: k for k, st in enumerate(s.stacks) for n in st.pieces}
    held = {r["node"] for r in s.model["supports"]}
    foot: dict = {}
    tops: dict = {}
    for b in s.bars.values():
        if b.kind == "column":
            tops[b.storey, b.piece] = b
            k = of_piece[b.piece]
            if k not in foot or s.nodes[b.i][2] < s.nodes[foot[k]][2]:
                foot[k] = b.i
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
        for k, node in foot.items():
            at = s.nodes[node]
            if node not in held and here and abs(
                    at[2] - st.height(*at[:2])) < .05:
                for piece, part in _shared(s, st, at[:2], here):
                    down[of_piece[piece]] += part * down[k]
        for piece, _b in here:
            out[piece] = (down[of_piece[piece]],
                          alone.get(of_piece[piece], False))
    return out


def _shared(s: Structure, st, at, here) -> list[tuple]:
    """Which of the columns ``here`` a force at ``at`` goes to, and how much
    of it: the two on either side along its beam, else the nearest."""
    for line in s.lines:
        bars = [s.bars[b] for b in line.bars]
        if line.storey != st.key or not any(_off(
                b.a, b.b, at) < b.width / 2 + .05 for b in bars):
            continue
        a, b = s.nodes[line.nodes[0]][:2], s.nodes[line.nodes[-1]][:2]
        u = _along(a, b, at)[0]
        on = sorted((_along(a, b, c.a)[0], piece) for piece, c in here if any(
            _off(o.a, o.b, c.a) < o.width / 2 + .30 for o in bars))
        before = [o for o in on if o[0] <= u]
        after = [o for o in on if o[0] > u]
        if before and after:
            (p, one), (q, other) = before[-1], after[0]
            k = (u - p) / (q - p)
            return [(one, 1 - k), (other, k)]
    return [(min(here, key=lambda h: math.dist(h[1].a, at))[0], 1.0)]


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
            if section.round:
                now = (w,)
                then = (max(up(math.sqrt(4 * area / math.pi)), side),)
            else:
                long = max(up(area / side), side)
                now, then = (w, d), (side, long) if w <= d else (long, side)
            name = names[piece] + (f" · {tops[piece]}" if len(stack.pieces)
                                   > 1 else "")
            out.append(Size("column", name, (piece,), now, then,
                            tr("{n} kN, {where}", n=localized(f"{force:.0f}"),
                               where=tr("inner") if inner else tr(
                                   "at the edge or in a corner")),
                            section.round))
    return out


def footings(s: Structure, scene, weights=None) -> list[Size]:
    """A pad for each column on the ground, by the pressure the soundings
    allow, its own where it has one; none without it, nor where another kind of foundation is."""
    known, criteria = calc_criteria.soil(scene), calc_criteria.shown(scene)
    forces, found = influence(s, weights), []
    held = {r["node"] for r in s.model["supports"]}
    for stack in s.stacks:
        first = stack.pieces[0]
        foot = next((b for b in s.bars.values()
                     if b.piece == first and b.i in held), None)
        if first not in forces or foot is None:
            continue
        under = [g for g in s.read.ground if g.outline.buffer(.05).contains(
            Point(foot.a)) and abs(g.top - s.nodes[foot.i][2]) < .60]
        if any(g.sort != "Pad" for g in under):
            continue
        pressure = calc_criteria.under(criteria, known, under[
            0].id if under else None).get("pressure")
        if not pressure:
            continue
        size, now = foot.section.size, ()
        then = footing(forces[first][0], pressure, size, criteria.footing(
            under[0].id if under else None))
        if under:
            ring = under[0].outline.minimum_rotated_rectangle.exterior.coords
            a, b = math.dist(ring[0], ring[1]), math.dist(ring[1], ring[2])
            now = (*((min(a, b), max(a, b)) if then[0] <= then[1] else (
                max(a, b), min(a, b))), under[0].top - under[0].low)
            now = tuple(round(v, 3) for v in now)
        turn = next(c.turn for c in s.read.columns if c.id == first)
        found.append((stack.name, first, now, then, Polygon([
            (foot.a[0] + x * math.cos(turn) - y * math.sin(turn),
             foot.a[1] + x * math.sin(turn) + y * math.cos(turn))
            for x, y in ((-then[0] / 2, -then[1] / 2),
                         (then[0] / 2, -then[1] / 2),
                         (then[0] / 2, then[1] / 2),
                         (-then[0] / 2, then[1] / 2))])))
    out = []
    for name, first, now, then, plan in found:
        why = tr("{n} kN on {p} kN/m²", n=localized(
            f"{forces[first][0]:.0f}"), p=localized(f"{pressure:.0f}"))
        over = [o[0] for o in found if o[1] != first
                and o[4].intersection(plan).area > 1e-3]
        if over:
            why += " · " + tr("it runs into that of {names}: make one for "
                              "them all", names=", ".join(over))
        out.append(Size("footing", name, (first,), now, then, why))
    return out


# ---- in the drawing ----------------------------------------------------------------

def _cm(v: float) -> str:
    return localized(f"{v * 100:.1f}".rstrip("0").rstrip("."))


def _sized(link, category: str, like: int, then: tuple) -> int:
    """The type of a beam or a column of those sizes, made from ``like`` when
    there is none."""
    was = link.query("type_get", type=like)["params"]
    size = {"width": then[0], "height": then[1]} if category == "beam" else {
        "section": {"Rectangular": {"width": then[0], "depth": then[1]}}
        if len(then) == 2 else {"Round": {"diameter": then[0]}}}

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
    stem = f"{word} " + ("ø " if len(then) == 1 else "") + " x ".join(
        _cm(v) for v in then) + " cm"
    name = next(n for k in range(1, 1000) if (
        n := stem if k == 1 else f"{stem} ({k})") not in names)
    made = link.run("type_duplicate", type=like, name=name)["id"]
    link.run("type_set", type=made, params=size)
    return made


def _profiled(link, category: str, like: int, name: str) -> int:
    """The type of a bar of steel with a profile of the series it is of, made
    from ``like`` when there is none."""
    was = link.query("type_get", type=like)["params"]
    row = link.query("profile_get", profile=was["profile"])
    link.run("profile_import", series=row["catalog"]["series"],
             designations=[name])
    found = next((t["id"] for t in link.types(category) if link.query(
        "type_get", type=t["id"])["params"].get("profile") == name), None)
    if found is not None:
        return found
    names = {t["name"] for t in link.types(category)}
    free = next(n for k in range(1, 1000) if (
        n := name if k == 1 else f"{name} ({k})") not in names)
    made = link.run("type_duplicate", type=like, name=free)["id"]
    link.run("type_set", type=made, params={"profile": link.query(
        "profile_get", profile=name)["id"]})
    return made


def apply(sizes, ties=None) -> BimCommand:
    """The sizes put in the model, in one step; with ``ties``, what
    :func:`tie_columns` takes, the beams along the ground too."""
    from core import form_code

    def work(link, _scene):
        done = []
        rows = link.project["elements"]
        for s in sizes:
            ids = [n for n in s.pieces if str(n) in rows]
            if not ids or not s.changes:
                continue
            if s.kind == "steel":
                kind = _profiled(link, rows[str(ids[0])]["category"],
                                 rows[str(ids[0])]["type"], s.names[1])
            elif s.kind == "slab":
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
        if ties is not None:
            done += _tied(link, *ties)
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
    return BimCommand(lambda link, _scene: [
        link.id_of(n) for n in _tied(link, s, columns)])


def _tied(link, s: Structure, columns) -> list[int]:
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
    rows, done = link.project["elements"], []
    for one, other in sorted(pairs):
        level = rows[str(one)]["level"]
        z = next(lv["z"] for lv in link.project["levels"]
                 if lv["id"] == level)
        foot = s.nodes[base[one].i][2]
        there = any(b.kind == "beam" and abs(
            s.nodes[b.i][2] - foot) < .6 and all(
                _off(b.a, b.b, q) < .3 for q in _between(
                    at[one], at[other])) for b in s.bars.values())
        if not there:
            done.append(link.run(
                "beam_create", start=list(at[one]), end=list(at[other]),
                level=level, top_offset=foot - z)["id"])
    return done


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

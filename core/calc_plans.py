# SPDX-License-Identifier: GPL-3.0-or-later
"""Two plans of a storey that are not of what is built but of what it stands:
the loads on its slabs and its beams, and the lines of equal moment, steel or
sag of its slabs. Strokes of :mod:`core.drafting`, as core/calc_drawings.py
makes them."""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPoint, Polygon

from core import calc_loads, calc_slabs, nbr6120
from core.calc_drawings import Drawing, _drawing, _order, _outline, _Plan
from core.drafting import BAR, DIM, HOOP, INK, THIN, Draft, num
from core.i18n import tr

#: The maps that may be drawn.
MAPS = tuple(k for k in calc_slabs.MAPS if not k.startswith("used"))
#: How many lines of equal value there are, about.
MANY = 8


# ---- what the structure is made of -----------------------------------------------------------------

def general(whole, room=(560.0, 380.0)) -> list[Drawing]:
    """The colour of each sort of piece in the views of the model, with its
    concrete, its formwork and its steel."""
    from core import calc_report
    from core.bar_rods import AROUND
    from core.piece_look import COLORS
    got: dict = defaultdict(lambda: [0.0, 0.0, 0.0])
    for r in calc_report.amounts(whole):
        for i, k in enumerate(("volume", "forms", "kg")):
            got[r["kind"]][i] += r[k]
    rows, tints = [], []
    for kind, colour, words in SORTS:
        if kind in got:
            v, f, kg = got[kind]
            tints.append(COLORS[colour])
            rows.append(["", tr(words), num(v, 1), num(f, 0), num(kg, 0),
                         num(kg / v, 0) if v else "—"])
    if not rows:
        return []
    v, f, kg = (sum(got[k][i] for k, _c, _w in SORTS if k in got)
                for i in range(3))
    rows.append(["", "TOTAL", num(v, 1), num(f, 0), num(kg, 0), num(
        kg / v, 0) if v else "—"])
    rows.append(["", tr("Stirrups and ties, of any of them"), "", "", "",
                 ""])
    d = Draft()
    high, top = 6.0, 5.6
    d.table(0, 0, tr("Pieces and materials").upper(), [
        "", tr("Piece"), tr("Concrete (m³)"), tr("Formwork (m²)"), tr(
            "Steel (kg)"), "kg/m³"], rows, [12, 78, 30, 30, 30, 22], 2.4,
        high, (len(rows) - 2,))
    for k, tint in enumerate([*tints, None, AROUND]):
        if tint is not None:
            d.box(3, top + high * (k + 1) + 1.4, 6, high - 2.8, INK, .1,
                  "#" + "".join(f"{round(c * 255):02x}" for c in tint))
    return [_drawing(("general", "", "", 0), tr("Pieces and materials"), "",
                     d)]


#: The groups of the design, the piece whose colour they have and their name.
SORTS = (("footings", "foundation", "Foundations"),
         ("columns", "column", "Structural columns"),
         ("beams", "beam", "Beams"), ("slabs", "floor", "Slabs"),
         ("stairs", "stair", "Stairs"), ("walls", "wall", "Concrete walls"))


# ---- the loads -----------------------------------------------------------------------------------

def natures(s) -> dict:
    """``g`` or ``q``, by case; the name of one of another nature."""
    return {c.id: {"dead": "g", "use": "q"}.get(c.nature, c.name)
            for c in s.cases}


def on_beams(s, st) -> dict:
    """What is put on the beams of a storey but their own weight, that of the
    slabs and what was put by hand: ``{piece: {"g": kN/m, "q": kN/m,
    "points": [(place, kN, g or q)]}}``, as the analysis has it."""
    sorts = natures(s)
    bars = {b.id: b for b in s.bars.values() if b.storey == st.key
            and b.kind == "beam"}
    long: dict = defaultdict(float)
    for b in bars.values():
        long[b.piece] += b.length
    out: dict = defaultdict(lambda: {"g": 0.0, "q": 0.0, "points": []})
    for case in s.model["cases"]:
        sort = sorts.get(case["id"])
        if case["id"] == "own" or sort not in ("g", "q"):
            continue
        for load in case["loads"]:
            b = bars.get(load.get("member"))
            if b is None or id(load) in s.by:
                continue
            if load["type"] == "line":
                q = load["q"]
                out[b.piece][sort] += (q[0] + q[1]) / 2 * (
                    load["to"] - load["from"]) / long[b.piece]
            elif load["type"] == "point" and load["f"][2] < -1e-6:
                k = load["at"] / max(b.length, 1e-9)
                at = tuple(p + (q - p) * k for p, q in zip(b.a, b.b))
                out[b.piece]["points"].append((at, -load["f"][2], sort))
    return dict(out)


def _nature(s, item) -> str:
    """``g`` or ``q`` of a load put by hand, or the name of its case."""
    case = next((c for c in s.hand["cases"] if c["id"] == item.get("case")),
                None)
    if case is not None:
        return {"dead": "g", "use": "q"}.get(case["nature"], case["name"])
    return "q" if item.get("nature") == "use" else "g"


def _much(a: float, b: float, unit: str) -> str:
    return (num(a, 2) if abs(a - b) < .005 else f"{num(a, 2)}–{num(b, 2)}"
            ) + " " + unit


def loads(whole, s, st, room=(560.0, 380.0)) -> list[Drawing]:
    """The plan of the loads of a storey: on each slab its own weight, what
    is laid on it and its use, by its rooms where they have others; along
    each beam what stands on it; what stands on the slabs; and what was put by
    hand."""
    shape = _outline(s, st)
    if shape.is_empty:
        return []
    p = _Plan(whole, s, st, shape, room, "loads")
    d = p.d
    p.edges()
    p.beams(width=.2)
    p.columns("#ffffff")
    sorts, rows = natures(s), []
    for x in s.panels:
        if x.storey != st.key:
            continue
        zones = [(part, on) for o, part, on in s.on.get(st.key, ())
                 if o.id == x.id]
        for n, (part, on) in enumerate(zones or [(x.area, None)]):
            laid = on.finish if on else x.slab.laid
            c = part.representative_point()
            u, v = p.at((c.x, c.y))
            if len(zones) > 1:
                for ring in shapely.get_parts(part):
                    p.ring(ring.exterior.coords, THIN, .13, dash="dash")
            d.text(u, v - 2.6, x.name, 2.2, INK, "center", True)
            d.text(u, v + .8, f"g = {num(x.slab.weight + laid, 2)}", 2.0,
                   BAR, "center")
            d.text(u, v + 4.0, f"q = {num(on.q, 2) if on else '—'}", 2.0,
                   HOOP, "center")
            rows.append([x.name, num(x.slab.weight, 2), num(laid, 2), num(
                on.q, 2) if on else "—", tr(nbr6120.USES[on.use].name)
                if on and on.use in nbr6120.USES else "—", n])
    beams = {b.id: b for b in st.beams}
    for piece, got in on_beams(s, st).items():
        b = beams.get(piece)
        if b is None:
            continue
        words = " + ".join(f"{k} {num(got[k], 2)}" for k in "gq"
                           if got[k] > .005)
        if words:
            _beside(p, b.path[0], b.path[-1], words + " kN/m",
                    b.section.size[0] / 2 * p.k + 3.2)
        for at, kn, sort in got["points"]:
            _spot(p, at, f"{sort} {num(kn, 1)} kN")
    for kind, case, points, much in s.stands.get(st.key, ()):
        sort = sorts.get(case, case)
        if kind == "point":
            _spot(p, points[0], f"{sort} {num(much[0], 1)} kN")
        elif kind == "line":
            d.path([p.at(q) for q in points], DIM, .35)
            _beside(p, *points, f"{sort} " + _much(*much, "kN/m"), 2.6)
        else:
            p.ring(points, DIM, .18, dash="dash")
            c = Polygon(points).representative_point()
            x, y = p.at((c.x, c.y))
            d.text(x, y + 10.6, f"{sort} " + _much(much[0], much[0], "kN/m²"),
                   1.8, DIM, "center", backed=True)
    for item in s.hand["items"]:
        if item["level"] != st.level:
            continue
        ring = [p.at(q) for q in item["points"]]
        unit = calc_loads.KINDS[item["kind"]][1]
        end = item.get("end")
        words = f"{item['name']}: {_nature(s, item)} " + _much(
            item["value"], item["value"] if end is None else end, unit)
        if len(ring) == 1:
            _spot(p, item["points"][0], words)
            continue
        d.path(ring, DIM, .35, len(ring) > 2, None, "dash")
        if len(ring) == 2:
            _beside(p, *item["points"], words, 6.4)
        else:
            x, y = np.mean(ring, 0)
            d.text(float(x), float(y) + 7.4, words, 1.8, DIM, "center",
                   backed=True)
    if rows:
        d.table(p.w + 10, 0, tr("Loads on the slabs").upper()
                + " (kN/m²)", [
            tr("Slab"), tr("Own"), tr("Laid on it"), tr("Use"), ""], [
                r[:5] for r in sorted(rows, key=lambda r: (_order(r[0]),
                                                           r[5]))],
            [16, 16, 20, 16, 52])
    d.text(0, p.h + 8, tr("g: permanent, without the own weight of the beams; "
                          "q: of use. Characteristic values."), 1.9, THIN)
    return [_drawing(("loads", st.name, st.key, 0), tr(
        "Loads of {storey}", storey=st.name), f"1:{p.scale}", d)]


def _beside(p, a, b, words: str, off: float) -> None:
    """Words along a line of the plan, ``off`` mm to its side."""
    a, e = (np.array(p.at(q)) for q in (a, b))
    if float(np.hypot(*(e - a))) < 1e-6:
        return
    turn = math.degrees(math.atan2(*(e - a)[::-1]))
    turn = (turn + 90) % 180 - 90
    r = math.radians(turn)
    x, y = (a + e) / 2 + off * np.array((-math.sin(r), math.cos(r)))
    p.d.text(x, y, words, 1.8, DIM, "center", False, turn, True)


def _spot(p, at, words: str) -> None:
    x, y = p.at(at)
    p.d.circle(x, y, 1.0, DIM, .3)
    p.d.text(x + 1.6, y - 1.0, words, 1.8, DIM, backed=True)


def said_of(s, st) -> list:
    """What the plan of the loads of a storey says, as rows."""
    def r(points) -> list:
        return [[round(float(v), 2) for v in q[:2]] for q in points]
    out = [[x.name, x.id, round(x.slab.weight, 2), r(
        part.representative_point().coords), round(part.area, 2), [
            round(on.finish, 2), round(on.q, 2), on.use]]
        for x, part, on in s.on.get(st.key, ())]
    for piece, got in sorted(on_beams(s, st).items()):
        out.append([piece, round(got["g"], 2), round(got["q"], 2), [
            [*r([at]), round(kn, 1), sort] for at, kn, sort in got["points"]]])
    out += [[kind, case, r(points), [round(v, 2) for v in much]]
            for kind, case, points, much in s.stands.get(st.key, ())]
    return out + [[i, _nature(s, i)] for i in s.hand["items"]
                  if i["level"] == st.level]


# ---- lines of equal value ------------------------------------------------------------------------------

def levels_of(low: float, high: float) -> list[float]:
    """Round values between two others, about :data:`MANY` of them, without
    nought."""
    far = high - low
    if far < 1e-9:
        return []
    step = 10.0 ** math.floor(math.log10(far / MANY))
    step *= next(k for k in (1, 2, 2.5, 5, 10) if far / (step * k) <= MANY)
    first = math.ceil(low / step - 1e-9)
    return [round(k * step, 10) for k in range(first, math.floor(
        high / step + 1e-9) + 1) if k]


def meshed(at, v, area) -> tuple:
    """The places that have a value joined in triangles within an outline:
    ``(places, values, the three of each triangle)``."""
    at, where = np.unique(np.round(at, 4), axis=0, return_inverse=True)
    where = where.ravel()
    v = np.bincount(where, v) / np.bincount(where)
    index = {tuple(p): k for k, p in enumerate(at.tolist())}
    within = area.buffer(.01)
    shapely.prepare(within)
    three = [[index[q] for q in t.exterior.coords[:3]] for t in
             shapely.get_parts(shapely.delaunay_triangles(MultiPoint(at)))
             if within.contains(t.centroid)]
    return at, v, np.array(three, int).reshape(-1, 3)


def contours(at, v, three, level: float) -> list:
    """The lines where what lies between the places of :func:`meshed` has a
    value."""
    off = v[three] - level
    over = off > 0
    cut = over.any(1) & ~over.all(1)
    parts = []
    for ids, o, up in zip(three[cut], off[cut], over[cut]):
        ends = []
        for i in range(3):
            j = (i + 1) % 3
            if up[i] != up[j]:
                p, q = at[ids[i]], at[ids[j]]
                ends.append(p + (q - p) * o[i] / (o[i] - o[j]))
        parts.append(LineString(ends))
    if not parts:
        return []
    got = shapely.line_merge(shapely.union_all(parts, grid_size=1e-6))
    return [np.array(g.coords) for g in shapely.get_parts(got)
            if g.geom_type == "LineString" and g.length > .10]


def isolines(whole, g, s, room=(560.0, 380.0), kinds=("low_x", "low_y")
             ) -> list[Drawing]:
    """The slabs of a storey by lines of equal value, a drawing for each of
    ``kinds`` (:data:`core.calc_slabs.MAPS`)."""
    st = next((st for st in s.storeys if st.key == g.storey), None)
    if st is None:
        return []
    shape = _outline(s, st)
    out = []
    for n, what in enumerate(kinds):
        words, unit = calc_slabs.MAPS[what]
        parts = [(f, at, v) for f, at, v in calc_slabs.mapped(
            g.of, None, what) if len(at) > 3]
        if not parts:
            continue
        p = _Plan(whole, s, st, shape, room, "isolines")
        d = p.d
        p.edges()
        p.beams(names=False, width=.18)
        p.columns()
        low = min(float(v.min()) for _f, _a, v in parts)
        high = max(float(v.max()) for _f, _a, v in parts)
        values = levels_of(low, high)
        for f, at, v in parts:
            mesh = meshed(at, v, f.area)
            c = f.area.representative_point()
            taken = [p.at((c.x, c.y))]
            for value in values:
                ink = BAR if value > 0 else DIM
                lines = contours(*mesh, value)
                for line in lines:
                    d.path([p.at(q) for q in line], ink, .18)
                if lines:                 # said once in each panel, where
                    spots = [p.at(q) for q in max(lines, key=len)]
                    x, y = max(spots, key=lambda q: min(   # there is room
                        math.dist(q, o) for o in taken))
                    taken.append((x, y))
                    d.text(x, y + .7, num(value, 2), 1.7, ink, "center",
                           backed=True)
            x, y = p.at((c.x, c.y))
            k = int(np.abs(v).argmax())
            d.text(x, y, f"{f.name}: {num(float(v[k]), 2)}", 2.0, INK,
                   "center", True, backed=True)
        out.append(_drawing(("isolines", st.name, st.key, what), tr(
            "{what} of {storey} ({unit})", what=tr(words), storey=st.name,
            unit=unit), f"1:{p.scale}", d))
    return out

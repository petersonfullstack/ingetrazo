# SPDX-License-Identifier: GPL-3.0-or-later
"""What of the drawing runs into the structure: foundations over one another
or too near at different depths, pipes through beams, columns and slabs past
what NBR 6118 lets a hole be, doors behind columns, and bars that do not fit
where a beam goes through a column. kN, m."""
from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import combinations

import numpy as np
from shapely.geometry import LineString, Point, Polygon

from core import nbr6118 as code
from core.calc_model import STOPS, TELLS, Problem
from core.calc_read import opening_of
from core.i18n import tr
from core.units import localized

#: A hole across a beam (13.2.5.1): the most, how far from a face and, in
#: heights of the beam, from its support and the next one.
HOLE, FACE, HEIGHTS = .12, .05, 2.0
#: Neighbouring foundations at different depths (NBR 6122, 7.7.4): the line
#: from edge to edge leans this much from the upright in weak and in sound
#: soil, degrees.
WEAK, SOUND = 60.0, 45.0
#: Of the shorter span of a slab, the most of an opening (13.2.5.2).
OF_SPAN = 10


@dataclass
class Tube:
    """A pipe or a conduit: its axis and how thick it is outside."""

    id: int
    name: str
    a: np.ndarray
    b: np.ndarray
    d: float

    @property
    def upright(self) -> bool:
        way = self.b - self.a
        return abs(way[2]) > .9 * np.linalg.norm(way)


def _cm(v: float) -> str:
    return localized(f"{v * 100:.1f}".rstrip("0").rstrip("."))


def tubes(link) -> list[Tube]:
    out = []
    levels = {lv["id"]: lv["z"] for lv in link.project["levels"]}
    kinds = {t["id"]: t["name"] for t in link.project["types"]}
    for key, row in link.project["elements"].items():
        if row["category"] not in ("pipe", "conduit") or link.id_of(
                int(key)) not in link.shown:
            continue
        p = link.query("element_get", id=int(key))["params"]
        if "start" not in p or "end" not in p:
            continue
        d = link.query("type_get", type=row["type"])["params"].get(
            "diameter") or 0.0
        z = levels[row["level"]]
        a = np.array((*p["start"], z + p.get("start_offset", 0.0)))
        b = np.array((*p["end"], z + p.get("end_offset", 0.0)))
        if d > 0 and np.linalg.norm(b - a) > 1e-3:
            out.append(Tube(int(key), kinds[row["type"]], a, b, d))
    return out


def found(link, s, criteria, sets: dict | None = None) -> list[Problem]:
    """All of them; ``sets`` are the bars by the number of their piece."""
    names = s.names()
    out = [p for p in s.problems if p.code in (
        "born", "floating", "slab-loose", "loose", "short-of", "no-support")]
    out += _foundations(s)
    all_ = tubes(link)
    out += _beams(s, all_, criteria, names) + _columns(s, all_, names) \
        + _slabs(s, all_)
    out += _doors(link, s, names)
    if sets:
        out += _joints(s, sets, criteria, names)
    return out


# ---- foundations ------------------------------------------------------------------------------------

def _foundations(s) -> list[Problem]:
    out = []
    ground = [g for g in s.read.ground if g.sort != "Pile"]
    for g, h in combinations(ground, 2):
        at = g.outline.centroid
        over = g.outline.intersection(h.outline).area
        tall = min(g.top, h.top) - max(g.low, h.low)
        if over > 1e-3 and tall > 1e-3 and "Strip" not in (g.sort, h.sort) \
                and "PileCap" not in (g.sort, h.sort):
            out.append(Problem("pads", STOPS, tr(
                "Foundations [{a}] and [{b}] lie on one another over {m} m²: "
                "one for both, or smaller ones", a=g.id, b=h.id, m=localized(
                    f"{over:.2f}")), (g.id, h.id), (at.x, at.y)))
            continue
        deep = abs(g.low - h.low)
        gap = g.outline.distance(h.outline)
        if deep < .10 or over > 1e-3 or gap > deep * math.tan(math.radians(
                WEAK)):
            continue
        lean = math.degrees(math.atan2(gap, deep))
        out.append(Problem("depths", STOPS if lean < SOUND else TELLS, tr(
            "Foundations [{a}] and [{b}] are {gap} cm apart with {deep} cm "
            "between their depths: {lean}° from the upright, and it takes "
            "{weak}° in weak soil, {sound}° in sound soil (NBR 6122, 7.7.4)",
            a=g.id, b=h.id, gap=_cm(gap), deep=_cm(deep), lean=f"{lean:.0f}",
            weak=f"{WEAK:.0f}", sound=f"{SOUND:.0f}"), (g.id, h.id), (
                at.x, at.y)))
    return out


# ---- pipes -------------------------------------------------------------------------------------------------

def _within(t: Tube, body: Polygon, low: float, high: float) -> tuple | None:
    """The part of the axis of a pipe inside a prism that stands: its two
    ends."""
    a, b = t.a, t.b
    if t.upright:
        if not body.contains(Point(a[:2])) or max(a[2], b[2]) <= low \
                or min(a[2], b[2]) >= high:
            return None
        z = sorted((min(max(v, low), high) for v in (a[2], b[2])))
        return np.array((*a[:2], z[0])), np.array((*a[:2], z[1]))
    line = LineString([a[:2], b[:2]])
    part = line.intersection(body)
    if part.is_empty or part.length < 1e-3:
        return None
    ends = [np.array(c[:2]) for c in (getattr(part, "geoms", [part])[
        0].coords[0], getattr(part, "geoms", [part])[-1].coords[-1])]
    whole = np.linalg.norm((b - a)[:2])
    got = []
    for p in ends:
        u = np.linalg.norm(p - a[:2]) / whole
        got.append(np.array((*p, a[2] + (b[2] - a[2]) * u)))
    if max(g[2] for g in got) + t.d / 2 <= low or min(
            g[2] for g in got) - t.d / 2 >= high:
        return None
    return tuple(got)


def _beams(s, all_, criteria, names) -> list[Problem]:
    out = []
    pieces = {b.id: b for b in s.read.beams}
    holes: dict = {}
    for bar in s.bars.values():
        b = pieces.get(bar.piece)
        if bar.kind != "beam" or b is None or not b.section.fck:
            continue
        w, h = b.section.size
        axis = LineString([bar.a, bar.b])
        body = axis.buffer(w / 2, cap_style="flat")
        top = max(s.nodes[bar.i][2], s.nodes[bar.j][2]) if not b.flat \
            else b.z[0]
        cover = criteria.cover("beam", b.id)
        for t in all_:
            got = _within(t, body, top - h, top)
            if got is None:
                continue
            why = _hole(t, got, axis, w, h, top, cover)
            name = names.get(b.id, f"[{b.id}]")
            if why is None:
                holes.setdefault(b.id, []).append((
                    axis.project(Point(got[0][:2])), t, h, bar))
                continue
            out.append(Problem("pipe-beam", STOPS, tr(
                "{pipe} goes through {name}: {why}", pipe=t.name, name=name,
                why=why), (t.id, b.id), (float(got[0][0]), float(
                    got[0][1])), bar.storey))
    ends = _supports(s)
    for n, some in holes.items():
        name = names.get(n, f"[{n}]")
        for u, t, h, bar in some:
            if t.upright:
                continue
            near = min((d - t.d / 2 for d in (
                u - ends.get((bar.id, 0), -9), bar.length - u - ends.get(
                    (bar.id, 1), -9))), default=9)
            if near < HEIGHTS * h - 1e-6:
                out.append(Problem("pipe-support", TELLS, tr(
                    "{pipe} goes through {name} {gap} cm from its support: "
                    "nearer than 2h = {least} cm the beam has to be verified "
                    "with the hole (13.2.5.1)", pipe=t.name, name=name,
                    gap=_cm(max(near, 0)), least=_cm(HEIGHTS * h)), (
                        t.id, n), _at(bar, u), bar.storey))
        for (u, t, h, bar), (v, o, _h, bar2) in combinations(some, 2):
            gap = abs(u - v) - (t.d + o.d) / 2
            if bar is bar2 and not t.upright and not o.upright \
                    and gap < HEIGHTS * h - 1e-6:
                out.append(Problem("pipe-next", TELLS, tr(
                    "Two holes {gap} cm apart in {name}: nearer than 2h = "
                    "{least} cm the beam has to be verified with them "
                    "(13.2.5.1)", gap=_cm(max(gap, 0)), name=name,
                    least=_cm(HEIGHTS * h)), (t.id, o.id, n), _at(bar, u),
                    bar.storey))
    return out


def _at(bar, u: float) -> tuple:
    t = u / max(bar.length, 1e-9)
    return tuple(p + (q - p) * t for p, q in zip(bar.a, bar.b))


def _supports(s) -> dict:
    """How far into each end of a bar the column it is on goes."""
    columns = [c.outline() for c in s.read.columns]
    out = {}
    for bar in s.bars.values():
        if bar.kind != "beam":
            continue
        axis = LineString([bar.a, bar.b])
        for end, p in ((0, bar.a), (1, bar.b)):
            for c in columns:
                if c.buffer(.02).contains(Point(p)):
                    out[bar.id, end] = max(out.get((bar.id, end), 0.0),
                                           axis.intersection(c).length)
    return out


def _hole(t: Tube, got, axis, w: float, h: float, top: float,
          cover: float) -> str | None:
    """Why a pipe may not go through a beam there."""
    p, q = got
    if t.upright:
        if t.d > w / 3 + 1e-6:
            return tr("an upright hole takes up to a third of the width, "
                      "{most} cm (21.3.3)", most=_cm(w / 3))
        face = w / 2 - axis.distance(Point(p[:2])) - t.d / 2
        least = max(FACE, 2 * cover)
        if face < least - 1e-6:
            return tr("the hole is {gap} cm from its face, and it takes "
                      "{least} cm (21.3.3)", gap=_cm(max(face, 0)),
                      least=_cm(least))
        return None
    inside = float(np.linalg.norm((q - p)[:2]))
    if inside > 1.8 * w:
        return tr("it runs along inside it")
    most = min(HOLE, h / 3)
    if t.d > most + 1e-6:
        return tr("the hole of {d} cm is over {most} cm, the most of 12 cm "
                  "and a third of its height (13.2.5.1)", d=_cm(t.d),
                  most=_cm(most))
    least = max(FACE, 2 * cover)
    faces = min(top - max(p[2], q[2]), min(p[2], q[2]) - (top - h)) \
        - t.d / 2
    if faces < least - 1e-6:
        return tr("the hole is {gap} cm from its top or its bottom, and it "
                  "takes {least} cm (13.2.5.1)", gap=_cm(max(faces, 0)),
                  least=_cm(least))
    return None


def _columns(s, all_, names) -> list[Problem]:
    out = []
    for c in s.read.columns:
        if not c.section.fck:
            continue
        for t in all_:
            got = _within(t, c.outline(), *c.z)
            if got is not None:
                out.append(Problem("pipe-column", STOPS, tr(
                    "{pipe} goes through the column {name}: its section is "
                    "all counted, and a pipe in it asks for drains (13.2.6)",
                    pipe=t.name, name=names.get(c.id, f"[{c.id}]")), (
                        t.id, c.id), (float(got[0][0]), float(got[0][1]))))
    return out


def _slabs(s, all_) -> list[Problem]:
    from core.calc_slabs import _spans, _turn
    out = []
    held: dict = {}
    for b in s.bars.values():
        if b.kind == "beam":
            held.setdefault(b.storey, []).append(LineString([b.a, b.b]))
    columns = [c.outline() for c in s.read.columns]
    for p in s.panels:
        top = p.slab.top
        spans = _spans(p.area, _turn(p.area))
        flat = not any(line.distance(p.area) < .30
                       for line in held.get(p.storey, ()))
        for t in all_:
            if t.upright and _within(t, p.area, top - p.slab.thickness,
                                     top) is not None:
                at = Point(t.a[:2])
                if t.d > spans[0] / OF_SPAN + 1e-6:
                    out.append(Problem("pipe-slab", STOPS, tr(
                        "{pipe} opens {d} cm in {name}: over a tenth of its "
                        "span, {most} cm, the slab has to be verified with "
                        "the opening (13.2.5.2)", pipe=t.name, d=_cm(t.d),
                        name=p.name, most=_cm(spans[0] / OF_SPAN)), (
                            t.id, p.piece), (at.x, at.y), p.storey))
                elif flat and any(c.distance(at) < 8 * .9 * p.slab.thickness
                                  for c in columns):
                    out.append(Problem("pipe-punch", TELLS, tr(
                        "{pipe} is under 8d from a column in {name}, which "
                        "has no beams: draw the opening in the slab, its "
                        "punching counts it (19.5.2.5)", pipe=t.name,
                        name=p.name), (t.id, p.piece), (at.x, at.y),
                        p.storey))
    return out


# ---- doors, bars ----------------------------------------------------------------------------------------------

def _doors(link, s, names) -> list[Problem]:
    out = []
    walls: dict = {}
    levels = {lv["id"]: lv["z"] for lv in link.project["levels"]}
    rows = link.project["elements"]
    for key, row in rows.items():
        if row["category"] not in ("door", "window") or link.id_of(
                int(key)) not in link.shown:
            continue
        got = link.query("element_get", id=int(key))
        p = got["params"]
        host = str(p.get("host"))
        if host not in rows or rows[host]["category"] != "wall":
            continue
        if host not in walls:
            own = link.query("element_get", id=int(host))
            walls[host] = own["params"], own["derived"]["thickness"], levels[
                rows[host]["level"]] + own["params"]["base_offset"]
        w, thick, z = walls[host]
        if w.get("bulge"):
            continue
        size = opening_of(link.query("type_get", type=row["type"])["params"],
                          got["derived"])
        if size is None:
            continue
        a, b = np.array(w["start"]), np.array(w["end"])
        way = (b - a) / np.linalg.norm(b - a)
        c = a + way * p["offset"]
        half = size[0] / 2
        out_ = np.array((-way[1], way[0])) * (thick / 2 + .05)
        body = Polygon([c - way * half - out_, c + way * half - out_,
                        c + way * half + out_, c - way * half + out_])
        low = z + (p.get("sill_height") or 0.0)
        for col in s.read.columns:
            if min(col.z[1], low + size[1]) - max(
                    col.z[0], low) > .05 and col.outline().intersection(
                        body).area > 5e-4:
                out.append(Problem("door", STOPS, tr(
                    "{door} is behind the column {name}", door=got["type"][
                        "name"], name=names.get(col.id, f"[{col.id}]")), (
                            int(key), col.id), (float(c[0]), float(c[1]))))
    return out


def _joints(s, sets, criteria, names) -> list[Problem]:
    """The bars of a beam and those of the column it goes through, side by
    side in the width of the beam: thicknesses and what the concrete asks
    to pass between them (18.3.2.2)."""
    out = []
    pieces = {b.id: b for b in s.read.beams}
    for c in s.read.columns:
        up = [(b.points[:, :2].mean(0), v.diameter) for v in sets.get(
            c.id, ()) for b in v.bars if not b.closed and np.ptp(
                b.points[:, 2]) > .5 * (c.z[1] - c.z[0])]
        if not up:
            continue
        body = c.outline()
        for bar in s.bars.values():
            b = pieces.get(bar.piece)
            if bar.kind != "beam" or b is None or not any(
                    body.contains(Point(p)) for p in (bar.a, bar.b)):
                continue
            way = (np.array(bar.b) - bar.a) / bar.length
            side = np.array((-way[1], way[0]))
            middle = float(np.array(bar.a) @ side)
            w = b.section.size[0]
            for low in (True, False):
                mine = _layer(sets.get(b.id, ()), body, b, low)
                # Those of the column at one place across count once.
                there = sorted({round(float(p @ side) - middle, 2): d
                                for p, d in up if abs(float(
                                    p @ side) - middle) < w / 2}.items())
                if len(mine) < 2:
                    continue
                thick = max(mine)
                room = w - 2 * criteria.cover("beam", b.id) - .01
                need = sum(mine) + sum(d for _x, d in there) + (
                    len(mine) - 1) * code.clear_between(
                        thick, criteria["aggregate"])
                if need > room + 5e-3:
                    out.append(Problem("joint", TELLS, tr(
                        "In {column}, {n} bars at the {face} of {beam} and "
                        "{m} of the column take {need} cm of the {room} cm "
                        "there are: fewer or thicker bars, or a second layer",
                        column=names.get(c.id, ""), n=len(mine), face=tr(
                            "bottom") if low else tr("top"), beam=names.get(
                                b.id, ""), m=len(there), need=_cm(need),
                        room=_cm(room)), (c.id, b.id), c.at, bar.storey))
    return _once(out)


def _layer(sets, body, b, low: bool) -> list[float]:
    """The sizes of the bars of the layer nearest a face that go into a
    column."""
    z0, z1 = b.z[0] - b.section.size[1], b.z[0]
    rows = []
    for v in sets:
        for bar in v.bars:
            if bar.closed:
                continue
            p = bar.points
            k = int(np.hypot(*np.diff(p[:, :2], axis=0).T).argmax())
            line = LineString(p[k:k + 2, :2])
            if line.length > .5 and line.intersection(body).length > .03:
                rows.append((float(p[k, 2]), v.diameter))
    if not rows:
        return []
    edge = min(z for z, _d in rows) if low else max(z for z, _d in rows)
    if (edge - z0 if low else z1 - edge) > .12:
        return []
    return [d for z, d in rows if abs(z - edge) < .015]


def _once(rows) -> list[Problem]:
    seen, out = set(), []
    for p in rows:
        if (p.code, p.pieces, p.text) not in seen:
            seen.add((p.code, p.pieces, p.text))
            out.append(p)
    return out

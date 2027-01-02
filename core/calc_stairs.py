# SPDX-License-Identifier: GPL-3.0-or-later
"""Concrete stairs cast in place: flights, landings and turning treads as
plates of one thickness, folded where they meet. What they bring goes on the
beams, slabs and walls that hold them (:func:`carry`); by themselves they are
analysed as they stand, on those same edges, and given their bars (NBR 6118,
17, 19 and 20; NBR 6120 for the use). Where the pulled face of a fold opens
out the bars go straight on to the other face, or they would burst it
(18.2.4). A stair of any shape is read from its underside. kN, m."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from core import concrete_strength as cs
from core import nbr6118 as code
from core import nbr6120
from core import slab_strength as slab
from core.calc_beams import CAMBER, FELT, SEEN, _used
from core.calc_checks import UNVERIFIED, Check, compared
from core.i18n import tr
from core.units import localized

#: How near a landing the beam or the wall that holds it is, m, in plan and in
#: height.
NEAR, HIGH = .25, .45
#: How far from the first riser the underside of a flight may come to the
#: floor, m: about a tread.
STEP = .30
#: The side of the pieces it is cut in and between the supports of an edge, m.
MESH = .20
#: Steps of solid brick over the slab, kN/m³ (NBR 6120:2019, Table 1).
BRICK = 18.0
#: The least thickness of one (13.2.4.1), and the thinnest main bars.
LEAST, THIN = .08, .0063


#: What a stair may be seen by, and the unit: the moments of the ultimate
#: combination that pull its underside are positive.
MAPS = {"along": ("Moment along", "kNm/m"),
        "across": ("Moment across", "kNm/m"), "shear": ("Shear", "kN/m"),
        "sag": ("Sag at once, not cracked", "mm")}


@dataclass
class Plate:
    """A flight, a landing or a facet of a curved one, by the middle of its
    slab."""

    ring: np.ndarray
    #: Which way it is walked, in plan.
    way: np.ndarray
    #: Whether it has steps on it.
    steps: bool
    #: As it is analysed, where it is another: the flights of a free stair
    #: meet its landings along their whole edges, at the height of these;
    #: empty: it is of another plate.
    model: np.ndarray | None = None

    @property
    def analysed(self) -> np.ndarray:
        return self.ring if self.model is None else self.model

    @property
    def area(self) -> float:
        """In plan."""
        return Polygon(self.ring[:, :2]).area

    @property
    def climb(self) -> float:
        """How much longer it is than its plan."""
        n = np.cross(self.ring - self.ring[0], np.roll(
            self.ring, -1, 0) - self.ring[0]).sum(0)
        return float(np.linalg.norm(n) / max(abs(n[2]), 1e-9))


@dataclass
class Edge:
    """An edge that something holds."""

    a: np.ndarray
    b: np.ndarray
    #: ``foot``, ``top`` or ``landing``.
    kind: str
    #: The storey it leans on, or ``""`` for the ground.
    storey: str = ""
    #: What holds it, as it is told; None: nothing does.
    on: str | None = None
    #: The wall it leans on, whose foot takes it.
    wall: int = 0

    @property
    def long(self) -> float:
        return float(np.linalg.norm(self.b - self.a))


@dataclass
class StairPiece:
    id: int
    plates: list
    waist: float
    riser: float
    #: Where it begins and ends, the floors.
    z: tuple
    concrete: object
    #: The edges that may be held.
    edges: list
    mark: str = ""
    #: The radii and the turned lines of a curved one: ``(centre, inner,
    #: outer, angles, heights)``.
    curved: tuple | None = None
    #: The flights of a free one that turn: ``(first plate, the one after the
    #: last, centre, inner, outer, angles, heights)``.
    arcs: list = field(default_factory=list)
    width: float = 1.0
    #: Whether its steps are of brick, what the railing of each side weighs
    #: on a metre of it, kN, and whether nothing is meant to hold its landings.
    brick: bool = False
    rail: float = 0.0
    free: bool = False
    use: str = ""
    q: float = 0.0
    finish: float = 0.0
    name: str = ""

    @property
    def held(self) -> list:
        return [e for e in self.edges if e.on is not None and not (
            self.free and e.kind == "landing")]

    @property
    def clamped(self) -> bool:
        """Whether its ends have to be held against turning too: one about a
        centre, or with a flight that turns and nothing between its ends,
        would turn over its chord."""
        return bool(self.curved or self.arcs and not any(
            e.kind == "landing" for e in self.held))

    def dead(self, p: Plate) -> float:
        """What a plate weighs with its steps and its finish, kN on a square
        metre of plan."""
        steps = self.riser / 2 if p.steps else 0.0
        return nbr6120.CONCRETE * self.waist * p.climb + (
            BRICK if self.brick else nbr6120.CONCRETE) * steps \
            + 2 * self.rail * p.climb / self.width + self.finish

    @property
    def why(self) -> str:
        if self.waist < LEAST:
            return tr("its slab is under 8 cm")
        if any(e.on is None for e in self.edges if e.kind == "foot"):
            return tr("nothing holds its foot: it begins where there is "
                      "neither a floor nor a beam")
        if any(e.on is None for e in self.edges if e.kind != "landing"):
            return tr("nothing holds its top: a beam, a slab or a wall goes "
                      "there")
        turns = any(float(p.way @ q.way) < .95 for p, q in zip(
            self.plates, self.plates[1:]))
        if turns and not self.curved and not self.free and not any(
                e.kind == "landing" for e in self.held):
            return tr("nothing holds its landing: a beam or a wall goes "
                      "along one of its sides, at its height, or the landing "
                      "is said to be free in the loads")
        return ""


# ---- reading it ---------------------------------------------------------------------------------

def read(link, n: int, row: dict, kind: dict, criteria) -> StairPiece | str:
    """The stair as plates, or why it is not one."""
    build = kind.get("build") or {}
    if build.get("construction") != "CastInPlace":
        return tr("only a stair cast in place is calculated: choose it in "
                  "its type") if build.get("construction") == "Solid" \
            else tr("put its load on the beams by hand")
    got = link.query("element_get", id=n)
    params, check = got["params"], got["derived"]["check"]
    faces = []
    for f in link.shown[link.id_of(n)].group.mesh.faces:
        ring = np.array([v.toTuple() for v in f.vertices], float)
        normal = np.cross(ring - ring[0], np.roll(ring, -1, 0) - ring[0]
                          ).sum(0)
        size = np.linalg.norm(normal)
        if size > 1e-6 and normal[2] / size < -.2:
            faces.append((ring, normal / size))
    if not faces:
        return tr("its underside was not found")
    waist, riser = build["waist"], check["riser"]
    low = min(f[0][:, 2].min() for f in faces)
    z = low, low + riser * check["risers"]
    out = StairPiece(n, [], waist, riser, z, criteria.concrete("slab", n),
                     [], row["mark"], width=kind["width"])
    if params["layout"]["shape"] == "Free":
        _flights(out, link.query("stair_check", id=n))
    elif params["layout"]["shape"] == "Spiral":
        _turning(out, params, kind, check)
    else:
        _folded(out, faces, check["tread"], low)
    if not out.plates:
        return tr("its underside was not found")
    return out


def _flights(s: StairPiece, told: dict) -> None:
    """A free stair by the flights the engine says it has, one after another,
    each by the middle of its slab: a flight goes on a tread or so under the
    landing it rises to, until it is as high as the middle of that. It is
    analysed with the two joined where the landing begins."""
    half, tread, rise = s.width / 2, told["tread"], s.riser
    steep = math.hypot(tread, rise) / tread * s.waist / 2
    bit = (steep - s.waist / 2) * tread / rise
    floor, runs = s.z[0], told["runs"]
    begin = 2 * steep * tread / rise      # where its soffit leaves the floor
    for k, r in enumerate(runs):
        at, way = np.array(r["origin"]), np.array(r["dir"])
        n, lands = r["treads"], r["landing"] is not None
        long = n * tread
        end = long + (tread + bit if lands else 0.0)

        def z(u, floor=floor) -> float:
            return floor + u * rise / tread - steep

        def line(o, go, u, high) -> np.ndarray:
            left = np.array((-go[1], go[0]))
            return np.array([[*(o + go * u + left * v), high]
                             for v in (-half, half)])
        begin = min(begin, max(end - .05, 0.0))
        starts = begin if not k else 0.0
        low = z(begin) if not k or begin else z(0.0)
        high = z(end)
        if r["center"] is None:
            o, go = at, way
            first, last = (line(o, go, u, z(u)) for u in (begin, end))
            a, b = line(o, go, starts, low), line(o, go, max(
                long, starts + .05), high)
            s.plates.append(Plate(np.array([
                first[0], last[0], last[1], first[1]]), go, True, np.array([
                    a[0], b[0], b[1], a[1]])))
        else:
            first, o, go = _bend_of(
                s, r, n, begin / max(long, 1e-9), z, long, (
                    starts / max(long, 1e-9), low, high))
            last = line(o, go, end - long, z(end))
            if lands:                     # on under the landing, straight
                near = line(o, go, 0.0, z(long))
                s.plates.append(Plate(np.array([
                    near[0], last[0], last[1], near[1]]), go, True,
                    np.zeros((0, 3))))
        if not k:
            s.edges.append(Edge(*first, "foot"))
        floor, begin = floor + rise * (n + lands), 0.0
        if lands:
            after = runs[k + 1]
            begin = bit
            _flat_part(s, r, (o, go, end, long), after, bit, floor
                       - s.waist / 2)
        elif k == len(runs) - 1:
            s.edges.append(Edge(*last, "top"))


def _bend_of(s: StairPiece, r: dict, n: int, start: float, z, long: float,
             model: tuple) -> tuple:
    """The facets of a flight that turns: its first edge, and where it ends
    and the way it goes there. ``model``: where it starts, of its length, and
    how high its two ends are as it is analysed."""
    c, bend = np.array(r["center"]), math.radians(r["bend_deg"])
    at, side = np.array(r["origin"]), math.copysign(1.0, bend)
    far = float(np.hypot(*(at - c)))
    radii = (far - s.width / 2, far + s.width / 2)

    def across(parts, high) -> tuple:
        turned = math.atan2(*(at - c)[::-1]) + bend * parts
        return turned, [np.array([[*(c + v * np.array((
            math.cos(a), math.sin(a)))), h] for v in radii])
            for a, h in zip(turned, high)]
    parts = np.linspace(start, 1, n + 1)
    high = np.array([z(u * long) for u in parts])
    angles, lines = across(parts, high)
    _a, joined = across(np.linspace(model[0], 1, n + 1), np.linspace(
        *model[1:], n + 1))
    first = len(s.plates)
    for a, b, p, q, t in zip(lines, lines[1:], joined, joined[1:], (
            angles[1:] + angles[:-1]) / 2):
        go = side * np.array((-math.sin(t), math.cos(t)))
        for ring, as_ in (((a[0], a[1], b[1]), (p[0], p[1], q[1])), (
                (a[0], b[1], b[0]), (p[0], q[1], q[0]))):
            s.plates.append(Plate(np.array(ring), go, True, np.array(as_)))
    s.arcs.append((first, len(s.plates), c, *radii, angles, high))
    last = angles[-1]
    return lines[0], c + far * np.array((math.cos(last), math.sin(
        last))), side * np.array((-math.sin(last), math.cos(last)))


def _flat_part(s: StairPiece, r: dict, came: tuple, after: dict, bit: float,
               z: float) -> None:
    """A landing less what the flight that rises to it takes of it, and its
    edges that no flight meets."""
    half = s.width / 2

    def strip(o, go, a, b) -> Polygon:
        left = np.array((-go[1], go[0])) * half
        return Polygon([o + go * a - left, o + go * b - left,
                        o + go * b + left, o + go * a + left])
    o, way, end, long = came
    there = end - long
    under = strip(o, way, -.5, there) if r["center"] is not None else strip(
        o, way, end - .5, end)
    a, go = np.array(after["origin"]), np.array(after["dir"])

    def outline(shape) -> np.ndarray:
        """Of its greatest part, at the height of the landing."""
        part = max(shapely.get_parts(shape.difference(under.buffer(1e-6))),
                   key=lambda g: g.area).simplify(.001)
        ring = np.array(shapely.geometry.polygon.orient(Polygon(
            part.exterior)).exterior.coords)[:-1]
        return np.column_stack([ring, np.full(len(ring), z)])
    flat = Polygon(r["landing"])
    if flat.difference(under).area < .02:
        return
    at = outline(flat.union(strip(a, go, -1e-4, bit)))
    whole = np.array(r["landing"])
    s.plates.append(Plate(at, way, False, np.column_stack([
        whole, np.full(len(whole), z)])))
    beside = [under.buffer(.01), strip(a, go, -.02, .5)]
    at = outline(flat)
    for p, q in zip(at, np.roll(at, -1, 0)):
        mid = Point((p[:2] + q[:2]) / 2)
        if math.dist(p, q) > .30 and not any(
                g.buffer(.01).contains(mid) for g in beside):
            s.edges.append(Edge(p, q, "landing"))


def _folded(s: StairPiece, faces, tread: float, low: float) -> None:
    """Flights and what joins them, each flight set to begin where what comes
    before it ends."""
    pitch = tread / math.hypot(tread, s.riser)
    flights, flat = [], []
    for ring, n in faces:
        if len(ring) == 4 and abs(-n[2] - pitch) < .01:
            flights.append((ring, n))
        elif ring[:, 2].max() > low + .02:
            flat.append(Polygon(ring[:, :2]))
    flights.sort(key=lambda f: f[0][:, 2].min())
    joined = unary_union([p.buffer(.004, join_style="mitre") for p in flat]
                         ).buffer(-.004, join_style="mitre") if flat \
        else Polygon()
    for ring, _n in flights:
        joined = joined.difference(Polygon(ring[:, :2]).buffer(1e-6))
    landings = [g.simplify(.002) for g in shapely.get_parts(joined)
                if g.geom_type == "Polygon" and g.area > .02]
    lift = s.waist / pitch / 2
    before, end = None, None
    for k, (ring, n) in enumerate(flights):
        ring = ring.copy()
        way = np.array(n[:2]) / np.hypot(*n[:2])   # up it
        order = np.argsort(ring[:, 2])
        start, last = ring[order[:2]], ring[order[2:]]
        if k and before is not None:
            # What turns between two flights is taken level, and the rest
            # goes down with it.
            ring[:, 2] += end - start[:, 2].mean()
            start, last = ring[order[:2]], ring[order[2:]]
        mid = ring.copy()
        mid[:, 2] += lift
        s.plates.append(Plate(mid, way, True))
        if not k:
            s.edges.append(Edge(*(p + (0, 0, lift) for p in start), "foot"))
        end = float(last[:, 2].mean())
        line = LineString(last[:, :2])
        before = next((g for g in landings if g.distance(
            line.centroid) < .02), None)
        if before is not None:
            landings.remove(before)
            _landing(s, before, end + lift, way, flights, k)
        elif k == len(flights) - 1:
            s.edges.append(Edge(*(p + (0, 0, lift) for p in last), "top"))
    if not any(e.kind == "top" for e in s.edges):
        # It ends in a landing: its farthest edge is the top.
        rest = [e for e in s.edges if e.kind == "landing"]
        if rest:
            flight = s.plates[-2] if len(s.plates) > 1 else s.plates[-1]
            far = max(rest, key=lambda e: float(((e.a + e.b)[:2] / 2)
                                                @ flight.way))
            far.kind = "top"


def _landing(s, g, z: float, way, flights, k: int) -> None:
    """The slab between a flight and the next, or at the end of the last."""
    if g.interiors:
        g = Polygon(g.exterior)
    ring = np.array(shapely.geometry.polygon.orient(g).exterior.coords)[:-1]
    at = np.column_stack([ring, np.full(len(ring), z)])
    s.plates.append(Plate(at, way, _turns(flights, k)))
    around = [Polygon(f[0][:, :2]) for f in flights]
    for p, q in zip(at, np.roll(at, -1, 0)):
        mid = Point((p[:2] + q[:2]) / 2)
        if math.dist(p, q) > .30 and not any(
                f.buffer(.03).contains(mid) for f in around):
            s.edges.append(Edge(p, q, "landing"))


def _turns(flights, k: int) -> bool:
    """Whether there are steps between a flight and the next: it begins
    higher than the other ends."""
    return k + 1 < len(flights) and flights[k + 1][0][:, 2].min() \
        - flights[k][0][:, 2].max() > .05


def _turning(s: StairPiece, params: dict, kind: dict, check: dict) -> None:
    """A stair about a centre: a facet or two for each tread."""
    lay = params["layout"]
    turn = math.radians(params["direction_deg"])
    side = 1 if lay["turn"] == "Left" else -1
    inner, wide = lay["inner_radius"], kind["width"]
    way = np.array((math.cos(turn), math.sin(turn)))
    left = np.array((-way[1], way[0])) * side
    centre = np.array(params["start"][:2]) + left * (inner + wide / 2)
    treads = check["risers"] - 1
    whole = check["run"] / (inner + wide / 2) if "run" in check else (
        treads * check["tread"] / (inner + 2 * wide / 3))
    first = math.atan2(*(-left)[::-1])
    angles = first + side * np.linspace(0, whole, treads + 1)
    pitch = math.atan2(s.riser * treads, whole * (inner + wide / 2))
    # Its underside is a waist under the inner corners of the steps.
    heights = s.z[0] + np.linspace(0, treads * s.riser, treads + 1)
    heights = np.maximum(heights - s.waist / math.cos(pitch) / 2, s.z[0]
                         + s.waist / 2)
    s.curved = centre, max(inner, .02), inner + wide, angles, heights
    lines = [np.array([[*(centre + r * np.array((math.cos(a), math.sin(a)))),
                        z] for r in (max(inner, .02), inner + wide)])
             for a, z in zip(angles, heights)]
    for a, b, t in zip(lines, lines[1:], (angles[1:] + angles[:-1]) / 2):
        go = side * np.array((-math.sin(t), math.cos(t)))
        for ring in ((a[0], a[1], b[1]), (a[0], b[1], b[0])):
            s.plates.append(Plate(np.array(ring), go, True))
    s.edges = [Edge(*lines[0], "foot"), Edge(*lines[-1], "top")]


# ---- in the building --------------------------------------------------------------------------

def carry(make, on) -> None:
    """What holds each stair, and what it brings: its weight and its use go
    in equal parts of a line on each edge, those that keep it in balance."""
    from core import calc_loads
    said = make.held.get("stairs", {})
    for s in make.read.stairs:
        s.name = s.mark or make.number("E", set())
        make.names[s.id] = s.name
        own = said.get(str(s.id)) or {}
        top = min((st for st in make.storeys if st.flat), key=lambda st: abs(
            st.z - s.z[1]), default=None)
        entry = make.kept["storeys"].get(top.level, {}) if top else {}
        s.use = own.get("use") or ("stairs.home_common" if str(entry.get(
            "use", "")).startswith("home.") else "stairs.public")
        use = nbr6120.USES[s.use]
        s.q = use.q
        s.finish = calc_loads.worth(nbr6120.FLOORS, own.get(
            "finish", entry.get("finish")))
        s.brick = own.get("steps") == "brick"
        s.rail, s.free = own.get("rail") or 0.0, bool(own.get("free"))
        for e in s.edges:
            _hold(make, s, e)
        if s.why:
            c = s.plates[0].ring[0]
            make.tell("stair", f"{s.name}: {s.why}", (s.id,), (
                float(c[0]), float(c[1])), weight="tells")
            continue
        parts = shares(s)
        case = on.case(f"use|{use.sort}|stairs|1|", tr("Use, stairs"),
                       nature="use", sort=use.sort, action=f"use|{use.sort}")
        dead = on.case("dead", tr("Finishes and walls"))
        for e, (g, q) in zip(s.held, parts):
            if e.wall:
                _down_the_wall(make, on, e, ((dead, g), (case, q)))
                continue
            if not e.storey:
                continue
            st = next(st for st in make.storeys if st.key == e.storey)
            a, b = _onto(make, st, e)
            long = math.dist(a, b)
            for what, name, kn in ((dead, "walls", g), (case, "use", q)):
                left = on.line(what, st, a, b, kn / long, kn / long)
                gone = sum(v - u for u, v in left) / long
                on.count(st.key, name, kn * (1 - gone))
                if gone > .5:
                    make.tell("stair-loose", tr(
                        "{name}: nothing under its edge at {storey} takes it",
                        name=s.name, storey=st.name), (s.id,), a, st.key)
        if s.free:
            _pulled(make, on, s, ((dead, s.dead), (case, lambda _p: s.q)))
        if s.clamped:
            make.tell("stair-held", tr(
                "{name}: its two ends are held against turning; what that "
                "asks of the beams there is not put on them", name=s.name), (
                    s.id,), weight="tells")


def _pulled(make, on, s: StairPiece, loads) -> None:
    """What a landing that nothing holds asks of the two ends: its weight is
    past the line between them, so that the top one is pulled towards it and
    the foot is pushed away."""
    foot, top = (next(e for e in s.edges if e.kind == k)
                 for k in ("foot", "top"))
    high = s.z[1] - s.z[0]
    a, b = ((e.a + e.b)[:2] / 2 for e in (foot, top))
    line = b - a
    line = line / max(np.hypot(*line), 1e-9)
    for case, load in loads:
        turns = np.zeros(2)
        for p in s.plates:
            c = np.array(Polygon(p.ring[:, :2]).centroid.coords[0]) - a
            turns += load(p) * p.area * (c - (c @ line) * line)
        if np.hypot(*turns) < .05:        # it is over the line of its ends
            continue
        for e, sign in ((top, 1.0), (foot, -1.0)):
            st = next((st for st in make.storeys if st.key == e.storey), None)
            if e.kind == "foot" and st is None:
                continue                  # on the ground
            if e.wall and _along_the_wall(make, on, e, case, sign * turns
                                          / high):
                continue
            if st is None or not on.push(case, st, *(ends := _onto(
                    make, st, e)), sign * turns / high / math.dist(*ends)):
                make.tell("stair-loose", tr(
                    "{name}: its free landing pulls what holds its {end} with "
                    "{kn} kN along the ground, and nothing in the analysis "
                    "takes it", name=s.name, end=tr("top") if e is top
                    else tr("foot"), kn=localized(
                        f"{np.hypot(*turns) / high:.1f}")), (s.id,), tuple(
                            map(float, e.a[:2])))


def _along_the_wall(make, on, e: Edge, case: str, f) -> bool:
    """A force along the ground (x and y, kN) on a concrete wall, at the
    height of the edge; whether there is one in the analysis."""
    shells = [w for w in make.shells if w.piece == e.wall]
    if not shells:
        return False
    a, b = e.a[:2], e.b[:2]
    w = min(shells, key=lambda w: LineString([w.a, w.b]).distance(
        Point((a + b) / 2)))
    u = sorted(float(np.clip((p - w.a) @ w.way, 0, w.long)) for p in (a, b))
    z = min(max(float(e.a[2]), w.z[0]), w.z[1])
    n = max(math.ceil((u[1] - u[0]) / .25), 1)
    for k in range(n + 1):
        part = (.5 if k in (0, n) else 1.0) / n
        on.put(case, {"type": "node", "node": make.node(*w.at(
            u[0] + (u[1] - u[0]) * k / n, z)), "f": [
                float(f[0]) * part, float(f[1]) * part, 0, 0, 0, 0]})
    return True


def _down_the_wall(make, on, e: Edge, loads) -> None:
    """What an edge puts on a wall: on the plate of one of concrete, where it
    is; of masonry it is of its foot, whatever is there."""
    a, b = (np.asarray(v, float) for v in (e.a[:2], e.b[:2]))
    shells = [w for w in make.shells if w.piece == e.wall]
    if shells:
        w = min(shells, key=lambda w: LineString([w.a, w.b]).distance(
            Point((a + b) / 2)))
        u = sorted(float(np.clip((p - w.a) @ w.way, 0, w.long))
                   for p in (a, b))
        z = min(max(float(e.a[2]), w.z[0]), w.z[1])
        n = max(math.ceil((u[1] - u[0]) / .25), 1)
        nodes = [make.node(*w.at(u[0] + (u[1] - u[0]) * k / n, z))
                 for k in range(n + 1)]
        for case, kn in loads:
            for k, node in enumerate(nodes):
                part = kn / n * (.5 if k in (0, n) else 1.0)
                on.put(case, {"type": "node", "node": node, "f": [
                    0, 0, -part, 0, 0, 0]})
            on.count(w.storey, "walls" if case == "dead" else "use", kn)
        return
    long = math.dist(a, b)
    st = next((st for st in make.storeys if st.key == e.storey), None)
    if st is not None:                    # it stands on a beam or a slab
        for case, kn in loads:
            left = on.line(case, st, tuple(a), tuple(b), kn / long, kn / long)
            gone = sum(v - u for u, v in left) / long
            on.count(st.key, "walls" if case == "dead" else "use",
                     kn * (1 - gone))
        return
    line = LineString([a, b])
    if not any(g.outline.buffer(.05).intersects(line)
               for g in make.read.ground):
        make.tell("no-foundation", tr(
            "{wall} has no foundation drawn: what the stair puts on it goes "
            "to none", wall=e.on), (e.wall,), tuple(map(float, a)),
            weight="tells")
    make.walls_take.append((e.wall, tuple(map(float, a)), tuple(map(
        float, b)), {case: kn / long for case, kn in loads}))


def _hold(make, s: StairPiece, e: Edge) -> None:
    """What is under or beside an edge."""
    line = LineString([e.a[:2], e.b[:2]])
    near = line.buffer(NEAR, cap_style="flat")
    if e.kind == "foot":
        # It may begin a little over the floor, or under it.
        st = min((st for st in make.storeys if st.flat and abs(
            st.z - s.z[0]) <= HIGH), key=lambda st: abs(st.z - s.z[0]),
            default=None)
        if st is None and s.z[0] > make.lowest + HIGH:
            return
        e.on, e.storey = tr("the floor it stands on"), ""
        if st is not None and st.z > make.lowest + .10:
            e.storey = st.key
        return
    height = s.z[1] if e.kind == "top" else float(e.a[2]) + s.waist / 2
    for st in make.storeys:
        if not st.flat:
            continue
        # A beam may be over or under its storey: its own height counts.
        high = {b.id for b in st.beams if abs(sum(b.z) / 2 - height) <= HIGH}
        beams = [b for b in make.bars.values() if b.kind == "beam"
                 and b.storey == st.key and b.piece in high
                 and LineString([b.a, b.b]).buffer(
                     b.width / 2).intersection(near).length > .3
                 and _along(line, LineString([b.a, b.b]))]
        if beams:
            e.on, e.storey = make.names.get(beams[0].piece, tr("a beam")), \
                st.key
            return
        if e.kind == "top" and abs(st.z - height) <= HIGH and any(
                p.storey == st.key and p.area.intersects(near)
                for p in make.panels):
            e.on, e.storey = tr("the slab"), st.key
            return
    for w in (*make.read.shells, *make.read.walls):
        low, high = w.z if isinstance(w.z, tuple) else (w.z, w.z + w.height)
        if low < height - .10 and high > height - HIGH and _along(
                line, LineString(w.path)) and LineString(
                    w.path).intersection(near).length > .5 * line.length:
            # Down the wall, to what it stands on or is tied to.
            st = min((x for x in make.storeys if x.flat and x.z <= height
                      + HIGH), key=lambda x: abs(x.z - low), default=None)
            e.on, e.wall = make.names.get(w.id, tr("a wall")), w.id
            e.storey = st.key if st is not None and abs(st.z - low) < .30 \
                and st.z > make.lowest + .10 else ""
            return


def _along(a, b) -> bool:
    p, q = (np.diff(np.array(x.coords)[[0, -1], :2], axis=0)[0]
            for x in (a, b))
    return abs(p[0] * q[1] - p[1] * q[0]) < .2 * np.hypot(*p) * np.hypot(*q)


def _onto(make, st, e: Edge) -> tuple:
    """An edge moved onto the axis of the beam that holds it."""
    a, b = e.a[:2], e.b[:2]
    line = LineString([a, b])
    beams = [LineString([x.a, x.b]) for x in make.bars.values()
             if x.kind == "beam" and x.storey == st.key]
    # Its underside comes to the floor some way after the first riser.
    reach = NEAR + (STEP if e.kind == "foot" else 0.0)
    beams = [x for x in beams if x.distance(line) < reach and _along(line, x)]
    if not beams:
        return tuple(map(float, a)), tuple(map(float, b))
    best = min(beams, key=lambda x: x.distance(line.centroid))
    way = np.diff(np.array(best.coords), axis=0)[0]
    way = way / np.hypot(*way)
    at = np.array(best.coords[0])
    return tuple(tuple(map(float, at + way * float((p - at) @ way)))
                 for p in (a, b))


def shares(s: StairPiece) -> list[tuple]:
    """What each held edge takes of the weight and of the use, kN: the least
    parts that balance it."""
    held = s.held
    at = np.array([(e.a + e.b)[:2] / 2 for e in held])
    rows = np.vstack([np.ones(len(held)), at.T])
    out = []
    for load in (s.dead, lambda p: s.q):
        whole = np.zeros(3)
        for p in s.plates:
            kn = load(p) * p.area
            c = Polygon(p.ring[:, :2]).centroid
            whole += kn * np.array((1.0, c.x, c.y))
        out.append(_balanced(rows, whole))
    return list(zip(*out))


def _balanced(rows, whole) -> np.ndarray:
    """Forces at the edges in balance with a load: with two edges what the
    line between them can do."""
    c = rows[1:].mean(1)
    rows, whole = rows.copy(), whole.copy()
    rows[1:] -= c[:, None]
    whole[1:] -= whole[0] * c
    if rows.shape[1] <= 2 or np.linalg.matrix_rank(rows[1:], tol=.05) < 2:
        way = rows[1:, -1] - rows[1:, 0]
        way = way / max(np.hypot(*way), 1e-9)
        rows = np.vstack([rows[0], way @ rows[1:]])
        whole = np.array((whole[0], way @ whole[1:]))
    got = np.linalg.lstsq(rows, whole, rcond=None)[0]
    got = np.maximum(got, 0.0)
    return got * whole[0] / max(got.sum(), 1e-9)


# ---- by itself -------------------------------------------------------------------------------------

@dataclass
class Stair:
    """A stair with its forces, a metre of it: along the way it is walked and
    across it."""

    piece: StairPiece
    name: str
    pieces: tuple
    concrete: object
    cover: float
    widest: float
    #: How far into its ends its bars go at the least, m.
    into: float = field(default=.20, kw_only=True)
    #: The greatest moments of the ultimate combination, kNm/m: ``{(face,
    #: way): m}``, and the shear.
    m: dict = field(default_factory=dict)
    shear: float = 0.0
    #: The steel they ask for with the pull of the folds, m² a metre.
    steel: dict = field(default_factory=dict)
    #: Of the frequent one, along, by face; and the sag of what stays.
    often: dict = field(default_factory=dict)
    sag: float = 0.0
    sag_use: float = 0.0
    span: float = 0.0
    why: str = ""
    piles: tuple = ()
    kind: str = "stair"
    #: What it has at each point of its plates, for its maps: ``{"plate",
    #: "at", "along", "across", "shear", "sag"}``.
    fields: dict = field(default_factory=dict)

    @property
    def h(self) -> float:
        return self.piece.waist

    @property
    def d(self) -> float:
        return self.h - self.cover - .005


def stairs_of(s, criteria) -> list[Stair]:
    out = []
    for p in s.read.stairs:
        g = Stair(p, p.name, (p.id,), p.concrete, criteria.cover(
            "slab", p.id), criteria.crack(criteria.exposure(
                "slab", p.id)),
            why=p.why)
        if not g.why:
            _analysed(g, criteria)
        out.append(g)
    return out


def _analysed(g: Stair, criteria) -> None:
    """The stair as it stands, on the edges that hold it: its foot stays, the
    others only do not go down. With its landing free the top stays square to
    the line between the two ends, which is what keeps it from turning over
    that line and no more (it is analysed turned to have that line along x);
    one about a centre is held at both against turning too."""
    from core.calc_engine import Calc
    from core.calc_walls import steel_for
    p = g.piece
    c, d = 1.0, 0.0
    if p.free and not p.clamped:
        foot, top = ((e.a + e.b)[:2] / 2 for e in (next(
            e for e in p.edges if e.kind == k) for k in ("foot", "top")))
        long = math.dist(foot, top)
        c, d = (top - foot) / long if long > .05 else (1.0, 0.0)
    turn = np.array(((c, d, 0), (-d, c, 0), (0, 0, 1.0)))
    nodes, supports, seen = [], [], {}
    for e in p.held:
        n = max(math.ceil(e.long / MESH), 1)
        for k in range(n + 1):
            at = tuple(round(float(v), 6) for v in turn @ (
                e.a + (e.b - e.a) * k / n))
            if at in seen:
                continue
            seen[at] = f"n{len(seen)}"
            nodes.append({"id": seen[at], "at": list(at)})
            stays = e.kind == "foot" or p.clamped
            supports.append({"node": seen[at], "fix": [
                stays, stays or p.free, True, *[p.clamped] * 3]})
    # Each as it is analysed, by its place among the plates.
    plates = {k: Plate(x.analysed, x.way, x.steps)
              for k, x in enumerate(p.plates) if len(x.analysed)}
    rows = [{"id": f"r{k}", "outline": [[round(float(v), 6) for v in turn @ q]
                                        for q in x.ring], "t": p.waist,
             "e": p.concrete.ecs, "nu": .2, "axis": [
                 *(float(v) for v in turn @ (*x.way, 0.0))]}
            for k, x in plates.items()]
    loads = {"dead": [{"type": "area", "slab": f"r{k}", "q": [
        0, 0, -p.dead(x) / x.climb]} for k, x in plates.items()],
        "use": [{"type": "area", "slab": f"r{k}", "q": [
            0, 0, -p.q / x.climb]} for k, x in plates.items()]}
    calc = Calc()
    try:
        got = calc.analyse({
            "mesh": MESH, "nodes": nodes, "supports": supports,
            "slabs": rows, "cases": [
                {"id": i, "loads": some} for i, some in loads.items()],
            "analyses": [{"id": "all", "sets": [
                {"id": i, "factors": {i: 1.0}} for i in loads]}]})
    finally:
        calc.close()
    sets = got["analyses"][0]["sets"]
    at = got["points"].reshape(-1, 3) @ turn
    of = sets[0]["slabs"]["point"]
    dead, use = (r["slabs"]["m"].reshape(-1, 8) for r in sets)
    margin = float(criteria["margin"]["slab"]) / criteria["target"]
    # A strip three times as wide as it is thick shares the peak of a corner.
    same = sets[0]["slabs"]["slab"][:, None] == sets[0]["slabs"]["slab"]
    near = same & (np.linalg.norm(at[of][:, None] - at[of][None], axis=2)
                   <= max(1.5 * g.h, MESH) + 1e-6)
    dead, use = (near @ v / near.sum(1)[:, None] for v in (dead, use))
    f = 1.4 * (dead + use) * margin
    psi = nbr6120.USES[p.use].sort
    from core.combinations import PSI
    _p0, p1, p2 = PSI[psi]
    # Not over what holds it: that is of the support.
    held = shapely.union_all([LineString([e.a[:2], e.b[:2]])
                              for e in p.held])
    off = shapely.distance(held, shapely.points(at[of, :2]))
    inner = off > .05
    for name, m, n in (("along", 0, 5), ("across", 1, 6)):
        for face, sign in (("low", 1), ("high", -1)):
            bent = np.maximum(sign * f[:, m] + np.abs(f[:, 2]), 0.0)
            pull = np.maximum(f[:, n] + np.abs(f[:, 7]), 0.0)
            g.m[face, name] = float(bent.max(initial=0.0))
            d = g.d - (.008 if name == "across" else 0.0)
            g.steel[face, name] = float(steel_for(
                g.concrete, g.h, d, pull, bent).max(initial=0.0))
            # What the concrete has to take when it bends and is pulled.
            _a, more, _x = cs.flexure(g.concrete, code.fyd("CA-50"), bent,
                                      1.0, d)
            if float(np.max(more, initial=0.0)) > 0:
                g.steel[face, name] = math.inf
            g.often[face, name] = float((sign * (
                dead + p1 * use)[:, m]).max(initial=0.0))
    q = np.hypot(f[:, 3], f[:, 4])
    g.shear = float(q[inner & (off > g.d)].max(initial=0.0))
    u = [-r["moved"].reshape(len(at), 6)[of, 2] for r in sets]
    g.sag = float((u[0] + p2 * u[1]).max())
    g.sag_use = float(u[1].max())
    g.fields = {
        "plate": np.array(list(plates))[sets[0]["slabs"]["slab"]], "at": at[of][:, :2],
        "along": f[:, 0], "across": f[:, 1], "shear": q,
        "sag": (u[0] + p2 * u[1]) * 1000}
    mids = [(e.a + e.b)[:2] / 2 for e in p.held]
    g.span = max((math.dist(a, b) for a in mids for b in mids), default=1.0)
    if p.curved:
        _c, r0, r1, angles, _z = p.curved
        g.span = abs(angles[-1] - angles[0]) * (r0 + r1) / 2
    elif p.clamped or p.free:             # as long as it is walked
        g.span = max(g.span, sum(x.area for x in p.plates) / p.width)


def turns_of(p: StairPiece) -> list[tuple]:
    """Its plates in lots that are not over one another, ``(from, to,
    plates)``, up the stair."""
    out: list = []
    for k, x in enumerate(p.plates):
        ring = Polygon(x.ring[:, :2])
        z = float(x.ring[:, 2].min()), float(x.ring[:, 2].max())
        last = out[-1] if out else None
        if last is None or any(ring.intersection(q).area > .05
                               for q in last[3]):
            out.append([*z, [k], [ring]])
            continue
        last[0], last[1] = min(last[0], z[0]), max(last[1], z[1])
        last[2].append(k)
        last[3].append(ring)
    return [(a, b, plates) for a, b, plates, _r in out]


# ---- the checks --------------------------------------------------------------------------------------

def _have(rods, use: str) -> float:
    return sum(code.area(r.d) / r.apart * code.YIELD[r.steel] / code.YIELD[
        "CA-50"] for r in rods if r.use == use and r.apart)


def least_of(g: Stair) -> dict:
    full = code.least_ratio(g.concrete) * g.h
    return {"along": full, "across": max(code.SECONDARY_LEAST, .5 * full)}


def _plain(g: Stair, face: str, way: str) -> bool:
    """Whether what pulls a face there is only of the numbers."""
    return g.steel[face, way] * code.fyd("CA-50") * .9 * g.d \
        <= 1e-3 * g.concrete.fctd * g.h ** 2


#: The names of the bars by what they are for.
USES = {("low", "along"): "along", ("low", "across"): "across",
        ("high", "along"): "top", ("high", "across"): "top_across"}


def verify(g: Stair, rods):
    from core.calc_footings import Verdict
    if g.why:
        return Verdict(g, [Check("Strength of the piece", "", UNVERIFIED,
                                 unit="", note=g.why)])
    rows, least = [], least_of(g)
    names = {"along": "Main bars of the stair", "across":
             "Bars across the stair", "top": "Top bars of the stair",
             "top_across": "Top bars across the stair"}
    for (face, way), use in USES.items():
        ask = g.steel[face, way]
        if face == "high" and _plain(g, face, way):
            continue
        have = _have(rods, use)
        want = max(ask, least[way] if face == "low" else 0.0)
        if use == "across":
            want = max(want, .2 * _have(rods, "along"))
        rows.append(compared(
            names[use], "17.2.2, 19.3.3.2", have, want, unit="cm²/m",
            slack=1e-6 + .001 * want, used=_used(want, have), note=tr(
                "{m} kNm on a metre", m=localized(f"{g.m[face, way]:.1f}"))))
    for r in rods:
        if r.use in ("along", "across") and r.apart:
            rows.append(compared(
                "Distance between the bars of the stair", "20.1", r.apart,
                code.slab_apart(g.h, r.d) if r.use == "along" else .33,
                False, slack=1e-3))
    takes = float(slab.shear_alone(g.concrete, g.d, _have(
        rods, "along") / g.d))
    rows.append(compared("Shear of the stair without stirrups", "19.4.1",
                         takes, g.shear, unit="kN/m", slack=1e-6,
                         used=g.shear / takes))
    soft = _softer(g, _have(rods, "along"))
    whole = g.sag * soft * (1 + cs.grows(1.0))
    limit = g.span / SEEN
    lift = min(max(whole - limit, 0.0), g.span / CAMBER)
    rows.append(compared(
        "Sag in time (l/250)", "Table 13.3", whole - lift, limit, False,
        "mm", slack=1e-6, used=max(whole - lift, 0) / limit, note=tr(
            "with a camber of {lift} mm", lift=localized(
                f"{lift * 1000:.0f}")) if lift > 5e-4 else ""))
    rows.append(compared(
        "Sag of the load of use (l/350)", "Table 13.3", g.sag_use * soft,
        g.span / FELT, False, "mm", slack=1e-6, used=g.sag_use * soft / (
            g.span / FELT)))
    main = next((r for r in rods if r.use == "along"), None)
    m = g.often["low", "along"]
    cracks = cs.cracking(g.concrete, g.h ** 3 / 12, g.h / 2, "rect",
                         for_sag=False)
    if main is not None and m > cracks:
        area = _have(rods, "along")
        x, second = cs.cracked(1.0, g.d, area, code.E_S / g.concrete.ecs)
        stress = code.E_S / g.concrete.ecs * m * (g.d - x) / second
        wide = cs.crack(main.d, main.steel, stress, area / min(
            g.h - g.d + 7.5 * main.d, g.h - x), g.concrete)
        rows.append(compared("Widest crack", "17.3.3.2", wide, g.widest,
                             False, "mm", slack=1e-6, used=wide / g.widest))
    return Verdict(g, rows)


def _softer(g: Stair, area: float) -> float:
    gross = g.h ** 3 / 12
    m = max(g.often.get(("low", "along"), 0.0), 1e-6)
    cracks = cs.cracking(g.concrete, gross, g.h / 2, "rect", for_sag=True)
    _x, second = cs.cracked(1.0, g.d, max(area, 1e-7), code.E_S
                            / g.concrete.ecs)
    return g.concrete.ecs * gross / cs.stiffness(g.concrete, m, cracks,
                                                 gross, second)


# ---- its bars -------------------------------------------------------------------------------------------

def design(g: Stair, criteria):
    from core.calc_footings import Design, Rods
    from core.calc_slab_bars import pick
    if g.why:
        return Design([], verify(g, []), [g.why])
    kinds, rules = criteria.bars("stair"), criteria["stair"]
    g.into = rules["into"]
    least, more, tried = least_of(g), 1.0, []
    for _try in range(4):
        rods, left, along, along_ = [], [], 0.0, 0.0
        for (face, way), use in USES.items():
            want = g.steel[face, way] * (more if use == "along" else 1.0)
            if face == "high" and _plain(g, face, way):
                continue
            if not math.isfinite(want):
                left.append(g.name)
                continue
            want = max(want, least[way] if face == "low" else 0.0)
            if rules["same"]:
                other = g.steel["high" if face == "low" else "low", way]
                want = max(want, least[way], other * (
                    more if use == "along" else 1.0) if math.isfinite(other)
                    and not _plain(g, "high", way) else 0.0)
            if use == "across":
                want = max(want, .2 * along)
            got = pick([b for b in kinds if b[1] >= (
                THIN if use == "along" else .005) - 1e-6], want * 1.002, g.h,
                None if use == "along" else .20)
            if not got:
                left.append(g.name)
                continue
            steel, d, apart = got[0]
            if rules["multiple"] and way == "across" and along_:
                # As many times that of the bars it crosses, or a part of it.
                apart = along_ * math.floor(apart / along_ + 1e-6) \
                    if apart >= along_ - 1e-6 else along_ / math.ceil(
                        along_ / apart - 1e-6)
            if way == "along":
                along_ = apart
            if use == "along":
                along = code.area(d) / apart * code.YIELD[steel] \
                    / code.YIELD["CA-50"]
            lines = _lines(g, use, steel, d, apart)
            rods.append(Rods(use, steel, d, lines, g.pieces[0], apart))
        out = Design(rods, verify(g, rods), left)
        tried.append(out)
        short = [c.used for c in out.verdict.fails if c.used and c.name in (
            "Widest crack", "Sag in time (l/250)",
            "Shear of the stair without stirrups")]
        if not short or left:
            break
        more *= min(max(short) * 1.05, 1.5)
    return min(tried, key=lambda d: (bool(d.left), len(d.verdict.fails)))


def _lines(g: Stair, use: str, steel: str, d: float, apart: float) -> list:
    """The bars of a use, point by point."""
    if g.piece.curved:
        return _curved_lines(g, use, d, apart, g.piece.curved)
    p, out = g.piece, []
    top = use.startswith("top")
    off = g.h / 2 - g.cover - d / 2 - (0.0 if use in ("along", "top")
                                       else .010)
    hold = max(code.basic_anchorage(g.concrete, steel, d, True), g.into)
    for first, last, *arc in p.arcs:
        lines = _curved_lines(g, use, d, apart, arc)
        if use in ("along", "top"):       # on past its two ends
            for j, line in enumerate(lines):
                at = [np.array(v) for v in line]
                for end, k in ((0, first), (-1, last - 1)):
                    plate = p.plates[k]
                    slope = _plane(plate.ring)
                    normal = np.array((-slope[0], -slope[1], 1.0))
                    normal /= np.linalg.norm(normal)
                    tip = at[end] - normal * (off if top else -off)
                    turn = arc[3][end]
                    way = np.array((-math.sin(turn), math.cos(turn)))
                    way = way * np.sign(way @ plate.way) * (1 if end else -1)
                    more = _past(p, k, tip, way, normal, off, top, hold, g)
                    at = [*at, *more] if end else [*more[::-1], *at]
                lines[j] = [tuple(float(round(v, 4)) for v in q) for q in at]
        out += lines
    curved = {k for first, last, *_a in p.arcs for k in range(first, last)}
    for k, x in enumerate(p.plates):
        if k in curved:
            continue
        way = x.way if use in ("along", "top") else np.array(
            (-x.way[1], x.way[0]))
        across = np.array((-way[1], way[0]))
        plan = Polygon(x.ring[:, :2])
        at = x.ring[:, :2] @ across
        lo, hi = at.min() + g.cover + .01, at.max() - g.cover - .01
        if hi <= lo:
            continue
        slope = _plane(x.ring)
        n = max(math.ceil((hi - lo) / apart - 1e-6), 1)
        normal = np.array((-slope[0], -slope[1], 1.0)) / math.hypot(
            1, *slope[:2])
        for v in np.linspace(lo, hi, n + 1):
            c = across * v
            cut = LineString([c - way * 1e3, c + way * 1e3]).intersection(
                plan)
            for seg in getattr(cut, "geoms", (cut,)):
                if seg.is_empty or seg.length < .10:
                    continue
                ends = np.array(seg.coords)[[0, -1]]
                if (ends[1] - ends[0]) @ way < 0:
                    ends = ends[::-1]
                a, b = (np.array((*q, slope[0] * q[0] + slope[1] * q[1]
                                  + slope[2])) for q in ends)
                shift = normal * (off if top else -off)
                if use in ("along", "top"):
                    before = _past(p, k, a, -way, normal, off, top, hold, g)
                    after = _past(p, k, b, way, normal, off, top, hold, g)
                    line = [*before[::-1], a + shift, b + shift, *after]
                else:
                    line = [a + way3(way, slope) * g.cover, b - way3(
                        way, slope) * g.cover]
                    line = [q + shift for q in line]
                out.append([tuple(float(round(v_, 4)) for v_ in q)
                            for q in line])
    return out


def way3(way, slope) -> np.ndarray:
    """A direction of plan on a plane, one metre long."""
    v = np.array((*way, slope[0] * way[0] + slope[1] * way[1]))
    return v / np.linalg.norm(v)


def _plane(ring) -> np.ndarray:
    """``z = a·x + b·y + c`` of a ring."""
    return np.linalg.lstsq(np.column_stack([ring[:, :2], np.ones(len(
        ring))]), ring[:, 2], rcond=None)[0]


def _past(p: StairPiece, k: int, end, way, normal, off: float, top: bool,
          hold: float, g: Stair) -> list:
    """What a bar does past an end of its plate: into the next one by its own
    face when the fold closes on it, by the other when it opens; over its
    support, bent into it."""
    here = Point(end[:2] + way * .02)
    slope = _plane(p.plates[k].ring)
    go = way3(way, slope)
    for j, o in enumerate(p.plates):
        if j == k or not Polygon(o.ring[:, :2]).buffer(.01).contains(here):
            continue
        s2 = _plane(o.ring)
        if abs(s2 @ (*end[:2], 1.0) - end[2]) > g.h:
            continue                      # of another turn of it, over there
        n2 = np.array((-s2[0], -s2[1], 1.0)) / math.hypot(1, *s2[:2])
        on = way3(way, s2)
        # Below, a fold that goes down from here opens the face; above, one
        # that goes up.
        opens = (on[2] < go[2] - .02) != top
        if o.steps and p.plates[k].steps and any(
                a[0] <= i < a[1] for a in p.arcs for i in (j, k)):
            opens = False                 # one goes on in the other
        side = (1 if top else -1) * (-1 if opens else 1)
        base = np.array((*end[:2], s2[0] * end[0] + s2[1] * end[1] + s2[2]))
        arc = next((a for a in p.arcs if a[0] <= j < a[1]), None)
        if opens:
            # Straight on till the other face, then along it.
            face = base + n2 * side * off
            start = end + normal * (off if top else -off)
            slip = float((face - start) @ n2) / float(go @ n2) if abs(
                float(go @ n2)) > 1e-3 else 0.0
            slip = min(max(slip, 0.0), 1.0)
            corner = start + go * slip
            if arc:
                on_it = _round_it(arc, end, j == arc[0], side * off, hold,
                                  float((corner - end)[:2] @ way))
                on_it[0][2] = corner[2]
                return on_it
            return [corner, corner + on * hold]
        if arc:
            return _round_it(arc, end, j == arc[0], side * off, hold)[1:]
        return [base + n2 * side * off + on * hold]
    out = end + normal * (off if top else -off)
    e = next((e for e in p.held if LineString([e.a[:2], e.b[:2]]).distance(
        Point(end[:2])) < .05), None)
    if e is None:                         # a free edge
        back = -go * g.cover
        return [out + back + normal * (-1 if top else 1) * (
            g.h - 2 * g.cover - .01)]
    if e.kind == "foot":
        # Bent level on the floor it stands on.
        return [out + np.array((*(way * .30), 0.0))]
    return [out + go * .10] if not top else [
        out + go * .10, out + go * .10 - normal * (g.h - 2 * g.cover - .01)]


def _round_it(arc, at, up: bool, off: float, hold: float,
              gone: float = 0.0) -> list:
    """A bar on into a flight that turns, along it: ``up`` it or down it from
    the end ``at``, ``gone`` past it, ``off`` from the middle of its slab."""
    _first, _last, c, _r0, _r1, angles, z = arc
    r = float(np.hypot(*(at[:2] - c)))
    whole = abs(angles[-1] - angles[0])
    first, part = (min(max(v, 0.0) / max(r * whole, 1e-9), 1.0)
                   for v in (gone, gone + hold))
    lift = off / math.cos(math.atan2(abs(z[-1] - z[0]), whole * r))
    out = []
    for t in np.linspace(first, part, 5):
        t = t if up else 1 - t
        a = angles[0] + (angles[-1] - angles[0]) * t
        out.append(np.array((c[0] + r * math.cos(a), c[1] + r * math.sin(a),
                             z[0] + (z[-1] - z[0]) * t + lift)))
    return out


def _curved_lines(g: Stair, use: str, d: float, apart: float, arc) -> list:
    """The bars of a flight about a centre: along it, and by its radii."""
    c, r0, r1, angles, z = arc
    top = use.startswith("top")
    off = (g.h / 2 - g.cover - d / 2 - (0 if use in ("along", "top")
                                        else .010)) * (1 if top else -1)
    out = []
    fine = np.linspace(angles[0], angles[-1], 2 * len(angles) - 1)
    high = np.interp(fine if angles[-1] > angles[0] else -fine,
                     angles if angles[-1] > angles[0] else -angles, z)
    if use in ("along", "top"):
        n = max(math.ceil((r1 - r0 - 2 * g.cover) / apart), 1)
        for r in np.linspace(r0 + g.cover, r1 - g.cover, n + 1):
            pitch = math.atan2(z[-1] - z[0], abs(angles[-1] - angles[0]) * r)
            out.append([(float(c[0] + r * math.cos(a)), float(
                c[1] + r * math.sin(a)), float(h + off / math.cos(pitch)))
                for a, h in zip(fine, high)])
        return out
    long = abs(angles[-1] - angles[0]) * r1
    n = max(math.ceil(long / apart), 1)
    for t in np.linspace(.01, .99, n + 1):
        a = angles[0] + (angles[-1] - angles[0]) * t
        h = float(np.interp(t, np.linspace(0, 1, len(z)), z))
        out.append([(float(c[0] + r * math.cos(a)), float(
            c[1] + r * math.sin(a)), h + off) for r in (
                r0 + g.cover, r1 - g.cover)])
    return out

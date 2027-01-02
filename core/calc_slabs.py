# SPDX-License-Identifier: GPL-3.0-or-later
"""The slabs of a storey held against the forces of the analysis (NBR 6118,
19 and 20): what each panel asks for, what its bars take in every direction,
its shear, its punching where a column holds it without beams, its sag, its
cracks and how it swings. :func:`floor_of` reads a storey once; the rest is of
numbers alone. A moment is positive with the bottom pulled; kN, m."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import cached_property, lru_cache

import numpy as np
import shapely
import shapely.ops
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from core import concrete_strength as cs
from core import nbr6118 as code
from core import nbr6120
from core import slab_strength as slab
from core.calc_beams import (CAMBER, FELT, LEAST_STEADY, SEEN, STEADY, WALLS,
                             WALLS_MOST, _used, steady_uses)
from core.calc_checks import (FAIL, PASS, UNVERIFIED, Check, Judged,
                              compared)
from core.calc_model import ribbed
from core.i18n import tr
from core.units import localized

#: The directions the moments are held against the bars in, degrees.
WAYS = np.arange(0, 180, 15)
#: How far past the axis of its support the steel of the bottom goes (20.1).
PAST = .04
#: The bars of an edge with no slab beyond go this part of the smaller span
#: from the face (19.3.3.2).
EDGE_REACH = .15
#: How far along the forces are taken from, by d: a slab has no stirrups
#: (17.4.2.2).
SHIFT = 1.5
#: Which side a moment about the other axis of a column leans on.
SIDE = 1.0
#: The most a load may shift a floor of joists: their webs, 65 cm apart at
#: the most, are of a slab (13.2.4.2 a).
AS_SLAB = .65


def least_by_edge(h: float) -> float:
    """γn of a slab that cantilevers (Table 13.2)."""
    return max(1.95 - .05 * h * 100, 1.0)


# ---- what a storey is ----------------------------------------------------------------------

@dataclass
class Holder:
    """What holds the slabs: a beam between two points, or a column."""

    kind: str
    name: str
    plan: Polygon
    a: tuple = ()
    b: tuple = ()
    #: How deep it is, for bars that turn down into it.
    height: float = 0.0


@dataclass
class Field:
    """A panel: a plate, or joists with their topping."""

    name: str
    panel: str
    piece: int
    #: To the axes of what holds it, and what is left between their faces.
    area: Polygon
    clear: object
    h: float
    concrete: object
    #: The cover of the bars below and of those on top.
    cover: tuple
    #: Which way its bars run, degrees; the others are square to them.
    turn: float
    #: The engine's system of a slab with ribs, and its loads kN/m².
    system: dict | None = None
    #: The points of the analysis: plan, whether each is between the faces,
    #: and those at d from them.
    at: np.ndarray = None
    inner: np.ndarray = None
    #: The same points, those at a free edge taken in to where bars may be.
    spot: np.ndarray = None
    #: ``mx, my, mxy`` and the shear by combination and point.
    m: np.ndarray = None
    q: np.ndarray = None
    #: The shear along x and along y.
    qs: np.ndarray = None
    names: list = field(default_factory=list)
    #: Of service: how far down each point is under what holds it about it, by
    #: combination, and the moments: ``{kind: (down, m, names)}``.
    service: dict = field(default_factory=dict)
    #: What it has before the walls, down and under the use alone.
    own_down: np.ndarray = None
    use_down: np.ndarray = None
    #: The smaller span and the larger one, between axes.
    spans: tuple = (0.0, 0.0)
    #: Whether it hangs from one side, and by how much what it takes grows.
    hangs: bool = False
    more: float = 1.0
    #: Permanent load, kN/m², for the bars under a cantilever.
    lasting: float = 0.0
    #: How much of its whole stiffness it keeps for its sag, as the user has
    #: it (0 to 1); 0: what its bars and its cracks leave.
    stiff: float = 0.0
    steady: tuple = ()
    #: What it is used for: keys of :data:`core.nbr6120.USES`.
    uses: tuple = ()
    #: Its joists, each with its forces; empty for a plate.
    joists: list = field(default_factory=list)
    #: The axes of its ribs in plan, as the engine has them.
    ribs: np.ndarray | None = None
    #: How much it climbs along x and y, and where it is at its height.
    slope: tuple = (0.0, 0.0, 0.0, 0.0)
    #: All of its load at the ultimate limit, kN/m²; and whether a wall runs
    #: along its joists.
    load: float = 0.0
    walled: bool = False
    why: str = ""
    #: Of a slab on a steel deck, what its maker gives of it
    #: (:class:`core.composite_strength.Deck`).
    deck: object = None

    @cached_property
    def shifted(self) -> tuple:
        """What pulls the bottom and the top at each point in each of
        :data:`WAYS`, the greatest of them within the shift of the forces,
        and the combination it is of."""
        ways = across(self.m)
        out = []
        far = SHIFT * .9 * self.h
        tree = shapely.STRtree(shapely.points(self.at))
        _k, near_ = tree.query_nearest(tree.geometries, exclusive=True,
                                       return_distance=True)
        i, j = tree.query(tree.geometries, predicate="dwithin", distance=far
                          + 1.5 * float(near_.max(initial=.25)))
        go = self.at[j] - self.at[i]
        apart = np.hypot(*go.T)
        beside = np.full(len(self.at), 9.0)
        np.minimum.at(beside, i[apart > 1e-6], apart[apart > 1e-6])
        reach = beside[i]
        for top in (False, True):
            ask = np.maximum(-ways if top else ways, 0.0)
            by, most = ask.argmax(1), ask.max(1)
            held = np.where(self.inner, most, 0.0)
            wide = held.copy()
            for k, turn in enumerate(np.radians(WAYS)):
                u = np.abs(go @ (math.cos(turn), math.sin(turn)))
                v = np.abs(go @ (-math.sin(turn), math.cos(turn)))
                on = (v <= .5 * reach) & (u <= far + reach) & (apart > 1e-6) \
                    & self.inner[i] & self.inner[j]
                a, b = held[k, i[on]], held[k, j[on]]
                np.maximum.at(wide[k], i[on], a + (b - a) * np.minimum(
                    far / np.maximum(u[on], 1e-9), 1.0))
            out.append((wide, by))
        return tuple(out)

    def rise(self, x: float, y: float) -> float:
        a, b, u, v = self.slope
        return a * (x - u) + b * (y - v)

    @property
    def two_way(self) -> bool:
        return self.spans[1] <= 2 * self.spans[0] + 1e-6 and not self.hangs


@dataclass
class Joist:
    """A strip of joists as the analysis has it."""

    a: tuple
    b: tuple
    wide: float
    x: np.ndarray
    #: The most and the least moment, and the shear, by combination.
    m: np.ndarray
    v: np.ndarray
    #: How far down it is under its own ends, by kind: ``(down, names)``.
    downs: dict
    m_rare: np.ndarray
    rooted: int | None = None
    #: Of a floor with ribs both ways: its own form, and where along it the
    #: slab is solid.
    rib: dict | None = None
    solid: np.ndarray | None = None
    #: The moments in a fire, as those of steel are (NBR 14323:2013, 6.3).
    m_fire: np.ndarray | None = None


@dataclass
class Side:
    """A stretch of what holds two panels, or of the edge of one."""

    a: tuple
    b: tuple
    #: How far its faces are from its axis.
    half: float
    #: The names of the panels to its left and to its right ("" for none).
    left: str
    right: str
    beam: str

    @property
    def long(self) -> float:
        return math.dist(self.a, self.b)

    @property
    def way(self) -> np.ndarray:
        return (np.array(self.b) - self.a) / self.long


@dataclass
class Post:
    """A column that holds a plate without beams."""

    name: str
    piece: int
    plan: Polygon
    panel: str
    #: Down on the slab from it, by combination, and the moments it passes.
    f: np.ndarray
    m: np.ndarray
    names: list
    #: The permanent and the use alone, at 1.2 for the steel that keeps the
    #: floor from falling (19.5.4).
    keep: float
    #: Whether it begins on the slab, which carries it.
    born: bool = False


@dataclass
class Floor:
    storey: str
    name: str
    fields: list
    holders: list
    sides: list
    posts: list
    pieces: tuple
    #: The outline of all the slabs, and the holes.
    whole: object
    holes: list
    how: dict
    exposure: int
    #: The bottom and the top of the concrete of each piece.
    z: dict = field(default_factory=dict)
    margin: float = 1.0
    #: The steel each beam asks for across it, by its name: it holds the slab
    #: that is its flange to its web (18.3.7), m² a metre.
    asks: dict = field(default_factory=dict)
    #: The middle of the box of each piece: where the model has the regions of
    #: its bars from.
    origins: dict = field(default_factory=dict)
    #: What the criteria say of its bars, over the code.
    rules: dict = field(default_factory=dict)

    def field(self, name: str) -> Field:
        return next(f for f in self.fields if f.name == name)


# ---- reading it ------------------------------------------------------------------------------

def near(at: np.ndarray, values: np.ndarray, where, k: int = 4) -> np.ndarray:
    """What the points ``at`` say (their last axis) at other places."""
    idx, weight = nearest(at, where, k)
    return (values[..., idx] * weight).sum(-1)


def nearest(at: np.ndarray, where, k: int = 4) -> tuple:
    """Which of the points ``at`` other places are read from, and how much of
    each: found once for all that is read there, and for the storeys that are
    the same."""
    where = np.atleast_2d(np.asarray(where, float))
    at = np.asarray(at, float)
    return _nearest(at.tobytes(), where.tobytes(), k)


@lru_cache(maxsize=8192)
def _nearest(at: bytes, where: bytes, k: int) -> tuple:
    at, where = (np.frombuffer(b).reshape(-1, 2) for b in (at, where))
    k = min(k, len(at))
    far = np.hypot(*(where[:, None] - at[None]).transpose(2, 0, 1))
    idx = np.argpartition(far, k - 1, 1)[:, :k]
    weight = 1 / np.maximum(np.take_along_axis(far, idx, 1), 1e-6) ** 2
    return idx, weight / weight.sum(1, keepdims=True)


def _holders(s, st, near_) -> list[Holder]:
    names = s.names()
    out, seen = [], set()
    for b in s.bars.values():
        if b.kind == "beam" and b.storey == st.key:
            line = LineString([b.a, b.b])
            if line.length < 1e-6 or not line.intersects(near_):
                continue
            size = b.section.size
            wide = size[0] if size else .10
            out.append(Holder("beam", names.get(b.piece, ""), line.buffer(
                wide / 2, cap_style="flat"), tuple(b.a), tuple(b.b),
                size[1] if size else 0.0))
        elif b.kind == "column" and b.storey == st.key and \
                b.piece not in seen:
            seen.add(b.piece)
            out.append(Holder("column", names.get(b.piece, ""), _plan(s, b)))
    return out


def _plan(s, b) -> Polygon:
    return next(c for c in s.read.columns if c.id == b.piece).outline()


def _turn(area: Polygon) -> float:
    """The way of the longest side of a panel, within a quarter turn."""
    at = np.array(area.simplify(.02).exterior.coords)
    way = np.diff(at, axis=0)
    a = way[np.hypot(*way.T).argmax()]
    return round(math.degrees(math.atan2(a[1], a[0])) % 90, 3) % 90


def _spans(area: Polygon, turn: float) -> tuple:
    """How wide a panel is along its two ways: its area over the other one,
    so that a cut corner does not count whole."""
    a = math.radians(turn)
    at = np.array(area.exterior.coords) @ np.array(
        [[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    u, v = np.ptp(at, axis=0)
    full = area.area / (u * v)
    u, v = (u * full, v) if u < v else (u, v * full)
    return min(u, v), max(u, v)


def _hangs(area: Polygon, holders) -> bool:
    """Whether what holds a panel is all to one side of it."""
    held = [h.plan.intersection(area.buffer(.02)) for h in holders]
    held = unary_union([g for g in held if not g.is_empty and g.area > 1e-5])
    return held.is_empty or not held.convex_hull.buffer(.02).contains(
        area.centroid)


def floor_of(s, a, st, members, criteria) -> Floor | None:
    """The slabs of a storey with their forces; None when it has none."""
    panels = [p for p in s.panels if p.storey == st.key]
    if not panels:
        return None
    whole = unary_union([p.area.buffer(1e-6) for p in panels])
    holders = _holders(s, st, whole.buffer(.05))
    beams = [h for h in holders if h.kind == "beam"]
    # With no slit where a beam goes on a little off its axis.
    grip = unary_union([h.plan for h in holders]).buffer(
        .02, join_style="mitre").buffer(-.02, join_style="mitre") \
        if holders else Polygon()
    found = {kind: a.combos(kind) for kind in (
        "ultimate", "rare", "frequent", "quasi", "fire")}
    margin = float(criteria["margin"]["slab"]) / criteria["target"]
    how = criteria["design"]
    rows_of = {r["id"]: k for k, r in enumerate(s.model["slabs"])}
    use_only = np.array([1.0 if i.startswith("use") else 0.0
                         for i in a.order])
    own_only = np.array([1.0 if i in ("own",) else 0.0 for i in a.order])
    fields, z, origins = [], {}, {}
    for p in panels:
        x0, y0, x1, y1 = p.slab.outline.bounds
        origins[p.piece] = (x0 + x1) / 2, (y0 + y1) / 2
        m = members.all.get(p.piece)
        if m is None:
            continue
        z[p.piece] = m.z
        group = m.group
        low = criteria.cover(group, m.id)
        high = criteria.over_cover(group, m.id)
        if criteria["screed"] and m.covered:
            high = min(high, code.UNDER_SCREED)
        own = (s.held.get("slabs") or {}).get(str(p.piece)) or {}
        turn = p.angle % 180 if p.angle is not None else own["turn"] % 180 \
            if p.slab.system is None and own.get("turn") is not None \
            else _turn(p.area)
        f = Field(p.name, p.id, p.piece, p.area, p.area.difference(grip),
                  p.slab.thickness, criteria.concrete(group, m.id),
                  (low, high), turn, p.slab.system,
                  spans=_spans(p.area, turn), steady=steady_uses(
                      s.uses.get(p.id, ())))
        f.stiff = own.get("stiff") or 0.0
        f.uses = tuple(sorted(s.uses.get(p.id, ())))
        f.load = 1.4 * margin * (p.slab.weight + p.slab.laid + max(
            (nbr6120.USES[u].q for u in f.uses), default=0.0))
        f.walled = p.walled
        f.hangs = _hangs(p.area, holders)
        if f.hangs:
            f.spans = (_reach(p.area, holders), f.spans[1])
            f.more = least_by_edge(f.h) if f.h < .19 else 1.0
        f.lasting = p.slab.weight + p.slab.laid
        f.slope = (*p.slab.slope, *p.slab.outline.exterior.coords[0][:2])
        if p.angle is not None:
            f.joists = _joists(a, p, found, margin, own_only, use_only)
        elif p.id in rows_of:
            _forces(a, rows_of[p.id], f, found, margin, use_only, own_only,
                    holders, whole)
        fields.append(f)
    if not fields:
        return None
    exposure = max(criteria.exposure(members.all[f.piece].group, f.piece)
                   for f in fields)
    floor = Floor(
        st.key, st.name, fields, holders, [], [], tuple(dict.fromkeys(
            f.piece for f in fields)), whole.buffer(-1e-6), [
                Polygon(h) for g in shapely.get_parts(whole)
                for h in g.interiors if Polygon(h).area > 1e-3] + list({
                    id(h): h for p in panels for h in p.slab.small}.values()),
        how,
        exposure, z, margin, origins=origins, rules=criteria["slab"])
    floor.sides = _sides(floor, beams)
    floor.posts = _posts(s, a, st, floor, holders, found["ultimate"], margin)
    for f in fields:                      # from column to column
        mine = [p.plan.centroid for p in floor.posts if p.panel == f.name
                and not p.born]
        near_ = [min(p.distance(q) for q in mine if q is not p)
                 for p in mine] if len(mine) > 1 else []
        if near_:
            f.spans = min(near_), max(near_)
        if f.system and not f.joists and f.m is not None and \
                f.system.get("both"):
            waffled(f, floor)
    return floor


def _reach(area: Polygon, holders) -> float:
    """How far a panel goes from what holds it."""
    held = unary_union([h.plan for h in holders])
    at = np.array(area.exterior.coords)
    return max(held.distance(Point(p)) for p in at)


def _taken_in(f: Field, whole) -> np.ndarray:
    """The points of a panel, those by a free edge moved in past the
    cover."""
    room = whole.buffer(-max(f.cover) - .03)
    out = f.at.copy()
    points = shapely.points(f.at)
    for k in np.flatnonzero(~shapely.contains(room, points)):
        if f.inner[k] and not room.is_empty:
            out[k] = shapely.ops.nearest_points(room, points[k])[0].coords[0]
    return out


def _forces(a, k, f: Field, found, margin, use_only, own_only,
            holders, whole) -> None:
    """The forces of a plate at its points."""
    here = np.flatnonzero(a.of[:, 0] == k)
    on = a.of[here, 1]
    f.at = a.points[on, :2].astype(float)
    names, rows = found["ultimate"]
    f.names = [c.id for c in names]
    got = a.m[:, here][:, :, :5].astype(float)
    f.m = np.tensordot(rows, got[:, :, :3], 1).transpose(2, 0, 1) * margin \
        * f.more
    q = np.tensordot(rows, got[:, :, 3:5], 1)
    f.qs = q.transpose(2, 0, 1) * margin * f.more
    f.q = np.hypot(*f.qs)
    f.inner = shapely.contains_xy(f.clear.buffer(1e-3), *f.at.T)
    if not f.inner.any():
        f.inner[:] = True
    f.spot = _taken_in(f, whole)
    held = np.zeros(len(on), bool)
    if holders:
        held = shapely.contains_xy(unary_union(
            [h.plan for h in holders]).buffer(.02), *f.at.T)
    down = a.down[:, on].astype(float)
    # From the surface through what holds it: how far that goes down is of
    # the beams and the columns, which are held against it by themselves.
    share = _borne_by(f, held) if held.any() else np.zeros((len(on), 0))

    def under(rows):
        u = rows @ down
        return u[:, held] @ share.T - u
    for kind in ("rare", "frequent", "quasi"):
        cs_, rows = found[kind]
        f.service[kind] = under(rows), np.tensordot(
            rows, got[:, :, :3], 1).transpose(2, 0, 1), [c.id for c in cs_]
    f.use_down = under(use_only[None])[0]
    f.own_down = under(own_only[None])[0]


def _borne_by(f: Field, held) -> np.ndarray:
    """How much each point of what holds a plate counts for where the plate
    would be without bending, by point: the two it lies between the way they
    are nearer one another; about a column, all by how near they are."""
    off = f.at[None, held] - f.at[:, None]
    far = np.hypot(*off.transpose(2, 0, 1))
    out = 1 / np.maximum(far, 1e-4) ** 2
    out /= out.sum(1, keepdims=True)
    apart = np.where(far.min(1) < 1e-3, 0.0, np.inf)
    a = math.radians(f.turn)
    ways = np.array([(math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))])
    for way in ways:
        u = off @ way
        v = np.abs(off @ np.array((-way[1], way[0])))
        near = v <= .15 + .25 * np.abs(u)
        ends = []
        for sign in (1, -1):
            cost = np.where(near & (sign * u > 1e-6), sign * u + 6 * v,
                            np.inf)
            k = cost.argmin(1)
            ends.append((k, cost[np.arange(len(k)), k]))
        (k, one), (n, other) = ends
        wide = one + other
        row = np.flatnonzero(wide < apart - 1e-6)
        apart[row] = wide[row]
        p, q = u[row, k[row]], -u[row, n[row]]
        out[row] = 0.0
        out[row, k[row]] = q / (p + q)
        out[row, n[row]] += p / (p + q)
    return out


def _joists(a, p, found, margin, own_only, use_only) -> list[Joist]:
    out = []
    for bar, _band in p.ribs:
        x, f = a.bar(bar.id)
        f = f.astype(float)
        rows = found["ultimate"][1]
        end = p.rooted.get(bar.id)
        long = float(x[-1])

        def sag(rows):
            u = rows @ f[:, :, 8]
            if end is None:
                t = x / long
                return u[:, :1] * (1 - t) + u[:, -1:] * t - u
            return u[:, -end][:, None] - u
        downs = {k: (sag(found[k][1]), [c.id for c in found[k][0]])
                 for k in ("rare", "frequent", "quasi")}
        downs["use"] = sag(use_only[None]), []
        downs["own"] = sag(own_only[None]), []
        out.append(Joist(
            tuple(bar.a), tuple(bar.b), bar.section.size[0], x.astype(float),
            rows @ f[:, :, 4] * margin, rows @ f[:, :, 2] * margin, downs,
            found["rare"][1] @ f[:, :, 4], end))
        out[-1].m_fire = found["fire"][1][[
            k for k, c in enumerate(found["fire"][0]) if not c.main]] @ f[
                :, :, 4] * margin
    return out


#: Where a strip is looked at across it, as parts of its width.
STRIP = (-.4, -.2, 0.0, .2, .4)


def waffled(f: Field, floor: Floor) -> None:
    """The ribs both ways of a panel worked out as a plate, each a beam with
    what a strip as wide as it is far from the next has (14.7.7); solid round
    the columns and along what holds it."""
    s = f.system
    solid = [p.buffer(s.get("solid_column") or 0.0, join_style="mitre")
             for p in (*(p.plan for p in floor.posts if p.panel == f.name),
                       *(h.plan for h in floor.holders if h.kind == "column"
                         and h.plan.intersects(f.area)))]
    edge = s.get("solid_edge") or 0.0
    solid += [h.plan.buffer(edge + 1e-3) for h in floor.holders
              if h.plan.intersects(f.area)]
    full = unary_union(solid)
    held = unary_union([h.plan for h in floor.holders]).buffer(-1e-3)
    for k, way in enumerate(_both(f.turn)):
        pitch = s.get("cross_spacing" if k else "spacing") or s["spacing"]
        rib = {**rib_of(f), "pitch": pitch, "web": min(s.get(
            "cross_rib" if k else "rib") or s["rib"], pitch)}
        turn = math.radians(f.turn + 90 * k)
        for p, q in evenly(f, turn, pitch):
            long = math.dist(p, q)
            x = np.linspace(0, long, max(int(long / .20), 4) + 1)
            at = p + np.outer(x / long, q - p)
            c, d = way

            lines = [at + u * pitch * np.array((-d, c)) for u in STRIP]
            lines = [(nearest(f.at, p_), ~shapely.contains_xy(held, *p_.T))
                     for p_ in lines]
            axis = nearest(f.at, at)

            def on_axis(values):
                return (values[..., axis[0]] * axis[1]).sum(-1)

            def mean(values):
                """Over the strip that is of the rib, without what of it is of
                a beam beside it."""
                return sum((values[..., idx] * weight).sum(-1) * out_
                           for (idx, weight), out_ in lines) / len(STRIP)

            def bent(m):
                """Along the rib, the twist added both ways."""
                got = mean(m)
                along = got[0] * c * c + got[1] * d * d + 2 * got[2] * c * d
                twist = np.abs((got[1] - got[0]) * c * d + got[2] * (
                    c * c - d * d))
                return np.concatenate([along + twist, along - twist])
            # Over what holds it the rib is of that.
            free = ~shapely.contains_xy(held, *at.T)
            downs = {kind: (on_axis(down), names) for kind, (
                down, _m, names) in f.service.items()}
            downs["use"] = on_axis(f.use_down)[None], []
            downs["own"] = on_axis(f.own_down)[None], []
            f.joists.append(Joist(
                tuple(p), tuple(q), 1.0, x, bent(f.m) * free, mean(
                    f.qs[0] * c + f.qs[1] * d) * free, downs, bent(
                        f.service["rare"][1]), rib=rib,
                solid=shapely.contains_xy(full, *at.T)))


def evenly(f: Field, turn: float, pitch: float) -> np.ndarray:
    """Lines across a panel, ``pitch`` one from the other as near as fits:
    where its ribs are when the engine does not say."""
    way = np.array((math.cos(turn), math.sin(turn)))
    beside = np.array((-way[1], way[0]))
    at = np.array(f.area.exterior.coords) @ beside
    n = max(int((at.max() - at.min()) / pitch + 1e-6), 1)
    out = []
    for k in range(n):
        p = beside * (at.min() + (k + .5) * (at.max() - at.min()) / n)
        cut = LineString([p - way * 1e3, p + way * 1e3]).intersection(f.area)
        out += [np.array(g.coords)[[0, -1]] for g in shapely.get_parts(cut)
                if g.length > .15]
    return np.array(out).reshape(-1, 2, 2)


def _sides(floor: Floor, beams) -> list[Side]:
    """The stretches of the beams, by which panels are at each side."""
    out: list[Side] = []
    for h in beams:
        a, b = np.array(h.a), np.array(h.b)
        long = float(np.hypot(*(b - a)))
        way = (b - a) / long
        across = np.array((-way[1], way[0]))
        half = float(np.ptp(np.array(h.plan.exterior.coords) @ across)) / 2
        # Where the panels beside it change.
        cuts = {0.0, long}
        for f in floor.fields:
            for p in np.array(f.area.exterior.coords):
                u = float((p - a) @ way)
                if abs(float((p - a) @ across)) < half + .10 and \
                        .05 < u < long - .05:
                    cuts.add(round(u, 3))
        cuts = sorted(cuts)
        for u, v in zip(cuts, cuts[1:]):
            if v - u < .05:
                continue
            mid = a + way * (u + v) / 2
            both = []
            for side in (1, -1):
                p = Point(mid + across * side * (half + .05))
                both.append(next((f.name for f in floor.fields
                                  if f.area.contains(p)), ""))
            if both == ["", ""]:
                continue
            p, q = tuple(a + way * u), tuple(a + way * v)
            last = out[-1] if out else None
            if last and (last.left, last.right) == tuple(both) and \
                    math.dist(last.b, p) < .06 and abs(
                        abs(float(last.way @ way)) - 1) < 1e-3 and \
                    abs(last.half - half) < 1e-3:
                last.b = q
            else:
                out.append(Side(p, q, half, both[0], both[1], h.name))
    return out


def _posts(s, a, st, floor, holders, found, margin) -> list[Post]:
    """The columns that no beam reaches, with what the plate puts on them;
    and those that begin on it, with what they put on the plate."""
    beams = unary_union([h.plan for h in holders if h.kind == "beam"]) \
        if any(h.kind == "beam" for h in holders) else Polygon()
    out = []
    kept = [f for f in floor.fields if not f.joists]
    names, rows = found
    weighs = {c.id for c in s.cases if c.nature in ("dead", "use")}
    last = np.array([1.2 if i in weighs else 0.0 for i in a.order])
    columns = [b for b in s.bars.values() if b.kind == "column"]
    over = {b.i: b for b in columns}
    under = {b.j for b in columns} | {r["node"] for r in s.model["supports"]}
    for b in columns:
        born = b.i not in under and abs(s.nodes[b.i][2] - st.z) < .10
        if b.storey != st.key and not born:
            continue
        plan = _plan(s, b)
        if beams.intersection(plan).area > 1e-4:
            continue
        f = next((f for f in kept if f.area.intersection(plan).area
                  > .2 * plan.area), None)
        if f is None:
            continue
        got = _passed(s, a, b, over, born)
        out.append(Post(
            s.names().get(b.piece, ""), b.piece, plan, f.name,
            rows @ got[:, 0] * margin * f.more, np.stack(
                [rows @ got[:, k] for k in (1, 2)], 1) * margin * f.more,
            [c.id for c in names], float(last @ got[:, 0]), born))
    return out


def _passed(s, a, b, over, born: bool = False) -> np.ndarray:
    """What the floor puts on the column ``b`` under it, or takes from it when
    it begins there, by case: the force down and the moments that push the
    greater x and the greater y."""
    def end(bar, k):
        f = a.bar(bar.id)[1][:, k].astype(float)
        turn = next(c.turn for c in s.read.columns if c.id == bar.piece)
        z = np.array((-math.sin(turn), math.cos(turn)))
        y = np.array((z[1], -z[0]))
        # A column with the face away from ``z`` pulled leans on ``z``.
        push = f[:, 4, None] * z + SIDE * f[:, 5, None] * y
        return np.c_[-f[:, 0], push]
    if born:
        return end(b, 0)
    under = end(b, -1)
    top = over.get(b.j)
    return under - (end(top, 0) if top is not None else 0 * under)


# ---- bars ----------------------------------------------------------------------------------------

#: Points by bars looked at together.
BLOCK = 400_000


@dataclass
class Mat:
    """Equal straight bars in a part of a floor: each from ``p`` to ``q``."""

    top: bool
    d: float
    steel: str
    apart: float
    #: The two ends of each bar, in plan.
    lines: np.ndarray
    #: The height of the bars.
    z: float
    #: The leg at their ends, m.
    legs: tuple = (0.0, 0.0)
    host: int = 0

    @cached_property
    def way(self) -> np.ndarray:
        go = self.lines[:, 1] - self.lines[:, 0]
        k = int(np.hypot(*go.T).argmax())
        return go[k] / np.hypot(*go[k])

    @cached_property
    def _laid(self) -> tuple:
        """Each bar: where it begins, its way, its length, and which others
        are pieces of one with it, one after the other: ``[bars]``, those
        that come first in each, then the second ones…"""
        long = np.hypot(*(self.lines[:, 1] - self.lines[:, 0]).T)
        here = long >= 1e-6
        p, go, long = self.lines[here, 0], (
            self.lines[here, 1] - self.lines[here, 0]), long[here]
        across = np.array((-self.way[1], self.way[0]))
        _at, whose = np.unique(np.round(p @ across, 3), return_inverse=True)
        turn = np.zeros(len(p), int)
        seen: dict = {}
        for k, g in enumerate(whose):
            turn[k] = seen[g] = seen.get(g, -1) + 1
        return p, go / long[:, None], long, whose, [
            np.flatnonzero(turn == k) for k in range(turn.max(initial=-1)
                                                     + 1)]

    @cached_property
    def rows(self) -> tuple:
        """Where the bars are across them, and how far apart."""
        off = np.unique(np.round(self.lines[:, 0] @ np.array((
            -self.way[1], self.way[0])), 3))
        return off, float(np.median(np.diff(off))) if len(off) > 1 else 0.0

    @property
    def area(self) -> float:
        """m² a metre."""
        return code.area(self.d) / self.apart

    def gain(self, hold: float) -> list[float]:
        """What the bends at its ends are worth as length: three tenths of
        what holds it whole; one that goes on back, all of it."""
        return [0.0 if v <= 0 else hold if v >= .7 * hold else .3 * hold
                for v in self.legs]

    def over(self, at: np.ndarray, hold: float) -> np.ndarray:
        """How much of its strength the mat has at each point, 0 to 1:
        ``hold`` is the length that holds a bar whole."""
        p, way, long, whose, turns = self._laid
        if not len(p) or not len(at):
            return np.zeros(len(at))
        if len(at) * len(p) > BLOCK:
            step = max(BLOCK // len(p), 1)
            return np.concatenate([self.over(at[k:k + step], hold)
                                   for k in range(0, len(at), step)])
        gain = self.gain(hold)
        u = at @ way.T - (p * way).sum(1)
        out = np.stack((-way[:, 1], way[:, 0]), 1)
        # No gap between bars whose spacing was rounded; past the last one,
        # as far as a space from it, it is spread over more.
        v = np.maximum(np.abs(at @ out.T - (p * out).sum(1)) - 1e-4, 1e-9)
        on = (v <= self.apart) & (u >= 0) & (u <= long)
        thin = np.minimum(self.apart / 2 / v, 1.0)
        part = np.minimum(np.minimum(u + gain[0], long - u + gain[1])
                          / max(hold, 1e-6), 1.0) * thin
        if len(turns) == 1:
            return np.where(on, np.minimum(part, thin), 0.0).max(1)
        # Where two pieces of one bar are lapped each does its part.
        rows = np.zeros((len(at), int(whose.max()) + 1))
        for some in turns:
            g = whose[some]
            rows[:, g] = np.where(on[:, some], np.minimum(
                rows[:, g] + part[:, some], thin[:, some]), rows[:, g])
        return rows.max(1)


def hold_of(f: Field, mat: Mat) -> float:
    """lb of a bar of a slab (9.3.1, 9.4.2.4)."""
    good = not mat.top or top_bond(f.h)
    return code.basic_anchorage(f.concrete, mat.steel, mat.d, good)


def depth(mat: Mat, z: tuple) -> float:
    """d of the bars of a mat."""
    return (mat.z - z[0]) if mat.top else (z[1] - mat.z)


def moment_of(f: Field, area, d, steel: str):
    """What a metre of plate with that steel takes."""
    fy = code.fyd(steel)
    stress = cs.STRESS * f.concrete.eta * f.concrete.fcd
    y = np.minimum(area * fy / stress, d * cs.BLOCK * cs.DEEPEST)
    return stress * y * (d - y / 2)


def steel_for(f: Field, m, d, steel: str = "CA-50", width=1.0):
    """The steel a moment asks for, by ``width`` of plate."""
    return cs.flexure(f.concrete, code.fyd(steel), m, width, d)


def taken(f: Field, mats, at: np.ndarray, z: tuple, top: bool) -> np.ndarray:
    """The moment the bars take at each point in each of :data:`WAYS`, by
    the yield of each mat across it."""
    out = np.zeros((len(WAYS), len(at)))
    for mat in mats:
        if mat.top != top:
            continue
        part = mat.over(at, hold_of(f, mat))
        if not part.any():
            continue
        turn = math.degrees(math.atan2(*mat.way[::-1]))
        m = moment_of(f, mat.area, depth(mat, z), mat.steel) * part
        out += np.cos(np.radians(WAYS - turn))[:, None] ** 2 * m
    return out


def across(m, ways=WAYS) -> np.ndarray:
    """The moment that bends each direction: ``ways`` by combination by
    point."""
    a = np.radians(ways)[:, None, None]
    c, s = np.cos(a), np.sin(a)
    return m[0] * c * c + m[1] * s * s + 2 * m[2] * c * s


def crossing(floor: Floor, mats, side: Side) -> float:
    """The steel that goes across a stretch of beam at its two faces, m² of
    CA-50 a metre: the least of them, but for what is by its ends."""
    long = side.long
    u = np.linspace(min(.30, long / 4), long - min(.30, long / 4), max(
        int(long / .25), 3))
    out_ = np.array((-side.way[1], side.way[0]))
    worst = []
    for name, sign in ((side.left, 1), (side.right, -1)):
        if not name:
            continue
        f = floor.field(name)
        at = np.array(side.a) + u[:, None] * side.way + out_ * sign * (
            side.half + .01)
        got = np.zeros(len(at))
        for m in mats:
            if abs(float(m.way @ out_)) > .9:
                got += m.over(at, hold_of(f, m)) * m.area * code.YIELD[
                    m.steel] / code.YIELD["CA-50"]
        inside = shapely.contains_xy(f.area.buffer(1e-3), *at.T)
        if inside.any():
            worst.append(float(got[inside].min()))
    return min(worst, default=0.0)


# ---- the checks ------------------------------------------------------------------------------------

@dataclass
class Verdict(Judged):
    floor: Floor
    #: ``{panel: [checks]}``.
    rows: dict
    #: ``{panel: (points, used below, used on top)}``: how much of the bars
    #: is used at each point.
    maps: dict
    sags: dict
    punches: list = field(default_factory=list)

    @property
    def checks(self) -> list:
        return [c for rows in self.rows.values() for c in rows]


#: What a map of a floor shows: ``{key: (words, unit)}``.
MAPS = {
    "mx": ("Moment along x", "kNm/m"), "my": ("Moment along y", "kNm/m"),
    "v": ("Shear", "kN/m"), "sag": ("Sag at once, not cracked", "mm"),
    "low_x": ("Steel asked below, along x", "cm²/m"),
    "low_y": ("Steel asked below, along y", "cm²/m"),
    "high_x": ("Steel asked on top, along x", "cm²/m"),
    "high_y": ("Steel asked on top, along y", "cm²/m"),
    "used_low": ("Used of the bars below", "%"),
    "used_high": ("Used of the bars on top", "%")}


def mapped(floor: Floor, verdict, what: str, k: int | None = None) -> list:
    """A map of a floor: ``[(panel, points, values)]`` in the units of
    :data:`MAPS`; of the combination ``k``, or the greatest of them all with
    its sign."""
    out = []

    def most(rows):
        if k is not None and k < len(rows):
            return rows[k]
        return np.take_along_axis(rows, np.abs(rows).argmax(0)[None], 0)[0]
    for f in floor.fields:
        if f.why:
            continue
        if what.startswith("used"):
            got = verdict.maps.get(f.name) if verdict is not None else None
            if got is not None:
                out.append((f, got[0], got[1 if what == "used_low" else 2]
                            * 100))
            continue
        if f.m is None:
            out += _mapped_joists(f, what, most)
            continue
        if what in ("mx", "my"):
            values = most(f.m[0 if what == "mx" else 1])
        elif what == "v":
            values = most(f.q)
        elif what == "sag":
            down = f.service.get("quasi")
            if down is None or down[0] is None:
                continue
            values = most(down[0]) * 1000
        else:
            top, turn = what.startswith("high"), 90.0 * what.endswith("y")
            a = math.radians(turn)
            c, s = math.cos(a), math.sin(a)
            along = f.m[0] * c * c + f.m[1] * s * s + 2 * f.m[2] * c * s
            twist = np.abs((f.m[1] - f.m[0]) * c * s + f.m[2] * (
                c * c - s * s))
            ask = np.maximum((-along if top else along) + twist, 0.0)
            ask = ask[k] if k is not None and k < len(ask) else ask.max(0)
            need, _p, _x = steel_for(f, ask, .9 * f.h)
            values = np.where(f.inner, need, 0.0) * 1e4
        out.append((f, f.at, values))
    return out


def sag_between(floor: Floor, verdict, a: tuple, b: tuple) -> dict | None:
    """How much the floor goes down between two points past the line from one
    to the other, mm, with its cracks and in time: ``{most, at, ends, long,
    part}``; ``part`` is the distance over it. None where it is not known."""
    long = math.dist(a, b)
    if long < .30:
        return None
    u = np.linspace(0, 1, max(int(long / .10), 8) + 1)
    points = np.array(a) + np.outer(u, np.subtract(b, a))
    down = np.full(len(u), np.nan)
    for f, at, values in mapped(floor, verdict, "sag"):
        kept = verdict.sags.get(f.name) if verdict is not None else None
        on = shapely.contains_xy(f.area.buffer(.02), *points.T)
        if on.any() and len(at):
            peak = float(np.max(values, initial=0.0)) / 1000
            grows = kept["whole"] / peak if kept and peak > 1e-9 else 1.0
            down[on] = near(at, values, points[on]) * grows
    if np.isnan(down[[0, -1]]).any():
        return None
    bow = down - (down[0] + (down[-1] - down[0]) * u)
    k = int(np.nanargmax(np.abs(bow)))
    most = float(bow[k])
    return {"most": most, "at": float(u[k] * long), "ends": (
        float(down[0]), float(down[-1])), "long": long, "part": long * 1000
        / abs(most) if abs(most) > 1e-3 else math.inf}


def _mapped_joists(f: Field, what: str, most) -> list:
    """What a floor of joists has along them, on a metre."""
    points, values = [], []
    for j in f.joists:
        along = abs(j.b[0] - j.a[0]) >= abs(j.b[1] - j.a[1])
        if what in ("mx", "low_x", "high_x") and not along or what in (
                "my", "low_y", "high_y") and along:
            continue
        points.append(np.array(j.a) + (np.array(j.b) - j.a) * (
            j.x / max(j.x[-1], 1e-9))[:, None])
        if what == "v":
            got = most(np.abs(j.v)) / j.wide
        elif what == "sag":
            got = most(j.downs["quasi"][0]) * 1000
        else:
            got = most(j.m) / j.wide
            if what[0] in "lh":
                ask = np.maximum(-got if what[0] == "h" else got, 0.0)
                got = steel_for(f, ask, .9 * f.h)[0] * 1e4
        values.append(got)
    return [(f, np.concatenate(points), np.concatenate(values))] \
        if points else []


def _place(p) -> str:
    return localized(f"x {p[0]:.2f}, y {p[1]:.2f} m")


def verify(floor: Floor, mats, rings: dict | None = None) -> Verdict:
    """The bars of a storey held against its forces. ``rings`` are the bars
    against punching by column, as :func:`punched` takes them."""
    out = Verdict(floor, {f.name: [] for f in floor.fields}, {}, {})
    for f in floor.fields:
        rows = out.rows[f.name]
        if f.why:
            rows += decked(f, mats, floor.z[f.piece][0]) if f.deck \
                is not None else [Check(
                "Strength of the piece", "", UNVERIFIED, unit="",
                note=f.why)]
            continue
        if f.joists:
            _joist_rows(floor, f, mats, rows, out)
            continue
        z = floor.z[f.piece]
        _thick(floor, f, rows)
        _bending(f, mats, z, rows, out)
        _least(f, mats, rows)
        _least_top(floor, f, mats, rows)
        _shear(floor, f, mats, rows)
        _sag(floor, f, mats, z, rows, out)
        _crack(floor, f, mats, z, rows)
        if f.hangs:
            _kept(floor, f, mats, rows)
    for post in floor.posts:
        got = punched(floor, post, mats, (rings or {}).get(post.name))
        out.punches.append(got)
        out.rows[post.panel] += got.rows
    return out


def _bending(f, mats, z, rows, out) -> None:
    maps = []
    for name, top in (("Bottom steel", False), ("Top steel", True)):
        most, by = f.shifted[top]
        have = taken(f, mats, f.spot, z, top)
        plain = _plain(f)
        used = np.where(most > plain, most / np.maximum(have, 1e-9),
                        0.0)
        used = np.where(f.inner, used, 0.0)
        used = np.minimum(used, 10.0)
        k, j = np.unravel_index(used.argmax(), used.shape)
        maps.append(used.max(0))
        if used[k, j] <= 0:
            continue
        c = int(by[k, j])
        d = .9 * f.h
        fy = code.fyd("CA-50")
        rows.append(Check(
            name, "17.2.2", PASS if used[k, j] <= 1.001 else FAIL,
            float(have[k, j]) / (.9 * d * fy),
            float(most[k, j]) / (.9 * d * fy), unit="cm²/m",
            used=float(used[k, j]), note=tr(
                "{m} kNm on a metre at {at}, {combination}",
                m=localized(f"{most[k, j]:.1f}"), at=_place(f.at[j]),
                combination=f.names[c])))
    out.maps[f.name] = f.at, maps[0], maps[1]


def _thick(floor, f, rows) -> None:
    """The least of a solid slab by its use (13.2.4.1)."""
    least = code.SLAB_LEAST
    want = least["roof"] if f.uses and all(
        u.startswith("roof.") for u in f.uses) else least["floor"]
    if f.hangs:
        want = max(want, least["cantilever"])
    if any(u.startswith("garage.") for u in f.uses):
        want = max(want, least["cars" if "garage.i" in f.uses else "trucks"])
    if any(p.panel == f.name and not p.born for p in floor.posts):
        want = least["flat"]
    rows.append(compared("Thickness of the slab", "13.2.4.1", f.h, want))


def _plain(f: Field) -> float:
    """What of a moment is only of the numbers, kNm on a metre."""
    return 1e-3 * f.concrete.fctd * f.h ** 2


def top_bond(h: float) -> bool:
    """Whether the bars on top of a plate are well placed to bond
    (9.3.1)."""
    return code.good_bond(h, h - .03)


def _in_field(f: Field, mats, top: bool, way: float) -> float:
    """The steel along ``way`` in the middle of a panel, m² a metre: the
    least of its points at the middle third."""
    c = np.array(f.area.centroid.coords)
    out = 0.0
    for mat in mats:
        if mat.top == top and mat.over(c, 1e-3)[0] > 0:
            turn = math.degrees(math.atan2(*mat.way[::-1]))
            out += mat.area * math.cos(math.radians(way - turn)) ** 2 * (
                code.YIELD[mat.steel] / code.YIELD["CA-50"])
    return out


def least_of(f: Field) -> dict:
    """The least steel of a plate by Table 19.1, m² a metre, of CA-50."""
    full = code.least_ratio(f.concrete) * f.h
    if f.hangs:
        return {"main": 0.0, "other": 0.0, "top": full,
                "edge": code.SLAB_EDGE * full}
    if f.two_way:
        part = code.SLAB_TWO_WAY * full
        return {"main": part, "other": part, "top": full,
                "edge": code.SLAB_EDGE * full}
    return {"main": full, "other": max(code.SECONDARY_LEAST, .5 * full),
            "top": full, "edge": code.SLAB_EDGE * full}


def short_way(f: Field) -> float:
    """The direction of the smaller span, degrees."""
    a = math.radians(f.turn)
    at = np.array(f.area.exterior.coords) @ np.array(
        [[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    u, v = np.ptp(at, axis=0)
    return f.turn if u <= v else f.turn + 90


def _least(f, mats, rows) -> None:
    want = least_of(f)
    if f.hangs:
        return
    main = short_way(f)
    a, b = (_in_field(f, mats, False, main + t) for t in (0, 90))
    rows.append(compared(
        "Least steel of the bottom", "Table 19.1", a, want["main"],
        unit="cm²/m", slack=5e-7, used=_used(want["main"], a)))
    other = want["other"] if f.two_way else max(want["other"],
                                                code.SECONDARY_PART * a)
    rows.append(compared(
        "Least steel of the bottom, the other way", "Table 19.1", b, other,
        unit="cm²/m", slack=5e-7, used=_used(other, b)))
    c = np.array(f.area.centroid.coords)
    for t, second in ((0, False), (90, not f.two_way)):
        a = math.radians(main + t)
        there = [m for m in mats if not m.top and m.over(c, 1e-3)[0] > 0
                 and abs(float(m.way @ (math.cos(a), math.sin(a)))) > .99]
        if there:
            rows.append(compared(
                "Distance between the bars of the mesh", "20.1",
                1 / sum(1 / m.apart for m in there), code.SECONDARY_APART
                if second else code.slab_apart(f.h, max(
                    m.d for m in there)), False))


def _least_top(floor, f, mats, rows) -> None:
    """The least steel on top over each side that holds a panel, how far
    apart its bars are, how far they go from an edge with no slab beyond
    (Table 19.1, 19.3.3.2, 20.1), and what goes across those of a
    cantilever."""
    worst: dict = {}

    def keep(c: Check) -> None:
        if c.name not in worst or c.used > worst[c.name].used:
            worst[c.name] = c
    # The bars of the ribs of a floor beside it that come in are of the ribs.
    ribs = {o.piece for o in floor.fields if o.joists and o is not f}
    high = [m for m in mats if m.top and m.host not in ribs]

    def there(at, way, all_: bool = False) -> tuple:
        """The steel along ``way`` and how far apart its bars are, where
        there is the least of it; ``all_``: of every bar that goes by it, no
        less for one that is the last."""
        area, many = np.zeros(len(at)), np.zeros(len(at))
        for m in high:
            if abs(float(m.way @ way)) > .9:
                on = m.over(at, 1e-3)
                on = (on > 0).astype(float) if all_ else on
                area += on * m.area * code.YIELD[m.steel] / code.YIELD[
                    "CA-50"]
                many += on / m.apart
        return float(area.min()), 1 / max(float(many.min()), 1e-3)
    least = least_of(f)
    for s in floor.sides:
        if f.name not in (s.left, s.right) or s.long < .40:
            continue
        beyond = floor.field(s.right if f.name == s.left else s.left) \
            if s.left and s.right else None
        goes = beyond is not None and not beyond.joists and not beyond.why
        hangs = f.hangs or goes and beyond.hangs
        out_ = np.array((-s.way[1], s.way[0])) * (
            1 if f.name == s.left else -1)
        u = np.linspace(.25, .75, max(int(s.long / .5), 3))[:, None] * s.long
        at = np.array(s.a) + u * s.way + out_ * (s.half + .01)
        at = at[shapely.contains_xy(f.area.buffer(1e-3), *at.T)]
        if not len(at):
            continue
        note = f"{s.beam}, " + _place(at[len(at) // 2])
        want = least["top" if goes or hangs else "edge"]
        have, apart = there(at, out_)
        keep(compared(
            "Least steel of the top over a support" if goes or hangs else
            "Least steel of the top at an edge", "Table 19.1", have, want,
            unit="cm²/m", slack=5e-7, used=_used(want, have), note=note))
        most = code.slab_apart(f.h, .010)
        keep(compared("Distance between the bars of the top", "20.1", apart,
                      most, False, slack=1e-3, used=apart / most, note=note))
        if f.hangs:
            other, wide = there(at, s.way)
            want = max(code.SECONDARY_LEAST, code.SECONDARY_PART * have,
                       .5 * least["top"])
            keep(compared(
                "Bars across those of a cantilever", "Table 19.1", other,
                want, unit="cm²/m", slack=5e-7, used=_used(want, other),
                note=note))
            keep(compared("Distance between the bars across a cantilever",
                          "20.1", wide, code.SECONDARY_APART, False,
                          slack=1e-3, used=wide / code.SECONDARY_APART,
                          note=note))
        elif not goes and not hangs:
            tip = at + out_ * (EDGE_REACH * f.spans[0] - .03)
            tip = tip[shapely.contains_xy(f.area, *tip.T)]
            # It is the least of an edge that has to go that far.
            if len(tip) and there(tip, out_, all_=True)[0] < .99 * want:
                keep(Check("How far the bars of an edge go", "19.3.3.2",
                           FAIL, None, EDGE_REACH * f.spans[0], used=10.0,
                           note=note))
    rows.extend(worst.values())


def _shear(floor, f, mats, rows) -> None:
    """The shear at d from the faces (19.4.1)."""
    d = f.h - max(f.cover) - .008
    away = shapely.distance(shapely.points(f.at), f.area.difference(
        f.clear.buffer(1e-6))) if not f.clear.equals(f.area) else np.full(
            len(f.at), 9.0)
    here = f.inner & (away >= min(d, .5 * f.spans[0]) - 1e-6)
    posts = [p.plan for p in floor.posts if p.panel == f.name]
    if posts:                             # there it is punching
        here &= ~shapely.contains_xy(unary_union(posts).buffer(3 * d),
                                     *f.at.T)
    if not here.any():
        return
    q = np.where(here, f.q, 0.0)
    c, j = np.unravel_index(q.argmax(), q.shape)
    p = f.at[j][None]
    low = f.m[:2, c, j].max() > 0 and not f.hangs
    ratio = min(sum(float(m.over(p, 1e-3)[0]) * m.area for m in mats
                    if m.top != low and abs(float(m.way @ w)) > .7) / d
                for w in _both(f.turn))
    takes = float(slab.shear_alone(f.concrete, d, ratio))
    rows.append(compared(
        "Shear of the slab without stirrups", "19.4.1", takes,
        float(q[c, j]), unit="kN/m", slack=1e-6,
        used=float(q[c, j]) / takes, note=tr(
            "at {x}, {combination}", x=_place(f.at[j]),
            combination=f.names[c])))


def _both(turn: float) -> tuple:
    a = math.radians(turn)
    return (np.array((math.cos(a), math.sin(a))),
            np.array((-math.sin(a), math.cos(a))))


# ---- sag, cracks, swing ----------------------------------------------------------------------------

def _softer(f: Field, mats, z, m, at) -> float:
    """How many times more a plate bends once cracked: each way by the most
    that pulls its bottom, or its top when it hangs out (17.3.2.1.1,
    19.3.1)."""
    if f.stiff:
        return 1 / f.stiff
    gross = f.h ** 3 / 12
    if f.system:
        _a, i, _w = ribbed(f.system, f.h, 1.0)
        gross = i
    cracks = cs.cracking(f.concrete, gross, f.h / 2, "rect", for_sag=True)
    out, all_ = 0.0, 0.0
    for way in _both(f.turn):
        turn = math.degrees(math.atan2(way[1], way[0]))
        mw = across(m, np.array([turn]))[0]
        top = f.hangs
        c, j = np.unravel_index((-mw if top else mw).argmax(), mw.shape)
        v = float(mw[c, j])
        if v * (-1 if top else 1) <= 0:
            continue
        p = at[j][None]
        there = [(float(x.over(p, 1e-3)[0]) * x.area * float(
            x.way @ way) ** 2, depth(x, z)) for x in mats if x.top == top]
        area = sum(u for u, _d in there)
        d = sum(u * d for u, d in there) / area if area > 1e-9 \
            else .85 * f.h
        _x, second = cs.cracked(1.0, d, max(area, 1e-7),
                                code.E_S / f.concrete.ecs)
        rigid = cs.stiffness(f.concrete, v, cracks, gross, second)
        times = f.concrete.ecs * gross / rigid
        out += times * abs(v)
        all_ += abs(v)
    return out / all_ if all_ > 0 else 1.0


def _sag(floor, f, mats, z, rows, out) -> None:
    down, _m, names = f.service["quasi"]
    rare = f.service["rare"][1]
    soft = _softer(f, mats, z, rare, f.at)
    grows = cs.grows(float(floor.how["loaded"]))
    c, j = np.unravel_index(down.argmax(), down.shape)
    now = float(down[c, j]) * soft
    use = float(f.use_down.max()) * soft
    own = float(f.own_down[j]) * soft
    out.sags[f.name] = _sag_rows(floor, f, rows, now, use, own, grows, tr(
        "{now} mm at once, {k} times that in time; at {x}, {combination}",
        now=localized(f"{now * 1000:.1f}"), k=localized(f"{1 + grows:.2f}"),
        x=_place(f.at[j]), combination=names[c]))


def _sag_rows(floor, f, rows, now, use, own, grows, note) -> dict:
    """The sag against Table 13.3."""
    long = f.spans[0] * (2 if f.hangs else 1)
    whole, limit, lift = now * (1 + grows), long / SEEN, 0.0
    if f.stiff:
        note += "; " + tr("with {n}% of its whole stiffness, as chosen",
                          n=f"{f.stiff * 100:.0f}")
    if whole > limit:
        lift = min(math.ceil((whole - limit) * 200) / 200, long / CAMBER)
        note += "; " + tr("with a camber of {lift} mm",
                          lift=localized(f"{lift * 1000:.0f}"))
    rows.append(compared(
        "Sag in time (l/250)", "Table 13.3", whole - lift, limit, False,
        "mm", slack=1e-6, used=max(whole - lift, 0) / limit, note=note))
    rows.append(compared(
        "Sag of the load of use (l/350)", "Table 13.3", use, long / FELT,
        False, "mm", slack=1e-6, used=use / (long / FELT)))
    if floor.how["walls"]:
        after, most = max(whole - own, 0.0), min(long / WALLS, WALLS_MOST)
        rows.append(compared(
            "Sag after the walls are up (l/500 and 10 mm)", "Table 13.3",
            after, most, False, "mm", slack=1e-6, used=after / most))
    if now > 1e-6:
        hertz = 1 / (2 * math.pi) * math.sqrt(9.81 / (.8 * now))
        want = max(1.2 * max((STEADY[k] for k in f.steady), default=0.0),
                   LEAST_STEADY)
        rows.append(compared(
            "How fast the floor swings", "23.3", hertz, want, unit="Hz",
            slack=1e-3, used=want / hertz))
    return {"now": now, "whole": whole, "limit": limit, "camber": lift}


def _crack(floor, f, mats, z, rows) -> None:
    """The widest crack over the bars (17.3.3)."""
    _d, m, names = f.service["frequent"]
    limit = min(cs.WIDEST[floor.exposure], floor.how.get("crack") or 1.0)
    cracks = cs.cracking(f.concrete, f.h ** 3 / 12, f.h / 2, "rect",
                         for_sag=False)
    best = None
    for mat in mats:
        turn = math.degrees(math.atan2(*mat.way[::-1]))
        part = mat.over(f.at, hold_of(f, mat))
        on = (part > .99) & f.inner
        if not on.any():
            continue
        mw = across(m, np.array([turn]))[0]
        ask = np.where(on, -mw if mat.top else mw, 0.0)
        c, j = np.unravel_index(ask.argmax(), ask.shape)
        if ask[c, j] <= cracks:
            continue
        p = f.at[j][None]
        together = [o for o in mats if o.top == mat.top and abs(
            float(o.way @ mat.way)) > .99 and o.over(p, 1e-3)[0] > 0]
        area = sum(o.area for o in together)
        d = depth(mat, z)
        x, second = cs.cracked(1.0, d, area, code.E_S / f.concrete.ecs)
        stress = code.E_S / f.concrete.ecs * float(ask[c, j]) * (
            d - x) / second
        reach = min(f.h - d + 7.5 * mat.d, f.h - x)
        around = sum(o.area for o in together) / max(reach, mat.d)
        wide = cs.crack(mat.d, mat.steel, stress, around, f.concrete)
        if best is None or wide > best[0]:
            best = wide, mat, f.at[j], names[c]
    if best is None:
        return
    wide, mat, at, name = best
    rows.append(compared(
        "Widest crack", "17.3.3.2", wide, limit, False, "mm", slack=1e-6,
        used=wide / limit, note=tr(
            "{d} mm bars at {x}, {combination}", d=localized(
                f"{mat.d * 1000:g}"), x=_place(at), combination=name)))


def root_of(floor: Floor, f: Field) -> Side | None:
    """The longest side a cantilever is held by."""
    return max((s for s in floor.sides if f.name in (s.left, s.right)),
               key=lambda s: s.long, default=None)


def _kept(floor, f, mats, rows) -> None:
    """The bars under a cantilever that hold its permanent load if it breaks
    at its support (20.6, Amendment 1)."""
    s = root_of(floor, f)
    want = f.lasting * f.area.area / (s.long if s else f.spans[1]) \
        / code.fyd("CA-50")
    have = 0.0
    if s is not None:
        across_ = np.array((-s.way[1], s.way[0]))
        side = 1 if f.name == s.left else -1
        p = (np.array(s.a) + s.b) / 2 + across_ * side * (s.half + .02)
        have = sum(m.area * float(m.over(p[None], 1e-3)[0]) for m in mats
                   if not m.top and abs(float(m.way @ across_)) > .7)
    rows.append(compared(
        "Bottom bars that keep a cantilever from falling", "20.6", have,
        want, unit="cm²/m", slack=5e-7, used=_used(want, have)))


# ---- punching ----------------------------------------------------------------------------------------

@dataclass
class Rings:
    """The bars against punching about a column."""

    d: float
    steel: str
    #: How many rings, the legs in each and how far apart the rings are.
    count: int
    legs: int
    apart: float

    @property
    def area(self) -> float:
        return code.area(self.d) * self.legs


@dataclass
class Punch:
    post: Post
    around: object
    rows: list
    #: Whether it asks for rings, and the area each takes, m².
    needs: float


def punched(floor: Floor, post: Post, mats, rings: Rings | None = None
            ) -> Punch:
    """A column that holds the plate by itself (19.5)."""
    f = floor.field(post.panel)
    d = f.h - max(f.cover) - .010
    plate = max(shapely.get_parts(floor.whole.buffer(1e-6)),
                key=lambda g: g.intersection(post.plan).area)
    ring = slab.about(post.plan, plate, d, floor.holes)
    at = np.array(post.plan.centroid.coords)
    ratios = []
    for way, wide in zip(_both(f.turn), slab.beside(
            post.plan, _both(f.turn), d, plate)):
        got = 0.0
        spots = at[0] + np.linspace(-.5, .5, 9)[:, None] * wide * np.array(
            (-way[1], way[0]))
        for m in mats:            # those of the face it pulls
            if m.top != post.born and abs(float(m.way @ way)) > .7:
                got += m.area * float(m.over(spots, 1e-3).mean())
        ratios.append(got / d)
    ratio = math.sqrt(ratios[0] * ratios[1])
    stress = np.array([ring.stress(max(float(n), 0.0), tuple(m))
                       for n, m in zip(post.f, post.m)])
    c = int(stress.argmax())
    face = shapely.length(post.plan.exterior.intersection(
        plate.buffer(-1e-3))) if ring.edges else post.plan.exterior.length
    pressed = float(post.f.max()) / (face * d)
    rows = [compared(
        "Punching: struts at the face of the column", "19.5.3.1",
        slab.strut(f.concrete), pressed, unit="MPa", slack=1e-3,
        used=pressed / slab.strut(f.concrete), note=post.name)]
    plain = slab.alone(f.concrete, d, ratio)
    least = 0.0 if post.born else .5 * float(post.f.max())
    yield_ = slab.stirrup_stress(f.h)
    # Half of the force, even when the concrete is enough: the building
    # leans on these joints (19.5.3.5).
    want = least / (1.5 * d / (slab.RING * d) * yield_)
    if stress[c] > plain:
        rest = float(stress[c]) - slab.alone(f.concrete, d, ratio) * .10 / .13
        want = max(want, rest * ring.length * d / (
            1.5 * d / (slab.RING * d) * yield_))
    if rings is None and post.born:
        rows.append(compared(
            "Punching: 2d from the column, without bars", "19.5.3.2", plain,
            float(stress[c]), unit="MPa", slack=1e-3,
            used=_used(float(stress[c]), plain), note=f"{post.name}, "
            + post.names[c]))
    elif rings is None:
        rows.append(Check(
            "Punching: bars at the columns", "19.5.3.5", FAIL, 0.0, want,
            unit="cm²", used=10.0, note=tr(
                "{name}: they take at least half of the force, the building "
                "leans on this joint", name=post.name)))
    else:
        takes = slab.with_rings(f.concrete, d, ratio, rings.area,
                                rings.apart, ring.length, yield_)
        rows.append(compared(
            "Punching: 2d from the column, with bars", "19.5.3.3", takes,
            float(stress[c]), unit="MPa", slack=1e-3,
            used=_used(float(stress[c]), takes), note=f"{post.name}, "
            + post.names[c]))
        need = least / (1.5 * d / rings.apart * yield_)
        if not post.born:
            rows.append(compared(
                "Punching: bars that take half of the force", "19.5.3.5",
                rings.area, need, unit="cm²", slack=5e-7,
                used=_used(need, rings.area), note=post.name))
        last = slab.FIRST * d + (rings.count - 1) * rings.apart
        out_ = slab.about(post.plan, plate, d, floor.holes, last + 2 * d)
        far = max(out_.stress(max(float(n), 0.0), tuple(m))
                  for n, m in zip(post.f, post.m))
        rows.append(compared(
            "Punching: past the last bars", "19.5.3.4", plain, float(far),
            unit="MPa", slack=1e-3, used=_used(float(far), plain),
            note=post.name))
    if post.born:                         # nothing to hang the floor from
        return Punch(post, ring, rows, want)
    # Bars below that hang the floor if it punches (19.5.4).
    through = 0.0
    for m in mats:
        if m.top:
            continue
        lines = shapely.linestrings(m.lines)
        hits = shapely.length(shapely.intersection(lines, post.plan)) > 1e-3
        ends = shapely.contains_xy(post.plan.buffer(.02), *m.lines.reshape(
            -1, 2).T).reshape(-1, 2).any(1)
        # Two faces for one that goes through, one for one that ends in it.
        through += code.area(m.d) * float((hits * (2 - ends)).sum()) * (
            code.YIELD[m.steel] / code.YIELD["CA-50"])
    need = 1.5 * post.keep / code.fyd("CA-50")
    rows.append(compared(
        "Bottom bars over the column that hang the floor", "19.5.4",
        through, need, unit="cm²", slack=5e-7, used=_used(need, through),
        note=post.name))
    return Punch(post, ring, rows, want)


# ---- joists --------------------------------------------------------------------------------------------

def rib_of(f: Field) -> dict:
    """The form of a joist: axis to axis, its web, the topping, its depth."""
    s = f.system
    pitch = s.get("spacing") or .5
    return {"pitch": pitch, "web": min(s.get("rib") or .10, pitch),
            "top": max(s.get("topping") or 0.0, .02), "h": f.h}


def in_rib(f: Field, j: Joist, mat: Mat, at, pitch: float) -> np.ndarray:
    """The steel of a mat in a rib at points along it, m²: those of the rib
    nearest to it when they go rib by rib, else what of a mesh is in its
    width."""
    way = mat.way
    across_ = np.array((-way[1], way[0]))
    off, step = mat.rows
    hold = hold_of(f, mat)
    even = step > .8 * mat.apart
    if even and mat.apart < .9 * pitch:
        return mat.over(at, hold) * mat.area * pitch
    here = float(np.asarray(j.a) @ across_)
    near_ = off[np.abs(off - here).argmin()]
    if abs(near_ - here) > pitch:
        return np.zeros(len(at))
    # Side by side in one rib.
    mine = np.abs(mat.lines[:, 0] @ across_ - near_) < .45 * pitch
    if even or mat.apart > .9 * pitch:
        mine = np.abs(mat.lines[:, 0] @ across_ - near_) < 2e-3
    gain = mat.gain(hold)
    out: dict = {}
    for p, q in mat.lines[mine]:
        if (q - p) @ way < 0:
            p, q = q, p
        u = (at - p) @ way
        long = math.dist(p, q)
        part = np.where((u >= -1e-6) & (u <= long + 1e-6), np.clip(np.minimum(
            u + gain[0], long - u + gain[1]) / hold, 0, 1), 0.0)
        # Pieces of one bar one after the other are one.
        key = round(float(p @ across_), 3)
        out[key] = np.minimum(out.get(key, 0.0) + part, 1.0)
    return sum(out.values(), np.zeros(len(at))) * code.area(mat.d)


def _along(j: Joist, mats, top: bool) -> list:
    way = (np.array(j.b) - j.a) / math.dist(j.a, j.b)
    return [m for m in mats if m.top == top and abs(float(m.way @ way))
            > .99]


def _joist_rows(floor, f, mats, rows, out) -> None:
    """A floor of joists: each is a beam with the topping as its flange, by
    the joist (13.2.4.2, 14.7.7)."""
    z = floor.z[f.piece]
    worst: dict = {}
    points, used_low, used_high = [], [], []
    faces = unary_union([h.plan for h in floor.holders])
    for j in f.joists:
        rib = j.rib or rib_of(f)
        solid = np.zeros(len(j.x), bool) if j.solid is None else j.solid
        part = rib["pitch"] / j.wide
        a, b = np.array(j.a, float), np.array(j.b, float)
        at = a + (b - a) * (j.x / max(j.x[-1], 1e-9))[:, None]
        points.append(at)
        for name, top, m in (("Bottom steel", False, j.m.max(0)),
                             ("Top steel", True, -j.m.min(0))):
            ask = np.maximum(m * part * f.more, 0.0)
            have, deep = np.zeros(len(at)), np.zeros(len(at))
            for mat in _along(j, mats, top):
                # Bars of the joist: so many a joist, not a metre.
                mine = in_rib(f, j, mat, at, rib["pitch"]) * code.YIELD[
                    mat.steel] / code.YIELD["CA-50"]
                have += mine
                deep += mine * depth(mat, z)
            # The depth of those that are there, and not of other panels.
            d = np.where(have > 1e-9, deep / np.maximum(have, 1e-9), .9 * f.h)
            flange = None if top else (rib["pitch"], rib["top"])
            need, pressed, _x = cs.flexure(
                f.concrete, code.fyd("CA-50"), ask, np.where(
                    solid, rib["pitch"], rib["web"]), d, flange=flange)
            need = np.where(ask > .02, need, 0.0)
            used = np.minimum(need / np.maximum(have, 1e-9), 10.0)
            (used_high if top else used_low).append(used)
            k = int(used.argmax())
            if used[k] > worst.get(name, (0,))[0]:
                worst[name] = used[k], have[k], need[k], at[k], j, d
            if pressed.max() > 1e-7:
                worst["deep"] = 9.9, 0.0, float(pressed.max()), at[k], j, d
        v = np.abs(j.v).max(0) * part * f.more
        # At d from the faces of what holds it (19.4.1).
        past = shapely.distance(shapely.points(at), faces) >= min(
            .9 * f.h, .4 * j.x[-1]) - 1e-6
        for name, here in (("shear", past & ~solid), ("full", past & solid)):
            if here.any():
                k = np.flatnonzero(here)[v[here].argmax()]
                if v[k] > worst.get(name, (0,))[0]:
                    worst[name] = float(v[k]), at[k], j, rib
    out.maps[f.name] = (np.concatenate(points), np.concatenate(used_low),
                        np.concatenate(used_high))
    for name in ("Bottom steel", "Top steel"):
        if name in worst:
            used, have, need, p, _j, _d = worst[name]
            rows.append(Check(
                name + " of a joist", "17.2.2", PASS if used <= 1.001
                else FAIL, float(have), float(need), unit="cm²",
                used=float(used), note=tr("at {x}", x=_place(p))))
    if "deep" in worst:
        rows.append(Check(
            "A joist needs pressed steel", "14.6.4.3", FAIL, 0.0,
            worst["deep"][2], unit="cm²", used=10.0, note=tr(
                "at {x}: a deeper slab, or joists side by side",
                x=_place(worst["deep"][3]))))
    if "shear" in worst:
        v, p, j, rib = worst["shear"]
        d = .9 * f.h
        area = sum(float(in_rib(f, j, m, p[None], rib["pitch"])[0])
                   for m in _along(j, mats, False))
        takes = float(slab.shear_alone(f.concrete, d, area / (
            rib["web"] * d), rib["web"]))
        slabs = rib["pitch"] <= AS_SLAB + 1e-6 or (
            rib["pitch"] <= .90 + 1e-6 and rib["web"] >= .12 - 1e-6)
        rows.append(compared(
            "Shear of a joist without stirrups", "13.2.4.2" if slabs
            else "17.4.1.1.1", takes if slabs else 0.0, v, unit="kN",
            slack=1e-6, used=v / takes if slabs else 10.0, note=tr(
                "at {x}", x=_place(p)) + ("" if slabs else "; " + tr(
                    "webs this far apart take stirrups as beams"))))
    if "full" in worst:                   # solid, as wide as from rib to rib
        v, p, j, rib = worst["full"]
        d, wide = .9 * f.h, rib["pitch"]
        area = sum(float(in_rib(f, j, m, p[None], wide)[0])
                   for m in _along(j, mats, False))
        takes = float(slab.shear_alone(f.concrete, d, area / (wide * d),
                                       wide))
        rows.append(compared(
            "Shear of the solid part of a waffle slab", "19.4.1", takes, v,
            unit="kN", slack=1e-6, used=v / takes, note=tr(
                "at {x}", x=_place(p))))
    _topping(f, mats, rows)
    _joist_sag(floor, f, mats, z, rows, out)


def _topping(f, mats, rows) -> None:
    """The bars of the topping: of precast joists 0.6 cm² on a metre and
    three bars at least (NBR 14859-1, 5.6); of ribs cast with it, which it is
    the flange of, 1.5 cm² (NBR 6118, 18.3.7)."""
    c = np.array(f.area.representative_point().coords)
    least, clause = least_topping(f)
    found: tuple = ()
    for way, name in zip(_both(f.turn), ("along the joists",
                                         "across the joists")):
        have = [m for m in mats if m.top and abs(float(m.way @ way)) > .7
                and m.over(c, 1e-3)[0] > 0]
        area = sum(m.area for m in have)
        rows.append(compared(
            f"Bars of the topping, {name}", clause, area, least,
            unit="cm²/m", slack=5e-7, used=_used(least, area)))
    rib = f.joists[0].rib or rib_of(f)
    clear = rib["pitch"] - rib["web"]
    if rib["pitch"] > AS_SLAB + 1e-6 and f.load > 0:
        # A slab from rib to rib with its own mesh (13.2.4.2 b, c).
        across_ = [m for m in mats if m.top and abs(float(
            m.way @ _both(f.turn)[1])) > .7 and m.over(c, 1e-3)[0] > 0]
        area = sum(m.area for m in across_)
        deep = f.cover[1] + .0075
        for m, d in ((f.load * clear ** 2 / 12, rib["top"] - deep),
                     (f.load * clear ** 2 / 24, deep)):
            takes = float(moment_of(f, area, d, across_[0].steel)) \
                if across_ and d > 0 else 0.0
            if not found or m / max(takes, 1e-9) > found[0]:
                found = m / max(takes, 1e-9), m, takes
        used, m, takes = found
        rows.append(compared(
            "Bending of the topping between the ribs", "13.2.4.2", takes, m,
            unit="kNm", slack=1e-6, used=min(used, 10.0)))
        if rib["pitch"] > 1.10 + 1e-6:
            rows.append(compared(
                "Thickness of the topping as a slab on the ribs",
                "13.2.4.2, 13.2.4.1", rib["top"], code.SLAB_LEAST["floor"]))
    if f.walled:
        rows.append(Check(
            "Joists side by side, or a beam, under a wall along them", "",
            UNVERIFIED, unit=""))


def least_topping(f: Field) -> tuple:
    made = any(f.system.get(k) for k in ("lattice", "base", "foot_width"))
    return (.6e-4, "NBR 14859-1, 5.6") if made else (1.5e-4, "18.3.7")


def _joist_sag(floor, f, mats, z, rows, out) -> None:
    best = None
    grows = cs.grows(float(floor.how["loaded"]))
    for j in f.joists:
        rib = j.rib or rib_of(f)
        _a, gross, web = ribbed({**f.system, "spacing": rib["pitch"],
                                 "rib": rib["web"]}, f.h, rib["pitch"])
        part = rib["pitch"] / j.wide
        down, names = j.downs["quasi"]
        c, k = np.unravel_index(down.argmax(), down.shape)
        # The most in the span; of one that hangs out, at its root
        # (17.3.2.1.1).
        m, top = j.m_rare * part, j.rooted is not None
        i = np.unravel_index((-m if top else m).argmax(), m.shape)
        v = float(m[i])
        at = np.array(j.a, float) + (np.array(j.b) - j.a) * (
            j.x[i[1]] / j.x[-1])
        have = [x for x in _along(j, mats, top)
                if in_rib(f, j, x, at[None], rib["pitch"])[0] > 0]
        area = sum(float(in_rib(f, j, x, at[None], rib["pitch"])[0])
                   for x in have)
        d = float(np.mean([depth(x, z) for x in have])) if have else .9 * f.h
        flange = None if top else (rib["pitch"], rib["top"])
        _x, second = cs.cracked(web, d, max(area, 1e-8), code.E_S
                                / f.concrete.ecs, flange=flange)
        y = _middle(rib, web)
        cracks = cs.cracking(f.concrete, gross, f.h - y if top else y,
                             "foot" if top else "tee", for_sag=True)
        soft = 1 / f.stiff if f.stiff else f.concrete.ecs * gross \
            / cs.stiffness(f.concrete, v, cracks, gross, second)
        now = float(down[c, k]) * soft
        if best is None or now > best[0]:
            best = (now, float(j.downs["use"][0].max()) * soft, float(
                j.downs["own"][0][0, k]) * soft, names[c], np.array(
                    j.a, float) + (np.array(j.b) - j.a) * (
                        j.x[k] / j.x[-1]))
    now, use, own, name, at = best
    out.sags[f.name] = _sag_rows(floor, f, rows, now, use, own, grows, tr(
        "{now} mm at once, {k} times that in time; at {x}, {combination}",
        now=localized(f"{now * 1000:.1f}"), k=localized(f"{1 + grows:.2f}"),
        x=_place(at), combination=name))


def _middle(rib, web) -> float:
    """From the bottom of a joist to its middle."""
    h, t, w = rib["h"], rib["top"], rib["pitch"]
    flange, stem = w * t, web * (h - t)
    return (flange * (h - t / 2) + stem * (h - t) / 2) / (flange + stem)


def between_ends(j: Joist, m: np.ndarray) -> np.ndarray:
    """The moments of a span on its two ends alone: those it has over the
    line between the ones at them."""
    t = (j.x - j.x[0]) / float(j.x[-1] - j.x[0])
    return m - m[:, :1] * (1 - t) - m[:, -1:] * t


def on_top(f: Field, mats, j: Joist, k: int, low: float) -> tuple:
    """The bars on top of a slab on a deck along a strip, at its place ``k``:
    m² a metre, their steel and how high they are over its bottom."""
    a, b = np.array(j.a, float), np.array(j.b, float)
    way = (b - a) / max(np.linalg.norm(b - a), 1e-9)
    at = (a + way * float(j.x[k]))[None]
    rows = [(m.area * float(m.over(at, hold_of(f, m))[0]), m.steel, m.z - low)
            for m in mats if m.top and m.host in (0, f.piece)
            and abs(float(m.way @ way)) > .99]
    area = sum(r[0] for r in rows)
    if area <= 0:
        return 0.0, "CA-50", f.deck.deep
    return round(area, 8), min(r[1] for r in rows), round(sum(
        r[0] * r[2] for r in rows) / area, 4)


def decked(f: Field, mats=(), low: float = 0.0) -> list[Check]:
    """A slab on a steel deck (NBR 8800:2024, Annex N), each span by itself:
    what it takes bent, the slide of the sheet, its shear, and how far it goes
    down by the use."""
    d, code_ = f.deck, "NBR 8800, "
    best: dict = {}

    def tell(name, clause, asked, takes, unit, how, note="") -> None:
        used = asked / takes if takes > 0 else 99.0
        had = best.get(name)
        if had is None or used > had.used:
            best[name] = Check(name, code_ + clause, PASS if used <= 1.0005
                               else FAIL, takes, asked, True, unit, note,
                               used=min(used, 99.0), how=how)
    lively = max((nbr6120.USES[u].q for u in f.uses), default=0.0)
    for j in f.joists:
        long = float(j.x[-1] - j.x[0])
        if long < .30:
            continue
        if f.hangs:
            _deck_out(f, mats, j, long, low, lively, tell, best)
            continue
        # Each span on its two ends alone, and what each of them holds.
        m = np.abs(between_ends(j, j.m)).max(1)
        v = np.abs(j.v - np.trapezoid(j.v, j.x)[:, None] / long).max(1)
        m, v = (np.maximum(w, 0.0) * f.more / j.wide for w in (m, v))
        k = int(m.argmax())
        said = tr("{m} kNm and {v} kN on a metre, {l} m from end to end",
                  m=localized(f"{m[k]:.2f}"), v=localized(f"{v[k]:.2f}"),
                  l=localized(f"{long:.2f}"))
        tell("Bent, with its deck", "N.3.1.1", float(m[k]), d.moment(), "kNm",
             said)
        if d.m > 0:                       # Ls = M/V (N.3.1.2.2 c)
            slips = np.array([float(b) / d.slides(max(4 * float(a) / float(
                b), .01)) if b > 1e-6 else 0.0 for a, b in zip(m, v)])
            i = int(slips.argmax())
            tell("Sheet that slides under the concrete", "N.3.1.2",
                 float(v[i]), d.slides(max(4 * float(m[i]) / max(float(v[
                     i]), 1e-6), .01)), "kN", said)
        tell("Shear of the slab", "N.3.1.3", float(v.max()), d.shear(), "kN",
             said, tr("without the sheet, which is of NBR 14762"))
        sag = 5 * lively * long ** 4 / (384 * f.concrete.ecs * d.inertia(
            f.concrete.ecs))
        limit = long / 350
        had = best.get("Goes down by the use")
        if had is None or sag / limit > had.used:
            best["Goes down by the use"] = Check(
                "Goes down by the use", code_ + "N.3.2.2", PASS if sag
                <= limit * 1.0005 else FAIL, sag, limit, False, "mm",
                used=sag / limit)
    out = list(best.values())
    if d.m <= 0 and not f.hangs:
        out.append(Check(
            "Sheet that slides under the concrete", code_ + "N.3.1.2",
            UNVERIFIED, unit="", note=tr(
                "say in Criteria › Steel structure what the maker gives of "
                "the deck: the constants m and k of its tests")))
    out.append(Check("Load in a point of the deck", code_ + "N.3.1.4",
                     UNVERIFIED, unit="", note=tr(
                         "what a post or a machine puts through it is not "
                         "looked at")))
    out.append(Check("Mesh over the deck", code_ + "N.3.2.1.2", UNVERIFIED,
                     None, .001 * d.over, True, "cm²/m", tr(
                         "against shrinkage, near the top: draw it")))
    out.append(Check("Sheet while the concrete is fresh", code_ + "N.2",
                     UNVERIFIED, unit="", note=tr(
                         "of NBR 14762: by the table of its maker, for the "
                         "spans without props")))
    return out


def _deck_out(f, mats, j, long, low, lively, tell, best) -> None:
    """A strip past its last beam: of concrete, by the bars on top of it, its
    sheet pressed and not counted."""
    from core import steel_fire
    d = f.deck
    m = np.maximum(-j.m, 0.0).max(0) * f.more / j.wide
    root = on_top(f, mats, j, int(m.argmax()), low)
    for k in np.flatnonzero(m >= .05 * max(float(m.max()), 1e-9)):
        area, steel, up = on_top(f, mats, j, k, low)
        why = tr("put bars on top, over the beam it hangs from")
        try:
            takes = steel_fire.deck_hogging(d, 0, area * d.pitch, steel, up)
        except ValueError as no:          # more bars than it can press
            takes, why = 0.0, str(no)
        tell("Bent, over its support", "N.3.1.1", float(m[k]), takes, "kNm",
             tr("by the {a} cm² of bars on top of it, on a metre", a=localized(
                 f"{1e4 * area:.2f}")), "" if takes >= m[k] else why)
    v = float(np.abs(j.v).max()) * f.more / j.wide
    tell("Shear of the slab", "N.3.1.3", v, d.shear(), "kN", tr(
        "{l} m out", l=localized(f"{long:.2f}")))
    sag = lively * long ** 4 / (8 * f.concrete.ecs * d.hogs(
        f.concrete.ecs, root[0], root[2])) if root[0] else math.inf
    had = best.get("Goes down by the use")
    if had is None or sag / (2 * long / 350) > had.used:
        best["Goes down by the use"] = Check(
            "Goes down by the use", "NBR 8800, N.3.2.2", PASS if sag
            <= 2 * long / 350 * 1.0005 else FAIL, min(sag, 9.99), 2 * long
            / 350, False, "mm", tr("cracked, and without what the beam it "
                                   "hangs from turns"), used=min(sag / (
                                       2 * long / 350), 99.0))


def refuse(floor: Floor, criteria=None) -> None:
    """The panels the rules here do not serve, with why."""
    for f in floor.fields:
        kind = (f.system or {}).get("kind")
        if kind == "SteelDeck" and criteria is not None:
            of, said = f.system, criteria["metal"]["deck"]
            f.why = tr("its bars are the sheet of its deck")
            from core.composite_strength import Deck
            f.deck = Deck(of["fill"], of["topping"], of["spacing"], of["rib"],
                          of.get("rib_top") or of["rib"], of.get("sheet")
                          or .0008, f.concrete.fck,
                          said["fy"] * 1000, said["area"], said["m"] * 1000,
                          said["k"] * 1000, said["gamma"])
            continue
        if kind in ("HollowCore", "SteelDeck", "Hollow", "Deck"):
            f.why = tr("its strength comes from the table of its maker")

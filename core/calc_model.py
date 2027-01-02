# SPDX-License-Identifier: GPL-3.0-or-later
"""From the drawing to the analysis: storeys, lines of beams, panels of slab
and stacks of columns, numbered; what each carries; and what keeps them from
being analysed. :func:`build` gives a :class:`Structure`, whose ``model`` is
what :meth:`core.calc_engine.Calc.analyse` takes (rust/ingetrazo_calc).

Everything of a storey is at one height, that of the top of its slabs, on the
axes of its beams. A beam whose axis passes beside that of its column is tied
to it by a stub that does not bend. A slab that runs one way goes in as its
ribs, their ends free to turn; the others as plates. The own weight of a beam
is without the slab that stands over it, which has its own. kN, m."""
from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import dataclass, field, replace
from functools import cached_property

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polygonize, unary_union

from core import calc_loads, calc_read, calc_shells, calc_store
from core.calc_read import BeamPiece, ColumnPiece, SlabPiece
from core.combinations import Case
from core.i18n import tr
from core.units import localized

#: Points this near are one, and how far short of another a piece may end.
SAME, REACH = .01, .05
#: A piece this near what it does not touch was meant to (a slip in drawing).
SLIP = .50
#: How much of a floor may be open, holes over the whole, before it is told.
OPEN = .25
#: How a problem weighs: it keeps the structure from being analysed, or is
#: only to be known.
STOPS, TELLS = "stops", "tells"


@dataclass(frozen=True)
class Problem:
    code: str
    weight: str
    text: str
    #: The pieces it is about, and where it is.
    pieces: tuple = ()
    at: tuple | None = None
    storey: str = ""


@dataclass
class Storey:
    key: str
    name: str
    z: float
    #: The lowest and the highest its beams go.
    low: float = 0.0
    high: float = 0.0
    #: The document's level nearest to it.
    level: str = ""
    slope: tuple = (0.0, 0.0)
    #: Where ``z`` is, of one that slopes.
    origin: tuple = (0.0, 0.0)
    #: Whether it is no storey, but the bars of frames and trusses.
    alone: bool = False
    beams: list = field(default_factory=list)
    slabs: list = field(default_factory=list)

    @property
    def flat(self) -> bool:
        return self.slope == (0.0, 0.0) and not self.alone

    def height(self, x: float, y: float) -> float:
        return self.z + self.slope[0] * (x - self.origin[0]) \
            + self.slope[1] * (y - self.origin[1])


@dataclass
class Bar:
    """A stretch of a piece between two nodes."""

    id: str
    piece: int
    kind: str
    i: str
    j: str
    #: Where it begins and ends along its piece.
    span: tuple
    storey: str
    a: tuple
    b: tuple
    width: float
    section: object
    weight: float = 0.0

    @property
    def length(self) -> float:
        return math.dist(self.a, self.b)


@dataclass
class Line:
    """Beams that go on one from the other, as one with its spans."""

    name: str
    storey: str
    pieces: list
    bars: list
    #: Its nodes, from one end to the other.
    nodes: list
    #: The piece at each of its ends, and which end of it that is.
    ends: tuple


@dataclass
class Panel:
    id: str
    name: str
    piece: int
    storey: str
    area: Polygon
    slab: SlabPiece
    #: Which way its ribs run, degrees; None for a plate.
    angle: float | None = None
    #: ``(bar, band)`` of each rib, and which end of those that cantilever is
    #: held, by bar.
    ribs: list = field(default_factory=list)
    rooted: dict = field(default_factory=dict)
    #: Of the storey's two halves when the load of use goes from one to the
    #: other.
    side: str = "a"
    #: Whether a wall runs along its joists.
    walled: bool = False


@dataclass
class Stack:
    """The columns over one another."""

    name: str
    pieces: list


@dataclass
class Plate:
    """What goes along the ground as one piece: the slabs of a storey that
    touch; a storey with none, whole."""

    #: Of the storey, for the first of it.
    key: str
    storey: str
    name: str
    z: float
    area: Polygon | None = None
    #: The bars of frames and trusses, of no storey.
    alone: bool = False
    #: The first of those of its storey that beams tie it to.
    tied: str = ""
    #: Which of the buildings side by side it is of
    #: (:class:`core.calc_wind.Sideways`).
    block: int = 0


@dataclass
class Structure:
    model: dict
    cases: list
    storeys: list
    lines: list
    panels: list
    stacks: list
    bars: dict
    nodes: dict
    problems: list
    #: What each storey carries, kN: rows of :data:`TABLE`.
    table: list
    #: The slabs that lie on the ground, out of it.
    on_ground: tuple = ()
    #: What it was made from.
    read: calc_read.Read | None = None
    #: The columns a vehicle may run into: ``(piece, along its way, across
    #: it, how high over the floor)``, kN and m; for their design.
    hits: tuple = ()
    #: How the wind was worked out (:class:`core.calc_wind.Report`).
    wind: object = None
    #: What is said of its stability (:data:`core.calc_wind.SWAY`).
    sway: dict = field(default_factory=lambda: dict(_sway()))
    plates: list = field(default_factory=list)
    #: ``{bar or panel: the plate it is of}``.
    where: dict = field(default_factory=dict)
    #: The nodes of the beams that lie on a wall all along.
    propped: frozenset = frozenset()
    #: The walls of concrete, and the nodes at their feet: ``{node: wall}``.
    shells: list = field(default_factory=list)
    feet: dict = field(default_factory=dict)
    #: How the user has some pieces held.
    held: dict = field(default_factory=dict)
    walls_take: list = field(default_factory=list)
    #: What each panel is used for: keys of :data:`core.nbr6120.USES`.
    uses: dict = field(default_factory=dict)
    #: What is said of the loads of each place, and those put by hand
    #: (:func:`core.calc_loads.uses`, :func:`core.calc_loads.by_hand`).
    kept: dict = field(default_factory=dict)
    hand: dict = field(default_factory=dict)
    #: What is on the slabs, as :class:`core.calc_carry.Carry` put it there.
    on: dict = field(default_factory=dict)
    stands: dict = field(default_factory=dict)
    by: set = field(default_factory=set)

    @property
    def factors(self) -> dict:
        """What the user has of their own for the combinations."""
        return self.hand.get("factors") or {}

    @property
    def ready(self) -> bool:
        return not any(p.weight == STOPS for p in self.problems)

    @cached_property
    def foot(self) -> float:
        """The height of the lowest support."""
        return min((self.nodes[r["node"]][2] for r in self.model["supports"]),
                   default=0.0)

    def names(self) -> dict:
        """What each piece is called; a slab, by its panels."""
        out: dict = {}
        for group in (*self.lines, *self.stacks):
            for n in group.pieces:
                out[n] = group.name
        for p in self.panels:
            out.setdefault(p.piece, p.name)
        for w in self.shells:
            out[w.piece] = w.name
        return out


def _sway() -> dict:
    from core.calc_wind import SWAY
    return SWAY


#: How the foot of a column is held about X and about Y of the project.
HELD = {"fixed": (True, True), "pinned": (False, False),
        "turns_x": (False, True), "turns_y": (True, False)}
#: The columns of :attr:`Structure.table`.
TABLE = ("own", "finish", "walls", "hand", "use")


def _parts(shape) -> list[Polygon]:
    if shape.is_empty:
        return []
    if shape.geom_type == "Polygon":
        return [shape]
    return [g for g in getattr(shape, "geoms", ()) if g.geom_type
            == "Polygon" or g.geom_type == "MultiPolygon" for g in _parts(g)]


def _lines(shape) -> list[LineString]:
    if shape.is_empty:
        return []
    if shape.geom_type == "LineString":
        return [shape] if shape.length > 1e-6 else []
    return [g for part in getattr(shape, "geoms", ()) for g in _lines(part)]


def _strip(a, b, half: float, more: float = 0.0) -> Polygon:
    """The rectangle of a stretch, ``more`` longer at each end."""
    p, q = complex(*a), complex(*b)
    way = (q - p) / abs(q - p)
    side = way * 1j * half
    p, q = p - way * more, q + way * more
    return Polygon([(c.real, c.imag) for c in (p - side, q - side, q + side,
                                               p + side)])


def _along(a, b, p) -> tuple[float, float]:
    """Where ``p`` is along the line from ``a`` to ``b`` and to its left."""
    u, w = complex(*b) - complex(*a), complex(*p) - complex(*a)
    k = u.conjugate() * w / abs(u)
    return k.real, k.imag


def _off(a, b, p) -> float:
    """How far a point is from a stretch."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)
    t = min(max(t, 0.0), 1.0)
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _closest(p, q, c, d) -> tuple:
    """How near two stretches in space come, how far along each, and the two
    points."""
    a, b, r = q - p, d - c, p - c
    la, lb = a @ a, b @ b
    ab, ar, br = a @ b, a @ r, b @ r
    den = la * lb - ab * ab
    s = min(max((ab * br - lb * ar) / den, 0.0), 1.0) \
        if den > 1e-9 * la * lb else 0.0
    t = min(max((ab * s + br) / lb, 0.0), 1.0)
    s = min(max((ab * t - ar) / la, 0.0), 1.0)
    on, to = p + a * s, c + b * t
    return (float(np.linalg.norm(on - to)), s * math.sqrt(la),
            t * math.sqrt(lb), tuple(on), tuple(to))


def _side_by_side(p, q, c, d) -> bool:
    """Whether two stretches run along one another, and do not only meet."""
    a, b = q - p, d - c
    long = math.sqrt(a @ a)
    if np.linalg.norm(np.cross(a, b)) > .09 * long * math.sqrt(b @ b):
        return False
    spots = sorted((float((e - p) @ a) / long for e in (c, d)))
    return min(spots[1], long) - max(spots[0], 0.0) > .15


class _Stretch:
    """A straight stretch of a beam while its joints are looked for."""

    def __init__(self, beam: BeamPiece, k: int, start: float) -> None:
        self.beam, self.k, self.start = beam, k, start
        self.a, self.b = beam.path[k], beam.path[k + 1]
        self.length = math.dist(self.a, self.b)
        self.half = beam.section.size[0] / 2
        self.way = (complex(*self.b) - complex(*self.a)) / self.length
        self.body = _strip(self.a, self.b, self.half, REACH)
        #: ``(where, node, how far it holds the beam to each side)``.
        self.joints: list = []
        #: The columns it is joined to.
        self.columns: set = set()

    def at(self, u: float) -> tuple:
        p = complex(*self.a) + self.way * u
        return p.real, p.imag


#: How far apart a beam on a wall is held, m.
PROP = .50


class _Make:
    def __init__(self, read, scene, kept: dict, hand: dict,
                 held: dict) -> None:
        self.read, self.kept, self.hand, self.held = read, kept, hand, held
        from core import levels
        self.levels = levels.levels_of(scene)
        self.nodes: dict = {}
        self.cells: dict = defaultdict(list)
        self.members: list = []
        self.bars: dict[str, Bar] = {}
        self.supports: dict = {}
        #: The nodes of the beams that lie on a wall all along, and whether
        #: it keeps them from turning.
        self.propped: dict = {}
        self.floors: list = []
        self.plates: list[Plate] = []
        self.where: dict = {}
        self.storeys: list[Storey] = []
        self.panels: list[Panel] = []
        self.lines: list[Line] = []
        self.stacks: list[Stack] = []
        self.problems: list[Problem] = []
        self.loads: dict = defaultdict(list)
        self.cases: dict[str, Case] = {}
        self.sums: dict = defaultdict(lambda: defaultdict(float))
        self.on_ground: list = []
        self.names: dict = {}
        #: The walls of concrete, and the nodes at their feet.
        self.shells: list = []
        self.feet: dict = {}
        #: What stairs put on walls that stand on the ground: ``(wall, from,
        #: to, {case: kN/m})``.
        self.walls_take: list = []
        #: The columns that end on the ground with no foundation drawn.
        self.no_ground: list = []
        #: The beams of no storey, and the nodes they come to others at.
        self.free: list = []
        self.landed: list = []
        #: The columns with nothing seen under them yet: ``(column, node,
        #: storey)``; the posts of a truss stand on its bars.
        self.hanging: list = []
        self.lowest = min((c.z[0] for c in (*read.columns, *read.shells)),
                          default=-1e9)
        self._numbers: dict = defaultdict(int)

    def tell(self, code_, text, pieces=(), at=None, storey="",
             weight=STOPS) -> None:
        self.problems.append(Problem(code_, weight, text, tuple(pieces),
                                     at, storey))

    # ---- nodes and bars --------------------------------------------------------------
    def node(self, x: float, y: float, z: float) -> str:
        cell = tuple(math.floor(v / .05) for v in (x, y, z))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for i in self.cells[(cell[0] + dx, cell[1] + dy,
                                         cell[2] + dz)]:
                        if math.dist(self.nodes[i], (x, y, z)) < SAME:
                            return i
        i = f"n{len(self.nodes) + 1}"
        self.nodes[i] = (round(x, 6), round(y, 6), round(z, 6))
        self.cells[cell].append(i)
        return i

    def stub(self, i: str, j: str) -> None:
        """Two nodes that move as one body."""
        if i == j or any(m["kind"] == "stub" and {m["i"], m["j"]} == {i, j}
                         for m in self.members):
            return
        self.members.append({
            "id": f"s{len(self.members) + 1}", "kind": "stub", "i": i,
            "j": j, "e": 25e6, "g": 1e7, "a": 1.0, "iy": .05, "iz": .05,
            "it": .05})

    def bar(self, name, piece, kind, i, j, span, storey, section, width, *,
            up=None, rigid=(0.0, 0.0), release=None) -> Bar:
        a, b = self.nodes[i], self.nodes[j]
        member = {"id": name, "kind": kind, "i": i, "j": j, "e": section.e,
                  "g": section.g, "a": section.a, "ay": section.shear[1],
                  "az": section.shear[0], "iy": section.i, "iz": section.w,
                  "it": section.j}
        length = math.dist(a, b)
        rigid = [min(r, .4 * length) for r in rigid]
        if any(r > .01 for r in rigid):
            member["rigid"] = [round(r, 4) for r in rigid]
        if up is not None:
            member["up"] = up
        if release:
            member["release"] = release
        self.members.append(member)
        made = Bar(name, piece, kind, i, j, span, storey, a[:2], b[:2],
                   width, section)
        self.bars[name] = made
        return made

    # ---- storeys --------------------------------------------------------------------
    def find_storeys(self) -> None:
        """What overlaps in height is of one storey; what slopes, of one for
        each plane."""
        flat: list = []
        for b in self.read.beams:
            if b.flat:
                flat.append((b.low, b.z[0], b))
        for s in self.read.slabs:
            own = (self.held["slabs"].get(str(s.id)) or {}).get("as")
            if own == "ground" or own is None and s.top <= self.lowest + .10:
                self.on_ground.append(s.id)
            elif max(map(abs, s.slope)) < 1e-6:
                flat.append((s.top - s.thickness, s.top, s))
        flat.sort(key=lambda f: (f[0], f[1]))
        for low, high, piece in flat:
            last = self.storeys[-1] if self.storeys else None
            # A slab may stand on the top of its beams.
            if last is None or low > last.high + .02:
                last = Storey("", "", high, low, high)
                self.storeys.append(last)
            last.low, last.high = min(last.low, low), max(last.high, high)
            (last.slabs if isinstance(piece, SlabPiece)
             else last.beams).append(piece)
        for st in self.storeys:
            weigh: dict = defaultdict(float)
            for s in st.slabs:
                weigh[round(s.top, 3)] += s.outline.area
            if not weigh:
                for b in st.beams:
                    weigh[round(b.z[0], 3)] += LineString(b.path).length
            st.z = max(weigh, key=lambda z: (weigh[z], z))
        for low, high in zip(self.storeys, self.storeys[1:]):
            gap = high.low - low.high
            if not low.slabs and high.slabs and not high.beams and \
                    .02 < gap < .30:
                c = high.slabs[0].outline.representative_point()
                self.tell("gap", tr(
                    "The beams stop {gap} cm under the slab: raise them, or "
                    "lower it", gap=localized(f"{gap * 100:.0f}")),
                    [s.id for s in high.slabs], (c.x, c.y))
        self._sloping()
        if self.free:
            self._frames()
        for k, st in enumerate(self.storeys):
            near = min(self.levels, key=lambda lv: abs(lv["z"] - st.z),
                       default=None)
            st.key = f"p{k + 1}"
            st.level = near["id"] if near else ""
            # Beams with no slab at a height of their own go by it.
            st.name = near["name"] if near and abs(near["z"] - st.z) < (
                .60 if st.slabs else .05) else _m(st.z)
            if not st.flat:
                st.name += " · " + tr("sloping")
            off = [s for s in st.slabs if st.flat
                   and abs(s.top - st.z) > .04]
            if off:
                c = off[0].outline.representative_point()
                self.tell("steps", tr(
                    "Slabs at more than one height: all are taken at {z}",
                    z=_m(st.z)), [s.id for s in off], (c.x, c.y), st.key,
                    TELLS)

    def _frames(self) -> None:
        """Beside rafters and the bars of trusses, of the beams with no slab
        only those that stand on columns make a storey, at their own height:
        the others (purlins, rails, chords) are of the frame too."""
        kept = []
        for st in self.storeys:
            if not st.flat or st.slabs or st.z <= self.lowest + .10:
                kept.append(st)
                continue
            heights: dict = defaultdict(list)
            for b in sorted(st.beams, key=lambda b: b.z[0]):
                near = next((z for z in heights if b.z[0] - z < .04), b.z[0])
                heights[near].append(b)
            for z, beams in heights.items():
                on = [b for b in beams if any(
                    c.z[0] - REACH <= z and c.z[1] >= b.low - REACH
                    and c.outline(REACH).intersects(LineString(b.path))
                    for c in self.read.columns)]
                # What ends on one of those goes with them.
                more = [b for b in beams if b not in on and any(
                    LineString(o.path).distance(Point(p)) < o.section.size[
                        0] / 2 + REACH for o in on for p in (b.path[0],
                                                             b.path[-1]))]
                self.free += [b for b in beams if b not in on + more]
                if on:
                    top = max(b.z[0] for b in on)
                    kept.append(Storey("", "", top, min(
                        b.low for b in on), top, beams=on + more))
        self.storeys = sorted(kept, key=lambda st: (not st.flat, st.z))

    def _sloping(self) -> None:
        """A plane for the slabs that slope alike, with the beams under them;
        a beam that slopes by itself is a bar in space."""
        planes: list[Storey] = []
        for s in self.read.slabs:
            if s.id in self.on_ground or max(map(abs, s.slope)) < 1e-6:
                continue
            x, y = s.outline.exterior.coords[0][:2]
            same = next((p for p in planes if math.dist(p.slope, s.slope)
                         < 1e-3 and abs(p.height(x, y) - s.top) < .05), None)
            if same is None:
                same = Storey("", "", s.top, s.top - s.thickness, s.top,
                              slope=s.slope, origin=(x, y))
                planes.append(same)
            same.slabs.append(s)
        for b in self.read.beams:
            if b.flat:
                continue
            ends = list(zip((b.path[0], b.path[-1]), b.z))
            same = next((p for p in planes if all(
                -.05 <= p.height(*at) - z < .60 for at, z in ends)), None)
            (self.free if same is None else same.beams).append(b)
        self.storeys += planes

    # ---- columns --------------------------------------------------------------------
    def find_columns(self) -> None:
        """Every column cut at the storeys it goes through, with a node at
        each; the stacks; and what the lowest stand on."""
        self.of_storey: dict = defaultdict(list)
        below: dict = defaultdict(list)
        for low in self.read.columns:
            for high in self.read.columns:
                if low is not high and abs(low.z[1] - high.z[0]) <= .60 \
                        and low.z[0] < high.z[0] - REACH and math.dist(
                            low.at, high.at) < 4.0 and low.outline(
                            .02).intersects(high.outline()):
                    below[high.id].append(low)
        ends: dict = {}
        for c in self.read.columns:
            cuts = []
            for st in self.storeys:
                z = st.height(*c.at)
                low, high = (st.low, st.high) if st.flat else (z - .60, z)
                if c.z[0] <= high + REACH and c.z[1] >= low - REACH \
                        and self._reached(c, st):
                    cuts.append((z, low, high, st))
            cuts.sort(key=lambda p: p[0])
            nodes = [(z, st) for z, _l, _h, st in cuts]
            if not cuts or c.z[0] < cuts[0][1] - REACH:
                nodes.insert(0, (c.z[0], None))
            if not cuts or c.z[1] > cuts[-1][2] + REACH:
                nodes.append((c.z[1], None))
            made = [(self.node(*c.at, z), z, st) for z, st in nodes]
            for node, _z, st in made:
                if st is not None:
                    self.of_storey[st.key].append((c, node))
            up = (-math.sin(c.turn), math.cos(c.turn), 0.0)
            for k, ((i, z0, _s), (j, z1, st)) in enumerate(zip(made,
                                                               made[1:])):
                if z1 - z0 < SAME:
                    continue
                bar = self.bar(f"c{c.id}.{k + 1}", c.id, "column", i, j,
                               (z0 - c.z[0], z1 - c.z[0]),
                               st.key if st else "", c.section,
                               c.section.size[0], up=up)
                bar.weight = c.section.weight
            self._hold_column(c, [m for m in self.members
                                  if m["id"].startswith(f"c{c.id}.")])
            ends[c.id] = made
            if len(made) < 2:
                self.tell("short", tr("{name} is shorter than its storey",
                                      name=self._word(c)), [c.id], c.at)
        self._stack(below)
        taken = {w.mark for w in self.read.shells if w.mark}
        for w in sorted(self.read.shells, key=lambda w: (
                w.z[0], -round(w.path[0][1] / .5), w.path[0][0])):
            self.names[w.id] = w.mark or self.number("PAR", taken)
        for c in self.read.columns:
            node, _z, st = ends[c.id][0]
            if below[c.id]:
                for low in below[c.id]:   # not over its middle
                    self.stub(ends[low.id][-1][0], node)
                self._over(c, below[c.id], st)
            else:
                self._foot(c, node, st)

    def _over(self, c, lows: list, storey) -> None:
        """Told of a column that begins on another and is not all on it, or
        that has another name: its bars start there and its load turns the
        one under it."""
        low = min(lows, key=lambda o: math.dist(o.at, c.at))
        under = unary_union([o.outline(.01) for o in lows])
        past = c.outline().difference(under).area / c.outline().area
        other = c.mark and low.mark and c.mark != low.mark
        if past < .02 and not other:
            return
        self.tell("born-on", tr(
            "{name} begins on {low}, {cm} cm off its axis, {part} % of it "
            "past the one below: its bars start there, and what is off turns "
            "the one that carries it",
            name=c.mark or self._word(c), low=low.mark or self._word(low),
            cm=localized(f"{math.dist(low.at, c.at) * 100:.1f}"),
            part=f"{past * 100:.0f}"), [c.id, *(o.id for o in lows)], c.at,
            storey.key if storey else "", TELLS)

    def _hold_column(self, c, lifts: list) -> None:
        """Its ends held in part, by the user's choice: 0 turns freely, 1 is
        held."""
        said = self.held["columns"].get(str(c.id)) or {}
        for end, name in ((0, "foot"), (1, "top")):
            part = said.get(name)
            if part is None or part >= 1 or not lifts:
                continue
            m = lifts[-end]
            long = math.dist(self.nodes[m["i"]], self.nodes[m["j"]])
            release = m.setdefault("release", [[None] * 6 for _ in (0, 1)])
            for d, i in ((4, m["iy"]), (5, m["iz"])):
                release[end][d] = part / (1 - part) * 3 * m["e"] * i / long

    def _reached(self, c: ColumnPiece, st: Storey) -> bool:
        """Whether anything of the storey is where the column is."""
        body = c.outline(REACH)
        return any(LineString(b.path).buffer(b.section.size[0] / 2,
                                             cap_style="flat").intersects(
                                                 body) for b in st.beams
                   ) or any(s.outline.intersects(body) for s in st.slabs)

    def _foot(self, c, node, storey) -> None:
        """What holds the column where it begins."""
        own = (self.held["columns"].get(str(c.id)) or {}).get("base")
        held = next((g for g in self.read.ground if g.outline.buffer(
            REACH).contains(Point(c.at)) and abs(g.top - c.z[0]) <= .60),
            None)
        if held is None and storey is not None \
                and c.z[0] > self.lowest + .10:
            if c.section.steel:           # a post of a truss, most often
                return
            self.tell("born", tr("{name} begins on a beam or a slab, which "
                                 "carries it", name=self._word(c)), [c.id],
                      c.at, storey.key, TELLS)
            return
        if held is None and c.z[0] > self.lowest + .60:
            self.hanging.append((c, node, storey.key if storey else ""))
            return
        own = own or ("pinned" if c.pinned else "fixed")
        self.supports[node] = [True, True, True, *HELD[own], True]
        if held is None:
            self.no_ground.append(c.id)

    def _stack(self, below) -> None:
        over: dict = defaultdict(list)
        for high, lows in below.items():
            for low in lows:
                over[low.id].append(high)
        rows = {c.id: c for c in self.read.columns}
        seen: set = set()
        found = []
        for c in self.read.columns:
            if c.id in seen or below[c.id]:
                continue
            pieces, left = [], [c.id]
            while left:
                n = left.pop(0)
                if n not in seen:
                    seen.add(n)
                    pieces.append(n)
                    left += over[n]
            found.append((rows[pieces[0]], pieces))
        # From the top down and from left to right, as plans are read.
        found.sort(key=lambda f: (-round(f[0].at[1] / .5), f[0].at[0]))
        taken = {c.mark for c in self.read.columns if c.mark}
        k = 0
        for first, pieces in found:
            name = first.mark
            while not name:
                k += 1
                name = self.naming["column"]["stem"] + str(k)
                name = name if name not in taken else ""
            self.stacks.append(Stack(name, pieces))
            self.names.update(dict.fromkeys(pieces, name))


    # ---- beams ----------------------------------------------------------------------
    def find_beams(self, st: Storey) -> None:
        stretches: list[_Stretch] = []
        self.going_on: list = []
        crowns = calc_shells.crowns(self, st)
        self.walled = {b.id for b in crowns} | {
            b.id for b in st.beams if calc_shells.over(self, st, b)}
        for b in (*st.beams, *crowns):
            start = 0.0
            for k in range(len(b.path) - 1):
                if math.dist(b.path[k], b.path[k + 1]) < SAME:
                    continue
                made = _Stretch(b, k, start)
                start += made.length
                stretches.append(made)
        for s in stretches:
            self._on_columns(st, s)
        tree = shapely.STRtree([s.body for s in stretches])
        for k, s in enumerate(stretches):
            for o in tree.query(s.body, predicate="intersects"):
                if o > k:
                    self._cross(st, s, stretches[o], stretches)
        for s, o in self.going_on:
            self._one_place(s, o)
        for s in stretches:
            if len(s.beam.path) > 2:      # the pieces of an arc
                for end in (0, 1):
                    if 0 < s.k + end < len(s.beam.path) - 1:
                        p = s.beam.path[s.k + end]
                        s.joints.append((end * s.length, self._up(st, p),
                                         REACH))
        made: dict = defaultdict(list)
        for s in stretches:
            made[s.beam.id] += self._cut(st, s)
        calc_shells.tie(self, st, made)
        for b in st.beams:
            self._hold(b, made[b.id])
            how = self._wall(b.id)
            if how:
                self.propped.update({n: how for bar in made[b.id]
                                     for n in (bar.i, bar.j)})
        self._line(st, made)

    def _wall(self, beam: int) -> str | None:
        """Whether a wall holds the beam all along: ``turns`` or
        ``fixed``."""
        return (self.held["beams"].get(str(beam)) or {}).get("wall")

    def prop(self) -> None:
        """The walls under those beams: they do not go down, nor turn where
        the wall holds them fixed; with no floor to tie them they stay where
        they are."""
        tied = {n for f in self.floors if len(f["nodes"]) > 1
                for n in f["nodes"]}
        for n, how in self.propped.items():
            if n not in self.supports:
                free = n in tied
                self.supports[n] = [not free, not free, True, how == "fixed",
                                    how == "fixed", not free]

    def _up(self, st: Storey, p) -> str:
        return self.node(*p, st.height(*p))

    def _on_columns(self, st: Storey, s: _Stretch) -> None:
        for c, node in self.of_storey[st.key]:
            if not s.body.intersects(c.outline()):
                continue
            u, v = _along(s.a, s.b, c.at)
            spots = [_along(s.a, s.b, p)[0]
                     for p in c.outline().exterior.coords]
            near, far = min(spots), max(spots)
            if far < -REACH or near > s.length + REACH:
                continue
            if abs(v) >= SAME:
                own = self._up(st, s.at(u))
                self.stub(own, node)
                node = own
            s.columns.add(c.id)
            s.joints.append((u, node, max(far - u, u - near)))

    def _cross(self, st: Storey, s: _Stretch, o: _Stretch,
               stretches) -> None:
        if s.beam is o.beam:
            return
        turn = (s.way.conjugate() * o.way).imag
        if abs(turn) < math.sin(math.radians(8)):
            self._in_line(st, s, o, stretches)
            return
        gap = complex(*o.a) - complex(*s.a)
        u = (gap.conjugate() * o.way).imag / turn
        v = (gap.conjugate() * s.way).imag / turn
        reach = (o.half / abs(turn) + REACH, s.half / abs(turn) + REACH)
        if not (-reach[0] <= u <= s.length + reach[0]
                and -reach[1] <= v <= o.length + reach[1]):
            return
        # On a column both are joined to, it joins them.
        for w, node, half in s.joints:
            if abs(w - u) <= half + REACH and any(
                    abs(x - v) <= h + REACH for x, _n, h in o.joints) \
                    and s.columns & o.columns:
                return
        node = self._up(st, s.at(u))
        s.joints.append((u, node, reach[0]))
        o.joints.append((v, node, reach[1]))

    def _in_line(self, st: Storey, s: _Stretch, o: _Stretch,
                 stretches) -> None:
        """Two that carry on one from the other, or lie on one another."""
        spots = sorted(_along(s.a, s.b, p)[0] for p in (o.a, o.b))
        over = min(spots[1], s.length) - max(spots[0], 0.0)
        away = abs(_along(s.a, s.b, o.at(o.length / 2))[1])
        # Over a column both may go on to its far face.
        spare = max((2 * half for u, _n, half in s.joints
                     if s.columns & o.columns), default=0.0)
        if over > 2 * REACH + spare and away < s.half + o.half - .01:
            middle = s.at((min(spots[1], s.length) + max(spots[0], 0.0)) / 2)
            # So may they over a beam that both end on.
            if not any(over <= 2 * (t.half + REACH) and abs((
                    s.way.conjugate() * t.way).imag) > .7 and _off(
                        t.a, t.b, middle) <= t.half for t in stretches):
                self.tell("twice", tr("{one} and {other} lie on one another",
                                      one=self._word(s.beam),
                                      other=self._word(o.beam)),
                          [s.beam.id, o.beam.id], middle, st.key)
            return
        if away > s.half + o.half:
            return
        ends = [(math.dist(p, q), u, v, p) for u, p in ((0.0, s.a), (
            s.length, s.b)) for v, q in ((0.0, o.a), (o.length, o.b))]
        gap, u, v, p = min(ends)
        if gap <= s.half + o.half + REACH and not s.columns & o.columns:
            node = self._up(st, p)
            s.joints.append((u, node, REACH))
            o.joints.append((v, node, REACH))
        if away > SAME and (away < .05 or not s.columns & o.columns):
            self.going_on.append((s, o))

    def _one_place(self, s: _Stretch, o: _Stretch) -> None:
        """Two that carry on a little off one another meet in one node, and
        not in one each: what a column or a beam across gave the other is
        tied to it."""
        for u, node, _h in list(s.joints):
            for k, (v, other, half) in enumerate(o.joints):
                if other != node and math.dist(
                        s.at(u), o.at(v)) <= s.half + o.half and min(
                            abs(u), abs(u - s.length)) <= _h + REACH and min(
                                abs(v), abs(v - o.length)) <= half + REACH \
                        and abs(self.nodes[node][2]
                                - self.nodes[other][2]) < SAME:
                    self.stub(other, node)
                    o.joints[k] = (v, node, half)

    @staticmethod
    def _word(piece) -> str:
        """Where the name of a piece goes, which may not be known yet."""
        return f"\0{piece.id}\0"

    def said(self, text: str) -> str:
        parts = text.split("\0")
        parts[1::2] = [self.names.get(int(n), f"[{n}]") for n in parts[1::2]]
        return "".join(parts)

    def _cut(self, st: Storey, s: _Stretch) -> list[Bar]:
        """The bars of a stretch, from joint to joint, and past the last to
        an end that nothing holds."""
        joints: list = []
        for u, node, half in sorted(s.joints, key=lambda j: (j[0], j[1])):
            if joints and joints[-1][1] == node:
                joints[-1] = (joints[-1][0], node, max(joints[-1][2], half))
            else:
                joints.append((u, node, half))
        if self._wall(s.beam.id) or s.beam.id in self.walled:
            # On a wall it is held every half a metre.
            many = max(int(math.ceil(s.length / PROP)), 1)
            for k in range(many + 1):
                u = s.length * k / many
                if all(abs(u - w) > PROP / 3 for w, _n, _h in joints):
                    joints.append((u, self._up(st, s.at(u)), 0.0))
            joints.sort(key=lambda j: j[0])
        if not joints or joints[0][0] - joints[0][2] > REACH:
            joints.insert(0, (0.0, self._up(st, s.a), 0.0))
            self._short(st, s, 0.0)
        if joints[-1][0] + joints[-1][2] < s.length - REACH:
            joints.append((s.length, self._up(st, s.b), 0.0))
            self._short(st, s, s.length)
        out = []
        h = s.beam.section.size[1]
        on = {node: half for u, node, half in joints
              if any(abs(u - _along(s.a, s.b, c.at)[0]) < 1e-6
                     for c, _n in self.of_storey[st.key]
                     if c.id in s.columns)}
        for (u, i, _h), (v, j, _g) in zip(joints, joints[1:]):
            if i == j or math.dist(self.nodes[i], self.nodes[j]) < SAME:
                continue
            # Inside the column it does not bend, but for 0.3 of its height
            # (NBR 6118, 14.6.2.1).
            rigid = [max(on.get(n, 0.0) - .3 * h, 0.0) for n in (i, j)]
            out.append(self.bar(
                f"b{s.beam.id}.{len(self.bars) + 1}", s.beam.id, "beam", i,
                j, (s.start + u, s.start + v), st.key, s.beam.section,
                2 * s.half, rigid=rigid))
        return out

    def _short(self, st: Storey, s: _Stretch, u: float) -> None:
        """An end that nothing holds and that stops just short of what might:
        a slip."""
        p = Point(s.at(u))
        out = complex(s.way) * (1 if u else -1)
        ray = LineString([p, (p.x + out.real * SLIP, p.y + out.imag * SLIP)])
        for other, body in [
                *((c, c.outline()) for c in self.read.columns
                  if c.z[0] - REACH <= st.height(p.x, p.y) <= c.z[1] + .60),
                *((b, LineString(b.path).buffer(
                    b.section.size[0] / 2, cap_style="flat"))
                  for b in st.beams if b is not s.beam)]:
            gap = p.distance(body)
            if gap > REACH and ray.intersects(body):
                self.tell("short-of", tr(
                    "{one} ends {gap} cm short of {other}",
                    one=self._word(s.beam), gap=localized(
                        f"{gap * 100:.0f}"), other=self._word(other)),
                    [s.beam.id, other.id], (p.x, p.y), st.key)
                return

    def _hold(self, b: BeamPiece, bars: list) -> None:
        """The ends the user lets turn."""
        said = self.held["beams"].get(str(b.id)) or {}
        if not bars:
            return
        long = LineString(b.path).length
        for end, bar in ((0, bars[0]), (1, bars[-1])):
            how = said.get(str(end))
            if how in ("hinged", "half"):
                member = next(m for m in self.members if m["id"] == bar.id)
                release = member.setdefault("release", [[None] * 6 for _ in (
                    0, 1)])
                # Half held: a spring as stiff as 3EI/L leaves half of the
                # moment there would be with the end held.
                release[end][4] = 0.0 if how == "hinged" else (
                    3 * bar.section.e * bar.section.i / long)

    def _line(self, st: Storey, made: dict) -> None:
        """Beams in line, one after another, are one with its spans."""
        ends: dict = defaultdict(list)
        for b in st.beams:
            bars = made[b.id]
            if bars:
                ends[bars[0].i].append((b, 0))
                ends[bars[-1].j].append((b, 1))
        # Ends on stubs of one column are at the column.
        root = {}
        for m in self.members:
            if m["kind"] == "stub":
                root[m["i"]] = root.get(m["j"], m["j"])
        meet: dict = defaultdict(list)
        for node, those in ends.items():
            meet[root.get(node, node)] += those
        after: dict = {}
        for those in meet.values():
            for b, end in those:
                way = _way(b, end)
                best = [(abs((way.conjugate() * _way(o, e)).imag), o.id, e)
                        for o, e in those if o is not b and (
                            way.conjugate() * _way(o, e)).real < -.985
                        and self._beside(b, end, o, e)]
                if best:
                    _off, other, e = min(best)
                    after[b.id, end] = (other, e)
        rows = {b.id: b for b in st.beams}
        seen: set = set()
        found = []
        for b in st.beams:
            if b.id in seen or not made[b.id]:
                continue
            first, end = b.id, 0
            going = {first}
            while (step := after.get((first, end))) and after.get(
                    step) == (first, end) and step[0] not in going:
                first, end = step[0], 1 - step[1]
                going.add(first)
            chain, at, end = [], first, 1 - end
            while at not in seen:
                seen.add(at)
                chain.append((at, end))   # and the end it goes on from
                step = after.get((at, end))
                if not step or after.get(step) != (at, end):
                    break
                at, end = step[0], 1 - step[1]
            found.append(chain)

        named = self.naming["beam"]

        def place(chain):
            pts = [p for n, _end in chain for p in (rows[n].path[0],
                                                    rows[n].path[-1])]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            lying = max(xs) - min(xs) >= max(ys) - min(ys)
            row = named["y"] * (min(ys) if named["y"] > 0 else max(ys)) \
                if lying else named["x"] * (min(xs) if named["x"] > 0
                                            else max(xs))
            return (lying != (named["first"] == "x"), round(row / .5),
                    named["x"] * min(xs) if lying else named["y"] * max(ys))
        taken = {b.mark for b in self.read.beams if b.mark}
        stem = self.stem(named["stem"], st)
        for chain in sorted(found, key=place):
            # From left to right and from the top down.
            (first, out), (last, end) = chain[0], chain[-1]
            a, b = rows[first].path[-1 if out == 0 else 0], rows[last].path[
                -1 if end else 0]
            if (round(a[0] - b[0], 2), round(b[1] - a[1], 2)) > (0, 0):
                chain = [(n, 1 - e) for n, e in reversed(chain)]
            pieces = [n for n, _end in chain]
            name = next((rows[n].mark for n in pieces if rows[n].mark), "")
            name = name or self.number(stem, taken)
            bars, nodes = [], []
            for n, end in chain:
                for b in made[n] if end else reversed(made[n]):
                    bars.append(b.id)
                    nodes += [b.i, b.j] if end else [b.j, b.i]
            nodes = [n for k, n in enumerate(nodes) if not k
                     or n != nodes[k - 1]]
            self.lines.append(Line(name, st.key, pieces, bars, nodes, (
                (pieces[0], 1 - chain[0][1]), (pieces[-1], chain[-1][1]))))
            self.names.update(dict.fromkeys(pieces, name))

    def stem(self, letter: str, st: Storey) -> str:
        """What the names of a storey begin with: ``V1`` for V101, ``VB`` for
        those along the ground."""
        if st.z <= self.lowest + .10:
            return letter + "B"
        slabs = {s.level for s in self.storeys if s.slabs}
        floors = [s for s in self.storeys if s.z > self.lowest + .10 and (
            s.slabs or not slabs or s.level not in slabs and any(
                lv["id"] == s.level and abs(lv["z"] - s.z) < .60
                for lv in self.levels))]
        # Beams between two floors go with the one over them.
        over = sum(s.z < st.z - 1e-6 for s in floors if s is not st)
        return letter + str(min(over + 1, max(len(floors), 1)))

    def number(self, stem: str, taken) -> str:
        """The next name with that stem that no mark has."""
        while True:
            self._numbers[stem] += 1
            name = _numbered(stem, self._numbers[stem])
            if name not in taken:
                return name

    def _beside(self, b, end, o, e) -> bool:
        """Whether two in line are of one width and one line, near enough."""
        p, q = b.path[-end], o.path[-e]
        way = _way(b, end)
        off = (way.conjugate() * (complex(*q) - complex(*p))).imag
        return abs(off) < .05 and abs(b.z[end] - o.z[e]) < .02

    # ---- panels ---------------------------------------------------------------------
    def find_panels(self, st: Storey) -> None:
        if not st.slabs:
            return
        bars = [b for b in self.bars.values()
                if b.storey == st.key and b.kind == "beam"]
        edges = [LineString([b.a, b.b]) for b in bars]
        edges += [LineString([self.nodes[m["i"]][:2], self.nodes[m["j"]][:2]])
                  for m in self.members if m["kind"] == "stub"
                  and math.dist(self.nodes[m["i"]][:2],
                                self.nodes[m["j"]][:2]) > SAME
                  and abs(self.nodes[m["i"]][2] - st.height(
                      *self.nodes[m["i"]][:2])) < SAME]
        cells = list(polygonize(unary_union(edges))) if edges else []
        body = unary_union([_strip(b.a, b.b, b.width / 2) for b in bars]) \
            if bars else Polygon()
        x0, y0, x1, y1 = unary_union([s.outline for s in st.slabs]).bounds
        out = box(x0 - 1, y0 - 1, x1 + 1, y1 + 1)
        outside = _parts(out.difference(unary_union(cells))) if cells \
            else [out]
        #: The slab, its panel, and whether the panel is all of a cell.
        found: list = []
        for s in st.slabs:
            solid = Polygon(s.outline.exterior)
            for cell in cells:
                if not cell.intersects(solid):
                    continue
                clear = cell.difference(body)
                core = clear.intersection(solid)
                if core.area >= .98 * clear.area:
                    found.append((s, cell, True))
                else:
                    found += [(s, p, False) for p in self._to_axes(
                        core, cell, bars)]
            for cell in outside:
                core = cell.intersection(solid).difference(
                    body.buffer(1e-6))
                found += [(s, p, False) for p in self._to_axes(
                    core, cell, bars)]
        self._panels(st, self._apart(found))

    @staticmethod
    def _apart(found: list) -> list:
        """The panels with none over the edge of another: those drawn by
        their slabs are cut by the ones already there."""
        out: list = []
        for s, p, whole in sorted(found, key=lambda f: not f[2]):
            if not whole:
                for _o, q in out:
                    if p.distance(q) < .02 and p.intersection(q).area \
                            < .05 * min(p.area, q.area):
                        p = shapely.snap(p, q, .02).buffer(0).difference(q)
            out += [(s, g) for g in _parts(p) if g.area > .05]
        return out

    def _to_axes(self, core, cell, bars) -> list[Polygon]:
        """What of a slab lies between beams, or past them, carried to the
        axes of those it reaches."""
        out = []
        for part in _parts(core):
            if part.buffer(-.05).is_empty:
                continue
            strips = []
            near = part.buffer(.02)
            for b in bars:
                half, length = b.width / 2, b.length
                for side in (1, -1):
                    way = (complex(*b.b) - complex(*b.a)) / length
                    off = way * 1j * half * side
                    p, q = complex(*b.a) + off, complex(*b.b) + off
                    face = LineString([(p.real, p.imag), (q.real, q.imag)])
                    met = _lines(face.intersection(near))
                    for line in met:
                        if line.length < .10:
                            continue
                        us = [_along(b.a, b.b, c)[0] for c in line.coords]
                        u, v = min(us) + .02, max(us) - .02
                        if u < half + .05:
                            u = 0.0
                        if v > length - half - .05:
                            v = length
                        c, d = (complex(*b.a) + way * t for t in (u, v))
                        strips.append(Polygon([
                            (z.real, z.imag) for z in (
                                c, d, d + off * 1.001, c + off * 1.001)]))
            made = unary_union([part, *strips]).intersection(cell)
            made = made.buffer(.004, join_style="mitre").buffer(
                -.004, join_style="mitre")
            for p in _parts(made):
                p = p.simplify(.003)
                if p.area > .05:
                    out.append(p)
        return out

    def _panels(self, st: Storey, found: list) -> None:
        for k, s in enumerate(st.slabs):
            for other in st.slabs[k + 1:]:
                both = s.outline.intersection(other.outline)
                if both.buffer(-.10).area > .05:
                    c = both.representative_point()
                    self.tell("slabs-twice", tr(
                        "Two slabs lie on one another over {area} m²",
                        area=localized(f"{both.area:.1f}")), [s.id, other.id],
                        (c.x, c.y), st.key)
        taken = {s.mark for s in self.read.slabs if s.mark}
        count: dict = defaultdict(int)
        for s, _p in found:
            count[s.id] += 1
        for s in st.slabs:
            if not count[s.id]:
                c = s.outline.representative_point()
                self.tell("slab-lost", tr(
                    "A slab is too small or too thin to be one, and is left "
                    "out"), [s.id], (c.x, c.y), st.key)
        named = self.naming["slab"]

        def place(f) -> tuple:
            x, y = (named[k] * getattr(f[1].centroid, k) for k in "xy")
            return (round(y), x) if named["first"] == "x" else (round(x), y)
        found.sort(key=place)
        stem = self.stem(named["stem"], st)
        part: dict = defaultdict(int)
        for s, p in found:
            name = ""
            if s.mark:
                part[s.id] += 1
                name = s.mark + (f".{part[s.id]}" if count[s.id] > 1 else "")
            name = name or self.number(stem, taken)
            holes = [h for h in s.outline.interiors
                     if p.intersection(Polygon(h)).area > calc_read.HOLE]
            area = p
            for h in holes:
                area = area.difference(Polygon(h))
            for piece in _parts(area):
                self.panels.append(Panel(
                    f"l{len(self.panels) + 1}", name, s.id, st.key, piece, s,
                    s.span if s.one_way else None))
        mine = [p for p in self.panels if p.storey == st.key]
        for p in mine:
            if p.angle is not None:
                self._ribs(st, p)
        self._sides(mine)
        self._carried(st, mine)

    def _sides(self, panels: list) -> None:
        """The panels in two halves, no two neighbours in one when it can
        be."""
        seen: dict = {}
        for first in panels:
            if first.id in seen:
                continue
            seen[first.id] = 0
            left = [first]
            while left:
                p = left.pop()
                for q in panels:
                    if q.id not in seen and p.area.buffer(.01).intersection(
                            q.area.buffer(.01)).area > .003:
                        seen[q.id] = 1 - seen[p.id]
                        left.append(q)
        for p in panels:
            p.side = "ab"[seen[p.id]]

    def _carried(self, st: Storey, panels: list) -> None:
        """Whether each panel reaches something that holds it."""
        bars = unary_union([LineString([b.a, b.b]) for b in self.bars.values()
                            if b.storey == st.key and b.kind == "beam"]
                           or [Point(1e9, 1e9)])
        columns = [Point(self.nodes[n]) for _c, n in self.of_storey[st.key]]
        if not st.flat:                   # told once it is tied to the others
            return
        group = {p.id: p for p in panels}
        held = {p.id for p in panels if p.area.buffer(.01).intersection(
            bars).length > .10 or any(p.area.buffer(.01).contains(c)
                                      for c in columns)}
        grew = True
        while grew:
            grew = False
            for i, p in group.items():
                if i not in held and any(p.area.buffer(.01).intersection(
                        group[o].area.buffer(.01)).area > .003
                        for o in held):
                    held.add(i)
                    grew = True
        for i, p in group.items():
            if i not in held:
                c = p.area.representative_point()
                self.tell("slab-loose", tr("{name} rests on nothing",
                                           name=p.name), [p.piece],
                          (c.x, c.y), st.key)

    def _ribs(self, st: Storey, p: Panel) -> None:
        """The joists of a panel, each of the width it carries."""
        s = p.slab
        system = s.system
        pitch = max(system.get("spacing") or .5, .40)
        way = complex(math.cos(math.radians(p.angle)),
                      math.sin(math.radians(p.angle)))
        turned = [complex(*c) * way.conjugate() for c in
                  p.area.exterior.coords]
        v0, v1 = min(c.imag for c in turned), max(c.imag for c in turned)
        u0, u1 = min(c.real for c in turned) - 1, max(
            c.real for c in turned) + 1
        n = max(int(math.ceil((v1 - v0) / pitch - .05)), 1)
        wide = (v1 - v0) / n
        section = _tee(s, wide)

        def back(u, v):
            c = complex(u, v) * way
            return c.real, c.imag
        near = p.area.buffer(.05)
        beams = [(b.a, b.b, .003) for b in self.bars.values()
                 if b.storey == st.key and b.kind == "beam"
                 and near.intersects(LineString([b.a, b.b]))]
        if not st.flat:                   # and those it comes to
            beams += [(b.a, b.b, b.width / 2 + .10) for b
                      in self.bars.values() if b.kind == "beam"
                      and b.storey != st.key and abs(
                          self.nodes[b.i][2] - st.height(*b.a)) < .60]
        loose = one = 0
        for k in range(n):
            v = v0 + (k + .5) * wide
            band = Polygon([back(u0, v - wide / 2), back(u1, v - wide / 2),
                            back(u1, v + wide / 2), back(u0, v + wide / 2)])
            line = LineString([back(u0, v), back(u1, v)])
            parts = sorted((sorted((c.coords[0], c.coords[-1]), key=lambda e:
                                   (complex(*e) * way.conjugate()).real)
                            for c in _lines(line.intersection(p.area))
                            if c.length >= .15), key=lambda e: (
                                complex(*e[0]) * way.conjugate()).real)
            us = [[(complex(*e) * way.conjugate()).real for e in part]
                  for part in parts]
            # Either side of a hole each carries to the middle of it.
            cuts = [u0, *((us[i][1] + us[i + 1][0]) / 2
                          for i in range(len(us) - 1)), u1]
            for i, (a, b) in enumerate(parts):
                own = band.intersection(p.area).intersection(Polygon([
                    back(cuts[i], v0 - 1), back(cuts[i + 1], v0 - 1),
                    back(cuts[i + 1], v1 + 1), back(cuts[i], v1 + 1)]))
                on = [any(_off(c, d, e) < far for c, d, far in beams)
                      for e in (a, b)]
                if not any(on):
                    loose += 1
                    continue
                one += not all(on)
                free = [None, None, None, None, 0.0, None]
                held = [None] * 6
                name = f"r{p.piece}.{len(self.bars) + 1}"
                bar = self.bar(name, p.piece, "rib", self._up(st, a),
                               self._up(st, b), (0.0, math.dist(a, b)),
                               st.key, section, wide, release=[
                                   free if on[0] and all(on) else held,
                                   free if on[1] and all(on) else held])
                p.ribs.append((bar, own))
                if not all(on):
                    p.rooted[bar.id] = on.index(True)
        self._all_on_ribs(p)
        c = p.area.representative_point()
        if loose:
            self.tell("joists-loose", tr(
                "{name}: {n} of its joists reach no beam: turn the way they "
                "run or put the beam", name=p.name, n=loose), [p.piece],
                (c.x, c.y), st.key)
        if one and not (self.held["slabs"].get(str(p.piece)) or {}).get(
                "cantilever"):
            self.tell("joists-one", tr(
                "{name}: {n} of its joists reach a beam at one end alone: put "
                "the beam at the other, or say that they cantilever",
                name=p.name, n=one), [p.piece], (c.x, c.y), st.key)

    @staticmethod
    def _all_on_ribs(p: Panel) -> None:
        """What of a panel no joist goes through (beside a hole) goes to the
        nearest one."""
        if not p.ribs:
            return
        for g in _parts(p.area.difference(unary_union([
                band.buffer(1e-6) for _bar, band in p.ribs]))):
            if g.area > 1e-4:
                c = (g.centroid.x, g.centroid.y)
                k = min(range(len(p.ribs)), key=lambda k: _off(
                    p.ribs[k][0].a, p.ribs[k][0].b, c))
                bar, band = p.ribs[k]
                p.ribs[k] = (bar, unary_union([band, g]))

    # ---- between storeys ----------------------------------------------------------------
    def tie(self) -> None:
        """What slopes on the beams of other storeys it comes to: its own
        beams at their ends, and its slabs along their edges."""
        for st in self.storeys:
            if st.flat:
                continue
            others = [b for b in self.bars.values() if b.kind == "beam"
                      and b.storey != st.key]
            mine = {n for b in self.bars.values() if b.storey == st.key
                    and b.kind in ("beam", "rib") for n in (b.i, b.j)}
            for i in sorted(mine):
                self._onto(i, others, .15)
            for p in self.panels:
                if p.storey != st.key:
                    continue
                ring = list(p.area.exterior.simplify(.01).coords)
                held = any(p.area.buffer(.01).contains(Point(
                    self.nodes[n])) for n in mine | {
                        n for _c, n in self.of_storey[st.key]})
                for a, b in zip(ring, ring[1:]):
                    long = math.dist(a, b)
                    middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                    along = [o for o in others if abs(((
                        complex(*o.b) - complex(*o.a)).conjugate() * (
                            complex(*b[:2]) - complex(*a[:2]))).imag)
                        < .15 * o.length * long and _off(
                            o.a, o.b, middle) < o.width / 2 + .10]
                    if not along or long < .3:
                        continue
                    n = max(int(math.ceil(long / .5)), 1)
                    for k in range(n + 1):
                        at = (a[0] + (b[0] - a[0]) * k / n,
                              a[1] + (b[1] - a[1]) * k / n)
                        held |= self._onto(self._up(st, at), along, .15)
                if not held and p.angle is None:
                    c = p.area.representative_point()
                    self.tell("slab-loose", tr("{name} rests on nothing",
                                               name=p.name), [p.piece],
                              (c.x, c.y), st.key)

    def _onto(self, i: str, bars, past: float) -> bool:
        """A node on the nearest of the ``bars`` over or under it."""
        x, y, z = self.nodes[i]
        best = None
        for b in bars:
            u, v = _along(b.a, b.b, (x, y))
            if not -past <= u <= b.length + past or abs(
                    v) > b.width / 2 + REACH + .10:
                continue
            u = min(max(u, 0.0), b.length)
            at = self._on_bar(b, u)
            gap = math.dist(at, (x, y, z))
            if abs(at[2] - z) < .60 and (best is None or gap < best[0]):
                best = (gap, at)
        if best is None:
            return False
        self.stub(i, self.node(*best[1]))
        return True

    def _on_bar(self, b: Bar, u: float) -> tuple:
        p, q = self.nodes[b.i], self.nodes[b.j]
        return tuple(m + (n - m) * u / b.length for m, n in zip(p, q))

    def in_space(self) -> None:
        """The beams of no storey — rafters, purlins, braces, the bars of a
        truss — joined where they come to one another and to the rest."""
        if not self.free:
            return
        others = [(b, np.array(self.nodes[b.i]), np.array(self.nodes[b.j]),
                   b.section.size[1]) for b in self.bars.values()
                  if b.kind in ("beam", "column")]
        mine = []
        for b in self.free:
            whole = LineString(b.path).length
            at = 0.0
            for p, q in zip(b.path, b.path[1:]):
                to = at + math.dist(p, q)
                zs = [b.z[0] + (b.z[1] - b.z[0]) * u / whole
                      for u in (at, to)]
                mine.append((b, np.array((*p, zs[0])), np.array((*q, zs[1])),
                             b.section.size[1], [], at))
                at = to

        def joint(row, u, node) -> None:
            row[4].append((u, node))

        def near(point) -> str | None:
            """A joint already there, a hand away."""
            found = [n for r in mine for _u, n in r[4] if math.dist(
                self.nodes[n], point) < .15]
            return min(found, key=lambda n: math.dist(self.nodes[n], point),
                       default=None)
        for row in mine:
            b, p, q, h, _joints, _at = row
            for bar, c, d, k in others:
                gap, u, _v, on, to = _closest(p, q, c, d)
                if gap > (h + k) / 2 + REACH or _side_by_side(p, q, c, d):
                    continue
                # Its end nodes, when they are as near.
                end = min((c, d), key=lambda e: math.dist(e, to))
                to = end if math.dist(end, to) < .15 else to
                node = self.node(*to)
                self.landed.append(node)
                own = near(on)
                if own is None:
                    own = self.node(*on) if math.dist(on, to) > .02 else node
                if own != node:
                    self.stub(own, node)
                joint(row, u, own)
        for k, row in enumerate(mine):
            for other in mine[k + 1:]:
                gap, u, v, on, to = _closest(row[1], row[2], other[1],
                                             other[2])
                if gap <= (row[3] + other[3]) / 2 + REACH and not \
                        _side_by_side(row[1], row[2], other[1], other[2]):
                    middle = tuple((np.array(on) + np.array(to)) / 2)
                    node = near(middle) or self.node(*middle)
                    joint(row, u, node)
                    joint(other, v, node)
        st = Storey("bars", tr("Bars of frames and trusses"), max(
            max(b.z) for b in self.free), alone=True)
        self.storeys.append(st)
        for b, p, q, _h, joints, at in mine:
            long = float(np.linalg.norm(q - p))
            joints = sorted(dict((n, u) for u, n in joints).items(),
                            key=lambda j: j[1])
            joints = [(u, n) for n, u in joints]
            if not joints or joints[0][0] > .15:
                joints.insert(0, (0.0, self.node(*p)))
            if joints[-1][0] < long - .15:
                joints.append((long, self.node(*q)))
            flat = math.dist(p[:2], q[:2]) / long
            for (u, i), (v, j) in zip(joints, joints[1:]):
                if i != j and math.dist(self.nodes[i], self.nodes[j]) > .02:
                    self.bar(f"b{b.id}.{len(self.bars) + 1}", b.id, "beam", i,
                             j, (at + u * flat, at + v * flat), st.key,
                             b.section, b.section.size[0])
        taken = {b.mark for b in self.read.beams if b.mark}
        for b in self.free:
            bars = [r for r in self.bars.values() if r.piece == b.id]
            if bars:
                self._hold(b, bars)
                name = b.mark or self.number("T", taken)
                self.names[b.id] = name
                self.lines.append(Line(
                    name, st.key, [b.id], [r.id for r in bars],
                    [bars[0].i, *(r.j for r in bars)], ((b.id, 0),
                                                        (b.id, 1))))

    def floating(self) -> None:
        """What stands on nothing, once all that meets in space is joined."""
        tied = {n for m in self.members if m["kind"] == "stub"
                for n in (m["i"], m["j"])} | set(self.landed)
        for c, node, storey in self.hanging:
            if node not in tied:
                self.tell("floating", tr(
                    "{name} has nothing under it: no column, beam or "
                    "foundation", name=self._word(c)), [c.id], c.at, storey)

    def rigid_floors(self) -> None:
        for st in self.storeys:
            panels = [p for p in self.panels if p.storey == st.key]
            parts = sorted(_parts(unary_union([p.area for p in panels]).buffer(
                REACH)), key=lambda a: a.bounds) if panels and st.flat else []
            mine = [Plate(f"{st.key}/{k + 1}" if k else st.key, st.key,
                          f"{st.name} ({k + 1})" if len(parts) > 1
                          else st.name, st.z, part, st.alone,
                          f"{st.key}/{k + 1}" if k else st.key)
                    for k, part in enumerate(parts or [None])]
            self.plates += mine
            ids = [i for i, at in self.nodes.items()
                   if abs(at[2] - st.z) < SAME]
            on: dict = {}
            for plate in mine if parts and ids else ():
                there = shapely.contains_xy(plate.area, [
                    self.nodes[i][:2] for i in ids])
                nodes = [i for i, in_ in zip(ids, there) if in_]
                on.update(dict.fromkeys(nodes, plate.key))
                if len(nodes) > 1:
                    self._as_one(st, plate, nodes)
            self._places(st, mine, panels, on)

    def _as_one(self, st, plate: Plate, nodes: list) -> None:
        self.floors.append({"id": plate.key, "z": st.z, "nodes": nodes})
        x0, y0, x1, y1 = plate.area.bounds
        sides = sorted((x1 - x0, y1 - y0))
        if sides[1] > 3 * sides[0]:
            self.tell("floor-long", tr(
                "{storey}: over three times as long as wide, its slab may "
                "not hold as one plate in its plane (NBR 6118, 14.6.6.4)",
                storey=plate.name), (), None, st.key, TELLS)
        open_ = sum(Polygon(h).area for h in plate.area.interiors)
        part = open_ / (plate.area.area + open_)
        if part > OPEN:
            self.tell("floor-open", tr(
                "{storey}: {part} % of it is open; with large openings its "
                "slab may not hold as one plate in its plane (NBR 6118, "
                "14.6.6.4, which gives no number)", storey=plate.name,
                part=round(100 * part)), (), None, st.key, TELLS)

    def _places(self, st, mine: list, panels, on: dict) -> None:
        """Which plate of a storey each bar and panel is of, and which beams
        tie together."""
        def nearest(at) -> str:
            return mine[0].key if len(mine) == 1 else min(
                mine, key=lambda p: p.area.distance(at)).key
        for p in panels:
            self.where[p.id] = nearest(p.area.representative_point())
        plates = {p.key: p for p in mine}
        for b in self.bars.values():
            if b.storey != st.key:
                continue
            of = [on[n] for n in (b.j, b.i) if n in on]
            self.where[b.id] = of[0] if of else nearest(Point(b.b))
            if b.kind == "beam" and len({plates[k].tied for k in of}) > 1:
                one, two = (plates[k].tied for k in of)
                for p in mine:
                    p.tied = one if p.tied == two else p.tied

    def connected(self) -> None:
        """Every piece reaches a support through the others."""
        root = {i: i for i in self.nodes}

        def find(i):
            while root[i] != i:
                root[i] = root[root[i]]
                i = root[i]
            return i
        for m in self.members:
            root[find(m["i"])] = find(m["j"])
        ids = list(self.nodes)
        at = np.array([self.nodes[i] for i in ids]).reshape(-1, 3)
        for p in self.panels:
            if p.angle is not None:
                continue
            st = self.storey(p.storey)
            here = np.abs(at[:, 2] - st.height(at[:, 0], at[:, 1])) < SAME
            here &= shapely.contains_xy(p.area.buffer(SAME), at[:, :2])
            touch = [ids[k] for k in np.flatnonzero(here)]
            for i in touch[1:]:
                root[find(i)] = find(touch[0])
        # A node on a bar holds it, and is held by it.
        names = self.landed + [n for m in self.members if m["kind"] == "stub"
                               for n in (m["i"], m["j"])]
        tied = np.array([self.nodes[n] for n in names]).reshape(-1, 3)
        for b in self.bars.values():
            if b.kind != "rib" and len(tied):
                p, q = (np.array(self.nodes[n]) for n in (b.i, b.j))
                way = q - p
                u = np.clip((tied - p) @ way / (way @ way), 0, 1)
                on = np.linalg.norm(tied - p - u[:, None] * way, axis=1)
                for k in np.flatnonzero(on < .001):
                    root[find(names[k])] = find(b.i)
        for s in self.shells:
            line = LineString([s.a, s.b])
            touch = [ids[k] for k in np.flatnonzero(
                (at[:, 2] > s.z[0] - SAME) & (at[:, 2] < s.z[1] + SAME)
                & (shapely.distance(line, shapely.points(at[:, :2]))
                   < SAME))]
            for i in touch[1:]:
                root[find(i)] = find(touch[0])
        by: dict = defaultdict(list)
        for b in self.bars.values():
            if b.kind == "beam":
                by[b.storey].append(b)
        for b in self.bars.values():
            if b.kind == "rib":
                for i, end in ((b.i, b.a), (b.j, b.b)):
                    for o in by[b.storey]:
                        if _off(o.a, o.b, end) < .003:
                            root[find(i)] = find(o.i)
        good = {find(i) for i in self.supports}
        loose: dict = defaultdict(set)
        for b in self.bars.values():
            if find(b.i) not in good and b.kind != "rib":
                loose[find(b.i)].add(b.piece)
        for pieces in loose.values():
            first = min(pieces)
            at = next(b.a for b in self.bars.values() if b.piece == first)
            st = next(b.storey for b in self.bars.values()
                      if b.piece == first)
            named = [self.names.get(n, f"[{n}]") for n in sorted(pieces)]
            self.tell("loose", tr("Nothing holds {names}", names=", ".join(
                dict.fromkeys(named))), sorted(pieces), at, st)

    def storey(self, key: str) -> Storey:
        return next(s for s in self.storeys if s.key == key)


def _way(b: BeamPiece, end: int) -> complex:
    """Which way a beam goes out of its end."""
    p, q = (b.path[-1], b.path[-2]) if end else (b.path[0], b.path[1])
    way = complex(*p) - complex(*q)
    return way / abs(way)


def _numbered(stem: str, k: int) -> str:
    return f"{stem}{k:02d}" if stem[-1].isdigit() else f"{stem}{k}"


def _m(z: float) -> str:
    return localized(f"{z:+.2f} m")


def ribbed(system: dict, h: float, wide: float) -> tuple:
    """The area, the second moment and the width of the web of a width of a
    slab with ribs, ``h`` deep, as it is before it cracks."""
    top = max(system.get("topping") or 0.0, .02)
    web = min((system.get("rib") or .10) * wide / (system.get("spacing")
                                                   or wide), wide)
    parts = [(wide, top, h - top / 2), (web, h - top, (h - top) / 2)]
    a = sum(b * t for b, t, _y in parts)
    y = sum(b * t * c for b, t, c in parts) / a
    return a, sum(b * t ** 3 / 12 + b * t * (c - y) ** 2
                  for b, t, c in parts), web


def _tee(s: SlabPiece, wide: float) -> calc_read.Section:
    """A joist of a slab with the topping it carries."""
    e, h = s.concrete.ecs, s.thickness
    a, i, web = ribbed(s.system, h, wide)
    # No torsion goes from a joist to the beam (NBR 6118, 14.7.7).
    return calc_read.Section(e, e / 2.4, a, i, i, 1e-7, (
        a / 1.2, web * h / 1.2), 0.0, (wide, h))


def build(link, scene, criteria) -> Structure:
    """The structure of the document as it is now."""
    from core import calc_criteria, calc_quake, calc_wind
    from core.calc_carry import Carry
    kept, hand = calc_loads.uses(scene), calc_loads.by_hand(scene)
    held = {**{k: {} for k in ("beams", "columns", "slabs")},
            **(calc_store.section(scene, "restraints") or {})}
    read = calc_read.read(link, criteria, kept["walls"], held["slabs"])
    make = _Make(read, scene, kept, hand, held)
    make.naming = criteria["names"]
    make.wind, make.sway = (calc_wind.said(scene, k) for k in ("wind",
                                                               "sway"))
    make.quake = calc_quake.said(scene)
    make.find_storeys()
    make.find_columns()
    for st in make.storeys:
        make.find_beams(st)
        make.find_panels(st)
    calc_shells.stand(make)
    make.tie()
    make.in_space()
    make.floating()
    make.rigid_floors()
    make.prop()
    for n, why in read.left:
        make.tell("left", tr("[{n}] is not in the calculation: {why}", n=n,
                             why=why), [n], weight=TELLS if (
                                 link.project["elements"][str(n)]["category"]
                                 in ("stair", "ramp")) else STOPS)
    if make.no_ground:
        make.tell("no-foundation", tr(
            "{n} columns with no foundation drawn: taken as held at their "
            "foot", n=len(make.no_ground)), make.no_ground, weight=TELLS)
    for kind, ids in read.aside.items():
        make.tell("aside", tr(
            "{n} railings weigh and are not counted: say it with the use of "
            "the balcony, or by hand", n=len(ids)) if kind == "railing" else
            tr("{n} ceilings weigh and are not counted: say it as what is "
               "under the slab", n=len(ids)), ids, weight=TELLS)
    if not make.supports:
        make.tell("no-support", tr("Nothing holds the structure: draw its "
                                   "columns down to the ground"))
    make.connected()
    carry = Carry(make)
    carry.all()
    calc_shells.push(make, carry, calc_criteria.soil(scene))
    make.problems = sorted((replace(p, text=make.said(p.text))
                            for p in make.problems),
                           key=lambda p: p.weight != STOPS)
    return Structure(
        carry.model(criteria), list(make.cases.values()), make.storeys,
        make.lines, make.panels, make.stacks, make.bars, make.nodes,
        make.problems, carry.table(), tuple(make.on_ground), read,
        carry.hits, carry.sideways.report, make.sway, make.plates,
        make.where, frozenset(make.propped), make.shells, make.feet,
        held, make.walls_take, carry.over, kept, hand,
        carry.on, dict(carry.stands), carry.by)


def now(scene) -> Structure | None:
    """The structure of the document, read again only when something it hangs
    on has changed; None while the criteria are not confirmed."""
    from core import calc_criteria, levels
    link, criteria = scene.bim, calc_criteria.of(scene)
    if criteria is None:
        return None
    data = {k: v for k, v in scene.plugin_data[calc_store.KEY].items()
            if k in ("criteria", "uses", "loads", "restraints", "wind",
                     "sway", "quake")}
    soil = calc_criteria.soil(scene)      # what pushes the walls
    data["soil"] = [soil.get(k) for k in ("weight", "angle", "water")]
    key = (link.project["revision"], link.phase, len(link.shown), json.dumps(
        [data, levels.items_of(scene)], sort_keys=True))
    if link.structure[0] != key:
        link.structure = (key, build(link, scene, criteria))
    return link.structure[1]


#: What the analysis says of a structure it will not take, by its word.
REFUSALS = {
    "loose": "Something moves freely: {about}",
    "unstable": "It does not stand: {about}",
    "unbalanced": "The reactions do not add up to the loads: {about}",
    "slab-over": "Two slabs lie on one another: {about}",
    "slab-crossed": "The outline of a slab crosses itself: {about}",
    "slab-hole": "A hole goes out of its slab: {about}",
    "slab-bent": "A slab is not flat: {about}",
    "load-off-slab": "A load falls out of the slab it is on: {about}",
    "member-short": "A bar is too short: {about}"}


def at_once(model: dict) -> dict:
    """The model with nothing built floor by floor."""
    return {**model, "analyses": [{**a, "sets": [
        {k: v for k, v in x.items() if k != "staged"} for x in a["sets"]]}
        for a in model["analyses"]]}


def alone(model: dict, analysis: str) -> dict:
    """The model with one of its analyses, without its periods."""
    return {**model, "analyses": [
        {k: v for k, v in a.items() if k != "periods"}
        for a in model["analyses"] if a["id"] == analysis]}


def meant(s: Structure, about: str) -> tuple:
    """The pieces the analysis names, by their names and by their numbers."""
    names, pieces, said = s.names(), [], []
    cases = {c.id: c.name for c in s.cases}
    panels = {p.id: p for p in s.panels}
    for word in about.replace(",", " ").split():
        if word in s.bars:
            pieces.append(s.bars[word].piece)
            said.append(names.get(pieces[-1], word))
        elif word in panels:
            pieces.append(panels[word].piece)
            said.append(panels[word].name)
        elif word in cases:
            said.append(cases[word])
        elif word in s.nodes:
            on = [b.piece for b in s.bars.values() if word in (b.i, b.j)]
            pieces += on
            said += [names.get(n, f"[{n}]") for n in on]
    return ", ".join(dict.fromkeys(said)) or about, list(
        dict.fromkeys(pieces))


def refused(s: Structure, why) -> tuple:
    """What the analysis said of the structure, in words, and the pieces it is
    about."""
    about, pieces = meant(s, why.about)
    return tr(REFUSALS.get(
        why.code, "The analysis will not take it: {about}"),
        about=about), pieces


def tried(s: Structure, calc) -> dict:
    """The structure analysed under each of its loads by itself: what was put
    on it and what its supports gave back, kN, by case. ``wrong`` says why it
    would not be, with the ``pieces`` it is about."""
    from core.calc_engine import CalcRefused
    try:
        got = calc.analyse(alone(at_once(s.model), "cases"))
    except CalcRefused as why:
        text, pieces = refused(s, why)
        return {"wrong": text, "pieces": pieces}
    sets = got["analyses"][0]["sets"]
    return {"wrong": "", "pieces": [], "cases": {
        r["id"]: (round(-r["applied"][2], 6) + 0.0, round(
            r["reacted"][2], 6) + 0.0) for r in sets
        if r["id"] in {c.id for c in s.cases}}}


def write_names(s: Structure):
    """The step that writes the names in the drawing, as the marks of the
    pieces; a slab over many panels has none of its own."""
    from core.bim_link import BimCommand
    many = {p.piece for p in s.panels if sum(
        q.piece == p.piece for q in s.panels) > 1}
    names = {n: name for n, name in s.names().items() if n not in many}

    def work(link, _scene):
        rows = link.project["elements"]
        for n, name in names.items():
            if str(n) in rows and rows[str(n)]["mark"] != name:
                link.run("element_set", id=n, mark=name)
        return names
    return BimCommand(work)


def split_slabs(s: Structure, scene):
    """The step that makes a slab over many panels one slab for each, so that
    each has its own kind, way and name; None when there is none."""
    from core.storeys import _Step
    from core.bim_link import BimCommand
    storeys = {st.key: st for st in s.storeys}
    plan = {}
    for piece in dict.fromkeys(p.piece for p in s.panels):
        mine = [p for p in s.panels if p.piece == piece]
        if len(mine) < 2 or not storeys[mine[0].storey].flat:
            continue
        axes = []
        for b in s.bars.values():
            if b.storey == mine[0].storey and b.kind == "beam":
                way = (complex(*b.b) - complex(*b.a)) / b.length
                p, q = (complex(*b.a) - way * .6, complex(*b.b) + way * .6)
                axes.append(LineString([(p.real, p.imag), (q.real, q.imag)]))
        solid = Polygon(mine[0].slab.outline.exterior)
        parts = [g for g in polygonize(unary_union([solid.exterior, *axes]))
                 if solid.contains(g.representative_point())]
        cores = [[p.area] for p in mine]
        for g in parts:                   # the strip past the axes, too
            near = max(range(len(mine)), key=lambda k: (
                g.intersection(mine[k].area).area, g.buffer(.01).intersection(
                    mine[k].area).area))
            cores[near].append(g)
        whole = [unary_union(c).intersection(solid).buffer(
            .002, join_style="mitre").buffer(-.002, join_style="mitre")
            for c in cores]
        rings = [max(_parts(w), key=lambda g: g.area) for w in whole]
        holes = scene.bim.query("element_get", id=piece)["params"].get(
            "openings") or ()
        plan[piece] = [(
            [list(c[:2]) for c in r.exterior.simplify(.002).coords[:-1]],
            [[list(c[:2]) for c in h] for h in holes
             if r.contains(Polygon(h).representative_point())]) for r in
            rings]
    if not plan:
        return None

    def work(link, _scene):
        out = {}
        for piece, rings in plan.items():
            own = link.query("element_get", id=piece)
            params = own["params"]
            made = []
            for ring, holes in rings:
                n = link.run("floor_create", boundary=ring, openings=holes,
                             level=own["level"]["id"],
                             offset=params["height_offset"],
                             structural=params.get("structural", True),
                             type=own["type"]["id"], **(
                                 {"span": params["span_deg"]} if params.get(
                                     "span_deg") is not None else {}))["id"]
                made.append(n)
            link.run("elements_delete", ids=[piece])
            out[piece] = made
        return out

    def after(scene, made):
        kept = {k: json.loads(json.dumps(calc_store.section(scene, k) or {}))
                for k in ("uses", "restraints", "criteria")}
        for table in (kept["uses"].get("slabs"),
                      kept["restraints"].get("slabs"),
                      kept["criteria"].get("pieces")):
            for piece, new in made.items():
                said = (table or {}).pop(str(piece), None)
                if said is not None:
                    table.update({str(n): said for n in new})
        return calc_store.set_sections(scene, **{
            k: v or None for k, v in kept.items()})
    return _Step(BimCommand(work), after)


def keep_held(scene, where: str, key, **change):
    """The step that keeps how a piece is held: of ``beams`` the ends ``0``
    and ``1`` (``half`` or ``hinged``) and the ``wall`` they lie on all along
    (``turns`` or ``fixed``), of ``columns`` the ``base``
    (:data:`HELD`), how much their ``foot`` and their ``top`` are held (0 to
    1) and their buckling lengths over their heights (``length``, across the
    width and the depth), of ``slabs`` what they go in ``as`` (``slab``, on the
    ``ground``, or only the ``weight`` of), whether their ``edges`` are
    ``hinged`` and whether their joists ``cantilever`` (None: as the program
    has it), which way the bars of a solid one run (``turn``, degrees) and how
    much of its stiffness it keeps for its sag (``stiff``), and of the
    ``floors``, by level, whether one goes up ``with_next``."""
    if where not in ("beams", "columns", "slabs", "walls", "stairs",
                     "floors"):
        raise KeyError(where)
    kept = dict(calc_store.section(scene, "restraints") or {})
    own = {**((kept.get(where) or {}).get(str(key)) or {}), **change}
    own = {k: v for k, v in own.items() if v is not None}
    of = {k: v for k, v in (kept.get(where) or {}).items() if k != str(key)}
    if own:
        of[str(key)] = own
    kept[where] = of
    kept = {k: v for k, v in kept.items() if v}
    return calc_store.set_sections(scene, restraints=kept or None)

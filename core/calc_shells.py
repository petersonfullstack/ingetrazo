# SPDX-License-Identifier: GPL-3.0-or-later
"""The concrete walls of the structure: those of a basement, of a tank, of a
lift. Each goes in the analysis as a plate that stands, from its base to its
top, tied to the slabs, beams and columns at every storey, and takes what the
earth and the water push it with. Used by :mod:`core.calc_model`; what they
ask for is in :mod:`core.calc_walls`."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
from shapely.geometry import LineString, Point

from core.calc_read import BeamPiece, rectangle
from core.i18n import tr
from core.nbr6120 import CONCRETE, WATER

#: Between the supports of the foot of a wall, m: no more than what the
#: analysis cuts it in, or what is between two hangs.
STEP = .25
#: How deep the strip on top of a wall is that takes the slabs, m.
CROWN = .20


@dataclass
class Shell:
    """A straight stretch of a concrete wall."""

    id: str
    piece: int
    a: tuple
    b: tuple
    #: Its foot and its top.
    z: tuple
    thickness: float
    concrete: object
    #: Its openings: ``(from, to)`` along it and in height.
    holes: list = field(default_factory=list)
    #: Where it begins along its wall.
    start: float = 0.0
    name: str = ""
    #: The storey its weight is counted with.
    storey: str = ""
    #: What is said to push it, for its report.
    against: list = field(default_factory=list)

    @property
    def long(self) -> float:
        return math.dist(self.a, self.b)

    @property
    def way(self) -> np.ndarray:
        return (np.array(self.b) - self.a) / self.long

    @property
    def left(self) -> np.ndarray:
        """Out of its left face, which is its outer one."""
        return np.array((-self.way[1], self.way[0]))

    @property
    def weight(self) -> float:
        """kN."""
        gone = sum((u1 - u0) * (z1 - z0) for (u0, u1), (z0, z1) in self.holes)
        return (self.long * (self.z[1] - self.z[0]) - gone) \
            * self.thickness * CONCRETE

    @property
    def pulled(self) -> float:
        """1 when what a positive moment pulls is its left face, -1 when it
        is the right one: the engine looks at a plate from the side of the
        greater x and y."""
        return 1.0 if -float(self.left.sum()) >= 0 else -1.0

    def at(self, u: float, z: float) -> list:
        p = np.array(self.a) + self.way * u
        return [round(float(p[0]), 6), round(float(p[1]), 6), round(z, 6)]

    def row(self) -> dict:
        """As the analysis has it, its x along it."""
        return {"id": self.id, "outline": [
            self.at(u, z) for u, z in ((0, self.z[0]), (self.long, self.z[0]),
                                       (self.long, self.z[1]),
                                       (0, self.z[1]))],
            "holes": [[self.at(u, z) for u, z in (
                (u0, z0), (u1, z0), (u1, z1), (u0, z1))]
                for (u0, u1), (z0, z1) in self.holes],
            "t": self.thickness, "e": self.concrete.ecs, "nu": .2,
            "weight": CONCRETE, "wall": True,
            "axis": [float(self.way[0]), float(self.way[1]), 0.0]}


def _here(make, w, st) -> bool:
    """Whether a wall goes through a storey or ends at it, or begins there as
    the wall of a tank does: from column to column, or to another such wall,
    the floor hangs from it."""
    if not st.flat or st.low - .05 > w.z[1]:
        return False
    if w.z[0] + .30 < st.high + .05:
        return True
    if abs(w.z[0] - st.z) > .30 or st.z < make.lowest + .60:
        return False
    held = [c.outline().buffer(.05) for c in make.read.columns
            if c.z[0] - .10 < st.z <= c.z[1] + .10] + [
                LineString(o.path).buffer(o.thickness / 2)
                for o in make.read.shells if o is not w
                and abs(o.z[0] - w.z[0]) < .05]
    return all(any(g.contains(Point(p)) for g in held)
               for p in (w.path[0], w.path[-1]))


def _beside(w, beam) -> list:
    """The parts of a wall a beam runs along, as strips in plan."""
    near = (beam.section.size[0] + w.thickness) / 2 - .01
    out = []
    for a, b in zip(w.path, w.path[1:]):
        way = complex(*b) - complex(*a)
        for c, d in zip(beam.path, beam.path[1:]):
            other = complex(*d) - complex(*c)
            if abs((way.conjugate() * other).imag) < .14 * abs(way) * abs(
                    other):
                strip = LineString([c, d]).buffer(near, cap_style="flat")
                if strip.intersection(LineString([a, b])).length > .30:
                    out.append(strip)
    return out


def crowns(make, st) -> list[BeamPiece]:
    """At a storey a concrete wall goes through or ends at, what holds the
    slabs: a strip of it, but where a beam runs over it."""
    out = []
    for w in make.read.shells:
        if not _here(make, w, st):
            continue
        section = replace(rectangle(w.thickness, CROWN, w.concrete),
                          weight=0.0)
        gone = [g for b in st.beams for g in _beside(w, b)]
        for a, b in zip(w.path, w.path[1:]):
            left = LineString([a, b])
            for o in gone:
                left = left.difference(o)
            for g in getattr(left, "geoms", (left,)):
                if g.length > .10:
                    out.append(BeamPiece(
                        w.id, [g.coords[0], g.coords[-1]], (st.z, st.z),
                        section))
    return out


def over(make, st, beam) -> bool:
    """Whether a beam runs along a concrete wall under it."""
    return any(_here(make, w, st) and _beside(w, beam)
               for w in make.read.shells)


def tie(make, st, made: dict) -> None:
    """The beams that run over a wall are tied to it all along."""
    for w in make.read.shells:
        if not _here(make, w, st):
            continue
        line = LineString(w.path)
        for beam in st.beams:
            strips = _beside(w, beam)
            for i in {i for bar in made[beam.id] for i in (bar.i, bar.j)} \
                    if strips else ():
                p = Point(make.nodes[i][:2])
                if any(g.buffer(.02).contains(line.interpolate(
                        line.project(p))) for g in strips):
                    q = line.interpolate(line.project(p))
                    make.stub(i, make.node(q.x, q.y, st.z))


def stand(make) -> None:
    """The walls as plates, from storey to storey, with their openings and
    what holds their feet."""
    for w in make.read.shells:
        z0, z1 = w.z
        for st in make.storeys:
            if st.flat:
                if st.low - .05 <= z1 <= st.high + .05:
                    z1 = st.z
                if st.low - .05 <= z0 <= st.high + .05 and z0 > \
                        make.lowest + .10:
                    z0 = st.z
        start = 0.0
        for k, (a, b) in enumerate(zip(w.path, w.path[1:])):
            long = math.dist(a, b)
            if long < .05 or z1 - z0 < .20:
                continue
            holes = []
            for u, wide, low, high in w.holes:
                u0, u1 = (max(u - wide / 2 - start, 0.0),
                          min(u + wide / 2 - start, long))
                h0, h1 = max(w.z[0] + low, z0), min(w.z[0] + high, z1)
                if u1 - u0 > .05 and h1 - h0 > .05:
                    holes.append(((u0, u1), (h0, h1)))
            shell = Shell(f"w{w.id}.{k + 1}", w.id, tuple(a), tuple(b),
                          (z0, z1), w.thickness, w.concrete, holes, start,
                          make.names.get(w.id, ""))
            start += long
            make.shells.append(_open(shell))
    bare = [s.piece for s in make.shells if _foot(make, s)]
    if bare:
        make.tell("no-foundation", tr(
            "{n} concrete walls with no foundation drawn: taken as held at "
            "their foot", n=len(set(bare))), tuple(dict.fromkeys(bare)),
            weight="tells")


def _open(s: Shell) -> Shell:
    """An opening down to the foot or out at an end is kept off the edge: the
    analysis takes holes, not notches."""
    kept = []
    for (u0, u1), (z0, z1) in s.holes:
        u0, u1 = max(u0, .05), min(u1, s.long - .05)
        z0, z1 = max(z0, s.z[0] + .05), min(z1, s.z[1] - .05)
        if u1 - u0 > .10 and z1 - z0 > .10:
            kept.append(((u0, u1), (z0, z1)))
    s.holes = kept
    return s


def _foot(make, s: Shell) -> bool:
    """What holds a wall where it stands: the ground, unless it is on another
    wall, a beam or a slab. Whether no foundation is drawn under it."""
    middle = s.at(s.long / 2, s.z[0])
    for o in make.shells:
        if o is not s and o.z[0] < s.z[0] - .10 and o.z[1] >= s.z[0] - .01 \
                and LineString([o.a, o.b]).distance(Point(middle)) < .02:
            return False
    ground = any(g.outline.buffer(.05).contains(Point(middle[:2])) and abs(
        g.top - s.z[0]) < .60 for g in make.read.ground)
    if s.z[0] > make.lowest + .60 and not ground:
        return False
    fixed = (make.held.get("walls", {}).get(str(s.piece)) or {}).get(
        "base") != "pinned"
    n = max(math.ceil(s.long / STEP - 1e-6), 1)
    for k in range(n + 1):
        node = make.node(*s.at(s.long * k / n, s.z[0]))
        if node not in make.supports:
            make.supports[node] = [True, True, True, fixed, fixed, True]
        make.feet.setdefault(node, s.id)
    return not ground


def pushed(w: dict, soil: dict, ground: float, rest: bool) -> list[dict]:
    """What the earth and the water push a wall with, as the loads of the
    analysis: ``q`` at a height and ``more`` for each metre under it. ``w``
    is what is said of it: the ``ground`` against it, the ``load`` on it."""
    out = []
    top = w.get("ground", ground)
    turn = math.radians(soil["angle"])
    # Held at its top it does not give way: the earth at rest (1 - sin φ);
    # free, the active one of Rankine.
    k = 1 - math.sin(turn) if rest else math.tan(
        math.pi / 4 - turn / 2) ** 2
    out.append({"top": top, "q": k * w.get("load", 0.0), "more": k * soil[
        "weight"]})
    if soil.get("water") is not None:
        # Under water the earth weighs less, and the water pushes whole.
        out.append({"top": ground - soil["water"], "q": 0.0,
                    "more": WATER * (1 - k)})
    return out


def push(make, carry, soil: dict) -> None:
    """The cases of what is against the walls."""
    ground = _ground(make)
    said = make.held.get("walls", {})
    names = {"earth": tr("Earth and water against the walls"),
             "liquid": tr("Water inside")}
    missing = []
    for s in make.shells:
        own = said.get(str(s.piece)) or {}
        for kind in ("earth", "liquid"):
            side = own.get(kind)
            if side not in ("left", "right"):
                continue
            if kind == "earth" and not (soil.get("weight")
                                        and soil.get("angle")):
                missing.append(s.piece)
                continue
            way = -s.left if side == "left" else s.left
            if kind == "earth":
                rest = held_on_top(make, s)
                loads = pushed(own, soil, ground, rest)
            else:
                loads = [{"top": own.get("level", s.z[1]), "q": 0.0,
                          "more": WATER}]
            carry.case(kind, names[kind], nature="use", action=kind,
                       psi=(1.0, 1.0, 1.0))
            s.against.append({"kind": kind, "side": side, "loads": loads, **(
                {"rest": rest, "soil": soil, "load": own.get("load", 0.0)}
                if kind == "earth" else {})})
            for load in loads:
                carry.put(kind, {"type": "push", "slab": s.id, "dir": [
                    float(way[0]), float(way[1]), 0.0], **load})
    if missing:
        make.tell("earth", tr(
            "Say the weight and the friction of the earth against the walls: "
            "Calculation › Project Criteria › Foundation soil"),
            tuple(dict.fromkeys(missing)))
    silent = [s.piece for s in make.shells if s.z[0] < ground - .50 and not (
        said.get(str(s.piece)) or {}).keys() & {"earth", "liquid", "none"}]
    if silent:
        make.tell("earth-side", tr(
            "{n} concrete walls go under the ground: say on which side the "
            "earth is", n=len(set(silent))), tuple(dict.fromkeys(silent)),
            weight="tells")


def holding(make, s: Shell) -> list[float]:
    """The heights of the slabs that hold a wall."""
    line = LineString([s.a, s.b]).buffer(.05)
    return [st.z for st in make.storeys if st.flat and s.z[0] - .05 < st.z
            < s.z[1] + .05 and any(p.storey == st.key and p.area.intersects(
                line) for p in make.panels)]


def held_on_top(make, s: Shell) -> bool:
    """Whether a storey holds the top of a wall."""
    return any(abs(z - s.z[1]) < .05 for z in holding(make, s))


def _ground(make) -> float:
    """The height of the ground: 0 when something goes under it."""
    low = min([make.lowest, *(s.z[0] for s in make.shells)])
    return 0.0 if low < 0 else low

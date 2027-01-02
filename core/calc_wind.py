# SPDX-License-Identifier: GPL-3.0-or-later
"""What pushes a structure sideways or is imposed on it, put on it as cases:
the wind of NBR 6123 (on its floors as a whole, on the columns and the roof of
a shed), its being out of plumb (NBR 6118, 11.3.3.4.1), supports that move,
temperature and shrinkage. What the user decides is kept in the document
(sections ``wind`` and ``sway`` of :mod:`core.calc_store`); until the wind is
said there is none, and that is told. Used by :class:`core.calc_carry.Carry`.
kN, m."""
from __future__ import annotations

import cmath
import copy
import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box

from core import calc_store
from core import nbr6123 as code
from core.i18n import tr
from core.units import localized

#: What is said of the wind. ``speed``: V0, m/s, off the map of the code; 0
#: for a structure no wind reaches. ``turn``, ``base``, ``size``, ``drag`` and
#: ``width`` (by level) are found when they are None; ``s1`` takes the place
#: of ``ground``; ``walls``: whether walls of concrete take what pushes it
#: sideways, for how long it takes to swing. ``s1s`` and ``drags``: S1 and
#: the drag of one of the :data:`WAYS` alone, over the others.
WIND = {"speed": None, "category": 4, "group": 3, "ground": "flat",
        "angle": 0.0, "drop": 0.0, "s1": None, "rough": False,
        "neighbours": False, "gap": None, "walls": False, "turn": None, "base": None,
        "above": 0.0, "size": None, "drag": [None, None], "width": {},
        "inside": "four", "inside_own": [-.3, 0.0], "rub": .04, "roofs": {},
        "off": {}, "s1s": [None] * 4, "drags": [None] * 4}
#: And of the rest: whether it is out of ``tilt``; how the ``second`` order
#: is taken (``auto``: by γz or α; ``always``: with P-Δ); whether as in 15.3.1
#: (``gf3``); the temperature over and under the mean, °C; ``shrink``; and how
#: far down the foot of each column goes, m.
SWAY = {"tilt": True, "second": "auto", "gf3": False, "rise": 0.0,
        "fall": 0.0, "shrink": False, "settle": {}}
#: NBR 6118, 11.3.3.1 and 8.2.3; NBR 8800, 4.5.2.9.
SHRINK, WARM, WARM_STEEL = -15e-5, 1e-5, 1.2e-5
#: The four ways it blows, along the axes of the building.
WAYS = ("+X", "−X", "+Y", "−Y")
#: The least and the most the columns are out of plumb, and what a structure
#: of steel is (NBR 8800, 4.10.7.1.1).
LEAST, MOST, STEEL = 1 / 300, 1 / 200, .003
#: The natures of the cases that are not of weights.
SIDEWAYS, IMPOSED = ("wind", "tilt", "quake"), ("heat", "set")
#: Before the name of a case: as it is in the first order, of the whole
#: section and with nothing beside it, for the service.
PLAIN = "plain|"
#: A structure that swings slower than this has to be looked at with the
#: gusts (NBR 6123, 4.1 and section 9), s.
SLOW = 1.0


class Refused(ValueError):
    """What the code does not allow, said to the user."""


def said(scene, section: str) -> dict:
    """What the document says, over what is taken when it says nothing."""
    plain = WIND if section == "wind" else SWAY
    return {**copy.deepcopy(plain), **(calc_store.section(scene, section)
                                       or {})}


def keep(scene, section: str, **change):
    """The step that keeps ``change``."""
    now = {**said(scene, section), **change}
    if section == "wind":
        v = now["speed"]
        if v and not 20 <= v <= 60:
            raise Refused(tr("The basic speed goes from 30 to 50 m/s on the "
                             "map (NBR 6123, Figure 1): {v} m/s is not one",
                             v=localized(f"{v:g}")))
    plain = WIND if section == "wind" else SWAY
    kept = {k: v for k, v in now.items() if v != plain.get(k)}
    if section == "wind" and now["speed"] is not None:
        kept["speed"] = now["speed"]
    return calc_store.set_sections(scene, **{section: kept or None})


@dataclass
class Level:
    """A floor the wind pushes as one."""

    key: str
    name: str
    #: What its width is kept by: the level of the document, and which of the
    #: floors on it.
    level: str
    z: float
    #: Its plan along the axes of the building: x0, y0, x1, y1.
    plan: tuple
    #: The band of the face that comes to it.
    low: float = 0.0
    high: float = 0.0
    #: By way: the pressure at its height, kN/m², the force, kN, and where
    #: across the wind it is.
    q: list = field(default_factory=list)
    force: list = field(default_factory=list)
    #: The same by each of the :data:`WAYS`, which may have a wind of its own.
    forces: list = field(default_factory=lambda: [0.0] * 4)
    middle: list = field(default_factory=list)


@dataclass
class Block:
    """Floors the wind takes as one building."""

    plan: tuple
    high: float
    size: list = field(default_factory=lambda: ["A", "A"])
    drag: list = field(default_factory=lambda: [0.0, 0.0])
    #: The figure of the code the drag is off.
    figure: list = field(default_factory=lambda: [4, 4])

    @property
    def sides(self) -> tuple:
        x0, y0, x1, y1 = self.plan
        return x1 - x0, y1 - y0


@dataclass
class Report:
    """How the wind was worked out, for the user to see."""

    turn: float = 0.0
    base: float = 0.0
    high: float = 0.0
    #: The buildings, the one with the largest face first; what follows is of
    #: it, along X and along Y.
    blocks: list = field(default_factory=list)
    sides: tuple = (0.0, 0.0)
    size: list = field(default_factory=lambda: ["A", "A"])
    drag: list = field(default_factory=lambda: [0.0, 0.0])
    figure: list = field(default_factory=lambda: [4, 4])
    s3: float = 1.0
    floors: list = field(default_factory=list)
    #: Rows of the walls and of the roofs of a shed: ``(case, part, Ce, Ci,
    #: kN/m²)``.
    faces: list = field(default_factory=list)
    #: By axis: the moments at the base of the wind and of being out of
    #: plumb, kNm, how much out of plumb, and which counts (``wind``,
    #: ``tilt``, ``both``, or ``apart``: each in combinations of its own).
    plumb: list = field(default_factory=list)
    #: ``{case: kNm at the base}``.
    base_moment: dict = field(default_factory=dict)
    #: ``{case of the wind: what is out of plumb with it}``.
    beside: dict = field(default_factory=dict)
    #: How long it takes to swing by its height (Table 31), s.
    period: float = 0.0
    #: How the earthquake was worked out (:class:`core.calc_quake.Report`).
    quake: object = None


def downwards(nodes, members, slabs, cases):
    """Every weight and load of the ``cases`` that goes down: ``(case, bar
    or slab it is on, kN, (x, y))``."""
    bars = {m["id"]: m for m in members}
    flat = {}
    for row in slabs:
        ring = np.array(row["outline"])
        holes = [np.array(h) for h in row["holes"]]
        flat[row["id"]] = (_area(ring) - sum(map(_area, holes)), ring[
            :, :2].mean(0) if row.get("wall") else Polygon(
            [p[:2] for p in row["outline"]], [
                [p[:2] for p in h] for h in row["holes"]]).centroid.coords[0])

    def at(m, u: float) -> tuple:
        p, q = nodes[m["i"]], nodes[m["j"]]
        t = u / math.dist(p, q)
        return p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
    for case in cases:
        i = case["id"]
        for x in case["loads"]:
            kind = x["type"]
            if kind == "weight":
                for m in members:
                    if m.get("weight"):
                        long = math.dist(nodes[m["i"]], nodes[m["j"]])
                        yield (i, m["id"], x["factor"] * m["weight"] * m["a"]
                               * long, at(m, long / 2))
                for row in slabs:
                    area, middle = flat[row["id"]]
                    yield (i, row["id"], x["factor"] * row["weight"]
                           * row["t"] * area, middle)
            elif kind == "line":
                a, b = x["from"], x["to"]
                yield (i, x["member"], -sum(x["q"]) / 2 * (b - a)
                       * x["dir"][2], at(bars[x["member"]], (a + b) / 2))
            elif kind == "point":
                yield (i, x["member"], -x["f"][2], at(bars[x["member"]],
                                                      x["at"]))
            elif kind == "area":
                area, middle = flat[x["slab"]]
                yield i, x["slab"], -x["q"][2] * area, middle
            elif kind == "strip":
                yield (i, x["slabs"][0], -sum(f[2] for f in x["f"]) / 2
                       * math.dist(x["from"], x["to"]), tuple(
                           (p + q) / 2 for p, q in zip(x["from"], x["to"])))
            elif kind == "patch":
                ring = Polygon(x["outline"])
                yield (i, x["slabs"][0], -x["q"][2] * ring.area,
                       ring.centroid.coords[0])
            elif kind == "spot":
                yield i, x["slabs"][0], -x["f"][2], tuple(x["at"])


def gathered(nodes, members, slabs, cases, where: dict) -> dict:
    """What goes down on each plate, as it is, and where its middle is:
    ``{plate: (kN, x, y)}``."""
    out: dict = {}
    for _case, on, kn, (x, y) in downwards(nodes, members, slabs, cases):
        n, sx, sy = out.get(where.get(on, ""), (0.0, 0.0, 0.0))
        out[where.get(on, "")] = n + kn, sx + kn * x, sy + kn * y
    return {k: (n, sx / n, sy / n) for k, (n, sx, sy) in out.items()
            if abs(n) > 1e-6}


def _area(ring) -> float:
    """Of a flat ring in space."""
    a = ring - ring[0]
    return float(np.linalg.norm(np.cross(a[:-1], a[1:]).sum(0)) / 2)


class Sideways:
    """The cases of one structure, put on its loads."""

    def __init__(self, carry, wind: dict, sway: dict) -> None:
        self.carry, self.make = carry, carry.make
        self.wind, self.sway = wind, sway
        self.report = Report()
        make = self.make
        self.floors = {f["id"] for f in make.floors if len(f["nodes"]) > 1}
        feet = [make.nodes[n][2] for n in make.supports]
        self.foot = min(feet, default=0.0)
        self.storeys = {st.key: st for st in make.storeys}
        top = max((p.z for p in make.plates), default=self.foot)
        self.report.base = wind["base"] if wind["base"] is not None else (
            0.0 if self.foot < 0 < top else self.foot)
        turn = wind["turn"]
        self.turn = self._facing() if turn is None else math.radians(turn)
        self.report.turn = math.degrees(self.turn)
        self.axis = cmath.exp(1j * self.turn)
        self.over: dict = {}
        self._blocks()
        self.levels = sorted((p for p in make.plates if p.key in self.floors
                              and p.z > self.foot + .30), key=lambda p: p.z)

    # ---- the building --------------------------------------------------------------------
    def _facing(self) -> float:
        """The way its longest sides run, from -45° to 45°."""
        at = [b for bar in self.make.bars.values() if bar.kind == "beam"
              for b in (bar.a, bar.b)] or [
                  self.make.nodes[n][:2] for n in self.make.supports]
        ring = MultiPoint(at).minimum_rotated_rectangle if at else None
        if ring is None or ring.geom_type != "Polygon":
            return 0.0
        p, q = ring.exterior.coords[:2]
        turn = math.degrees(cmath.phase(complex(*q) - complex(*p)))
        turn = (turn + 45) % 90 - 45
        return math.radians(turn) if abs(turn) > .5 else 0.0

    def own(self, p) -> complex:
        """A place along the axes of the building."""
        return complex(*p[:2]) * self.axis.conjugate()

    def plan(self, shapes) -> tuple | None:
        pts = [self.own(c) for s in shapes for c in s]
        if not pts:
            return None
        return (min(p.real for p in pts), min(p.imag for p in pts),
                max(p.real for p in pts), max(p.imag for p in pts))

    def turned(self, plan: tuple):
        """A plan along the axes of the building, in the drawing."""
        return Polygon([((complex(*c) * self.axis).real, (
            complex(*c) * self.axis).imag) for c in box(
                *plan).exterior.coords])

    def _shapes(self, plate) -> list:
        """The slabs and the beams of a plate."""
        st = self.storeys[plate.storey]
        only = sum(p.storey == plate.storey for p in self.make.plates) == 1
        if only:
            return [s.outline.exterior.coords for s in st.slabs] + [
                b.path for b in st.beams]
        # What ties two of them is of neither.
        around = [p.area.buffer(.10) for p in self.make.plates
                  if p.storey == plate.storey and p is not plate]
        return [s.outline.exterior.coords for s in st.slabs
                if s.outline.representative_point().within(plate.area)] + [
                    (b.a, b.b) for b in self.make.bars.values()
                    if b.kind == "beam"
                    and self.make.where.get(b.id) == plate.key
                    and not any(LineString([b.a, b.b]).intersects(o)
                                for o in around)]

    def _blocks(self) -> None:
        """Which plates are of one building: those over one another, over the
        ground, and those of a storey that beams tie."""
        plates = [p for p in self.make.plates if not p.alone]
        hulls = {}
        for p in plates:
            pts = [c[:2] for s in self._shapes(p) for c in s]
            hull = p.area or (MultiPoint(pts).convex_hull if pts else None)
            hulls[p.key] = hull if hull is not None and hull.area > 0 \
                else Polygon()
        of = {p.key: p.key for p in plates}

        def join(p, r) -> None:
            old, new = of[r.key], of[p.key]
            of.update({k: new for k, v in of.items() if v == old})
        ground = self.report.base + .30
        for k, p in enumerate(plates):
            self.over[p.key] = set()
            for r in plates[:k]:
                if p.storey == r.storey:
                    if p.tied == r.tied:
                        join(p, r)
                    continue
                a, b = hulls[p.key], hulls[r.key]
                if a.intersection(b).area > .1 * min(a.area, b.area) > 0:
                    self.over[p.key].add(r.key)
                    self.over[r.key].add(p.key)
                    if min(p.z, r.z) > ground:
                        join(p, r)
        for p in plates:                  # what is on the ground, with those
            if p.z <= ground:             # over it
                on = next((r for r in plates if r.key in self.over[p.key]
                           and r.z > ground), None)
                if on is not None:
                    of[p.key] = of[on.key]
        names = {k: n for n, k in enumerate(dict.fromkeys(of.values()))}
        for p in plates:
            p.block = names[of[p.key]]

    def speed(self, z: float, size: str, k: int | None = None) -> float:
        """At a height; with what the way ``k`` has of its own."""
        w = self.wind
        s1 = (w["s1s"][k] if k is not None else None) or w["s1"] or code.s1(
            z, w["ground"], w["angle"], w["drop"])
        return w["speed"] * s1 * code.s2(z, w["category"], size) \
            * self.report.s3

    def pressure(self, z: float, size: str, k: int | None = None) -> float:
        return code.pressure(self.speed(z, size, k))

    # ---- the wind --------------------------------------------------------------------------
    def blow(self) -> None:
        """The wind from four sides, off the middle to either side and with
        what the pressure inside may be."""
        w, rep = self.wind, self.report
        if w["speed"] is None:
            self.make.tell("wind", tr(
                "The wind was not said: Calculation › Wind and Stability"),
                weight="tells")
            return
        if not w["speed"]:
            return
        rep.s3 = code.GROUPS[w["group"]][1]
        if w["neighbours"] and w["gap"] is None:
            self.make.tell("wind-gap", tr(
                "The tall buildings beside it make the wind up to 1.3 times "
                "stronger (NBR 6123, 6.4.4): say how far the nearest is"),
                weight="tells")
        shed = _Shed(self)
        self._bands(shed)
        if self._slow(shed):
            return
        aside = ("+", "-") if rep.floors else ("",)
        for k in range(4):
            if w["off"].get(str(k)):
                continue
            inside = shed.inside[k // 2] if shed.there else (None,)
            for e in aside:
                for n, ci in enumerate(inside):
                    way = f"{k}{e}{n if len(inside) > 1 else ''}"
                    name = tr("Wind {way}", way=WAYS[k])
                    if e:
                        name += f" · e{e.replace('-', '−')}"
                    if len(inside) > 1:
                        name += f" · Ci {localized(f'{ci:+g}')}"
                    case = self.carry.case(
                        f"wind|{way}", name, nature="wind", action="wind",
                        way=way)
                    self._floors(case, k, e)
                    if shed.there:
                        shed.blow(case, k, ci)

    def _slow(self, shed) -> bool:
        """Whether its gusts count, which are not worked out here."""
        rep, columns = self.report, [b for b in self.make.bars.values()
                                     if b.kind == "column"]
        high = max((self.make.nodes[n][2] for b in columns
                    for n in (b.i, b.j)), default=rep.base) - rep.base
        if not columns or high <= 0 or not (rep.floors or shed.there):
            return False
        steel = all(b.section.steel for b in columns)
        rep.period = code.period(max(high, 2.0), steel, self.wind["walls"])
        if rep.period <= SLOW:
            return False
        self.make.tell("wind-slow", tr(
            "{h} m high, it swings in about {t} s (NBR 6123, Table 31): over "
            "1 s the wind has to be worked out with its gusts (section 9), "
            "which is not done here. With a speed of 0 the rest is worked out "
            "without the wind.", h=localized(f"{high:.1f}"),
            t=localized(f"{rep.period:.2f}")))
        return True

    def _bands(self, shed) -> None:
        """The floors with the band of the face that comes to each, and of
        each building what it measures and how much it drags."""
        w, rep = self.wind, self.report
        plans = {p.key: self.plan(self._shapes(p)) for p in self.levels
                 if p.key not in shed.inner}
        for of in sorted({p.block for p in self.levels}):
            mine = [p for p in self.levels if p.block == of
                    and p.key in plans]
            if mine:
                self._band(mine, plans, w["above"] if not shed.over(
                    mine[-1]) else 0.0)
        if not rep.blocks:
            if shed.there:
                rep.sides, rep.high, rep.size = shed.sides, shed.high, \
                    shed.size
            return
        rep.floors.sort(key=lambda r: r.z)
        rep.blocks.sort(key=lambda b: -max(b.sides) * b.high)
        first = rep.blocks[0]
        rep.sides, rep.high, rep.size, rep.drag, rep.figure = (
            first.sides, first.high, first.size, first.drag, first.figure)

    def _band(self, mine: list, plans: dict, more: float) -> None:
        """One building: ``more`` is what stands over its last floor."""
        w, rep = self.wind, self.report
        whole = (*(min(plans[p.key][k] for p in mine) for k in (0, 1)),
                 *(max(plans[p.key][k] for p in mine) for k in (2, 3)))
        block = Block(whole, mine[-1].z + more - rep.base)
        if block.high <= 0:
            return
        rep.blocks.append(block)
        near = code.neighbour(w["gap"], max(block.sides), min(
            block.sides)) if w["neighbours"] and w["gap"] is not None else 1.0
        for n in (0, 1):
            front, deep = block.sides[1 - n], block.sides[n]
            block.size[n] = w["size"] or code.size_class(max(
                front, block.high))
            rough = w["rough"] and code.is_rough(front, deep, block.high)
            block.figure[n] = 5 if rough else 4
            if w["rough"] and not rough:
                self.make.tell("wind-calm", tr(
                    "Wind along {axis}: over 80 m high, or a third as deep as "
                    "wide or less, it is not taken as in rough wind (NBR "
                    "6123, 6.1.3.1): by Figure 4", axis="XY"[n]),
                    weight="tells")
            block.drag[n] = w["drag"][n] if w["drag"][n] is not None else \
                near * code.drag(front, deep, block.high, rough)
        rows = [Level(p.key, p.name, self.storeys[p.storey].level
                      + p.key[len(p.storey):], p.z, plans[p.key], p.z, p.z)
                for p in mine]
        for n in (0, 1):
            self._share(rows, mine, block, n, more)
        rep.floors += rows

    def _share(self, rows, mine, block, n: int, more: float) -> None:
        """What of the wind along an axis comes to each floor, and of each of
        its two ways."""
        w = self.wind
        put, parts = self._pushed(rows, mine, block, n, more), []
        for r, (push, turn) in zip(rows, put):
            a, b = r.plan[1 - n], r.plan[3 - n]
            wide = (w["width"].get(r.level) or [None, None])[n]
            part = 1.0 if wide is None else wide / (b - a) if b > a else 0.0
            r.middle.append((a + b) / 2 if wide is not None or not push
                            else turn / push)
            r.q.append(self.pressure(max(r.z - self.report.base, 0.0),
                                     block.size[n]))
            r.force.append(block.drag[n] * push * part)
            parts.append(part)
        for k in (2 * n, 2 * n + 1):
            drag = w["drags"][k] if w["drags"][k] is not None \
                else block.drag[n]
            here = self._pushed(rows, mine, block, n, more, k) \
                if w["s1s"][k] else put
            for r, (push, _turn), part in zip(rows, here, parts):
                r.forces[k] = drag * push * part

    def _pushed(self, rows, mine, block, n: int, more: float,
                way: int | None = None) -> list:
        """The face the wind along an axis is on, a width at a time: from
        half way to the floor under, there, to half way to the one over. Of
        each floor its push, and that by where it is."""
        base = self.report.base
        across = [(r.plan[1 - n], r.plan[3 - n]) for r in rows]
        tied = [(p.storey, p.tied) for p in mine]
        last = max(r.z for r in rows)
        cuts = sorted({round(v, 4) for a in across for v in a})
        put = [[0.0, 0.0] for _r in rows]
        for u, v in zip(cuts, cuts[1:]):
            on = [k for k, (a, b) in enumerate(across)
                  if a < (u + v) / 2 < b]
            for k in on:
                r = rows[k]
                near = [rows[o].z for o in on if rows[o].key
                        in self.over[r.key]]
                low = max((r.z + max((z for z in near if z < r.z),
                                     default=base)) / 2, base)
                over = min((z for z in near if z > r.z), default=None)
                high = (r.z + over) / 2 if over is not None else \
                    r.z + (more if r.z == last else 0.0)
                r.low, r.high = min(r.low, low), max(r.high, high)
                if high <= low:
                    continue
                push = sum(self.pressure(low - base + (high - low) * (
                    i + .5) / 8, block.size[n], way) for i in range(8)) / 8
                push *= (high - low) * (v - u) / sum(
                    tied[o] == tied[k] for o in on)
                put[k][0] += push
                put[k][1] += push * (u + v) / 2
        return put

    def _floors(self, case: str, k: int, aside: str) -> None:
        n, sign = k // 2, 1 - 2 * (k % 2)
        share = code.eccentricity(self.wind["neighbours"])
        for row in self.report.floors:
            x0, y0, x1, y1 = row.plan
            middle = complex(row.middle[1], (y0 + y1) / 2) if n else complex(
                (x0 + x1) / 2, row.middle[0])
            e = share * ((x1 - x0) if n else (y1 - y0)) * (
                1 if aside == "+" else -1)
            at = (middle + (e if n else 1j * e)) * self.axis
            force = row.forces[k] * sign * (1j if n else 1) * self.axis
            self.push(case, row.key, force, (at.real, at.imag), row.z)

    def push(self, case: str, key: str, force: complex, at, z: float) -> None:
        """A force along the ground on a storey: on its floor when it has one,
        else alike on its columns."""
        if abs(force) < 1e-9:
            return
        rep = self.report
        rep.base_moment[case] = rep.base_moment.get(case, 0.0) + abs(
            force) * (z - self.foot)
        self.place(case, key, force, at)

    def place(self, case: str, key: str, force: complex, at) -> None:
        if key in self.floors:
            self.carry.put(case, {"type": "floor", "floor": key,
                                  "f": [force.real, force.imag, 0.0],
                                  "at": list(at)})
            return
        tops = [n for _c, n in self.make.of_storey.get(key, ())]
        if not tops:
            highest: dict = {}
            for b in self.make.bars.values():
                if b.kind == "column":
                    n = max((b.i, b.j), key=lambda n: self.make.nodes[n][2])
                    if b.piece not in highest or self.make.nodes[n][
                            2] > self.make.nodes[highest[b.piece]][2]:
                        highest[b.piece] = n
            tops = sorted(set(highest.values()))
        for n in tops:
            self.carry.put(case, {"type": "node", "node": n, "f": [
                force.real / len(tops), force.imag / len(tops), 0, 0, 0, 0]})

    # ---- out of plumb -----------------------------------------------------------------------
    def lean(self, weights: dict) -> None:
        """How the building may be out of plumb, against the wind each way
        (11.3.3.4.1). ``weights``: ``{plate: (kN, x, y)}``, all of them as
        they are."""
        rep, make = self.report, self.make
        rows = [(p, *weights[p.key]) for p in make.plates
                if weights.get(p.key, (0.0,))[0] > 0 and (
                    p.z > self.foot + .30)]
        if not self.sway["tilt"] or not rows:
            return
        columns = [b for b in make.bars.values() if b.kind == "column"]
        steel = bool(columns) and all(b.section.steel for b in columns)
        flat, slants, on = self._flat(), {}, 0
        for of in {p.block for p, *_w in rows}:     # each building by itself
            high = max(p.z for p, *_w in rows if p.block == of) - self.foot
            mine = {p.key for p in make.plates if p.block == of}
            pieces = {b.piece for b in columns
                      if make.where.get(b.id) in mine}
            n = sum(any(b.i in make.supports for b in columns
                        if b.piece in k.pieces) for k in make.stacks
                    if pieces & set(k.pieces))
            on += n
            # A column by itself is as far out as any.
            first = MOST if n == 1 else min(1 / (100 * math.sqrt(high)), MOST)
            spread = 1.0 if flat else math.sqrt((1 + 1 / max(n, 1)) / 2)
            slants[of] = (STEEL, STEEL) if steel else (
                first * spread, max(first, LEAST) * spread)

        def moment(least: int) -> float:
            return sum(slants[p.block][least] * n * (p.z - self.foot)
                       for p, n, _x, _y in rows)
        for axis in (0, 1):
            blows = {k: v for k, v in rep.base_moment.items()
                     if int(k.split("|")[1][0]) // 2 == axis}
            wind, lean = max(blows.values(), default=0.0), moment(0)
            how = "wind" if .3 * wind > lean else "tilt" if wind < .3 * lean \
                else "both"
            if steel:                     # where nothing else pushes it
                how = "apart" if wind else "tilt"
            by = 1 if how == "tilt" else 0
            rep.plumb.append((wind, moment(by), max(
                v[by] for v in slants.values()), how, on))
            for sign in (1, -1) if how != "wind" else ():
                k = 2 * axis + (sign < 0)
                case = f"tilt|{k}"
                # Beside the wind; by itself where none blows that way.
                with_ = [c for c in blows if c.split("|")[1][0] == str(k)] \
                    if how == "both" else []
                rep.beside.update(dict.fromkeys(with_, case))
                if not with_:
                    self.carry.case(case, tr("Out of plumb {way}",
                                             way=WAYS[k]), nature="tilt",
                                    action="tilt", way=str(k))
                way = sign * (1j if axis else 1) * self.axis
                for p, n, x, y in rows:
                    self.push(case, p.key, slants[p.block][by] * n * way,
                              (x, y), p.z)
            if how == "tilt":
                # Only for the drift: at the ultimate it does not count.
                for c in blows:
                    self.make.cases[c] = _still(self.make.cases[c])

    def _flat(self) -> bool:
        """Whether most of its slabs lie on columns, with no beams."""
        whole = bare = 0.0
        beams = defaultdict(list)
        for b in self.make.bars.values():
            if b.kind == "beam":
                beams[b.storey].append(b)
        for p in self.make.panels:
            whole += p.area.area
            around = p.area.exterior.buffer(.05)
            held = sum(LineString([b.a, b.b]).intersection(around).length
                       for b in beams[p.storey])
            if held < .5 * p.area.exterior.length:
                bare += p.area.area
        return bare > .5 * whole > 0

    # ---- imposed ----------------------------------------------------------------------------
    def impose(self) -> None:
        """Supports that move, temperature and shrinkage: what has no force
        put on, and asks for one of what holds it."""
        s, make = self.sway, self.make
        down = {}
        for stack in make.stacks:
            d = s["settle"].get(str(stack.pieces[0]))
            if d:
                foot = next((b.i for b in make.bars.values() if b.piece in
                             stack.pieces and b.i in make.supports), None)
                if foot:
                    down[foot] = d
        if down:
            case = self.carry.case("set|settle", tr("Supports that go down"),
                                   nature="set")
            for node, d in down.items():
                self.carry.put(case, {"type": "settle", "node": node,
                                      "u": [0, 0, -d, 0, 0, 0]})
        for key, name, strain in (
                ("rise", tr("Warmer"), s["rise"]),
                ("fall", tr("Colder"), -s["fall"])):
            if strain:
                self._swell(self.carry.case(
                    f"heat|{key}", f"{name} {localized(f'{strain:+g}')} °C",
                    nature="heat", action="heat", way=key), WARM * strain,
                    WARM_STEEL * strain)
        if s["shrink"]:
            self._swell(self.carry.case(
                "set|shrink", tr("Shrinkage"), nature="set"), SHRINK, 0.0)

    def _swell(self, case: str, concrete: float, steel: float) -> None:
        for b in self.make.bars.values():
            strain = steel if b.section.steel else concrete
            if strain:
                self.carry.put(case, {"type": "strain", "member": b.id,
                                      "axial": strain})
        for p in self.make.panels:
            if p.angle is None:
                self.carry.put(case, {"type": "swell", "slab": p.id,
                                      "strain": concrete})


def _still(case):
    from dataclasses import replace
    return replace(case, gamma=0.0)


# ---- a shed ---------------------------------------------------------------------------------------

#: How far past its columns a roof may go, m.
EAVE = 1.50


class _Shed:
    """What of the structure is not under a floor: its outer columns take
    the wind on the walls, its beams that on the roofs."""

    def __init__(self, side: Sideways) -> None:
        self.side, self.make, self.w = side, side.make, side.wind
        nodes = self.make.nodes
        self.low, self.inner, self.told = side.report.base, set(), set()
        self.walls, self.shares = None, {}
        self.tall = self._tall()
        roofs = self.make.read.roofs
        last = max((p.z for p in side.levels), default=self.low)
        self.roofs = [r for r in roofs if r.z > last - .30 or any(
            r.outline.buffer(EAVE).contains(p) for p, _z, _b in self.tall)]
        self.there = bool(self.tall or self.roofs)
        if not self.there:
            return
        own = code.INSIDE[self.w["inside"]][1] or (self.w["inside_own"],) * 2
        self.inside = [tuple(dict.fromkeys(v)) for v in own]
        self.plan = side.plan([p.coords for p, _z, _b in self.tall] or [
            r.outline.exterior.coords for r in self.roofs])
        self.sides = (self.plan[2] - self.plan[0], self.plan[3]
                      - self.plan[1])
        self._inside()
        self.bars = [b for _p, _z, bars in self.tall for b in bars
                     if max(nodes[b.i][2], nodes[b.j][2]) > self.low + .60]
        tops = [r.z for r in self.roofs] or [z for _p, z, _b in self.tall]
        self.high = max(min(tops) if self.roofs else max(tops), self.low
                        ) - side.report.base
        self.a, self.b = max(self.sides), min(self.sides)
        self.size = [self.w["size"] or code.size_class(max(
            self.sides[1 - n], self.high)) for n in (0, 1)]
        gap = self.w["gap"] if self.w["neighbours"] else None
        self.near = (1.0, 1.0) if gap is None or self.b <= 0 \
            or self.high <= 0 else (
                code.neighbour(gap, self.a, self.b),
                code.neighbour(gap, self.a, self.b, roof=True))
        if self.bars and self.b > 1.0 and self.high > .5:
            if self.a > 4 * self.b + 1e-6:
                self.make.tell("wind-long", tr(
                    "Longer than four times its width: the wind on its walls "
                    "is by the last row of Table 6 of NBR 6123"),
                    weight="tells")
            self.walls = code.walls(min(self.a, 4 * self.b), self.b,
                                    min(self.high, 6 * self.b))
        elif self.bars:
            self.make.tell("wind-thin", tr(
                "Too narrow for the wind on its walls to be worked out (NBR "
                "6123, 6.1): put it by hand"), weight="tells")

    def _tall(self) -> list:
        """The columns that go past every floor they touch up to a roof, or
        past the last floor: ``(place, top, its bars)``."""
        nodes, out = self.make.nodes, []
        plates = [(p.z, p.area.buffer(.60)) for p in self.side.levels]
        last = max((z for z, _a in plates), default=self.side.foot)
        for k in self.make.stacks:
            bars = [b for b in self.make.bars.values() if b.kind == "column"
                    and b.piece in k.pieces]
            if not bars:
                continue
            top = max((nodes[n] for b in bars for n in (b.i, b.j)),
                      key=lambda p: p[2])
            at = Point(top[:2])
            under = max((z for z, a in plates if a.contains(at)),
                        default=self.side.foot)
            if top[2] > under + .60 and (top[2] > last + .60 or any(
                    r.z > under + .60 and r.outline.buffer(EAVE).contains(at)
                    for r in self.make.read.roofs)):
                out.append((at, top[2], bars))
        return out

    def _inside(self) -> None:
        """From which floor up the walls are on its columns: the last that is
        under all of it. One under a part of it leaves the walls to the
        columns, from the ground."""
        side, whole = self.side, self.side.turned(self.plan)
        part = []
        for p in side.levels:
            on = p.area.intersection(whole).area
            # Shafts and stairs may be open between columns that all stand
            # on the floor.
            if whole.area < 1.0 or on > .9 * whole.area or self.tall and all(
                    p.area.buffer(.60).contains(at) for at, _z, _b
                    in self.tall):
                if p.area.intersects(whole):
                    self.low = max(self.low, p.z)
            elif on > .5 * p.area.area:
                part.append(p)
        if not self.tall or min(self.sides) <= 1.0:
            return
        for p in part:
            if p.z > self.low:
                self.inner.add(p.key)
                self.make.tell("wind-inside", tr(
                    "{storey}: inside a building without floors all over: the "
                    "wind on the walls around it is on the columns",
                    storey=p.name), (), None, p.storey, "tells")

    def over(self, plate) -> bool:
        """Whether columns go on over a floor."""
        around = plate.area.buffer(.60)
        return any(z > plate.z + .60 and around.contains(p)
                   for p, z, _b in self.tall)

    def blow(self, case: str, k: int, ci: float) -> None:
        q = self.side.pressure(self.high, self.size[k // 2], k)
        self._walls(case, k, ci, q)
        for r in self.roofs:
            self._roof(case, r, k, ci, q)

    # ---- its walls -----------------------------------------------------------------------
    def _part(self, k: int, side: int, u: float) -> str:
        """The part of the walls ``u`` along from where the wind comes. Sides:
        0 and 1 across X (low and high), 2 and 3 across Y."""
        n, forth = k // 2, k % 2 == 0
        along = self.sides[n] >= self.sides[1 - n] - 1e-6
        if side // 2 == n:
            windward = (side % 2 == 0) == forth
            return ("C" if windward else "D") if along else (
                "A" if windward else "B")
        if along:
            return "A1" if u < code.end_zone(self.a, self.b, self.high) \
                else "A2" if u < self.a / 2 else "A3"
        return "C1" if u < code.side_zone(self.b, self.high) else "C2"

    def _walls(self, case, k, ci, q) -> None:
        if self.walls is None:
            return
        side, rep = self.side, self.side.report
        n, forth = k // 2, k % 2 == 0
        # Beside a tall building, the walls along the wind (6.4.4).
        walls = {name: ce * (self.near[0] if name in (
            "A1", "A2", "A3", "C1", "C2") else 1.0)
            for name, ce in self.walls.items()}
        rub = self._rub(n)
        ways = (1, -1, 1j, -1j)           # into the building, from each side
        for s in range(4):
            across = s // 2               # the axis square to this side
            edge = self.plan[across + 2 * (s % 2)]
            on = {}
            for b in self.bars:
                p = side.own(b.a)
                off = (p.real, p.imag)[across]
                if abs(off - edge) <= max(.60, max(b.section.size)):
                    on.setdefault(round((p.imag, p.real)[across], 2),
                                  []).append(b)
            spots = sorted(on)
            if not spots:
                continue
            first, last = self.plan[1 - across], self.plan[3 - across]
            cuts = [first, *((p + r) / 2 for p, r in zip(spots, spots[1:])),
                    last]
            for spot, u, v in zip(spots, cuts, cuts[1:]):
                # Its share of the wall, a hand at a time.
                m = max(int(math.ceil((v - u) / .25)), 1)
                ce = drag = 0.0
                for i in range(m):
                    at = u + (v - u) * (i + .5) / m
                    way = at - first if forth else last - at
                    part = self._part(k, s, way)
                    ce += walls[part] / m
                    drag += (rub if across != n and way > self._rubbed(n)
                             else 0.0) / m
                    rep.faces.append((case, part, walls[part], ci,
                                      q * (walls[part] - ci)))
                push = ways[s] * q * (ce - ci) * (v - u)
                push += (1 if forth else -1) * (1j if n else 1) * q * drag * (
                    v - u)
                self._on_columns(case, on[spot], push * side.axis)
        rep.faces = list(dict.fromkeys(rep.faces))

    def _on_columns(self, case, bars, push: complex) -> None:
        nodes, rep = self.make.nodes, self.side.report
        if abs(push) < 1e-9:
            return
        way = push / abs(push)
        for b in bars:
            low, high = (nodes[n][2] for n in (b.i, b.j))
            a = max(self.low - low, 0.0)
            if high - low - a < .05:
                continue
            self.side.carry.put(case, {
                "type": "line", "member": b.id, "dir": [way.real, way.imag,
                                                        0.0],
                "q": [abs(push)] * 2, "from": a, "to": high - low})
            n = int(case.split("|")[1][0]) // 2
            along = push * self.side.axis.conjugate()
            rep.base_moment[case] = rep.base_moment.get(case, 0.0) + (
                along.imag if n else along.real) * (1 if int(case.split("|")[
                    1][0]) % 2 == 0 else -1) * (high - low - a) * (
                        (high + low + a) / 2 - self.side.foot)

    def _rub(self, n: int) -> float:
        """What the wind rubs along it (6.1.5), of those over four times as
        long as high or as wide."""
        deep, front = self.sides[n], self.sides[1 - n]
        return self.w["rub"] if deep > 4 * min(self.high, front) else 0.0

    def _rubbed(self, n: int) -> float:
        return 4 * min(self.high, self.sides[1 - n])

    # ---- its roofs -------------------------------------------------------------------------
    def _under(self, roof) -> tuple:
        """The places of the beams under a roof, and of each piece of it: its
        plan, the two places it hands its load to, how far along the way it
        is carried the first is and how far from it the other."""
        if roof.id not in self.shares:
            carry = self.side.carry
            st, beams = carry._under(roof)
            way = (self.make.kept["roofs"].get(str(roof.id)) or {}).get("way")
            if way is None:
                from core.calc_carry import _across
                way = _across(roof.outline)
            found = carry.shares(beams, roof.outline, way, halves=True)[
                0] if st else []
            if not found and "roof-loose" not in {
                    p.code for p in self.make.problems if roof.id
                    in p.pieces}:
                self.make.tell("roof-loose", tr(
                    "{name}: no beam under it to carry the roof",
                    name=roof.name), [roof.id])
            along = cmath.exp(1j * math.radians(way))
            places: dict = {}

            def place(bar, at) -> tuple:
                k = places.setdefault((bar.id, round(at, 6)), (
                    len(places), bar, at))[0]
                p, q = complex(*bar.a), complex(*bar.b)
                return k, ((p + (q - p) * at / bar.length)
                           * along.conjugate()).real
            rows = []
            for bar, at, _part, other in found:
                one, u = place(bar, at)
                two, v = place(*other) if other else (one, u)
                rows.append((one, two, u, v - u))
            self.shares[roof.id] = (
                [(bar, at) for _k, bar, at in places.values()],
                np.array([f[2] for f in found], dtype=object),
                np.array(rows, float).reshape(-1, 4), along)
        return self.shares[roof.id]

    def _roof(self, case, roof, k, ci, q) -> None:
        places, plans, rows, along = self._under(roof)
        if not places:
            return
        one, two = rows[:, 0].astype(int), rows[:, 1].astype(int)

        def on(shape, up: float, aside: complex) -> float:
            """A pressure on a part of it, each piece to the two ends of what
            carries it, the nearer the more: the area it is on."""
            cut = shapely.intersection(plans, shape)
            area = shapely.area(cut)
            here = area > 1e-9
            middle = shapely.centroid(cut[here])
            u = rows[:, 2].copy()
            u[here] = shapely.get_x(middle) * along.real + shapely.get_y(
                middle) * along.imag
            far = np.divide(u - rows[:, 2], rows[:, 3], out=np.zeros(
                len(rows)), where=np.abs(rows[:, 3]) > 1e-9)
            far = np.clip(far, 0.0, 1.0)
            for to, part in ((one, 1 - far), (two, far)):
                np.add.at(ups, to, up * area * part)
                np.add.at(asides, to, aside * area * part)
            return float(area.sum())
        ups = np.zeros(len(places))
        asides = np.zeros(len(places), complex)
        n, side = k // 2, self.side
        blow = (1 if k % 2 == 0 else -1) * (1j if n else 1) * side.axis
        parts = self._parts(roof, blow)
        if parts is None:
            return
        for name, shape, ce, climbs in parts:
            p = q * (ce - ci)
            if on(shape, p, climbs * roof.slope * p) > .01:
                side.report.faces.append((case, f"{roof.name} {name}", ce, ci,
                                          p))
        rub = self._rub(n)
        if rub:                           # from so far on, along the wind
            plan, past = list(self.plan), self._rubbed(n)
            plan = [v + s * EAVE for v, s in zip(plan, (-1, -1, 1, 1))]
            if k % 2 == 0:
                plan[n] = self.plan[n] + past
            else:
                plan[n + 2] = self.plan[n + 2] - past
            if plan[n + 2] > plan[n]:
                on(side.turned(tuple(plan)), 0.0, blow * q * rub)
        for (bar, at), kn, push in zip(places, ups, asides):
            if abs(kn) + abs(push) > 1e-9:
                side.carry.on_spot(case, bar, at, float(kn), aside=(
                    float(push.real), float(push.imag)))
        side.report.faces = list(dict.fromkeys(side.report.faces))

    @staticmethod
    def _turned(shape, axis: complex, at: complex = 0j):
        return Polygon([((complex(*c) * axis + at).real, (
            complex(*c) * axis + at).imag) for c in shape.exterior.coords])

    def _parts(self, roof, blow: complex) -> list | None:
        """The parts of a roof: name, plan, Ce and which way it climbs."""
        own = self.w["roofs"].get(str(roof.id))
        climb = cmath.exp(1j * math.radians(roof.turn))
        if roof.shape == "Hip":           # its slopes balance one another
            if own is not None:
                return [("", roof.outline, own, 0j)]
            self._tell(roof, tr(
                "{name}: NBR 6123 has no table for a roof with hips: say its "
                "coefficient in Calculation › Wind and Stability",
                name=roof.name))
            return None
        if roof.shape == "Gable":
            ridge = climb
        elif roof.shape == "Shed":
            ridge = climb * -1j
        else:                             # along the longer side
            x0, y0, x1, y1 = self.side.plan([roof.outline.exterior.coords])
            ridge = self.side.axis * (1 if x1 - x0 >= y1 - y0 else 1j)
        pts = [complex(*c[:2]) * ridge.conjugate()
               for c in roof.outline.exterior.coords]
        u0, u1 = min(p.real for p in pts), max(p.real for p in pts)
        v0, v1 = min(p.imag for p in pts), max(p.imag for p in pts)
        long, wide = u1 - u0, v1 - v0
        a, b = max(long, wide), min(long, wide)
        angle = math.degrees(math.atan(roof.slope)) if roof.shape in (
            "Gable", "Shed") else 0.0
        r, up = complex(ridge), complex(ridge) * 1j
        middle, along = (v0 + v1) / 2, (blow * r.conjugate()).real

        def piece(name, u, v, w, x, ce, way):
            return name, self._turned(box(min(u, v), w, max(u, v), x), r), \
                ce, way
        halves = ((v0, middle, up), (middle, v1, -up)) if roof.shape \
            == "Gable" else ((v0, middle, up), (middle, v1, up)) \
            if roof.shape == "Shed" else ((v0, middle, 0j), (middle, v1, 0j))
        if own is not None:
            return [piece("", u0, u1, w, x, own, way) for w, x, way in halves]
        if long < wide - .01 and roof.shape != "Flat":
            self._tell(roof, tr(
                "{name}: its ridge runs along its shorter side; the table of "
                "NBR 6123 is for the longer one, and is used all the same",
                name=roof.name))
        table = (code.shed if roof.shape == "Shed" else code.gable)(
            a, b, self.high, angle)
        if table is None:
            self._tell(roof, tr(
                "{name}: too steep or too tall for the tables of NBR 6123: "
                "say its coefficient in Calculation › Wind and Stability",
                name=roof.name))
            return None
        table = {name: ce * self.near[1] for name, ce in table.items()}
        out = []
        if abs(along) > .7:               # along the ridge
            first, sign = (u0, 1) if along > 0 else (u1, -1)
            deep = b / 2 if roof.shape == "Shed" else code.end_zone(
                a, b, self.high)
            deep = min(deep, long / 2)
            cuts = (first, first + sign * deep, first + sign * long / 2,
                    first + sign * long)
            names = ("near", "far", "IJ") if roof.shape == "Shed" else (
                "EG", "FH", "IJ")
            for w, x, way in halves:
                out += [piece(n, p, t, w, x, table[n], way) for n, p, t
                        in zip(names, cuts, cuts[1:])]
            return out
        toward = (blow * up.conjugate()).real > 0     # from low v to high v
        if roof.shape == "Shed":
            # The half over the middle is the high one (it climbs along v).
            names = ("L-", "H-") if toward else ("L", "H")
        else:
            names = ("EFI", "GHJ") if toward else ("GHJ", "EFI")
        for (w, x, way), n in zip(halves, names):
            out.append(piece(n, u0, u1, w, x, table[n], way))
        return out

    def _tell(self, roof, text: str) -> None:
        if (roof.id, text) not in self.told:
            self.told.add((roof.id, text))
            self.make.tell("wind-roof", text, [roof.id], weight="tells")

# SPDX-License-Identifier: GPL-3.0-or-later
"""What the structure carries: the own weight, what each panel is used for
and finished with, the walls, the roofs and what was put by hand, each on the
beam, the joist or the slab that is under it, and the cases they make
(:mod:`core.combinations`). Used by :func:`core.calc_model.build`."""
from __future__ import annotations

import math
from collections import defaultdict

import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points, unary_union

from core import (calc_loads, calc_quake, calc_stairs, calc_wind, combinations,
                  nbr6120)
from core.calc_model import (REACH, TABLE, TELLS, _along, _lines, _off,
                             _parts, _strip, ribbed)
from core.combinations import Case
from core.i18n import tr
from core.units import localized

DOWN = (0.0, 0.0, -1.0)
#: How far beside a beam what misses it all may still be its.
NEAR = .35
#: How far out of a slab what runs along its edge is still on it.
EDGE = .01
#: Between the points a roof hands its load over at, m.
STEP = .50
#: How stiff what bends is once it cracks, for the stability of the whole
#: (NBR 6118, 15.7.3), with Ecs 10 % up (15.5.1). Steel stays as it is.
SOFT = {"column": .8 * 1.1, "beam": .4 * 1.1, "rib": .3 * 1.1,
        "slab": .3 * 1.1, "wall": .8 * 1.1}
#: How far a roof goes past the last beam that carries it, m: eaves.
EAVE = 1.50


class Carry:
    def __init__(self, make) -> None:
        self.make = make
        self.beams: dict = defaultdict(list)
        for b in make.bars.values():
            if b.kind == "beam":
                self.beams[b.storey].append(b)
        self.tops = {b.id: b for b in make.read.beams}
        #: The strips of the walls that take the slabs, which weigh as walls.
        self.crowns = {w.id for w in make.read.shells}
        self.panels: dict = defaultdict(list)
        for p in make.panels:
            self.panels[p.storey].append(p)
        self.hits: tuple = ()
        #: What each panel is used for.
        self.over: dict = {}
        #: For the plan of the loads: the zones of each storey (:meth:`zones`),
        #: what stands or lies on its slabs beside them, ``(kind, case, its
        #: points, how much at each end)``, and the loads put by hand.
        self.on: dict = {}
        self.stands: dict = defaultdict(list)
        self.by: set = set()
        self._told = True                 # whether what comes is kept there
        self._hand = False

    # ---- a load where it stands ------------------------------------------------------
    def put(self, case: str, load: dict) -> None:
        self.make.loads[case].append(load)
        if self._hand:
            self.by.add(id(load))

    def stand(self, st, kind, case, points, *much) -> None:
        if self._told and not self._hand:
            self.stands[st.key].append((kind, case, points, much))

    def count(self, storey: str, column: str, kn: float) -> None:
        self.make.sums[storey][column] += kn

    def on_bar(self, case, bar, u, v, q, r) -> None:
        """``q`` to ``r`` kN/m from ``u`` to ``v`` along a bar, down."""
        a, b = (min(max(x, 0.0), bar.length) for x in (u, v))
        if b - a < 1e-6 or not (q or r):
            return
        k = (v - u) / (b - a) if b - a < v - u else 1.0
        # Of a bar that slopes, places and loads are of its own length.
        long = self.climb(bar)
        self.put(case, {"type": "line", "member": bar.id, "dir": DOWN,
                        "q": [q * k / long, r * k / long],
                        "from": a * long, "to": b * long})

    def climb(self, bar) -> float:
        """How much longer a bar is than it is in plan."""
        return math.dist(self.make.nodes[bar.i],
                         self.make.nodes[bar.j]) / bar.length

    def on_spot(self, case, bar, u, kn, couple=(0.0, 0.0),
                aside=(0.0, 0.0)) -> None:
        """A force down, one along the ground (``aside``) and a couple, at a
        point along a bar."""
        u = min(max(u, 0.0), bar.length) * self.climb(bar)
        self.put(case, {"type": "point", "member": bar.id, "at": u,
                        "f": [*aside, -kn, *couple, 0]})

    def area(self, case: str, st, shape, q: float) -> float:
        """``q`` kN on a square metre of plan, on what of ``shape`` is on the
        panels; what of it was, kN."""
        done = 0.0
        climb = _climb(st)
        if not q or shape.is_empty:
            return done
        for p in self.panels[st.key]:
            if not p.area.intersects(shape):
                continue
            part = p.area.intersection(shape)
            if part.area < 1e-4:
                continue
            done += part.area * q
            for ring in _parts(part):
                self.stand(st, "area", case, list(ring.exterior.coords), q)
            if p.angle is not None:
                self._on_ribs(case, p, part, q)
            elif part.area >= p.area.area * (1 - 1e-6):
                self.put(case, {"type": "area", "slab": p.id,
                                "q": [0.0, 0.0, -q / climb]})
            else:
                for piece in _parts(part):
                    self._patch(case, p, piece, q)
        return done

    def _patch(self, case, p, piece, q) -> None:
        rings = [piece]
        if piece.interiors:
            rings = _parts(shapely.constrained_delaunay_triangles(piece))
        for ring in rings:
            if ring.area > 1e-4:
                self.put(case, {
                    "type": "patch", "slabs": [p.id], "q": [0.0, 0.0, -q],
                    "outline": [list(c[:2]) for c in
                                ring.exterior.coords[:-1]]})

    def _on_ribs(self, case, p, part, q) -> None:
        for bar, band in p.ribs:
            for piece in _parts(band.intersection(part)):
                us = [_along(bar.a, bar.b, c)[0] for c in
                      piece.exterior.coords]
                u, v = max(min(us), 0.0), min(max(us), bar.length)
                if v - u < .02:
                    self.on_spot(case, bar, (u + v) / 2, piece.area * q)
                else:
                    r = piece.area * q / (v - u)
                    self.on_bar(case, bar, u, v, r, r)

    def line(self, case: str, st, a, b, q: float, r: float,
             couple=(0.0, 0.0), beams: bool = True) -> list[tuple]:
        """A load from ``a`` to ``b``, ``q`` to ``r`` kN/m, down, on the beam
        it runs along, else on the slab or the joists under it. The stretches
        of it nothing holds come back, as places along it. ``couple``: about
        x and y, kNm on a metre."""
        length = math.dist(a, b)
        at = LineString([a, b])
        left = [(0.0, length)]

        def share(u):
            return q + (r - q) * u / length

        def take(u, v):
            """What of ``u`` to ``v`` was still to be held."""
            nonlocal left
            out, rest = [], []
            for x, y in left:
                c, d = max(x, u), min(y, v)
                if d - c > 1e-6:
                    out.append((c, d))
                    rest += [s for s in ((x, c), (d, y)) if s[1] - s[0]
                             > 1e-6]
                else:
                    rest.append((x, y))
            left = rest
            return out
        way = (complex(*b) - complex(*a)) / length

        def held(p, u):
            return nearest_points(p.area, Point(self._on(a, way, u)))[
                0].coords[0]
        if beams:
            for bar in self.beams[st.key]:
                own = (complex(*bar.b) - complex(*bar.a)) / bar.length
                if abs((way.conjugate() * own).imag) > .17:
                    continue
                us = [_along(a, b, c) for c in (bar.a, bar.b)]
                if max(abs(c[1]) for c in us) > bar.width / 2 + .03 + abs(
                        us[1][1] - us[0][1]):
                    continue
                for u, v in take(*sorted(c[0] for c in us)):
                    ends = [_along(bar.a, bar.b, self._on(a, way, x))[0]
                            for x in (u, v)]
                    qs = [share(u), share(v)]
                    if ends[0] > ends[1]:
                        ends.reverse()
                        qs.reverse()
                    self.on_bar(case, bar, *ends, *qs)
                    self._turn(case, bar, *ends, couple)
        # On a slab, and then along its edge, which the last digit of a number
        # leaves out of it: what is there goes on the edge itself.
        for p, edge in [(p, e) for e in (False, True) for p in self.panels[
                st.key]]:
            if not left:
                break
            for part in _lines(at.intersection(p.area.buffer(
                    EDGE) if edge else p.area)):
                us = sorted(_along(a, b, c)[0] for c in (
                    part.coords[0], part.coords[-1]))
                if edge and math.dist(*(held(p, u) for u in us)) \
                        < .9 * (us[1] - us[0]):
                    continue              # it only goes out across the edge
                for u, v in take(*us):
                    c, d = (held(p, u), held(p, v)) if edge else (
                        self._on(a, way, u), self._on(a, way, v))
                    self.stand(st, "line", case, [c, d], share(u), share(v))
                    if p.angle is None:
                        f = [[0.0, 0.0, -share(x), *couple, 0.0]
                             for x in (u, v)]
                        self.put(case, {"type": "strip", "slabs": [p.id],
                                        "from": list(c), "to": list(d),
                                        "f": f})
                    else:
                        self._line_on_ribs(case, p, c, d, share(u), share(v))
        lost = []
        for u, v in left:                 # past the axes, by a half beam
            kn = (share(u) + share(v)) / 2 * (v - u)
            if v - u <= NEAR and self._nearest(case, st, self._on(
                    a, way, (u + v) / 2), kn):
                continue
            lost.append((u, v))
        return lost

    @staticmethod
    def _on(a, way, u) -> tuple:
        c = complex(*a) + way * u
        return c.real, c.imag

    def push(self, case: str, st, a, b, f) -> bool:
        """A load along the ground from ``a`` to ``b``, ``f`` (x and y) kN on
        a metre, on the beam it runs along, else on the slab; of joists, whole
        on the nearest beam. Whether something took it."""
        long = math.dist(a, b)
        middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        for bar in self.beams[st.key]:
            u, v = _along(bar.a, bar.b, middle)
            own = (complex(*bar.b) - complex(*bar.a)) / bar.length
            way = (complex(*b) - complex(*a)) / long
            if abs(v) <= bar.width / 2 + .03 and 0 <= u <= bar.length \
                    and abs((way.conjugate() * own).imag) < .17:
                n = max(int(math.ceil(long / STEP)), 1)
                for k in range(n):
                    self.on_spot(case, bar, u + long * ((k + .5) / n - .5),
                                 0.0, aside=[x * long / n for x in f])
                return True
        for p in self.panels[st.key]:
            if p.angle is None and p.area.buffer(NEAR).contains(
                    LineString([a, b])):
                row = [float(f[0]), float(f[1]), 0.0, 0.0, 0.0, 0.0]
                self.put(case, {"type": "strip", "slabs": [p.id],
                                "from": list(a), "to": list(b),
                                "f": [row, row]})
                return True
        if any(p.angle is not None and p.area.buffer(NEAR).contains(
                Point(middle)) for p in self.panels[st.key]):
            near = min(self.beams[st.key], default=None, key=lambda bar:
                       LineString([bar.a, bar.b]).distance(Point(middle)))
            if near is not None:
                u, _v = _along(near.a, near.b, middle)
                self.on_spot(case, near, u, 0.0, aside=[x * long for x in f])
                return True
        return False

    def _turn(self, case, bar, u, v, couple) -> None:
        """A couple along a bar, a point at a time."""
        if not any(couple) or v - u < 1e-6:
            return
        n = max(int(math.ceil((v - u) / STEP)), 1)
        for k in range(n):
            self.on_spot(case, bar, u + (v - u) * (k + .5) / n, 0.0, [
                c * (v - u) / n for c in couple])

    def _line_on_ribs(self, case, p, c, d, q, r) -> None:
        whole, at = math.dist(c, d), LineString([c, d])
        parts = [(bar, *sorted(_along(c, d, x)[0] for x in (
            part.coords[0], part.coords[-1]))) for bar, band in p.ribs
            for part in _lines(band.intersection(at))]
        cuts = sorted({round(u, 6) for _b, *us in parts for u in us})
        for u0, u1 in zip(cuts, cuts[1:]):
            on = [bar for bar, a, b in parts
                  if a <= u0 + 1e-5 and b >= u1 - 1e-5]
            for bar in on:                # between two of them, half on each
                us = (u0, u1)
                here = [(q + (r - q) * u / whole) / len(on) for u in us]
                ends = [_along(bar.a, bar.b, self._on(c, (
                    complex(*d) - complex(*c)) / whole, u))[0] for u in us]
                kn = sum(here) / 2 * (us[1] - us[0])
                if abs(ends[1] - ends[0]) < .5 * (us[1] - us[0]):
                    self.on_spot(case, bar, sum(ends) / 2, kn)
                else:
                    if ends[0] > ends[1]:
                        ends.reverse()
                        here.reverse()
                    k = (us[1] - us[0]) / (ends[1] - ends[0])
                    self.on_bar(case, bar, *ends, *(h * k for h in here))

    def _nearest(self, case, st, at, kn, reach: float = NEAR) -> bool:
        """A force on the beam nearest to ``at``."""
        best = min(self.beams[st.key], key=lambda b: _off(b.a, b.b, at),
                   default=None)
        if best is None or _off(best.a, best.b, at) > reach:
            return False
        self.on_spot(case, best, _along(best.a, best.b, at)[0], kn)
        return True

    def point(self, case, st, at, kn) -> bool:
        """A force on the beam it stands on, else on the slab or joist."""
        for b in self.beams[st.key]:
            u, v = _along(b.a, b.b, at)
            if abs(v) <= b.width / 2 + .005 and -.05 <= u <= b.length + .05:
                return self._nearest(case, st, at, kn, b.width)
        for p in self.panels[st.key]:
            if not p.area.buffer(.002).contains(Point(at)):
                continue
            self.stand(st, "point", case, [tuple(at[:2])], kn)
            if p.angle is None:
                self.put(case, {"type": "spot", "slabs": [p.id],
                                "at": list(at), "f": [0, 0, -kn, 0, 0, 0]})
                return True
            for bar, band in p.ribs:
                if band.buffer(.002).contains(Point(at)):
                    self.on_spot(case, bar, _along(bar.a, bar.b, at)[0], kn)
                    return True
        return self._nearest(case, st, at, kn)

    # ---- what there is to carry ----------------------------------------------------------
    def case(self, i: str, name: str, **more) -> str:
        self.make.cases.setdefault(i, Case(i, name, **more))
        return i

    def all(self) -> None:
        self.case("own", tr("Own weight"))
        self.weights()
        zones = self.on = {st.key: self.zones(st)
                           for st in self.make.storeys}
        self._told = False                # that of the zones is said by them
        self.uses(zones)
        self._told = True
        self.covers()
        self.vehicles(zones)
        self.walls()
        calc_stairs.carry(self.make, self)
        self.roofs()
        self._hand = True
        self.by_hand()
        self._hand = False
        self.sideways = calc_wind.Sideways(self, self.make.wind,
                                           self.make.sway)
        self.sideways.blow()
        self.sideways.impose()

    def weights(self) -> None:
        """A beam weighs what is left of it out of the slabs beside it."""
        for bar in self.make.bars.values():
            if bar.kind == "beam" and bar.piece not in self.crowns:
                full = bar.section.weight
                middle = (complex(*bar.a) + complex(*bar.b)) / 2
                way = (complex(*bar.b) - complex(*bar.a)) / bar.length
                for side in (1, -1):
                    c = middle + way * 1j * side * (bar.width / 2 + .05)
                    p = next((p for p in self.panels[bar.storey]
                              if p.area.contains(Point(c.real, c.imag))),
                             None)
                    if p is not None and not bar.section.steel:
                        full -= bar.width / 2 * p.slab.weight * self._sunk(
                            bar, p.slab)
                bar.weight = max(full, 0.0)
            if bar.kind in ("beam", "column"):
                self.count(bar.storey, "own", bar.weight * math.dist(
                    self.make.nodes[bar.i], self.make.nodes[bar.j]))
        for w in self.make.shells:
            # One lower than all of them counts with the first.
            st = max((s for s in self.make.storeys if s.z <= w.z[1] + .05),
                     key=lambda s: s.z, default=min(
                         self.make.storeys, key=lambda s: s.z, default=None))
            if st is not None:
                w.storey = st.key
                self.count(st.key, "own", w.weight)
                self.make.where[w.id] = next((
                    p.key for p in self.make.plates if p.storey == st.key),
                    "")
        for st in self.make.storeys:
            climb = _climb(st)
            for p in self.panels[st.key]:
                if p.angle is not None:
                    self._on_ribs("own", p, p.area, p.slab.weight * climb)
                self.count(st.key, "own", p.area.area * p.slab.weight
                           * climb)

    def _sunk(self, bar, slab) -> float:
        """How much of the depth of a slab is in the beam beside it: none of
        one that stands on its top."""
        b = self.tops[bar.piece]
        top = max(b.z)
        shared = min(top, slab.top) - max(top - b.section.size[1],
                                          slab.top - slab.thickness)
        return min(max(shared / slab.thickness, 0.0), 1.0) \
            if b.flat and slab.slope == (0.0, 0.0) else 1.0

    def covers(self) -> None:
        """The floors that only weigh, on the slab under them."""
        for c in self.make.read.covers:
            st = min((s for s in self.make.storeys if s.flat), key=lambda s:
                     abs(s.z - c.z), default=None)
            if st is None or abs(st.z - c.z) > NEAR:
                if c.z > self.make.lowest + .60:
                    at = c.outline.representative_point()
                    self.make.tell("cover-loose", tr(
                        "A floor that only weighs has no slab under it"),
                        [c.id], (at.x, at.y))
                continue
            dead = self.case("dead", tr("Finishes and walls"))
            self.count(st.key, "finish", self.area(
                dead, st, c.outline, c.weight))
            # What of it is past the slabs is on the beams alone.
            for rest in _parts(c.outline.difference(unary_union([
                    p.area for p in self.panels[st.key]] or [Polygon()]))):
                if rest.buffer(-.15).is_empty:
                    continue
                past = self._handed(self.beams[st.key], rest, _across(rest),
                                    ((dead, c.weight),))
                if past is None or past > EAVE:
                    at = rest.representative_point()
                    self.make.tell("cover-loose", tr(
                        "A floor that only weighs has no slab under it"),
                        [c.id], (at.x, at.y), st.key)
                if past is not None:
                    self.count(st.key, "finish", c.weight * rest.area)

    def vehicles(self, zones: dict) -> None:
        """The columns that stand where vehicles go: what may run into them
        is for their own design, one at a time (NBR 6120, 6.6.1)."""
        found = {}
        nodes = self.make.nodes
        for st in self.make.storeys:
            for _p, part, on in zones[st.key]:
                if not on.hit:
                    continue
                for b in self.make.bars.values():
                    if b.kind == "column" and abs(nodes[b.i][2] - st.height(
                            *b.a)) < .05 and part.buffer(.30).contains(
                                Point(b.a)):
                        found[b.piece] = (b.piece, *on.hit)
        self.hits = tuple(found.values())
        if found:
            along, across, high = max(h[1:] for h in found.values())
            self.make.tell("hits", tr(
                "{n} columns may be hit by a vehicle, {a} kN along its way "
                "and {b} kN across it, {h} m over the floor: checked with "
                "the columns", n=len(found), a=f"{along:.0f}",
                b=f"{across:.0f}", h=localized(f"{high:.1f}")),
                list(found), weight=TELLS)

    def zones(self, st) -> list[tuple]:
        """``(panel, part of it, what is on it)``: by its rooms, then as its
        slab or its storey says. The strip under the walls between rooms has
        what the heaviest of them has."""
        kept = self.make.kept
        rooms = [r for r in self.make.read.rooms if abs(r.z - st.z) < NEAR]
        out = []
        for p in self.panels[st.key]:
            whole = calc_loads.loaded(calc_loads.entry(
                kept, st.level, p.piece), p.slab.laid)
            left, own = p.area, []
            for r in rooms:
                said = kept["rooms"].get(str(r.id))
                part = p.area.intersection(r.outline)
                if not said or part.area < 1e-3:
                    continue
                on = calc_loads.loaded(calc_loads.entry(
                    kept, st.level, p.piece, r.id), p.slab.laid)
                if on is not None:
                    own.append((part, on))
                    left = left.difference(r.outline)
            most = max((on for _part, on in own), key=lambda on: on.q
                       + on.finish, default=None)
            missing = 0.0
            rest: dict = defaultdict(list)
            for part in _parts(left):
                thin = part.buffer(-.16)
                if most is not None and thin.is_empty:
                    rest[most].append(part)
                elif whole is not None:
                    rest[whole].append(part)
                else:
                    missing += part.area
            for part, on in own:
                rest[on].append(part)
            if missing > .05:
                c = p.area.representative_point()
                self.make.tell("no-use", tr("{name}: say what it is used for",
                                            name=p.name), [p.piece],
                               (c.x, c.y), st.key)
            for on, parts in rest.items():
                made = unary_union(parts)
                if made.area >= p.area.area * (1 - 1e-6):
                    made = p.area
                out.append((p, made, on))
        return out

    def uses(self, zones: dict) -> None:
        less = self._less(zones)
        storeys = {st.key: st for st in self.make.storeys}
        for key, those in zones.items():
            st = storeys[key]
            # From one panel to the other when it is much (6118, 14.6.6.3).
            swings = any(on.q > 5.0 or on.q > .5 * (
                on.q + on.finish + p.slab.weight) for p, _part, on in those)
            for p, part, on in those:
                self.over.setdefault(p.id, set()).add(on.use)
                if on.finish:
                    case = self.case("dead", tr("Finishes and walls"))
                    self.count(key, "finish", self.area(
                        case, st, part, on.finish * _climb(st)))
                self.count(key, "use", self.area(self._use(
                    on, st, less.get((key, on.place), 1.0),
                    p.side if swings else ""), st, part, on.q))
            self._edges(st, those, less)

    def _use(self, on, st, less: float, side: str = "") -> str:
        """The case of a load of use. One of each kind for each storey."""
        names = {"home": tr("Use, homes"), "public": tr(
            "Use, many people or equipment"), "store": tr(
                "Use, storage, garages and roofs")}
        less = less if on.less else 1.0
        return self.case(f"use|{on.sort}|{st.key}|{less:g}|{side}",
                         names[on.sort], nature="use", sort=on.sort,
                         action=f"use|{on.sort}", side=side, less=less)

    def _less(self, zones: dict) -> dict:
        """By storey and kind of place, how much of the load of use goes to
        the columns and the foundations (NBR 6120, 6.12)."""
        if not self.make.kept["less"]:
            return {}
        areas: dict = {}
        for key, those in zones.items():
            areas[key] = defaultdict(float)
            for _p, part, on in those:
                if on.less:
                    areas[key][on.place] += part.area
        order = [st.key for st in reversed(self.make.storeys) if st.flat
                 and zones[st.key]]
        out = {}
        for place in {p for a in areas.values() for p in a}:
            floors = []
            for key in order:
                a = areas[key]
                if place in a:
                    floors.append((place, a[place]))
                elif a:
                    floors.append((max(a, key=a.get), max(a.values())))
                else:
                    floors.append(None)
            for key, k in zip(order, nbr6120.reductions(floors)):
                if place in areas[key]:
                    out[key, place] = k
        return out

    def _edges(self, st, zones, less) -> None:
        """The free edges of balconies: the load on them, the push on the
        railing and its weight (NBR 6120, Table 10, j, and 6.3)."""
        those = [(p, part, on) for p, part, on in zones if on.edge]
        if not those:
            return
        whole = unary_union([p.area for p in self.panels[st.key]]).buffer(
            .004, join_style="mitre")
        rim = whole.boundary.buffer(.02)
        # A wall as high as a person stands there instead of a railing.
        shut = unary_union([
            LineString(w.path).buffer(.25) for w in self.make.read.walls
            if abs(w.z - st.z) < NEAR and w.height > 1.5] or [Polygon()])
        bare = [p for p, _part, on in those if not on.rail]
        if bare:
            c = bare[0].area.representative_point()
            self.make.tell("no-rail", tr(
                "{name}: say what the railing of the balcony weighs",
                name=bare[0].name), [p.piece for p in bare], (c.x, c.y),
                st.key, TELLS)
        for p, part, on in those:
            case = self._use(on, st, less.get((st.key, on.place), 1.0))
            for ring in (g for s in _parts(part) for g in (s.exterior,)):
                pts = list(ring.coords)
                turn = 1 if ring.is_ccw else -1
                for a, b in zip(pts, pts[1:]):
                    edge = LineString([a, b])
                    if edge.length < .10 or edge.intersection(
                            rim).length < .98 * edge.length:
                        continue
                    out = -1j * turn * (complex(*b) - complex(*a)) \
                        / edge.length
                    push = on.push * nbr6120.RAIL
                    couple = (-push * out.imag, push * out.real)
                    for free in _lines(edge.difference(shut)):
                        c, d = free.coords[0], free.coords[-1]
                        self.line(case, st, c, d, on.edge, on.edge, couple)
                        self.count(st.key, "use", on.edge * free.length)
                        if on.rail:
                            self.line(self.case("dead", tr(
                                "Finishes and walls")), st, c, d, on.rail,
                                on.rail)
                            self.count(st.key, "walls",
                                       on.rail * free.length)

    def walls(self) -> None:
        unknown: dict = defaultdict(list)
        lost = []
        lowest = self.make.lowest
        ground = [s for s in self.make.read.slabs
                  if s.id in self.make.on_ground]
        for w in self.make.read.walls:
            st = min((s for s in self.make.storeys if s.flat and s.low - REACH
                      <= w.z <= s.high + NEAR),
                     key=lambda s: abs(s.z - w.z), default=None)
            if st is None and (w.z <= lowest + .60 or any(
                    abs(g.top - w.z) < NEAR and g.outline.buffer(.10)
                    .contains(LineString(w.path)) for g in ground)):
                continue                  # on the ground
            if w.load is None:
                unknown[w.type, w.why].append(w.id)
                continue
            if st is None:
                lost.append(w.id)
                continue
            case = self.case("dead", tr("Finishes and walls"))
            for a, b in zip(w.path, w.path[1:]):
                if math.dist(a, b) < 1e-3:
                    continue
                self._beside_joists(st, a, b)
                left = [LineString([self._on(a, (complex(*b) - complex(
                    *a)) / math.dist(a, b), x) for x in span]) for span in
                    self.line(case, st, a, b, w.load, w.load)]
                gone = sum(g.length for g in left)
                self.count(st.key, "walls", w.load * (math.dist(a, b)
                                                      - gone))
                # The ground has it beside the beams along it, and on the
                # slabs it carries.
                under = unary_union([g.outline for g in ground if abs(
                    g.top - w.z) < NEAR] or [Polygon()]).buffer(.02)
                if st.z > lowest + .10 and sum(
                        g.difference(under).length for g in left) > .05:
                    lost.append(w.id)
        for (_type, why), ids in unknown.items():
            self.make.tell("wall-weight", tr("{n} walls: {why}", n=len(ids),
                                             why=why), ids)
        if lost:
            lost = list(dict.fromkeys(lost))
            w = next(w for w in self.make.read.walls if w.id == lost[0])
            self.make.tell("wall-loose", tr(
                "{n} walls stand partly or wholly on nothing that carries "
                "them", n=len(lost)), lost, w.path[0])

    def _beside_joists(self, st, a, b) -> None:
        """The panels of joists a wall runs along, away from their beams."""
        way = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        beams = unary_union([LineString([x.a, x.b]).buffer(x.width / 2 + .05)
                             for x in self.beams[st.key]] or [Polygon()])
        for p in self.panels[st.key]:
            if p.angle is not None and abs((way - p.angle + 90) % 180 - 90) \
                    < 15 and LineString([a, b]).intersection(
                        p.area).difference(beams).length > .50:
                p.walled = True

    def roofs(self) -> None:
        kept = self.make.kept["roofs"]
        for roof in self.make.read.roofs:
            said = kept.get(str(roof.id)) or {}
            if said.get("finish") is None:
                self.make.tell("roof-weight", tr(
                    "{name}: say what the roof weighs", name=roof.name),
                    [roof.id])
                continue
            weight = calc_loads.roof_weight(said["finish"], roof.slope)
            if weight is None:
                self.make.tell("roof-steep", tr(
                    "{name}: the weight of the table goes up to a slope of "
                    "40 %: give yours", name=roof.name), [roof.id])
                continue
            st, beams = self._under(roof)
            way = said.get("way")
            if way is None:
                way = _across(roof.outline)
            dead = self.case("dead", tr("Finishes and walls"))
            use = self.case("use|store|roof", tr("Use, roofs"), nature="use",
                            sort="store", action="use|store")
            q = nbr6120.roof_use(roof.slope)
            past = None if st is None else self._handed(
                beams, roof.outline, way, ((dead, weight), (use, q)))
            if past is None:
                self.make.tell("roof-loose", tr(
                    "{name}: no beam under it to carry the roof",
                    name=roof.name), [roof.id])
                continue
            if past > EAVE:
                self.make.tell("roof-far", tr(
                    "{name}: it goes {gap} m past the last beam that carries "
                    "it", name=roof.name, gap=localized(f"{past:.1f}")),
                    [roof.id], None, st.key)
            down = roof.z - st.z
            if not st.alone and down > 1.0:
                self.make.tell("roof-down", tr(
                    "{name}: taken {gap} m down to the beams of {storey}, as "
                    "if walls carried it there", name=roof.name,
                    gap=localized(f"{down:.1f}"), storey=st.name), [roof.id],
                    None, st.key, TELLS)
            self.count(st.key, "finish", weight * roof.outline.area)
            self.count(st.key, "use", q * roof.outline.area)

    def _under(self, roof) -> tuple:
        """The storey that carries a roof, and its beams: the bars of a frame
        up to it, the uppermost at each place; else the highest storey under
        it."""
        nodes = self.make.nodes
        frame = next((s for s in self.make.storeys if s.alone), None)
        if frame is not None:
            near = [b for b in self.beams[frame.key] if min(
                nodes[b.i][2], nodes[b.j][2]) > roof.z - .80
                and roof.outline.intersects(LineString([b.a, b.b]))]
            if near:
                level = [b for s in self.make.storeys if s.flat
                         and abs(s.z - roof.z) < .80 for b in
                         self.beams[s.key]]
                return frame, near + level
        st = max((s for s in self.make.storeys if not s.alone
                  and s.z <= roof.z + .60), key=lambda s: s.z, default=None)
        return st, self.beams[st.key] if st else []

    def _handed(self, beams, area, way: float, loads) -> float | None:
        """A load on an area with no slab, carried across to the beams on its
        way: how far past the last of them it goes; None when there is
        none."""
        found, past = self.shares(beams, area, way)
        for bar, at, part in found:
            for case, q in loads:
                self.on_spot(case, bar, at, q * part.area)
        return past if found else None

    def shares(self, beams, area, way: float, halves: bool = False) -> tuple:
        """Of an area with no slab, what each place of the beams under it
        has: ``[(bar, along it, plan)]``, and how far past the last of them
        it goes. ``halves``: that on either side of a beam by itself, with
        the ``(bar, along it)`` its other end is on, None past the last."""
        along = complex(math.cos(math.radians(way)), math.sin(
            math.radians(way)))
        turned = [complex(*c[:2]) * along.conjugate()
                  for c in area.exterior.coords]
        v0, v1 = min(c.imag for c in turned), max(c.imag for c in turned)
        u0, u1 = min(c.real for c in turned) - 1, max(
            c.real for c in turned) + 1
        n = max(int(math.ceil((v1 - v0) / STEP)), 1)
        wide = (v1 - v0) / n
        found, split, bare, past = [], [], [], 0.0
        for k in range(n):
            v = v0 + (k + .5) * wide
            a, b = (complex(u, v) * along for u in (u0, u1))
            line = LineString([(a.real, a.imag), (b.real, b.imag)])
            band = _strip((a.real, a.imag), (b.real, b.imag), wide / 2)
            on = []
            for bar in beams:
                own = (complex(*bar.b) - complex(*bar.a)) / bar.length
                if abs((own.conjugate() * along).imag) < .17:
                    continue
                hit = line.intersection(LineString([bar.a, bar.b]))
                if hit.geom_type == "Point":
                    at = _along(bar.a, bar.b, hit.coords[0])[0]
                    on.append((_along(line.coords[0], line.coords[1],
                                      hit.coords[0])[0], bar, at,
                               self.make._on_bar(bar, at)[2]))
            # Of those over one another, the uppermost.
            tops: list = []
            for o in sorted(on, key=lambda o: o[0]):
                if tops and o[0] - tops[-1][0] < .02:
                    tops[-1] = max(tops[-1], o, key=lambda o: o[3])
                else:
                    tops.append(o)
            on = [o[:3] for o in tops]
            for part in _parts(band.intersection(area)):
                us = [_along(line.coords[0], line.coords[1], c)[0]
                      for c in part.exterior.coords]
                u, w = min(us), max(us)
                here = [o for o in on if u - NEAR <= o[0] <= w + NEAR]
                if not here:
                    bare.append(part)
                    continue
                past = max(past, here[0][0] - u, w - here[-1][0])
                cuts = [u, *(min(max((p[0] + r[0]) / 2, u), w)
                             for p, r in zip(here, here[1:])), w]
                start = complex(*line.coords[0])
                for (_u, bar, at), c, d in zip(here, cuts, cuts[1:]):
                    if d - c < 1e-9:
                        continue
                    p, q = (start + x * along for x in (c, d))
                    found.append((bar, at, part if len(here) == 1 else
                                  part.intersection(_strip(
                                      (p.real, p.imag), (q.real, q.imag),
                                      wide))))
                for k, (o, bar, at) in enumerate(here) if halves else ():
                    for c, d, n in ((cuts[k], o, k - 1), (o, cuts[k + 1],
                                                          k + 1)):
                        c, d = (min(max(x, u), w) for x in (c, d))
                        if d - c < 1e-9:
                            continue
                        p, q = (start + x * along for x in (c, d))
                        split.append((bar, at, part.intersection(_strip(
                            (p.real, p.imag), (q.real, q.imag), wide)),
                            here[n][1:] if 0 <= n < len(here) else None))
        if not found:
            return [], past
        for part in bare:                 # at a corner past the last beam
            middle = part.centroid
            bar = min((o[0] for o in found), key=lambda b: LineString(
                [b.a, b.b]).distance(middle))
            past = max(past, LineString([bar.a, bar.b]).distance(middle))
            at = _along(bar.a, bar.b, (middle.x, middle.y))[0]
            found.append((bar, at, part))
            split.append((bar, at, part, None))
        return split if halves else found, past

    def by_hand(self) -> None:
        own = {c["id"]: c for c in self.make.hand["cases"]}
        zs = {lv["id"]: lv["z"] for lv in self.make.levels}
        for i, c in own.items():
            self.case(f"hand|{i}", c["name"], nature=c["nature"],
                      sort=c.get("sort") or "", action=f"hand|{i}",
                      gamma=c.get("gamma"),
                      psi=tuple(c["psi"]) if c.get("psi") else None)
        for item in self.make.hand["items"]:
            pts = [tuple(p) for p in item["points"]]
            # The one it was put on, as high over the level as it was; not
            # said, the one of the level.
            at = zs.get(item["level"], 0.0) + item.get("up", 0.0)
            st = min((s for s in self.make.storeys if not s.alone and (
                abs(s.height(*pts[0]) - at) < .60 if "up" in item
                else s.level == item["level"])), key=lambda s: (
                    abs(s.height(*pts[0]) - at) if "up" in item
                    # Not the beams of a landing half way to the next floor.
                    else abs(s.height(*pts[0]) - at) >= .60, not any(
                        p.area.contains(Point(pts[0]))
                        for p in self.panels[s.key]),
                    abs(s.height(*pts[0]) - at)), default=None)
            if st is None:
                self.make.tell("load-off", tr(
                    "{name}: there is no structure at its level",
                    name=item["name"]), (), pts[0])
                continue
            if item.get("case") in own:
                case = f"hand|{item['case']}"
            elif item.get("nature") == "use":
                on = calc_loads.Loaded(sort=item.get("sort") or "store")
                case = self._use(on, st, 1.0)
            else:
                case = self.case("dead", tr("Finishes and walls"))
            q, kn, lost = item["value"], 0.0, False
            if item["kind"] == "point":
                lost, kn = not self.point(case, st, pts[0], q), q
            elif item["kind"] == "line":
                r = item.get("end")
                r = q if r is None else r
                length = math.dist(*pts[:2])
                kn = (q + r) / 2 * length
                lost = bool(self.line(case, st, *pts[:2], q, r))
            else:
                ring = Polygon(pts)
                ring = ring if ring.is_valid else ring.buffer(0)
                if item["kind"] == "tank":
                    q *= nbr6120.WATER
                    empty = item.get("weight") or 0.0
                    if empty:
                        dead = self.case("dead", tr("Finishes and walls"))
                        self.count(st.key, "hand", self.area(
                            dead, st, ring, empty))
                kn = self.area(case, st, ring, q)
                lost = kn < .98 * ring.area * q
            if lost:
                self.make.tell("load-off", tr(
                    "{name}: it is not all over a beam or a slab",
                    name=item["name"]), (), pts[0], st.key)
            self.count(st.key, "hand", kn)

    # ---- what comes of it ---------------------------------------------------------------
    def table(self) -> list[dict]:
        out = []
        for st in reversed(self.make.storeys):
            panels = self.panels[st.key]
            sums = self.make.sums[st.key]
            out.append({"storey": st.key, "name": st.name, "z": st.z,
                        "area": sum(p.area.area for p in panels),
                        **{k: sums.get(k, 0.0) for k in TABLE}})
        if "" in self.make.sums:          # columns past the last storey
            sums = self.make.sums[""]
            out.append({"storey": "", "name": tr("Out of the storeys"),
                        "z": 0.0, "area": 0.0,
                        **{k: sums.get(k, 0.0) for k in TABLE}})
        return out

    def model(self, criteria) -> dict:
        """What the analysis takes: the first of its ways, all by itself, and
        every case one by one."""
        make = self.make
        for m in make.members:
            bar = make.bars.get(m["id"])
            if bar is not None and bar.weight:
                m["weight"] = bar.weight / m["a"]
        slabs = []
        heights = {st.key: st for st in make.storeys}
        dead = [c.id for c in make.cases.values() if c.nature == "dead"]
        by_floor = {"floors": dead, "own": ["own"]}.get(criteria["built"], ())
        for p in make.panels:
            if p.angle is not None:
                continue
            st, s = heights[p.storey], p.slab

            def lift(ring, st=st):
                return [[x, y, st.height(x, y)] for x, y, *_z in
                        list(ring.coords)[:-1]]
            row = {"id": p.id, "outline": lift(p.area.exterior),
                   "holes": [lift(h) for h in p.area.interiors],
                   **_plate(s)}
            if (make.held["slabs"].get(str(p.piece)) or {}).get(
                    "edges") == "hinged":
                row["hinged"] = list(range(len(row["outline"])))
            slabs.append(row)
        slabs += [w.row() for w in make.shells]
        self.put("own", {"type": "weight", "factor": 1.0})
        def weigh(of) -> dict:
            return calc_wind.gathered(make.nodes, make.members, slabs, [
                {"id": i, "loads": make.loads.get(i, [])}
                for i, c in make.cases.items() if of(c)], make.where)
        self.sideways.lean(weigh(lambda c: c.nature in ("dead", "use")))
        if make.quake["ag"]:
            self.sideways.report.quake = calc_quake.shake(
                self.sideways, make.quake, weigh(
                    lambda c: c.nature == "dead"), weigh(
                        lambda c: c.nature == "use" and c.sort == "store"))
        beside = self.sideways.report.beside
        cases = [{"id": i, "loads": make.loads.get(i, [])}
                 for i in dict.fromkeys((*make.cases, *beside.values()))]
        for m in make.members:            # what cracks is of concrete
            bar = make.bars.get(m["id"])
            if bar is not None and bar.section.steel:
                m["kind"] = "steel"
        used = {n for m in make.members for n in (m["i"], m["j"])}
        used |= set(make.supports) | {
            load["node"] for loads in make.loads.values() for load in loads
            if load["type"] == "node"}
        floors = [{**f, "nodes": [n for n in f["nodes"] if n in used]}
                  for f in make.floors]
        short = min((min(b.length for b in self.beams[p.storey])
                     for p in make.panels if self.beams[p.storey]),
                    default=4.0)
        _stages(make, slabs)
        ways = [i for i, c in make.cases.items() if c.nature
                in calc_wind.SIDEWAYS]
        swelling = [i for i in make.cases if i.startswith("heat|")
                    or i == "set|shrink"]
        torsion = {"beam": criteria["torsion"] or 1e-3,
                   "column": criteria["twist"]}

        def with_(i: str) -> dict:
            return dict.fromkeys(filter(None, (i, beside.get(i))), 1.0)
        analyses = [{
            "id": "cases", "torsion": torsion,
            "sets": [{"id": i, "factors": with_(i), **(
                {"staged": True} if i in by_floor else {})}
                for i in make.cases if i not in swelling] + [
                    {"id": calc_wind.PLAIN + i, "factors": {i: 1.0}}
                    for i in beside],
            "periods": {"id": "mass", "factors": {
                c.id: 1.0 if c.nature == "dead" else combinations.psis_of(
                    c, (make.hand or {}).get("factors"))[2]
                for c in make.cases.values() if c.nature in (
                    "dead", "use")}}}]
        if ways:
            # As cracked as the code takes them (15.7.3), Ecs 10 % up
            # (15.5.1).
            analyses.append({
                "id": "sway", "torsion": torsion, "bending": SOFT,
                "sets": [{"id": i, "factors": with_(i)} for i in ways]})
        whole = [f for f in floors if len(f["nodes"]) > 1]
        if whole:                         # a unit twist of each floor
            analyses.append({"id": "turns", "torsion": torsion, "sets": [
                {"id": f"turn|{f['id']}", "factors": {f"turn|{f['id']}": 1.0}}
                for f in whole]})
            cases += [{"id": f"turn|{f['id']}", "loads": [{
                "type": "floor", "floor": f["id"], "f": [0.0, 0.0, 1000.0],
                "at": [0.0, 0.0]}]} for f in whole]
        return {
            "mesh": min(max(short / 8, .25), .50),
            "nodes": [{"id": i, "at": list(at)} for i, at in
                      make.nodes.items() if i in used],
            "supports": [{"node": i, "fix": fix} for i, fix in
                         make.supports.items()],
            "members": _heads(make, criteria["head"]), "slabs": slabs,
            "floors": whole, "cases": cases, "analyses": analyses}


def _heads(make, part: float) -> list:
    """The bars, the last one of each stack of columns as stiff at its top as
    that ``part`` of what it is: a spring after it, of 4EI/L · k / (1 - k)."""
    if part >= 1:
        return make.members
    tops = {[b for b in make.bars.values() if b.piece == s.pieces[-1]][-1].id
            for s in make.stacks if any(b.piece == s.pieces[-1]
                                        for b in make.bars.values())}
    out = []
    for m in make.members:
        if m["id"] in tops and m["kind"] == "column":
            long = math.dist(make.nodes[m["i"]], make.nodes[m["j"]])
            release = [list(r) for r in m.get("release", [[None] * 6] * 2)]
            for k, i in ((4, "iy"), (5, "iz")):
                if release[1][k] is None:
                    release[1][k] = 4 * m["e"] * m[i] / long * part / (
                        1 - part)
            m = {**m, "release": release}
        out.append(m)
    return out


def _stages(make, slabs) -> None:
    """When each piece is built: with the first floor that is not under its
    top; what goes past the last of them, after it. A floor that goes up
    ``with_next`` is not struck before the one over it is there: one stage
    for both."""
    late = make.held.get("floors") or {}
    rows = sorted((st.z, bool((late.get(st.level) or {}).get("with_next")))
                  for st in make.storeys if st.flat)
    floors = [z for k, (z, waits) in enumerate(rows)
              if not waits or k == len(rows) - 1]

    def stage(top: float) -> int:
        return next((k for k, z in enumerate(floors) if z >= top - .05),
                    len(floors))
    at, first = make.nodes, {}
    for m in make.members:
        if m["kind"] != "stub":
            m["stage"] = stage(max(at[m["i"]][2], at[m["j"]][2]))
            for n in (m["i"], m["j"]):
                first[n] = min(first.get(n, m["stage"]), m["stage"])
    for m in make.members:
        if m["kind"] == "stub":           # once there are both to be tied
            m["stage"] = max(first.get(n, 0) for n in (m["i"], m["j"]))
    for row in slabs:
        row["stage"] = stage(max(p[2] for p in row["outline"]))


def _across(area) -> float:
    """The way over the shorter side of an area, degrees."""
    x0, y0, x1, y1 = area.bounds
    return 0.0 if x1 - x0 <= y1 - y0 else 90.0


def _climb(st) -> float:
    """How much more there is of a slab that slopes than of its plan."""
    return math.sqrt(1 + st.slope[0] ** 2 + st.slope[1] ** 2)


def _plate(s) -> dict:
    """A slab as a plate as stiff as it is, and as heavy: of one with ribs
    both ways, by a rib and its topping."""
    t = s.thickness
    if s.system is not None:
        wide = s.system.get("spacing") or t
        t = (12 * ribbed(s.system, t, wide)[1] / wide) ** (1 / 3)
    return {"t": t, "e": s.concrete.ecs, "nu": .2, "weight": s.weight / t}

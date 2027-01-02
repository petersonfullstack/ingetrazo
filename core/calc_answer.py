# SPDX-License-Identifier: GPL-3.0-or-later
"""What the analysis answered, read piece by piece: the forces along a line of
beams, up a stack of columns, in a panel of slab and at the supports, under
one case, one combination or the envelope of them all.

The analysis solves each case by itself and what is linear adds up: a
combination is worked out here, from its factors, and changing one asks for no
new analysis. kN, m. A bending moment is positive with the bottom pulled, an
axial force with the bar pulled; a shear is how the moment climbs."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import LineString, Point

from core import combinations, presize
from core.calc_columns import lifts_of
from core.calc_model import Structure
from core.calc_wind import PLAIN
from core.i18n import tr

#: The columns of what is kept of a bar at each place.
FORCES = ("N", "Vy", "Vz", "T", "My", "Mz", "ux", "uy", "uz")
N, VY, VZ, T, MY, MZ, UX, UY, UZ = range(9)
#: What a bar turned end for end changes the sign of.
TURNED = np.array([1, 1, -1, 1, 1, -1, -1, -1, 1.0])
#: What a support takes, of what it gives back: Fz down, the rest as it is.
TAKEN = np.array([-1, -1, 1, -1, -1, -1.0])
#: The combinations there are: the ultimate ones, and those of service.
KINDS = ("ultimate", *combinations.SERVICE)
#: How near a point of a slab is to what holds it, m.
EDGE = .05


@dataclass
class Along:
    """The forces along bars in a row."""

    #: Metres from the start; rows by case, place and :data:`FORCES`.
    x: np.ndarray
    v: np.ndarray
    #: Whether it is combined as steel, and as what gathers many floors.
    steel: bool = False
    column: bool = False
    #: ``(where, name)`` of what holds it.
    marks: list = field(default_factory=list)
    #: ``(from, to, whether it is held at both ends)``.
    spans: list = field(default_factory=list)
    #: The bar at each place, and whether the first of them runs the other
    #: way.
    bar: np.ndarray | None = None
    turned: bool = False
    #: Where the middle of the bar of each place is.
    middle: np.ndarray | None = None

    def within(self, a: float, b: float) -> np.ndarray:
        """The places of the bars between ``a`` and ``b``: at a support each
        span has its own shear."""
        return (self.middle > a) & (self.middle < b)


@dataclass(frozen=True)
class Peak:
    value: float
    where: float
    #: The combination that gives it.
    combination: str


@dataclass(frozen=True)
class Lift:
    """A column from one storey to the next."""

    bar: str
    piece: int
    storey: str


class Answer:
    def __init__(self, s: Structure, results) -> None:
        self.s, self.summary = s, results.summary
        kept = results.numbers
        self.order = self.summary["cases"]
        ends = kept["bar_ends"]
        self._at = {b: (int(p), int(q)) for b, p, q in zip(
            self.summary["bars"], ends, ends[1:])}
        self.x, self.f = kept["bar_x"], kept["bar_f"]
        self.supports = kept["supports"]
        self.points, self.down = kept["points"], kept["down"]
        self.of, self.m = kept["slab_of"], kept["slab_m"]
        self._cases = {c.id: c for c in s.cases}
        self._combos: dict = {}
        self._holding = None
        self._names: dict | None = None
        self._lifts: dict | None = None

    # ---- what adds up ------------------------------------------------------------------
    def combos(self, kind: str = "ultimate", steel: bool = False,
               column: bool = False) -> tuple:
        """The combinations of a kind and their factors, a row for each over
        the cases. ``column``: with what columns and foundations take of the
        use of many floors (NBR 6120, 6.12)."""
        key = (kind, steel, column)
        if key not in self._combos:
            cases = [self._cases[i] for i in self.order if i in self._cases]
            found = combinations.ultimate(
                cases, "steel" if steel else "concrete", lighter=True,
                own=self.s.factors) if kind == "ultimate" \
                else combinations.fire(cases, self.s.factors, (
                    self.sway_of_steel.get("class") or "small") != "small"
                    ) if kind == "fire" \
                else combinations.service(cases, kind, self.s.factors)
            if column:
                found = [combinations.on_columns(c, cases) for c in found]
            # In service, what pushes it sideways is of the first order and
            # of the whole section.
            own = {i: PLAIN + i if kind not in ("ultimate", "fire", "shaken")
                   and PLAIN + i
                   in self.order else i for i in self._cases}
            at = {i: k for k, i in enumerate(self.order)}
            rows = np.zeros((len(found), len(self.order)))
            for row, c in zip(rows, found):
                for i, k in c.factors.items():
                    row[at[own[i]]] = k
            self._combos[key] = (found, rows)
        return self._combos[key]

    def calm(self, column: bool = False) -> np.ndarray:
        """Which of the ultimate combinations have no wind and are of every
        day: those a fire is taken from (NBR 15200, 8.1)."""
        found, _rows = self.combos("ultimate", False, column)
        return np.array([c.kind != "exceptional" and not any(
            k and self._cases[i].nature in ("wind", "quake")
            for i, k in c.factors.items()) for c in found], bool)

    @property
    def sway_of_steel(self) -> dict:
        """What was found of how much a structure of steel moves: its
        ``class`` and what is left of its stiffness, ``stiff``."""
        return (self.summary.get("sway") or {}).get("steel") or {}

    def natures(self, *which) -> list[int]:
        """The places in the order of the cases of those that are of a
        nature."""
        return [k for k, i in enumerate(self.order) if i in self._cases
                and self._cases[i].nature in which]

    @property
    def sways(self) -> float:
        """γz, the greatest of the cases that push it sideways; 1.0 of a
        structure that nothing pushes."""
        rows = (self.summary.get("sway") or {}).get("cases") or {}
        return max((9.9 if r["gz"] is None else r["gz"]
                    for r in rows.values()), default=1.0)

    def summed(self, of: Along, which: str) -> np.ndarray:
        """The rows of a line under a case (``case:…``) or a combination
        (``combo:kind:id``)."""
        kind, _, rest = which.partition(":")
        if kind == "case":
            return of.v[self.order.index(rest)]
        kind, _, name = rest.partition(":")
        found, rows = self.combos(kind, of.steel, of.column)
        k = next(k for k, c in enumerate(found) if c.id == name)
        return np.tensordot(rows[k], of.v, 1)

    def envelope(self, of: Along, what: int, kind: str = "ultimate"):
        """The least and the most of a force at each place, and which of the
        combinations gives each."""
        found, rows = self.combos(kind, of.steel, of.column)
        all_ = rows @ of.v[:, :, what]
        low, high = all_.argmin(0), all_.argmax(0)
        at = np.arange(all_.shape[1])
        return all_[low, at], all_[high, at], low, high

    def peaks(self, of: Along, what: int, kind: str = "ultimate",
              where=None) -> tuple[Peak, Peak]:
        """The least and the most of a force, of a part of the line when
        ``where`` says which places."""
        found, _rows = self.combos(kind, of.steel, of.column)
        low, high, of_low, of_high = self.envelope(of, what, kind)
        ks = np.arange(len(of.x)) if where is None else np.flatnonzero(where)
        i, j = ks[low[ks].argmin()], ks[high[ks].argmax()]
        return (Peak(float(low[i]), float(of.x[i]), found[of_low[i]].id),
                Peak(float(high[j]), float(of.x[j]), found[of_high[j]].id))

    # ---- beams ---------------------------------------------------------------------------
    def bar(self, name: str) -> tuple:
        p, q = self._at[name]
        return self.x[p:q], self.f[:, p:q]

    def line(self, line) -> Along:
        """A line of beams, from its first node to its last."""
        s, xs, rows, bars, middles = self.s, [], [], [], []
        start = 0.0
        for name, node in zip(line.bars, line.nodes):
            b = s.bars[name]
            long = math.dist(s.nodes[b.i], s.nodes[b.j])
            x, f = self.bar(name)
            if b.i != node:
                x, f = long - x[::-1], f[:, ::-1] * TURNED
            xs.append(start + x)
            rows.append(f)
            bars += [name] * len(x)
            middles += [start + long / 2] * len(x)
            start += long
        out = Along(np.concatenate(xs), np.concatenate(rows, 1).astype(float),
                    s.bars[line.bars[0]].section.steel, bar=np.array(bars),
                    turned=s.bars[line.bars[0]].i != line.nodes[0],
                    middle=np.array(middles))
        if self._holding is None:
            self._holding = presize.holding(s)
        held = presize.held_at(s, line, self._holding)
        out.marks = [(u, self._held_by(line, u)) for u in held]
        cuts = [(a, b, True) for a, b in zip(held, held[1:])]
        if held and held[0] > .15:
            cuts.insert(0, (0.0, held[0], False))
        if held and start - held[-1] > .15:
            cuts.append((held[-1], start, False))
        out.spans = cuts or [(0.0, start, False)]
        return out

    def _held_by(self, line, at: float) -> str:
        """What holds a line there: a column, or the beam that crosses."""
        s = self.s
        if self._names is None:
            near = defaultdict(list)
            stub = defaultdict(set)
            for m in s.model["members"]:
                if m["kind"] == "stub":
                    stub[m["i"]].add(m["j"])
                    stub[m["j"]].add(m["i"])
            names = s.names()
            for b in s.bars.values():
                if b.kind == "column":
                    for n in (b.i, b.j):
                        for o in (n, *stub[n]):
                            near[o].insert(0, names[b.piece])
            for o in s.lines:
                for n in o.nodes:
                    near[n].append(o.name)
            self._names = near
        u = 0.0
        for k, node in enumerate(line.nodes):
            if k:
                u += math.dist(s.nodes[line.nodes[k - 1]], s.nodes[node])
            if abs(u - at) < .06:
                name = next((n for n in self._names[node]
                             if n != line.name), "")
                if name:
                    return name
        return ""

    def spans(self, of: Along, kind: str = "ultimate") -> list[dict]:
        """Span by span: the moment that pulls the bottom and those that pull
        the top at each end, the shear, the torsion, and how far it goes down
        under the line through its ends (all of it elastic)."""
        out = []
        for a, b, both in of.spans:
            here = of.within(a, b)
            if not here.any():
                continue
            middle = (a + b) / 2
            sides = (here & (of.x <= middle), here & (of.x >= middle))
            low, high = self.peaks(of, VZ, kind, here)
            twist = self.peaks(of, T, kind, here)
            out.append({
                "from": a, "to": b, "both": both,
                "bottom": self.peaks(of, MY, kind, here)[1],
                "top": tuple(self.peaks(of, MY, kind, side)[0]
                             if side.any() else None for side in sides),
                "shear": max((low, high), key=lambda p: abs(p.value)),
                "torsion": max(twist, key=lambda p: abs(p.value)),
                "sag": self.sag(of, here, both, kind)})
        return out

    def sag(self, of: Along, here, both: bool,
            kind: str = "ultimate") -> Peak:
        """The most a span goes off the line through its two ends; of a
        cantilever, its tip off the one at its support."""
        found, rows = self.combos(kind, of.steel, of.column)
        x = of.x[here]
        u = rows @ of.v[:, here, UZ]
        if both:
            to = (x - x[0]) / max(x[-1] - x[0], 1e-9)
            u = u - u[:, :1] * (1 - to) - u[:, -1:] * to
        else:
            held = [w for w, _n in of.marks]
            end = -1 if held and abs(held[0] - x[-1]) < .06 else 0
            u = u - u[:, end][:, None]
        i, j = np.unravel_index(np.abs(u).argmax(), u.shape)
        return Peak(float(-u[i, j]), float(x[j]), found[i].id)

    # ---- columns --------------------------------------------------------------------------
    def lifts(self, stack) -> list[Lift]:
        if self._lifts is None:
            self._lifts = lifts_of(self.s)
        return [Lift(b.id, b.piece, b.storey)
                for b in self._lifts[stack.name]]

    def lift(self, lift: Lift) -> Along:
        """A column from its foot up."""
        x, f = self.bar(lift.bar)
        z = self.s.nodes[self.s.bars[lift.bar].i][2]
        return Along(z + x.astype(float), f.astype(float), self.s.bars[
            lift.bar].section.steel, True)

    def stack(self, stack) -> Along:
        """All its lifts, by height."""
        lifts = self.lifts(stack)
        parts = [self.lift(k) for k in lifts]
        floors = {st.key: st.name for st in self.s.storeys}
        out = Along(np.concatenate([p.x for p in parts]), np.concatenate(
            [p.v for p in parts], 1), parts[0].steel, True)
        out.marks = [(float(parts[0].x[0]), "")] + [
            (float(p.x[-1]), floors.get(k.storey, ""))
            for k, p in zip(lifts, parts)]
        out.spans = [(float(p.x[0]), float(p.x[-1]), True) for p in parts]
        return out

    def worst(self, of: Along, kind: str = "ultimate") -> list[dict]:
        """What a lift is designed for: at its foot and at its top, with the
        most compression, the least of it, and the most of each moment; each
        with all that goes along."""
        found, rows = self.combos(kind, of.steel, of.column)
        out = []
        for end in (0, -1):
            f = rows @ of.v[:, end, :6]
            picks = {"most": f[:, N].argmin(), "least": f[:, N].argmax(),
                     "my": np.abs(f[:, MY]).argmax(),
                     "mz": np.abs(f[:, MZ]).argmax()}
            seen: dict = {}
            for why, k in picks.items():
                seen.setdefault(int(k), []).append(why)
            out += [{"end": "top" if end else "foot", "why": why,
                     "combination": found[k].id, "f": f[k]}
                    for k, why in seen.items()]
        return out

    # ---- slabs ----------------------------------------------------------------------------
    def panel(self, panel, kind: str = "ultimate") -> dict:
        """A plate: the moments that pull its bottom and its top, along its
        own x and y, kNm on a metre, and where; and how far it goes down.
        Joists: the moment and the shear of the worst of them, and what that
        is on a metre."""
        if panel.angle is not None:
            return self._joists(panel, kind)
        found, rows = self.combos(kind)
        k = next(k for k, r in enumerate(self.s.model["slabs"])
                 if r["id"] == panel.id)
        here = np.flatnonzero(self.of[:, 0] == k)
        out = {}
        for name, col in (("x", 0), ("y", 1)):
            m = rows @ self.m[:, here, col]
            for side, flat in (("bottom", m.argmax()), ("top", m.argmin())):
                i, j = np.unravel_index(flat, m.shape)
                at = self.points[self.of[here[j], 1]]
                out[side, name] = Peak(float(m[i, j]), 0.0, found[i].id), (
                    float(at[0]), float(at[1]))
        q = rows @ self.m[:, here][:, :, 3:5].reshape(
            len(self.order), -1)
        i, _j = np.unravel_index(np.abs(q).argmax(), q.shape)
        out["shear"] = Peak(float(np.abs(q).max()), 0.0, found[i].id)
        return out

    def _joists(self, panel, kind) -> dict:
        best: dict = {}
        for bar, _band in panel.ribs:
            of = Along(*self.bar(bar.id))
            of.v = of.v.astype(float)
            wide = bar.section.size[0]
            low, high = self.peaks(of, MY, kind)
            shear = max(self.peaks(of, VZ, kind), key=lambda p: abs(p.value))
            for name, p, v in (("top", low, -low.value), (
                    "bottom", high, high.value), (
                        "shear", shear, abs(shear.value))):
                if name not in best or v / wide > best[name][1]:
                    best[name] = (p, v / wide, bar.id)
        return best

    def under(self, panel, kind: str = "quasi") -> Peak:
        """How far down a panel goes, under what holds it: the beams and the
        columns it lies on. Joists go down under their own ends, those that
        cantilever under the one that is held."""
        found, rows = self.combos(kind)
        if panel.angle is not None:
            most = None
            for bar, _band in panel.ribs:
                of = Along(*self.bar(bar.id))
                end = panel.rooted.get(bar.id)
                if end is not None:
                    of.marks = [(float(of.x[-end]), "")]
                got = self.sag(of, np.ones(len(of.x), bool), end is None,
                               kind)
                if most is None or got.value > most.value:
                    most = got
            return most or Peak(0.0, 0.0, "")
        k = next(k for k, r in enumerate(self.s.model["slabs"])
                 if r["id"] == panel.id)
        on = np.unique(self.of[self.of[:, 0] == k, 1])
        u = rows @ self.down[:, on]
        under = [LineString([b.a, b.b]) if b.kind == "beam" else Point(b.b)
                 for b in self.s.bars.values() if b.storey == panel.storey
                 and b.kind in ("beam", "column")]
        held = shapely.dwithin(shapely.union_all(under), shapely.points(
            self.points[on, :2]), EDGE) if under else np.zeros(len(on), bool)
        rest = u[:, held].max(1) if held.any() else np.zeros(len(u))
        off = rest[:, None] - u
        i, j = np.unravel_index(off.argmax(), off.shape)
        return Peak(float(off[i, j]), 0.0, found[i].id)

    # ---- the supports ----------------------------------------------------------------------
    def feet(self) -> list[dict]:
        """What each support takes from the structure, by case: ``f`` rows of
        Fx, Fy, Fz, Mx, My, Mz, pushes along x and y and turns about them,
        and Fz down on it."""
        names = self.s.names()
        of = {}
        for b in self.s.bars.values():
            if b.kind == "column":
                of.setdefault(b.i, b)
        rank = {n: k for k, stack in enumerate(self.s.stacks)
                for n in stack.pieces}
        out = []
        for k, r in enumerate(self.s.model["supports"]):
            b = of.get(r["node"])
            if b is None and r["node"] in self.s.propped:
                continue                  # a wall, under a whole beam
            if b is None and r["node"] in self.s.feet:
                continue                  # that of a concrete one: below
            out.append({"node": r["node"], "piece": b.piece if b else 0,
                        "name": names.get(b.piece, "") if b else r["node"],
                        "steel": bool(b and b.section.steel),
                        "at": self.s.nodes[r["node"]],
                        "f": self.supports[:, k] * TAKEN})
        at = {r["node"]: k for k, r in enumerate(
            self.s.model["supports"])}
        for line in self.s.lines:
            if line.nodes and set(line.nodes) <= self.s.propped:
                out.append({
                    "node": line.nodes[0], "piece": 0, "name":
                    f"{line.name} ({tr('wall')})", "steel": False,
                    "at": self.s.nodes[line.nodes[0]], "f": self.supports[
                        :, [at[n] for n in dict.fromkeys(line.nodes)]].sum(1)
                    * TAKEN})
        for w, nodes, took in self.wall_feet():
            out.append({"node": nodes[0], "piece": 0, "name": w.name,
                        "steel": False, "at": self.s.nodes[nodes[0]],
                        "f": took.sum(1)})
        return sorted(out, key=lambda f: rank.get(f["piece"], len(rank)))

    def wall_feet(self) -> list[tuple]:
        """The feet of the concrete walls: ``(shell, nodes along it, what each
        takes by case and node)``, as :meth:`feet` has it. Those under a
        column are of the column; one at a corner, of the first wall."""
        at = {r["node"]: k for k, r in enumerate(self.s.model["supports"])}
        columns = {b.i for b in self.s.bars.values() if b.kind == "column"}
        by: dict = {}
        for n, shell in self.s.feet.items():
            if n in at and n not in columns:
                by.setdefault(shell, []).append(n)
        out = []
        for w in self.s.shells:
            nodes = sorted(by.get(w.id, ()), key=lambda n: math.dist(
                self.s.nodes[n][:2], w.a))
            if nodes:
                out.append((w, nodes, self.supports[
                    :, [at[n] for n in nodes]] * TAKEN))
        return out

    def on_walls(self, kind: str = "rare") -> dict:
        """What the walls take under the beams that lie on them, kN/m down:
        ``{line: (the least, the most)}`` along each."""
        found, rows = self.combos(kind)
        at = {r["node"]: k for k, r in enumerate(self.s.model["supports"])}
        out = {}
        for line in self.s.lines:
            if len(line.nodes) < 2 or not set(line.nodes) <= self.s.propped:
                continue
            gaps = [math.dist(self.s.nodes[p], self.s.nodes[q])
                    for p, q in zip(line.nodes, line.nodes[1:])]
            part = [(a + b) / 2 for a, b in zip([0, *gaps], [*gaps, 0])]
            q = np.array([rows @ self.supports[:, at[n], 2] / w
                          for n, w in zip(line.nodes, part)])
            out[line.name] = float(q.min()), float(q.max())
        return out

    def foot(self, foot: dict, kind: str) -> dict:
        """The most and the least a foundation takes, with what goes along,
        and the most of each moment."""
        found, rows = self.combos(kind, foot["steel"], True)
        f = rows @ foot["f"]
        return {why: (found[k].id, f[k]) for why, k in (
            ("most", f[:, 2].argmax()), ("least", f[:, 2].argmin()),
            ("mx", np.abs(f[:, 3]).argmax()),
            ("my", np.abs(f[:, 4]).argmax()))}

    # ---- the movements ---------------------------------------------------------------------
    def storey_down(self, st, kind: str) -> tuple | None:
        """The most a storey goes down, m, where, and in which combination:
        of its slabs, its beams and its joists."""
        s = self.s
        at, down = [], []
        if not st.alone and len(self.points):
            z = st.z + st.slope[0] * (self.points[:, 0] - st.origin[0]) \
                + st.slope[1] * (self.points[:, 1] - st.origin[1])
            on = np.flatnonzero(np.abs(self.points[:, 2] - z) < .02)
            at.append(self.points[on, :2])
            down.append(self.down[:, on])
        for b in s.bars.values():
            if b.storey != st.key or b.kind == "column":
                continue
            p, q = np.array(s.nodes[b.i]), np.array(s.nodes[b.j])
            way = (q - p) / np.linalg.norm(q - p)
            x, f = self.bar(b.id)
            at.append((p + x[:, None] * way)[:, :2])
            down.append(f[:, :, UX] * way[2] + f[:, :, UZ] * math.sqrt(
                max(1 - way[2] ** 2, 0.0)))
        if not at or not sum(map(len, at)):
            return None
        found, rows = self.combos(kind)
        u = rows @ np.concatenate(down, 1)
        i, j = np.unravel_index(u.argmin(), u.shape)
        return float(-u[i, j]), tuple(np.concatenate(at)[j]), found[i].id

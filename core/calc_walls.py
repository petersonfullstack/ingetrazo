# SPDX-License-Identifier: GPL-3.0-or-later
"""The concrete walls held against the forces of the analysis and given their
bars: a mesh in each face, upright and level, with more bars at the foot, at
the head and at the ends where it is not enough. Each metre of a wall takes
its bending with the force in its plane (NBR 6118, 17.2; the twist and the
shear in its plane go to the bars both ways, 17.2 and 19.2), leans as a
slender column does (15.8) and takes the shear across it without stirrups
(19.4.1). :func:`walls_of` reads them once; the rest is of numbers alone.
kN, m."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import cached_property

import numpy as np
import shapely
import shapely.ops
from shapely.geometry import LineString, Point, Polygon

from core import calc_fire
from core import concrete_strength as cs
from core import nbr6118 as code
from core import slab_strength as slab
from core.calc_beams import _used
from core.calc_checks import (FAIL, PASS, UNVERIFIED, Check, Judged,
                              compared)
from core.calc_footings import Design, Rods
from core.calc_shells import holding
from core.calc_slab_bars import pick
from core.calc_slabs import Mat
from core.i18n import tr
from core.units import localized

#: The most between the bars of a wall, m (20.1), and the thinnest of them.
FAR, THIN = .20, .0063
#: The bars between the faces, m from one to the other, and the bars at each
#: side of an opening.
TIES, BESIDE = .60, .0125
#: What a wall that mostly presses has at the least of all its section, and
#: the thinnest bar then (17.3.5.3, 18.4.2.1).
PRESSED, PRESSED_BAR = .004, .010
#: A wall is looked at by strips three times as wide as it is thick, 1 m at
#: the most (15.9.3).
SHARE, WIDEST = 3.0, 1.0
#: How far from an edge its bars are looked for, m.
EDGE = .08
#: How slender a wall may be (15.8.1).
SLENDER = 90.0


@dataclass
class Part:
    """A straight stretch of a wall with its forces, a metre of it: ``x``
    level along it, ``y`` upright."""

    shell: object
    #: Where the points are: along it and up from its foot.
    at: np.ndarray
    #: Whether each is clear of the walls and slabs that hold it.
    inner: np.ndarray
    #: ``mx, my, mxy``, positive with the left face pulled, ``qx, qy`` and
    #: ``nx, ny, nxy``, pulled when positive, by combination and point.
    f: np.ndarray
    names: list
    #: The same of the frequent combinations.
    frequent: np.ndarray
    #: The walls it comes to at its ends: which way they go, or None.
    ends: tuple = (None, None)

    @cached_property
    def spot(self) -> np.ndarray:
        """The points, those at an edge taken in to where bars may be."""
        room, out = self.outline.buffer(-EDGE), self.at.copy()
        points = shapely.points(self.at)
        for k in np.flatnonzero(~shapely.contains(room, points)):
            out[k] = shapely.ops.nearest_points(room, points[k])[0].coords[0]
        return out

    @property
    def high(self) -> float:
        return self.shell.z[1] - self.shell.z[0]

    @property
    def outline(self) -> Polygon:
        return Polygon([(0, 0), (self.shell.long, 0), (
            self.shell.long, self.high), (0, self.high)], [
                [(u0, z0 - self.shell.z[0]), (u1, z0 - self.shell.z[0]),
                 (u1, z1 - self.shell.z[0]), (u0, z1 - self.shell.z[0])]
                for (u0, u1), (z0, z1) in self.shell.holes])


@dataclass
class Wall:
    name: str
    pieces: tuple
    parts: list
    concrete: object
    #: Of the left (outer) face and of the right one.
    covers: tuple
    widest: float
    aggregate: float
    #: How deep the foundation under it is, 0 when there is none; and whether
    #: another wall is under it and over it.
    footing: float = 0.0
    under: bool = False
    over: bool = False
    #: Between what heights from its foot it leans, and whether each stretch
    #: is free at its top: ``(from, to, free)``.
    spans: list = field(default_factory=list)
    piles: tuple = ()
    why: str = ""
    #: In a fire (:mod:`core.calc_fire`): what it has to stand, and whether
    #: its left and its right face have no earth nor water against them.
    fire: object = None
    heated: tuple = (True, True)
    #: The part of its points whose bars have to do (the criteria).
    meets: float = 1.0
    #: The combinations without wind, which a fire is taken from.
    calm: np.ndarray | None = None
    #: Whether it holds water and nobody said how little it may crack.
    leaks: bool = False

    @property
    def free(self) -> bool:
        """Whether nothing holds its top."""
        return bool(self.spans) and self.spans[-1][2]

    @property
    def t(self) -> float:
        return self.parts[0].shell.thickness

    @property
    def cover(self) -> float:
        return min(self.covers)


def walls_of(s, a, criteria) -> list[Wall]:
    """The concrete walls of the structure with their forces."""
    if not s.shells:
        return []
    rows = {r["id"]: k for k, r in enumerate(s.model["slabs"])}
    margin = float(criteria["margin"]["column"]) / criteria["target"]
    found = {k: a.combos(k) for k in ("ultimate", "frequent")}
    said = (s.held or {}).get("walls") or {}
    out = []
    for piece in dict.fromkeys(w.piece for w in s.shells):
        mine = [w for w in s.shells if w.piece == piece]
        first = mine[0]
        own = said.get(str(piece)) or {}
        low = first.z[0]
        inside = criteria.cover("column", piece)
        soil = criteria.cover("foundation", piece)
        covers = tuple(max(inside, soil) if side in (
            own.get("earth"), own.get("liquid")) else inside
            for side in ("left", "right"))
        middle = Point(first.at(first.long / 2, low)[:2])
        ground = [g for g in s.read.ground if g.outline.buffer(.05).contains(
            middle) and abs(g.top - low) < .30]
        beside = [w for w in s.shells if w.piece != piece and LineString(
            [w.a, w.b]).distance(middle) < .05]
        gamma = code.thin_column(first.thickness) \
            if first.thickness < .19 else 1.0
        # Against the ground, the harsher of the class of the walls and of the
        # foundations.
        harsh = max(criteria.exposure(g, piece) for g in (
            ("column", "foundation") if "earth" in own else ("column",)))
        widest = criteria.crack(harsh)
        if "liquid" in own and criteria["tight"]:
            widest = min(widest, criteria["tight"])
        wall = Wall(first.name, (piece,), [], first.concrete, covers,
                    widest, criteria.aggregate("column", piece), max(
                            (g.top - g.low for g in ground), default=0.0),
                    any(w.z[1] <= low + .05 and w.z[0] < low - .1
                        for w in beside),
                    any(w.z[0] >= first.z[1] - .05 for w in beside),
                    fire=calc_fire.of(criteria, "column", piece,
                                      calc_fire.under(s, first.z[1])),
                    heated=tuple(side not in (own.get("earth"), own.get(
                        "liquid")) for side in ("left", "right")),
                    calm=a.calm(), meets=criteria["column"]["walls"],
                    leaks="liquid" in own and not criteria["tight"])
        held = [z - low for z in holding(s, first) if z > low + .30]
        if wall.over:
            held.append(first.z[1] - low)
        levels = [0.0, *sorted({round(z, 3) for z in held})]
        wall.spans = [(a_, b_, False) for a_, b_ in zip(levels, levels[1:])]
        if first.z[1] - low > levels[-1] + .10:
            wall.spans.append((levels[-1], first.z[1] - low, True))
        for w in mine:
            wall.parts.append(_part(s, a, rows[w.id], w, found,
                                    margin * gamma))
        out.append(wall)
    return out


def _part(s, a, k: int, w, found, margin: float) -> Part:
    here = np.flatnonzero(a.of[:, 0] == k)
    points = a.points[a.of[here, 1]].astype(float)
    u = (points[:, :2] - w.a) @ w.way
    at = np.column_stack([u, points[:, 2] - w.z[0]])
    got = a.m[:, here].astype(float)
    got[:, :, :3] *= w.pulled
    f = np.tensordot(found["ultimate"][1], got, 1) * margin
    frequent = np.tensordot(found["frequent"][1], got, 1)
    ends, gone = [], np.zeros(2)
    for e, p in enumerate((w.a, w.b)):
        way = None
        for o in s.shells:
            if o is w or not (o.z[0] < w.z[1] - .1 and o.z[1] > w.z[0] + .1):
                continue
            if LineString([o.a, o.b]).distance(Point(p)) < o.thickness / 2:
                go = o.way
                if math.dist(o.a, p) > math.dist(o.b, p):
                    go = -go              # from the corner on
                turned = abs(float(go @ w.way))
                if way is None or turned < abs(float(way @ w.way)):
                    way = go
                    gone[e] = o.thickness / 2 if turned < .9 else 0.0
        ends.append(way)
    inner = (at[:, 0] >= gone[0] - 1e-6) & (at[:, 0] <= w.long - gone[1]
                                            + 1e-6)
    return Part(w, at, inner, f, [c.id for c in found["ultimate"][0]],
                frequent, tuple(ends))


# ---- what a metre of it asks for ------------------------------------------------------------

def steel_for(concrete, t: float, d: float, n, m) -> np.ndarray:
    """The steel of the pulled face, m² of CA-50, for a moment ``m`` that
    pulls it and a force ``n`` that pulls the whole when positive."""
    fy = code.fyd("CA-50")
    at_steel = m - n * (d - t / 2)
    bent, _p, _x = cs.flexure(concrete, fy, np.maximum(at_steel, 0), 1.0, d)
    return np.maximum(np.where(
        at_steel > 0, bent + n / fy,
        n / (2 * fy) + m / ((2 * d - t) * fy)), 0.0)


def leans(w: Wall, p: Part) -> tuple:
    """What the length of a wall adds to its upright bending: its slenderness
    and the moment at each point by combination (15.8.3.3.2): between the
    slabs that hold it, and over the last of them when its top is free."""
    press = np.maximum(-p.f[:, :, 6], 0.0)
    least = press * (.015 + .03 * w.t)
    curve = np.minimum(.005 / (w.t * (press / (w.t * w.concrete.fcd) + .5)),
                       .005 / w.t)
    worst, more = 0.0, np.zeros_like(press)
    for low, high, free in w.spans:
        long = (high - low) * (2.0 if free else 1.0)
        slender = 3.46 * long / w.t
        worst = max(worst, slender)
        if slender <= 35:
            continue
        share = (p.at[:, 1] - low) / (high - low)
        here = (share >= -1e-6) & (share <= 1 + 1e-6)
        shape = 1 - np.sin(share * math.pi / 2) if free else np.sin(
            share * math.pi)
        more = np.maximum(more, np.where(
            here, press * long ** 2 / 10 * curve * shape, 0.0))
    return worst, more, least


def asked(w: Wall, p: Part) -> dict:
    """The steel each point asks for, m² a metre: ``{(face, way): (by point,
    by which combination)}``; faces ``left`` and ``right``, ways ``up`` and
    ``along``."""
    mx, my, mxy, _qx, _qy, nx, ny, nxy = p.f.transpose(2, 0, 1)
    _s, more, least = leans(w, p)
    out = {}
    for face, sign, cover in (("left", 1, w.covers[0]),
                              ("right", -1, w.covers[1])):
        for way, m, n, deep in (("up", my, ny, .008), ("along", mx, nx,
                                                       .020)):
            pull = np.maximum(sign * m + np.abs(mxy), 0.0)
            if way == "up":
                pull = np.maximum(np.where(sign * m > 0, pull + more, pull),
                                  least + more)
            got = steel_for(w.concrete, w.t, w.t - cover - deep,
                            n + np.abs(nxy), pull)
            got = np.where(p.inner, got, 0.0)
            k = got.argmax(0)
            out[face, way] = _shared(p, got.max(0), way), k
    return out


def _shared(p: Part, need: np.ndarray, way: str) -> np.ndarray:
    """What the bars of a strip share, of values by point or by combination
    and point: the peak at one point is that of the analysis, not of the
    wall."""
    across = 0 if way == "up" else 1
    off = np.abs(p.at[:, None] - p.at[None])
    half = min(SHARE * p.shell.thickness, WIDEST) / 2
    near = (off[:, :, across] <= half) & (off[:, :, 1 - across] < .10) \
        & p.inner[None]
    many = near.sum(1)
    return np.where(many > 0, need @ near.T / np.maximum(many, 1), need)


def pressed(w: Wall, p: Part, which=slice(None)) -> bool:
    """Whether a part is mostly pressed under ``which`` combinations: the
    force stays in the middle third."""
    n, m = -p.f[which][:, :, 6], np.abs(p.f[which][:, :, 1])
    return bool(n.size) and bool(np.mean((n.max(0) > 0) & (
        m.max(0) <= n.max(0) * w.t / 6)) >= .5)


def upright(w: Wall, p: Part, more, least) -> list:
    """The moments a metre of a part is pressed with, pulling its left face
    and its right one: what bends it, or the least moment, with what it
    leans; by combination and point."""
    return [_shared(p, np.maximum(sign * p.f[:, :, 1], least) + more, "up")
            * p.inner for sign in (1, -1)]


def least_of(w: Wall, p: Part) -> dict:
    """The least steel of each face, m² a metre, and the thinnest bar
    upright."""
    ratio = code.least_ratio(w.concrete) * w.t
    mostly = pressed(w, p)
    up = max(ratio, PRESSED * w.t / 2, .15 * float(-p.f[:, :, 6].min())
             / code.fyd("CA-50") / 2) if mostly else ratio
    return {"up": up, "along": ratio, "thin": PRESSED_BAR if mostly else THIN}


# ---- the bars as they stand in it --------------------------------------------------------------

def mats(w: Wall, rods, p: Part) -> dict:
    """The bars of a part by face and way, in its own plane."""
    out: dict = {}
    s = p.shell
    for r in rods:
        if r.use in ("tie", "hole"):
            continue
        by: dict = {}
        for line in r.lines:
            q = np.asarray(line, float)
            u = (q[:, :2] - s.a) @ s.way
            off = (q[:, :2] - s.a) @ s.left
            z = q[:, 2] - s.z[0]
            long = np.hypot(np.diff(u), np.diff(z))
            k = int(long.argmax())
            if abs(off[k]) > w.t / 2 or abs(off[k + 1]) > w.t / 2 or max(
                    u[k], u[k + 1]) < -.01 or min(u[k], u[k + 1]) > s.long \
                    + .01 or abs(u[k + 1] - u[k]) > .05 and abs(
                        z[k + 1] - z[k]) > .05:
                continue
            way = "up" if abs(z[k + 1] - z[k]) > .05 else "along"
            face = "left" if off[k] > 0 else "right"
            legs = [float(np.linalg.norm(np.diff(v, axis=0), axis=1).sum())
                    if len(v) > 1 else 0.0 for v in (q[:k + 1], q[k + 1:])]
            ends = [(u[k], z[k]), (u[k + 1], z[k + 1])]
            by.setdefault((face, way), []).append((ends, legs, abs(off[k])))
        for key, some in by.items():
            out.setdefault(key, []).append(Mat(
                key[0] == "left", r.d, r.steel, max(r.apart, .05), np.array(
                    [e for e, _l, _o in some]), some[0][2], tuple(np.min(
                        [g for _e, g, _o in some], axis=0))))
    return out


def _have(w: Wall, some, at, held: bool = True) -> np.ndarray:
    """The steel of the mats at each point, m² of CA-50 a metre: as much of
    it as its anchorage holds there, or all that is placed."""
    out = np.zeros(len(at))
    for m in some:
        hold = code.basic_anchorage(w.concrete, m.steel, m.d, True) \
            if held else 0.0
        out += m.over(at, hold) * m.area * code.YIELD[m.steel] / code.YIELD[
            "CA-50"]
    return out


# ---- the checks ----------------------------------------------------------------------------------

@dataclass
class Verdict(Judged):
    wall: Wall
    rows: list
    #: ``{part: {(face, way): used at each point}}``, for the maps.
    maps: dict = field(default_factory=dict)


def _n(value: float, places: int = 1) -> str:
    return localized(f"{value:.{places}f}")


def _face(face: str) -> str:
    return tr("outer face") if face == "left" else tr("inner face")


def _place(at) -> str:
    return tr("{u} m along it, {z} m up", u=_n(at[0], 2), z=_n(at[1], 2))


def verify(w: Wall, rods) -> Verdict:
    """A wall with its bars held against its forces."""
    out = Verdict(w, [])
    worst: dict = {}

    def keep(c: Check) -> None:
        old = worst.get((c.name, c.clause))
        if old is None or (c.result == FAIL, c.used or 0) > (
                old.result == FAIL, old.used or 0):
            worst[c.name, c.clause] = c
    for k, p in enumerate(w.parts):
        have = mats(w, rods, p)
        want, least = asked(w, p), least_of(w, p)
        out.maps[k] = {}
        steel = {}
        for key, (need, by) in want.items():
            face, way = key
            got = steel[key] = _have(w, have.get(key, ()), p.spot)
            used = np.where(p.inner & (need > 1e-7), need / np.maximum(
                got, 1e-9), 0.0)
            used = out.maps[k][key] = np.minimum(used, 10.0)
            # The worst of the part of its points that has to do.
            inside = np.flatnonzero(p.inner)
            inside = inside[np.argsort(used[inside], kind="stable")]
            j = int(inside[max(math.ceil(w.meets * len(inside) - 1e-9), 1)
                           - 1]) if len(inside) else 0
            past = int((used[inside] > 1.001).sum()) if w.meets < 1 else 0
            name = "Upright bars of the wall" if way == "up" \
                else "Level bars of the wall"
            keep(Check(
                name, "17.2, 19.2", PASS if used[j] <= 1.001 else FAIL,
                float(got[j]), float(need[j]), unit="cm²/m", used=float(
                    used[j]), note=tr("{face}, {place}, {combination}",
                                      face=_face(face), place=_place(p.at[j]),
                                      combination=p.names[by[j]]) + (
                    " · " + tr("{n} of {all} points are over, as the "
                               "criteria let", n=past, all=len(inside))
                    if past else "")))
            # Where the least of it is placed.
            placed = _have(w, have.get(key, ()), p.spot, held=False)
            j = inside[int(placed[inside].argmin())] if len(inside) \
                else int(placed.argmin())
            c = p.spot[[j]]
            middle = float(placed[j])
            keep(compared(
                "Least upright bars of a face" if way == "up"
                else "Least level bars of a face", "17.3.5", middle,
                least[way], unit="cm²/m", slack=5e-7, used=_used(
                    least[way], middle), note=_face(face)))
            there = [m for m in have.get(key, ()) if m.over(c, 1e-3)[0] > 0]
            if there:
                keep(compared("Distance between the bars of the wall", "20.1",
                              1 / sum(1 / m.apart for m in there), FAR, False,
                              slack=1e-3))
        _pressed(w, p, steel, keep)
        _sheared(w, p, steel, keep)
        _cracked(w, p, have, keep)
    out.rows = list(worst.values())
    return out


def _pressed(w: Wall, p: Part, steel: dict, keep) -> None:
    """A metre of it as a column with what it leans (17.2, 15.8), and the
    shear in its plane (17.4.2.2)."""
    slender, more, least = leans(w, p)
    if p.f[:, :, 6].min() < -.05 * w.t * w.concrete.fcd:
        keep(compared("How slender the wall is", "15.8.1", slender, SLENDER,
                      False, "", used=slender / SLENDER))
    n = _shared(p, -p.f[:, :, 6], "up")
    c, j = np.unravel_index((np.maximum(n, 0) * p.inner).argmax(), n.shape)
    best = None
    for m, sign in zip(upright(w, p, more, least), (-1, 1)):
        for c, j in {(int(c), int(j)), tuple(int(v) for v in np.unravel_index(
                (m * (n > 0)).argmax(), n.shape))}:
            if n[c, j] <= 0:
                continue
            bars = [(x, y * (w.t / 2 - cover - .012), steel[face, "up"][j]
                     / 4) for face, y, cover in (("left", 1, w.covers[0]), (
                         "right", -1, w.covers[1])) for x in (
                             -.375, -.125, .125, .375)]
            cut = cs.Cut.rectangle(w.concrete, code.fyd("CA-50"), 1.0, w.t,
                                   bars)
            # ``left`` is up in the section; pulled there, it presses below.
            used = cut.used(float(n[c, j]), 0.0, sign * float(m[c, j]))
            if best is None or used > best[0]:
                best = used, c, j, float(m[c, j])
    if best is not None:
        used, c, j, bent = best
        keep(Check("A metre of the wall, pressed and bent", "17.2.5, 15.8",
                   PASS if used <= 1.001 else FAIL, used, 1.0, False, "",
                   used=used, note=tr(
                       "{n} kN and {m} kNm at {place}, {combination}",
                       n=_n(n[c, j], 0), m=_n(bent), place=_place(
                           p.at[j]), combination=p.names[c])))
    # Where it bends more than it is pressed it is a slab: as deep as one may
    # be pressed (14.6.4.3).
    fy, worst = code.fyd("CA-50"), None
    for way, k, i, deep in (("up", 1, 6, .008), ("along", 0, 5, .020)):
        slab_ = p.inner & (-p.f[:, :, i] < .1 * w.t * w.concrete.fcd)
        d = w.t - max(w.covers) - deep
        bent = np.abs(p.f[:, :, k]) + np.abs(p.f[:, :, 2])
        if way == "up":
            bent = np.maximum(bent + more, least + more)
        bent = np.where(slab_, _shared(p, np.where(p.inner, bent - np.minimum(
            p.f[:, :, i], 0) * (d - w.t / 2), 0.0), way), 0.0)
        c, j = np.unravel_index(bent.argmax(), bent.shape)
        got = float(cs.flexure(w.concrete, fy, bent[c, j], 1.0, d,
                               most=1.0)[2])
        if bent[c, j] > 0 and (worst is None or got > worst[0]):
            worst = got, way, c, j
    if worst is not None:
        got, way, c, j = worst
        keep(compared("How deep the wall is pressed where it bends (x/d)",
                      "14.6.4.3", got, cs.DEEPEST, False, "", slack=1e-6,
                      used=got / cs.DEEPEST, note=tr(
                          "{place}, {combination}", place=_place(p.at[j]),
                          combination=p.names[c])))
    t = np.where(p.inner, np.abs(p.f[:, :, 7]), 0.0) / w.t
    c, j = np.unravel_index(t.argmax(), t.shape)
    most = .27 * (1 - w.concrete.grade / 250) * w.concrete.fcd
    keep(compared("Shear in the plane of the wall", "17.4.2.2", most, float(
        t[c, j]), unit="MPa", slack=1e-3, used=float(t[c, j]) / most))


def _sheared(w: Wall, p: Part, steel: dict, keep) -> None:
    """The shear across it, at d from what holds it (19.4.1)."""
    d = w.t - max(w.covers) - .010
    clear = p.inner & (p.at[:, 1] >= d - 1e-6) & (
        w.free | (p.at[:, 1] <= p.high - d + 1e-6))
    for e, at in enumerate((p.at[:, 0], p.shell.long - p.at[:, 0])):
        if p.ends[e] is not None:
            clear &= at >= w.t / 2 + d - 1e-6
    if not clear.any():
        return
    q = np.where(clear, np.hypot(p.f[:, :, 3], p.f[:, :, 4]), 0.0)
    c, j = np.unravel_index(q.argmax(), q.shape)
    ratio = min(max(steel["left", way][j], steel["right", way][j]) / d
                for way in ("up", "along"))
    pulled = max(float(p.f[c, j, 5:7].max()) / w.t, 0.0)
    takes = float(slab.shear_alone(w.concrete, d, ratio)) - .15 * pulled * d
    keep(compared(
        "Shear across the wall without stirrups", "19.4.1", takes,
        float(q[c, j]), unit="kN/m", slack=1e-6, used=float(q[c, j]) / max(
            takes, 1e-6), note=tr("at {x}, {combination}", x=_place(
                p.at[j]), combination=p.names[c])))


def _cracked(w: Wall, p: Part, have: dict, keep) -> None:
    """The widest crack (17.3.3)."""
    if w.leaks:
        keep(Check("Crack of a wall that holds water", "13.4.3", UNVERIFIED,
                   note=tr("the code asks for less than its table without "
                           "saying how much: say it in Criteria")))
    cracks = cs.cracking(w.concrete, w.t ** 3 / 12, w.t / 2, "rect",
                         for_sag=False)
    for (face, way), some in have.items():
        sign = 1 if face == "left" else -1
        got = _have(w, some, p.spot)
        m = sign * p.frequent[:, :, 1 if way == "up" else 0]
        n = p.frequent[:, :, 6 if way == "up" else 5]
        ask = np.where(p.inner & (got > 1e-7), m + np.maximum(
            n, 0) * w.t / 6, 0.0)
        c, j = np.unravel_index(ask.argmax(), ask.shape)
        if ask[c, j] <= cracks:
            continue
        thick = max(some, key=lambda x: x.d)
        d = w.t / 2 + thick.z
        moment = float(m[c, j] - n[c, j] * (d - w.t / 2))
        area = float(got[j])
        x, second = cs.cracked(1.0, d, area, code.E_S / w.concrete.ecs)
        stress = max(code.E_S / w.concrete.ecs * max(moment, 0) * (
            d - x) / second + float(n[c, j]) / area, 0.0)
        reach = min(w.t - d + 7.5 * thick.d, w.t - x)
        wide = cs.crack(thick.d, thick.steel, stress, area / reach,
                        w.concrete)
        keep(compared("Widest crack of the wall", "17.3.3.2", wide, w.widest,
                      False, "mm", slack=1e-6, used=wide / w.widest,
                      note=tr("{face}, {place}", face=_face(face),
                              place=_place(p.at[j]))))


# ---- its bars -------------------------------------------------------------------------------------

def design(w: Wall, criteria) -> Design:
    """The bars of a wall, held against its forces; more of them where the
    crack asks for it."""
    kinds = {"up": criteria.bars("wall_up"),
             "along": criteria.bars("wall_level")}
    more = 1.0
    out = None
    for _try in range(5):
        rods, left = [], []
        for p in w.parts:
            rods += _meshes(w, p, kinds, more, left)
            rods += _beside_holes(w, p) + _ties(w, p)
        out = Design(rods, verify(w, rods), left)
        over = [c.used for c in out.verdict.fails if c.name in (
            "Widest crack of the wall", "Upright bars of the wall",
            "Level bars of the wall", "A metre of the wall, pressed and bent",
            "Shear across the wall without stirrups") and c.used]
        if not over or max(over) > 6:
            break
        more *= min(max(over) * 1.03, 1.6)
    return out


def _zones(at, need, long: float, least: float) -> tuple:
    """A mesh and more at each end: ``(mesh, [(from, to, more), …])``."""
    near = (at > .25 * long) & (at < .75 * long)
    whole = float(need.max(initial=0.0))
    mesh = max(least, float(need[near].max(initial=0.0)))
    if mesh > .8 * whole:
        return max(mesh, whole), []
    out = []
    for end in (0, 1):
        side = at if end == 0 else long - at
        here = (side <= long / 2) & (need > mesh)
        if here.any():
            out.append((end, float(side[here].max()), float(
                need[here].max()) - mesh))
    return mesh, out


def _meshes(w: Wall, p: Part, kinds, more: float, left: list) -> list:
    want, least = asked(w, p), least_of(w, p)
    s, out = p.shell, []
    lap = .45
    for face, sign, cover in (("left", 1, w.covers[0]),
                              ("right", -1, w.covers[1])):
        under = 0.0
        for way in ("up", "along"):
            need = want[face, way][0] * more
            up = way == "up"
            long = p.high if up else s.long
            mesh, extra = _zones(p.at[:, 1 if up else 0], need, long,
                                 least[way])
            thin = least["thin"] if up else THIN
            some = [b for b in kinds[way] if b[1] >= thin - 1e-6
                    and b[1] <= w.t / 8 + 1e-6]
            found = pick(some, mesh * 1.002, w.t, FAR)
            if not found:
                left.append(w.name)
                return out
            steel, d, apart = found[0]
            hold = code.basic_anchorage(w.concrete, steel, d, True)
            lap = math.ceil(max(code.tension_lap(hold, d, 1.0), .30) * 20) / 20
            off = sign * (w.t / 2 - cover - under - d / 2)
            out += _run(w, p, way, off, steel, d, apart, lap, "up" if up
                        else "along", None)
            for end, reach, area in extra:
                got = pick([b for b in some if b[1] >= d - 1e-6],
                           area * 1.002, w.t, apart)
                if not got:
                    left.append(w.name)
                    continue
                st, dd, ap = got[0]
                h2 = code.basic_anchorage(w.concrete, st, dd, True)
                out += _run(w, p, way, off, st, dd, ap, max(lap, h2), "foot"
                            if up and end == 0 else "head" if up else "end",
                            (end, min(reach + h2 + w.t, long)))
            if up and not w.under and w.footing:
                out += _run(w, p, "up", off, steel, d, apart, lap, "starter",
                            (0, lap))
            under = d
    return out


def _run(w: Wall, p: Part, way: str, off: float, steel: str, d: float,
         apart: float, lap: float, use: str, zone) -> list:
    """Equal bars of a face, from end to end or in a ``zone`` ``(end, how
    far)``."""
    s, up = p.shell, way == "up"
    long, wide = (p.high, s.long) if up else (s.long, p.high)
    n = max(math.ceil((wide - .06) / apart - 1e-6), 1)
    spots = np.linspace(.03, wide - .03, n + 1)
    if zone is not None and use != "starter":  # between those of the mesh
        spots = (spots[1:] + spots[:-1]) / 2
    outline = p.outline
    lines = []
    for v in spots:
        a, b = 0.0, long
        if zone is not None:
            a, b = (0.0, zone[1]) if zone[0] == 0 else (long - zone[1], long)
        path = LineString([(v, a), (v, b)] if up else [(a, v), (b, v)])
        for g in getattr(path.intersection(outline), "geoms", None) or [
                path.intersection(outline)]:
            if g.is_empty or g.length < .15:
                continue
            q = np.array(g.coords)
            lo, hi = q[0, 1 if up else 0], q[-1, 1 if up else 0]
            lines.append(_bent(w, p, up, v, lo, hi, off, d, lap, use))
    if not lines:
        return []
    return [Rods(use, steel, d, lines, w.pieces[0], round(
        (wide - .06) / n, 4))]


def _bent(w: Wall, p: Part, up: bool, v, lo, hi, off, d, lap, use) -> list:
    """A bar from ``lo`` to ``hi`` with what follows its ends: into the
    foundation, the wall over it, round a corner, or back across the wall."""
    s = p.shell
    base = np.array(s.a) + s.left * off
    back = -math.copysign(1, off) * s.left
    across = w.t - sum(w.covers) - d

    def at(u, z, more=(0.0, 0.0)):
        q = base + s.way * u + np.asarray(more)
        return float(q[0]), float(q[1]), s.z[0] + float(z)
    if up:
        points = []
        if lo > .01:                      # over an opening
            points = [at(v, lo + w.cover, back * across), at(
                v, lo + w.cover)]
        elif use in ("starter", "foot") and w.footing:
            low = -w.footing + .07
            points = [at(v, low, -back * max(.15, 12 * d)), at(v, low)]
        elif use == "foot" and w.under:
            points = [at(v, -lap)]
        else:
            points = [at(v, .02)]
        if use in ("starter", "foot"):
            points.append(at(v, hi))
        elif hi < p.high - .01:
            points += [at(v, hi - w.cover), at(v, hi - w.cover,
                                               back * across)]
        elif w.over:
            points.append(at(v, p.high + lap))
        else:
            # Across the top and down by the other face, as far as holds it.
            down = .7 * code.basic_anchorage(w.concrete, "CA-50", d, True) \
                - across
            z = p.high - w.cover - d
            points += [at(v, z), at(v, z, back * across)]
            if down > .02:
                points.append(at(v, z - max(down, .10), back * across))
        return points
    points = []
    for e, u in ((0, lo), (1, hi)):
        out = -1 if e == 0 else 1
        whole = u < .01 if e == 0 else u > s.long - .01
        way = p.ends[e] if whole else None
        zone = use == "end" and not whole
        if zone:                          # ends straight in the wall
            tip = [at(u, v)]
        elif way is not None:
            turned = abs(float(way @ s.way)) < .9
            corner = u + out * (w.t / 2 - w.cover - d) if turned else u
            tip = [at(corner, v), at(corner, v, way * lap)]
        else:
            tip = [at(u - out * w.cover, v), at(u - out * w.cover, v,
                                                back * across)]
        points += tip[::-1] if e == 0 else tip
    return points


def _beside_holes(w: Wall, p: Part) -> list:
    """Bars at each side of an opening for those it cuts, two a face at the
    least."""
    out, s = [], p.shell
    hold = code.basic_anchorage(w.concrete, "CA-50", BESIDE, True)
    for (u0, u1), (z0, z1) in s.holes:
        z0, z1 = z0 - s.z[0], z1 - s.z[0]
        lines = []
        for off in (w.t / 2 - w.covers[0] - .025, -w.t / 2 + w.covers[1]
                    + .025):
            base = np.array(s.a) + s.left * off
            for k in (0, 1):
                gap = .05 + k * .05
                for u in (u0 - gap, u1 + gap):
                    if .04 < u < s.long - .04:
                        q = base + s.way * u
                        lines.append([(*q, s.z[0] + max(z0 - hold, .04)), (
                            *q, s.z[0] + min(z1 + hold, p.high - .04))])
                for z in (z0 - gap, z1 + gap):
                    if .04 < z < p.high - .04:
                        a, b = (base + s.way * x for x in (max(
                            u0 - hold, .04), min(u1 + hold, s.long - .04)))
                        lines.append([(*a, s.z[0] + z), (*b, s.z[0] + z)])
        if lines:
            out.append(Rods("hole", "CA-50", BESIDE, lines, w.pieces[0]))
    return out


def _ties(w: Wall, p: Part) -> list:
    """The bars from face to face that keep the two meshes apart."""
    s, lines = p.shell, []
    outline = p.outline.buffer(-.10)
    half = [w.t / 2 - c for c in w.covers]
    for i, z in enumerate(np.arange(.30, p.high - .10, TIES)):
        for u in np.arange(.30 + (i % 2) * TIES / 2, s.long - .10, TIES):
            if not outline.contains(Point(u, z)):
                continue
            q = np.array(s.a) + s.way * u
            a, b = q + s.left * half[0], q - s.left * half[1]
            h = s.z[0] + z
            lines.append([(*(a + s.way * .06), h), (*a, h), (*b, h), (
                *(b + s.way * .06), h)])
    return [Rods("tie", "CA-60", .005, lines, w.pieces[0])] if lines else []

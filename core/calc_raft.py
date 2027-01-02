# SPDX-License-Identifier: GPL-3.0-or-later
"""Rafts: a plate on the ground as on springs (Winkler), analysed by itself
under what the columns and the walls bring it, and then held and given its
bars as a slab is (:mod:`core.calc_slabs`, :mod:`core.calc_slab_bars`): a mesh
at the bottom and one on top, with more bars where they are not enough. What
the ground gives a metre down is said by the user; without it a raft is not
verified. A part of :mod:`core.calc_footings`. kN, m."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import shapely
import shapely.ops
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from core import calc_footings as cf
from core import calc_slab_bars as bars_of
from core import calc_slabs as slabs
from core import nbr6118 as code
from core.calc_beams import _used
from core.calc_checks import UNVERIFIED, Check, compared
from core.calc_slab_bars import Drawn, Sheet
from core.calc_slabs import Field, Floor, Holder
from core.i18n import tr
from core.nbr6120 import WATER
from core.units import localized

#: The side of the pieces a raft is cut in, m, and how many it has at most.
MESH, MANY = .50, 4000
#: How many times over the water the weight is (NBR 6122, 6.2.1.1.3).
FLOATS = 1.1
#: From one chair under the top mesh to the next, m.
CHAIRS = 1.0


@dataclass
class Raft:
    name: str
    pieces: tuple
    plan: Polygon
    z: tuple
    posts: list
    concrete: object
    cover: float
    soil: dict
    buried: float
    windy: np.ndarray
    names: list
    exposure: int
    #: As the slabs have it: one panel, held by its columns.
    floor: Floor | None = None
    #: The pressure on the ground by rare combination and point, and by
    #: ultimate one without its own weight.
    press: np.ndarray = None
    net: np.ndarray = None
    down: np.ndarray = None
    dead: float = 0.0
    why: str = ""
    piles: tuple = ()
    straps: tuple = ()
    kind: str = "raft"
    #: Which of its combinations of service are of an earthquake.
    quaked: np.ndarray | None = None

    @property
    def h(self) -> float:
        return self.z[1] - self.z[0]

    @property
    def d(self) -> float:
        return self.h - self.cover - .012

    @property
    def field(self) -> Field:
        return self.floor.fields[0]

    @property
    def weight(self) -> float:
        """Its own and that of the ground over it, kN/m²."""
        return cf.CONCRETE * self.h + cf.FILL * self.buried


def _spots(row, plan, h: float) -> list[dict]:
    """What a column puts on the raft, by case, as four forces that turn it as
    the column does: ``{case: [loads]}`` in the order of the cases."""
    c = np.array(plan.centroid.coords[0])
    ring = np.array(plan.minimum_rotated_rectangle.exterior.coords)[:4]
    arms = [(p - c) / math.sqrt(3) for p in ring]
    x2, y2 = (sum(a[k] ** 2 for a in arms) for k in (0, 1))
    xy = sum(a[0] * a[1] for a in arms)
    out = []
    for fx, fy, fz, mx, my, _mz in row.astype(float):
        # Taken down to the middle of the raft.
        a, b = my + fx * h / 2, -(mx - fy * h / 2)    # Σ P·x and Σ P·y
        det = x2 * y2 - xy * xy
        p, q = (a * y2 - b * xy) / det, (b * x2 - a * xy) / det
        out.append([{"type": "spot", "slabs": ["r"], "at": [
            float(c[0] + s[0]), float(c[1] + s[1])], "f": [
                0, 0, -(fz / 4 + p * s[0] + q * s[1]), 0, 0, 0]}
            for s in arms])
    return out


def analysed(plan: Polygon, h: float, concrete, spring: float,
             cases: dict) -> dict:
    """The raft on its springs under each case: ``at`` the points, ``down``
    how far each goes, ``of`` which points have forces and ``m`` these, as
    :class:`core.calc_answer.Answer` has them."""
    from core.calc_engine import Calc
    ring = [list(p[:2]) for p in plan.exterior.coords[:-1]]
    k = max(range(1, len(ring)), key=lambda i: abs(ring[i][0] - ring[0][0]))
    nodes = [{"id": f"n{i}", "at": [*ring[i], 0.0]} for i in (0, k)]
    size = max(min(MESH, max(h, .25)), math.sqrt(plan.area / MANY))
    model = {
        "mesh": size, "nodes": nodes, "supports": [
            {"node": "n0", "fix": [True, True, False, False, False, False]},
            {"node": f"n{k}", "fix": [False, True, False, False, False,
                                      False]}],
        "slabs": [{"id": "r", "outline": [[*p, 0.0] for p in ring],
                   "holes": [[[*p[:2], 0.0] for p in g.coords[:-1]]
                             for g in plan.interiors],
                   "t": h, "e": concrete.ecs, "nu": .2, "bed": spring}],
        "cases": [{"id": i, "loads": loads} for i, loads in cases.items()],
        "analyses": [{"id": "all", "sets": [
            {"id": i, "factors": {i: 1.0}} for i in cases]}]}
    calc = Calc()
    try:
        got = calc.analyse(model)
    finally:
        calc.close()
    sets = got["analyses"][0]["sets"]
    at = got["points"].reshape(-1, 3)[:, :2]
    return {"at": at, "of": sets[0]["slabs"]["point"], "down": np.stack([
        -r["moved"].reshape(len(at), 6)[:, 2] for r in sets]),
        "m": np.stack([r["slabs"]["m"].reshape(-1, 8) for r in sets]),
        "triangles": got["triangles"].reshape(-1, 3)}


def raft_of(n: int, plan: Polygon, z: tuple, posts, feet, walls, a, criteria,
            more: dict, margin: float) -> Raft:
    """A raft of the drawing under its columns (``posts`` with their ``feet``
    as :meth:`Answer.feet` has them) and its walls."""
    _c, ult = a.combos("ultimate", False, True)
    _c, rare = a.combos("rare", False, True)
    shaken, more_ = a.combos("shaken", False, True)
    rare = np.vstack([rare, more_]) if shaken else rare
    often_c, often = a.combos("frequent", False, True)
    out = Raft(tr("Raft") + f" [{n}]", (n,), plan, z, posts, more["concrete"],
               more["cover"], more["soil"], more["buried"], more["windy"],
               more["names"], more["exposure"], dead=sum(
                   p.dead for p in posts), quaked=more["quaked"])
    points, lines, _floors = walls
    on = [r for r in points if plan.buffer(.02).contains(Point(r[:2]))
          and abs(r[2] - z[1]) < .60]
    if not posts and not on:
        out.why = tr("neither a column nor a wall stands on it")
        return out
    spring = out.soil.get("spring")
    if not spring:
        out.why = tr("say how much the ground gives: Calculation › Project "
                     "Criteria › Foundation soil › Coefficient of the ground")
        return out
    cases: dict = {i: [] for i in a.order}
    for f, p in zip(feet, posts):
        for i, some in zip(a.order, _spots(f["f"], p.plan, out.h)):
            cases[i] += some
    room = plan.buffer(-.02)
    for x, y, _low, took, _t in on:
        p = shapely.ops.nearest_points(room, Point(x, y))[0]
        for i, (fx, fy, fz, mx, my, _mz) in zip(a.order, took.astype(float)):
            cases[i].append({"type": "spot", "slabs": ["r"], "at": [p.x, p.y],
                             "f": [0, 0, -fz, mx - fy * out.h / 2,
                                   my + fx * out.h / 2, 0]})
    for path, low, load in lines:         # walls that only weigh
        part = path.intersection(room)
        if abs(low - z[1]) < .60 and part.length > .10 and "own" in cases:
            for g in getattr(part, "geoms", (part,)):
                for p, q in zip(g.coords, g.coords[1:]):
                    row = [0, 0, -load, 0, 0, 0]
                    cases["own"].append({
                        "type": "strip", "slabs": ["r"], "from": list(p[:2]),
                        "to": list(q[:2]), "f": [row, row]})
    got = analysed(plan, out.h, out.concrete, spring, cases)
    at = got["at"][got["of"]]
    f = Field(out.name, "r", n, plan, plan.difference(unary_union(
        [p.plan for p in posts])) if posts else plan, out.h, out.concrete,
        (out.cover, out.cover), slabs._turn(plan), spans=_apart(posts, plan))
    f.at = at
    f.names = more["names"]
    f.m = np.tensordot(ult, got["m"][:, :, :3], 1).transpose(2, 0, 1) * margin
    q = np.tensordot(ult, got["m"][:, :, 3:5], 1) * margin
    f.q = np.hypot(q[..., 0], q[..., 1])
    f.inner = shapely.contains_xy(f.clear.buffer(1e-3), *at.T)
    f.spot = slabs._taken_in(f, plan)
    f.service["frequent"] = (None, np.tensordot(
        often, got["m"][:, :, :3], 1).transpose(2, 0, 1),
        [c.id for c in often_c])
    on_it = got["down"][:, got["of"]]
    out.press = rare @ on_it * spring + out.weight
    out.net = ult @ on_it * spring * margin
    out.down = rare @ on_it + out.weight / spring
    out.floor = Floor("", out.name, [f], [
        Holder("column", p.name, p.plan) for p in posts], [], [], (n,), plan,
        [Polygon(h) for h in plan.interiors], criteria["design"],
        more["exposure"], {n: z}, margin, origins={n: (
            (plan.bounds[0] + plan.bounds[2]) / 2,
            (plan.bounds[1] + plan.bounds[3]) / 2)})
    return out


def _apart(posts, plan) -> tuple:
    """How far the columns are from one another, the least and the most."""
    at = [p.at for p in posts]
    near = [min(math.dist(p, q) for q in at if q is not p) for p in at] \
        if len(at) > 1 else [math.sqrt(plan.area)]
    return min(near), max(near)


# ---- the checks --------------------------------------------------------------------------------

def verify(b: Raft, mats) -> slabs.Verdict | cf.Verdict:
    """A raft with its bars, as :mod:`core.calc_slabs` has them."""
    if b.why:
        return cf.Verdict(b, [Check("Strength of the piece", "", UNVERIFIED,
                                    unit="", note=b.why)])
    f, rows = b.field, []
    out = cf.Verdict(b, rows, told={})
    _ground(b, rows)
    maps = slabs.Verdict(b.floor, {}, {}, {})
    slabs._bending(f, mats, b.z, rows, maps)
    out.told["maps"] = maps.maps
    least = least_of(b)
    for name, top in (("bottom", False), ("top", True)):
        have = min(slabs._in_field(f, mats, top, f.turn + t)
                   for t in (0, 90))
        rows.append(compared(
            "Least steel of the bottom" if not top else
            "Least steel of the top", "Table 19.1", have, least[name],
            unit="cm²/m", slack=5e-7, used=_used(least[name], have)))
    c = np.array(f.area.representative_point().coords)
    there = [m for m in mats if m.over(c, 1e-3)[0] > 0]
    if there:
        rows.append(compared(
            "Distance between the bars of the mesh", "20.1", max(
                m.apart for m in there), code.slab_apart(f.h, .010), False))
    slabs._shear(b.floor, f, mats, rows)
    slabs._crack(b.floor, f, mats, b.z, rows)
    for p in b.posts:
        ratio = []
        for way in slabs._both(f.turn):
            at = p.at + np.linspace(-1, 1, 9)[:, None] * (
                p.sides(way)[1] / 2 + 3 * b.d) * np.array((-way[1], way[0]))
            ratio.append(sum(m.area * float(m.over(at, 1e-3).mean())
                             for m in mats if not m.top and abs(float(
                                 m.way @ way)) > .7) / b.d)

        def under(ring, k, _p=p):
            """What the ground takes of it within the ring."""
            in_ = shapely.contains_xy(ring, *f.at.T)
            each = b.net[k, in_].mean() if in_.any() else float(
                slabs.near(f.at, b.net[k], _p.at)[0])
            return max(float(each), 0.0) * ring.intersection(b.plan).area
        rows.append(cf.punched(p, b.plan, b.d, b.d, math.sqrt(max(
            ratio[0] * ratio[1], 1e-9)), b.concrete, under))
    if b.posts:
        cf._pressed_struts(b, rows)
        cf._held(b, rows)
    return out


def _ground(b: Raft, rows) -> None:
    """What it presses the ground with, that no part of it lifts, and that the
    water does not raise it."""
    takes = b.soil.get("pressure")
    most = b.press.max(1)
    f = b.field
    if takes:
        limit = cf.allowed(b, takes)
        k = int((most / limit).argmax())
        rows.append(compared(
            "Pressure on the ground", "NBR 6122, 7.6", float(most[k]), float(
                limit[k]), False, "kN/m²", slack=.01, used=float(
                    most[k] / limit[k]), note=tr("at {x}", x=slabs._place(
                        f.at[int(b.press[k].argmax())]))))
    else:
        rows.append(Check(
            "Pressure on the ground", "NBR 6122, 7.6", UNVERIFIED, float(
                most.max()), unit="kN/m²", note=tr(
                    "say what the ground takes: Calculation › Project "
                    "Criteria › Foundation soil")))
    k, j = np.unravel_index(b.press.argmin(), b.press.shape)
    low = float(b.press[k, j])
    rows.append(compared(
        "The raft stays on the ground", "NBR 6122, 7.6.2", low, 0.0,
        unit="kN/m²", slack=1e-6, note=tr("at {x}", x=slabs._place(f.at[j]))
        if low < 0 else tr("it settles from {a} to {b} mm", a=localized(
            f"{b.down.min() * 1000:.1f}"), b=localized(
                f"{b.down.max() * 1000:.1f}"))))
    water = b.soil.get("water")
    top = b.z[1] + b.buried               # the ground
    if water is not None and top - water > b.z[0]:
        up = WATER * (top - water - b.z[0])
        held = b.weight + b.dead / b.plan.area
        rows.append(compared(
            "Raised by the water", "NBR 6122, 6.2.1.1.3", held / up, FLOATS,
            unit="", slack=1e-3, used=FLOATS * up / held, note=tr(
                "{up} kN/m² up against {down} of what is permanent",
                up=localized(f"{up:.1f}"), down=localized(f"{held:.1f}"))))


def least_of(b: Raft) -> dict:
    """The least steel of each face and way, m² a metre (Table 19.1): the
    bottom under the columns is what the top of a flat slab is over them."""
    full = code.least_ratio(b.concrete) * b.h
    return {"bottom": full, "top": code.SLAB_TWO_WAY * full}


# ---- its bars -------------------------------------------------------------------------------------

@dataclass
class Design(bars_of.Design):
    """As that of the slabs, its bars together too."""

    rods: list = field(default_factory=list)


def design(b: Raft, criteria) -> Design:
    if b.why:
        return Design([], verdict=verify(b, []), left=[b.why])
    f, left = b.field, []
    kinds = sorted({*criteria.bars("slab_bottom"),
                    *criteria.bars("foundation_main")}, key=lambda r: r[1])
    kinds = [k for k in kinds if k[1] >= .008 - 1e-6]
    room = b.plan.buffer(-b.cover, join_style="mitre")
    room = max(shapely.get_parts(room), key=lambda g: g.area)
    room = Polygon(room.exterior) if not room.interiors else room
    least, more = least_of(b), 1.0
    out = None
    for _try in range(4):
        sheets = []
        for face, top in (("low", False), ("high", True)):
            under = 0.0
            for turn in (f.turn, f.turn + 90):
                got = _mesh(b, kinds, room, face, turn % 180, under, least[
                    "top" if top else "bottom"], more)
                if got is None:
                    left.append(b.name)
                    continue
                sheets += got
                under = max(s.d for s in got)
        drawn = [*(Drawn(r.steel, r.d, r.lines, r.host, r.use, r.apart)
                   for r in cf._starters(b)), *_chairs(b)]
        out = completed(b, sheets, drawn)
        out.left = list(dict.fromkeys(left))
        short = [c.used for c in out.verdict.fails if c.name in (
            "Bottom steel", "Top steel", "Widest crack") and c.used]
        if not short or max(short) > 5:
            break
        more *= min(max(short) * 1.03, 1.5)
    return out


def completed(b: Raft, sheets, drawn=None) -> Design:
    """A raft with those meshes, held against its forces; its starters and
    chairs as they were, or made again."""
    if drawn is None:
        drawn = [*(Drawn(r.steel, r.d, r.lines, r.host, r.use, r.apart)
                   for r in cf._starters(b)), *_chairs(b)]
    return Design(list(sheets), list(drawn), rods=[*sheets, *drawn],
                  verdict=verify(b, bars_of.mats(b.floor, sheets)))


def _mesh(b: Raft, kinds, room, face: str, turn: float, under: float,
          least: float, more: float) -> list | None:
    """The lightest bars of one way of a face: a mesh by itself or with more
    where it is not enough."""
    f, best = b.field, None
    top = face == "high"
    for steel, d in kinds:
        deep = b.cover + under + d / 2
        need = bars_of._need(f, turn, top, f.h - deep) * more
        most = float(need.max(initial=0.0))
        leg = math.floor((b.h - b.cover - deep - d) * 100) / 100
        for area in dict.fromkeys((max(most, least), max(least, bars_of._base(
                need, least)))):
            for one in bars_of.pick([(steel, d)], area * 1.002, f.h, .20)[:1]:
                base = Sheet(face, *one, turn, room, deep, f.piece, "mesh",
                             leg=leg, panel=f.name)
                extra = bars_of._extras(f, turn, need, base, kinds)
                if extra is None:
                    continue
                kg = base.kg + sum(s.kg for s in extra)
                if best is None or kg < best[0] - 1e-6:
                    best = kg, [base, *extra]
    return None if best is None else best[1]


def _chairs(b: Raft) -> list:
    """What holds the top mesh up while it is poured."""
    x0, y0, x1, y1 = b.plan.bounds
    room = b.plan.buffer(-.40)
    low, high = b.z[0] + b.cover + .03, b.z[1] - b.cover - .04
    lines = []
    for x in np.arange(x0 + .5, x1, CHAIRS):
        for y in np.arange(y0 + .5, y1, CHAIRS):
            if room.contains(Point(x, y)):
                x_, y_ = float(x), float(y)
                lines.append([(x_ - .20, y_, low), (x_, y_, low), (
                    x_, y_, high), (x_, y_ + .30, high), (x_, y_ + .30, low),
                    (x_ + .20, y_ + .30, low)])
    return [Drawn("CA-50", .010, lines, b.pieces[0], "hold", CHAIRS)] \
        if lines and high > low + .05 else []

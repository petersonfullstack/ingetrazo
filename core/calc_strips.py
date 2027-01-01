# SPDX-License-Identifier: GPL-3.0-or-later
"""The strip footings under walls, by the metre: what each metre of wall
brings down on them, turns them with and pushes them with, against what the
ground takes (NBR 6122:2022) and what their concrete and their bars do (NBR
6118, 22.6; P. S. Bastos, *Sapatas*, 1.7). A part of
:mod:`core.calc_footings`, whose numbers it uses. kN, m."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, Point, box

from core import calc_footings as cf
from core import footing_strength as foot
from core import nbr6118 as code
from core import slab_strength as slab
from core.calc_beams import _used
from core.calc_checks import FAIL, PASS, UNVERIFIED, Check, compared
from core.calc_slab_bars import pick
from core.i18n import tr

#: How much of the strip shares what comes down on it, m.
SHARE = 1.0


@dataclass
class Strip:
    name: str
    pieces: tuple
    #: Its axis in plan, its width and its bottom and top.
    a: tuple
    b: tuple
    width: float
    z: tuple
    edge: float
    #: How wide the wall on it is.
    wall: float
    #: By combination and place: down, how it turns it to the left of its
    #: axis, and what pushes it that way, on a metre; ``rare`` and
    #: ``ultimate``.
    rare: np.ndarray
    ultimate: np.ndarray
    names: list
    windy: np.ndarray
    concrete: object
    cover: float
    soil: dict
    buried: float
    #: Whether a floor on the ground keeps it from sliding.
    tied: bool = False
    piles: tuple = ()
    posts: tuple = ()
    straps: tuple = ()
    why: str = ""
    told: dict = field(default_factory=dict)
    kind: str = "strip"
    #: The names of the columns that stand on it.
    columns: tuple = ()
    #: The flat of its top, when it slopes.
    flat: object = None

    @property
    def h(self) -> float:
        return self.z[1] - self.z[0]

    @property
    def d(self) -> float:
        return self.h - self.cover - .005

    @property
    def long(self) -> float:
        return math.dist(self.a, self.b)

    @property
    def way(self) -> np.ndarray:
        return (np.array(self.b) - self.a) / self.long

    @property
    def left(self) -> np.ndarray:
        return np.array((-self.way[1], self.way[0]))

    @property
    def weight(self) -> float:
        """Its own and that of the ground over it, kN on a metre."""
        solid = self.width * (self.edge + (self.h - self.edge) / 2)
        over = (self.width - self.wall) * (self.h + self.buried) - (
            solid - self.wall * self.h)
        return cf.CONCRETE * solid + cf.FILL * max(over, 0.0)


def coming(s, a) -> list[tuple]:
    """What the walls bring to the ground: ``(x, y, z of their foot, forces
    by case)`` for each point of their feet, as :meth:`Answer.feet` has
    them; the lines of wall that only weigh, ``(path, z, kN/m)``; and the
    floors on the ground."""
    points = []
    for w, nodes, took in a.wall_feet():
        for k, n in enumerate(nodes):
            points.append((*s.nodes[n], took[:, k], w.thickness))
    at = {r["node"]: k for k, r in enumerate(s.model["supports"])}
    lines = []
    for w in s.read.walls:
        if w.load:
            lines.append((LineString(w.path), w.z, w.load))
    from core.calc_answer import TAKEN
    for n in s.propped:
        if n not in at:
            continue
        x, y, z = s.nodes[n]
        under = [w for w in s.read.walls if LineString(w.path).distance(
            Point(x, y)) < .15 and w.z < z]
        if under:
            foot_ = min(w.z for w in under)
            points.append((x, y, foot_, a.supports[:, at[n]] * TAKEN, .15))
    base = {w.id: w.z for w in s.read.walls}
    for wall, p, q, by in s.walls_take:   # of the stairs that lean on them
        n = max(math.ceil(math.dist(p, q) / .25), 1)
        for k in range(n + 1):
            took = np.zeros((len(a.order), 6))
            part = math.dist(p, q) / n * (.5 if k in (0, n) else 1.0)
            for case, each in by.items():
                if case in a.order:
                    took[a.order.index(case), 2] = each * part
            points.append((*(np.array(p) + (np.array(q) - p) * k / n),
                           base[wall], took, .15))
    return points, lines, [g for g in s.read.slabs if g.id in s.on_ground]


def strip_of(n: int, own: dict, kind: dict, plan, z: tuple, points, lines,
             floors, a, more: dict, margin: float) -> Strip | None:
    """A strip of the drawing with what is over it."""
    own = own["shape"]["Strip"]
    p, q = tuple(own["start"]), tuple(own["end"])
    if math.dist(p, q) < .10:
        return None
    ult_c, ult = a.combos("ultimate", False, True)
    _c, rare = a.combos("rare", False, True)
    haunch = kind.get("haunch")
    out = Strip(tr("Strip footing") + f" [{n}]", (n,), p, q, kind["width"],
                z, haunch["edge_thickness"] if haunch else z[1] - z[0], .20,
                np.zeros((0, 0, 3)), np.zeros((0, 0, 3)), [c.id for c in
                                                           ult_c],
                more["windy"], more["concrete"], more["cover"],
                more["soil"], more["buried"])
    on = [r for r in points if plan.buffer(.02).contains(Point(r[:2]))
          and abs(r[2] - z[1]) < .60]
    plain = [(load, float((np.array(path.intersection(plan).centroid.coords[
        0]) - p) @ out.left)) for path, low, load in lines
        if abs(low - z[1]) < .60 and path.intersection(plan).length > .5
        * min(path.length, out.long)]
    dead = sum(load for load, _off in plain)
    out.tied = any(g.outline.distance(plan) < .05 and abs(
        g.top - g.thickness - z[1]) < .60 for g in floors)
    if abs(own.get("bulge") or 0.0) > 1e-3:
        out.why = tr("it is curved: draw it in straight stretches")
        return out
    if out.width < .60 and out.h >= out.width:
        out.why = tr("a beam along the ground: draw it as a beam to have it "
                     "calculated")
        return out
    if not on and not dead:
        out.why = tr("no wall stands on it")
        return out
    if on:
        out.wall = max(r[4] for r in on)
        u = np.array([(np.array(r[:2]) - p) @ out.way for r in on])
        off = np.array([(np.array(r[:2]) - p) @ out.left for r in on])
        f = np.stack([r[3] for r in on], 1)          # case, point, 6
        push = f[:, :, :2] @ out.left
        turn = np.stack([f[:, :, 4], -f[:, :, 3]], -1) @ out.left
        side = turn + f[:, :, 2] * off + push * out.h
        each = np.stack([f[:, :, 2], side, push], -1)
        spots = np.arange(0, max(out.long, SHARE) - SHARE + .01, .25) \
            + min(SHARE, out.long) / 2
        rows = []
        half = min(SHARE, out.long) / 2
        for c in spots:
            # A point at the edge of the metre is half in it.
            part = np.where(np.abs(u - c) < half - .01, 1.0, np.where(
                np.abs(u - c) < half + .01, .5, 0.0))
            low, high = c - half, c + half
            part = np.where((u < .01) & (low < .01) | (
                u > out.long - .01) & (high > out.long - .01), 1.0, part)
            rows.append((each * part[None, :, None]).sum(1) / (2 * half))
        each = np.stack(rows, 1)
    else:
        each = np.zeros((len(a.order), 1, 3))
    out.rare = np.tensordot(rare, each, 1)
    out.ultimate = np.tensordot(ult, each, 1) * margin
    for load, off in plain:               # beside the axis it turns it
        out.rare[:, :, :2] += np.array((load, load * off))
        out.ultimate[:, :, :2] += 1.4 * margin * np.array((load, load * off))
    return out


# ---- the checks --------------------------------------------------------------------------------

def _pressure(b: Strip, n: np.ndarray, m: np.ndarray) -> tuple:
    """The most on the ground and the part of the width that presses."""
    e = np.abs(m) / np.maximum(n, 1e-6)
    inside = e <= b.width / 6
    with np.errstate(divide="ignore", invalid="ignore"):
        most = np.where(inside, n / b.width * (1 + 6 * e / b.width), np.where(
            e < b.width / 2, 2 * n / (3 * (b.width / 2 - e)), np.inf))
    part = np.where(inside, 1.0, np.clip(
        3 * (b.width / 2 - e) / b.width, 0, 1))
    return most, part


def moment(b: Strip) -> tuple:
    """The greatest moment under the middle of the wall and the greatest
    shear at d past its face, on a metre."""
    n, m, _h = np.reshape(b.ultimate, (-1, 3)).T
    keep = {(round(float(p), 1), round(float(abs(q)), 1)) for p, q in zip(
        n, m) if p > 0}
    top = sorted(keep, key=lambda r: -(r[0] * b.width / 8 + r[1] / 2))[:12]
    base = box(-.5, -b.width / 2, .5, b.width / 2)
    way = np.array((0.0, 1.0))
    most, shear = 0.0, 0.0
    own = b.weight                        # goes straight to the ground
    far = b.wall / 2 + b.d
    for p, q in top:
        plane = foot.pressure(base, p + own, 0.0, q)
        if plane is None:
            return math.inf, math.inf
        _v, at = foot.bending(plane, way, 0.0)
        most = max(most, at - p * b.wall / 8 - own * b.width / 8)
        v, _at = foot.bending(plane, way, far)
        shear = max(shear, v - own * max(.5 - far / b.width, 0.0))
    return most, shear


def verify(b: Strip, rods) -> cf.Verdict:
    if b.why:
        return cf.Verdict(b, [Check("Strength of the piece", "", UNVERIFIED,
                                    unit="", note=b.why)])
    rows: list = []
    n = b.rare[:, :, 0] + b.weight
    most, part = _pressure(b, n, b.rare[:, :, 1])
    takes = b.soil.get("pressure")
    grown = most / np.where(b.windy, cf.WIND, 1.0)[:, None]
    k, j = np.unravel_index(grown.argmax(), grown.shape)
    if not np.isfinite(grown).all():
        rows.append(Check("The footing turns over", "NBR 6122, 6.2.1.1.2",
                          FAIL, unit="", used=10.0, note=tr(
                              "the load falls out of its base")))
    elif takes:
        limit = takes * (cf.WIND if b.windy[k] else 1.0)
        rows.append(compared(
            "Pressure on the ground", "NBR 6122, 6.3.2", float(most[k, j]),
            limit, False, "kN/m²", slack=.01, used=float(most[k, j]) / limit,
            how=f"σ = N/B·(1 + 6e/B) = {cf._n(n[k, j])}/{cf._n(b.width, 2)}"
                f"·(1 + 6·{cf._n(abs(b.rare[k, j, 1]) / n[k, j], 3)}"
                f"/{cf._n(b.width, 2)})"))
    else:
        rows.append(Check(
            "Pressure on the ground", "NBR 6122, 6.3.2", UNVERIFIED, float(
                most[k, j]), unit="kN/m²", note=tr(
                    "say what the ground takes: Calculation › Project "
                    "Criteria › Foundation soil")))
    rows.append(compared(
        "Part of the base that presses", "NBR 6122, 7.6.2", float(
            part.min()), cf.PRESSED, unit="", slack=1e-3))
    rows.append(compared("Least side of a footing", "NBR 6122, 7.7.1",
                         b.width, .60))
    _steady(b, n, rows)
    m, v = moment(b)
    if not math.isfinite(m):
        return cf.Verdict(b, rows)
    need = float(foot.tie(m, b.d))
    main = _of(rods, "mesh", b.left)
    rows.append(compared(
        "Bottom steel of the footing", "17.2.2, 22.6.4", main, need,
        unit="cm²/m", slack=1e-6 + .001 * need, used=_used(need, main),
        note=tr("{m} kNm on a metre", m=cf._n(m)), how=(
            f"As = Md/(0,85·d·fyd) = {cf._n(m * 100, 0)}/(0,85·"
            f"{cf._n(b.d * 100)}·43,48)")))
    least = max(code.SECONDARY_LEAST, .2 * need)
    along = _of(rods, "mesh", b.way)
    rows.append(compared(
        "Bars along the strip", "20.1", along, least, unit="cm²/m",
        slack=1e-6, used=_used(least, along)))
    if b.columns:
        rows.append(Check(
            "Columns on the strip: bending along it and punching",
            "22.6.2.2, 19.5", UNVERIFIED, unit="", note=tr(
                "{names}: what they bend it along its length is not worked "
                "out; a pad under each, or a footing for them all, is",
                names=", ".join(b.columns))))
    for r in rods:
        if r.use == "mesh" and r.apart:
            rows.append(compared("Distance between the bars of the footing",
                                 "20.1", r.apart, .33 if abs(float(
                                     cf._flat(r.lines[0])[2] @ b.way)) > .7
                                 else cf.FAR, False, slack=2e-3))
    mine = [r for r in rods if r.use == "mesh" and abs(float(cf._flat(
        r.lines[0])[2] @ b.left)) > .7]
    if mine:
        d = max(r.d for r in mine)
        leg = min(cf._flat(r.lines[0])[3] for r in mine)
        aba = (b.width - b.wall) / 2
        rows.append(compared(
            "Bars held at the edge of the footing", "22.6.4.1.1",
            leg if aba <= b.h else leg + aba - b.h, code.basic_anchorage(
                b.concrete, mine[0].steel, d, True) * min(_used(
                    need, main), 1.0), slack=5e-3))
    stiff = b.h >= (b.width - b.wall) / 3 - 1e-6
    if not stiff:
        takes = float(slab.shear_alone(b.concrete, b.d, main / b.d))
        rows.append(compared(
            "Shear of the footing without stirrups", "19.4.1", takes, v,
            unit="kN/m", slack=.01, used=v / takes))
    rows.append(Check(
        "The footing is stiff" if stiff else "The footing is flexible",
        "22.6.1", PASS, unit="", note=tr(
            "its height is a third of what it goes past the wall on both "
            "sides, or more") if stiff else tr(
                "it was held against shear")))
    return cf.Verdict(b, rows)


def _steady(b: Strip, n, rows) -> None:
    """Turning over and sliding across it."""
    held = np.maximum(n, 1e-6) / foot.HELPS
    m, h = np.abs(b.rare[:, :, 1]), np.abs(b.rare[:, :, 2])
    turn = float((foot.PUSHES * m / (held * b.width / 2)).max())
    if turn > .02:
        rows.append(compared("Turning over", "NBR 6122, 6.2.1.1.2", turn,
                             1.0, False, "", slack=1e-3, used=turn))
    if h.max() < .5:
        return
    if b.tied:
        rows.append(Check("Sliding", "NBR 6122, 7.6.3", UNVERIFIED, float(
            h.max()), unit="kN/m", note=tr(
                "the floor on the ground beside it takes it: that the floor "
                "takes this push is for a check of its own")))
        return
    rough = b.soil.get("friction")
    k = np.unravel_index((h / held).argmax(), h.shape)
    if not rough:
        rows.append(Check(
            "Sliding", "NBR 6122, 6.2.1.1.2", UNVERIFIED, float(h[k]),
            unit="kN/m", note=tr("say the friction of the ground: Calculation"
                                 " › Project Criteria › Foundation soil")))
        return
    takes = float(held[k]) * rough / foot.GROUND
    push = foot.PUSHES * float(h[k])
    rows.append(compared("Sliding", "NBR 6122, 6.2.1.1.2", push, takes,
                         False, "kN/m", slack=.01, used=push / takes))


def _of(rods, use: str, way) -> float:
    """The steel of a use along a way, m² of CA-50 on a metre."""
    out = 0.0
    for r in rods:
        if r.use == use and r.lines and r.apart and abs(float(cf._flat(
                r.lines[0])[2] @ way)) > .95:
            out += code.area(r.d) / r.apart * code.YIELD[r.steel] \
                / code.YIELD["CA-50"]
    return out


# ---- its bars -------------------------------------------------------------------------------------

def design(b: Strip, criteria) -> cf.Design:
    if b.why:
        return cf.Design([], verify(b, []), [b.why])
    kinds = sorted({*criteria.bars("slab_bottom"),
                    *criteria.bars("foundation_main")}, key=lambda r: r[1])
    m, _v = moment(b)
    if not math.isfinite(m):
        return cf.Design([], verify(b, []), [b.name])
    need = float(foot.tie(m, b.d))
    rods, left = [], []
    half, z = b.width / 2 - b.cover, b.z[0] + b.cover

    def at(u, v, w):
        q = np.array(b.a) + b.way * u + b.left * v
        return float(q[0]), float(q[1]), float(w)
    got = pick([k for k in kinds if k[1] >= .0063 - 1e-6], max(
        need, code.SECONDARY_LEAST) * 1.002, b.h, cf.FAR)
    if not got:
        return cf.Design([], verify(b, []), [b.name])
    steel, d, apart = got[0]
    up = max(b.edge - 2 * b.cover, .10)
    n = max(math.ceil((b.long - 2 * b.cover) / apart), 1)
    ends = np.linspace(b.cover + .01, b.long - b.cover - .01, n + 1)
    rods.append(cf.Rods("mesh", steel, d, [[at(u, -half, z + up), at(
        u, -half, z + d / 2), at(u, half, z + d / 2), at(u, half, z + up)]
        for u in ends], b.pieces[0], round((b.long - 2 * b.cover) / n, 4)))
    low = max(code.SECONDARY_LEAST, .2 * need) * 1.002
    s2, d2, a2 = pick(kinds, low, b.h, .30)[0]
    n = max(math.ceil(2 * half / a2), 1)
    long = LineString([(b.cover, 0), (b.long - b.cover, 0)]).length
    rods.append(cf.Rods("mesh", s2, d2, [[at(b.cover, v, z + d + d2 / 2), at(
        b.cover + long, v, z + d + d2 / 2)] for v in np.linspace(
            -half + .02, half - .02, n + 1)], b.pieces[0], round(
                (2 * half - .04) / n, 4)))
    return cf.Design(rods, verify(b, rods), left)

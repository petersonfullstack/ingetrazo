# SPDX-License-Identifier: GPL-3.0-or-later
"""The bars of steel of the structure — beams, columns, and those of frames,
trusses and braces — held against NBR 8800:2024 with the forces of the
analysis: slenderness, tension, compression, bending both ways, shear, torsion,
what stands on their flanges and how far they go down. What each resists is
of :mod:`core.steel_strength`; here is where each is held, how long it is
between what holds it, and which combination asks for the most.

A bar is held at a point, one way, where another that goes that way comes to
it, where a floor is one piece, or on the ground; the second order of the
whole is in the forces already (4.10.7), so that its length is the real one
(4.10.6.1), and that of the bar by itself is B1 (Annex C)."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field, replace

import numpy as np
from shapely.geometry import LineString, Point

from core import calc_criteria, calc_read, calc_walk, nbr6120
from core import calc_cold, calc_steel_fire
from core import steel_strength as steel
from core.calc_answer import MY, MZ, N, T, UZ, VY, VZ, Along
from core.calc_checks import FAIL, PASS, UNVERIFIED, Check
from core.calc_model import Structure
from core.i18n import tr
from core.cold_formed import Cold
from core.steel_strength import MPA, Profile, Unfit
from core.units import localized

CODE = "NBR 8800, "
#: Under this part of its shear strength the twist of an open section is only
#: of the numbers.
NO_TWIST = 1e-3


@dataclass
class Part:
    """A stretch of a bar of one piece and one profile."""

    a: float
    b: float
    piece: int
    profile: Profile | None
    why: str = ""
    #: Of a column that works with concrete
    #: (:class:`core.composite_strength.Mixed`).
    mixed: object = None


@dataclass
class Member:
    """Bars of steel in a row: a line of beams, a stack of columns or a bar of
    a frame."""

    name: str
    #: ``beam``, ``column`` or ``bar``.
    kind: str
    pieces: tuple
    of: Along
    parts: list
    #: Where it is held against bending about its strong axis and about its
    #: weak one, and where against turning; free tips are not in them.
    strong: list
    weak: list
    #: Whether a slab holds its top flange all along, and whether one lies on
    #: it: by part of the length, ``(from, to)``.
    slab: list = field(default_factory=list)
    fixed: bool = False
    #: Whether the roof, screwed to it, holds its top flange.
    tiled: bool = False
    #: Where it goes on over another bar that carries it.
    rests: list = field(default_factory=list)
    #: Where something comes to it and does not hold it sideways.
    idle: list = field(default_factory=list)
    #: ``(where, kN by case, how long along it)`` of what stands on it.
    loads: list = field(default_factory=list)
    #: What its deflection is held to: ``(L over it, the most, clause)``.
    sags: tuple = (350, None, "Table B.1")
    margin: float = 1.0
    fy: float = 250 * MPA
    fu: float = 400 * MPA
    #: What is left of its stiffness in the analysis (4.10.7.1.2).
    stiff: float = 1.0
    storey: str = ""
    #: How long it is taken for, by the user: along each axis, by piece.
    betas: dict = field(default_factory=dict)
    #: Where each piece starts and ends along it: ``{piece: (x, x, node,
    #: node)}``, the start as it is drawn.
    ends: dict = field(default_factory=dict)
    #: Its joints (:class:`core.calc_joints.Joint`).
    joints: list = field(default_factory=list)
    #: Its spans as who walks on the floor feels them
    #: (:class:`core.calc_walk.Bay`).
    bays: list = field(default_factory=list)
    #: What each piece has to stand in a fire, None when nothing was said
    #: (:class:`core.calc_fire.Fire`), what protects it and, of a column,
    #: whether its foot is held from turning
    #: (:mod:`core.calc_steel_fire`).
    fires: dict = field(default_factory=dict)
    shield: object = None
    rooted: bool = False
    #: The bars by piece, for the joints between them, and what was found of
    #: this one.
    others: dict = field(default_factory=dict, repr=False)
    #: What its torsion does to it (:func:`twist_at`), and where it is under a
    #: slab on a steel deck.
    turned: dict = field(default_factory=dict, repr=False)
    decked: list = field(default_factory=list)
    burnt: dict | None = field(default=None, repr=False)
    answer: object = field(default=None, repr=False)

    @property
    def long(self) -> float:
        return float(self.of.x[-1] - self.of.x[0])

    def beta(self, x: float) -> tuple:
        """What the user says of its length for buckling at ``x``."""
        return next((self.betas[n] for n, (a, b, *_more) in self.ends.items()
                     if n in self.betas and a - 1e-6 <= x <= b + 1e-6),
                    (None, None))

    @property
    def kg(self) -> float:
        return sum((p.b - p.a) * p.profile.mass
                   for p in self.parts if p.profile)


# ---- out of the structure ---------------------------------------------------------------

def _holding(s: Structure, fixed: bool = False):
    """What holds a node: ``held(node, way, own)`` is whether something other
    than the pieces ``own`` holds it that way, a unit vector. ``held.beam``
    is the same of a beam sideways, which asks for more (4.10.6.1): what
    comes to it has to go on to a column that goes down to the ground, or to
    a floor that holds it, or to a wall. The slab counts for the beams when
    they are ``fixed`` to it, and what stands on the beam holds nothing."""
    ground = {r["node"]: r["fix"] for r in s.model["supports"]}
    floors = {n for f in s.model["floors"] if len(f["nodes"]) > 1
              for n in f["nodes"]}
    stub = defaultdict(set)
    for m in s.model["members"]:
        if m["kind"] == "stub":
            stub[m["i"]].add(m["j"])
            stub[m["j"]].add(m["i"])
    ends = defaultdict(list)
    for b in s.bars.values():
        if b.kind == "rib":
            continue
        p, q = np.array(s.nodes[b.i]), np.array(s.nodes[b.j])
        way = (q - p) / max(np.linalg.norm(q - p), 1e-9)
        ends[b.i].append((b, way))
        ends[b.j].append((b, way))

    def near(node):
        return (node, *stub[node])

    def there(node) -> bool:
        """Whether something keeps a node where it is."""
        return any(n in ground or n in floors or len(ends[n]) > 1
                   for n in near(node)) or sum(
                       len(ends[n]) for n in near(node)) > 1

    def held(node, way, own) -> bool:
        flat = abs(way[2]) < .5
        for n in near(node):
            if n in ground or (flat and n in floors):
                return True
            for b, to in ends[n]:
                if b.piece in own or abs(float(to @ way)) < .30:
                    continue
                if there(b.j if b.i == n else b.i):
                    return True
        return False
    walls = [LineString(w.path) for w in s.read.shells if len(w.path) > 1]

    #: The foot of each column, by its top.
    foot = {}
    for b in s.bars.values():
        if b.kind == "column":
            low, high = sorted((b.i, b.j), key=lambda n: s.nodes[n][2])
            foot[high] = low

    def beam(node, way, own) -> bool:
        seen, left = {node}, [(node, fixed)]
        while left:                       # along what comes to it
            here, slab = left.pop()
            if any(n in ground or slab and n in floors for n in near(
                    here)) or any(w.distance(Point(s.nodes[here][:2])) < .20
                                  for w in walls):
                return True
            # Down the column it is on, which its floor holds.
            on = [(foot[n], True) for n in near(here) if n in foot]
            on += [(b.j if b.i == n else b.i, fixed) for n in near(here)
                   for b, to in ends[n] if b.piece not in own
                   and b.kind != "column" and abs(float(to @ way)) >= .30]
            for far in on:
                if far[0] not in seen:
                    seen.add(far[0])
                    left.append(far)
        return False
    held.beam = beam
    held.met = lambda node, way, own: any(
        b.piece not in own and (way is None or abs(float(to @ way)) >= .30)
        for n in near(node) for b, to in ends[n])
    return held


def _axes(p, q, turn: float | None = None) -> tuple:
    """The way a bar goes, and those of its section: across its width and up
    its height. ``turn``: of a column."""
    along = (q - p) / np.linalg.norm(q - p)
    if turn is not None:
        c, n = math.cos(turn), math.sin(turn)
        return along, np.array((c, n, 0.0)), np.array((-n, c, 0.0))
    across = np.cross((0.0, 0.0, 1.0), along)
    if np.linalg.norm(across) < 1e-6:
        across = np.array((0.0, 1.0, 0.0))
    across /= np.linalg.norm(across)
    return along, across, np.cross(along, across)


def _merged(at, slack: float = .05) -> list:
    out: list = []
    for x in sorted(at):
        if not out or x - out[-1] > slack:
            out.append(float(x))
    return out


class _Profiles:
    """The profiles of the pieces, asked of the engine once each."""

    def __init__(self, link) -> None:
        self.link, self.kept = link, {}

    def of(self, piece: int) -> tuple:
        """``(profile, why not)``."""
        kind = self.link.project["elements"][str(piece)]["type"]
        if kind not in self.kept:
            try:
                name = self.link.query("type_get", type=kind)["params"].get(
                    "profile")
                if not name:
                    raise Unfit(tr("no profile in its type"))
                self.kept[kind] = steel.profile(self.link.query(
                    "profile_get", profile=name)), ""
            except Unfit as why:
                self.kept[kind] = None, str(why)
        return self.kept[kind]


def _steel(criteria, piece, profile) -> tuple[float, float]:
    usual = criteria["metal"]["cold"] if isinstance(profile, Cold) \
        else criteria["steel"]
    fy, fu = criteria.steels(True)[criteria.own(piece).get(
        "steel", usual)]
    return fy * MPA, fu * MPA


def members_of(s: Structure, answer, link, criteria, scene) -> list[Member]:
    """Every bar of steel of the structure."""
    fixed = bool(criteria["metal"]["slab_holds"])
    held, profiles, out = _holding(s, fixed), _Profiles(link), []
    stiff = answer.sway_of_steel.get("stiff", 1.0)
    ground = {r["node"]: r["fix"] for r in s.model["supports"]}
    roofs = {p.storey for p in s.panels
             if s.uses.get(p.id) and all(u.startswith("roof.")
                                         for u in s.uses[p.id])}
    on_top = _standing(s, answer)
    posts = {n for b in s.bars.values() if b.kind == "column"
             for n in (b.i, b.j)}
    posts |= {n for q in s.model["members"] if q["kind"] == "stub"
              for n in (q["i"], q["j"]) if {q["i"], q["j"]} & posts}
    # The bars of steel that go by each node, but for rods.
    by_node = defaultdict(list)
    for line in s.lines:
        size = s.bars[line.bars[0]].section
        if size.steel and min(size.size) > .03:
            for n in line.nodes:
                by_node[n].append(line)
    said = {k: ((s.held or {}).get(k) or {}) for k in ("beams", "columns")}

    for line in s.lines:
        first = s.bars[line.bars[0]]
        if not first.section.steel:
            continue
        of = answer.line(line)
        at, x = [0.0], 0.0
        for i, j in zip(line.nodes, line.nodes[1:]):
            x += math.dist(s.nodes[i], s.nodes[j])
            at.append(x)
        parts = _parts([(a, b, s.bars[n].piece) for n, a, b in zip(
            line.bars, at, at[1:])], profiles)
        own = set(line.pieces)
        strong, weak, idle = [], [], []
        for k, (node, x) in enumerate(zip(line.nodes, at)):
            m = min(k, len(line.nodes) - 2)
            p, q = (np.array(s.nodes[line.nodes[n]]) for n in (m, m + 1))
            _along, across, up = _axes(p, q)
            # The ends of a bar of a truss are held by what it is tied to.
            if held.beam(node, across, own) or line.storey == "bars" and (
                    k in (0, len(at) - 1) and held.met(node, None, own)):
                weak.append(x)
            elif held.met(node, across, own):
                idle.append(x)
            if held(node, up, own):
                strong.append(x)
        if line.storey != "bars":
            strong = [u for u, _n in of.marks]
        m = Member(line.name, "bar" if line.storey == "bars" else "beam",
                   tuple(line.pieces), of, parts, _merged(strong),
                   _merged(weak), storey=line.storey, stiff=stiff,
                   margin=criteria["margin"]["beam"], fixed=fixed)
        m.fy, m.fu = _steel(criteria, line.pieces[0], parts[0].profile)
        # The roof lies on what is level and carries no other bar.
        carries = False
        for n, w in zip(line.nodes[1:-1], at[1:-1]):
            others = [q for q in by_node[n] if q is not line]
            if not others or any(abs(u - w) < .06 for u, _n in of.marks):
                continue
            # Where neither ends, the one that is surely the lesser goes on
            # over the other; in doubt the roof helps none of them.
            if all(n not in (q.nodes[0], q.nodes[-1]) and _bears(
                    s, line, by_node, posts) < _bears(s, q, by_node, posts)
                    for q in others):
                m.rests.append(w)
            else:
                carries = True
        m.tiled = criteria["metal"]["tiles_hold"] and (
            line.storey == "bars" or line.storey in roofs) and abs(
                s.nodes[line.nodes[0]][2] - s.nodes[line.nodes[-1]][2]
                ) < .02 * at[-1] and not carries
        m.idle = _merged(idle)
        m.answer = answer
        for piece in line.pieces:
            rows = [(s.bars[n], a, b) for n, a, b in zip(line.bars, at, at[
                1:]) if s.bars[n].piece == piece]
            place = {}
            for b, u, v in rows:
                k = line.bars.index(b.id)
                ahead = b.i == line.nodes[k]
                place[b.i], place[b.j] = (u, v) if ahead else (v, u)
            first_ = min(rows, key=lambda r: r[0].span[0])[0].i
            last_ = max(rows, key=lambda r: r[0].span[1])[0].j
            m.ends[piece] = place[first_], place[last_], first_, last_
        m.slab = _under_slabs(s, line)
        m.decked = _under_slabs(s, line, True)
        m.loads = on_top.get(line.name, [])
        most = .015 if criteria["design"]["walls"] and line.storey \
            not in roofs and line.storey != "bars" else None
        m.sags = (500 if m.loads else 250 if line.storey == "bars"
                  or line.storey in roofs else 350, most, "Table B.1")
        out.append(m)

    if criteria["metal"]["walk"]:
        calc_walk.bays(s, out, criteria["metal"]["damps"])

    turns = {c.id: c.turn for c in s.read.columns}
    for stack in s.stacks:
        lifts = [k for k in answer.lifts(stack)
                 if s.bars[k.bar].section.steel]
        if not lifts:
            continue
        of = _climb(answer, lifts)
        parts = _parts([(s.nodes[s.bars[k.bar].i][2], s.nodes[s.bars[
            k.bar].j][2], k.piece) for k in lifts], profiles)
        for part in parts:
            part.mixed = calc_read.mixed_of(criteria, part.piece,
                                            part.profile)
        nodes = {}
        for k in lifts:
            b = s.bars[k.bar]
            nodes[b.i] = nodes[b.j] = k.piece
        own, strong, weak = set(stack.pieces), [], []
        for node, piece in nodes.items():
            _a, across, up = _axes(np.zeros(3), np.array((0, 0, 1.0)),
                                   turns[piece])
            z = s.nodes[node][2]
            # Bent about its strong axis it goes up its height.
            if held(node, up, own):
                strong.append(z)
            if held(node, across, own):
                weak.append(z)
        mine = tuple(dict.fromkeys(k.piece for k in lifts))
        m = Member(stack.name, "column", mine, of, parts,
                   _merged(strong), _merged(weak), stiff=stiff,
                   margin=criteria["margin"]["column"], betas={
                       n: (v[1], v[0]) for n in mine if any(v := (said[
                           "columns"].get(str(n)) or {}).get(
                               "length") or criteria["beta"]["steel"])})
        m.fy, m.fu = _steel(criteria, lifts[0].piece, parts[0].profile)
        m.answer = answer
        m.rooted = all(ground.get(s.bars[lifts[0].bar].i, [False] * 6)[3:5])
        for piece in mine:
            own_ = [s.bars[k.bar] for k in lifts if k.piece == piece]
            m.ends[piece] = (s.nodes[own_[0].i][2], s.nodes[own_[-1].j][2],
                             own_[0].i, own_[-1].j)
        out.append(m)
    calc_steel_fire.asked(s, out, criteria)
    return out


def _bears(s: Structure, line, by_node, posts) -> tuple:
    """How likely a line is to carry the ones it crosses, to be compared:
    first by how many of its ends are on columns, then by how near one another
    the others cross it, in tenths of a metre."""
    at, x = [], 0.0
    for k, n in enumerate(line.nodes):
        if k:
            x += math.dist(s.nodes[line.nodes[k - 1]], s.nodes[n])
        if k in (0, len(line.nodes) - 1) or len(by_node[n]) > 1:
            at.append(x)
    return (sum(n in posts for n in (line.nodes[0], line.nodes[-1])),
            -round(10 * x / max(len(at) - 1, 1)))


def _climb(answer, lifts) -> Along:
    """Lifts one on another, by height."""
    parts = [answer.lift(k) for k in lifts]
    out = Along(np.concatenate([p.x for p in parts]), np.concatenate(
        [p.v for p in parts], 1), True, True)
    out.middle = np.concatenate([np.full(len(p.x), (p.x[0] + p.x[-1]) / 2)
                                 for p in parts])
    out.spans = [(float(p.x[0]), float(p.x[-1]), True) for p in parts]
    out.marks = [(float(parts[0].x[0]), "")] + [
        (float(p.x[-1]), k.storey) for k, p in zip(lifts, parts)]
    return out


# ---- the joints -----------------------------------------------------------------------------

#: What an exceptional combination is divided by, to be held against the
#: factors of the others: the lesser of 1.10/1.00 and 1.35/1.15.
ODD = 1.10


def joints_of(s: Structure, answer, link, members, criteria, bases) -> None:
    """The joints the model has at the ends of its bars of steel, each with
    the forces there and what it is joined to."""
    from core import calc_joints, steel_code
    rows = link.query("steel_list")["joints"]
    of = {n: m for m in members for n in m.pieces}
    under = {p.piece: b for b in bases for p in getattr(b, "posts", ())}
    near = _Around(s, answer, members)
    fck = criteria.concrete("foundation").grade
    for row in rows:
        m = of.get(int(row["member"]))
        if m is None:
            continue
        got = link.query("element_get", id=row["id"])
        p, derived = got["params"], got.get("derived") or {}
        kind = steel_code.kind_of(steel_code.engine_code(p["kind"]), p[
            "params"])
        if kind is None:
            continue
        piece = int(row["member"])
        end = steel_code.engine_code(p["end"])
        a, b, first, last = m.ends[piece]
        x, node, into = (b, last, a - b) if end == "end" else (
            a, first, b - a)
        part = next((q for q in m.parts if q.piece == piece), None)
        profile = part.profile if part else None
        found, factors = answer.combos("ultimate", True, m.of.column)
        side = None
        if end != "base":
            side = near.side(m, piece, node, into, found, factors)
            if side is not None and side.column and side.profile:
                deep = side.profile.d if side.flange else side.profile.tw
                x += math.copysign(min(deep / 2, abs(into) / 4), into)
        odd = np.array([ODD if c.kind == "exceptional" else 1.0
                        for c in found])
        tip = b if end == "end" else a
        tip = float(np.abs(_at(m.of, factors, tip, tip + into)[:, MY]).max())
        f = _at(m.of, factors, x, x + into) * m.margin / odd[:, None]
        j = calc_joints.Joint(
            int(row["id"]), row.get("mark") or f"[{row['id']}]", kind, p[
                "params"], p.get("spec") or {}, derived, piece, profile,
            m.fy, m.fu, f[:, N], f[:, VZ], f[:, VY], f[:, MY], f[:, MZ],
            [c.id for c in found], side)
        j.end, j.tip = end, tip
        j.meets = tuple(sorted({b.piece for b in near._here(node)}))
        if isinstance(profile, Cold):
            # NBR 14762 asks for a part of what an axial bar takes, and not
            # for the least force of NBR 8800.
            j.n = calc_cold.joint_force(
                profile, m.fy, abs(into), j.n, np.tensordot(
                    factors, m.of.v[:, _within(m, *sorted((a, b))), MY], 1))
        j.light = isinstance(profile, Cold) or m.kind == "bar" \
            and kind != "gusset" and (side is None or not side.column)
        if kind.startswith("base"):
            foot = under.get(piece)
            if foot is not None:
                j.fck, j.spread = fck, _spread(foot, near.at(node), p[
                    "params"], s, piece)
        m.joints.append(j)


def _at(of: Along, rows, x: float, to: float) -> np.ndarray:
    """The forces by combination at a place, on the side of ``to``."""
    xs = of.x.astype(float)
    side = of.middle if of.middle is not None else xs
    here = np.flatnonzero((side >= min(x, to) - 1e-6) & (side <= max(
        x, to) + 1e-6))
    if not len(here):
        here = np.arange(len(xs))
    f = np.tensordot(rows, of.v[:, here, :6], 1)
    order = np.argsort(xs[here], kind="stable")
    return np.stack([_sampled(xs[here][order], f[:, order, k], [x])[:, 0]
                     for k in range(6)], 1)


def _spread(foot, at, params: dict, s, piece: int) -> float:
    """√(A2/A1) of 6.6.5: how much wider than the plate, all about it, is the
    concrete it stands on, one in two down to its bottom."""
    turn = next((c.turn for c in s.read.columns if c.id == piece), 0.0)
    ring = np.array(foot.plan.exterior.coords) - at[:2]
    c, n = math.cos(turn), math.sin(turn)
    out = 9.0
    for axis, long in (((c, n), params["width"]), ((-n, c), params[
            "length"])):
        if not long:
            return 1.0
        v = ring @ np.array(axis)
        room = 2 * min(float(v.max()), float(-v.min()))
        out = min(out, room / long, 1 + 4 * foot.h / long)
    return max(out, 1.0)


class _Around:
    """What there is at the ends of the bars."""

    def __init__(self, s: Structure, answer, members) -> None:
        self.s, self.answer = s, answer
        self.of = {n: m for m in members for n in m.pieces}
        self.turns = {c.id: c.turn for c in s.read.columns}
        self.stub = defaultdict(set)
        for m in s.model["members"]:
            if m["kind"] == "stub":
                self.stub[m["i"]].add(m["j"])
                self.stub[m["j"]].add(m["i"])
        self.bars = defaultdict(list)
        for b in s.bars.values():
            if b.kind != "rib":
                self.bars[b.i].append(b)
                self.bars[b.j].append(b)

    def at(self, node) -> np.ndarray:
        return np.array(self.s.nodes[node])

    def _here(self, node) -> list:
        return [b for n in (node, *self.stub[node]) for b in self.bars[n]]

    def side(self, m: Member, piece: int, node, into, found, rows):
        from core import calc_joints
        here = [b for b in self._here(node) if b.piece != piece]
        columns = [b for b in here if b.kind == "column"]
        other = next((b for b in columns), None) or next((
            b for b in here if b.kind != "column"), None)
        if other is None:
            return None
        it = self.of.get(other.piece)
        part = next((q for q in it.parts if q.piece == other.piece), None) \
            if it else None
        out = calc_joints.Side(
            other.piece, part.profile if part else None, it.fy if it
            else 0.0, it.fu if it else 0.0, other.kind == "column", False)
        if other.kind != "column" or it is None:
            return out
        a, b, first, last = m.ends[piece]
        way = self.at(last) - self.at(first)
        way = way / max(np.linalg.norm(way), 1e-9)
        way = way if node == first else -way           # out of the column
        _z, _across, up = _axes(np.zeros(3), np.array((0, 0, 1.0)),
                                self.turns[other.piece])
        out.flange = abs(float(way @ up)) > .7
        n = v = 0.0
        for c in columns:                 # over it and under it
            if c.piece not in self.of:
                continue
            _x, f = self.answer.bar(c.id)
            low = c.i == node or c.i in self.stub[node]
            f = rows @ f[:, 0 if low else -1, :6]
            n = np.maximum(n, -f[:, N])
            v = np.maximum(v, np.abs(f[:, VZ]))
        out.n, out.v = n, v
        out.end = max(float(it.of.x[-1]) - float(self.at(node)[2]), 0.0)
        turn = 0.0
        for b in here + [b for b in self._here(node) if b.piece == piece]:
            if b.kind == "column":
                continue
            start = b.i == node or b.i in self.stub[node]
            go = self.at(b.j) - self.at(b.i)
            go = go / max(np.linalg.norm(go), 1e-9) * (1 if start else -1)
            along = float(go @ up)
            if abs(along) < .7:
                continue
            _x, f = self.answer.bar(b.id)
            turn = turn + math.copysign(1, along) * (rows @ f[
                :, 0 if start else -1, MY])
        out.turn = turn
        return out


def _parts(rows, profiles) -> list[Part]:
    out: list = []
    for a, b, piece in rows:
        if out and out[-1].piece == piece:
            out[-1].b = b
        else:
            out.append(Part(a, b, piece, *profiles.of(piece)))
    return out


def _under_slabs(s: Structure, line, decks: bool = False) -> list:
    """Where a slab lies on a line of beams, all along; ``decks``: one on a
    steel deck."""
    out, x = [], 0.0
    panels = [p for p in s.panels if p.storey == line.storey and (
        not decks or (p.slab.system or {}).get("kind") == "SteelDeck")]
    for i, j in zip(line.nodes, line.nodes[1:]):
        a, b = s.nodes[i][:2], s.nodes[j][:2]
        long = math.dist(s.nodes[i], s.nodes[j])
        way = LineString((a, b)) if math.dist(a, b) > .02 else None
        if way is not None and any(p.area.buffer(.10).intersection(
                way).length > .95 * way.length for p in panels):
            if out and x - out[-1][1] < 1e-6:
                out[-1] = (out[-1][0], x + long)
            else:
                out.append((x, x + long))
        x += long
    return out


def _standing(s: Structure, answer) -> dict:
    """The columns that begin on a line of beams: ``{line: [(where, kN by
    case, how long)]}``."""
    ground = {r["node"] for r in s.model["supports"]}
    feet = {}
    for stack in s.stacks:
        lifts = answer.lifts(stack)
        if lifts:
            b = s.bars[lifts[0].bar]
            if b.i not in ground:
                feet[b.i] = b
    out = defaultdict(list)
    if not feet:
        return out
    stub = defaultdict(set)
    for m in s.model["members"]:
        if m["kind"] == "stub":
            stub[m["i"]].add(m["j"])
            stub[m["j"]].add(m["i"])
    for line in s.lines:
        x = 0.0
        for k, node in enumerate(line.nodes):
            if k:
                x += math.dist(s.nodes[line.nodes[k - 1]], s.nodes[node])
            for n in (node, *stub[node]):
                if n in feet:
                    b = feet[n]
                    _x, f = answer.bar(b.id)
                    out[line.name].append((x, -f[:, 0, N], min(
                        b.section.size)))
    return out


def left_out(m: Member) -> list[str]:
    """What the code asks for and is not worked out here, of what the bar
    has."""
    out, first, last = [], float(m.of.x[0]), float(m.of.x[-1])
    if any(first + .10 < w < last - .10 for w in m.weak):
        out.append(tr("What holds it sideways between its ends is not "
                      "verified for the force and the stiffness it has to "
                      "give (4.12)."))
    if m.kind != "column" and len(m.joints) < 2 * len(m.pieces):
        out.append(tr("Where no joint is drawn, its web over what it stands "
                      "on, free or held, is not verified (NBR 8800, 5.7.8; "
                      "NBR 14762, Annex D)."))
    if m.kind == "bar" and len(m.joints) < 2 * len(m.pieces):
        out.append(tr("The welded nodes of trusses are not verified (NBR "
                      "16239, 6)."))
    if m.kind == "bar" and any(isinstance(p.profile, Cold) for p in m.parts):
        out.append(tr("A bar that only keeps others from buckling asks of its "
                      "joints half of what it takes pressed (NBR 14762, 10.1 "
                      "a): it is not verified."))
    if any(j.params.get("stiffener") for j in m.joints):
        out.append(tr("The welds of the stiffeners are not verified "
                      "(5.7.9)."))
    if any(m.fires.values()):
        out.append(tr("In a fire, a bar out of the building is taken as one "
                      "within it (NBR 14323:2013, 8.5.2.2)."))
    if any(p.mixed is not None for p in m.parts):
        out.append(tr("The steel by itself, before the concrete is hard, is "
                      "not verified (M.1.3 i)."))
    return out


# ---- held against the code -------------------------------------------------------------------

def _kn(v: float) -> str:
    return localized(f"{v:.1f}") + " kN"


def _knm(v: float) -> str:
    return localized(f"{v:.1f}") + " kNm"


def _m(v: float) -> str:
    return localized(f"{v:.2f}") + " m"


def ratio(name: str, clause: str, asked: float, takes: float, unit: str,
          how: str = "", note: str = "") -> Check:
    """What is asked of a bar against what it takes."""
    used = abs(asked) / takes if takes > 0 else math.inf
    return Check(name, CODE + clause, PASS if used <= 1.0005 else FAIL, takes,
                 abs(asked), True, unit, note, used=min(used, 99.0), how=how)


def _share(name, clause, used, how="", note="") -> Check:
    return Check(name, CODE + clause, PASS if used <= 1.0005 else FAIL, used,
                 1.0, False, "", note, used=min(used, 99.0), how=how)


@dataclass
class Verdict:
    """What was found of a bar: ``(piece, Check)``, and how much of it is
    used along its length, for the drawing: ``(from, to, part)``."""

    member: Member
    rows: list = field(default_factory=list)
    along: list = field(default_factory=list)
    #: ``(joint, its checks)``.
    joints: list = field(default_factory=list)

    def by_piece(self) -> dict:
        out: dict = {n: [] for n in self.member.pieces}
        for piece, c in self.rows:
            out[piece].append(c)
        return out


def _within(m: Member, a: float, b: float) -> np.ndarray:
    """Its places from ``a`` to ``b``, without those of the lifts over and
    under that end there."""
    x, middle = m.of.x, m.of.middle
    here = (x >= a - 1e-6) & (x <= b + 1e-6)
    if middle is not None and (own := here & (middle > a) & (middle < b)
                               ).any():
        return own
    return here


def _between(points, x: float, first: float, last: float) -> tuple:
    """The two points about ``x``; an end of the bar where there is none, and
    whether both are held."""
    low = max((p for p in points if p <= x + 1e-6), default=None)
    high = min((p for p in points if p >= x - 1e-6), default=None)
    return (first if low is None else low, last if high is None else high,
            low is not None and high is not None)


def _bay(points, x, first, last, beta=None) -> tuple:
    """The length for buckling there, and its two ends: twice the one that
    has a free tip."""
    a, b, both = _between(points, x, first, last)
    if beta:
        return beta * (b - a), a, b
    return (b - a) * (1 if both else 2), a, b


def _sampled(x, rows, at) -> np.ndarray:
    """``rows`` (combinations by places) at the places ``at``."""
    k = np.clip(np.searchsorted(x, at), 1, len(x) - 1)
    span = np.maximum(x[k] - x[k - 1], 1e-9)
    t = np.clip((np.asarray(at) - x[k - 1]) / span, 0, 1)
    return rows[:, k - 1] * (1 - t) + rows[:, k] * t


def grown(n, ne, m_a, m_b, loaded) -> np.ndarray:
    """B1 (C.2.2) of a bar between two points: ``n`` its compression, ``m_a``
    and ``m_b`` its moments there, ``loaded`` where something pushes it
    between them."""
    small = np.where(np.abs(m_a) < np.abs(m_b), m_a, m_b)
    big = np.where(np.abs(m_a) < np.abs(m_b), m_b, m_a)
    # Of one sign they bend it one way.
    cm = np.where(loaded, 1.0, .60 + .40 * np.divide(
        small, big, out=np.zeros_like(big), where=np.abs(big) > 1e-9))
    left = 1 - np.maximum(n, 0) / ne
    return np.where(left > .01, np.maximum(cm / np.maximum(left, .01), 1.0),
                    99.0)


def second(m: Member, x, all_, press, which: int, shear: int, lo: float,
           hi: float, long: float, ei: float):
    """What the moments ``which`` of a bar grow by for its own bending
    between ``lo`` and ``hi`` (B1, :func:`grown`), by combination: ``long``
    its length for buckling that way and ``ei`` its stiffness."""
    if press.max() <= .05 or hi - lo <= 0:
        return 1.0
    ends = _sampled(x, all_[:, :, which], [lo, hi])
    bay = (x >= lo - 1e-6) & (x <= hi + 1e-6)
    v = all_[:, bay][:, :, shear]
    return grown(press, math.pi ** 2 * m.stiff * ei / long ** 2, ends[:, 0],
                 ends[:, 1], np.ptp(v, 1) > .05 * np.abs(v).max(1) + .1)


def verify(m: Member) -> Verdict:
    """Every rule of the bar and of its joints, the worst of each piece."""
    from core import calc_joints
    out, answer = Verdict(m), m.answer
    x = m.of.x.astype(float)
    first, last = float(x[0]), float(x[-1])
    found, rows = answer.combos("ultimate", True, m.of.column)
    odd = np.array([c.kind == "exceptional" for c in found])
    all_ = np.tensordot(rows, m.of.v[:, :, :6], 1) * m.margin
    cuts = _merged([first, last, *m.weak, *(p.a for p in m.parts), *(
        p.b for p in m.parts)])
    best: dict = {}

    def tell(piece, c: Check) -> None:
        had = best.get((piece, c.name))
        if had is None or (c.result == UNVERIFIED and had.result == PASS) or (
                c.used or 0) > (had.used or 0):
            best[piece, c.name] = c
    for a, b in zip(cuts, cuts[1:]):
        middle = (a + b) / 2
        part = next((p for p in m.parts if p.a - 1e-6 <= middle <= p.b
                     + 1e-6), None)
        if part is None:
            continue
        if part.profile is None:
            tell(part.piece, Check("Strength of the piece", "", UNVERIFIED,
                                   unit="", note=part.why))
            continue
        here = _within(m, a, b)
        used = _stretch(m, part, a, b, x, here, all_, odd, found, first, last,
                        lambda c, p=part: tell(p.piece, c))
        out.along.append((a, b, used))
    if m.kind != "column":
        _sag(m, answer, tell)
    _crushed(m, rows, all_[:, :, MY], tell)
    for bay in m.bays:
        tell(bay.piece, calc_walk.check(bay))
    for j in m.joints:
        checks = calc_joints.verify(j)
        out.joints.append((j, checks))
        for c in checks:
            tell(j.piece, c)
    for piece, c in calc_steel_fire.verify(m):
        tell(piece, c)
    out.rows = [(piece, c) for (piece, _n), c in best.items()]
    return out


def _stretch(m, part, a, b, x, here, all_, odd, found, first, last,
             tell) -> float:
    """A stretch of one profile between two points that hold it sideways, or
    a part of one: the greatest part of it that is used."""
    p, fy = part.profile, m.fy
    free = _between(m.weak, (a + b) / 2, first, last)
    long = free[1] - free[0]
    f = all_[:, here]
    if part.mixed is not None:
        return _composite(m, part, a, b, x, here, all_, odd, found, first,
                          last, tell)
    if isinstance(p, Cold):
        return calc_cold.stretch(m, part, a, b, x, here, all_, found, first,
                                 last, tell)
    ga = np.where(odd, steel.GA1[1], steel.GA1[0])
    pull, press = f[:, :, N].max(1), -f[:, :, N].min(1)
    pull, press = (np.maximum(v, 0.0) for v in (pull, press))
    beta = m.beta((a + b) / 2)
    lx, ax, bx = _bay(m.strong, (a + b) / 2, first, last, beta[0])
    ly, ay, by = _bay(m.weak, (a + b) / 2, first, last, beta[1])
    lz = by - ay if by - ay > 0 else long
    angle = p.shape == "angle"
    top = 0.0

    def at(k) -> str:
        return found[k].id

    # Pulled (5.2).
    nt = steel.tension(p, fy, 1.0) / ga
    k = int((pull / nt).argmax())
    if pull[k] > .05:
        tell(ratio("Pulled", "5.2.2", pull[k], nt[k], "kN", tr(
            "{c}: Nt,Sd = {n}; Ag·fy/γa1 = {a} cm² × {fy} MPa / {g} = {r}",
            c=at(k), n=_kn(pull[k]), a=localized(f"{p.a * 1e4:.1f}"),
            fy=f"{fy / MPA:.0f}", g=localized(f"{ga[k]:.2f}"),
            r=_kn(nt[k])), tr("its net section is of its connections")))
        slim = max(lx / p.rx, ly / p.ry) if not angle else max(
            lx, ly) / p.least_r
        if press.max() < .05:
            tell(Check("Slenderness", CODE + "5.2.8.1", PASS if slim
                       <= steel.PULLED else FAIL, slim, steel.PULLED, False,
                       "n", used=slim / steel.PULLED, how=tr(
                           "L/r: {x} / {rx} cm and {y} / {ry} cm", x=_m(lx),
                           y=_m(ly), rx=localized(f"{p.rx * 100:.2f}"),
                           ry=localized(f"{p.ry * 100:.2f}"))))
    # Pressed (5.3).
    nc, c = np.full(len(ga), np.inf), None
    if press.max() > .05:
        try:
            c = steel.compression(p, fy, lx, ly, lz, 1.0, by_leg=angle)
        except Unfit as why:
            tell(Check("Pressed", CODE + "5.3", UNVERIFIED, unit="",
                       note=str(why)))
        else:
            nc = c.nrd / ga
            k = int((press / nc).argmax())
            ways = {"x": tr("bent about its strong axis"),
                    "y": tr("bent about its weak axis"),
                    "z": tr("twisted"), "xz": tr("bent and twisted")}
            tell(ratio("Pressed", "5.3.2", press[k], nc[k], "kN", tr(
                "{c}: Nc,Sd = {n}; Ne = {ne} ({way}; Lx {lx}, Ly {ly}); λ0 = "
                "{s}, χ = {chi}, Aef = {a} cm²; Nc,Rd = {r}", c=at(k),
                n=_kn(press[k]), ne=_kn(c.ne), way=ways[c.way], lx=_m(lx),
                ly=_m(ly), s=localized(f"{c.slenderness:.2f}"),
                chi=localized(f"{c.chi:.3f}"),
                a=localized(f"{c.area * 1e4:.1f}"), r=_kn(nc[k])), tr(
                    "taken as held by one leg, the same at its two ends, by "
                    "two bolts at the least or welds (5.3.5.4)")
                if angle else ""))
        slim = c.ratio if c else max(lx, ly) / p.least_r if angle else max(
            lx / p.rx, ly / p.ry)
        if press.max() > .05:
            tell(Check("Slenderness", CODE + "5.3.7", PASS if slim
                       <= steel.PRESSED else FAIL, slim, steel.PRESSED,
                       False, "n", used=slim / steel.PRESSED, how=tr(
                           "L/r: {x} / {rx} cm and {y} / {ry} cm", x=_m(lx),
                           y=_m(ly), rx=localized(f"{p.rx * 100:.2f}"),
                           ry=localized(f"{p.ry * 100:.2f}"))))
    # Bent (5.4.2), with what the axial force adds (Annex C).
    mx, my = np.abs(f[:, :, MY]).max(1), np.abs(f[:, :, MZ]).max(1)
    vz, vy = np.abs(f[:, :, VZ]).max(1), np.abs(f[:, :, VY]).max(1)
    mx *= second(m, x, all_, press, MY, VZ, ax, bx, lx, steel.E * p.ix)
    my *= second(m, x, all_, press, MZ, VY, ay, by, ly, steel.E * p.iy)
    if angle:
        if m.kind == "column" or not _angle(m, p, fy, ga, mx, my, tell):
            return 0.0 if c is None else float((press / nc).max())
        takes_x = takes_y = p.wx * fy / ga
    else:
        try:
            bent, cb, way = _bending(m, p, fy, *free, all_)
            side = steel.weak(p, fy, 1.0)
        except Unfit as why:
            tell(Check("Bent", CODE + "5.4.2", UNVERIFIED, unit="",
                       note=str(why)))
            return 1.0
        takes_x, takes_y = bent / ga, side.mrd / ga
        k = int((mx / takes_x).argmax())
        if mx[k] > .05:
            tell(ratio("Bent, strong axis", "5.4.2", mx[k], takes_x[k], "kNm",
                       tr("{c}: MSd = {m}; Lb = {l}, Cb = {cb}; Mpl = {mpl}; "
                          "it governs: {w}; MRd = {r}", c=at(k), m=_knm(mx[k]),
                          l=_m(long), cb=localized(f"{cb[k]:.2f}"), mpl=_knm(
                              p.zx * fy), w=LIMITS_[way[k]](),
                          r=_knm(takes_x[k])), _holds(m, *free[:2])))
        k = int((my / takes_y).argmax())
        if my[k] > .05:
            tell(ratio("Bent, weak axis", "5.4.2", my[k], takes_y[k], "kNm",
                       tr("{c}: MSd = {m}; it governs: {w}; MRd = {r}",
                          c=at(k), m=_knm(my[k]), w=LIMITS_[side.way](),
                          r=_knm(takes_y[k]))))
    # Together (5.5.1.2).
    axial = np.where(press / nc > pull / nt, press / nc, pull / nt)
    bends = mx / takes_x + my / takes_y
    used = np.where(axial >= .2, axial + 8 / 9 * bends, axial / 2 + bends)
    k = int(used.argmax())
    top = float(max(used[k], (pull / nt).max(), (press / nc).max()))
    if axial.max() > .005 and bends.max() > .005 or (
            mx.max() > .05 and my.max() > .05):
        tell(_share("Axial force and bending", "5.5.1.2", float(used[k]), tr(
            "{c}: N/NRd = {n}; Mx/MRd = {x}; My/MRd = {y}", c=at(k),
            n=localized(f"{axial[k]:.3f}"),
            x=localized(f"{mx[k] / takes_x[k]:.3f}"),
            y=localized(f"{my[k] / takes_y[k]:.3f}"))))
    plain = np.maximum(pull, press) / p.a + mx / p.wx + my / p.wy
    return max(top, _sheared(p, fy, ga, vz, vy, f, (axial + bends, plain),
                             long, at, tell, lambda: twist_at(
                                 m, x, all_, a, b)))


def _composite(m, part, a, b, x, here, all_, odd, found, first, last,
               tell) -> float:
    """A stretch of a column that works with its concrete (Annex M)."""
    c = part.mixed
    try:
        c.refuse()
        beta = m.beta((a + b) / 2)
        lx, ax, bx = _bay(m.strong, (a + b) / 2, first, last, beta[0])
        ly, ay, by = _bay(m.weak, (a + b) / 2, first, last, beta[1])
        got = c.pressed(lx, ly)
        takes = c.moment(), c.moment(True)
    except Unfit as why:
        tell(Check("Composite column", CODE + "Annex M", UNVERIFIED, unit="",
                   note=str(why)))
        return 1.0
    f = all_[:, here]
    scale = np.where(odd, steel.GA1[0] / steel.GA1[1], 1.0)
    press = np.maximum(-f[:, :, N].min(1), 0.0)
    pull = np.maximum(f[:, :, N].max(1), 0.0)
    k = int((press / (got.nrd * scale)).argmax())
    if press[k] > .05:
        tell(ratio("Pressed", "M.3.1", press[k], got.nrd * scale[k], "kN", tr(
            "{c}: Nc,Sd = {n}; Np,Rd = {np}; Ne = {ne}; λ0,m = {s}, χ = "
            "{chi}; NRd = {r}", c=found[k].id, n=_kn(press[k]), np=_kn(sum(
                c.squash())), ne=_kn(got.ne), s=localized(
                    f"{got.slenderness:.2f}"), chi=localized(
                        f"{got.chi:.3f}"), r=_kn(got.nrd * scale[k]))))
    # Pulled, only the steel and the bars.
    nt = c.p.a * c.fy / steel.GA1[0] + c.a_s * c.fys / 1.15
    k = int(pull.argmax())
    if pull[k] > .05:
        tell(ratio("Pulled", "5.2.2", pull[k], nt * scale[k], "kN",
                   found[k].id))
    bends = np.zeros(len(press))
    for (what, axis, lo, hi, long, across, name) in (
            (MY, VZ, ax, bx, lx, False, "Bent, strong axis"),
            (MZ, VY, ay, by, ly, True, "Bent, weak axis")):
        moment = np.abs(f[:, :, what]).max(1)
        if press.max() > .05 and hi > lo:
            moment = moment * second(m, x, all_, press, what, axis, lo, hi,
                                     long, .8 * c.bends(across))
            moment = moment + np.array([c.creep(
                float(n), float(q), long, math.pi ** 2 * c.bends(across)
                / long ** 2) for n, q in zip(press, moment)])
        got_ = takes[across] * scale
        k = int((moment / got_).argmax())
        bends = bends + moment / got_
        if moment[k] > .05:
            tell(ratio(name, "M.5.5.1", moment[k], got_[k], "kNm", tr(
                "{c}: MSd = {m}; Mpl,Rd = {r}", c=found[k].id, m=_knm(
                    moment[k]), r=_knm(got_[k]))))
    axial = np.maximum(press / (got.nrd * scale), pull / (nt * scale))
    used = np.where(axial >= .2, axial + 8 / 9 * bends, axial / 2 + bends)
    k = int(used.argmax())
    tell(_share("Axial force and bending", "M.5.2", float(used[k]), tr(
        "{c}: N/NRd = {n}; the moments, {m}", c=found[k].id, n=localized(
            f"{axial[k]:.3f}"), m=localized(f"{bends[k]:.3f}"))))
    ga = np.where(odd, steel.GA1[1], steel.GA1[0])
    top = _sheared(c.p, c.fy, ga, np.abs(f[:, :, VZ]).max(1), np.abs(
        f[:, :, VY]).max(1), f, (axial + bends, 0.0), b - a, lambda k: found[
            k].id, tell, lambda: twist_at(m, x, all_, a, b))
    _held_together(m, part, all_, x, b, found, tell)
    return float(max(used[k], top))


def _held_together(m, part, all_, x, at, found, tell) -> None:
    """What goes from the beams into the concrete at the top of a lift
    (M.2.1): held by the walls of a tube, or by connectors."""
    c = part.mixed
    under = np.flatnonzero((np.abs(x - at) < 1e-6) & (m.of.middle < at))
    over = np.flatnonzero((np.abs(x - at) < 1e-6) & (m.of.middle > at))
    if not len(under):
        return
    came = -all_[:, under[-1], N]
    if len(over):
        came = came + all_[:, over[0], N]
    k = int(np.abs(came).argmax())
    whole = c.squash()
    share = abs(float(came[k])) * (1 - whole[0] / sum(whole))
    if share < .5:
        return
    if not c.tube:
        tell(Check("Connectors where the beams come", CODE + "M.2.1.5",
                   UNVERIFIED, unit="", note=tr(
                       "{n} go from the profile to the concrete at each "
                       "floor: by headed studs, which are not drawn",
                       n=_kn(share))))
        return
    p = c.p
    # Twice its side, over and under; under alone at the top of all.
    reach = (4 if len(over) else 2) * min(p.d, p.b)
    around = math.pi * (p.d - 2 * p.tw) if p.shape == "round_tube" else 2 * (
        p.d + p.b - 4 * p.tw)
    tell(ratio("Concrete held by the tube", "M.2.1", share, c.grip() * around
               * reach, "kN", found[k].id, "" if share <= c.grip() * around
               * reach else tr("it asks for connectors inside")))
    turn = np.abs(all_[:, under[-1], MY:MZ + 1] - (
        all_[:, over[0], MY:MZ + 1] if len(over) else 0.0)).max()
    if turn > .05 * c.moment():
        tell(Check("Moment of the beams into the concrete", CODE + "M.2.1.2",
                   UNVERIFIED, unit="", note=tr(
                       "{m} come from the beams there: what of it goes to "
                       "the concrete is not worked out", m=_knm(turn))))


#: Which limit governs, said.
LIMITS_ = {
    "yield": lambda: tr("the whole section yields"),
    "FLT": lambda: tr("it buckles sideways and twists"),
    "FLM": lambda: tr("the flange buckles"),
    "FLA": lambda: tr("the web buckles"),
    "1.5": lambda: tr("1.5 times what it takes elastic")}


def _holds(m: Member, a: float, b: float) -> str:
    """What to say of the slab over it."""
    if any(a + .05 < x < b - .05 for x in m.idle):
        return tr("what comes to it between those points reaches no column, "
                  "slab nor bracing, and does not count as holding it")
    if m.fixed or not any(p < b - .05 and q > a + .05 for p, q in m.slab):
        return ""
    return tr("the slab on it is not counted as holding its flange: say in "
              "Criteria that it is fixed to it, if it is")


def own_bend(m) -> float:
    """The moment of its own weight in a bar, kNm, with the largest of its
    factors."""
    return 1.5 * nbr6120.STEEL * m.kg / 7850 * m.long ** 2 / 8 + 1e-3


def _angle(m, p, fy, ga, mx, my, tell) -> bool:
    """Whether an angle has nothing across it but its own weight, as the one
    that is only pulled or pressed (5.3.5.4.1 c)."""
    if max(mx.max(), my.max()) <= own_bend(m):
        return True
    tell(Check("Bent", CODE + "5.3.5.4.5", UNVERIFIED, unit="", note=tr(
        "a single angle in bending: the code has no rule")))
    return False


def _bending(m, p, fy, a, b, both, all_, strong=steel.strong) -> tuple:
    """What it takes about its strong axis in each combination between ``a``
    and ``b``, which hold it sideways (one alone when not ``both``), its Cb
    and which limit governs. ``strong``: the rule of it, a centimetre long
    when its pressed flange is held all along."""
    here = _within(m, a, b)
    x, all_ = m.of.x[here].astype(float), all_[:, here]
    f, long, n, tip = all_, b - a, len(all_), not both
    mid = _sampled(x, all_[:, :, MY], [a + 1e-6, a + long / 4, a + long / 2,
                                       b - long / 4, b - 1e-6])
    most = np.abs(f[:, :, MY]).max(1)
    v = f[:, :, VZ]
    own = 1.4 * p.a * nbr6120.STEEL * long
    pushed = np.ptp(v, 1) > own + .05 * np.abs(v).max(1)
    # Between its two ends a slab lies on it all along.
    under = any(q - 1e-6 <= a + .05 and r >= b - .05 for q, r in m.slab)
    # Whether the bottom flange is ever pressed there: it is the free one.
    low = f[:, :, MY].min(1)
    cb, takes, way = np.ones(n), np.zeros(n), [""] * n
    known: dict = {}
    for k in range(n):
        if p.shape in ("round", "round_tube"):
            pass
        elif under and m.fixed and not tip:
            if low[k] >= -1e-6:
                # Its pressed flange is held all along.
                key = "held"
                if key not in known:
                    known[key] = strong(p, fy, .01, 1.0, 1.0)
                takes[k], way[k] = known[key].mrd, known[key].way
                continue
            ends = sorted((mid[k, 0], mid[k, 4]))
            cb[k] = steel.free_flange(ends[0], ends[1], mid[k, 2])
        elif not tip:
            cb[k] = steel.uneven(most[k], *mid[k, 1:4])
            if pushed[k]:
                cb[k] *= steel.ON_TOP
        key = round(float(cb[k]), 2)
        if key not in known:
            known[key] = strong(p, fy, long, key, 1.0)
        takes[k], way[k] = known[key].mrd, known[key].way
    return takes, cb, way


def twist_at(m, x, all_, a: float, b: float) -> tuple:
    """The normal stress and the shear the torsion makes in a bar between two
    places, by combination (5.5.2.3). The bar is looked at whole: what holds
    it sideways between its ends is not taken as keeping it from turning."""
    t = all_[:, :, T]
    parts = tuple((p.a, p.b, p.profile) for p in m.parts if p.profile)
    key = parts, t.tobytes()
    if key not in m.turned:
        # An end that takes a moment keeps the flanges from bending there.
        most = .05 * np.maximum(np.abs(all_[:, :, MY:MZ + 1]).max((0, 1)),
                                1.0)
        fixed = tuple(end for end, k in ((0, 0), (1, -1)) if (np.abs(
            all_[:, k, MY:MZ + 1]).max(0) > most).any())
        m.turned = {**m.turned, key: steel.turning(parts, x, t, fixed)}
    at, normal, along = m.turned[key]
    here = (at >= a - .06) & (at <= b + .06)
    return normal[:, here].max(1), along[:, here].max(1)


def _sheared(p, fy, ga, vz, vy, f, others, long, at, tell, twist) -> float:
    """The shear down its web and along its flanges, and the torsion (5.4.3,
    5.5.2) with the ``others``: the axial force and the moments, as parts of
    what it takes and as the stress they make; ``twist`` works out those of
    the torsion."""
    down = steel.shear(p, fy, long=long / 2, ga1=1.0) / ga
    side = steel.shear(p, fy, True, long=long / 2, ga1=1.0) / ga
    k = int((vz / down).argmax())
    top = 0.0
    for name, v, takes in (("Shear", vz, down), (
            "Shear along the flanges", vy, side)):
        k = int((v / takes).argmax())
        top = max(top, float(v[k] / takes[k]))
        if v[k] > .05:
            tell(ratio(name, "5.4.3", v[k], takes[k], "kN", tr(
                "{c}: VSd = {v}; VRd = {r}", c=at(k), v=_kn(v[k]),
                r=_kn(takes[k]))))
    t = np.abs(f[:, :, T]).max(1)
    if p.shape in ("rect_tube", "round_tube"):
        takes = steel.torsion(p, fy, long, 1.0) / ga
        k = int((t / takes).argmax())
        if t[k] / takes[k] > .20:
            whole = steel.twisted(others[0], vz / down + vy / side, t / takes)
            k = int(whole.argmax())
            tell(_share("Torsion with the rest", "5.5.2.2", float(whole[k]),
                        tr("{c}: TSd = {t}; TRd = {r}", c=at(k),
                           t=_knm(t[k]), r=_knm(takes[k]))))
            top = max(top, float(whole[k]))
    elif t.max() * max(p.tf, p.tw) / p.j > NO_TWIST * .60 * fy / steel.GA1[0]:
        used, how = turned(p, fy / ga, others, np.maximum(
            vz / down, vy / side), twist(), t, at)
        tell(_share("Torsion", "5.5.2.3", used, how, "" if used <= 1 else tr(
            "take what comes to it to its middle, or give it a tube")))
        top = max(top, used)
    return top


def turned(p, yields, others, shear, twist, t, at) -> tuple[float, str]:
    """How much of an open section is used with what twists it (5.5.2.3):
    its stresses at the worst place of each added up, against the yield, and
    against its buckling as parts of what it takes."""
    parts, plain = others
    normal, along = twist
    whole = np.maximum.reduce([
        (plain + normal) / yields, parts + normal / yields,
        shear + along / (.60 * yields)])
    k = int(whole.argmax())
    return float(whole[k]), tr(
        "{c}: TSd = {t}; its flanges bent, {s} MPa; its shear, {v} MPa",
        c=at(k), t=_knm(t[k]), s=localized(f"{normal[k] / MPA:.0f}"),
        v=localized(f"{along[k] / MPA:.0f}"))


def _sag(m: Member, answer, tell) -> None:
    """How far each span goes down (Annex B): by all that is there most of the
    time, for how it looks; by what comes and goes, for what is under and over
    it."""
    over, most, clause = m.sags
    natures = {c.id: c.nature for c in answer.s.cases}
    loose = np.array([natures.get(i) != "dead" and not str(i).startswith(
        "set|") for i in answer.order])
    for a, b, both in m.of.spans:
        here = m.of.within(a, b)
        long = b - a
        if not here.any() or long < .30:
            continue
        x = m.of.x[here]
        limit = long * (1 if both else 2) / over
        part = next((p for p in m.parts if p.a - 1e-6 <= (a + b) / 2 <= p.b
                     + 1e-6), m.parts[0])
        for name, kind, some in (
                ("Goes down, all of it", "quasi", None),
                ("Goes down by what comes and goes", "rare", loose)):
            found, rows = answer.combos(kind, True, m.of.column)
            u = (rows * some if some is not None else rows) @ m.of.v[
                :, here, UZ]
            if both:
                to = (x - x[0]) / max(x[-1] - x[0], 1e-9)
                u = u - u[:, :1] * (1 - to) - u[:, -1:] * to
            else:
                held = [w for w, _n in m.of.marks]
                end = -1 if held and abs(held[0] - x[-1]) < .06 else 0
                u = u - u[:, end][:, None]
            i, j = np.unravel_index(np.abs(u).argmax(), u.shape)
            value = abs(float(u[i, j]))
            if isinstance(part.profile, Cold):
                value /= calc_cold.softer(part.profile, rows[i] @ m.of.v[
                    :, here, MY])
            bound = min(limit, most) if most and some is not None else limit
            tell(part.piece, Check(
                name, f"{CODE}{clause}", PASS if value <= bound * 1.0005
                else FAIL, value, bound, False, "mm", used=value / bound,
                how=tr("{c}: span of {l}, L/{n}{more}", c=found[i].id,
                       l=_m(long), n=over, more=tr(
                           "; 15 mm under walls") if bound < limit else "")))


def _crushed(m: Member, rows, moments, tell) -> None:
    """The web under the columns that stand on it (5.7.3 to 5.7.5)."""
    for x, by_case, bearing in m.loads:
        part = next((p for p in m.parts if p.a - 1e-6 <= x <= p.b + 1e-6),
                    None)
        if part is None or part.profile is None:
            continue
        p = part.profile
        force = float((rows @ by_case).max()) * m.margin
        near = min(x - m.of.x[0], m.of.x[-1] - x)
        if isinstance(p, Cold):
            calc_cold.crushed(m, p, force, bearing, near,
                              lambda c, n=part.piece: tell(n, c))
        if p.shape != "i":
            continue
        there = _sampled(m.of.x.astype(float), moments, [x])[:, 0]
        if there.max() > 0 and not any(abs(w - x) < .06 for w in m.weak):
            low, high, _both = _between(m.weak, x, float(m.of.x[0]), float(
                m.of.x[-1]))
            takes = steel.web_sways(p, high - low, there.max()
                                    >= p.wx * m.fy)
            if takes < math.inf:
                tell(part.piece, ratio(
                    "Web sways under a column", "5.7.5", force, takes, "kN",
                    tr("FSd = {f} over {l}; FRd = {r}", f=_kn(force),
                       l=_m(bearing), r=_kn(takes)), "" if force <= takes
                    else tr("hold both flanges sideways there")))
        for name, clause, takes in (
                ("Web yields under a column", "5.7.3", steel.web_yield(
                    p, m.fy, bearing, near <= p.d)),
                ("Web wrinkles under a column", "5.7.4", steel.web_crush(
                    p, m.fy, bearing, near < p.d / 2))):
            c = ratio(name, clause, force, takes, "kN", tr(
                "FSd = {f} over {l}; FRd = {r}", f=_kn(force),
                l=_m(bearing), r=_kn(takes)))
            tell(part.piece, c if c.result == PASS else replace(c, note=tr(
                "give it stiffeners there, on both sides of the web")))

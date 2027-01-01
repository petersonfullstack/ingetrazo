# SPDX-License-Identifier: GPL-3.0-or-later
"""Beams with a ledge at their bottom, at one side or at both, on which slabs
lie: an L or a T upside down. The web is a beam as any other; what is here is
the ledge: its shape in the types of the BIM engine, what comes down on it, its
own bars — stirrups across the whole bottom, bars at its corners — and the
steel that hangs its load up in the web.

As the load is as far from the web as the ledge is deep, or less, it is a
corbel, by struts and ties; farther, a cantilever (NBR 6118, 22.5.1.1)."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

from core import concrete_strength as cs
from core import nbr6118 as code
from core import slab_strength
from core.calc_checks import compared
from core.i18n import tr
from core.units import localized

#: Where the load is on a ledge, as a part of it from the web: what it lies on
#: is not said, so at its tip, the farthest there is (22.5.1.1).
REACH = 1.0
#: How near the underside of a slab is to the top of a ledge it lies on, m.
NEAR = .035
STEEL = 7850.0
#: kN/m³ (NBR 6118, 8.2.2).
CONCRETE = 25.0


@dataclass(frozen=True)
class Shape:
    """A ledge: how far out it goes past the web to the left of the way of
    the beam and to its right, and how deep it is."""

    left: float
    right: float
    deep: float


# ---- in the BIM engine ----------------------------------------------------------------------------------

def outline(web: float, height: float, s: Shape) -> list[tuple]:
    """The section, from the middle of its web at the bottom; to the left is
    +x, as the engine sweeps it."""
    w = web / 2
    pts = [(-w - s.right, 0.0), (w + s.left, 0.0)]
    if s.left > 1e-6:
        pts += [(w + s.left, s.deep), (w, s.deep)]
    pts += [(w, height), (-w, height)]
    if s.right > 1e-6:
        pts += [(-w, s.deep), (-w - s.right, s.deep)]
    return pts


def read(profile: dict) -> tuple | None:
    """``(web, ledge, how far the middle of the web is to the left of that of
    the whole)`` of a profile of the engine (``profile_get``); None of one
    that is no beam with a ledge."""
    ring = (profile.get("outline") or {}).get("outer") or ()
    if profile.get("material") != "concrete" or (profile.get("outline") or {}
                                                 ).get("holes") or len(
                                                     ring) not in (6, 8):
        return None
    p = np.round(np.array(ring, float), 5)
    low, high = p.min(0), p.max(0)
    top = p[np.abs(p[:, 1] - high[1]) < 1e-4][:, 0]
    foot = p[np.abs(p[:, 1] - low[1]) < 1e-4][:, 0]
    steps = {float(y) for y in p[:, 1]} - {float(low[1]), float(high[1])}
    if len(top) != 2 or len(foot) != 2 or len(steps) != 1 or abs(
            np.ptp(foot) - (high - low)[0]) > 1e-4 or set(
                map(float, p[:, 0])) - {*map(float, top), *map(float, foot)}:
        return None
    web = float(np.ptp(top))
    shape = Shape(round(float(foot.max() - top.max()), 4), round(
        float(top.min() - foot.min()), 4), round(steps.pop() - float(low[1]),
                                                 4))
    return round(web, 4), shape, round(float(top.mean() - (
        low[0] + high[0]) / 2), 4)


def _name(web: float, height: float, s: Shape) -> str:
    cm = [localized(f"{v * 100:.1f}".rstrip("0").rstrip(".")) for v in (
        web, height, s.left, s.right, s.deep)]
    return tr("Beam {w} x {h} cm, ledge {a} + {b} x {d}", w=cm[0], h=cm[1],
              a=cm[2], b=cm[3], d=cm[4])


def make(beams, s: Shape | None):
    """The step that gives beams a ledge, or takes it away (None): the web
    stays where it is and as it is."""
    from core import bim_members, presize
    from core.bim_link import BimCommand
    from core.history import CommandRejected
    if s is not None and (max(s.left, s.right) < .05 or min(
            s.left, s.right) < 0 or s.deep < .08):
        raise CommandRejected(tr("A ledge goes 5 cm out at least, and is 8 cm "
                                 "deep at least"))

    def work(link, _scene):
        known = bim_members.read(link).all
        done, made = [], {}
        for n in beams:
            m = known.get(n)
            if not isinstance(m, bim_members.Beam) or m.why:
                continue
            if s is not None and s.deep > m.height - .10:
                raise CommandRejected(tr("{name}: the ledge is as deep as the "
                                         "beam", name=m.name))
            row = link.project["elements"][str(n)]
            if s is None:
                kind = presize._sized(link, "beam", row["type"], (
                    m.width, m.height))
                off = 0.0
            else:
                kind, off = _type(link, row["type"], m.width, m.height, s,
                                  made)
            # The line is the middle of the whole: it moves as the ledge asks.
            side = np.array((-m.along[1], m.along[0])) * (m.aside - off)
            own = link.query("element_get", id=n)["params"]
            link.run("element_set", id=n, type=kind, params={
                "start": (np.array(own["start"]) + side).round(5).tolist(),
                "end": (np.array(own["end"]) + side).round(5).tolist()})
            done.append(n)
        if not done:
            raise CommandRejected(tr("Select beams of concrete first"))
        return {"changed": done}
    return BimCommand(work)


def fit(beams):
    """The step that puts beams at the height where the slab beside them lies
    on their ledge."""
    from core import bim_members
    from core.bim_link import BimCommand
    from core.history import CommandRejected

    def work(link, _scene):
        known = bim_members.read(link).all
        mine = [n for n in beams if getattr(known.get(n), "ledge", None)]
        if not mine:
            raise CommandRejected(tr("Give the beams a ledge first"))
        slabs = [(Polygon(m.boundary), m.z[0]) for m in known.values()
                 if isinstance(m, bim_members.Slab) and not any(link.query(
                     "element_get", id=m.id)["params"].get("slope") or ())]
        done = []
        for n in mine:
            m = known[n]
            # The slab most of its length is beside, a storey away at most.
            line = LineString([m.at[:2], m.at[:2] + m.along * m.length])
            near = line.buffer(m.width / 2 + max(
                m.ledge.left, m.ledge.right), cap_style="flat")
            over, under = max(((p.intersection(near).area, z)
                               for p, z in slabs if abs(
                                   z - m.at[2] - m.ledge.deep) < 1.5),
                              default=(0.0, 0.0))
            if over < 1e-3:
                continue
            own = link.query("element_get", id=n)["params"]
            up = under - m.ledge.deep - m.at[2]
            link.run("element_set", id=n, params={
                k: round(own[k] + up, 5) for k in ("top_offset", "end_offset")
                if own.get(k) is not None})
            done.append(n)
        return {"changed": done, "no_slab": [n for n in mine
                                             if n not in done]}
    return BimCommand(work)


def _type(link, like: int, web: float, height: float, s: Shape,
          made: dict) -> tuple:
    """The type of a beam with that ledge, and how far its web is from the
    middle of it; ``made`` are those of this step, by name."""
    name = _name(web, height, s)
    found = made.get(name) or next((t["id"] for t in link.types(
        "beam") if t["name"] == name), None)
    if found is None:
        pts = outline(web, height, s)
        link.run("profile_create", name=name, material="concrete", curves=[
            {"kind": "line", "start": a, "end": b}
            for a, b in zip(pts, [*pts[1:], pts[0]])])
        was = link.query("type_get", type=like)["params"]
        found = link.run("profile_type_create", profile=name, category="beam",
                         name=name, material=was.get("material"))["id"]
        made[name] = found
    _web, _shape, off = read(link.query("profile_get", profile=name))
    return found, off


# ---- what comes down on it --------------------------------------------------------------------------------

@dataclass
class Held:
    """A ledge along a line of beams, and what is on it, of the ultimate
    combinations."""

    shape: Shape
    web: float
    #: The most of a metre of each side, kN.
    load: tuple
    #: All along where a slab lies on each side, kN/m, and what is there of
    #: it for good, with no factor; and those places along the line.
    even: tuple = ()
    least: tuple = ()
    on: tuple = ((), ())
    #: The part of its load it is pulled by, and how far over the middle of
    #: the web, m.
    pull: float = 0.0
    off: float = 0.0

    @property
    def hang(self) -> float:
        """What the stirrups of the web hang up, kN/m: at one side alone it
        is one of their legs that does."""
        left, right = self.load
        return max(left + right, 2 * max(left, right))

    def _turns(self, x) -> list:
        """What turns the web along ``x``, kN.m/m: both sides loaded, and
        each of them with what is there for good alone at the other."""
        # Pulled out over the middle of the web it turns it more; under it,
        # less, which is not counted.
        arms = [self.web / 2 + REACH * far + self.pull * max(self.off, 0.0)
                for far in (self.shape.left, self.shape.right)]
        even = self.even or self.load
        least = self.least or even
        there = [np.zeros(len(x)) for _k in range(2)]
        for side, on in enumerate(self.on):
            for a, b in on:
                there[side] = np.where((x >= a) & (x <= b), 1.0, there[side])
            if not on and even[side] > 0:
                there[side] = np.ones(len(x))
        return [p * arms[0] * there[0] - q * arms[1] * there[1]
                for p, q in ((even[0], even[1]), (even[0], min(
                    least[1], even[1])), (min(least[0], even[0]), even[1]))]

    @property
    def turn(self) -> float:
        """The most it turns the web by, kN.m/m: the load of a side is out of
        the middle of the web."""
        spots = np.array([v for on in self.on for a, b in on for v in (
            a + 1e-6, (a + b) / 2, b - 1e-6)] or [0.0])
        return float(max(np.abs(q).max() for q in self._turns(spots)))

    def twists(self, run) -> np.ndarray:
        """The torsion it makes along the line, without a sign, held at the
        supports of each span."""
        out = np.zeros(len(run.x))
        for span in run.spans:
            here = (run.x >= span.a - 1e-9) & (run.x <= span.b + 1e-9)
            x = np.linspace(span.low, span.high, 101)
            most = np.zeros(len(x))
            for q in self._turns(x):
                up_to = np.concatenate([[0.0], np.cumsum(
                    (q[1:] + q[:-1]) / 2 * np.diff(x))])
                far = (x[-1] - x) / max(x[-1] - x[0], 1e-9)
                first = float(np.sum((q[1:] * far[1:] + q[:-1] * far[:-1])
                                     / 2 * np.diff(x)))
                most = np.maximum(most, np.abs(first - up_to))
            out = np.where(here, np.interp(np.clip(run.x, span.low,
                                                   span.high), x, most), out)
        return out


def held(s, line, run) -> Held | None:
    """The ledge of a line of beams, the most of its pieces."""
    rows = [(k, k.member) for k in run.stretches if k.member.ledge]
    if not rows:
        return None
    shape = Shape(*(max(getattr(
        m.ledge, a if k.way > 0 else b) for k, m in rows) for a, b in (
            ("left", "right"), ("right", "left"))), max(
                m.ledge.deep for _k, m in rows))
    rooms, on = [0.0, 0.0], [[], []]
    for k, m in rows:
        side = np.array((-m.along[1], m.along[0]))
        first = m.at[:2]
        top = m.at[2] + m.ledge.deep
        for n, (sign, out) in enumerate(((1, m.ledge.left), (
                -1, m.ledge.right))):
            if out < 1e-6:
                continue
            way = side * sign
            off = way * (m.width / 2 + out / 2)
            tip = LineString([first + off, first + off + m.along * m.length])
            at = n if k.way > 0 else 1 - n
            for p in s.panels:
                if p.storey != line.storey or abs(
                        p.slab.top - p.slab.thickness - top) >= NEAR:
                    continue
                for g in shapely.get_parts(tip.intersection(
                        p.area.buffer(out / 2))):
                    if g.geom_type != "LineString" or g.length < .05:
                        continue
                    q = np.array(g.coords)
                    u = np.sort((q - first) @ m.along)
                    on[at].append(sorted(k.x(float(v)) for v in u[[0, -1]]))
                    mid = q.mean(0)
                    far = LineString([mid, mid + way * 40]).intersection(
                        p.area)
                    rooms[at] = max(rooms[at], far.length)
    on = [_one(v) for v in on]
    # All that the line takes along it, but what comes at one place and what
    # its web weighs, here with no factor.
    own = CONCRETE * min(m.width * m.height for _k, m in rows)
    there = _one([*on[0], *on[1]])
    most = even = least = 0.0
    dead = run.dead if run.dead is not None else 0 * run.x
    for span in run.spans:
        for a, b in there:
            a, b = max(a, span.low), min(b, span.high)
            if b - a < .30:
                continue
            # From one beam that hangs on it to the next: what those bring
            # is not on the ledge.
            cuts = [a, *(at for at, _drop in run.points if a < at < b), b]
            long, fall, light = 0.0, 0.0, 0.0
            for p, q in zip(cuts, cuts[1:]):
                p, q = p + .06 * (p != a), q - .06 * (q != b)
                if q - p < .10:
                    continue
                x = np.linspace(p, q, max(int((q - p) / .05), 2))
                v = np.array([np.interp(x, run.x, row) for row in run.v])
                long += q - p
                fall = fall + v[:, 0] - v[:, -1]
                light += float(np.subtract(*np.interp((p, q), run.x, dead)))
                step = min(20, len(x) - 1)  # the worst metre of it
                most = max(most, float((v[:, :-step] - v[:, step:]).max())
                           / float(x[step] - x[0]) - own)
            if long:
                even = max(even, float(np.max(fall)) / long - own)
                least = max(least, light / long - own)
    most, least = max(most, even), max(least, 0.0)
    whole = sum(rooms)
    share = [r / whole if whole > 0 else 0.0 for r in rooms]
    return Held(shape, rows[0][1].width, *(tuple(
        q * r for r in share) for q in (most, even, least)), tuple(on),
        run.rules.get("pull", 0.0), shape.deep - min(
            m.height for _k, m in rows) / 2)


def _one(rows) -> list:
    """Stretches that touch made one."""
    out: list = []
    for a, b in sorted(rows):
        if out and a <= out[-1][1] + .02:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _into_beam(run, runs, h, at, side, total: float) -> bool:
    """What turns the end of a beam goes into the one it rests on, at ``at``:
    it bends it there, or twists it where they are in line. Whether that one
    was found."""
    there = next((r for r in runs if r is not None and r.name == h.name
                  and r.storey == run.storey), None)
    if there is None:
        return False
    k = min(there.stretches, key=lambda k: LineString([
        k.member.at[:2], k.member.at[:2] + k.member.along * k.member.length
        ]).distance(Point(at)))
    x = k.x(float((at - k.member.at[:2]) @ k.member.along))
    span = next((q for q in there.spans if q.a - 1e-6 <= x <= q.b + 1e-6),
                None)
    if span is None:
        return False
    along = abs(float(side @ k.member.along))
    bends, turns = total * along, total * math.sqrt(max(1 - along ** 2, 0.0))
    long = max(span.b - span.a, .10)
    here = (there.x >= span.a - 1e-9) & (there.x <= span.b + 1e-9)
    if span.held:
        m = np.where(there.x <= x, there.x - span.a, span.b - there.x) \
            / long * bends
        v = bends / long
    else:                                 # out to where it is held
        root = span.a if span.left is not None else span.b
        m = np.where(np.abs(there.x - root) <= abs(x - root), bends, 0.0)
        v = 0.0
        # And back over the span it hangs from, to its other end.
        back = next((q for q in there.spans if q.held and root in (
            q.a, q.b)), None)
        if back is not None:
            far = back.a if root == back.b else back.b
            on = (there.x >= back.a - 1e-9) & (there.x <= back.b + 1e-9)
            long = max(abs(root - far), .10)
            # At the support itself it is one moment, not two.
            m = np.where(on, np.maximum(np.where(here, m, 0.0), np.abs(
                there.x - far) / long * bends), m)
            v = np.where(on, bends / long, 0.0)
            here = here | on
    for row, more in ((there.m, m), (there.v, v), (there.t, turns)):
        row += np.where(row < 0, -1.0, 1.0) * np.where(here, more, 0.0)
    there.notes.append(tr(
        "the ledge of {beam}, which rests on it, turns it by {q} kN.m: "
        "counted", beam=run.name, q=localized(f"{total:.1f}")))
    return True


def into_columns(s, runs, lifts) -> dict:
    """What the ledges turn their beams by goes into the columns and the
    beams that hold them, added to the worst of their moments: the analysis
    has the load in the middle of the web. And what of it goes down to each
    foundation, by its column: pushes along x and y and moments, as
    :func:`core.calc_footings.bases_of` takes them."""
    down: dict = {}
    lowest: dict = {}
    for c in lifts:
        if c.name not in lowest or c.z[0] < lowest[c.name].z[0]:
            lowest[c.name] = c
    for run in runs:
        if run is None or run.ledge is None or run.ledge.turn <= .01:
            continue
        twist = run.ledge.twists(run)
        for h in run.holds:
            if h.kind == "other":
                run.notes.append(tr(
                    "its ledge turns {name}, a column that is not of "
                    "concrete: give the beam another support there, or the "
                    "slab both sides of it", name=h.name))
            if h.kind not in ("column", "beam"):
                continue
            # At a support in the middle the turns of its two spans add up.
            total = sum(float(twist[run.at(x)]) for span in run.spans
                        for x, held_by in ((span.low, span.left), (
                            span.high, span.right))
                        if held_by is not None and abs(
                            held_by.x - h.x) < 1e-6)
            if total <= 0:
                continue
            k = run.stretch(h.x)
            m = k.member
            at = m.at[:2] + m.along * k.u(h.x)
            top = m.at[2] + m.height
            side = np.array((-m.along[1], m.along[0]))
            if h.kind == "beam":
                if not _into_beam(run, runs, h, at, side, total):
                    run.notes.append(tr(
                        "its end turns {name}, on which it rests, by {q} "
                        "kN.m", name=h.name, q=localized(f"{total:.1f}")))
                continue
            some = [(c, end) for c in lifts for end in (0, 1)
                    if abs(c.z[end] - top) < .60 and math.dist(
                        c.member.at, at) < max(c.size) / 2 + .30]
            def stiff(c) -> float:
                """4EI/L of a lift, the way the ledge turns it."""
                a = c.member.turn
                wide, deep = c.size
                u = (abs(side @ (math.cos(a), math.sin(a))), abs(
                    side @ (-math.sin(a), math.cos(a))))
                return wide * deep * (wide ** 2 * u[0] ** 2 + deep ** 2
                                      * u[1] ** 2) / max(c.z[1] - c.z[0], .5)
            whole = sum(stiff(c) for c, _e in some)
            for c, end in some:
                part = total * stiff(c) / whole * c.thin
                a = c.member.turn
                ways = (abs(side @ (math.cos(a), math.sin(a))), abs(
                    side @ (-math.sin(a), math.cos(a))))
                tall = max(c.z[1] - c.z[0], .5)
                for way, share in enumerate(ways):
                    if share < .05:
                        continue
                    # Half of it goes over to the other end.
                    for n, much in ((end, 1.0), (1 - end, .5)):
                        e = c.ends[:, n, way]
                        c.ends[:, n, way] = e + np.where(
                            e < 0, -1.0, 1.0) * part * share * much
                    c.shear[:, way] += 1.5 * part * share / tall
                c.told = None
                c.notes.append(tr(
                    "the ledge of {beam} turns it by {q} kN.m more: added to "
                    "its moments", beam=run.name, q=localized(f"{part:.1f}")))
                if lowest[c.name] is not c:
                    continue
                foot = part * (1.0 if end == 0 else .5) / c.thin
                push = 1.5 * part / c.thin / tall
                took = down.setdefault(c.piece, np.zeros(4))
                took += np.array((push * abs(side[0]), push * abs(side[1]),
                                  foot * abs(side[0]), foot * abs(side[1]))
                                 ) / 1.4
    return down


# ---- its bars -----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Bars:
    """Stirrups across the whole bottom, the bars at the corners of the
    ledge, and, in a corbel, bars half way up it."""

    steel: str
    d: float
    apart: float
    corner: tuple
    #: The diameter of those half way up; 0: none.
    stitch: float = 0.0


def _depth(h: Held, cover: float, d: float) -> float:
    return h.shape.deep - cover - d / 2


def asked(h: Held, concrete, cover: float, d: float) -> dict:
    """What the worst side asks for, on a metre."""
    deep = _depth(h, cover, d)
    out = {"need": code.least_ratio(concrete) * h.shape.deep, "stitch": 0.0,
           "strut": 0.0, "shear": 0.0, "load": 0.0, "corbel": False,
           "least": True}
    for far, load in zip((h.shape.left, h.shape.right), h.load):
        if far < 1e-6 or load <= 0:
            continue
        a = REACH * far
        corbel = a <= deep
        # To the leg of the stirrups that hangs it; one very short works as
        # if it were half as long as it is deep.
        arm = max(a, .5 * deep) + cover + d / 2
        # What pulls it is at its top, over the bars: it pulls them and
        # turns the ledge about them.
        pull = h.pull * load
        need = float(cs.flexure(
            concrete, code.fyd("CA-50"), load * arm + pull * (
                cover + d / 2), 1.0, deep)[0]) + pull / code.fyd("CA-50")
        out["need"], out["least"] = max((out["need"], out["least"]), (
            need, False))
        out["load"] = max(out["load"], load)
        if corbel:
            out["corbel"] = True
            out["stitch"] = max(out["stitch"], .4 * need)
            out["strut"] = max(out["strut"], load)
        else:
            out["shear"] = max(out["shear"], load)
    return out


def _worth(steel: str, d: float) -> float:
    return code.area(d) * code.YIELD[steel] / code.YIELD["CA-50"]


def design(h: Held, run, criteria) -> Bars:
    """The bars of a ledge: the thinnest of the stirrups of the beams that
    serve, 7 cm apart at the least."""
    sizes = [q for q in criteria.bars("beam_stirrup") if q[1] >= .005 - 1e-6]
    corner = criteria.bars("beam_hanger")[0]
    for steel, d in sizes:
        want = asked(h, run.concrete, run.cover, d)
        need = max(want["need"], 1e-9)
        apart = min(_worth(steel, d) / need, .20, 2 * h.shape.deep)
        if apart >= .07:
            break
    apart = max(math.floor(apart * 200) / 200, .05)
    stitch = 0.0
    if want["corbel"]:
        stitch = next((q for _s, q in sizes if _worth(_s, q) / apart
                       >= want["stitch"] - 1e-9), sizes[-1][1])
    return Bars(steel, d, apart, corner, stitch)


def verify(h: Held, run, bars: Bars | None) -> list:
    """The ledge held against its load: ``[(where, check)]``."""
    x = float(run.spans[0].middle)
    d = bars.d if bars else .005
    want = asked(h, run.concrete, run.cover, d)
    have = _worth(bars.steel, d) / bars.apart if bars else 0.0
    deep = _depth(h, run.cover, d)
    what = tr("{q} kN on a metre of it", q=localized(f"{want['load']:.1f}")) \
        if want["load"] else tr("no slab lies on it")
    rows = [compared(
        "Bars across the ledge", "22.5.1.4.1, 17.3.5.2" if want["least"]
        else "22.5.1", have, want["need"], unit="cm²/m", slack=1e-6 + .001
        * want["need"], used=min(want["need"] / max(have, 1e-12), 10.0),
        note=what + "; " + (tr(
            "a corbel") if want["corbel"] else tr("a cantilever")) + "; " + (
                tr("pulled by {p} % of it (22.5.1.2 d)", p=round(
                    100 * h.pull)) if h.pull else tr(
                        "nothing pulls it, as Criteria › Bars of the beams "
                        "say (22.5.1.2 d)")))]
    if want["corbel"]:
        strut = cs.Shear(run.concrete, 1.0, deep).strut
        rows.append(compared(
            "Struts of the ledge at the web", "22.5.1.2 c, 17.4.2.2",
            want["strut"] / strut, 1.0, False, "", slack=1e-3,
            used=want["strut"] / strut))
        mid = _worth(bars.steel, bars.stitch) / bars.apart if bars else 0.0
        rows.append(compared(
            "Stitching bars of the ledge", "22.5.1.4.3", mid, want["stitch"],
            unit="cm²/m", slack=1e-6 + .001 * want["stitch"], used=min(
                want["stitch"] / max(mid, 1e-12), 10.0)))
    if want["shear"] > 0:
        takes = float(slab_strength.shear_alone(run.concrete, deep, min(
            have / deep, .02)))
        rows.append(compared(
            "Shear of the ledge without stirrups", "19.4.1", takes, want[
                "shear"], unit="kN", slack=1e-3, used=want["shear"] / takes))
    return [(x, c) for c in rows]


def kilos(h: Held, bars: Bars, cover: float, long: float) -> float:
    wide = h.web + h.shape.left + h.shape.right - 2 * cover - bars.d
    high = h.shape.deep - 2 * cover - bars.d
    ring = 2 * (wide + high) + 2 * code.stirrup_tail(bars.d, 135)
    sides = (h.shape.left > 1e-6) + (h.shape.right > 1e-6)
    return STEEL * long * ((ring * code.area(bars.d) + wide * code.area(
        bars.stitch)) / bars.apart + 2 * sides * code.area(bars.corner[1]))


def lines(h: Held, bars: Bars, cover: float, a: float, b: float) -> dict:
    """Its bars from ``a`` to ``b`` along the line, as points ``x, v, z``, by
    what they are."""
    from core.column_ties import Shape as Ring
    off = cover + bars.d / 2
    v0 = -h.web / 2 - h.shape.right + off
    v1 = h.web / 2 + h.shape.left - off
    z0, z1 = off, h.shape.deep - off
    ring = Ring(((v1, z1), (v0, z1), (v0, z0), (v1, z0)), True).drawn(bars.d)
    n = max(int(math.ceil((b - a - 2 * cover) / bars.apart - 1e-6)), 1)
    xs = np.linspace(a + cover, b - cover, n + 1)
    out = {"ledge": [[(x, v, z) for v, z in ring] for x in xs]}
    if bars.stitch:
        out["ledge_stitch"] = [[(x, v0, h.shape.deep / 2), (
            x, v1, h.shape.deep / 2)] for x in xs]
    inner = bars.d / 2 + bars.corner[1] / 2
    corners = [(v, z) for v, there in ((v0 + inner, h.shape.right), (
        v1 - inner, h.shape.left)) if there > 1e-6
        for z in (z0 + inner, z1 - inner)]
    out["ledge_corner"] = [[(a + cover, v, z), (b - cover, v, z)]
                           for v, z in corners]
    return out


def read_back(sets) -> Bars | None:
    """The bars of a ledge the model has in a beam."""
    by: dict = {}
    for s in sets:
        by.setdefault(str((s.set or {}).get("partition") or ""), []).append(s)
    if "ledge" not in by:
        return None
    s = by["ledge"][0]
    xs = np.array([b.points[:, :2].mean(0) for b in s.bars])
    far = np.linalg.norm(xs - xs[0], axis=1)
    apart = float(np.median(np.diff(np.sort(far)))) if len(far) > 1 else .20
    corner = by.get("ledge_corner")
    stitch = by.get("ledge_stitch")
    return Bars(s.grade, s.diameter, round(apart, 4), (
        corner[0].grade, corner[0].diameter) if corner else ("CA-50", .008),
        stitch[0].diameter if stitch else 0.0)

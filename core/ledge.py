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
from shapely.geometry import LineString, Point

from core import concrete_strength as cs
from core import nbr6118 as code
from core import slab_strength
from core.calc_checks import compared
from core.i18n import tr
from core.units import localized

#: Where the load is on a ledge, as a part of it from the web: as the slab
#: bends, it goes to the tip.
REACH = 2 / 3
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
        # Inverted, the underside of the beam is that of the slab.
        done = link.run("beams_fit_slab", beams=mine, place="inverted")
        left = set(done.get("no_slab") or ())
        for n in mine:
            if n not in left:
                # Asked again: an answer kept is of before this step.
                own = link.write("element_get", id=n)["params"]
                link.run("element_set", id=n, params={"top_offset": round(
                    own["top_offset"] - known[n].ledge.deep, 5)})
        return {"changed": [n for n in mine if n not in left],
                "no_slab": sorted(left)}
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
    """A ledge along a line of beams, and what is on it: kN on a metre of each
    side, of the ultimate combinations."""

    shape: Shape
    web: float
    load: tuple

    @property
    def hang(self) -> float:
        """What the stirrups of the web hang up, kN/m: at one side alone it
        is one of their legs that does."""
        left, right = self.load
        return max(left + right, 2 * max(left, right))

    @property
    def turn(self) -> float:
        """What it turns the web by, kN.m/m: the load of a side is out of the
        middle of the web; those of both sides are there at once."""
        left, right = (q * (self.web / 2 + REACH * far) for q, far in zip(
            self.load, (self.shape.left, self.shape.right)))
        return abs(left - right)

    def twisted(self, run) -> np.ndarray:
        """The torsion of the line with that turn, held at the supports."""
        more = np.zeros(len(run.x))
        for span in run.spans:
            here = (run.x >= span.a - 1e-9) & (run.x <= span.b + 1e-9)
            x = np.clip(run.x, span.low, span.high)
            more = np.where(here, self.turn * np.abs(
                x - (span.low + span.high) / 2), more)
        return run.t + np.where(run.t < 0, -1.0, 1.0) * more


def held(s, line, run) -> Held | None:
    """The ledge of a line of beams, the most of its pieces."""
    rows = [(k, k.member) for k in run.stretches if k.member.ledge]
    if not rows:
        return None
    shape = Shape(*(max(getattr(
        m.ledge, a if k.way > 0 else b) for k, m in rows) for a, b in (
            ("left", "right"), ("right", "left"))), max(
                m.ledge.deep for _k, m in rows))
    # All that the line takes along it, but what comes at one place and what
    # its web weighs, here with no factor.
    own = CONCRETE * min(m.width * m.height for _k, m in rows)
    most = 0.0
    for span in run.spans:
        i, j = run.at(span.low), run.at(span.high)
        if run.x[j] - run.x[i] < .30:
            continue
        total = run.v[:, i] - run.v[:, j] - sum(
            (drop for x, drop in run.points if span.low < x < span.high),
            np.zeros(len(run.v)))
        most = max(most, float(total.max()) / float(run.x[j] - run.x[i])
                   - own)
    rooms = [0.0, 0.0]
    for k, m in rows:
        side = np.array((-m.along[1], m.along[0]))
        middle = m.at[:2] + m.along * m.length / 2
        top = m.at[2] + m.ledge.deep
        for n, (sign, out) in enumerate(((1, m.ledge.left), (
                -1, m.ledge.right))):
            if out < 1e-6:
                continue
            way = side * sign
            tip = middle + way * (m.width / 2 + out / 2)
            p = next((p for p in s.panels if p.storey == line.storey
                      and p.area.buffer(out).contains(Point(tip)) and abs(
                          p.slab.top - p.slab.thickness - top) < NEAR), None)
            if p is not None:
                far = LineString([tip, tip + way * 40]).intersection(p.area)
                at = n if k.way > 0 else 1 - n
                rooms[at] = max(rooms[at], far.length)
    whole = sum(rooms)
    return Held(shape, rows[0][1].width, tuple(
        most * r / whole if whole > 0 else 0.0 for r in rooms))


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
        need = float(cs.flexure(concrete, code.fyd("CA-50"), load * arm, 1.0,
                                deep)[0])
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
        note=what + "; " + (tr("a corbel") if want["corbel"] else tr(
            "a cantilever")))]
    if want["corbel"]:
        strut = cs.Shear(run.concrete, 1.0, deep).strut
        rows.append(compared(
            "Struts of the ledge at the web", "22.5.1.2 c, 17.4.2.2",
            want["strut"] / strut, 1.0, False, "", slack=1e-3,
            used=want["strut"] / strut))
        mid = code.area(bars.stitch) / bars.apart if bars else 0.0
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

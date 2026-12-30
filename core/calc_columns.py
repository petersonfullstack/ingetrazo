# SPDX-License-Identifier: GPL-3.0-or-later
"""Columns storey by storey: how long each is between what holds it, one way
and the other (NBR 6118, 15.6), and what is changed of it in the drawing: one
piece for each storey, its section with a face or a corner staying where it
is, the way it is turned, and where the first begins."""
from __future__ import annotations

import copy
import math
from collections import defaultdict
from dataclasses import dataclass

from shapely.geometry import Point

from core import calc_store
from core.bim_link import BimCommand
from core.calc_model import REACH, SAME, Structure
from core.presize import _sized, held_at, holding

#: The slenderness up to which a column is designed here, and the most there
#: may be (NBR 6118, 15.8.1 and 15.8.3.3).
SLENDER, MOST = 90.0, 200.0
#: Between two cuts nearer than this there is no lift, only two beams that
#: come to the column at heights of their own.
SHORT = .50
#: What stays in place when a section changes: across and up the plan.
KEEP = {"middle": (0, 0), "left": (-1, 0), "right": (1, 0), "low": (0, -1),
        "high": (0, 1), "low-left": (-1, -1), "low-right": (1, -1),
        "high-left": (-1, 1), "high-right": (1, 1)}


@dataclass(frozen=True)
class Buckling:
    """One way of a lift: across its width (0) or its depth (1)."""

    #: The equivalent length, m, and the slenderness.
    length: float
    slender: float
    #: Its height between the axes of what holds it.
    height: float
    #: ``code``: the lesser of 15.6; ``free``: nothing holds its top;
    #: ``user``: as the user says; ``short``: no lift, between two beams.
    why: str


def lifts_of(s: Structure) -> dict:
    """The lifts of each stack, from the lowest up, by its name."""
    of = {n: k.name for k in s.stacks for n in k.pieces}
    out: dict = {k.name: [] for k in s.stacks}
    for b in s.bars.values():
        if b.kind == "column":
            out[of[b.piece]].append(b)
    for rows in out.values():
        rows.sort(key=lambda b: (s.nodes[b.i][2], b.id))
    return out


def _braces(s: Structure):
    """What holds the nodes of the columns: a function of a node and a way in
    plan that gives how deep the beam that goes that way is, 0.0 for the
    ground and None when nothing holds it. A beam that only hangs from the
    column (a cantilever) holds nothing."""
    floors = {n: f["id"].partition("/")[0] for f in s.model["floors"]
              for n in f["nodes"]}
    ground = {r["node"] for r in s.model["supports"]}
    stub = defaultdict(set)
    for m in s.model["members"]:
        if m["kind"] == "stub":
            stub[m["i"]].add(m["j"])
            stub[m["j"]].add(m["i"])
    known, beams = holding(s), defaultdict(list)
    for line in s.lines:
        if len(held_at(s, line, known)) < 2:
            continue
        for name in line.bars:
            b = s.bars[name]
            way = [q - p for p, q in zip(s.nodes[b.i], s.nodes[b.j])]
            long = math.hypot(*way)
            for n in (b.i, b.j):
                beams[n].append((way[0] / long, way[1] / long,
                                 b.section.size[1]))
    thick = defaultdict(float)
    for p in s.panels:
        thick[p.storey] = max(thick[p.storey], p.slab.thickness)

    def held(node: str, way: tuple) -> float | None:
        if node in ground:
            return 0.0
        deep = [h for n in (node, *stub[node]) for x, y, h in beams[n]
                if abs(x * way[0] + y * way[1]) > .7]
        if deep:
            return max(deep)
        # The slab alone holds it every way.
        return thick[floors[node]] if node in floors else None
    return held


def buckling(s: Structure, scene) -> dict:
    """``{bar: (across its width, across its depth)}`` of every lift: the
    lesser of its clear height more its side and of its height between axes
    (15.6); twice the height when nothing holds its top. A storey that holds
    the column one way alone does not cut its length the other way, however
    the lifts are turned."""
    said = (calc_store.section(scene, "restraints") or {}).get(
        "columns") or {}
    turns = {c.id: c.turn for c in s.read.columns}
    held, out = _braces(s), {}

    def z(node) -> float:
        return s.nodes[node][2]
    for lifts in lifts_of(s).values():
        for k, b in enumerate(lifts):
            c, n = math.cos(turns[b.piece]), math.sin(turns[b.piece])
            beta = (said.get(str(b.piece)) or {}).get("length") or (None,
                                                                    None)
            rows = []
            for way, to in enumerate(((c, n), (-n, c))):
                turn = math.sqrt((b.section.w if way == 0 else b.section.i)
                                 / b.section.a)
                if z(b.j) - z(b.i) < SHORT and len(lifts) > 1:
                    own = z(b.j) - z(b.i)     # what is between two beams
                    rows.append(Buckling(own, own / turn, own, "short"))
                    continue
                lo = hi = k
                while lo and held(lifts[lo].i, to) is None:
                    lo -= 1
                while hi + 1 < len(lifts) and held(lifts[hi].j, to) is None:
                    hi += 1
                foot, top = lifts[lo].i, lifts[hi].j
                low, high = held(foot, to) or 0.0, held(top, to)
                axes = z(top) - (high or 0.0) / 2 - z(foot) + low / 2
                if beta[way]:
                    long, why = beta[way] * axes, "user"
                elif high is None:
                    long, why = 2 * axes, "free"
                else:
                    clear = max(z(top) - high - z(foot), 0.0)
                    long, why = min(clear + b.section.size[way], axes), "code"
                rows.append(Buckling(long, long / turn, axes, why))
            out[b.id] = tuple(rows)
    return out


# ---- in the drawing -------------------------------------------------------------------------

def long_ones(s: Structure) -> dict:
    """The columns drawn as one through many storeys: ``{piece: the heights
    it is cut at}``."""
    cuts = defaultdict(set)
    for b in s.bars.values():
        if b.kind == "column":
            cuts[b.piece] |= {round(s.nodes[n][2], 4) for n in (b.i, b.j)}
    out = {}
    for n, zs in cuts.items():
        first, *rest = sorted(zs)
        kept = [rest.pop()] if rest else []
        for z in reversed(rest):
            if kept[-1] - z >= SHORT and z - first >= SHORT:
                kept.append(z)
        if len(kept) > 1:
            out[n] = [first, *reversed(kept)]
    return out


def sized(s: Structure, link, piece: int) -> tuple | None:
    """The width and the depth, or the diameter, of a column that can take
    another here: solid, of concrete, drawn storey by storey."""
    c = next(c for c in s.read.columns if c.id == piece)
    kind = link.query("type_get", type=link.project["elements"][str(piece)][
        "type"])["params"]
    if c.section.steel or kind.get("shape", "Solid") != "Solid" or kind.get(
            "profile_id") or piece in long_ones(s):
        return None
    return c.section.size[:1] if c.section.round else c.section.size


def one_each(s: Structure, scene):
    """The step that makes a column through many storeys one for each, with
    all that is said of it; None when there is none."""
    from core.storeys import _Step
    plan = long_ones(s)
    if not plan:
        return None

    def work(link, _scene):
        floors = sorted((lv["z"], lv["id"]) for lv in link.project["levels"])

        def near(z, most) -> int | None:
            found = min(floors, key=lambda f: abs(f[0] - z))
            return found[1] if abs(found[0] - z) <= most else None

        def ends(z) -> dict:
            level = near(z, .5)
            zs = {i: v for v, i in floors}
            return {} if level is None else {"top": {"Level": {
                "level": level, "offset": round(z - zs[level], 6)}}}
        out = {}
        for piece, cuts in plan.items():
            own = link.query("element_get", id=piece)
            params = own["params"]
            base = next(z for z, i in floors if i == own["level"]["id"])
            made = []
            copy_ = link.query("elements_export", ids=[piece])["elements"]
            for low, high in zip(cuts[1:], cuts[2:]):
                level = near(low, 1e9)
                z = next(v for v, i in floors if i == level)
                # With its mark, its notes and all else that is said of it.
                n, = link.run("elements_paste", elements=copy_,
                              level=level)["created"]
                link.run("element_set", id=n, params={
                    "base_offset": round(low - z, 6), "height": high - low,
                    **(ends(high) or {"top": "Unconnected"})})
                made.append(n)
            bottom = base + params["base_offset"]
            link.run("element_set", id=piece, params={
                "height": cuts[1] - bottom,
                **(ends(cuts[1]) or {"top": "Unconnected"})})
            out[piece] = made
        return out

    def after(scene, made):
        held = copy.deepcopy(calc_store.section(scene, "restraints") or {})
        own = copy.deepcopy(calc_store.section(scene, "criteria") or {})
        columns, pieces = held.get("columns") or {}, own.get("pieces") or {}
        for piece, new in made.items():
            said = columns.get(str(piece)) or {}
            if "length" in said:
                columns.update({str(n): {"length": said["length"]}
                                for n in new})
            if "top" in said:
                columns.setdefault(str(new[-1]), {})["top"] = said.pop("top")
            if str(piece) in pieces:
                pieces.update({str(n): copy.deepcopy(pieces[str(piece)])
                               for n in new})
        return calc_store.set_sections(
            scene, restraints=held or None, criteria=own or None)
    return _Step(BimCommand(work), after)


def moved(section, turn: float, then: tuple, keep: str) -> tuple:
    """How far the middle of a column goes when it takes the size ``then``
    and one of :data:`KEEP` stays where it is."""
    ax, ay = KEEP[keep]
    # From the plan to its own sides: the nearest of them.
    c, s = math.cos(turn), math.sin(turn)
    u, v = ax * c + ay * s, -ax * s + ay * c
    if ax and ay:
        u, v = (math.copysign(1, k) if abs(k) > .38 else 0.0 for k in (u, v))
    else:
        u, v = (math.copysign(1, k) if abs(k) > .71 or abs(abs(k) - abs(o))
                < 1e-9 and abs(k) > .5 else 0.0 for k, o in ((u, v), (v, u)))
    then = (*then, then[0])[:2]
    du = u * (section.size[0] - then[0]) / 2
    dv = v * (section.size[1] - then[1]) / 2
    return du * c - dv * s, du * s + dv * c


def resized(s: Structure, sizes: dict, keep: str) -> BimCommand:
    """The step that gives columns other sizes, ``{piece: (width, depth)}``
    or a diameter alone, of the concrete each is of."""
    rows = {c.id: c for c in s.read.columns}

    def work(link, _scene):
        for n, then in sizes.items():
            c = rows[n]
            dx, dy = moved(c.section, c.turn, then, keep)
            kind = _sized(link, "column", link.project["elements"][str(n)][
                "type"], then)
            link.run("elements_set_type", type=kind, ids=[n])
            if math.hypot(dx, dy) > 1e-6:
                link.run("element_set", id=n, params={"position": [
                    c.at[0] + dx, c.at[1] + dy]})
        return [link.id_of(n) for n in sizes]
    return BimCommand(work)


def turned(pieces, degrees: float) -> BimCommand:
    def work(link, _scene):
        for n in pieces:
            link.run("element_set", id=n, params={"rotation_deg": degrees})
        return [link.id_of(n) for n in pieces]
    return BimCommand(work)


def lowered(s: Structure, pieces, z: float) -> BimCommand:
    """The step that has columns begin at the height ``z``, their tops staying
    where they are; the foundation of each goes with it, unless another
    column stands on it too."""
    rows = {c.id: c for c in s.read.columns}
    pieces = [n for n in pieces if rows[n].z[1] - z > SAME]
    down, stay = {}, []
    for g in s.read.ground:
        on = [c for c in s.read.columns if abs(g.top - c.z[0]) <= .60
              and g.outline.buffer(REACH).contains(Point(c.at))]
        if on and all(c.id in pieces for c in on):
            down[g.id] = z - on[0].z[0]
        elif any(c.id in pieces for c in on):
            stay.append(g.id)

    def work(link, _scene):
        zs = {lv["id"]: lv["z"] for lv in link.project["levels"]}
        for n in pieces:
            own = link.query("element_get", id=n)
            link.run("element_set", id=n, params={
                "base_offset": round(z - zs[own["level"]["id"]], 6),
                "height": rows[n].z[1] - z})
        for n, by in down.items():
            was = link.query("element_get", id=n)["params"].get("top_offset")
            if was is not None:           # a pile has its own
                link.run("element_set", id=n, params={
                    "top_offset": round(was + by, 6)})
        return [link.id_of(n) for n in pieces]
    command = BimCommand(work)
    #: The foundations that stay, for another column stands on them.
    command.stay = stay
    return command


def hold(scene, pieces, **change):
    """The step that keeps the same of how many columns are held (see
    :func:`core.calc_model.keep_held`)."""
    kept = copy.deepcopy(calc_store.section(scene, "restraints") or {})
    columns = kept.setdefault("columns", {})
    for n in pieces:
        own = {**(columns.get(str(n)) or {}), **change}
        own = {k: v for k, v in own.items() if v is not None}
        if own:
            columns[str(n)] = own
        else:
            columns.pop(str(n), None)
    kept = {k: v for k, v in kept.items() if v}
    return calc_store.set_sections(scene, restraints=kept or None)

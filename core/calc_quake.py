# SPDX-License-Identifier: GPL-3.0-or-later
"""An earthquake on the structure, by the equivalent level forces of NBR
15421:2023, section 9: what is said of it, its cases — each way, off the
middle to either side — and how far the storeys go under them."""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field

from core import calc_store
from core import nbr15421 as code
from core.i18n import tr

#: What is said. ``ag``: the acceleration of the place, a part of that of
#: gravity (0: no earthquake); the class of the ``ground``, the category of
#: ``use``; by axis of the building, the ``system`` that resists ("": by what
#: the columns are of) and a ``period`` found by the modes, s (0: that of the
#: code). ``turns``: what the accidental twist is multiplied by (Ax); ``both``:
#: 30 % across along with each way; ``upright``: with the vertical one;
#: ``use_too``: the loads of use along with it, by ψ2; ``stored``: the part of
#: those of storage that weighs; ``under``: from the foot, and not from the
#: ground.
QUAKE = {"ag": 0.0, "ground": "C", "use": 1, "system": ["", ""],
         "period": [0.0, 0.0], "turns": 1.0, "both": False, "upright": True,
         "use_too": True, "stored": code.STORED, "under": True}


class Refused(ValueError):
    """What the code does not allow, said to the user."""


def said(scene) -> dict:
    return {**copy.deepcopy(QUAKE), **(calc_store.section(scene, "quake")
                                       or {})}


def keep(scene, **change):
    """The step that keeps ``change``."""
    now = {**said(scene), **change}
    if not 0 <= now["ag"] <= .15 + 1e-9:
        raise Refused(tr("In Brazil the acceleration goes up to 0.15 g "
                         "(NBR 15421:2023, Table 1)"))
    if not 1 <= now["turns"] <= 3:
        raise Refused(tr("The accidental twist is multiplied by 1 to 3 "
                         "(NBR 15421:2023, 9.4.2)"))
    kept = {k: v for k, v in now.items() if v != QUAKE[k]}
    return calc_store.set_sections(scene, quake=kept or None)


@dataclass
class Floor:
    """What pushes a floor."""

    key: str
    name: str
    z: float
    block: int
    weight: float
    #: The force along each axis, kN.
    force: tuple


@dataclass
class Report:
    """How it was worked out, for the user to see."""

    ag: float = 0.0
    zone: int = 0
    category: str = "A"
    use: int = 1
    #: By building: what pushes it along each axis, its weight and height.
    blocks: dict = field(default_factory=dict)
    floors: list = field(default_factory=list)
    #: Ev over G.
    upright: float = 0.0
    turns: float = 1.0


def usual(make) -> str:
    """The system by what the columns are of: the one that asks for the most
    of those with bars of concrete."""
    columns = [b for b in make.bars.values() if b.kind == "column"]
    return "steel" if columns and all(b.section.steel for b in columns) \
        else "frames"


def shake(side, quake: dict, dead: dict, stored: dict) -> Report | None:
    """Puts the cases on the structure of ``side`` (:class:`core.calc_wind.
    Sideways`); ``dead`` and ``stored``: what weighs on each plate and what
    is stored there, ``{plate: (kN, x, y)}``."""
    from core.calc_wind import WAYS
    ag, make = quake["ag"], side.make
    if not ag:
        return None
    rep = Report(ag, code.zone(ag), code.category(ag), quake["use"],
                 turns=quake["turns"])
    if rep.zone == 0:
        return rep
    foot = side.foot if quake["under"] else side.report.base
    rows = []
    for p in make.plates:
        n, x, y = dead.get(p.key, (0.0, 0.0, 0.0))
        more, mx, my = stored.get(p.key, (0.0, 0.0, 0.0))
        more *= quake["stored"]
        if n + more > 0 and p.z > foot + .30:
            whole = n + more
            rows.append((p, whole, (n * x + more * mx) / whole, (
                n * y + more * my) / whole))
    first = usual(make)
    forces: dict = {}
    for of in sorted({p.block for p, *_r in rows}):
        mine = [r for r in rows if r[0].block == of]
        high = max(r[0].z for r in mine) - foot
        weight = sum(r[1] for r in mine)
        ways = []
        for axis in (0, 1):
            got = code.push(ag, quake["ground"], quake["use"], quake[
                "system"][axis] or first, high, quake["period"][axis])
            ways.append(got)
            if rep.zone == 1:             # 7.3.2
                parts = [code.LEAST * r[1] for r in mine]
            else:
                parts = [got.part * weight * k for k in code.shared(
                    [(r[1], r[0].z - foot) for r in mine], got.power)]
            for r, kn in zip(mine, parts):
                forces.setdefault(r[0].key, [0.0, 0.0])[axis] = kn
        rep.blocks[of] = {"ways": ways, "weight": weight, "high": high}
    rep.floors = [Floor(p.key, p.name, p.z, p.block, n, tuple(
        forces[p.key])) for p, n, _x, _y in rows]
    if rep.zone > 1 and quake["upright"]:
        rep.upright = code.upright(ag, quake["ground"])
    plans = {p.key: side.plan(side._shapes(p)) for p, *_r in rows}
    across = (.3, -.3) if quake["both"] else (0.0,)
    for k in range(4):
        n, sign = k // 2, 1 - 2 * (k % 2)
        for e in ("+", "-"):
            for m, part in enumerate(across):
                way = f"{k}{e}{m if len(across) > 1 else ''}"
                name = tr("Earthquake {way}", way=WAYS[k]) + \
                    f" · e{e.replace('-', '−')}"
                if part:
                    name += f" · {'+' if part > 0 else '−'}30 % " + "YX"[n]
                case = side.carry.case(
                    f"quake|{way}", name, nature="quake", action="quake",
                    way=way, upright=rep.upright,
                    psi=None if quake["use_too"] else (0.0, 0.0, 0.0))
                for p, _n, x, y in rows:
                    f = forces[p.key]
                    to = (1j if n else 1) * side.axis
                    push = (f[n] * sign * to + f[1 - n] * part * (
                        1 if n else 1j) * side.axis)
                    plan = plans[p.key] or (0, 0, 0, 0)
                    wide = plan[2] - plan[0] if n else plan[3] - plan[1]
                    off = (1 if n else 1j) * side.axis * code.ASIDE * quake[
                        "turns"] * wide * (1 if e == "+" else -1)
                    at = complex(x, y) + off
                    side.place(case, p.key, push, (at.real, at.imag))
    return rep


def look(s, soft, cases) -> dict:
    """How far each storey goes under the quake, as cracked and by Cd, what
    the second order adds to it (9.5, 9.6), and how unevenly its two ends go
    (Table 7, type 1). ``soft``: how the nodes of the cracked structure go."""
    from core.calc_sway import axis_of, lifts_of, way_of, weights
    rep = s.wind.quake
    loads, out = weights(s), {"rows": [], "factors": {}, "zone": rep.zone,
                              "category": rep.category}
    serve = {c.id for c in s.cases if c.nature in ("dead", "use")}
    down = {p.key: sum(r[p.key][0] for i, r in loads.items()
                       if i in serve and p.key in r) for p in s.plates}
    _w, worth, limit = code.USES[rep.use]
    worst: dict = {}
    for case in cases:
        axis, way, most = axis_of(case), way_of(s, case), 0.0
        for of, block in rep.blocks.items():
            floors = sorted((f for f in rep.floors if f.block == of),
                            key=lambda f: f.z)
            push = block["ways"][axis]
            before, low = 0.0, s.foot
            for n, f in enumerate(floors):
                plate = next(r[f.key] for r in loads.values() if f.key in r)
                goes = float(soft.plate(case.id, f.key, *plate[1:]) @ way)
                over = floors[n:]
                shear = sum(o.force[axis] for o in over)
                high = f.z - low
                theta = sum(down[o.key] for o in over) * abs(
                    goes - before) / (worth * shear * high) \
                    if shear > 0 and high > .30 else 0.0
                ends = [float(soft.node(case.id, b.j)[:2] @ way)
                        for lifts in lifts_of(s).values() for b in lifts
                        if s.where.get(b.id) == f.key]
                mean = (max(ends) + min(ends)) / 2 if ends else 0.0
                uneven = max(map(abs, (max(ends), min(ends)))) / abs(
                    mean) if abs(mean) > 1e-9 else 1.0
                key = (f.key, axis)
                row = {"storey": f.key, "name": f.name, "axis": axis,
                       "high": high, "shear": shear, "theta": theta,
                       "uneven": uneven, "between": abs(goes - before)
                       * push.cd / worth, "whole": abs(goes) * push.cd
                       / worth, "limit": limit * high,
                       "unstable": code.unstable(push.cd)}
                had = worst.setdefault(key, row)
                for k in ("theta", "uneven", "between", "whole"):
                    had[k] = max(had[k], row[k])
                most = max(most, theta)
                before, low = goes, f.z
        # Each storey as far between its two columns that go the farthest.
        for lifts in lifts_of(s).values():
            for b in lifts:
                row = worst.get((s.where.get(b.id), axis))
                long = s.nodes[b.j][2] - s.nodes[b.i][2]
                if row is None or long < .50:
                    continue
                go = abs(float((soft.node(case.id, b.j) - soft.node(
                    case.id, b.i))[:2] @ way))
                cd = rep.blocks[next(f.block for f in rep.floors if f.key
                                     == row["storey"])]["ways"][axis].cd
                row["between"] = max(row["between"], go * cd / worth
                                     * row["high"] / long)
        out["factors"][case.id] = 1 / (1 - most) if code.CALM < most < 1 \
            else 1.0
    for row in worst.values():
        more = 1 / (1 - row["theta"]) if code.CALM < row["theta"] < 1 else 1.0
        row["between"] *= more
        row["whole"] *= more
        # Ax of 9.4.2, asked of category C.
        row["twist"] = min(max((row["uneven"] / 1.2) ** 2, 1.0), 3.0) \
            if rep.category == "C" and row["uneven"] > 1.2 else 1.0
        row["bad"] = [w for w, on in (
            ("far", row["between"] > row["limit"] * 1.001),
            ("unstable", row["theta"] > row["unstable"] + 1e-6),
            ("twist", row["twist"] > rep.turns + .01)) if on]
        out["rows"].append(row)
    return out


#: What is wrong with a storey, said.
WRONG = {"far": "It goes farther than Table 9 lets",
         "unstable": "θ is over the most of 9.6: make it stiffer",
         "twist": "One side goes over 1.2 times the mean: say the accidental "
                  "twist by Ax and calculate again (9.4.2)"}


def told(rep: Report | None) -> list[str]:
    """Lines that say how it was worked out."""
    from core.units import localized
    if rep is None:
        return []

    def num(v, n=3) -> str:
        return localized(f"{v:.{n}f}")
    out = [tr("ag = {ag} g: zone {zone}, category {cat} (Tables 1 and 5)",
              ag=num(rep.ag), zone=rep.zone, cat=rep.category)]
    if rep.zone == 0:
        return [*out, tr("In zone 0 nothing is asked for (7.3.1)")]
    if rep.zone == 1:
        return [*out, tr("In zone 1, 1 % of the weight of each floor along "
                         "each way (7.3.2)")]
    for block in rep.blocks.values():
        for axis, p in zip("XY", block["ways"]):
            out.append(tr(
                "Along {axis}: {system}, R = {r}; T = {t} s (Ta = {ta} s); "
                "Cs = {cs}; W = {w} kN; H = {h} kN; k = {k}", axis=axis,
                system=tr(code.SYSTEMS[p.system][0]), r=num(p.r, 2),
                t=num(p.period), ta=num(p.about), cs=num(p.part, 4),
                w=num(block["weight"], 0), h=num(
                    p.part * block["weight"], 0), k=num(p.power, 2)))
    if rep.upright:
        out.append(tr("Vertical one: {p} of the permanent loads, up and down "
                      "(8.4)", p=num(rep.upright)))
    return out

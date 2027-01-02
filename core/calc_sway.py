# SPDX-License-Identifier: GPL-3.0-or-later
"""How the whole structure stands: how much more its going sideways asks of it
(α and γz, NBR 6118, 15.5; 0.95·γz or P-Δ, 15.7), how far it drifts (Table
13.3; NBR 8800, Table B.1), how long it takes to swing (NBR 6123, 4.1) and
where each floor has its mass and its stiffness. :func:`look` works it out of
what the analysis answered; :class:`core.calc_run.Run` amplifies the cases of
the wind by it. kN, m."""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

from core import calc_quake, calc_wind, combinations
from core.calc_answer import N
from core.calc_columns import lifts_of
from core.calc_wind import PLAIN, SIDEWAYS, SLOW
from core.i18n import tr
from core.units import localized

#: Up to here the nodes are held fixed, and up to here 0.95·γz is good.
FIXED, MOST = 1.10, 1.30
#: The part of the wind of the frequent combination (Table 13.3).
FREQUENT = .30
#: The drift allowed: of the top over the height, of a storey over its own.
LIMITS = {"concrete": (1700, 850), "steel": (400, 500), "shed": (300, None)}
#: How much more a structure of steel goes sideways in the second order: up to
#: here little, and up to here not much (NBR 8800, 4.10.4); and what is left
#: of its stiffness past the first (4.10.7.1.2).
LITTLE, MUCH, SOFTER = 1.10, 1.40, .80
#: From how many storeys up γz and the stiffness of 15.7.3 are good.
STOREYS = 4


def sideways(s) -> list:
    return [c for c in s.cases if c.nature in SIDEWAYS]


def axis_of(case) -> int:
    """0 along X of the building, 1 along Y."""
    return int(case.way[0]) // 2


def way_of(s, case) -> np.ndarray:
    """Which way it pushes, in plan."""
    k = int(case.way[0])
    turn = math.radians(s.wind.turn)
    along = (math.cos(turn), math.sin(turn)) if k < 2 else (
        -math.sin(turn), math.cos(turn))
    return np.array(along) * (1 if k % 2 == 0 else -1)


def weights(s) -> dict:
    """``{case: {plate: (kN, x, y)}}`` of the loads that go down."""
    if getattr(s, "_weights", None) is None:
        down = {c.id for c in s.cases if c.nature not in (
            *SIDEWAYS, *calc_wind.IMPOSED)}
        s._weights = {c["id"]: calc_wind.gathered(
            s.nodes, s.model["members"], s.model["slabs"], [c], s.where)
            for c in s.model["cases"] if c["id"] in down}
    return s._weights


def _pushes(s, case: str, block: int, beside: bool = True) -> list:
    """The forces along the ground of a case on one of the buildings and how
    high each is: ``(fx, fy, z)``. ``beside``: with what goes with it."""
    nodes, out = s.nodes, []
    floors = {f["id"]: f["z"] for f in s.model["floors"]}
    bars = {m["id"]: m for m in s.model["members"]}
    of = {p.key: p.block for p in s.plates}
    at = {n: s.where.get(b.id) for b in s.bars.values() for n in (b.i, b.j)}
    ids = {case, s.wind.beside.get(case) if beside else case}
    for x in (x for c in s.model["cases"] if c["id"] in ids
              for x in c["loads"]):
        kind = x["type"]
        on = x["floor"] if kind == "floor" else at.get(x["node"]) \
            if kind == "node" else s.where.get(x.get("member"))
        if of.get(on, 0) != block:
            continue
        if kind == "floor":
            out.append((*x["f"][:2], floors[x["floor"]]))
        elif kind == "node":
            out.append((*x["f"][:2], nodes[x["node"]][2]))
        elif kind in ("line", "point"):
            m = bars[x["member"]]
            p, q = nodes[m["i"]], nodes[m["j"]]
            long = math.dist(p, q)
            if kind == "point":
                out.append((*x["f"][:2], p[2] + (q[2] - p[2]) * x["at"]
                            / long))
            else:
                n = sum(x["q"]) / 2 * (x["to"] - x["from"])
                out.append((n * x["dir"][0], n * x["dir"][1], p[2] + (
                    q[2] - p[2]) * (x["from"] + x["to"]) / 2 / long))
    return out


class Moved:
    """How the nodes go under each case, of one analysis."""

    def __init__(self, s, sets, order) -> None:
        self.s, self.index = s, {n["id"]: k for k, n in enumerate(
            s.model["nodes"])}
        self.order = {i: k for k, i in enumerate(order)}
        n = len(s.model["nodes"])
        self.u = np.stack([np.asarray(r["moved"]).reshape(-1, 6)[:n]
                           for r in sets]) if sets else np.zeros((0, n, 6))
        self.at = np.array([p["at"] for p in s.model["nodes"]]).reshape(-1, 3)
        self.floors = {f["id"]: [self.index[k] for k in f["nodes"]]
                       for f in s.model["floors"]}

    def node(self, case: str, node: str) -> np.ndarray:
        return self.u[self.order[case], self.index[node]]

    def plate(self, case: str, key: str, x: float, y: float) -> np.ndarray:
        """How a place of a plate goes along the ground."""
        u = self.u[self.order[case]]
        on = self.floors.get(key)
        if on:                            # as one piece
            k = on[0]
            turn = u[k, 5]
            return np.array((u[k, 0] - turn * (y - self.at[k, 1]),
                             u[k, 1] + turn * (x - self.at[k, 0])))
        on = [self.index[b.j] for b in self.s.bars.values()
              if b.kind == "column" and self.s.where.get(b.id) == key
              and b.j in self.index] or [
                  self.index[n] for b in self.s.bars.values()
                  if self.s.where.get(b.id) == key for n in (b.i, b.j)
                  if n in self.index]
        return u[on, :2].mean(0) if on else np.zeros(2)


def heaviest(s, case, code: str = "concrete") -> tuple:
    """Of the ultimate combinations with a case, the factors of the one with
    the most weight: what the second order is worked out under."""
    loads = {c: sum(n for n, _x, _y in rows.values())
             for c, rows in weights(s).items()}
    best, most = {}, -1.0
    for c in combinations.ultimate(s.cases, code, own=s.factors):
        if case.id not in c.factors or c.kind != "normal":
            continue
        down = {k: v for k, v in c.factors.items() if k in loads}
        whole = sum(v * loads[k] for k, v in down.items())
        if whole > most:
            best, most = down, whole
    return best, max(most, 0.0)


def gamma_z(s, moved: Moved, case, block: int, safer: bool) -> tuple:
    """γz of a case sideways on one of the buildings, under the most weight
    that goes with it, and the two moments it comes from, kNm. Only what goes
    sideways by it counts; the movement is that of the middle of the weights
    of each plate."""
    down, _n = heaviest(s, case)
    way, loads = way_of(s, case), weights(s)
    first = float(sum((fx * way[0] + fy * way[1]) * (z - s.foot)
                      for fx, fy, z in _pushes(s, case.id, block)))
    second = 0.0
    for p in s.plates:
        for i, k in down.items() if p.block == block else ():
            if p.key in loads[i]:
                n, x, y = loads[i][p.key]
                second += k * n * float(moved.plate(case.id, p.key, x, y)
                                        @ way)
    if safer:                             # 15.3.1, with γf3 = 1.1
        second /= 1.1
    if first <= 1e-9:
        return 1.0, first, second
    return (1 / (1 - second / first) if second < first else math.inf,
            first, second)


def alpha(s, moved: Moved, case, block: int) -> tuple:
    """α of 15.5.2 of one of the buildings, what it is held against and how
    many storeys: the stiffness is that of a column by itself whose top goes
    as far under the same forces."""
    way, loads = way_of(s, case), weights(s)
    use = {c.id for c in s.cases if c.nature in ("dead", "use")}
    mine = {p.key for p in s.plates if p.block == block}
    floors = [p for p in s.plates if p.key in mine and p.z > s.foot + .30
              and not p.alone]
    if not floors:
        return 0.0, 1.0, 0
    top = max(floors, key=lambda p: p.z)
    high = top.z - s.foot
    whole = sum(r[0] for i, rows in loads.items() if i in use
                for k, r in rows.items() if k in mine)
    middle = [r[top.key] for r in loads.values() if top.key in r]
    x, y = middle[0][1:] if middle else (0.0, 0.0)
    drift_ = float(moved.plate(PLAIN + case.id, top.key, x, y) @ way)
    push = float(sum((fx * way[0] + fy * way[1]) * (z - s.foot) ** 2 * (
        3 * high - (z - s.foot)) / 6 for fx, fy, z in _pushes(
            s, case.id, block, beside=False)))
    n = len({round(p.z, 1) for p in floors})
    # 15.5.1: Ecs 10 % up.
    value = 0.0 if drift_ <= 1e-12 or push <= 0 else high * math.sqrt(
        whole / (1.1 * push / drift_))
    if n < STOREYS:
        return value, .2 + .1 * n, n
    thin = [max(b.section.size) >= 5 * min(b.section.size)
            for b in s.bars.values() if b.kind == "column"
            and s.where.get(b.id) in mine]
    return value, .7 if thin and all(thin) else .6 if any(thin) else .5, n


#: What is done with a case, the gentlest first.
HOWS = ("first", "none", "steel", "gz", "pdelta")


def _stands(s, sway: dict, kind: str, soft: Moved, whole: Moved,
            case) -> dict:
    """How the building that asks for the most stands under a case."""
    rows = []
    for block in sorted({p.block for p in s.plates if not p.alone}):
        value, limit, storeys = alpha(s, whole, case, block)
        gz, first, second = gamma_z(s, soft, case, block, sway["gf3"])
        if kind != "concrete":
            how = "steel"                 # by its own rules (NBR 8800, 4.10)
        elif sway["second"] == "always":
            how = "pdelta"
        elif storeys >= STOREYS:
            how = "none" if gz <= FIXED else "gz" if gz <= MOST else "pdelta"
        else:                             # of the whole section, as it is
            how = "first" if value <= limit else "pdelta"
        rows.append({"alpha": value, "alpha_limit": limit, "gz": gz,
                     "first": first, "second": second, "how": how,
                     "storeys": storeys, "block": block})
    if not rows:
        return {"alpha": 0.0, "alpha_limit": 1.0, "gz": 1.0, "first": 0.0,
                "second": 0.0, "how": "steel" if kind != "concrete"
                else "pdelta" if sway["second"] == "always" else "first",
                "storeys": 0, "block": 0}
    worst = max(rows, key=lambda r: (HOWS.index(r["how"]), r["gz"]
                                     if r["storeys"] >= STOREYS else 0.0,
                                     r["alpha"] / r["alpha_limit"]))
    # Those of few storeys that P-Δ is asked for by their own α.
    worst["few"] = [r["block"] for r in rows if r["how"] == "pdelta"
                    and r["storeys"] < STOREYS]
    return worst


def _case(s, i: str):
    return next(c for c in s.cases if c.id == i)


def kind_of(s) -> str:
    """``steel``, a ``shed`` of it, or ``concrete``. A storey has a slab, or
    beams both ways at most of its columns; a girt at the ends of a shed is
    none."""
    columns = [b for b in s.bars.values() if b.kind == "column"]
    if not columns or not all(b.section.steel for b in columns):
        return "concrete"
    ties: dict = defaultdict(lambda: defaultdict(list))
    for b in s.bars.values():
        if b.kind == "beam":
            for n in (b.i, b.j):
                ties[s.where.get(b.id)][n].append(math.atan2(
                    b.b[1] - b.a[1], b.b[0] - b.a[0]))
    reach = [(min(z), max(z)) for z in (
        [s.nodes[n][2] for b in lifts for n in (b.i, b.j)]
        for lifts in lifts_of(s).values()) if z]
    levels: list = []
    for p in sorted(s.plates, key=lambda p: p.z):
        there = sum(low + .30 < p.z < high + .30 for low, high in reach)
        both = sum(any(abs(math.sin(a - b)) > .5 for a in ways for b in ways)
                   for ways in ties[p.key].values())
        if p.z > s.foot + .30 and not p.alone and (
                p.area or both > .5 * there) and (
                    not levels or p.z > levels[-1] + 1.80):
            levels.append(p.z)
    return "steel" if len(levels) > 1 else "shed"


def light(s, rows, case, blocks) -> list[str]:
    """The columns of concrete whose compression is small, NSd < 0.1·Ac·fcd,
    under the most weight that goes with a case: the stiffness of 15.7.3 is
    not good for them in a building of few storeys, one of ``blocks``.
    ``rows``: ``{bar: {case: its forces}}``."""
    down, _n = heaviest(s, case)
    of = {p.key: p.block for p in s.plates}
    out = []
    for name, lifts in lifts_of(s).items():
        b = lifts[0]
        if b.section.steel or not b.section.fck \
                or of.get(s.where.get(b.id)) not in blocks:
            continue
        n = -sum(k * float(rows[b.id][i][0, 1 + N]) for i, k in down.items())
        if n < .1 * b.section.a * b.section.fck / 1.4:
            out.append(name)
    return out


def grown(s, ways, got, cases) -> float:
    """How much more a storey of a structure of steel goes sideways in the
    second order, the worst of them all (NBR 8800, 4.10.4.8): what the push
    adds to the weight there over what it does in the first order."""
    both, _first, of = got
    after = Moved(s, both.sets, both.order)
    before = Moved(s, cases.sets, cases.order)
    worst = 1.0
    for case in ways:
        way = way_of(s, case)
        for b in (b for lifts in lifts_of(s).values() for b in lifts):
            high = s.nodes[b.j][2] - s.foot
            first = 1.4 * float(before.node(case.id, b.j)[:2] @ way)
            if high < .50 or first < high * 1e-5:
                continue
            second = float((after.node(case.id, b.j) - after.node(
                of[case.id], b.j))[:2] @ way)
            worst = max(worst, second / first)
    return worst


def moves(ratio: float) -> str:
    """The class of 4.10.4 of NBR 8800."""
    return "small" if ratio <= LITTLE + 1e-6 else "medium" if ratio <= MUCH \
        else "large"


def drift(s, moved: Moved, case, every: list | None = None) -> list[dict]:
    """How far each column goes from storey to storey under the wind whole,
    the worst of each storey, and its top; ``every``: those of them all are
    put there."""
    out: dict = {}
    way = way_of(s, case)
    foot = s.foot
    for name, lifts in lifts_of(s).items():
        for b in lifts:
            z0, z1 = s.nodes[b.i][2], s.nodes[b.j][2]
            if z1 - z0 < .50:
                continue
            low, high = (float(moved.node(PLAIN + case.id, n)[:2] @ way)
                         for n in (b.i, b.j))
            row = {"storey": b.storey, "column": name, "high": z1 - z0,
                   "z": z1 - foot, "between": abs(high - low),
                   "whole": abs(high)}
            if every is not None:
                every.append(row.copy())
            had = out.get(b.storey)
            if had is None:
                out[b.storey] = row
            else:
                if row["between"] / row["high"] > had["between"] / had[
                        "high"]:
                    had.update({k: row[k] for k in ("column", "high",
                                                    "between")})
                if row["whole"] > had["whole"]:
                    had.update(whole=row["whole"], z=row["z"])
    return sorted(out.values(), key=lambda r: r["z"])


def centres(s, sets) -> list[dict]:
    """Where each floor has the middle of its mass, and the place that a twist
    of it leaves still: a push there does not turn it."""
    loads = weights(s)
    moved = Moved(s, sets, [r["id"] for r in sets])
    out = []
    for f in s.model["floors"]:
        case = f"turn|{f['id']}"
        if case not in moved.order:
            continue
        n = sx = sy = 0.0
        for i, rows in loads.items():
            if _case(s, i).nature == "dead" and f["id"] in rows:
                kn, x, y = rows[f["id"]]
                n, sx, sy = n + kn, sx + kn * x, sy + kn * y
        k = moved.floors[f["id"]][0]
        u, at = moved.u[moved.order[case], k], moved.at[k]
        turn = float(u[5])
        still = (float(at[0] - u[1] / turn), float(at[1] + u[0] / turn)) \
            if abs(turn) > 1e-15 else None
        out.append({"storey": f["id"], "mass": (sx / n, sy / n) if n
                    else None, "stiff": still, "kn": n})
    return out


def look(s, sway: dict, soft: Moved, whole: Moved, periods, turns) -> dict:
    """The stability of the structure, and by how much each case sideways is
    to be multiplied (``factors``; None for one that asks for P-Δ)."""
    kind, out = kind_of(s), {"cases": {}, "factors": {}, "notes": []}
    out["kind"] = kind
    limits = LIMITS[kind]
    part = FREQUENT if kind == "concrete" else 1.0
    out["limits"], out["part"] = limits, part
    drifts: dict = {}
    each: dict = {}
    storeys = 0
    shaken = [c for c in sideways(s) if c.nature == "quake"]
    if shaken:
        out["quake"] = calc_quake.look(s, soft, shaken)
        for case in shaken:
            k = out["factors"][case.id] = out["quake"]["factors"][case.id]
            out["cases"][case.id] = {
                "axis": axis_of(case), "nature": "quake", "how": "theta",
                "alpha": 0.0, "alpha_limit": 1.0, "gz": k, "first": 0.0,
                "second": 0.0, "storeys": 0, "block": 0}
    for case in sideways(s):
        if case.nature == "quake":
            continue
        row = {"axis": axis_of(case), "nature": case.nature,
               **_stands(s, sway, kind, soft, whole, case)}
        gz, how = row["gz"], row["how"]
        row["gz"] = gz if math.isfinite(gz) else None
        storeys = max(storeys, row["storeys"])
        out["factors"][case.id] = None if how == "pdelta" else \
            .95 * gz if how == "gz" else 1.0
        if case.nature == "wind":
            every: list = []
            rows = drift(s, whole, case, every)
            for r in every:
                had = each.setdefault((r["column"], r["storey"], axis_of(
                    case)), {**r, "axis": axis_of(case), "between": 0.0,
                             "whole": 0.0})
                for k in ("between", "whole"):
                    had[k] = max(had[k], part * r[k])
            for r in rows:
                r = {**r, "case": case.id, "axis": axis_of(case),
                     "between": part * r["between"],
                     "whole": part * r["whole"]}
                key = (r["storey"], r["axis"])
                had = drifts.get(key)
                if had is None:
                    drifts[key] = r
                    continue
                if r["between"] / r["high"] > had["between"] / had["high"]:
                    had.update({k: r[k] for k in ("between", "high", "column",
                                                  "case")})
                had["whole"] = max(had["whole"], r["whole"])
        out["cases"][case.id] = row
    out["storeys"] = storeys
    out["drift"] = sorted(drifts.values(), key=lambda r: (r["axis"], r["z"]))
    out["columns"] = list(each.values())
    out["high"] = max((s.nodes[b.j][2] for b in s.bars.values()
                       if b.kind == "column"), default=s.foot) - s.foot
    side = [m for m in periods or () if max(m["mass"][:2]) > .10]
    out["period"] = side[0]["period"] if side else None
    # The table of the code is of buildings as they stand; the frame by
    # itself, without its walls, swings slower.
    out["period_about"] = s.wind.period or None
    out["centres"] = centres(s, turns)
    return out


def words(how: str) -> str:
    """How the second order was taken, said."""
    return {
        "none": tr("Nodes held fixed: no second order of the whole"),
        "first": tr("Nodes held fixed: first order, of the whole section"),
        "gz": tr("Pushed sideways by 0.95·γz (15.7.2)"),
        "theta": tr("By θ of NBR 15421:2023, 9.6"),
        "pdelta": tr("Worked out with P-Δ"),
        "steel": tr("Of steel: worked out with P-Δ (NBR 8800, 4.10.7)")}[how]


def of_steel(got: dict) -> str:
    """How a structure of steel moves sideways, said (NBR 8800, 4.10.4)."""
    return tr("The second order takes the steel {r} times as far: ",
              r=localized(f"{got['ratio']:.2f}")) + tr(CLASSES[got["class"]])


#: The classes of a structure of steel, said.
CLASSES = {"small": "It moves little sideways",
           "medium": "It moves sideways: worked out with 80 % of its "
                     "stiffness",
           "large": "It moves much sideways: worked out with 80 % of its "
                    "stiffness, and out of plumb with the wind as well"}

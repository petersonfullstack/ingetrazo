# SPDX-License-Identifier: GPL-3.0-or-later
"""The loads put together: NBR 6118, 11.8 and Tables 11.1 to 11.4, for
concrete, and NBR 8800:2024, 4.8.7 and Tables 1 and 2, for steel. A
combination is a factor for each case of load; the analysis solves the sum."""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from core.i18n import tr
from core.units import localized

#: What a load is.
NATURES = ("dead", "use", "wind", "heat", "special", "exceptional", "tilt",
           "set", "quake")
#: What supports that move and shrinkage are multiplied by where they do harm
#: (Table 11.1); where they help they are left out.
SET = {"normal": 1.2, "special": 1.2, "exceptional": 0.0}
#: ψ0, ψ1 and ψ2 (NBR 6118, Table 11.2; NBR 8800:2024, Table 2).
PSI = {"home": (.5, .4, .3), "public": (.7, .6, .4), "store": (.8, .7, .6),
       "wind": (.6, .3, 0.0), "heat": (.6, .5, .3)}
#: What the loads are multiplied by, by the kind of combination: permanent,
#: of use, wind, temperature (NBR 6118, Table 11.1; NBR 8800:2024, Table 1,
#: the permanent ones together).
GAMMA = {
    "concrete": {"normal": (1.4, 1.4, 1.4, 1.2), "special": (1.3, 1.2, 1.2, 1.0),
                 "exceptional": (1.2, 1.0, 1.0, 0.0)},
    "steel": {"normal": (1.35, 1.5, 1.4, 1.2), "special": (1.25, 1.3, 1.2, 1.0),
              "exceptional": (1.15, 1.0, 1.0, 1.0)}}
CLAUSES = {
    "concrete": {"normal": "NBR 6118:2023, Table 11.3",
                 "special": "NBR 6118:2023, Table 11.3",
                 "exceptional": "NBR 6118:2023, Table 11.3"},
    "steel": {"normal": "NBR 8800:2024, 4.8.7.2.1",
              "special": "NBR 8800:2024, 4.8.7.2.2",
              "exceptional": "NBR 8800:2024, 4.8.7.2.4"}}
#: The combinations of service (NBR 6118, Table 11.4): almost permanent,
#: frequent and rare.
SERVICE = ("quasi", "frequent", "rare")


@dataclass(frozen=True)
class Case:
    """One load, solved by itself."""

    id: str
    name: str
    nature: str = "dead"
    #: Of those of use, how it combines (a key of :data:`PSI`).
    sort: str = ""
    #: Cases of one ``action`` act together; those of one with different
    #: ``way`` never do (the wind from each side).
    action: str = ""
    way: str = ""
    #: Which panels it is on when the load of use may be on some and not on
    #: the others (NBR 6118, 14.6.6.3): ``a`` or ``b``.
    side: str = ""
    #: What it is multiplied by on columns and foundations (NBR 6120, 6.12).
    less: float = 1.0
    #: The user's own factors: the ultimate one, and the three ψ.
    gamma: float | None = None
    psi: tuple | None = None
    #: Of an earthquake: what it adds to the permanent loads or takes, up and
    #: down.
    upright: float = 0.0

    def psis(self) -> tuple:
        return self.psi or PSI.get(self.sort or self.nature, (1.0, 1.0, 1.0))


@dataclass(frozen=True)
class Combination:
    id: str
    #: ``normal``, ``special``, ``exceptional`` or one of :data:`SERVICE`.
    kind: str
    factors: dict = field(default_factory=dict)
    #: The action taken whole, "" when all are reduced.
    main: str = ""
    clause: str = ""

    def text(self, cases) -> str:
        """``1,4 × Own weight + 0,98 × Use``: those of one action and one
        factor said once."""
        names = {c.id: c for c in cases}
        said: dict = {}
        for case, k in self.factors.items():
            c = names[case]
            name, sides = said.setdefault((c.action or c.id, round(k, 4)),
                                          (c.name, set()))
            sides.add(c.side)
        # The two halves of the panels: every other one, like a chess board.
        half = {"a": f" ({tr('on every other panel')})",
                "b": f" ({tr('on the panels between')})"}
        return " + ".join(
            f"{localized(f'{k:.4g}')} × {name}"
            f"{half.get(next(iter(sides)), '') if len(sides) == 1 else ''}"
            for (_a, k), (name, sides) in said.items())


#: The states a combination of the user's own may be of.
STATES = {"ultimate": "Ultimate", "quasi": "Service, almost permanent",
          "frequent": "Service, frequent", "rare": "Service, rare"}


def groups(cases) -> dict:
    """What a combination of the user's own gives a factor to: ``{key: (name,
    the cases of it)}``, the loads of one action together and the wind from
    each side by itself."""
    out: dict = {}
    for c in cases:
        if c.nature in ("tilt", "set"):
            continue
        key = c.id if c.way or not c.action else c.action
        out.setdefault(key, (c.name, []))[1].append(c.id)
    return out


def _gammas(code: str, own: dict | None) -> dict:
    """The factors of a code by kind, with those the user has in their
    place."""
    said = ((own or {}).get("gamma") or {}).get(code) or {}
    return {kind: tuple(k if u is None else u for k, u in zip(
        row, said.get(kind) or (None,) * 4))
        for kind, row in GAMMA[code].items()}


def psis_of(c: Case, own: dict | None) -> tuple:
    """Those of an action, the user's first."""
    said = ((own or {}).get("psi") or {}).get(c.sort or c.nature)
    return c.psi or (tuple(said) if said else c.psis())


def _mine(cases, state: str, own: dict | None) -> list[Combination]:
    """The user's own combinations of a state."""
    there, out = groups(cases), []
    for n, row in enumerate((own or {}).get("mine") or ()):
        if row["state"] != state:
            continue
        factors = {i: float(k) for key, k in row["factors"].items()
                   if k and key in there for i in there[key][1]}
        if factors:
            out.append(Combination(
                f"U{n + 1}", "normal" if state == "ultimate" else state,
                factors, "", row["name"]))
    return out


def _actions(cases) -> list[list[Case]]:
    """The variable loads by action, each as it was first met."""
    out: dict = {}
    for c in cases:
        if c.nature in ("use", "wind", "heat"):
            out.setdefault(c.action or c.id, []).append(c)
    return list(out.values())


def _ways(action) -> list[list[Case]]:
    """The arrangements of an action: each of its ways, and of those on some
    panels and not on others all, the one side and the other."""
    out = []
    for way in dict.fromkeys(c.way for c in action):
        of = [c for c in action if c.way == way]
        out.append(of)
        if any(c.side for c in of):
            out += [[c for c in of if c.side in ("", s)] for s in "ab"]
    return out


def _spread(actions, k: int) -> list[list[tuple[Case, bool]]]:
    """Every way of taking the actions together, that of number ``k`` as the
    main one; the others either come along or do not."""
    out = [[]]
    for n, action in enumerate(actions):
        ways = _ways(action) if n == k else [[], _ways(action)[0]] if not (
            action[0].way) else [[], *_ways(action)]
        out = [had + [(c, n == k) for c in way] for had in out
               for way in ways]
    return out


def _beside(cases, plumb: float, moved: float, still: bool) -> list[dict]:
    """What goes with a combination, each way: the building out of plumb one
    way or another when no wind blows (NBR 6118, 11.3.3.4.1), and what is
    imposed on it — supports that move, shrinkage — each of them or not."""
    ways: dict = {}
    for c in cases:
        if c.nature == "tilt" and still:
            ways.setdefault(c.way, {})[c.id] = plumb
    out = [{}, *ways.values()]
    for c in cases:                       # one may help where another harms
        if c.nature == "set" and moved:
            out += [{**o, c.id: moved} for o in out]
    return out


def ultimate(cases, code: str = "concrete", lighter: bool = False,
             own: dict | None = None) -> list[Combination]:
    """The combinations of the ultimate limit state. ``lighter``: also those
    with the permanent loads at 1.0, where their weight helps; the wind
    always has them. ``own``: what the user has of their own — ``gamma`` by
    code and kind, ``psi`` by sort, and ``mine``, combinations added to
    these (:func:`core.calc_loads.put_factors`)."""
    gammas = _gammas(code, own)
    dead = [c for c in cases if c.nature == "dead"]
    actions = _actions(cases)
    out: dict = {}

    winds = {c.id for c in cases if c.nature == "wind"}

    def put(kind, given, main="") -> None:
        for more in _beside(cases, max(gammas[kind][:2]), SET[kind],
                            not winds & set(given)):
            factors = {c: round(k, 6) for c, k in {**given, **more}.items()
                       if k}
            key = tuple(sorted(factors.items()))
            if factors and (kind, key) not in out:
                out[kind, key] = Combination(
                    f"{kind[0].upper()}{len(out) + 1}", kind, factors, main,
                    CLAUSES[code][kind])

    def gamma(c, kind) -> float:
        if c.gamma is not None and kind == "normal":
            return c.gamma
        return gammas[kind][{"dead": 0, "use": 1, "wind": 2,
                             "heat": 3}[c.nature]]

    def permanent(kind, light) -> dict:
        return {c.id: 1.0 if light else gamma(c, kind) for c in dead}
    # Alone too: a load of use may lighten what is far from it.
    put("normal", permanent("normal", False))
    if lighter:
        put("normal", permanent("normal", True))
    for k, action in enumerate(actions):
        for taken in _spread(actions, k):
            if not any(main for _c, main in taken):
                continue
            wind = any(c.nature == "wind" for c, _m in taken)
            for light in (False, True) if lighter or wind else (False,):
                put("normal", {**permanent("normal", light), **{
                    c.id: gamma(c, "normal") * (1.0 if main
                                                else psis_of(c, own)[0])
                    for c, main in taken}}, action[0].action or action[0].id)
    # A special or an exceptional load takes the place of the main one.
    for kind in ("special", "exceptional"):
        for c in cases:
            if c.nature != kind:
                continue
            whole = c.gamma if c.gamma is not None else (
                gammas[kind][1] if kind == "special" else 1.0)
            for taken in _spread(actions, -1):
                put(kind, {**permanent(kind, False), c.id: whole, **{
                    o.id: gamma(o, kind) * psis_of(o, own)[0]
                    for o, _m in taken}}, c.id)
    for c, light, along in _shaken(cases, own):
        k = gammas["exceptional"][0]
        k = 1.0 - c.upright if light else max(k, QUAKE) + c.upright
        factors = {**{d.id: k for d in dead}, c.id: 1.0, **{
            i: round(f * (gammas["exceptional"][3] if n == "heat" else 1.0),
                     6) for i, (n, f) in along.items()}}
        factors = {i: f for i, f in factors.items() if f}
        key = tuple(sorted(factors.items()))
        if ("exceptional", key) not in out:
            out["exceptional", key] = Combination(
                f"E{len(out) + 1}", "exceptional", factors, "quake",
                "NBR 15421:2023, 5.4")
    return [*out.values(), *_mine(cases, "ultimate", own)]


#: What the permanent loads are multiplied by at the least beside a quake,
#: where the loads of use are of up to 5 kN/m² (NBR 15421:2023, 5.4, a).
QUAKE = 1.2


def _shaken(cases, own):
    """Each quake, with the permanent loads as they are or more, and what of
    the loads of use and of the temperature goes along, by ψ2 (NBR 8681:2003,
    5.1.3.3); neither the wind nor what settles and shrinks (5.4)."""
    actions = [a for a in _actions(cases) if a[0].nature != "wind"]
    for c in cases:
        if c.nature != "quake":
            continue
        for light in (False, True):
            for taken in _spread(actions, -1):
                yield c, light, {o.id: (o.nature, c.psi[2] if c.psi
                                        and o.nature == "use"
                                        else psis_of(o, own)[2])
                                 for o, _m in taken}


#: Of a structure of steel in a fire: its permanent loads together (NBR
#: 14323:2013, Table 4), its loads of use, times ψ2, and the wind (6.3).
FIRE = (1.2, .7, .2)


def fire(cases, own: dict | None = None, leans: bool = False
         ) -> list[Combination]:
    """The combinations of a structure of steel in a fire (NBR 14323:2013,
    6.3): what it carries all the time and a part of its use, 0.21, 0.28 or
    0.42 of it. Those with the wind, in which ``main`` is ``wind``, are only
    of a bar that nothing else pushes (6.3.2). What the heat itself pushes is
    left out (8.2.2). ``leans``: out of plumb too, of one that moves."""
    dead = [c for c in cases if c.nature == "dead"]
    uses = [a for a in _actions(cases) if a[0].nature == "use"]
    winds = [c for c in cases if c.nature == "wind"]
    dead_, use_, wind_ = FIRE
    given = [({}, "")]
    for k in range(len(uses)):
        given += [({c.id: use_ * psis_of(c, own)[2] for c, _m in taken}, "")
                  for taken in _spread(uses, k)]
    for way in dict.fromkeys((c.action, c.way) for c in winds):
        given.append(({c.id: wind_ for c in winds if (c.action, c.way)
                       == way}, "wind"))
    out: dict = {}
    for what, main in given:
        for g in (dead_, 1.0):
            for more in _beside(cases, dead_, 0.0, leans and not main):
                factors = {i: round(f, 6) for i, f in {
                    **{c.id: g for c in dead}, **what, **more}.items() if f}
                key = tuple(sorted(factors.items()))
                if factors and key not in out:
                    out[key] = Combination(
                        f"F{len(out) + 1}", "fire", factors, main,
                        "NBR 14323:2013, 6.3." + ("2" if main else "1"))
    return list(out.values())


def service(cases, kind: str, own: dict | None = None) -> list[Combination]:
    """The combinations of service of a kind (NBR 6118, 11.8.3.2);
    ``shaken``: an earthquake with the loads as they are, for the ground."""
    if kind == "shaken":
        return [Combination(f"Q{n + 1}", kind, {
            i: f for i, f in {**{d.id: 1 + (-c.upright if light
                                            else c.upright)
                                 for d in cases if d.nature == "dead"},
                              c.id: 1.0, **{i: f for i, (o, f) in
                                            along.items() if o == "use"}
                              }.items() if f}, "quake", "NBR 15421:2023, 5.4")
            for n, (c, light, along) in enumerate(_shaken(cases, own))]
    dead = {c.id: 1.0 for c in cases if c.nature == "dead"}
    actions = _actions(cases)
    first, rest = {"quasi": (2, 2), "frequent": (1, 2), "rare": (None, 1)}[
        kind]
    out: dict = {}

    def put(given, main="") -> None:
        for more in _beside(cases, 0.0, 1.0, False):   # out of plumb: not here
            factors = {c: round(k, 6) for c, k in {**given, **more}.items()
                       if k}
            key = tuple(sorted(factors.items()))
            if factors and key not in out:
                out[key] = Combination(
                    f"{kind[0].upper()}{len(out) + 1}", kind, factors, main,
                    "NBR 6118, Table 11.4")
    if not actions:
        put(dead)
    for k, action in enumerate(actions):
        for taken in _spread(actions, k):
            if any(main for _c, main in taken):
                put({**dead, **{
                    c.id: (1.0 if first is None else psis_of(c, own)[first])
                    if main else psis_of(c, own)[rest] for c, main in taken}},
                    action[0].action or action[0].id)
    return [*out.values(), *_mine(cases, kind, own)]


def on_columns(combination: Combination, cases) -> Combination:
    """The same for a column or a foundation, the loads of use of many floors
    being less (NBR 6120, 6.12)."""
    less = {c.id: c.less for c in cases}
    return replace(combination, factors={
        c: round(k * less.get(c, 1.0), 6)
        for c, k in combination.factors.items()})

# SPDX-License-Identifier: GPL-3.0-or-later
"""The lightest profile that passes (NBR 8800, NBR 14762) for the bars of steel of one
size, tried one by one with the forces there are, out of the series each is
of. What sags and what moves under who walks go by its stiffness."""
from __future__ import annotations

import copy
from dataclasses import replace

from core import calc_steel, calc_walk
from core.calc_answer import UZ
from core.calc_checks import FAIL, PASS, UNVERIFIED
from core.steel_strength import Profile, Unfit, profile

#: A profile another size already takes is taken too when it weighs no more
#: than this over the lightest: fewer profiles to buy.
ALIKE = 1.10
#: What a bar cannot be left without.
STRENGTH = ("Pressed", "Bent", "Strength of the piece", "Composite column")


def series_of(link, name: str) -> tuple[str, dict]:
    """The series of a profile of the project and what it has, the lightest
    first: ``{designation: profile}``."""
    row = link.query("profile_get", profile=name)
    code = (row.get("catalog") or {}).get("series", "")
    if not code or row["material"] not in ("steel", "cold_formed"):
        return "", {}
    kept = getattr(link, "steel_series", None)
    if kept is None:
        kept = link.steel_series = {}
    if code not in kept:
        out = []
        for r in link.query("profile_catalog", series=code)["rows"]:
            try:
                out.append((r["designation"], profile({
                    "name": r["designation"], "material": row["material"],
                    "shape": row["shape"], "catalog": {"series": code},
                    "params": r["params"]})))
            except Unfit:
                continue
        kept[code] = dict(sorted(out, key=lambda r: r[1].a))
    return code, kept[code]


def checks(m) -> list:
    """What its section is asked for, ``(piece, check)``; not its joints,
    which their plates answer, nor the fire, which what protects it does."""
    bare = copy.copy(m)
    bare.joints, bare.fires = [], {}
    return calc_steel.verify(bare).rows


def used(rows, pieces, walk: bool = True) -> tuple[float, str, bool]:
    """The most of those pieces, what rules and whether something fails: a
    floor that goes with the step does, and a strength not worked out. ``walk``: with who walks on it."""
    most, rules, fails = 0.0, "", False
    for n, c in rows:
        if n not in pieces or not walk and c.name == calc_walk.NAME:
            continue
        # What the code has no rule for is no lighter bar that passes.
        slow = c.result == UNVERIFIED and (
            c.name in STRENGTH or c.name == calc_walk.NAME
            and c.value is not None)
        much = max(c.used or 0.0, 1.01) if c.result == FAIL or slow else (
            c.used or 0.0) if c.result == PASS else 0.0
        if much > most:
            most, rules = much, c.title()
        fails = fails or c.result == FAIL or slow
    return most, rules, fails


def _with(m, pieces, new: Profile):
    """The bar with that profile in those pieces, the forces as they are."""
    out = copy.copy(m)
    out.joints = []
    out.parts = [replace(p, profile=new) if p.piece in pieces else p
                 for p in m.parts]
    was = next(p.profile for p in m.parts if p.piece in pieces)
    if was is not None and m.kind != "column":
        out.of = copy.copy(m.of)
        v = m.of.v.copy()
        v[:, :, UZ] *= was.ix / new.ix
        out.of.v = v
    out.bays = [b.with_({n: new for n in pieces}) for b in m.bays]
    return out


def _borne(members, pieces) -> list:
    """The spans of floor those pieces answer for, theirs or on them."""
    return [b for m in members for b in m.bays
            if b.floors and {b.piece, *b.under} & set(pieces)]


def steadies(link, name: str, pieces, members) -> bool:
    """Whether some profile of the series keeps the floor from moving too
    much: where none does it is the slab, or the other beams, that would."""
    bays = _borne(members, pieces)
    return not bays or any(all(calc_walk.good(b.with_(dict.fromkeys(
        pieces, p))) for b in bays) for p in series_of(link, name)[1].values()
        if p.shape == "i")


def lightest(link, name: str, pieces, members, leave=frozenset(),
             wanted=(), over: float = 0.0, walk: bool = True) -> str | None:
    """The lightest of the series of ``name`` with which the ``pieces`` pass;
    one of ``wanted`` when it is hardly heavier. ``leave``: those known not
    to; ``over``: only what weighs more, kg/m; ``walk``: with who walks on
    it."""
    _code, rows = series_of(link, name)
    mine = [m for m in members if set(m.pieces) & set(pieces)]
    bays = _borne(members, pieces) if walk else []
    mine.sort(key=lambda m: -used(checks(m), pieces, False)[0])

    def passes(new: Profile) -> bool:
        swap = {n: new for n in pieces}
        return all(calc_walk.good(b.with_(swap)) for b in bays) and all(
            not used(checks(_with(m, set(pieces), new)), pieces, False)[2]
            for m in mine)
    first = None
    for key, p in rows.items():
        if key in leave or p.mass <= over + 1e-9:
            continue
        if first is not None:
            if p.mass > ALIKE * rows[first].mass:
                break
            if key in wanted and passes(p):
                return key
        elif passes(p):
            if key in wanted:
                return key
            first = key
    return first



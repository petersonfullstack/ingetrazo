# SPDX-License-Identifier: GPL-3.0-or-later
"""Sections that are neither short nor more than is needed: every kind of beam,
column, slab and pad is tried a step smaller, or larger where it does not
pass, on a copy of the document that is calculated and designed anew each
time, till nothing changes. What it finds is proposed with what it saves;
nothing is touched in the document. Pieces of one type and storey change
together, so that there is not a size for each.

How much of a section is used is what its concrete is asked for — struts,
neutral axis, sag, punching, the ground —, as the bars are chosen to fit.
Below the goal of the user a smaller one is tried; what keeps it from going
further is told.

A bar of steel gets the lightest profile of its series that passes, found with
the forces there are (:mod:`core.calc_lightest`) and calculated again."""
from __future__ import annotations

import queue
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from core import (calc_design, calc_drawings, calc_fire, calc_footings, calc_lifts,
                  calc_lightest, calc_model, calc_run, calc_slab_bars, nbr6118, presize)
from core import concrete_strength as cs
from core.calc_checks import FAIL, PASS, UNVERIFIED
from core.i18n import tr

#: The goal the program suggests: the code gives none.
GOAL = .75
#: How much of a column is used that no method for the fire reaches: smaller,
#: none would either.
UNSURE = 1.0
#: How many times at the most the whole is calculated.
ROUNDS = 14
STEP = .05
#: The least heights and sides it goes down to, m: of a beam, of a column
#: (13.2.3, with no γn) and of a pad (NBR 6122, 7.7.1).
LEAST = {"beam": .25, "column": .19, "footing": .60, "slab": .08}
#: The least section of a column (13.2.3), m², and the most of it in bars out of the
#: laps, half of the 8 % there may be with them (17.3.5.3.2).
LEAST_AREA, FULL = .036, .04
#: The checks the bars answer, by their unit.
OF_BARS = ("cm²", "cm²/m", "cm")


@dataclass
class Case:
    """Pieces that have one size: of a type, on a storey."""

    kind: str
    name: str
    pieces: tuple
    now: tuple
    size: tuple
    round: bool = False
    #: How much of it is used at first and in the end, and by which check.
    first: float | None = None
    used: float | None = None
    rules: str = ""
    #: A size known to be too small, and why.
    floor: tuple | None = None
    stops: str = ""
    #: The size it had before the last step.
    was: tuple | None = None
    #: m³ of concrete and m² of formwork for each size: by height or side.
    long: float = 0.0
    #: Of steel, whose size is what a metre weighs: the profiles of its series
    #: by that, and those known not to do.
    table: dict = field(default_factory=dict)
    tried: set = field(default_factory=set)
    #: Of a footing of plain concrete, the sides of its column: it is as steep
    #: as it has to be.
    column: tuple = ()
    #: Whether a profile of it can keep the floor steady under who walks.
    walk: bool = True

    @property
    def key(self) -> tuple:
        return self.kind, self.pieces

    def called(self, size: tuple) -> str:
        """The profile of a size."""
        return next((n for n, z in self.table.items() if z == size), "")

    def concrete(self, size: tuple) -> float:
        if self.kind == "steel":
            return 0.0
        if self.kind in ("beam", "column"):
            if self.round:
                return 3.14159 * size[0] ** 2 / 4 * self.long
            return size[0] * size[1] * self.long
        if self.kind == "slab":
            return size[0] * self.long
        return size[0] * size[1] * size[2] * self.long

    def formwork(self, size: tuple) -> float:
        if self.kind == "steel":
            return 0.0
        if self.kind == "beam":
            return (size[0] + 2 * size[1]) * self.long
        if self.kind == "column":
            return (3.14159 * size[0] if self.round else 2 * sum(size)) \
                * self.long
        if self.kind == "footing":
            return 2 * (size[0] + size[1]) * size[2] * self.long
        return self.long


@dataclass
class Outcome:
    """What the search comes to."""

    cases: list
    #: ``{"concrete": m³, "lean": m³, "formwork": m², "steel": kg,
    #: "profile": kg}`` before and after.
    before: dict
    after: dict
    rounds: int
    #: The names of what still does not pass.
    short: list = field(default_factory=list)
    #: Whether it stopped with sizes still to try.
    cut: bool = False

    @property
    def sizes(self) -> list:
        """What :func:`core.presize.apply` takes."""
        return [presize.Size(c.kind, c.name, c.pieces, c.now, c.size, c.stops,
                             c.round, (c.called(c.now), c.called(c.size)))
                for c in self.cases
                if c.size != c.now]


def money(of: dict, prices: dict, waste: float) -> float | None:
    """What some amounts cost, with the steel lost in cutting; None while a
    price is missing."""
    asked = [k for k in ("steel", "concrete", "formwork", "profile")
             if k != "profile" or of.get(k)]
    if not all(prices.get(k) for k in asked):
        return None
    return sum(of[k] * prices[k] for k in asked) + of["lean"] * prices[
        "concrete"] + of["steel"] * waste * prices["steel"]


def copied(scene):
    """Another document like this one, and its history."""
    from core.history import History
    from core.scene import Scene
    from formats.igz import load_into, save_scene
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "adjust.igz"
        save_scene(scene, path)
        twin = Scene()
        load_into(twin, path)
    twin.bim.ready()
    return twin, History(twin)


# ---- the sizes there are --------------------------------------------------------------------------

def cases_of(whole, s, locked=frozenset()) -> list[Case]:
    """The sections of the structure, those of one type and storey together;
    not those with a locked piece."""
    link = whole.link
    rows = link.project["elements"]
    out: dict = {}

    def put(kind, key, name, pieces, size, long, round_=False,
            table=None) -> None:
        if any(n in locked for n in pieces):
            return
        c = out.get((kind, *key))
        if c is None:
            out[kind, *key] = Case(kind, name, tuple(pieces), size, size,
                                   round_, long=long, table=table or {})
        else:
            c.pieces = tuple(dict.fromkeys((*c.pieces, *pieces)))
            c.long += long
            if name not in c.name.split(", "):
                c.name += ", " + name
    names = s.names()
    beams = {b.id: b for b in s.read.beams}
    for line in s.lines:
        for n in line.pieces:
            b = beams.get(n)
            if b is None or b.section.steel or not b.section.fck:
                continue
            put("beam", (rows[str(n)]["type"], line.storey), line.name, (n,),
                tuple(round(v, 4) for v in b.section.size), sum(
                    x.length for x in s.bars.values() if x.piece == n))
    for col in s.read.columns:
        if col.section.steel or not col.section.fck:
            continue
        size = tuple(round(v, 4) for v in col.section.size)
        put("column", (rows[str(col.id)]["type"],), names.get(col.id, ""), (
            col.id,), size[:1] if col.round else size, col.z[1] - col.z[0],
            col.round)
    for p in s.panels:
        if p.slab.system is None:
            put("slab", (rows[str(p.piece)]["type"], p.storey), p.name, (
                p.piece,), (round(float(p.slab.thickness), 4),), p.area.area)
    for g in whole.groups:
        if g.kind != "steel":
            continue
        for part in g.of.parts:
            if part.profile is None or part.mixed is not None:
                continue
            kind = rows[str(part.piece)]["type"]
            table = {n: (round(p.mass, 3) + k * 1e-6,) for k, (n, p) in
                     enumerate(calc_lightest.series_of(
                         link, part.profile.name)[1].items())}
            size = table.get(part.profile.name)
            if size is not None:
                put("steel", (kind, g.storey), g.name, (part.piece,), size,
                    part.b - part.a, table=table)
    for g in whole.groups:
        b = g.of
        if g.kind != "footings" or b is None or getattr(
                b, "kind", "") != "footing" or len(b.posts) != 1 or \
                b.edge < b.h - 1e-6:
            continue
        shape = link.query("element_get", id=b.pieces[0])["params"]["shape"]
        if "Pad" not in shape:
            continue
        t = link.query("type_get", type=rows[str(b.pieces[0])]["type"])[
            "params"]
        put("footing", (rows[str(b.pieces[0])]["type"],), g.name, (
            b.posts[0].piece,), tuple(round(float(t[k]), 4) for k in (
                "width", "length", "thickness")), 1.0)
        mine = out.get(("footing", rows[str(b.pieces[0])]["type"]))
        if b.plain and mine is not None:
            mine.column = (min(b.posts[0].sides((1.0, 0.0))),) * 2
    return list(out.values())


# ---- how much of them is used ---------------------------------------------------------------------

def usage(whole, plan) -> dict:
    """``{piece: (used, the check that rules, whether something fails)}`` of
    the bars just worked out, and of those of the locked pieces against the
    forces there are now; bars left out of what is used."""
    out: dict = {}

    def put(n, used, rules, fails) -> None:
        old = out.get(n, (0.0, "", False))
        out[n] = (max(used, old[0]), rules if used > old[0] else old[1],
                  old[2] or fails)

    def burnt(g, bars, names=None) -> None:
        for n, rows in calc_fire.group(whole, g, bars).items():
            for c in rows:
                _count(put, names[n] if names else n, c)
                if g.kind == "columns" and c.result == UNVERIFIED:
                    put(names[n] if names else n, UNSURE, c.title(), False)
    for n, got in of_steel(whole).items():
        put(n, *got)
    left = {g.key: why for g, why in plan.left}
    for g in whole.groups:
        if g.key in left and g.of is not None:
            for n in _whose(g):
                put(n, 2.0, str(left[g.key]), True)
    for g, d in plan.beams:
        for n in g.pieces:
            put(n, _bent(g.of), tr("the concrete pressed as it bends"), False)
    for g in plan.kept:                   # locked: with the bars they have
        found = calc_design.verify(whole, g)
        for n, checks in found.checks.items():
            for c in checks:
                _count(put, -n if g.kind == "footings" else n, c)
    for g, d in (*plan.beams, *plan.footings, *plan.others):
        v = d.verdict
        if v is None or not hasattr(v, "checks"):
            continue
        for n in _whose(g):
            for c in v.checks:
                _count(put, n, c)
        if g.kind != "footings":
            burnt(g, v.rods if g.kind == "beams" else d.rods)
    for g, rows in plan.columns:
        burnt(g, {k.piece: (calc_lifts.stands(k, a), a.steel)
                  for k, a in rows})
        for lift, arm in rows:
            part = arm.area / (lift.area * FULL)
            put(lift.piece, part, tr("steel in the section"), False)
            slender = max((b.slender for b in lift.buckling), default=0.0)
            put(lift.piece, slender / 90, tr("slenderness"), slender > 90)
    for g, d in plan.slabs:
        if d.verdict is None:
            continue
        for f in g.of.fields:
            for c in d.verdict.rows[f.name]:
                _count(put, f.piece, c)
        burnt(g, calc_slab_bars.mats(g.of, d.sheets, d.drawn),
              {f.name: f.piece for f in g.of.fields})
    return out


def of_steel(whole) -> dict:
    """What :func:`usage` says of the pieces of steel."""
    out: dict = {}
    for g in whole.groups:
        if g.kind == "steel":
            rows = calc_lightest.checks(g.of)
            out.update({n: calc_lightest.used(rows, {n}) for n in g.pieces})
    return out


def _bent(run) -> float:
    """How deep the concrete of a line of beams is pressed where it bends the
    most, of the deepest it may be (14.6.4.3)."""
    worst = 0.0
    for sign, flange in ((1, run.above), (-1, run.under)):
        m = np.maximum(sign * run.m, 0.0).max(0)
        _a, _p, x = cs.flexure(run.concrete, nbr6118.fyd("CA-50"), m,
                               run.width, .9 * run.height, flange=flange)
        worst = max(worst, float(np.max(x, initial=0.0)) / cs.DEEPEST)
    return worst


def spare(found, goal: float = GOAL) -> set:
    """The pieces of a group that pass with more section than they need: what
    their concrete is asked for is under the goal, and a smaller one may be."""
    if found.group.kind == "steel":
        rows = calc_lightest.checks(found.group.of)
        return {n for n in found.group.pieces if 0 < (
            u := calc_lightest.used(rows, {n}))[0] < goal and not u[2]}
    if not _reducible(found.group):
        return set()
    used: dict = {}

    def put(n, much, _rules, fails) -> None:
        used[n] = max(used.get(n, 0.0), 9.0 if fails else much)
    if found.lifts:
        for lift, got, _rows in found.lifts:
            if got is None:
                return set()
            put(lift.piece, float(got[0][:, 2].sum()) / (
                lift.area * FULL), "", False)
            put(lift.piece, max((b.slender for b in lift.buckling),
                                default=0.0) / 90, "", False)
    for n, rows in found.checks.items():
        if found.group.kind == "beams":
            put(n, _bent(found.group.of), "", False)
        for c in rows:
            if not found.lifts or c.result == FAIL:
                _count(put, n, c)
    return {n for n, much in used.items() if 0 < much < goal}


def _reducible(g) -> bool:
    """Whether any size of a group is over the least of the code."""
    if g.kind == "beams":
        rows = [(s.member.width, s.member.height) for s in g.of.stretches]
    elif g.kind == "columns":
        rows = [(k.size[:1] if k.member.round else k.size) for k in g.of]
    else:
        rows = [(f.h,) for f in g.of.fields if f.system is None]
    kind = {"beams": "beam", "columns": "column", "slabs": "slab"}[g.kind]
    return any(_smaller(Case(kind, "", (), size, tuple(map(float, size)),
                             kind == "column" and len(size) == 1, used=.5),
                        GOAL) is not None for size in rows)


#: What is near its limit however large the piece is: the cover against the
#: fire, and the height of a footing of plain concrete, made no more than the
#: least for its sides.
LEAST_FORM = (calc_fire.AXIS, "Slope from the column to the edge, degrees",
              "Mean height of a footing with no bars")


def _count(put, n: int, c) -> None:
    if c.result == FAIL:                  # whether it says by how much or not
        put(n, max(c.used or 0.0, 1.01), c.title(), True)
    elif c.used is not None and c.result == PASS and c.unit not in OF_BARS \
            and c.name not in LEAST_FORM:
        put(n, c.used, c.title(), False)


def _whose(g) -> list:
    """The pieces whose size answers for a group: of a pad, its column."""
    if g.kind == "footings":
        return [-p.piece for p in getattr(g.of, "posts", ())]
    return list(g.pieces)


def _keys(c: Case) -> list:
    """What :func:`usage` calls the pieces of a case by: a pad, by its
    column."""
    return [-n if c.kind == "footing" else n for n in c.pieces]


def _read(cases, used: dict) -> None:
    """How much each case is used. One that no method reaches stays; one that
    got there as it was made smaller does not pass."""
    for c in cases:
        mine = [used[n] for n in _keys(c) if n in used]
        if not mine:
            c.used, c.rules = None, ""
            continue
        most = max(mine, key=lambda u: (u[2], u[0]))
        c.used = max(most[0], 1.01) if most[2] else most[0]
        if most[0] == UNSURE and sum(c.size) < sum(c.now) - 1e-6:
            c.used = 1.01
        c.rules = most[1]


# ---- a step ---------------------------------------------------------------------------------------------

def stepped(c: Case, goal: float) -> tuple | None:
    """The next size to try, or None when it stays."""
    if c.used is None:
        return None
    if c.used > 1.0 + 1e-6:
        return _larger(c)
    if c.used >= goal or c.stops:
        return None
    new = _smaller(c, goal)
    if new is None:
        c.stops = c.stops or tr("the least size of the code")
        return None
    if c.floor is not None and all(a <= b + 1e-6 for a, b in zip(
            new, c.floor)):
        return None
    return new


def _smaller(c: Case, goal: float) -> tuple | None:
    many = 1 + (c.used < goal / 1.6) + (c.used < goal / 3)
    if c.kind == "beam":
        w, h = c.size
        new = round(max(h - many * STEP, LEAST["beam"], w), 4)
        return (w, new) if new < h - 1e-6 else None
    if c.kind == "slab":
        new = round(max(c.size[0] - many * .01, LEAST["slab"]), 4)
        return (new,) if new < c.size[0] - 1e-6 else None
    if c.kind == "column":
        if c.round:
            new = round(c.size[0] - STEP, 4)
            return (new,) if 3.1416 * new ** 2 / 4 >= LEAST_AREA else None
        k = int(np.argmax(c.size))
        size = list(c.size)
        many = min(many, 2)
        size[k] = round(max(size[k] - many * STEP, LEAST["column"]), 4)
        while size[0] * size[1] < LEAST_AREA - 1e-9:
            size[k] = round(size[k] + STEP, 4)
        return tuple(size) if size[k] < c.size[k] - 1e-6 else None
    w, length, h = c.size
    factor = max((c.used / goal) ** .5, .6)
    new = tuple(round(max(presize.up(v * factor), LEAST["footing"]), 4)
                for v in (w, length))
    if new[0] > w - 1e-6 and new[1] > length - 1e-6:
        return None
    # Lower as it is smaller, and stiff: a third of what it goes past a
    # column of 20 cm.
    tall = max(h * max(new) / max(w, length), (max(new) - .20) / 3, .30)
    if c.column:
        tall = _steep(new, c.column)
    return (*new, round(min(presize.up(tall), h), 4))


def _steep(size, column) -> float:
    """How high a footing of plain concrete is for its sides (NBR 6122,
    7.8.2)."""
    return max(max(v - s for v, s in zip(size, column)) * 3 ** .5 / 2, .25)


def _larger(c: Case) -> tuple:
    # Against the fire it is the narrow side that counts.
    burns = c.rules in {tr(n) for n in calc_fire.NAMES}
    if c.kind == "beam" and burns:
        return round(c.size[0] + STEP, 4), c.size[1]
    if c.kind == "beam":
        return c.size[0], round(c.size[1] + STEP, 4)
    if c.kind == "slab":
        return (round(c.size[0] + .01, 4),)
    if c.kind == "column":
        if c.round:
            return (round(c.size[0] + STEP, 4),)
        slender = burns or c.rules == tr("slenderness")
        k = int(np.argmax(c.size)) if max(c.size) < 3 * min(
            c.size) and not slender else int(np.argmin(c.size))
        return tuple(round(v + STEP * (i == k), 4) for i, v in enumerate(
            c.size))
    w, length, h = c.size
    if c.column and c.rules in {tr(n) for n in calc_footings.BY_HEIGHT}:
        # What it lacks is height, not ground.
        return w, length, round(max(presize.up(h * min(
            c.used, 1.5)), presize.up(_steep((w, length), c.column)),
            h + STEP), 4)
    factor = min(max(c.used ** .5, 1.02), 1.5)
    if c.column:
        new = tuple(round(presize.up(v * factor), 4) for v in (w, length))
        return *new, round(max(presize.up(_steep(new, c.column)), h), 4)
    return (*(round(presize.up(v * factor), 4) for v in (w, length)), round(
        presize.up(h + max(w, length) * (factor - 1) / 3), 4))


# ---- all of it -------------------------------------------------------------------------------------------------

class Adjusting(threading.Thread):
    """The search, beside the program: ``events`` has ``("round", n,
    changes)`` for each calculation and at last ``("done", outcome)``,
    ``("stopped",)`` or ``("wrong", words)``. ``twin`` is the copy it works
    on, made by who calls it, on the thread of the window."""

    def __init__(self, twin, history, goal: float = GOAL,
                 kinds=("beam", "column", "slab", "footing", "steel")) -> None:
        super().__init__(daemon=True)
        self.twin, self.history = twin, history
        self.goal, self.kinds = goal, kinds
        self.events: queue.Queue = queue.Queue()
        self._off = threading.Event()

    def stop(self) -> None:
        self._off.set()

    def run(self) -> None:
        try:
            got = self.work()
            self.events.put(("stopped",) if got is None else ("done", got))
        except Exception as why:          # noqa: BLE001 — told to the user
            import logging
            logging.getLogger(__name__).exception("the adjustment stopped")
            self.events.put(("wrong", str(why) or type(why).__name__))
        finally:
            from core.bim_link import close
            close(self.twin)

    def _solved(self, bars: bool = True):
        """The twin calculated and, with ``bars``, designed as it is now."""
        from core.calc_store import SetResultsCommand
        s = calc_model.now(self.twin)
        if s is None or not s.ready:
            raise RuntimeError(next((p.text for p in s.problems if p.weight
                                     == calc_model.STOPS), "") if s else "")
        run = calc_run.Run(s)
        run.run()
        last = None
        while not run.events.empty():
            last = run.events.get()
        if last is None or last[0] != "done":
            raise RuntimeError(last[1] if last and len(last) > 1 else "")
        self.history.execute(SetResultsCommand(last[1]))
        whole = calc_design.read(self.twin)
        whole.link = self.twin.bim
        if not bars:
            return s, whole, None
        # Those made by hand are worked out too: it is the size that is
        # asked. The locked ones stay with the bars they have.
        plan = calc_design.Arming(whole, whole.groups, True).work()
        return s, whole, plan

    def work(self) -> Outcome | None:
        cases: list[Case] = []
        before = after = None
        good = None
        already: set = set()              # what did not pass at first
        moved: list = []                  # what was made smaller just now
        cut = False
        self._picks: dict = {}
        for turn in range(ROUNDS):
            if self._off.is_set():
                return None
            s, whole, plan = self._solved()
            if not cases:
                cases = [c for c in cases_of(whole, s, whole.locked)
                         if c.kind in self.kinds]
            used = usage(whole, plan)
            _read(cases, used)
            mine = {n for c in cases for n in _keys(c)}
            others = {n for n, u in used.items() if u[2] and n not in mine}
            if turn == 0:
                already = others
            others -= already
            totals = self._totals(cases, plan) | {
                "lean": calc_drawings.lean(whole)}
            self._pick(whole, cases)      # before what each is is told
            if before is None:
                before = totals
                for c in cases:
                    c.first = c.used
            after = totals
            fails = [c for c in cases if (c.used or 0) > 1.0 + 1e-6]
            if others and moved:
                # What is not to be changed does not pass with this step: it
                # goes back, and none of them is tried that small again.
                names = self._names(whole, others)
                for c, old in moved:
                    c.tried.add(c.called(c.size))
                    c.floor, c.stops = c.size, tr(
                        "smaller, {names} would not pass", names=names)
                steps = [(c, old) for c, old in moved]
                moved = []
                self.events.put(("round", turn + 1, [
                    (c.name, c.size, new) for c, new in steps]))
                if turn == ROUNDS - 1:
                    break
                self._resize(steps)
                continue
            if not fails and not others:
                good = [(c.size, c.used, c.rules) for c in cases], totals
            steps = [(c, new) for c in cases if (
                new := self._next(c)) is not None]
            self.events.put(("round", turn + 1, [
                (c.name, c.size, new) for c, new in steps]))
            if not steps or turn == ROUNDS - 1:
                cut = bool(steps)
                break
            steel = [r for r in steps if r[0].kind == "steel"]
            moved = [(c, c.size) for c, new in steel or steps]
            if not steel:
                self._resize(steps)
            elif not self._profiles(cases, steel, turn):
                return None
            moved = [(c, old) for c, old in moved if sum(c.size) < sum(
                old) - 1e-6]
        short = [c.name for c in cases if (c.used or 0) > 1.0 + 1e-6]
        if others:
            short.append(self._names(whole, others))
        if short and good is not None:    # as it was when all of it passed
            for c, (size, used, rules) in zip(cases, good[0]):
                c.size, c.used, c.rules = size, used, rules
                if c.used is not None and c.used < self.goal:
                    c.stops = c.stops or tr(
                        "smaller, {names} would not pass", names=", ".join(
                            short))
            after, short = good[1], []
        for c in cases:
            if not c.walk:
                c.stops = tr("no profile keeps the floor steady under who "
                             "walks: a heavier slab would")
        return Outcome(cases, before, after, turn + 1, short, cut)

    def _profiles(self, cases, steps, turn: int) -> bool:
        """The steel by itself till it settles: the bars of the concrete, that
        take long, wait. False when it was stopped."""
        mine = [c for c in cases if c.kind == "steel"]
        for _k in range(ROUNDS):
            self._resize(steps)
            if self._off.is_set():
                return False
            _s, whole, _plan = self._solved(False)
            _read(mine, of_steel(whole))
            self._pick(whole, mine)
            steps = [(c, new) for c in mine if (
                new := self._next(c)) is not None]
            if not steps:
                break
            self.events.put(("round", turn + 1, [
                (c.name, c.size, new) for c, new in steps]))
        return True

    def _resize(self, steps) -> None:
        sizes = [presize.Size(c.kind, c.name, c.pieces, c.size, new, "",
                              c.round, (c.called(c.size), c.called(new)))
                 for c, new in steps]
        if not self.history.execute(presize.apply(sizes)):
            raise RuntimeError(self.history.last_rejected
                               or self.history.last_error)
        for c, new in steps:
            c.was, c.size = c.size, new

    def _pick(self, whole, cases) -> None:
        """The profile each of steel goes to: a lighter one while it passes, a
        heavier one when it does not; once it did not, no lighter."""
        self._picks = {}
        steel = [c for c in cases if c.kind == "steel"
                 and c.used is not None]
        members = [g.of for g in whole.groups if g.kind == "steel"]
        taken = {c.called(c.size) for c in steel}
        for c in sorted(steel, key=lambda c: -c.size[0]):
            c.walk = calc_lightest.steadies(whole.link, c.called(c.size),
                                            c.pieces, members)
            if not c.walk:
                rows = [r for m in members if set(m.pieces) & set(c.pieces)
                        for r in calc_lightest.checks(m)]
                c.used, c.rules, _f = calc_lightest.used(
                    rows, set(c.pieces), False)
            fails = c.used > 1.0 + 1e-6
            if fails:
                c.tried.add(c.called(c.size))
            elif c.stops:
                continue
            new = calc_lightest.lightest(
                whole.link, c.called(c.size), set(c.pieces), members,
                c.tried, taken, c.size[0] if fails else 0.0, c.walk)
            if new is None or not fails and c.table[new] >= c.size:
                self._why(c, whole.link, members)
                continue
            self._picks[c.key] = c.table[new]
            taken.add(new)

    @staticmethod
    def _why(c: Case, link, members) -> None:
        """What keeps a profile from being lighter, when it is the floor."""
        if c.walk and not c.stops and (c.used or 0) < GOAL:
            less = calc_lightest.lightest(link, c.called(c.size), set(
                c.pieces), members, c.tried, walk=False)
            if less is not None and c.table[less] < c.size:
                c.rules = tr("how the floor moves under who walks")

    @staticmethod
    def _names(whole, pieces) -> str:
        found = {abs(n) for n in pieces}
        return ", ".join(dict.fromkeys(g.name for g in whole.groups
                                       if found & set(g.pieces)))

    def _next(self, c: Case) -> tuple | None:
        """The step of a kind: one that no longer passes goes back, and is not
        tried that small again."""
        new = stepped(c, self.goal) if c.kind != "steel" \
            else self._picks.get(c.key)
        if new is not None and (c.used or 0) > 1.0 + 1e-6 and sum(
                c.size) < sum(c.now) - 1e-6:
            c.floor = c.size
            c.stops = c.rules
            if c.kind != "steel" and c.was and sum(c.was) > sum(c.size):
                new = c.was               # where it passed
        return new

    @staticmethod
    def _totals(cases, plan) -> dict:
        return {"concrete": sum(c.concrete(c.size) for c in cases),
                "formwork": sum(c.formwork(c.size) for c in cases),
                "steel": float(plan.kg),
                "profile": sum(c.size[0] * c.long for c in cases
                               if c.kind == "steel")}

# SPDX-License-Identifier: GPL-3.0-or-later
"""The beams and the columns of the building held against the forces of the
analysis, and given their bars.

:func:`read` takes all it needs of the document at once; what follows —
verifying what is drawn, or working out new bars — is of numbers alone, and
:class:`Arming` does it beside the program. :func:`put` is the step that places
the bars. A line of beams or a stack of columns whose bars were changed by hand
since, or that the user locked, is verified and never made again unasked."""
from __future__ import annotations

import hashlib
import json
import queue
import threading
from dataclasses import dataclass, field

from core import (bim_members, calc_beam_bars, calc_beams, calc_criteria,
                  calc_lifts, calc_run, calc_store, rebar_code)
from core.bim_bars import bar_sets
from core.bim_link import BimCommand
from core.calc_beams import Unfit
from core.calc_checks import FAIL, FORCE, PASS, UNVERIFIED, Check, Report
from core.i18n import tr
from core.rebar_check import known_steel

#: What a line may cost over its own bars to have those of another like it.
ALIKE = 1.10
#: How the bars of a piece came to be: worked out here, changed since or drawn
#: by hand, or none yet.
CALCULATED, BY_HAND, BARE = "calculated", "hand", "bare"


@dataclass
class Group:
    """A line of beams or a stack of columns."""

    kind: str
    name: str
    storey: str
    pieces: tuple
    #: The :class:`core.calc_beams.Run`, or the lifts from the foot up.
    of: object
    #: Why it is not designed here.
    why: str = ""

    @property
    def key(self) -> tuple:
        return self.kind, self.name, self.storey


@dataclass
class Whole:
    """The structure as the design reads it."""

    groups: list
    sets: dict
    criteria: object
    prices: dict
    #: The pieces the user locked.
    locked: frozenset
    #: How the bars of each piece came to be.
    made: dict
    members: object
    #: What it was read from: another one asks for another reading.
    now: tuple
    storeys: dict
    #: The name of the bars of each piece (:func:`sign`), and what was found
    #: of each group with the bars it had.
    marks: dict = field(default_factory=dict)
    found: dict = field(default_factory=dict)
    _looking: object = field(default=None, repr=False)

    def held(self, g: Group) -> bool:
        """Whether its bars stay as they are."""
        return any(n in self.locked or self.made.get(n) == BY_HAND
                   for n in g.pieces)

    def known(self, g: Group) -> Found | None:
        """What the bars it has are worth, when it was already worked
        out."""
        sig = tuple(self.marks.get(n, "") for n in g.pieces)
        kept = self.found.get(g.key)
        return kept[1] if kept is not None and kept[0] == sig else None

    def look(self, g: Group) -> Found:
        """What the bars it has are worth, worked out once for them."""
        found = self.known(g)
        if found is None:
            found = verify(self, g)
            self.found[g.key] = (tuple(self.marks.get(n, "") for n
                                       in g.pieces), found)
        return found

    def looking(self) -> Looking | None:
        """Who works out what is not known yet, beside the program; None when
        all of it is."""
        if all(self.known(g) is not None for g in self.groups):
            return None
        if self._looking is None or not self._looking.is_alive():
            self._looking = Looking(self)
            self._looking.start()
        return self._looking

    def checks(self, wait: bool = True) -> dict:
        """The checks of every piece of theirs; without ``wait``, of those
        known."""
        out: dict = {}
        for g in self.groups:
            found = self.look(g) if wait else self.known(g)
            for n, rows in (found.checks if found else {}).items():
                out.setdefault(n, []).extend(rows)
        return out

    def of_piece(self, n: int) -> Group | None:
        return next((g for g in self.groups if n in g.pieces), None)


class Looking(threading.Thread):
    """The bars of every group held against the forces."""

    def __init__(self, whole: Whole) -> None:
        super().__init__(daemon=True)
        self.whole = whole

    def run(self) -> None:
        for g in self.whole.groups:
            self.whole.look(g)


def sign(sets) -> str:
    """A name for the bars of a piece: another one when any of them
    changes."""
    rows = sorted(json.dumps([
        round(s.diameter, 5), s.grade, len(s.bars), s.set], sort_keys=True)
        for s in sets)
    return hashlib.sha1("".join(rows).encode()).hexdigest()[:12]


def signs(link, hosts) -> dict:
    out: dict = {}
    for s in bar_sets(link, hosts) if hosts else ():
        out.setdefault(int(s.host), []).append(s)
    return {str(n): sign(rows) for n, rows in out.items()}


def _groups(s, answer, members, criteria, scene) -> list[Group]:
    """The lines of beams and the stacks of columns, with their forces."""
    groups = []
    for line in s.lines:
        if line.storey == "bars" and s.bars[line.bars[0]].section.steel:
            continue                      # trusses and frames of steel
        g = Group("beams", line.name, line.storey, tuple(line.pieces), None)
        try:
            g.of = calc_beams.run_of(s, answer, line, members, criteria)
        except Unfit as why:
            g.why = str(why)
        groups.append(g)
    lifts, left = calc_lifts.lifts(s, answer, members, criteria, scene)
    by: dict = {}
    for k in lifts:
        by.setdefault(k.name, []).append(k)
    for stack in s.stacks:
        rows = by.get(stack.name, [])
        why = next((left[n] for n in stack.pieces if n in left), "")
        groups.append(Group("columns", stack.name, rows[0].storey if rows
                            else "", tuple(stack.pieces), rows or None,
                            why if not rows else ""))
    return groups


def read(scene) -> Whole | None:
    """The beams and the columns with their forces and their bars; None when
    there are no results, or they are not of the structure as it is. What
    hangs on the results alone is read once."""
    criteria = calc_criteria.of(scene)
    link = scene.bim
    if criteria is None or link is None or scene.calc_results is None:
        return None
    s, answer, late = calc_run.answer_of(scene)
    if answer is None or late:
        return None
    data = scene.plugin_data[calc_store.KEY]
    of = (scene.calc_results.mark, calc_run.factors(s), json.dumps(
        [data.get("criteria"), data.get("restraints")], sort_keys=True))
    now = (link.project["revision"], link.phase, of, json.dumps(
        [data.get(k) for k in ("armed", "locks", "prices")],
        sort_keys=True))
    kept = getattr(link, "design", None)
    if kept is not None and kept.now == now:
        return kept
    members = bim_members.read(link)
    groups = kept.groups if kept is not None and kept.now[2] == of \
        else _groups(s, answer, members, criteria, scene)
    sets: dict = {}
    for row in bar_sets(link):
        if row.host is not None:
            sets.setdefault(int(row.host), []).append(row)
    armed = calc_store.section(scene, "armed") or {}
    marks = {n: sign(own) for n, own in sets.items()}
    made = {}
    for g in groups:
        for n in g.pieces:
            made[n] = BARE if n not in sets else CALCULATED if armed.get(
                str(n)) == marks[n] else BY_HAND
    link.design = Whole(
        groups, sets, criteria, calc_criteria.prices(scene), frozenset(
            int(n) for n in calc_store.section(scene, "locks") or {}), made,
        members, now, {st.key: st.name for st in s.storeys}, marks,
        kept.found if kept is not None and kept.now[2] == of else {})
    return link.design


# ---- what is there held against the forces ----------------------------------------------------

@dataclass
class Found:
    """What was found of a group: checks by piece, and of beams the whole
    :class:`core.calc_beams.Verdict`."""

    group: Group
    checks: dict
    verdict: object = None
    #: Of columns: a row a lift (``lift, arm or None, checks``).
    lifts: list = field(default_factory=list)

    @property
    def all(self) -> list:
        return [c for rows in self.checks.values() for c in rows]

    @property
    def result(self) -> str:
        found = {c.result for c in self.all}
        return next((r for r in (FAIL, FORCE, UNVERIFIED, PASS) if r
                     in found), UNVERIFIED)

    @property
    def worst(self) -> Check | None:
        return max((c for c in self.all if c.used is not None),
                   key=lambda c: c.used, default=None)

    @property
    def used(self) -> float:
        c = self.worst
        return c.used if c else 0.0


def _none(why: str) -> Check:
    return Check("Strength of the piece", "", UNVERIFIED, unit="", note=why)


def verify(whole: Whole, g: Group) -> Found:
    """The bars the model has in a group."""
    if g.of is None:
        return Found(g, {n: [_none(g.why)] for n in g.pieces})
    known = {n: [s for s in whole.sets.get(n, ()) if known_steel(s)]
             for n in g.pieces}
    if g.kind == "beams":
        bare = [n for n in g.pieces if not known[n]]
        if bare:
            return Found(g, {n: [_none(tr("no bars yet"))] for n
                             in g.pieces})
        rods, hoops = calc_beams.bars_in(g.of, known)
        back = calc_beam_bars.read_back(g.of, known)
        if back.lattice:                  # its chords are rods already
            verdict = calc_beam_bars.judge(g.of, back)
        else:
            verdict = calc_beams.verify(g.of, rods, hoops)
        return Found(g, calc_beams.by_piece(verdict), verdict)
    checks, rows = {}, []
    for lift in g.of:
        got = calc_lifts.bars_in(lift, known[lift.piece])
        if got is None:
            some = [_none(tr("no bars yet"))]
            rows.append((lift, None, some))
        else:
            some = calc_lifts.verify(lift, *got)
            rows.append((lift, got, some))
        checks.setdefault(lift.piece, []).extend(some)
    for n in g.pieces:
        checks.setdefault(n, [_none(g.why or tr("no storey of its own"))])
    return Found(g, checks, lifts=rows)


#: The checks of the detailing that only the forces answer, and what answers
#: them of a piece already held against them.
def joined(report: Report, found: list) -> Report:
    """A report of the detailing with what the forces say: those that were
    waiting for them are answered by the ones in ``found``."""
    if not found or all(c.name == "Strength of the piece" for c in found):
        rest = [c for c in report.checks if c.name != STRENGTH]
        note = found[0].note if found else ""
        return Report(report.piece, report.kind, report.name, (*rest, Check(
            STRENGTH, "17", FORCE if not note else UNVERIFIED, unit="",
            note=note)))
    names = {(c.name, c.clause) for c in found}
    kept = [c for c in report.checks if c.result != FORCE
            and (c.name, c.clause) not in names]
    late = [_settled(c, found) for c in report.checks if c.result == FORCE]
    return Report(report.piece, report.kind, report.name, (*found, *kept, *(
        c for c in late if c is not None)))


#: As :mod:`core.rebar_check` names it.
STRENGTH = "Strength (bending, axial force and shear)"


def _settled(c: Check, found: list) -> Check | None:
    """A check that waited for the forces, now that they are known."""
    from dataclasses import replace
    if c.name == "Laps of the main bars":
        part = next((f.value for f in found if f.name == PULLED), 0.0)
        want = max(c.limit, c.wants * part)
        good = c.value >= want - 5e-4
        return replace(c, result=PASS if good else FAIL, limit=want,
                       note=tr("pulled with {p} % of what they take",
                               p=f"{part * 100:.0f}") if part else tr(
                                   "the bars are only pressed there"))
    # The others are asked again, and answered, by the ones found.
    return None


#: How much of what they take the bars of a column are pulled with where they
#: are lapped.
PULLED = "Pull on the laps of the main bars"


# ---- new bars -----------------------------------------------------------------------------------

@dataclass
class Plan:
    """What :class:`Arming` worked out."""

    beams: list = field(default_factory=list)
    columns: list = field(default_factory=list)
    #: ``(name, why)`` of what got none, and the groups left as they are.
    left: list = field(default_factory=list)
    kept: list = field(default_factory=list)

    @property
    def short(self) -> list:
        """The names of the lines whose best bars still do not pass."""
        return [g.name for g, d in self.beams
                if d.verdict is None or d.verdict.fails]

    @property
    def kg(self) -> float:
        return sum(d.kg for _g, d in self.beams) + sum(
            a.kg for _g, rows in self.columns for _k, a in rows)


def like(a, b) -> bool:
    """Whether two lines are of one form: the same spans, sections and
    supports."""
    if len(a.x) != len(b.x) or len(a.spans) != len(b.spans) or \
            a.cover != b.cover or a.concrete != b.concrete:
        return False
    return all(
        abs(p.low - q.low) < .011 and abs(p.high - q.high) < .011
        and [h and h.kind for h in (p.left, p.right)] == [
            h and h.kind for h in (q.left, q.right)]
        for p, q in zip(a.spans, b.spans)) and bool(
            (abs(a.width - b.width) < 1e-6).all()
            and (abs(a.height - b.height) < 1e-6).all()) and [
                round(h.x, 2) for h in a.hung] == [
                    round(h.x, 2) for h in b.hung]


class Arming(threading.Thread):
    """The bars of the ``groups`` worked out: ``events`` has ``("piece",
    group, design)`` for each as it is done and at last ``("done", plan)``,
    ``("stopped",)`` or ``("wrong", words)``."""

    #: ``again``: also those changed by hand. The locked ones never are.
    def __init__(self, whole: Whole, groups, again: bool = False) -> None:
        super().__init__(daemon=True)
        self.whole, self.groups, self.again = whole, list(groups), again
        self.events: queue.Queue = queue.Queue()
        self._stop_ = threading.Event()

    def stop(self) -> None:
        self._stop_.set()

    def run(self) -> None:
        try:
            plan = self.work()
        except Exception as why:          # noqa: BLE001 — told to the user
            import logging
            logging.getLogger(__name__).exception("the design stopped")
            self.events.put(("wrong", f"{type(why).__name__}: {why}"))
            return
        self.events.put(("stopped",) if plan is None else ("done", plan))

    def work(self) -> Plan | None:
        whole, plan = self.whole, Plan()
        c, prices = whole.criteria, whole.prices
        alike = (c["standard"].get("beam") or {}).get("alike", True)
        done: list = []
        # The most loaded first: what serves it may serve the others.
        order = sorted((g for g in self.groups), key=lambda g: -(
            float(abs(g.of.m).max()) if g.kind == "beams" and g.of
            else 0.0))
        for g in order:
            if self._stop_.is_set():
                return None
            if g.of is None:
                plan.left.append((g, g.why))
                continue
            if whole.locked & set(g.pieces) or (
                    whole.held(g) and not self.again):
                plan.kept.append(g)
                self.events.put(("piece", g, None))
                continue
            if g.kind == "beams":
                got = self._beam(g.of, done if alike else [], c, prices)
                if got is None:
                    plan.left.append((g, calc_beam_bars.refused(g.of)))
                else:
                    done.append((g.of, got))
                    plan.beams.append((g, got))
            else:
                got = calc_lifts.stacked(g.of, c, prices)
                rows = [(k, a) for k, a in zip(g.of, got) if a is not None]
                for k, a in zip(g.of, got):
                    if a is None:
                        plan.left.append((g, tr(
                            "{name}, {storey}: no bars of the work serve it; "
                            "it needs a larger section", name=g.name,
                            storey=whole.storeys.get(k.storey, ""))))
                if rows:
                    plan.columns.append((g, rows))
                got = rows
            self.events.put(("piece", g, got))
        return plan

    @staticmethod
    def _beam(run, done, criteria, prices):
        for other, d in done:
            if not like(run, other):
                continue
            same = calc_beam_bars.Design(d.bars, d.loops)
            calc_beam_bars.judge(run, same)
            steel = [c.used for c in same.verdict.checks if c.used is not None
                     and c.unit in ("cm²", "cm²/m")]
            if not calc_beam_bars.short(same) and steel and max(
                    steel) >= 1 / ALIKE - .08:
                return same
        return calc_beam_bars.design(run, criteria, prices)

# ---- in the model ----------------------------------------------------------------------------------

def put(scene, whole: Whole, plan: Plan, by_hand: bool = False):
    """The step that gives the pieces of ``plan`` their bars, in place of
    those they have; ``by_hand``: the user chose them, and the calculation
    does not make them again unasked."""
    from core.storeys import _Step
    criteria = whole.criteria
    hosts = [n for g, _d in plan.beams for n in g.pieces] + [
        k.piece for _g, rows in plan.columns for k, _a in rows]

    def work(link, _scene):
        types: dict = {}

        def kind(steel, d) -> int:
            if (steel, d) not in types:
                types[steel, d] = rebar_code.bar_type(link, steel, d)
            return types[steel, d]
        gone = [int(s.id) for s in bar_sets(link, hosts) if s.set]
        rows = []
        for g, d in plan.beams:
            for s in (*d.bars, *d.loops):
                kind(s.steel, s.d)
            for size in d.lattice.sizes[1:] if d.lattice else ():
                kind("CA-60", size)
            rows += calc_beam_bars.placed(g.of, d, types)
        if rows or gone:
            link.run("rebar_place", sets=rows, remove=gone)
        members, columns = whole.members, []
        for _g, some in plan.columns:
            for k, (lift, arm) in enumerate(some):
                _column(link, lift, arm, criteria, some[k + 1]
                        if k + 1 < len(some) else None)
                columns.append(lift.member)
        if columns:
            ids = {m.id for m in columns}
            rebar_code.starters(link, criteria, members, [
                m for m in members.of("column") if m.id in ids or any(
                    o.id in ids for o in members.over(m))])
        rebar_code.lap_stirrups(link, [
            m for g, _d in plan.beams for m in (
                members.all[n] for n in g.pieces)])
        return [link.id_of(n) for n in hosts]

    def after(scene, _made):
        kept = dict(calc_store.section(scene, "armed") or {})
        if by_hand:
            for n in hosts:
                kept.pop(str(n), None)
        else:
            kept.update(signs(scene.bim, hosts))
        return calc_store.set_sections(scene, armed=kept or None)
    return _Step(BimCommand(work), after)


def _column(link, lift, arm, criteria, above=None) -> None:
    """The bars of a lift: its main ones, lapped into the one ``above``
    (lift and bars) as far as they are pulled at the foot of it, the stirrups
    and the ties."""
    from core import nbr6118 as code
    m, d = lift.member, arm.d
    made = rebar_code.typical_column(link, m, criteria, (
        (arm.steel, d, arm.count), arm.hold, arm.spacing))
    part = calc_lifts.pulled(above[0], calc_lifts.stands(*above), above[
        1].steel) if above else 0.0
    if part:
        lb = code.basic_anchorage(lift.concrete, arm.steel, d, True)
        lap = rebar_code.up(max(code.compression_lap(lb, d),
                                code.tension_lap(lb, d, 1.0, used=part)))
        link.run("elements_set", ids=[made[0]], params={"splice": {
            "lap": lap, "max_length": criteria["stock"]}})


def lock(scene, pieces, on: bool):
    """The step that keeps the bars of some pieces as they are, or lets them
    be made again."""
    kept = dict(calc_store.section(scene, "locks") or {})
    for n in pieces:
        if on:
            kept[str(n)] = True
        else:
            kept.pop(str(n), None)
    return calc_store.set_sections(scene, locks=kept or None)


def accept(scene, pieces):
    """The step that takes the bars of some pieces, changed by hand, as those
    of the calculation: they may be made again."""
    kept = dict(calc_store.section(scene, "armed") or {})
    kept.update(signs(scene.bim, list(pieces)))
    return calc_store.set_sections(scene, armed=kept)

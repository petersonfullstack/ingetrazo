# SPDX-License-Identifier: GPL-3.0-or-later
"""The beams and the columns of the building held against the forces of the
analysis, and given their bars.

:func:`read` takes all it needs of the document at once; what follows —
verifying what is drawn, or working out new bars — is of numbers alone, and
:class:`Arming` does it beside the program. :func:`put` is the step that places
the bars. A line of beams or a stack of columns whose bars were changed by hand
since, or that the user locked, is verified and never made again unasked."""
from __future__ import annotations

import copy
import hashlib
import json
import queue
import sys
import threading
from dataclasses import dataclass, field, replace
from functools import cached_property

import numpy as np

from core import (bim_members, calc_beam_bars, calc_beams, calc_criteria,
                  calc_fire, calc_footings, calc_lifts, calc_raft, calc_run,
                  calc_slab_bars, calc_slabs, calc_stairs, calc_steel,
                  calc_store, calc_walls, ledge, rebar_code)
from core.bim_bars import bar_sets
from core.bim_link import BimCommand
from core.calc_beams import Unfit
from core.calc_checks import FAIL, FORCE, PASS, UNVERIFIED, Check, Report
from core.i18n import tr
from core.rebar_check import known_steel, lent

#: What a line may cost over its own bars to have those of another like it.
ALIKE = 1.10
#: How the bars of a piece came to be: worked out here, changed since or drawn
#: by hand, or none yet.
CALCULATED, BY_HAND, BARE = "calculated", "hand", "bare"


#: What is worked out one by one, by its module.
ALONE = {"walls": calc_walls, "stairs": calc_stairs}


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
    #: By slab, the steel that crosses each beam.
    crossed: dict = field(default_factory=dict)
    #: The concrete of what is not a prism — foundations, piles and stairs —
    #: as the model has it, m³ by piece.
    volumes: dict = field(default_factory=dict)
    #: The :class:`core.calc_model.Structure` it is of.
    structure: object = field(default=None, repr=False)
    #: The pieces the user looked over with the bars they have now, and those
    #: of the columns that are to have the same bars.
    looked: frozenset = frozenset()
    alike: list = field(default_factory=list)
    #: The forces each group was last designed for (:func:`forces`).
    designed: dict = field(default_factory=dict)
    #: How the user wants the sheets (core/calc_sheets.py): the section of
    #: the document, always the one it has now.
    sheet: dict = field(default_factory=dict)
    #: The document, for what is drawn under its storeys.
    scene: object = field(default=None, repr=False)
    _looking: object = field(default=None, repr=False)

    @cached_property
    def reach(self) -> dict:
        """:meth:`feet` of the bars of the model, worked out once."""
        return self.feet()

    @cached_property
    def lifts(self) -> dict:
        """The lift of each column."""
        return {k.piece: k for g in self.groups if g.kind == "columns"
                for k in g.of or ()}

    def feet(self, arms: dict | None = None) -> dict:
        """The bars of the columns, for the foundations: those of the model,
        or the ones just worked out (``{piece: arm}``)."""
        out = {}
        for n, lift in self.lifts.items():
            arm = (arms or {}).get(n)
            if arm is not None:
                bars, steel = calc_lifts.stands(lift, arm), arm.steel
            else:
                got = calc_lifts.bars_in(lift, [
                    s for s in self.bars(n) if known_steel(s)])
                if got is None:
                    continue
                bars, steel = got[:2]
            top = 0.0
            if self.passed(n, arms or {}):
                # They begin in the foundation and go up through the lift, and
                # through the one over it that has the same.
                g = next(g for g in self.groups if n in g.pieces)
                k = next(i for i, o in enumerate(g.of) if o.piece == n)
                while k + 1 < len(g.of) and self.passed(
                        g.of[k + 1].piece, arms or {}):
                    k += 1
                third = g.of[k + 1] if k + 1 < len(g.of) else None
                top = g.of[k].member.z[1] + _past(self, third, arms or {},
                                                  self.criteria)
            out[n] = (lift.member, bars, steel, calc_lifts.pulled(
                lift, bars, steel), calc_lifts.handed(lift, bars, steel), top,
                calc_lifts.at_foot(lift, bars, steel))
        return out

    @cached_property
    def lent(self) -> dict:  # noqa: F811
        """The main bars of the columns that are those of what is under them
        (:func:`core.rebar_check.lent`)."""
        return lent(self.members, self.sets)

    def passed(self, piece: int, arms: dict) -> bool:
        """Whether the main bars of a lift are those of what is under it, by
        what was just worked out or as the model has it."""
        arm = arms.get(piece)
        return arm.from_below if arm is not None else piece in self.lent

    def bars(self, piece: int) -> list:
        """The sets of a piece, with those that go on through it."""
        return [*self.sets.get(piece, ()), *self.lent.get(piece, ())]

    def fellows(self, g: Group) -> list[Group]:
        """The stacks of columns that may have the same bars as one: of the
        same sizes, heights and concrete; itself too."""
        def sizes(o) -> list:
            return [(k.size, k.member.round, round(k.member.height, 2),
                     k.concrete) for k in o.of]
        return [o for o in self.groups if o.kind == "columns" and o.of
                and sizes(o) == sizes(g)]

    @cached_property
    def typical(self) -> dict:
        """The groups of the storeys tied to a typical one, by the first
        piece of each of them (:mod:`core.typical`)."""
        from core import typical
        return typical.found(self.groups, self.scene)

    def same(self, g: Group) -> list[Group]:
        """The group and those that are one with it in the storeys tied to
        its own, that of the typical one first."""
        return self.typical.get(g.pieces[0], [g]) if g.pieces else [g]

    @cached_property
    def called(self) -> dict:
        """What the sheets call a beam or a slab of a storey tied to a
        typical one: as that of the typical one, which is drawn for all."""
        from core.typical import matched
        out: dict = {}
        for rows in {id(r): r for r in self.typical.values()}.values():
            first = rows[0]
            for o in rows[1:]:
                out.setdefault(o.name, first.name)
                if o.kind == "slabs":
                    out.update((b.name, a.name) for a, b in zip(
                        first.of.fields, matched(first.of, o.of)))
        return out

    def beside(self, g: Group) -> list[Group]:
        """The stacks of columns that are to have the same bars, by the word
        of the user: this one alone, when it is in none or its sizes are not
        those of the others any more."""
        for some in self.alike:
            if set(g.pieces) & set(some):
                return [o for o in self.fellows(g)
                        if set(o.pieces) & set(some)]
        return [g]

    def moved(self, g: Group) -> bool:
        """Whether the forces or the section of a group are not those it was
        designed for, or are not known to be."""
        if not any(self.marks.get(n) for n in g.pieces):
            return False
        now = forces(g)
        return bool(now) and self.designed.get(str(g.pieces[0])) != now

    def unknown(self, g: Group) -> bool:
        """Whether it has bars and nothing says what they were designed
        for."""
        return self.moved(g) and str(g.pieces[0]) not in self.designed

    def held(self, g: Group) -> bool:
        """Whether its bars stay as they are."""
        return any(n in self.locked or self.made.get(n) == BY_HAND
                   for n in g.pieces)

    def known(self, g: Group) -> Found | None:
        """What the bars it has are worth, when it was already worked
        out."""
        sig = self._sign(g)
        kept = self.found.get(g.key)
        return kept[1] if kept is not None and kept[0] == sig else None

    def _sign(self, g: Group) -> tuple:
        """The bars what is found of a group hangs on: its own, those of the
        slab across a beam, those of the columns on a foundation."""
        pieces = list(g.pieces)
        if g.kind == "beams":
            pieces += [n for o in self.groups if o.kind == "slabs"
                       and o.storey == g.storey for n in o.pieces]
        elif g.kind == "footings" and g.of is not None:
            pieces += [p.piece for p in g.of.posts]
        return tuple(self.marks.get(n, "") for n in pieces)

    def look(self, g: Group) -> Found:
        """What the bars it has are worth, worked out once for them."""
        found = self.known(g)
        if found is None:
            found = verify(self, g)
            self.found[g.key] = self._sign(g), found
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
    """The bars of every group, or of some, held against the forces."""

    def __init__(self, whole: Whole, groups=None) -> None:
        super().__init__(daemon=True)
        self.whole, self.groups = whole, groups

    def run(self) -> None:
        # The window asks for its turn many times in a stroke: with the usual
        # 5 ms for each it would all but stop.
        was = sys.getswitchinterval()
        sys.setswitchinterval(.0003)
        try:
            for g in self.groups or self.whole.groups:
                self.whole.look(g)
        finally:
            sys.setswitchinterval(was)


def sign(sets) -> str:
    """A name for the bars of a piece: another one when any of them
    changes."""
    rows = sorted(json.dumps([
        round(s.diameter, 5), s.grade, len(s.bars), s.set], sort_keys=True)
        for s in sets)
    return hashlib.sha1("".join(rows).encode()).hexdigest()[:12]


def forces(g: Group) -> str:
    """What the forces and the sizes of a group are called by, to the tenth of
    a kN: another name asks for another design."""
    rows = {"beams": lambda r: (r.m.max(0), r.m.min(0), np.abs(r.v).max(0),
                                np.abs(r.t).max(0), r.width, r.height),
            "columns": lambda some: [v for k in some for v in (
                k.n, k.ends.ravel(), k.size)],
            "slabs": lambda f: [v for p in f.fields for v in _of_panel(p)],
            "footings": lambda b: [v for p in (b.posts or [b]) if hasattr(
                p, "ultimate") for v in (p.ultimate, p.rare)] + [b.z],
            "walls": lambda w: [v for p in w.parts for v in (
                p.f.max(0), p.f.min(0))] + [[w.t]],
            "stairs": lambda s: [list(s.m.values()), [s.shear, s.h]],
            }.get(g.kind)
    if rows is None or g.of is None:
        return ""
    return hashlib.sha1(b"".join((np.round(np.asarray(v, float), 1)
                                  + 0.0).tobytes() for v in rows(g.of))).hexdigest()[:12]


def _of_panel(p) -> list:
    """What a panel of a slab has, by points or by joists."""
    if p.m is not None:
        return [p.shifted[False][0], p.shifted[True][0], [p.h]]
    return [v for j in p.joists for v in (j.m.max(0), j.m.min(0), np.abs(
        j.v).max(0))] + [[p.h]]


def signs(link, hosts) -> dict:
    out: dict = {}
    for s in bar_sets(link, hosts) if hosts else ():
        out.setdefault(int(s.host), []).append(s)
    return {str(n): sign(rows) for n, rows in out.items()}


def _groups(s, answer, members, criteria, scene, link) -> list[Group]:
    """The lines of beams, the stacks of columns and the slabs of each
    storey, with their forces."""
    groups = []
    bases = calc_footings.bases_of(s, answer, link, members, criteria,
                                   calc_criteria.soil(scene))
    straps = {t[0] for b in bases for t in b.straps}
    for line in s.lines:
        if s.bars[line.bars[0]].section.steel:
            continue                      # of its own rules, below
        if set(line.pieces) <= straps:
            continue                      # of the footings they tie
        g = Group("beams", line.name, line.storey, tuple(line.pieces), None)
        try:
            g.of = calc_beams.run_of(s, answer, line, members, criteria)
        except Unfit as why:
            g.why = str(why)
        groups.append(g)
    steel = calc_steel.members_of(s, answer, link, criteria, scene)
    calc_steel.joints_of(s, answer, link, steel, criteria, bases)
    iron = {n for m in steel for n in m.pieces}
    lifts, left = calc_lifts.lifts(s, answer, members, criteria, scene)
    turned = ledge.into_columns(s, [g.of for g in groups], lifts)
    if turned:
        bases = calc_footings.bases_of(s, answer, link, members, criteria,
                                       calc_criteria.soil(scene), turned)
    by: dict = {}
    for k in lifts:
        by.setdefault(k.name, []).append(k)
    for stack in s.stacks:
        rows = by.get(stack.name, [])
        pieces = tuple(n for n in stack.pieces if n not in iron)
        if not pieces:
            continue
        why = next((left[n] for n in pieces if n in left), "")
        groups.append(Group("columns", stack.name, rows[0].storey if rows
                            else "", pieces, rows or None,
                            why if not rows else ""))
    groups += [Group("steel", m.name, m.storey, m.pieces, m) for m in steel]
    ribs = {r["id"]: np.reshape(r["ribs"], (-1, 2, 2)) for r in
            link.query("slab_list")["slabs"]} if s.panels else {}
    for st in s.storeys:
        floor = calc_slabs.floor_of(s, answer, st, members, criteria)
        if floor is None:
            continue
        calc_slabs.refuse(floor, criteria)
        for f in floor.fields:
            axes = ribs.get(f.piece)
            if f.joists and axes is not None and len(axes):
                f.ribs = calc_slab_bars.within(f, axes)
        groups.append(Group("slabs", tr("Slabs") + f" · {st.name}", st.key,
                            floor.pieces, floor))
    runs = {(g.storey, g.name): g.of for g in groups if g.kind == "beams"
            and g.of is not None}
    for g in groups:
        if g.kind == "slabs":
            g.of.asks = {name: calc_beams.across_need(run) for (
                st, name), run in runs.items() if st == g.storey}
    groups += [Group("footings", b.name, "", tuple(dict.fromkeys((
        *b.pieces, *(p.piece for p in b.piles)))), b, b.why) for b in bases]
    groups += [Group("footings", tr("No foundation") + " · " + name, "", (n,),
                     None, tr("no foundation takes what it brings down"))
               for n, name in calc_footings.unborne(s, answer, bases)]
    groups += [Group("walls", w.name, "", w.pieces, w, w.why)
               for w in calc_walls.walls_of(s, answer, criteria)]
    groups += [Group("stairs", g.name, "", g.pieces, g, g.why)
               for g in calc_stairs.stairs_of(s, criteria)]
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
        [data.get("criteria"), data.get("restraints"), data.get("soil"),
         link.project["revision"] if any(r["category"] in (
             "foundation", "pile", "connection") for r in link.project["elements"].values())
         else 0], sort_keys=True))
    now = (link.project["revision"], link.phase, of, json.dumps(
        [data.get(k) for k in ("armed", "locks", "prices", "reviewed",
                               "together", "designed")],
        sort_keys=True))
    kept = getattr(link, "design", None)
    sheet = calc_store.section(scene, "sheets") or {}
    if kept is not None and kept.now == now:
        kept.sheet, kept.scene = sheet, scene
        return kept
    members = bim_members.read(link)
    groups = kept.groups if kept is not None and kept.now[2] == of \
        else _groups(s, answer, members, criteria, scene, link)
    sets: dict = {}
    for row in bar_sets(link):
        if row.host is not None:
            sets.setdefault(int(row.host), []).append(row)
    armed = calc_store.section(scene, "armed") or {}
    marks = {n: sign(own) for n, own in sets.items()}
    made = {}
    for g in groups:
        for n in g.pieces:
            made[n] = CALCULATED if g.kind == "steel" else BARE if n \
                not in sets else CALCULATED if armed.get(
                    str(n)) == marks[n] else BY_HAND
    link.design = Whole(
        groups, sets, criteria, calc_criteria.prices(scene), frozenset(
            int(n) for n in calc_store.section(scene, "locks") or {}), made,
        members, now, {st.key: st.name for st in s.storeys}, marks,
        kept.found if kept is not None and kept.now[2] == of else {},
        volumes=_volumes(link), structure=s, looked=frozenset(
            int(n) for n, was in (calc_store.section(
                scene, "reviewed") or {}).items() if marks.get(int(n)) == was),
        alike=calc_store.section(scene, "together") or [],
        designed=calc_store.section(scene, "designed") or {}, sheet=sheet,
        scene=scene)
    return link.design


def _volumes(link) -> dict:
    out = {}
    for n, row in link.project["elements"].items():
        if row["category"] in ("foundation", "pile", "stair") \
                and link.id_of(int(n)) in link.shown:
            got = (link.query("element_get", id=int(n)).get("derived")
                   or {}).get("volume")
            if got:
                out[int(n)] = float(got)
    return out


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


def judged(whole: Whole, g: Group, rods):
    """Bars of a foundation, a wall or a stair held against its forces."""
    if g.kind in ALONE:
        return ALONE[g.kind].verify(g.of, rods)
    return calc_footings.verify(calc_footings.reached(
        g.of, whole.reach), rods)


def _none(why: str) -> Check:
    return Check("Strength of the piece", "", UNVERIFIED, unit="", note=why)


def verify(whole: Whole, g: Group) -> Found:
    """The bars the model has in a group."""
    if g.of is None:
        return Found(g, {n: [_none(g.why)] for n in g.pieces})
    if g.kind == "steel":
        verdict = calc_steel.verify(g.of)
        return Found(g, verdict.by_piece(), verdict)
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
            verdict = calc_beams.verify(g.of, rods, hoops, back.ledge)
        verdict.rows += calc_fire.beam(g.of, rods)
        have = _across(whole, g)
        if have is not None:
            verdict.rows = [(x, replace(
                c, value=have, note="", used=calc_beams._used(c.limit, have),
                result=PASS if have >= .999 * c.limit else FAIL)
                if c.name == calc_beams.ACROSS else c)
                for x, c in verdict.rows]
        return Found(g, calc_beams.by_piece(verdict), verdict)
    if g.kind == "slabs":
        on, rings = calc_slab_bars.read_back(g.of, known)
        if not on and not any(f.deck for f in g.of.fields):
            return Found(g, {n: [_none(tr("no bars yet"))] for n
                             in g.pieces})
        verdict = calc_slabs.verify(g.of, on, rings)
        checks = {n: [] for n in g.pieces}
        for name, rows in calc_fire.group(whole, g, on).items():
            verdict.rows[name] += rows
        for f in g.of.fields:
            checks[f.piece] += verdict.rows[f.name]
        return Found(g, checks, verdict)
    if g.kind in ALONE:
        rods = calc_footings.read_back(g.of, known)
        if not rods:
            return Found(g, {n: [_none(g.why or tr("no bars yet"))] for n
                             in g.pieces})
        verdict = ALONE[g.kind].verify(g.of, rods)
        verdict.rows += calc_fire.group(whole, g, rods).get(g.pieces[0], [])
        return Found(g, {n: list(verdict.rows) for n in g.pieces}, verdict)
    if g.kind == "footings":
        base = calc_footings.reached(g.of, whole.reach)
        if base.kind == "raft" and not base.why:
            verdict = calc_raft.verify(base, calc_slab_bars.read_back(
                base.floor, known)[0])
        else:
            verdict = calc_footings.verify(base, calc_footings.read_back(
                base, known))
        if not any(known.values()) and not base.why and not getattr(
                base, "plain", False):
            return Found(g, {n: [_none(tr("no bars yet"))] for n
                             in g.pieces})
        # What is of its bars is told of the piece they are in.
        return Found(g, {n: list(verdict.rows) for n in g.pieces}, verdict)
    checks, rows = {}, []
    for lift in g.of:
        got = calc_lifts.bars_in(lift, known[lift.piece] + whole.lent.get(
            lift.piece, []))
        if got is None:
            some = [_none(tr("no bars yet"))]
            rows.append((lift, None, some))
        else:
            some = calc_lifts.verify(lift, *got)
            if lift.fire is not None:
                some += calc_fire.column(lift, *got[:2], lift.fire)
            rows.append((lift, got, some))
        checks.setdefault(lift.piece, []).extend(some)
    for n in g.pieces:
        checks.setdefault(n, [_none(g.why or tr("no storey of its own"))])
    return Found(g, checks, lifts=rows)


def _across(whole: Whole, g: Group) -> float | None:
    """The bars of the slab across a line of beams (18.3.7); None while the
    slab has none."""
    slab = next((o for o in whole.groups if o.kind == "slabs"
                 and o.storey == g.storey and o.of is not None), None)
    if slab is None:
        return None
    if slab.key not in whole.crossed:
        on, _rings = calc_slab_bars.read_back(slab.of, {
            n: [s for s in whole.sets.get(n, ()) if known_steel(s)]
            for n in slab.pieces})
        whole.crossed[slab.key] = {
            side.beam: min(calc_slabs.crossing(slab.of, on, x)
                           for x in slab.of.sides if x.beam == side.beam)
            for side in slab.of.sides} if on else {}
    return whole.crossed[slab.key].get(g.name)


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
            and (c.name, c.clause) not in names
            and c.name not in ANSWERED]
    late = [_settled(c, found) for c in report.checks if c.result == FORCE]
    return Report(report.piece, report.kind, report.name, (*found, *kept, *(
        c for c in late if c is not None)))


#: What the detailing asks of a slab by itself, which its forces answer panel
#: by panel.
ANSWERED = ("Least bottom steel of the slab", "Least top steel of the slab",
            "Distance between the bars of the mesh",
            "Thickness by the use of the slab", "Thickness of the slab")
#: As :mod:`core.rebar_check` names it.
STRENGTH = "Strength (bending, axial force and shear)"


def _settled(c: Check, found: list) -> Check | None:
    """A check that waited for the forces, now that they are known."""
    if c.name == "Laps of the main bars":
        part = next((f.value for f in found if f.name == PULLED), 0.0)
        eased = next((f.value for f in found if f.name == HANDED), 1.0)
        want = max(c.limit, c.wants * part, c.full * eased)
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
HANDED = "Steel the laps hand on"


# ---- new bars -----------------------------------------------------------------------------------

@dataclass
class Plan:
    """What :class:`Arming` worked out."""

    beams: list = field(default_factory=list)
    columns: list = field(default_factory=list)
    slabs: list = field(default_factory=list)
    footings: list = field(default_factory=list)
    #: Walls and stairs.
    others: list = field(default_factory=list)
    #: ``(name, why)`` of what got none, and the groups left as they are.
    left: list = field(default_factory=list)
    kept: list = field(default_factory=list)

    @property
    def short(self) -> list:
        """The names of the lines whose best bars still do not pass."""
        return [g.name for g, d in (*self.beams, *self.slabs,
                                    *self.footings, *self.others)
                if d.verdict is None or d.verdict.fails]

    @property
    def kg(self) -> float:
        return sum(d.kg for _g, d in (*self.beams, *self.slabs,
                                      *self.footings, *self.others)) + sum(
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
        # The foundations last: they take the bars of the columns.
        order = sorted((g for g in self.groups), key=lambda g: (
            g.kind == "footings", -(float(abs(g.of.m).max())
                                    if g.kind == "beams" and g.of else 0.0)))
        feet = None
        joined: dict = {}
        # The columns whose bars begin in a foundation that is worked out too.
        begin = {p.piece for g in order if g.kind == "footings" and g.of
                 is not None and not g.of.why and not (whole.locked & set(
                     g.pieces) or whole.held(g) and not self.again)
                 for p in getattr(g.of, "posts", ())} if c["column"][
                     "starter"]["whole"] else set()
        seen: set = set()
        shared: dict = {}
        for g in order:
            if self._stop_.is_set():
                return None
            if g.pieces and g.pieces[0] in seen:
                continue
            if g.kind == "steel":         # its profile is of the adjustment
                self.events.put(("piece", g, None))
                continue
            if g.of is None:
                plan.left.append((g, g.why))
                continue
            if whole.locked & set(g.pieces) or (
                    whole.held(g) and not self.again):
                plan.kept.append(g)
                self.events.put(("piece", g, None))
                continue
            tied = [o for o in whole.same(g) if not (
                whole.locked & set(o.pieces) or whole.held(o)
                and not self.again)]
            if g.kind in ("beams", "slabs") and len(tied) > 1:
                seen |= {o.pieces[0] for o in tied}
                got = self._tied(plan, tied, done if alike else [], c, prices)
            elif g.kind == "beams":
                got = self._beam(g.of, done if alike else [], c, prices)
                if got is None:
                    plan.left.append((g, calc_beam_bars.refused(g.of)))
                else:
                    done.append((g.of, got))
                    plan.beams.append((g, got))
            elif g.kind == "footings":
                if feet is None:
                    feet = whole.feet({k.piece: a for _g, some in plan.columns
                                       for k, a in some})
                b = calc_footings.reached(copy.deepcopy(g.of), feet)
                same = self._like_feet(g, feet)
                if len(same) > 1:         # the same bars in all of them
                    key = same[0][0].pieces[0]
                    if key not in shared:
                        shared[key] = same[0][1], calc_footings.design(
                            calc_footings.together([o for _g, o in same]), c)
                    got = calc_footings.moved_to(b, *shared[key])
                else:
                    got = calc_footings.design(b, c)
                plan.footings.append((g, got))
            elif g.kind in ALONE:
                got = ALONE[g.kind].design(g.of, c)
                plan.others.append((g, got))
            elif g.kind == "slabs":
                got = calc_slab_bars.design(g.of, c, prices)
                if got is None:
                    plan.left.append((g, tr("no bars of the work serve its "
                                            "slabs")))
                else:
                    plan.slabs.append((g, got))
            else:
                # Those the user wants alike, by the forces of all of them.
                mine = whole.beside(g)
                key = mine[0].key
                if key not in joined:
                    joined[key] = calc_lifts.stacked([
                        calc_lifts.together(list(rows)) for rows in zip(
                            *(o.of for o in mine))], c, prices)
                got = joined[key]
                if got[0] is not None and g.of[0].piece in begin:
                    got = [replace(got[0], from_below=True), *got[1:]]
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

    def _like_feet(self, g, feet) -> list:
        """The footings that are to have the same bars: of one size, under
        columns that are to have them (:meth:`Whole.beside`)."""
        whole = self.whole
        post = next(iter(getattr(g.of, "posts", ())), None)
        mine = next((o for o in whole.groups if o.kind == "columns" and post
                     is not None and post.piece in o.pieces), None)
        if mine is None:
            return [(g, g.of)]
        under = {n for o in whole.beside(mine) for n in o.pieces}
        return [(o, calc_footings.reached(copy.deepcopy(o.of), feet))
                for o in whole.groups if o.kind == "footings" and (
                    o is g or calc_footings.alike(g.of, o.of)
                    and o.of.posts[0].piece in under
                    and not whole.locked & set(o.pieces))]

    def _tied(self, plan, tied, done, c, prices):
        """The beam or the floor of a typical storey, once for all of those
        tied to it, by the forces of them all."""
        from core import typical
        first = tied[0]
        if first.kind == "beams":
            run = typical.runs([o.of for o in tied])
            got = self._beam(run, done, c, prices)
            if got is None:
                plan.left += [(o, calc_beam_bars.refused(run)) for o in tied]
                return None
            done.append((run, got))
            plan.beams += [(o, typical.given_beam(o.of, got)) for o in tied]
            return got
        floor = typical.floors([o.of for o in tied])
        got = calc_slab_bars.design(floor, c, prices)
        if got is None:
            plan.left += [(o, tr("no bars of the work serve its slabs"))
                          for o in tied]
            return None
        plan.slabs += [(o, typical.given_floor(first.of, o.of, got, c))
                       for o in tied]
        return got

    @staticmethod
    def _beam(run, done, criteria, prices):
        for other, d in done:
            if not like(run, other):
                continue
            same = calc_beam_bars.Design(d.bars, d.loops, ties=d.ties,
                                         tie=d.tie)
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
    plan = _parted(whole, plan)
    hosts = [n for g, _d in plan.beams for n in g.pieces] + [
        k.piece for _g, rows in plan.columns for k, _a in rows] + [
        n for g, _d in (*plan.slabs, *plan.footings, *plan.others)
        for n in g.pieces]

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
            if d.ties:
                kind(d.loops[0].steel, d.tie)
            if d.ledge is not None:
                kind(d.ledge.steel, d.ledge.d)
                kind(*d.ledge.corner)
                if d.ledge.stitch:
                    kind(d.ledge.steel, d.ledge.stitch)
            for size in d.lattice.sizes[1:] if d.lattice else ():
                kind("CA-60", size)
            rows += calc_beam_bars.placed(g.of, d, types)
        for g, d in plan.slabs:
            for s in (*d.sheets, *d.drawn):
                kind(s.steel, s.d)
            rows += calc_slab_bars.placed(g.of, d, types, criteria["stock"])
        for g, d in (*plan.footings, *plan.others):
            for s in d.rods:
                kind(s.steel, s.d)
            rows += calc_slab_bars.placed(
                g.of.floor, d, types, criteria["stock"]) if getattr(
                    g.of, "kind", "") == "raft" and not g.of.why \
                else calc_footings.placed(g.of, d, types,
                                          criteria["stock"])
        if rows or gone:
            laps = [(row.pop("lap", None), row.pop(
                "most", criteria["stock"])) for row in rows]
            made = link.run("rebar_place", sets=rows, remove=gone)["ids"]
            for n, (lap, most) in zip(made, laps):
                if lap:
                    link.run("elements_set", ids=[n], params={"splice": {
                        "lap": lap, "max_length": most}})
        members, columns = whole.members, []
        pulls, eased = {}, {}
        for g, some in plan.columns:
            new = {lift.piece: arm for lift, arm in some}
            order = [k.piece for k in g.of]
            for lift, arm in some:
                # Bars that go on through the lift over it, which has none.
                k = order.index(lift.piece)
                high, third = ([*g.of[k + 1:k + 3], None, None])[:2]
                on = high is not None and (
                    new[high.piece].from_below if high.piece in new
                    else high.piece in whole.lent)
                _column(link, lift, arm, criteria, on and not arm.from_below
                        and (
                    lift.member.height + high.member.height + _past(
                        whole, third, new, criteria)))
                columns.append(lift.member)
                if lift.stub:
                    rows_ = calc_lifts.stands(lift, arm)
                    rebar_code.put_starters(
                        link, lift.member, criteria, arm, rows_,
                        calc_lifts.lap_at_foot(lift, rows_, arm.steel),
                        lift.stub)
            for lift in g.of:             # those that stay, by their bars
                if lift.piece in new:
                    arm = new[lift.piece]
                    bars, steel = calc_lifts.stands(lift, arm), arm.steel
                else:
                    got = calc_lifts.bars_in(lift, whole.bars(lift.piece))
                    if got is None:
                        continue
                    bars, steel = got[:2]
                pulls[lift.piece] = calc_lifts.pulled(lift, bars, steel)
                eased[lift.piece] = calc_lifts.handed(lift, bars, steel)
            # The ones under them lap into them.
            columns += [low.member for low, high in zip(g.of, g.of[1:])
                        if high.piece in new and low.piece not in new]
        if columns:
            ids = {m.id for m in columns}
            rebar_code.starters(link, criteria, members, [
                m for m in members.of("column") if m.id in ids or any(
                    o.id in ids for o in members.over(m))], pulls=pulls,
                eased=eased)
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
        now = {str(g.pieces[0]): forces(g) for g, _d in (
            *plan.beams, *plan.columns, *plan.slabs, *plan.footings,
            *plan.others)}
        return calc_store.set_sections(scene, armed=kept or None, designed={
            **(calc_store.section(scene, "designed") or {}), **now} or None)
    return _Step(BimCommand(work), after)


def _column(link, lift, arm, criteria, top: float = 0.0) -> None:
    """The bars of a lift: its main ones, the stirrups and the ties. How far
    they lap into the next one is of :func:`core.rebar_code.starters`."""
    rebar_code.put_column(link, lift.member, criteria, arm, top or 0.0)


def _parted(whole: Whole, plan: Plan) -> Plan:
    """The plan with what has to be made again for a lift that had the bars of
    what is under it and has its own now: the lift under it, or the
    foundation they begin in."""
    arms = {k.piece: a for _g, rows in plan.columns for k, a in rows}
    own = [n for n, a in arms.items() if n in whole.lent and not a.from_below]
    if not own:
        return plan
    columns, feet = [], list(plan.footings)
    done = {n for g, _d in feet for n in g.pieces}
    for g, rows in plan.columns:
        rows = list(rows)
        for low, high in zip(g.of, g.of[1:]):
            if high.piece in own and low.piece not in arms and low.piece \
                    not in whole.lent:
                got = calc_lifts.bars_in(low, whole.bars(low.piece))
                rows.append((low, calc_lifts.by_hand(
                    low, whole.criteria, calc_lifts.as_arm(
                        low, got, whole.bars(low.piece)))[0]))
        order = [k.piece for k in g.of]
        columns.append((g, sorted(rows, key=lambda r: order.index(
            r[0].piece))))
        # Those that began in the foundation stop at its lap.
        if any(n in own for n in order) and order[0] in whole.lent:
            for f in whole.groups:
                if f.kind == "footings" and f.of is not None and not f.of.why \
                        and not done & set(f.pieces) and any(
                            p.piece == order[0] for p in getattr(
                                f.of, "posts", ())):
                    if order[0] not in arms:
                        low = g.of[0]
                        got = calc_lifts.bars_in(low, whole.bars(low.piece))
                        arm = calc_lifts.by_hand(
                            low, whole.criteria, calc_lifts.as_arm(
                                low, got, whole.bars(low.piece)))[0]
                        arms[low.piece] = arm
                        columns[-1] = (g, [(low, arm), *columns[-1][1]])
                    feet.append((f, calc_footings.design(
                        calc_footings.reached(copy.deepcopy(f.of), whole.feet(
                            arms)), whole.criteria)))
    return replace(plan, columns=columns, footings=feet)


def _past(whole: Whole, lift, arms: dict, criteria) -> float:
    """How far past the foot of ``lift`` the bars that come up to it go: a lap
    beside its own, or the cover short of where nothing stands on it."""
    if lift is None:
        return -criteria.cover("column")
    arm = arms.get(lift.piece)
    got = (calc_lifts.stands(lift, arm), arm.steel) if arm is not None \
        else calc_lifts.bars_in(lift, whole.bars(lift.piece))
    return calc_lifts.lap_at_foot(lift, *got[:2]) if got else 0.0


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


def group(scene, whole: Whole, stacks: list[Group]):
    """The step that wants the same bars in some stacks of columns; of one
    alone, that takes it out of those it was with."""
    mine = {n for g in stacks for n in g.pieces}
    rest = []
    for some in whole.alike:
        left = [n for n in some if n not in mine]
        if sum(bool(set(g.pieces) & set(left)) for g in whole.groups
               if g.kind == "columns") > 1:
            rest.append(left)
    if len(stacks) > 1:
        rest.append(sorted(mine))
    return calc_store.set_sections(scene, together=rest or None)


def reviewed(scene, pieces, on: bool):
    """The step that keeps that the user looked over some pieces as they are
    now, or that it was not so."""
    kept = dict(calc_store.section(scene, "reviewed") or {})
    now = signs(scene.bim, list(pieces)) if on else {}
    for n in map(str, pieces):
        kept.pop(n, None)
    return calc_store.set_sections(scene, reviewed={**kept, **now} or None)


def accept(scene, pieces):
    """The step that takes the bars of some pieces, changed by hand, as those
    of the calculation: they may be made again."""
    kept = dict(calc_store.section(scene, "armed") or {})
    kept.update(signs(scene.bim, list(pieces)))
    return calc_store.set_sections(scene, armed=kept)

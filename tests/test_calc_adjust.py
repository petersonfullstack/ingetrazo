# SPDX-License-Identifier: GPL-3.0-or-later
"""Sections made as small as they may be (core/calc_adjust.py): a building with
more than it needs comes down to what passes, one that is short goes up, and
nothing of the document changes until it is taken."""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from core import calc_adjust, calc_design, presize
from core.calc_adjust import Case
from core.calc_checks import FAIL
from tests.test_calc_design import _wait
from tests.test_calc_dialogs import _Views
from tests.test_calc_model import ROOM, House, room, solid, solved
from tests.test_steel_code import real

pytestmark = [real, solved]


def house(column=(.30, .60), beam=(.15, .70), slab=.14, ring=ROOM
          ) -> House:
    def make(link, level):
        for t in link.types("column"):
            link.run("type_set", type=t["id"], params={"section": {
                "Rectangular": {"width": column[0], "depth": column[1]}}})
        kind = link.types("beam")[0]["id"]
        link.run("type_set", type=kind, params={
            "width": beam[0], "height": beam[1]})
        return room(link, level, ring=ring, **solid(link, slab))
    return House(make, (0, 3))


def test_a_step_is_of_what_is_used():
    beam = Case("beam", "V1", (1,), (.15, .70), (.15, .70), used=.70)
    assert calc_adjust.stepped(beam, .75) == (.15, .65)
    beam.used = .10
    assert calc_adjust.stepped(beam, .75) == (.15, .55)
    beam.used = .80
    assert calc_adjust.stepped(beam, .75) is None
    beam.used = 1.2
    assert calc_adjust.stepped(beam, .75) == (.15, .75)
    # Never under 360 cm² nor 19 cm (13.2.3).
    column = Case("column", "P1", (1,), (.20, .25), (.20, .25), used=.5)
    assert calc_adjust.stepped(column, .75) == (.20, .20)
    column.size = (.19, .20)
    assert calc_adjust.stepped(column, .75) == (.19, .19)
    column.size = (.19, .19)
    assert calc_adjust.stepped(column, .75) is None and column.stops
    slab = Case("slab", "L1", (1,), (.09,), (.09,), used=.2)
    assert calc_adjust.stepped(slab, .75) == (.08,)
    # A pad by the root of what it presses, no less stiff.
    pad = Case("footing", "S1", (1,), (2.0, 2.0, .60), (2.0, 2.0, .60),
               used=.40)
    assert calc_adjust.stepped(pad, .75) == (1.50, 1.50, .45)


def test_what_is_too_much_comes_down_and_nothing_else_moves():
    h = house()
    was = h.link.project["revision"]
    twin, history = calc_adjust.copied(h.scene)
    assert twin.bim is not h.link
    got = calc_adjust.Adjusting(twin, history).work()
    assert h.link.project["revision"] == was
    assert not got.short and got.rounds > 2
    by = {c.kind: c for c in got.cases}
    assert by["beam"].size[1] < .70 and by["column"].size[1] < .60
    assert by["slab"].size[0] < .14
    assert all(c.used <= 1.001 for c in got.cases)
    # Each stops for a reason: near the goal, the least there is, or what
    # does not pass under it.
    for c in got.cases:
        assert c.used >= calc_adjust.GOAL or c.stops, c
    assert got.after["concrete"] < .7 * got.before["concrete"]
    # A beam of 4 m tried by hand: 20 m of beams, 15 x 70 at first.
    assert by["beam"].concrete((.15, .70)) == pytest.approx(20 * .105)
    # Taken, the document itself passes with them.
    h.run(presize.apply(got.sizes))
    from tests.test_calc_run import keep
    keep(h)
    whole = calc_design.read(h.scene)
    plan = calc_design.Arming(whole, whole.groups).work()
    assert not plan.short and not plan.left


def test_what_has_more_than_it_needs_is_told_apart():
    """By the section and not by the bars: under a room of 7 x 6 m a beam of
    90 cm has more than it needs, one of 30 cm does not."""
    from tests.test_calc_run import keep
    for high, more in ((.90, True), (.30, False)):
        h = house(beam=(.15, high), ring=((0, 0), (7, 0), (7, 6), (0, 6)))
        keep(h)
        whole = calc_design.read(h.scene)
        plan = calc_design.Arming(whole, whole.groups).work()
        h.run(calc_design.put(h.scene, whole, plan))
        whole = calc_design.read(h.scene)
        beams = [g for g in whole.groups if g.kind == "beams"]
        got = [bool(calc_adjust.spare(whole.look(g))) for g in beams]
        assert all(got) if more else not all(got), (high, got)


def test_what_is_short_goes_up():
    h = house((.20, .30), (.20, .60), .08, ((0, 0), (6, 0), (6, 5.5), (
        0, 5.5)))
    twin, history = calc_adjust.copied(h.scene)
    got = calc_adjust.Adjusting(twin, history, kinds=("slab",)).work()
    (slab,) = got.cases
    assert slab.first > 1 and slab.size[0] > .08 and slab.used <= 1.001


def test_what_is_locked_still_passes_with_what_is_proposed():
    """The beams stay as they are, with their bars: what is made smaller about
    them never makes them fail; nor may a slab be under what its use asks
    for, though that check says no percentage."""
    from core import calc_loads, calc_store
    from tests.test_calc_run import keep
    h = house((.19, .60), (.15, .40), .14)
    h.run(calc_loads.keep(h.scene, "storeys", "n1", use="garage.i"))
    keep(h)
    whole = calc_design.read(h.scene)
    h.run(calc_design.put(h.scene, whole, calc_design.Arming(
        whole, whole.groups).work()))
    beams = [n for g in whole.groups if g.kind == "beams" for n in g.pieces]
    h.run(calc_store.set_sections(h.scene, locks={
        str(n): True for n in beams}))
    twin, history = calc_adjust.copied(h.scene)
    got = calc_adjust.Adjusting(twin, history).work()
    assert {c.kind for c in got.cases} == {"column", "slab"}
    h.run(presize.apply(got.sizes))
    keep(h)
    whole = calc_design.read(h.scene)
    plan = calc_design.Arming(whole, whole.groups, True).work()
    assert not plan.short and not plan.left
    was = {g.name: calc_design.verify(whole, g).result
           for g in whole.groups if g.kind == "beams"}
    assert not got.short and FAIL not in was.values()
    # Cars ask for 10 cm (13.2.4.1).
    assert h.now().panels[0].slab.thickness >= .10 - 1e-9


def test_a_pad_and_a_slender_column():
    from core.i18n import tr
    # What presses under a pad of 2 m, half of what it may: 1.45 m, lower too.
    pad = Case("footing", "S1", (1,), (2.0, 2.0, .70), (2.0, 2.0, .70),
               used=.40)
    new = calc_adjust.stepped(pad, .75)
    assert new[0] < 2.0 and new[2] < .70 and new[2] >= (new[0] - .20) / 3
    column = Case("column", "P1", (1,), (.19, .40), (.19, .40), used=1.05,
                  rules=tr("slenderness"))
    assert calc_adjust.stepped(column, .75) == (.24, .40)
    column.rules = ""
    assert calc_adjust.stepped(column, .75) == (.19, .45)


def test_what_is_at_the_least_has_nothing_to_spare():
    from types import SimpleNamespace as Any
    group = Any(kind="beams", of=Any(stretches=[Any(member=Any(
        width=.15, height=.25))]))
    assert not calc_adjust._reducible(group)
    group.of.stretches[0].member.height = .40
    assert calc_adjust._reducible(group)


def test_what_was_found_of_another_project_is_not_used():
    from core import bim_link
    from views.adjust_dialog import AdjustDialog
    h = house()
    h.app = QApplication.instance() or QApplication([])
    h.window = _Views(h.scene, h.history)
    d = AdjustDialog(h.window)
    d.show()
    found = Case("beam", "V101", (1,), (.15, .70), (.15, .50), used=.8)
    d._found = calc_adjust.Outcome([found], {}, {}, 1)
    d._of = d._this()
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "type_set", type=link.types("beam")[0]["id"], params={
            "width": .25, "height": .80})))
    d._use(d._chosen())
    d.refresh()
    assert d._found is None
    assert h.now().read.beams[0].section.size == pytest.approx((.25, .80))
    d.close()


def test_the_window_finds_and_takes_them():
    from views.adjust_dialog import AdjustDialog
    h = house()
    h.app = QApplication.instance() or QApplication([])
    h.window = _Views(h.scene, h.history)
    d = AdjustDialog(h.window)
    d.show()
    d._sort("column", False)
    d._begin()
    _wait(h, lambda: d._work is None, 90)
    d.refresh()
    assert d._found is not None, d._told
    chosen = d._chosen()
    assert {z.kind for z in chosen} == {"beam", "slab"}
    d._tick((chosen[0].kind, chosen[0].pieces), False)
    assert len(d._chosen()) == len(chosen) - 1
    left = d._chosen()
    d._use(left)
    d.refresh()
    s = h.now()
    if left[0].kind == "slab":
        assert s.panels[0].slab.thickness == pytest.approx(left[0].then[0])
    d.close()


def test_a_column_no_method_reaches_goes_back_when_it_was_made_smaller():
    """As it was at first it stays; smaller, it does not pass."""
    made = calc_adjust.Case("column", "P1", (1,), (.25, .25), (.25, .25))
    used = {1: (calc_adjust.UNSURE, "Fire", False)}
    calc_adjust._read([made], used)
    assert made.used == 1.0 and calc_adjust.stepped(made, .75) is None
    made.size = (.20, .25)
    calc_adjust._read([made], used)
    made.was = (.25, .25)
    assert made.used > 1
    finder = calc_adjust.Adjusting.__new__(calc_adjust.Adjusting)
    finder.goal, finder._picks = .75, {}
    # To the size that passed, not to another.
    assert finder._next(made) == (.25, .25) and made.floor == (.20, .25)

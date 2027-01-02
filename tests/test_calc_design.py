# SPDX-License-Identifier: GPL-3.0-or-later
"""The beams and columns of a building given their bars (core/calc_design.py),
what is read back of them, what was changed by hand, the report
(core/calc_memo.py) and their windows (views/design_dialogs.py)."""
from __future__ import annotations

import copy
import itertools
import json
import time

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QComboBox, QTableWidget

from core import (bim_link, calc_beam_bars, calc_beams, calc_criteria, calc_design,
                  calc_lifts, calc_memo, calc_model, calc_store, form_code, rebar_check,
                  rebar_code)
from core import nbr6118 as code
from core.calc_checks import FAIL, FORCE, PASS, UNVERIFIED
from core.calc_design import BY_HAND, CALCULATED, Arming, Plan
from formats import igz
from tests.test_bim_phases import _named
from tests.test_calc_dialogs import _Views
from tests.test_calc_beams import solved
from tests.test_calc_model import House, room, solid
from tests.test_calc_run import _wait, keep
from tests.test_steel_code import real
from views import criteria_dialog, design_dialogs

pytestmark = [real, solved]


def two_rooms(link, level) -> dict:
    """Two storeys alike, with a beam that rests on two others."""
    beam = link.types("beam")[0]["id"]
    link.run("type_set", type=beam, params={"width": .19, "height": .45})
    for t in link.types("column"):
        link.run("type_set", type=t["id"], params={"section": {
            "Rectangular": {"width": .19, "depth": .30}}})
    out = {}
    for k in (1, 2):
        for n, (x, y) in enumerate(((0, 0), (4, 0), (8, 0), (0, 4), (4, 4),
                                    (8, 4))):
            out[f"c{n}{k}"] = link.run("column_create", position=(x, y),
                                       level=level[k - 1], height=3)["id"]
        for name, a, b in (("a", (0, 0), (8, 0)), ("b", (0, 4), (8, 4)), (
                "c", (0, 0), (0, 4)), ("d", (4, 0), (4, 4)), (
                    "e", (8, 0), (8, 4)), ("f", (4, 2), (8, 2))):
            out[f"{name}{k}"] = link.run(
                "beam_create", start=a, end=b, level=level[k],
                top_offset=0)["id"]
        out[f"s{k}"] = link.run("floor_create", boundary=(
            (0, 0), (8, 0), (8, 4), (0, 4)), level=level[k], structural=True,
            **solid(link, .10))["id"]
    return out


@pytest.fixture(scope="module")
def built():
    """The house worked out and with all its bars, for the tests that only
    look at it."""
    QApplication.instance() or QApplication([])
    h = House(two_rooms)
    keep(h)
    h.whole = calc_design.read(h.scene)
    h.plan = Arming(h.whole, h.whole.groups).work()
    h.run(calc_design.put(h.scene, h.whole, h.plan))
    h.whole = calc_design.read(h.scene)
    return h


def waited(d) -> None:
    """Until what a window works out beside it is there."""
    until = time.monotonic() + 60
    while d._working is not None:
        assert time.monotonic() < until
        QApplication.processEvents()
        time.sleep(.01)


def bad(found) -> list:
    return [(found.group.name, c.name, c.value, c.limit) for c in found.all
            if c.result == FAIL]


def test_every_beam_and_column_has_bars_that_pass(built):
    w = built.whole
    assert not built.plan.left and not built.plan.kept
    assert len(w.groups) == 12 + 6 + 2
    assert set(w.made.values()) == {CALCULATED}
    for g in w.groups:
        found = w.look(g)
        assert not bad(found)
        assert 0 < found.used <= 1.003
        assert set(found.checks) == set(g.pieces)
    # Read once for the bars there are.
    assert w.look(w.groups[0]) is w.look(w.groups[0])
    assert calc_design.read(built.scene) is w


def test_what_was_waiting_for_the_forces_is_answered(built):
    w = built.whole
    before = rebar_check.check(built.link, w.criteria)
    mine = {n for g in w.groups for n in g.pieces}
    assert all(any(c.result == FORCE for c in r.checks) for r in before
               if r.piece in mine)
    after = {r.piece: r for r in rebar_check.check(
        built.link, w.criteria, None, w.checks())}
    for n in mine:
        assert not [c.name for c in after[n].checks
                    if c.result in (FAIL, FORCE)]
    lap = [c for n in mine for c in after[n].checks
           if c.name == "Laps of the main bars"]
    assert lap and all(c.result == PASS for c in lap)


def test_what_is_read_back_is_what_was_worked_out(built):
    w = built.whole
    for g, d in built.plan.beams:
        back = calc_beam_bars.read_back(w.of_piece(g.pieces[0]).of, w.sets)
        assert len(back.bars) == len(d.bars)
        assert sum(b.count for b in back.bars) == sum(
            b.count for b in d.bars)
        assert back.kg == pytest.approx(d.kg, rel=.03)
        found = w.look(w.of_piece(g.pieces[0]))
        # The verdict is that of the bars it proposed.
        assert found.used == pytest.approx(d.verdict.worst.used, abs=.03)


def test_beams_alike_have_the_same_bars(built):
    by = {g.name: d for g, d in built.plan.beams}
    names = [g.name for g, _d in built.plan.beams]
    assert len(names) == 12
    first = [d for n, d in by.items() if n in ("V101", "V201")]
    a, b = ([(b.face, b.count, b.d, round(b.a, 2), round(b.b, 2))
             for b in d.bars] for d in first)
    assert a == b


def test_the_report_has_the_numbers_and_the_clauses(built):
    w = built.whole
    g = w.groups[0]
    text = calc_memo.beam(w.look(g).verdict, "N1")
    for part in ("17.2.2", "17.4.2.2", "17.3.5.2.1", "fyd", "VRd2", g.name):
        assert part in text
    g = next(g for g in w.groups if g.kind == "columns")
    text = calc_memo.column(g.name, w.look(g).lifts, w.storeys)
    for part in ("11.3.3.4.3", "15.8.2", "M1d,mín", "λ"):
        assert part in text


def test_the_report_is_kept_as_a_pdf(built, tmp_path):
    w = built.whole
    path = tmp_path / "a.pdf"
    calc_memo.saved(calc_memo.beam(w.look(w.groups[0]).verdict), str(path))
    assert path.read_bytes()[:4] == b"%PDF" and path.stat().st_size > 5000


# ---- what the user changes ---------------------------------------------------------------

@pytest.fixture
def house():
    app = QApplication.instance() or QApplication([])
    h = House(lambda link, level: room(link, level, **solid(link, .12)),
              (0, 3))
    h.app = app
    h.window = _Views(h.scene, h.history)
    keep(h)
    yield h
    for d in app.topLevelWidgets():
        if isinstance(d, design_dialogs.WholeDialog):
            d._dirty = False
            d.close()


def arm(h, groups=None, again=False) -> Plan:
    w = calc_design.read(h.scene)
    plan = Arming(w, groups or w.groups, again).work()
    if plan.beams or plan.columns:
        h.run(calc_design.put(h.scene, w, plan))
    return plan


def test_bars_changed_by_hand_or_locked_stay(house):
    h = house
    assert len(arm(h).beams) == 4
    n = h.ids["v0"]
    w = calc_design.read(h.scene)
    g = w.of_piece(n)
    d = calc_beam_bars.read_back(g.of, w.sets)
    next(b for b in d.bars if b.face == "low").count += 1
    h.run(calc_design.put(h.scene, w, Plan(beams=[(g, d)]), True))
    w = calc_design.read(h.scene)
    assert w.made[n] == BY_HAND and w.held(w.of_piece(n))
    # One locked too: the others are made again.
    h.run(calc_design.lock(h.scene, [h.ids["v1"]], True))
    plan = arm(h)
    assert {g.pieces[0] for g in plan.kept} == {h.ids["v0"], h.ids["v1"]}
    assert len(plan.beams) == 2
    # Asked for by name, it is made again, and is of the calculation.
    w = calc_design.read(h.scene)
    arm(h, [w.of_piece(n)], True)
    assert calc_design.read(h.scene).made[n] == CALCULATED
    # It is one step each time.
    h.history.undo()
    assert calc_design.read(h.scene).made[n] == BY_HAND


def test_other_criteria_ask_for_no_new_analysis(house):
    h = house
    arm(h)
    was = h.scene.calc_results
    crit = calc_criteria.of(h.scene)
    h.run(rebar_code.change(h.scene, calc_criteria.changed(
        crit, bars={"beam_main": [["CA-50", .016]]})[0]))
    w = calc_design.read(h.scene)
    assert w is not None and h.scene.calc_results is was
    # The bars that followed the criteria are still of the calculation.
    assert set(w.made.values()) == {CALCULATED}
    plan = arm(h)
    assert {b.d for _g, d in plan.beams for b in d.bars
            if b.face == "low"} == {.016}


def test_the_margin_of_the_engineer_asks_for_more(house):
    h = house
    kg = arm(h).kg
    crit = calc_criteria.of(h.scene)
    with pytest.raises(calc_criteria.Refused):
        calc_criteria.changed(crit, margin={"beam": .9})
    h.run(calc_criteria.keep(h.scene, calc_criteria.changed(
        crit, margin={"beam": 1.5, "column": 1.5})[0]))
    assert arm(h).kg > kg
    w = calc_design.read(h.scene)
    assert "1.5" in calc_memo.beam(w.look(w.groups[0]).verdict).replace(
        ",", ".")


def test_a_changed_structure_has_no_design_until_it_is_calculated(house):
    h = house
    assert calc_design.read(h.scene) is not None
    h.run(calc_model.keep_held(h.scene, "beams", h.ids["v0"],
                               **{"0": "hinged"}))
    assert calc_design.read(h.scene) is None


def test_saved_and_opened_the_bars_are_still_of_the_calculation(house,
                                                                tmp_path):
    from core.scene import Scene
    arm(house)
    igz.save_scene(house.scene, tmp_path / "a.igz")
    again = Scene()
    igz.load_into(again, tmp_path / "a.igz")
    assert not bim_link.of(again).asleep()
    w = calc_design.read(again)
    assert set(w.made.values()) == {CALCULATED}
    json.dumps(again.plugin_data[calc_store.KEY])


def test_a_beam_on_a_wall_hands_its_load_down():
    def make(link, level):
        out = room(link, level, **solid(link, .10))
        for c in ("c0", "c1"):
            link.run("elements_delete", ids=[out[c]])
        return out
    h = House(make, (0, 3))
    v = h.ids["v0"]
    assert "short-of" not in h.codes()
    h.run(calc_model.keep_held(h.scene, "beams", v, wall="turns"))
    s = h.now()
    line = next(ln for ln in s.lines if v in ln.pieces)
    assert set(line.nodes) <= s.propped and len(line.nodes) >= 9
    a = keep(h)
    low, high = a.on_walls()[line.name]
    assert 0 <= low < high
    # What the wall and the columns take is what weighs.
    whole = sum(a.foot(f, "rare")["most"][1][2] for f in a.feet())
    assert whole == pytest.approx(sum(sum(r[k] for k in calc_model.TABLE)
                                      for r in s.table), rel=.01)
    plan = arm(h)
    assert not plan.left
    w = calc_design.read(h.scene)
    found = w.look(w.of_piece(v))
    assert not bad(found) and found.group.of.wall
    assert line.name in calc_memo.beam(found.verdict)


def test_a_sloping_beam_has_its_bars_along_its_slope():
    def make(link, level):
        out = {}
        for n, (x, z) in enumerate(((0, 3), (6, 4))):
            out[f"c{n}"] = link.run("column_create", position=(x, 0),
                                    level=level[0], height=3)["id"]
            link.run("element_set", id=out[f"c{n}"], params={
                "top": "Unconnected", "height": float(z)})
        beam = link.types("beam")[0]["id"]
        link.run("type_set", type=beam, params={"width": .19, "height": .40})
        out["v"] = link.run("beam_create", start=(0, 0), end=(6, 0),
                            level=level[1], top_offset=0)["id"]
        link.run("element_set", id=out["v"], params={"end_offset": 1.0})
        return out
    h = House(make, (0, 3))
    keep(h)
    w = calc_design.read(h.scene)
    g = w.of_piece(h.ids["v"])
    assert g.of.length == pytest.approx(37 ** .5, abs=1e-3)
    arm(h, [g])
    w = calc_design.read(h.scene)
    found = w.look(w.of_piece(h.ids["v"]))
    assert not bad(found)
    m = w.members.all[h.ids["v"]]
    assert m.rise == pytest.approx(1 / 6) and not m.why
    for r in found.verdict.rods:
        assert .03 < r.z < .37
    report = next(r for r in rebar_check.check(
        h.link, w.criteria, None, w.checks()) if r.piece == h.ids["v"])
    assert not [c.name for c in report.checks if c.result in (FAIL, FORCE)]


# ---- the windows ---------------------------------------------------------------------------

def test_the_window_designs_all(house):
    d = design_dialogs.DesignDialog(house.window)
    d.show()
    assert d._table.rowCount() == 9
    d.begin(None)
    _wait(house, lambda: d._work is None, 60)
    d.refresh()
    # All of it passes, some with more section than it needs.
    assert set(d._tone.values()) <= {design_dialogs.TONES[k] for k in (
        PASS, design_dialogs.SPARE)}
    assert "9" in d._head.text()
    d.begin([d.whole.groups[0]])
    d._cancel()
    _wait(house, lambda: d._work is None, 60)


def test_a_beam_is_changed_in_its_window(house):
    arm(house)
    d = design_dialogs.BeamDialog(house.window)
    d.show()
    g = d._group()
    was = copy.deepcopy(d._design.bars)
    k = next(i for i, b in enumerate(d._design.bars) if b.face == "low")
    d._pick_bar(k)
    d.refresh()
    # Cut short it does not pass, and the way back is one step.
    b = d._design.bars[k]
    d._ends(k, b.a + 1.2, b.b)
    assert "Bottom steel" in {c.name for c in d._verdict.fails}
    assert d._dirty
    d._back()
    assert not d._dirty and d._design.bars == was
    # Dragged: many moves are one change.
    for x in (.2, .4, .6):
        d._dragged(k, b.a + x, b.b)
    d._dragged(-1, 0, 0)
    assert len(d._past) == 1 and d._design.bars[k].a == pytest.approx(
        b.a + .6)
    d._back()
    # Split and joined again.
    d._split(k)
    assert len(d._design.bars) == len(was) + 1
    d._join(k, d._next_to(k))
    assert d._design.bars[k].b == pytest.approx(was[k].b)
    d._set(k, count=was[k].count + 1)
    assert d._put() and not d._dirty
    w = calc_design.read(house.scene)
    assert w.made[g.pieces[0]] == BY_HAND
    d.refresh()
    d._propose()
    waited(d)
    assert set(d._three) == {"least", "plain", "best"}
    d.refresh()
    d._take(d._three["plain"])
    assert not calc_beam_bars.short(d._design)


def test_the_bars_of_a_beam_are_given_to_those_like_it(house):
    arm(house)
    d = design_dialogs.BeamDialog(house.window)
    d.show()
    like = d._alike()
    assert like
    k = next(i for i, b in enumerate(d._design.bars) if b.face == "low")
    d._set(k, count=5)
    d._copy(like)
    w = calc_design.read(house.scene)
    for g in like:
        back = calc_beam_bars.read_back(w.of_piece(g.pieces[0]).of, w.sets)
        assert any(b.count == 5 for b in back.bars)


def test_the_columns_in_their_window(house):
    arm(house)
    d = design_dialogs.ColumnsDialog(house.window)
    d.show()
    waited(d)
    d.refresh()
    assert len(d.findChildren(QTableWidget)) >= 3
    # The four are alike, and what is shown serves them all.
    assert [len(rows) for rows in d._groups()] == [4]
    arms = next(iter(d._arms.values()))
    assert len(arms) > 3
    some = d._groups()[0]
    d._take(some, arms[2])
    w = calc_design.read(house.scene)
    for g, _f in some:
        (_lift, got, checks), = w.look(w.of_piece(g.pieces[0])).lifts
        assert len(got[0]) == arms[2].many
        assert not any(c.result == FAIL for c in checks)


def test_the_sizes_of_the_work_are_compared(house):
    d = design_dialogs.StandardDialog(house.window)
    d.show()
    d._begin()
    _wait(house, lambda: not d._left and d._work is None, 90)
    assert len(d._tried) == 7
    d.refresh()
    costs = [r["cost"] for _b, r in d._tried if not r["left"]]
    assert costs == sorted(costs)
    d._take(d._tried[0][0])
    kept = calc_criteria.of(house.scene)["standard"]["beam"]
    assert kept["sizes"] == len(d._tried[0][0])


def test_how_it_is_designed_is_said_in_the_criteria(house):
    d = criteria_dialog.CriteriaDialog(house.window)
    d.show()
    d.change(design={"model": 2})
    d.refresh()
    d.change(design={"angle": 35.0})
    d.refresh()
    kept = calc_criteria.of(house.scene)["design"]
    assert (kept["model"], kept["angle"], kept["near"]) == (2, 35.0, True)
    d.change(design={"angle": 20.0})
    assert calc_criteria.of(house.scene)["design"]["angle"] == 35.0
    assert d.wrong.text()
    d.tabs.setCurrentIndex([f for _t, f in d._pages].index("design"))
    assert _named(d, QComboBox, "Shear of the beams")
    d.close()


def test_the_report_in_its_window(house):
    arm(house)
    d = design_dialogs.MemoDialog(house.window)
    d.show()
    assert "NBR 6118:2023, Table 11.3" in d._html
    d.of(next(g.key for g in d.whole.groups if g.kind == "beams"))
    assert "17.2.2" in d._html
    d.of(next(g.key for g in d.whole.groups if g.kind == "columns"))
    assert "11.3.3.4.3" in d._html


# ---- what a review found ---------------------------------------------------------------------

def test_a_locked_beam_is_never_made_again(house):
    arm(house)
    w = calc_design.read(house.scene)
    g = next(g for g in w.groups if g.name == "V102")
    house.run(calc_design.lock(house.scene, g.pieces, True))
    w = calc_design.read(house.scene)
    g = next(g for g in w.groups if g.name == "V102")
    plan = Arming(w, [g], True).work()
    assert plan.kept == [g] and not plan.beams
    d = design_dialogs.BeamDialog(house.window)
    d.show()
    for name in ("V101", "V103"):
        d.go(next(q.key for q in d._lines() if q.name == name))
        assert g.key not in [o.key for o in d._alike()]
    # What is put in the others leaves the lock as it was.
    other = next(q for q in w.groups if q.name == "V101")
    house.run(calc_design.put(house.scene, w, Arming(w, [other], True).work()))
    assert set(g.pieces) <= calc_design.read(house.scene).locked


def test_what_was_changed_waits_for_the_new_forces(house):
    arm(house)
    d = design_dialogs.BeamDialog(house.window)
    d.show()
    d._set(0, count=5)
    before = float(d._verdict.run.m.max())
    house.run(calc_criteria.keep(house.scene, calc_criteria.changed(
        d.criteria, margin={**d.criteria["margin"], "beam": 1.5})[0]))
    d.refresh()
    assert d._dirty and d._design.bars[0].count == 5
    assert float(d._verdict.run.m.max()) == pytest.approx(1.5 * before)
    # The structure changes: the bars wait, and are not put meanwhile.
    house.run(bim_link.BimCommand(lambda link, _s: link.run(
        "elements_move", ids=[d._group().pieces[0]], delta=[0, .1])))
    d.refresh()
    assert d.whole is None and d._design.bars[0].count == 5
    assert d._put() is False
    d._dirty = False


def test_a_piece_that_was_not_verified_is_not_shown_as_right(house):
    arm(house)
    w = calc_design.read(house.scene)
    for g in w.groups:
        w.look(g)
    d = design_dialogs.DesignDialog(house.window)
    d.show()
    g, found = next(r for r in d._rows if r[0].kind == "columns")
    n = g.pieces[0]
    found.checks[n] = [calc_design._none("λ")]
    d.refresh()
    assert d._tone[n] == design_dialogs.TONES[UNVERIFIED]
    assert "1" in d._head.text()


def test_the_lap_is_that_of_the_storey_it_goes_into(built):
    """The bars of a lift are lapped as far as those of the next one are
    pulled at its foot."""
    from core import calc_lifts
    w = built.whole
    g = next(g for g in w.groups if g.kind == "columns")
    low, high = w.look(g).lifts
    part = calc_lifts.pulled(high[0], high[1][0], high[1][1])
    rows = {r.piece: r for r in rebar_check.check(
        built.link, w.criteria, None, w.checks())}
    lap = next(c for c in rows[high[0].piece].checks
               if c.name == "Laps of the main bars")
    assert lap.result == PASS
    assert part == 0 or lap.value >= lap.limit - 1e-3


def test_laps_where_the_column_above_is_smaller():
    """25 × 60 under 19 × 30, pushed by the wind: what goes up is lapped as
    far as the bars above are pulled; and one lift given other bars by itself
    keeps it so."""
    from core import calc_lifts, calc_wind

    def make(link, level):
        base = link.types("column")[0]["id"]
        kinds = []
        for name, w, d in (("low", .25, .60), ("high", .19, .30)):
            t = link.run("type_duplicate", type=base, name=name)["id"]
            link.run("type_set", type=t, params={"section": {
                "Rectangular": {"width": w, "depth": d}}})
            kinds.append(t)
        beam = link.types("beam")[0]["id"]
        link.run("type_set", type=beam, params={"width": .19, "height": .50})
        for k in range(4):
            for x in (0, 5):
                for y in (0, 5):
                    link.run("column_create", position=(x, y), type=kinds[
                        k // 2], level=level[k], height=3)
            for a, b in (((0, 0), (5, 0)), ((0, 5), (5, 5)), ((0, 0), (0, 5)),
                         ((5, 0), (5, 5))):
                link.run("beam_create", start=a, end=b, level=level[k + 1],
                         top_offset=0)
            link.run("floor_create", boundary=((0, 0), (5, 0), (5, 5),
                                               (0, 5)), level=level[k + 1],
                     structural=True, **solid(link, .12))
    h = House(make, (0, 3, 6, 9, 12))
    h.run(calc_wind.keep(h.scene, "wind", speed=45))
    keep(h)
    w = calc_design.read(h.scene)
    groups = [g for g in w.groups if g.kind == "columns"]
    h.run(calc_design.put(h.scene, w, Arming(w, groups).work()))

    def laps(w) -> list:
        mine = {n for g in w.groups if g.kind == "columns" for n in g.pieces}
        return [c for r in rebar_check.check(h.link, w.criteria, None,
                                             w.checks())
                if r.piece in mine for c in r.checks
                if c.name == "Laps of the main bars"]
    w = calc_design.read(h.scene)
    assert laps(w) and all(c.result == PASS for c in laps(w))
    g = next(g for g in w.groups if g.kind == "columns")
    low = g.of[0]
    arm_ = calc_lifts.options(low, w.criteria)[0]
    h.run(calc_design.put(h.scene, w, Plan(columns=[(g, [(low, arm_)])]),
                          True))
    assert all(c.result == PASS for c in laps(calc_design.read(h.scene)))


# ---- what the criteria say of the bars of the columns -------------------------------------------

def _columns(h, kinds=("columns",), **column):
    """The columns armed again by those criteria, and what there is of them:
    nothing fails, neither by the forces nor by the detailing."""
    c = calc_criteria.changed(calc_criteria.of(h.scene), column=column)[0]
    h.run(calc_criteria.keep(h.scene, c))
    w = calc_design.read(h.scene)
    h.run(calc_design.put(h.scene, w, Arming(w, [
        g for g in w.groups if g.kind in kinds], True).work()))
    w = calc_design.read(h.scene)
    bad = [(r.name, x.name) for r in rebar_check.check(h.link, w.criteria)
           for x in r.checks if r.kind == "column" and x.result == FAIL]
    assert not bad, bad
    assert not [x for g in w.groups if g.kind in kinds
                for x in w.look(g).all if x.result == FAIL]
    return w


def _sets(w, piece) -> dict:
    out: dict = {}
    for s in w.sets.get(piece, ()):
        key = s.set.get("partition") or next(iter(s.set["layout"]))
        out.setdefault((key, s.set.get("part")), []).append(s)
    return out


@pytest.fixture(scope="module")
def tall():
    """The two rooms on columns of 20 x 80."""
    def make(link, level):
        out = two_rooms(link, level)
        for t in link.types("column"):
            link.run("type_set", type=t["id"], params={"section": {
                "Rectangular": {"width": .20, "depth": .80}}})
        return out
    h = House(make)
    keep(h)
    return h


def test_the_bars_between_the_corners_may_be_thinner(tall):
    """By hand: 4 of 16 and 4 of 10; they come back from the model as they
    were given, and lap into the lift above."""
    w = calc_design.read(tall.scene)
    g = next(g for g in w.groups if g.kind == "columns")
    arm, checks = calc_lifts.by_hand(g.of[0], w.criteria, calc_lifts.Arm(
        "CA-50", .016, (2, 4), ("CA-60", .005), .12, thin=.010))
    assert arm.text() == "4 ø 16 + 4 ø 10"
    assert arm.area == pytest.approx(4 * code.area(.016) + 4 * code.area(.010))
    tall.run(calc_design.put(tall.scene, w, Plan(columns=[(g, [
        (k, arm) for k in g.of])]), True))
    w = calc_design.read(tall.scene)
    for lift, got, _c in w.look(g).lifts:
        back = calc_lifts.as_arm(lift, got)
        assert (back.d, back.thin, back.count) == (.016, .010, (2, 4))
        sets = _sets(w, lift.piece)
        assert len(sets["Longitudinal", "Corners"][0].bars) == 4
        assert len(sets["Longitudinal", "Between"][0].bars) == 4
    low = w.sets[g.of[0].piece]
    assert all(max(b.points[:, 2].max() for b in s.bars) > 3.2 for s in low
               if "Longitudinal" in s.set["layout"])


def test_a_stirrup_of_the_users_comes_back(tall):
    """A loop round four bars and a tie, put besides, are still there when
    only the distance between them is changed."""
    w = calc_design.read(tall.scene)
    g = next(g for g in w.groups if g.kind == "columns")
    some = next(c for c in itertools.combinations(range(10), 2) if np.ptp(
        calc_lifts.stands(g.of[0], calc_lifts.Arm("CA-50", .016, (2, 5)))[
            list(c), :2], axis=0).tolist()[1] < 1e-6 and min(c) > 3)
    free = ((0, 1, 4, 7), tuple(some))
    arm = calc_lifts.by_hand(g.of[0], w.criteria, calc_lifts.Arm(
        "CA-50", .016, (2, 5), ("CA-50", .0063), .12, free=free))[0]
    tall.run(calc_design.put(tall.scene, w, Plan(columns=[(g, [
        (k, arm) for k in g.of])]), True))
    w = calc_design.read(tall.scene)
    g = next(g for g in w.groups if g.kind == "columns")
    lift, got, _c = w.look(g).lifts[0]
    back = calc_lifts.as_arm(lift, got, w.bars(lift.piece))
    assert len(back.free) == 2
    again = calc_lifts.shaped(lift, back, w.criteria["column"])
    for a, b in zip(sorted(again, key=lambda s: s.long), sorted(
            arm.shapes, key=lambda s: s.long)):
        assert a.long == pytest.approx(b.long, abs=3e-3)
    assert len(again) == len(arm.shapes)


def test_what_goes_round_the_bars_of_a_column(tall):
    usual = calc_criteria.SUGGESTED["column"]["ties"]
    w = _columns(tall, apart=.30, ties={**usual, "over": True, "form": "S"})
    g = next(g for g in w.groups if g.kind == "columns")
    sets = _sets(w, g.of[0].piece)
    heights = {round(b.points[:, 2].mean(), 2) for s in sets["hoop", None]
               for b in s.bars}
    assert len(sets["hoop", None][0].bars) == 2 * len(heights)
    # Nearer to one another at the ends of the lift.
    w = _columns(tall, apart=0, ties=usual, dense={"long": .5, "apart": .08})
    sets = _sets(w, g.of[0].piece)
    z = sorted({round(float(b.points[1, 2]), 3) for b in sets[
        "hoop", None][0].bars})
    gaps = np.diff(z)
    assert gaps[:5].max() < .081 and gaps[-5:].max() < .081 \
        and gaps.max() > .10
    _columns(tall, dense={"long": 0, "apart": 0})


def test_bars_that_go_on_through_two_lifts(tall):
    """Two lifts of 3 m with the bars of the lower one and no lap."""
    w = _columns(tall, join=6.2)
    g = next(g for g in w.groups if g.kind == "columns")
    low, high = g.of
    assert ("Longitudinal", None) not in _sets(w, high.piece)
    assert max(b.points[:, 2].max() for s in _sets(w, low.piece)[
        "Longitudinal", None] for b in s.bars) == pytest.approx(
            6 - .025, abs=.02)
    (_l, a, _c), (_h, b, _d) = w.look(g).lifts
    assert len(a[0]) == len(b[0])
    # The upper one by hand: the lower bars stop at its foot again.
    arm = calc_lifts.by_hand(high, w.criteria, calc_lifts.Arm(
        "CA-50", .016, (2, 4), ("CA-60", .005), .15))[0]
    tall.run(calc_design.put(tall.scene, w, Plan(columns=[(g, [
        (high, arm)])]), True))
    w = calc_design.read(tall.scene)
    assert high.piece not in w.lent
    (_l, a, _c), (_h, b, _d) = w.look(g).lifts
    assert len(b[0]) == 8 and max(
        q.points[:, 2].max() for s in _sets(w, low.piece)[
            "Longitudinal", None] for q in s.bars) < 4.2
    # No longer than a bar may be.
    w = _columns(tall, join=6.2, long=5.0)
    assert not w.lent
    w = _columns(tall, join=0, long=0.0)
    assert ("Longitudinal", None) in _sets(w, high.piece)


def test_columns_with_the_same_bars_by_the_word_of_the_user(tall):
    w = calc_design.read(tall.scene)
    stacks = [g for g in w.groups if g.kind == "columns"][:3]
    tall.run(calc_design.group(tall.scene, w, stacks))
    w = calc_design.read(tall.scene)
    assert w.beside(stacks[0]) == stacks
    both = calc_lifts.together([g.of[0] for g in stacks])
    assert len(both.n) == sum(len(g.of[0].n) for g in stacks)
    w = _columns(tall)
    arms = {calc_lifts.as_arm(*w.look(g).lifts[0][:2]).text() for g in stacks}
    assert len(arms) == 1
    # Looked over, till its bars change.
    pieces = stacks[0].pieces
    tall.run(calc_design.reviewed(tall.scene, pieces, True))
    assert set(pieces) <= calc_design.read(tall.scene).looked
    tall.run(calc_design.group(tall.scene, w, [stacks[0]]))
    w = calc_design.read(tall.scene)
    assert w.beside(stacks[0]) == [stacks[0]] and len(w.beside(stacks[1])) == 2
    k = stacks[0].of[0]
    arm = calc_lifts.by_hand(k, w.criteria, calc_lifts.Arm(
        "CA-50", .020, (2, 5), ("CA-60", .005), .15))[0]
    tall.run(calc_design.put(tall.scene, w, Plan(columns=[(stacks[0], [
        (k, arm)])]), True))
    assert k.piece not in calc_design.read(tall.scene).looked


def test_starter_bars_with_no_foundation_and_those_that_are_the_column(tall):
    from core import bim_link, calc_columns
    feet = [tall.ids[f"c{n}1"] for n in range(6)]
    tall.run(calc_columns.hold(tall.scene, feet, stub=.5))
    keep(tall)
    w = _columns(tall)
    (starter,), = [_sets(w, feet[0])["starter", None]]
    assert min(b.points[:, 2].min() for b in starter.bars) > -.5
    tall.run(calc_columns.hold(tall.scene, feet, stub=None))

    def pads(link, _scene):
        kind = link.run("footing_type_create", width=1.2, length=1.6,
                        thickness=.45)["type"]
        link.run("footings_under_columns", columns=feet, type=kind)
    tall.run(bim_link.BimCommand(pads))
    tall.run(calc_criteria.keep_values(tall.scene, "soil", pressure=300))
    keep(tall)
    w = _columns(tall, ("columns", "footings"), short=True, starter={
        "whole": True, "bend": .20, "hoops": "three", "d": .005,
        "apart": .20})
    foot = next(g for g in w.groups if g.kind == "footings")
    sets = _sets(w, foot.pieces[0])
    assert len(sets["ring", None][0].bars) == 3
    assert sets["starter", None][0].bars[0].points[:, 2].max() > 3.2
    lent = foot.of.posts[0].piece
    assert ("Longitudinal", None) not in _sets(w, lent) and w.lent[lent]
    # And through the two lifts, which were one.
    w = _columns(tall, ("columns", "footings"), join=6.2)
    top = _sets(w, foot.pieces[0])["starter", None][0].bars[0].points[:, 2]
    assert top.max() == pytest.approx(6 - .025, abs=.02)
    g = next(g for g in w.groups if g.kind == "columns" and lent in g.pieces)
    assert {k.piece for k in g.of} <= set(w.lent)
    # The first by hand: the foundation has starter bars that lap again.
    arm = calc_lifts.by_hand(g.of[0], w.criteria, calc_lifts.Arm(
        "CA-50", .016, (2, 4), ("CA-60", .005), .15))[0]
    tall.run(calc_design.put(tall.scene, w, Plan(columns=[(g, [
        (g.of[0], arm)])]), True))
    w = calc_design.read(tall.scene)
    assert lent not in w.lent
    top = _sets(w, foot.pieces[0])["starter", None][0].bars[0].points[:, 2]
    assert top.max() < 1.5


# ---- the bars of a beam by hand -----------------------------------------------------------------

@pytest.fixture(scope="module")
def rooms():
    """The two rooms, whose beams go over two spans, with a window."""
    h = House(two_rooms)
    keep(h)
    h.window = _Views(h.scene, h.history)
    return h


def _beam_window(h):
    """The window of a beam of two spans, with its bars."""
    w = calc_design.read(h.scene)
    g = next(g for g in w.groups if g.kind == "beams" and g.of is not None
             and len(g.of.spans) == 2)
    d = design_dialogs.BeamDialog(h.window)
    d.go(g.key)
    return d, g


def test_what_is_put_in_a_beam_comes_back(rooms):
    """A clip at the end support, two stirrups side by side and ties: in the
    model and read again as they were."""
    arm(rooms)
    d, g = _beam_window(rooms)
    d._add("clip")
    clip = d._design.bars[-1]
    d._set(len(d._design.bars) - 1, count=2)
    d._loop(0, group=2)
    low = next(i for i, b in enumerate(d._design.bars) if b.face == "low")
    d._set(low, count=3)
    d._tie_all(True)
    want = d._design
    kg, ties = want.kg, len(want.ties)
    assert ties and d._put()
    w = calc_design.read(rooms.scene)
    back = calc_beam_bars.read_back(w.of_piece(g.pieces[0]).of, w.sets)
    got = next(b for b in back.bars if b.face == "clip")
    assert (got.count, got.d) == (2, clip.d) and got.a == pytest.approx(
        clip.a, abs=.002) and got.b == pytest.approx(clip.b, abs=.002)
    assert sorted(q.group for q in back.loops)[-1] == 2
    assert len(back.loops) == len(want.loops)
    assert len(back.ties) == ties and back.kg == pytest.approx(kg, rel=.02)
    # What is verified of the model is what was verified in the window.
    there = calc_beams.bars_in(w.of_piece(g.pieces[0]).of, w.sets)
    mine = calc_beam_bars.rods_of(g.of, want.bars, want.t)
    assert len(there[0]) == len(mine)
    assert len(there[1]) == len(calc_beam_bars.hoops_of(
        g.of, want.loops))


def test_bars_are_cut_joined_and_taken_to_the_other_spans(rooms):
    arm(rooms)
    d, g = _beam_window(rooms)
    run = g.of
    d._design.bars = [b for b in d._design.bars if b.face != "low"] + [
        calc_beam_bars.Bars("low", "CA-50", .010, 3, 0.0, 6.0)]
    i = len(d._design.bars) - 1
    d._cut_at = ((i, 0.0, 6.0), 2.0, .60, "before")
    d._split(i)
    a, b = d._design.bars[i:i + 2]
    assert (a.b, b.a) == (2.0, 1.4)
    d._cut_at = (None, 0, 0, "middle")
    d._join(i, i + 1, 2)
    three = sorted((b.count, round(b.b - b.a, 2)) for b in d._design.bars
                   if b.face == "low")
    assert three == [(1, 2.0), (1, 4.6), (2, 6.0)]
    # Skin bars, and the stirrups of the first span in the second.
    d._add("sides")
    assert d._design.bars[-1].face == "sides"
    first, second = run.spans
    d._design.loops = [calc_beam_bars.Loops(
        "CA-60", .005, 2, .10, first.low + .05, first.high - .05, 1.2)]
    d._design.bars.append(calc_beam_bars.Bars(
        "low", "CA-50", .010, 1, first.low + .5, first.high - .5, base=False))
    d._as_this(len(d._design.bars) - 1, "loops")
    assert len(d._design.loops) == 2
    d._as_this(len(d._design.bars) - 1, "low")
    more = [b for b in d._design.bars if b.face == "low" and not b.base
            and b.a > second.low]
    assert more and more[-1].a == pytest.approx(second.low + .5 * (
        second.high - second.low) / (first.high - first.low), abs=.01)


def test_what_moved_is_designed_again_by_itself(house):
    arm(house)
    w = calc_design.read(house.scene)
    beams = [g for g in w.groups if g.kind == "beams"]
    assert not any(w.moved(g) for g in beams)
    was = beams[0].of.m
    beams[0].of.m = was * 1.2
    try:
        assert [g for g in beams if w.moved(g)] == [beams[0]]
        d = design_dialogs.DesignDialog(house.window)
        d._kinds, d._rows = "moved", [(g, None) for g in beams]
        assert [g for g, _f in d._shown()] == [beams[0]]
        # Of bars made before it was kept nothing is known: they are shown.
        kept = w.designed.pop(str(beams[1].pieces[0]))
        assert w.moved(beams[1]) and w.unknown(beams[1]) \
            and not w.unknown(beams[0])
        w.designed[str(beams[1].pieces[0])] = kept
    finally:
        beams[0].of.m = was


def test_what_every_kind_was_designed_for_is_kept():
    """Columns, beams and a floor of joists: nothing has moved once they have
    their bars, and all of them are known."""
    def make(link, level):
        return room(link, level, type=form_code.slab_type(
            link, "clay", form_code.sizes_of("clay")))
    h = House(make)
    keep(h)
    arm(h)
    w = calc_design.read(h.scene)
    seen = {g.kind for g in w.groups if any(w.marks.get(n)
                                            for n in g.pieces)}
    assert "slabs" in seen and "beams" in seen
    for g in w.groups:
        assert not w.moved(g), g.name
        if g.kind != "steel" and g.of is not None:
            assert calc_design.forces(g), g.name

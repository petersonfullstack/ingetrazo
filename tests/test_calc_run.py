# SPDX-License-Identifier: GPL-3.0-or-later
"""The structure worked out (core/calc_run.py), what came of it read piece by
piece (core/calc_answer.py), columns storey by storey (core/calc_columns.py)
and their windows (views/result_dialogs.py, views/calc_diagram.py)."""
from __future__ import annotations

import math
import time

import numpy as np
import pytest
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QLabel, QTableWidget

from core import (bim_link, calc_answer, calc_columns, calc_criteria,
                  calc_engine, calc_loads, calc_model, calc_run, calc_store,
                  calc_wind, combinations, form_code, presize)
from core.calc_answer import MY, N, UX, VZ, Answer
from core.calc_store import SetResultsCommand
from core.scene import Scene
from formats import igz
from tests.test_calc_dialogs import _Views
from tests.test_calc_model import ROOM, House, room, solid
from tests.test_steel_code import real
from views import calc_diagram, load_dialogs, result_dialogs

pytestmark = [real, pytest.mark.skipif(
    calc_engine.find_calc() is None, reason="the analysis is not installed")]


def worked(s, run=None):
    """What a calculation ends in, and all it said on the way."""
    run = run or calc_run.Run(s)
    run.start()
    run.join(60)
    said = []
    while not run.events.empty():
        said.append(run.events.get())
    return said


def results(s):
    last = worked(s)[-1]
    assert last[0] == "done", last
    return last[1]


def keep(h) -> Answer:
    """Worked out and kept in the document."""
    s = h.now()
    made = results(s)
    assert h.history.execute(SetResultsCommand(made))
    return Answer(s, made)


def frame(link, level) -> dict:
    """Two spans of a beam on three columns, a cantilever past the last, two
    storeys, the second beam drawn from right to left."""
    out = {}
    for k in (1, 2):
        for n, x in enumerate((0, 6, 11)):
            out[f"c{n}{k}"] = link.run(
                "column_create", position=(x, 0), level=level[k - 1],
                height=3)["id"]
        out[f"a{k}"] = link.run("beam_create", start=(0, 0), end=(6, 0),
                                level=level[k], top_offset=0)["id"]
        out[f"b{k}"] = link.run("beam_create", start=(12.5, 0), end=(6, 0),
                                level=level[k], top_offset=0)["id"]
    return out


def tall(link, level) -> dict:
    """A room under a slab, its columns drawn whole through three storeys,
    the one in the middle with beams along two sides alone."""
    out = {}
    for n, p in enumerate(ROOM):
        out[f"c{n}"] = link.run("column_create", position=p, level=level[0],
                                height=9, top_level=level[3])["id"]
        for k in (1, 2, 3):
            if k != 2 or n in (1, 3):
                out[f"v{n}{k}"] = link.run(
                    "beam_create", start=p, end=ROOM[(n + 1) % 4],
                    level=level[k], top_offset=0)["id"]
    out["s"] = link.run("floor_create", boundary=ROOM, level=level[3],
                        structural=True, **solid(link, .10))["id"]
    return out


# ---- the calculation -------------------------------------------------------------------

def test_what_goes_in_comes_out_and_every_piece_is_told():
    h = House(room, (0, 3))
    s = h.now()
    said = worked(s)
    assert said[-1][0] == "done"
    made = said[-1][1]
    assert made.mark == calc_run.mark(s)
    for put, back in made.summary["sums"].values():
        assert back == pytest.approx(put, rel=1e-4) and put > 0
    assert sum(v[0] for v in made.summary["sums"].values()) == pytest.approx(
        sum(sum(r[k] for k in calc_model.TABLE) for r in s.table), rel=1e-4)
    told = [e[1]["name"] for e in said if e[0] == "piece"]
    assert sorted(told) == sorted([ln.name for ln in s.lines] + [
        k.name for k in s.stacks] + [p.name for p in s.panels])
    # It can be read before the pieces are done.
    kinds = [e[0] for e in said]
    assert kinds.index("answer") < kinds.index("piece")
    # What comes down each column adds up to the loads.
    a = Answer(s, made)
    whole = sum(f["f"][:, 2].sum() for f in a.feet())
    assert whole == pytest.approx(sum(
        v[0] for v in made.summary["sums"].values()), rel=1e-4)


def test_the_forces_along_a_line_by_statics():
    h = House(frame)
    s = h.now()
    a = Answer(s, results(s))
    line = next(ln for ln in s.lines if ln.storey == "p1")
    of = a.line(line)
    own = a.summed(of, "case:own")
    assert [round(u, 3) for u, _n in of.marks] == [0, 6, 11]
    assert [n for _u, n in of.marks] == ["P1", "P2", "P3"]
    assert [x[2] for x in of.spans] == [True, True, False]
    assert of.x[0] == pytest.approx(0, abs=.2) and np.all(np.diff(of.x)
                                                          > -1e-4)
    # The last beam runs the other way and reads on all the same: its tip is
    # free, its root has qL²/2 and qL.
    q = s.bars[line.bars[0]].weight
    root = np.flatnonzero((of.x >= 11 - 1e-6) & (of.bar == of.bar[-1]))
    x = of.x[root]
    assert own[root[-1], MY] == pytest.approx(0, abs=.02)
    assert own[root, MY] == pytest.approx(-q * (12.5 - x) ** 2 / 2, abs=.03)
    assert own[root, VZ] == pytest.approx(q * (12.5 - x), abs=.03)
    # Between columns: half the difference of the shears is the load, and
    # the shear is how the moment climbs.
    first = np.flatnonzero(of.x <= 6 + 1e-6)[:-1]
    first = first[of.x[first] < 6 - 1e-6]
    x = of.x[first]
    fall = np.polyfit(x, own[first, VZ], 1)[0]
    assert fall == pytest.approx(-q, rel=1e-3)
    bend = np.polyfit(x, own[first, MY], 2)
    assert bend[0] == pytest.approx(-q / 2, rel=1e-3)
    assert bend[1] == pytest.approx(own[first[0], VZ] + q * x[0], abs=.05)
    spans = a.spans(of)
    assert spans[0]["bottom"].value > 0 > spans[0]["top"][1].value
    assert spans[2]["both"] is False
    # Each span has its own shear at a support, not that of its neighbour.
    tip = a.spans(of)[2]
    assert abs(tip["shear"].value) == pytest.approx(1.4 * q * 1.5, rel=.02)
    ends = own[of.within(0, 6)][[0, -1], VZ]
    assert ends[0] > 0 > ends[1]
    assert ends[0] - ends[1] == pytest.approx(q * 6, rel=.05)


def test_combinations_add_up_and_the_envelope_holds_them():
    h = House(room, (0, 3))
    s = h.now()
    a = Answer(s, results(s))
    of = a.line(s.lines[0])
    found, _rows = a.combos("ultimate")
    for c in found:
        want = sum(k * a.summed(of, f"case:{i}")
                   for i, k in c.factors.items())
        assert a.summed(of, f"combo:ultimate:{c.id}") == pytest.approx(want)
    low, high, i, j = a.envelope(of, MY)
    all_ = np.stack([a.summed(of, f"combo:ultimate:{c.id}")[:, MY]
                     for c in found])
    assert low == pytest.approx(all_.min(0))
    assert high == pytest.approx(all_.max(0))
    assert all_[i, np.arange(len(i))] == pytest.approx(low)
    # Also with the permanent loads at 1.0.
    assert any(set(c.factors.values()) == {1.0} for c in found)
    assert {c.kind for c in a.combos("rare")[0]} == {"rare"}
    # What columns take of the use of many floors.
    s.cases = [combinations.replace(c, less=.6) if c.nature == "use" else c
               for c in s.cases]
    a = Answer(s, results(s))
    whole, less = (a.combos("rare", False, k)[1] for k in (False, True))
    use = [k for k, i in enumerate(a.order) if i != "own"]
    assert less[:, use] == pytest.approx(whole[:, use] * .6)


def test_a_joist_floor_by_hand():
    def make(link, level):
        out = room(link, level, slab=False)
        kind = form_code.slab_type(link, "clay", {})
        out["s"] = link.run("floor_create", boundary=ROOM, level=level[1],
                            structural=True, type=kind, span=0.0)["id"]
        return out
    h = House(make, (0, 3))
    s = h.now()
    a = Answer(s, results(s))
    p = s.panels[0]
    assert p.angle is not None
    got = a.panel(p, "rare")
    # Joists of 4 m, free at their ends: qL²/8 and qL/2 on a metre.
    load = sum(r[k] for r in s.table for k in ("own", "finish", "use")
               ) - sum(b.weight * math.dist(
                   s.nodes[b.i], s.nodes[b.j]) for b in s.bars.values())
    q = load / p.area.area
    assert got["bottom"][1] == pytest.approx(q * 16 / 8, rel=.03)
    assert got["shear"][1] == pytest.approx(q * 4 / 2, rel=.03)
    assert a.under(p, "rare").value > 0


def test_cancelled_it_leaves_nothing_and_stops_the_engine():
    h = House(room, (0, 3))
    run = calc_run.Run(h.now())
    told = run._tell

    def tell(*event):
        told(*event)
        if event[0] == "step" and event[1] == "solve" and event[2] > .5:
            run.stop()                    # in the middle of it
    run._tell = tell
    said = worked(None, run)
    assert said[-1] == ("stopped",)
    assert not any(e[0] == "done" for e in said)
    assert not run._calc.alive


def test_what_it_will_not_take_is_said_with_its_piece():
    h = House(room, (0, 3))
    s = h.now()
    s.model["supports"] = []
    last = worked(s)[-1]
    assert last[0] == "wrong" and last[2]
    s = calc_model.build(h.link, h.scene, calc_criteria.of(h.scene))
    s.table[0]["use"] += 30
    last = worked(s)[-1]
    assert last[0] == "wrong" and "N1" in last[1]


def test_changed_it_is_out_of_date_and_says_what_changed():
    h = House(frame)
    keep(h)
    assert calc_run.state(h.scene, h.now()) == "current"
    assert not calc_run.changed(h.now(), h.scene.calc_results)
    a1 = h.ids["a1"]
    h.run(presize.apply([presize.Size("beam", "", (a1,), (.15, .4),
                                      (.15, .55), "")]))
    assert calc_run.state(h.scene, h.now()) == "stale"
    assert calc_run.changed(h.now(), h.scene.calc_results) == {a1}
    h.history.undo()
    assert calc_run.state(h.scene, h.now()) == "current"
    h.run(calc_model.keep_held(h.scene, "beams", a1, **{"0": "hinged"}))
    assert calc_run.changed(h.now(), h.scene.calc_results) == {a1}
    h.history.undo()
    # Undone as any step, what was there before is back.
    before = h.scene.calc_results
    h.run(calc_criteria.keep(h.scene, calc_criteria.changed(
        calc_criteria.of(h.scene), built="once")[0]))
    assert calc_run.state(h.scene, h.now()) == "stale"
    assert not calc_run.changed(h.now(), before)


def test_saved_and_opened_it_is_still_up_to_date(tmp_path):
    h = House(room, (0, 3))
    keep(h)
    igz.save_scene(h.scene, tmp_path / "a.igz")
    again = Scene()
    igz.load_into(again, tmp_path / "a.igz")
    assert not bim_link.of(again).asleep()
    s = calc_model.now(again)
    assert calc_run.state(again, s) == "current"
    s, answer, late = result_dialogs.answer_of(again)
    assert not late and answer.line(s.lines[0]).x[-1] > 3.9


@pytest.mark.parametrize("held", ("column", "beam"))
def test_a_beam_goes_on_a_little_off_its_axis(held):
    """Of two widths and flush on one face, the axes of its two parts are 3 cm
    off: it is one beam all the same, on a column and on a beam across."""
    def make(off):
        def made(link, level):
            for x in (0, 5, 10) if held == "column" else (0, 10):
                for y in (0, 4):
                    link.run("column_create", position=(x, y),
                             level=level[0], height=3)
            for y, o in ((0, off), (4, 0)):
                for a, b, v in ((0, 5, y), (5, 10, y + o)):
                    link.run("beam_create", start=(a, v), end=(b, v),
                             level=level[1], top_offset=0)
            for x in (0, 5, 10):
                link.run("beam_create", start=(x, 0), end=(x, 4),
                         level=level[1], top_offset=0)
        return made

    def read(off):
        a = keep(House(make(off), (0, 3)))
        line = next(ln for ln in a.s.lines if len(ln.pieces) == 2 and abs(
            a.s.nodes[ln.nodes[0]][1]) < .1)
        assert len(line.nodes) == len(line.bars) + 1
        of = a.line(line)
        v = a.summed(of, "case:own")
        return [float(np.interp(x, of.x, v[:, MY])) for x in (
            0, 2.5, 4.9, 5.1, 7.5, 10)]
    assert read(.03) == pytest.approx(read(0), abs=.25)


# ---- floor by floor ----------------------------------------------------------------------

def test_built_floor_by_floor_a_floor_is_laid_level():
    h = House(room, (0, 3, 6, 9))
    # Three storeys of the same room.
    h.run(bim_link.BimCommand(
        lambda link, _s: [room(link, [lv["id"] for lv in link.levels()], k=k)
                          for k in (2, 3)]))
    s = h.now()
    assert {m["stage"] for m in s.model["members"]} == {0, 1, 2}
    sets = s.model["analyses"][0]["sets"]
    assert [x["id"] for x in sets if x.get("staged")] == ["own"]
    a = Answer(s, results(s))
    stack = s.stacks[0]
    top = a.summed(a.stack(stack), "case:own")[-1, UX]
    down = [f["f"][a.order.index("own"), 2] for f in a.feet()]
    h.run(calc_criteria.keep(h.scene, calc_criteria.changed(
        calc_criteria.of(h.scene), built="once")[0]))
    s = h.now()
    assert not any(x.get("staged") for x in
                   s.model["analyses"][0]["sets"])
    b = Answer(s, results(s))
    whole = b.summed(b.stack(s.stacks[0]), "case:own")[-1, UX]
    # The top goes down by its own floor's weight alone: about half.
    assert 0 > top > .75 * whole
    assert sum(down) == pytest.approx(sum(
        f["f"][b.order.index("own"), 2] for f in b.feet()), rel=1e-5)


def test_what_hangs_is_taken_as_built_at_once():
    def make(link, level):
        out = room(link, level, k=2, slab=False)
        for n, p in enumerate(ROOM):      # down to the ground
            out[f"g{n}"] = link.run("column_create", position=p,
                                    level=level[0], height=3)["id"]
        out["x"] = link.run("beam_create", start=(0, 3), end=(4, 3),
                            level=level[2], top_offset=0)["id"]
        out["hung"] = link.run("column_create", position=(2, 3),
                               level=level[1], height=3)["id"]
        out["low"] = link.run("beam_create", start=(1, 3), end=(3, 3),
                              level=level[1], top_offset=0)["id"]
        return out
    h = House(make)
    s = h.now()
    assert not [p for p in s.problems if p.weight == "stops"], s.problems
    made = results(s)
    assert made.summary["notes"]
    put, back = made.summary["sums"]["own"]
    assert put == pytest.approx(back, rel=1e-4)


# ---- columns, storey by storey ---------------------------------------------------------------

def test_buckling_lengths_by_hand():
    h = House(tall, (0, 3, 6, 9))
    s = h.now()
    got = calc_columns.buckling(s, h.scene)
    stack = next(k for k in s.stacks if h.ids["c1"] in k.pieces)
    low, middle, high = sorted(
        (b for b in s.bars.values() if b.piece in stack.pieces),
        key=lambda b: s.nodes[b.i][2])
    deep = s.bars[s.lines[0].bars[0]].section.size[1]
    side = low.section.size[0]
    # From the foundation: the lesser of the clear height plus the side and
    # of the height to the axis of the beam (NBR 6118, 15.6).
    assert got[low.id][0].length == pytest.approx(
        min(3 - deep + side, 3 - deep / 2))
    assert got[low.id][0].slender == pytest.approx(
        got[low.id][0].length * math.sqrt(12) / side, rel=1e-6)
    # The second storey has no beam along one of its sides, nor a slab.
    ways = sorted(got[middle.id], key=lambda w: w.length)
    assert ways[0].length == pytest.approx(min(3 - deep + side, 3.0))
    assert ways[1].length == pytest.approx(min(6 - deep + side, 6.0))
    assert ways[1] == max(got[high.id], key=lambda w: w.length)
    # As the user says, over the height between axes.
    h.run(calc_columns.hold(h.scene, stack.pieces, length=[.7, None]))
    own = calc_columns.buckling(h.now(), h.scene)[low.id][0]
    assert own.why == "user"
    assert own.length == pytest.approx(.7 * (3 - deep / 2))
    # Those of the criteria, for the columns that have none of their own.
    new, _ = calc_criteria.changed(calc_criteria.of(h.scene), beta={
        "concrete": [1.5, 0.0]})
    h.run(calc_criteria.keep(h.scene, new))
    got = calc_columns.buckling(h.now(), h.scene)
    assert got[low.id][0].length == pytest.approx(own.length)
    other = next(b for b in s.bars.values() if b.kind == "column"
                 and b.piece not in stack.pieces)
    assert got[other.id][0].why == "user" and got[other.id][1].why != "user"


def test_a_free_top_is_twice_as_long():
    def make(link, level):
        out = room(link, level, slab=False)
        out["post"] = link.run("column_create", position=(0, 0),
                               level=level[1], height=1.2)["id"]
        return out
    h = House(make, (0, 3))
    s = h.now()
    bar = next(b for b in s.bars.values() if b.piece == h.ids["post"])
    deep = s.bars[s.lines[0].bars[0]].section.size[1]
    for way in calc_columns.buckling(s, h.scene)[bar.id]:
        assert way.why == "free"
        assert way.length == pytest.approx(2 * (1.2 + deep / 2))


def test_one_column_for_each_storey():
    h = House(tall, (0, 3, 6, 9))
    c0 = h.ids["c0"]
    before = {k: v for k, v in calc_columns.buckling(
        h.now(), h.scene).items()}
    h.run(calc_columns.hold(h.scene, [c0], top=.5, length=[1.0, .8]))
    assert calc_columns.long_ones(h.now())[c0] == [0, 3, 6, 9]
    h.run(calc_columns.one_each(h.now(), h.scene))
    s = h.now()
    assert not calc_columns.long_ones(s) and not h.codes()
    assert calc_columns.one_each(s, h.scene) is None
    stack = next(k for k in s.stacks if c0 in k.pieces)
    zs = {c.id: c.z for c in s.read.columns}
    assert [zs[n] for n in stack.pieces] == [(0, 3), (3, 6), (6, 9)]
    held = calc_store.section(h.scene, "restraints")["columns"]
    assert "top" not in held[str(c0)] and held[str(stack.pieces[-1])][
        "top"] == .5
    assert all(held[str(n)]["length"] == [1.0, .8] for n in stack.pieces)
    assert len(calc_columns.buckling(s, h.scene)) == len(before)
    # A level raised takes them along.
    h.history.undo()
    assert calc_columns.long_ones(h.now())[c0] == [0, 3, 6, 9]


@pytest.mark.parametrize("turn, keep, face", [
    (0, "left", lambda c: c.outline().bounds[0]),
    (0, "right", lambda c: c.outline().bounds[2]),
    (90, "low", lambda c: c.outline().bounds[1]),
    (90, "left", lambda c: c.outline().bounds[0]),
    (30, "middle", lambda c: c.at[0]),
    (0, "high-right", lambda c: c.outline().bounds[2:])])
def test_a_thinner_column_keeps_its_face(turn, keep, face):
    def make(link, level):
        out = {"c": link.run("column_create", position=(1, 1),
                             level=level[0], height=3, rotation=turn)["id"]}
        out.update(room(link, level))
        return out
    h = House(make, (0, 3))
    c = h.ids["c"]
    h.run(calc_columns.resized(h.now(), {c: (.30, .50)}, "middle"))
    column = next(q for q in h.now().read.columns if q.id == c)
    assert column.section.size == (.30, .50) and column.at == (1, 1)
    was = face(column)
    h.run(calc_columns.resized(h.now(), {c: (.20, .30)}, keep))
    column = next(q for q in h.now().read.columns if q.id == c)
    assert column.section.size == (.20, .30)
    assert face(column) == pytest.approx(was, abs=1e-6)


def test_the_ends_of_a_column_held_in_part():
    h = House(frame)
    s = h.now()
    top = h.ids["c02"]

    def at_top(s):
        a = Answer(s, results(s))
        stack = next(k for k in s.stacks if top in k.pieces)
        return abs(a.summed(a.stack(stack), "case:own")[-1, MY]), abs(
            a.summed(a.stack(stack), "case:own")[-1, calc_answer.MZ])
    whole = max(at_top(s))
    h.run(calc_columns.hold(h.scene, [top], top=.5))
    half = max(at_top(h.now()))
    h.run(calc_columns.hold(h.scene, [top], top=0.0))
    assert max(at_top(h.now())) == pytest.approx(0, abs=1e-3)
    assert .2 * whole < half < .9 * whole
    h.run(calc_columns.hold(h.scene, [top], top=None))
    assert not calc_store.section(h.scene, "restraints")


def test_a_column_begins_lower():
    h = House(room, (0, 3))
    c = h.ids["c0"]
    ids = [h.ids[f"c{n}"] for n in range(4)]
    h.run(calc_columns.lowered(h.now(), ids, -1.5))
    s = h.now()
    assert next(q.z for q in s.read.columns if q.id == c) == (-1.5, 3)
    assert not h.codes()


# ---- the windows ----------------------------------------------------------------------------------

@pytest.fixture
def house():
    app = QApplication.instance() or QApplication([])
    h = House(room)
    h.app = app
    h.window = _Views(h.scene, h.history)
    yield h
    for w in app.topLevelWidgets():
        # Not those another file left: one of them may ask before it goes.
        if isinstance(w, load_dialogs.ModelDialog) and w._window is h.window:
            w.close()


def _wait(h, of, most=20.0) -> None:
    end = time.monotonic() + most
    while not of():
        assert time.monotonic() < end, "it takes too long"
        h.app.processEvents()
        time.sleep(.005)
    for _k in range(5):
        h.app.processEvents()
        time.sleep(.01)


def test_the_window_works_it_out_and_shows_each_piece(house):
    d = result_dialogs.CalculateDialog(house.window)
    d.show()
    assert d._table.rowCount() == 0
    d.begin()
    assert d.run is not None
    _wait(house, lambda: d.run is None)
    s = house.now()
    assert house.scene.calc_results.mark == calc_run.mark(s)
    assert d.state == "current"
    assert d._table.rowCount() == len(s.lines) + len(s.stacks) + len(
        s.panels)
    assert set(house.scene.calc_shown.lines[0][1:]) >= {3.0}
    # Changed, all of it is out of date and the one that changed says so.
    v0 = house.ids["v0"]
    house.run(presize.apply([presize.Size("beam", "", (v0,), (.15, .4),
                                          (.15, .5), "")]))
    d.refresh()
    assert d.state == "stale" and d._changed == {v0}
    said = {d._table.item(r, 0).text(): d._table.item(r, 3).text()
            for r in range(d._table.rowCount())}
    name = s.names()[v0]
    assert said[name] == "It changed"
    assert {v for k, v in said.items() if k != name} == {"Out of date"}
    d.close()
    assert house.scene.calc_shown is None


def test_cancelled_in_the_window_the_last_one_stays(house):
    d = result_dialogs.CalculateDialog(house.window)
    d.begin()
    _wait(house, lambda: d.run is None)
    kept = house.scene.calc_results
    d.begin()
    d._cancel()
    _wait(house, lambda: d.run is None)
    assert house.scene.calc_results is kept
    assert d._table.rowCount() == len(kept.summary["pieces"])
    assert "Cancelled" in d._head.text()
    # Closed in the middle, the engine goes too.
    d.show()
    d.begin()
    run = d.run
    d.close()
    run.join(10)
    assert not run.is_alive() and house.scene.calc_results is kept


def test_the_forces_are_shown_by_piece_and_by_combination(house):
    d = result_dialogs.ResultsDialog(house.window)
    assert d.answer is None               # nothing yet, and it says so
    d.close()
    keep(house)
    d = result_dialogs.ResultsDialog(house.window)
    for page in range(5):
        d.tabs.setCurrentIndex(page)
        assert any(t.rowCount() for t in d.tabs.widget(
            page).findChildren(QTableWidget)), page
    d.tabs.setCurrentIndex(0)
    view = d.tabs.widget(0).findChild(calc_diagram.DiagramView)
    assert len(view.curves) == 2 and len(view.whose) == 2
    assert house.scene.calc_shown.lines
    found = d.answer.combos("ultimate")[0]
    d._which = f"combo:ultimate:{found[-1].id}"
    d.refresh()
    assert len(d.tabs.widget(0).findChild(
        calc_diagram.DiagramView).curves) == 1
    for what in calc_diagram.BEAM:
        d._what["beams"] = what
        d.refresh()
    row = house.scene.calc_results.summary["pieces"]
    column = next(r for r in row if r["kind"] == "columns")
    d.go(column)
    assert d.tabs.currentIndex() == 1 and d._stack == column["name"]
    for what in calc_diagram.COLUMN:
        d._what["columns"] = what
        d.refresh()
    d._over = False
    d.refresh()
    assert house.scene.calc_shown is None
    # Out of date it still shows what it was, and says so.
    house.run(presize.apply([presize.Size(
        "beam", "", (house.ids["v0"],), (.15, .4), (.15, .5), "")]))
    d.refresh()
    assert d.late and d.answer is not None
    assert any("Out of date" in w.text() for w in d.findChildren(QLabel))


def test_the_diagrams_are_drawn_over_the_model(house):
    a = keep(house)
    s = house.now()

    def project(p):
        p = np.asarray(p)
        return (50 + 40 * p[:, 0] + 20 * p[:, 1], 300 - 40 * p[:, 2]
                - 10 * p[:, 1], np.ones(len(p), bool))
    for what, upright in (("moment", False), ("movement", False),
                          ("axial", True), ("moment-z", True)):
        for which in (None, "case:own"):
            shown = calc_diagram.over_model(s, a, "p1", what, which,
                                            "ultimate", upright)
            assert shown.lines, what
            image = QImage(400, 320, QImage.Format_RGB32)
            image.fill(0xffffff)
            painter = QPainter(image)
            shown.paint(painter, project)
            painter.end()
            assert any(image.pixel(x, y) != 0xffffffff
                       for x in range(0, 400, 3) for y in range(0, 320, 3))
    # The curve of a beam begins and ends where the beam does.
    of = a.line(s.lines[0])
    at = calc_diagram._places_of(s, of, False)
    b = s.bars[s.lines[0].bars[0]]
    assert min(math.dist(at[0], s.nodes[n]) for n in (b.i, b.j)) < .2


def test_the_structure_as_it_moves():
    """What meets at a node goes the same way, whichever way each bar and
    each column is turned; and as far down as the table says."""
    def make(link, level):
        out = room(link, level, **solid(link, .12))
        link.run("column_create", position=(4, 9), level=level[0], height=3,
                 rotation=30)
        link.run("beam_create", start=(4, 9), end=(4, 6), level=level[1],
                 top_offset=0)
        link.run("beam_create", start=(4, 9), end=(0, 6), level=level[1],
                 top_offset=0)
        return out
    h = House(make, (0, 3))
    h.run(calc_wind.keep(h.scene, "wind", speed=45))
    a = keep(h)
    s = h.now()
    ups = {m["id"]: m.get("up") for m in s.model["members"]}
    wind = next(i for i in a.order if i.startswith("wind"))
    for case in ("own", wind):
        k, at = a.order.index(case), {}
        for b in s.bars.values():
            p, q = np.array(s.nodes[b.i]), np.array(s.nodes[b.j])
            _x, f = a.bar(b.id)
            d = f[k][:, 6:9] @ calc_diagram._axes(
                (q - p) / np.linalg.norm(q - p), ups.get(b.id))
            for n, v in ((b.i, d[0]), (b.j, d[-1])):
                at.setdefault(n, []).append(v)
        most = max(np.abs(v).max() for rows in at.values() for v in rows)
        for rows in at.values():
            assert np.ptp(np.array(rows), 0).max() < .02 * most  # rigid ends
        assert most > 1e-5
    shown, times, moved = calc_diagram.deformed(s, a, "case:own")
    st = s.storeys[-1]
    (found, rows) = a.combos("rare")
    down = a.storey_down(st, "rare")
    got = calc_diagram.deformed(s, a, f"combo:rare:{down[2]}")[2][st.key]
    assert got[0] == pytest.approx(down[0], rel=1e-3)
    assert len(shown.lines) == 3 and times > 1
    assert str(int(times))[0] in "125"
    twice = calc_diagram.deformed(s, a, "case:own", 2 * times)[0]
    (still, *_m), (_n, *_o), (bars, *_r) = shown.lines
    (_s, *_t), (_u, *_v), (more, *_w) = twice.lines
    assert more[0, 0] - still[0, 0] == pytest.approx(
        2 * (bars[0, 0] - still[0, 0]), abs=1e-6)


def test_diagrams_by_sign_two_at_once_and_to_a_scale(house):
    a = keep(house)
    s = house.now()
    full = calc_diagram.over_model(s, a, "p1", "moment", "case:own",
                                   "ultimate")
    half = calc_diagram.over_model(s, a, "p1", "moment", "case:own",
                                   "ultimate", signs={"+"})
    low = [np.concatenate([r.reshape(-1, 3) for r, _i, _w in x.lines])
           for x in (full, half)]
    top = max(s.nodes[b.i][2] for b in s.bars.values() if b.storey == "p1"
              and b.kind == "beam")
    # What is pulled under is drawn under it; over it there is nothing left.
    assert low[0][:, 2].max() > top + .01 >= low[1][:, 2].max()
    assert low[1][:, 2].min() == pytest.approx(low[0][:, 2].min())
    of = [a.line(ln) for ln in s.lines if ln.storey == "p1"]
    most = max(a.summed(x, "case:own")[:, 4].max() for x in of)
    fixed = calc_diagram.over_model(s, a, "p1", "moment", "case:own",
                                    "ultimate", metre=.02)
    deep = np.concatenate([r.reshape(-1, 3) for r, _i, _w in fixed.lines])
    assert top - deep[:, 2].min() == pytest.approx(.02 * most, rel=.02)
    d = result_dialogs.ResultsDialog(house.window)
    d._also = "shear"
    d._signs = {"+"}
    d.refresh()
    views = d.tabs.widget(0).findChildren(calc_diagram.DiagramView)
    assert [v.what for v in views] == ["moment", "shear"]
    assert all(c.min() >= 0 for v in views for c in v.curves)
    d.tabs.setCurrentIndex(5)
    assert house.scene.calc_shown.lines and d._pages[5][1] == "deformed"
    d.close()


def test_columns_are_changed_together_in_the_window():
    QApplication.instance() or QApplication([])
    h = House(tall, (0, 3, 6, 9))
    window = _Views(h.scene, h.history)
    d = load_dialogs.StructureDialog(window)
    d.tabs.setCurrentIndex(3)
    d._one_each()
    s = h.now()
    assert not calc_columns.long_ones(s)
    d.refresh()
    d._stacks = [s.stacks[0].name, s.stacks[1].name]
    d.refresh()
    alike = d._alike()
    assert {len(v) for v in alike.values()} == {2} and len(alike) == 3
    storey = list(alike)[-1]
    edit = next(e for e in d.tabs.widget(3).findChildren(
        load_dialogs.QLineEdit) if e.accessibleName() == "Depth")
    edit.setText("35")
    edit.editingFinished.emit()           # of the first row, the uppermost
    s = h.now()
    sizes = {c.id: c.section.size[1] for c in s.read.columns}
    assert sum(v == .35 for v in sizes.values()) == 2
    assert all(sizes[n] == .35 for n in alike[storey])
    d.close()


def test_axial_forces_grow_down_the_stack():
    h = House(frame)
    s = h.now()
    a = Answer(s, results(s))
    low, high = (a.lift(k) for k in a.lifts(s.stacks[1]))
    f = [a.summed(k, "case:own")[:, N] for k in (low, high)]
    assert f[0].max() < f[1].min() < 0
    rows = a.worst(low)
    assert {r["end"] for r in rows} == {"foot", "top"}
    most = min((r for r in rows if r["end"] == "foot"),
               key=lambda r: r["f"][N])
    assert "most" in most["why"]


# ---- what an independent review found -------------------------------------------------------

def test_a_factor_changed_changes_the_greatest_forces(house):
    def own(gamma) -> None:
        house.run(calc_loads.put_case(house.scene, {
            "id": "k", "name": "Machine", "nature": "use", "sort": "home",
            "gamma": gamma}))
    own(1.4)
    house.run(calc_loads.put_item(house.scene, {
        "kind": "area", "name": "M", "level": "n1", "value": 6.0,
        "case": "k", "points": [list(p) for p in ROOM]}))
    keep(house)
    d = result_dialogs.CalculateDialog(house.window)
    was = {r["name"]: r["worst"]["axial"][0] for r in d._rows
           if r["kind"] == "columns"}
    own(3.0)                              # nothing to solve again
    d.refresh()
    assert d.state == "current"
    now = {r["name"]: r["worst"]["axial"][0] for r in d._rows
           if r["kind"] == "columns"}
    # 36 kN of it on each of the four.
    for name, n in was.items():
        assert now[name] == pytest.approx(n - 1.6 * 36, rel=.02)
    s, answer, late = result_dialogs.answer_of(house.scene)
    assert not late and now == {
        r["name"]: r["worst"]["axial"][0] for r in calc_run.pieces(s, answer)
        if r["kind"] == "columns"}
    d.close()


def test_one_side_changed_leaves_the_other_and_what_it_cannot(house):
    ids = [house.ids[f"c{n}"] for n in range(4)]
    house.run(calc_columns.resized(house.now(), {
        ids[0]: (.20, .20), ids[1]: (.30, .60)}, "middle"))
    d = load_dialogs.StructureDialog(house.window)
    s = house.now()
    d._stacks = [k.name for k in s.stacks if set(k.pieces) & set(ids[:2])]
    d.tabs.setCurrentIndex(3)
    d.refresh()
    edit = next(e for e in d.tabs.widget(3).findChildren(
        load_dialogs.QLineEdit) if e.accessibleName() == "Depth")
    edit.setText("35")
    edit.editingFinished.emit()
    sizes = {c.id: c.section.size for c in house.now().read.columns}
    assert sizes[ids[0]] == (.20, .35) and sizes[ids[1]] == (.30, .35)
    assert calc_columns.sized(house.now(), house.link, ids[0]) == (.20, .35)
    d.close()


def test_a_column_drawn_whole_is_not_resized():
    h = House(tall, (0, 3, 6, 9))
    assert calc_columns.sized(h.now(), h.link, h.ids["c0"]) is None


def test_joists_that_cantilever_go_down_at_their_tips():
    def make(link, level):
        out = room(link, level, slab=False)
        ring = ((0, 0), (5.5, 0), (5.5, 6), (0, 6))
        out["s"] = link.run("floor_create", boundary=ring, level=level[1],
                            structural=True, type=form_code.slab_type(
                                link, "clay", {}), span=0.0)["id"]
        return out
    h = House(make, (0, 3))
    h.run(calc_model.keep_held(h.scene, "slabs", h.ids["s"],
                               cantilever=True))
    s = h.now()
    a = Answer(s, results(s))
    past = next(p for p in s.panels if p.rooted)
    _found, rows = a.combos("rare")
    off = 0.0
    for bar, _band in past.ribs:
        u = rows @ a.bar(bar.id)[1][:, :, calc_answer.UZ]
        off = max(off, np.abs(u[:, 0] - u[:, -1]).max())
    assert set(past.rooted.values()) <= {0, 1} and off > .002
    assert a.under(past, "rare").value == pytest.approx(off, rel=1e-3)
    # And the storey goes down as much as what goes down the most in it.
    st = s.storeys[0]
    assert a.storey_down(st, "rare")[0] == pytest.approx(max(
        -(rows @ a.bar(b.id)[1][:, :, calc_answer.UZ]).min()
        for b in s.bars.values() if b.kind != "column"), rel=1e-3)


def test_a_storey_without_a_slab_goes_down_in_its_beams():
    h = House(frame)
    s = h.now()
    a = Answer(s, results(s))
    down, _at, _whose = a.storey_down(s.storeys[0], "rare")
    line = next(k for k in s.lines if k.storey == "p1")
    most = max(x["sag"].value for x in a.spans(a.line(line), "rare"))
    assert down >= .95 * most > 1e-5


def _post(turned: bool, beams):
    """A column of 20 x 50 through two storeys, the upper one turned a
    quarter, with ``beams`` on the first floor and both ways on the second."""
    def make(link, level):
        kind = presize._sized(link, "column", link.run(
            "column_create", position=(20, 20), level=level[0],
            height=3)["id"] and link.types("column")[0]["id"], (.2, .5))
        out = {}
        for k in (1, 2):
            for name, p in (("p", (0, 0)), ("x", (5, 0)), ("y", (0, 5))):
                out[name + str(k)] = link.run(
                    "column_create", position=p, level=level[k - 1],
                    height=3, type=kind, rotation=90 if turned and k == 2
                    else 0)["id"]
        for k, ends in ((1, beams), (2, ((5, 0), (0, 5)))):
            for n, end in enumerate(ends):
                out[f"b{k}{n}"] = link.run(
                    "beam_create", start=(0, 0), end=end, level=level[k],
                    top_offset=0)["id"]
        return out
    return House(make)


def test_buckling_follows_the_way_in_space_of_a_turned_column():
    h = _post(True, ((5, 0),))
    s = h.now()
    got = calc_columns.buckling(s, h.scene)
    low, high = calc_columns.lifts_of(s)[next(
        k.name for k in s.stacks if h.ids["p1"] in k.pieces)]
    deep = s.bars[s.lines[0].bars[0]].section.size[1]
    # Along y nothing holds it at the first floor: across the depth (50) of
    # the lower one, which is the width (20) of the upper one.
    assert got[low.id][0].height == pytest.approx(3 - deep / 2)
    assert got[low.id][1].height == pytest.approx(6 - deep / 2)
    assert got[high.id][0].height == pytest.approx(6 - deep / 2)
    assert got[high.id][1].height == pytest.approx(3.0)
    assert got[high.id][0].length == pytest.approx(
        min(6 - deep + .2, 6 - deep / 2))
    assert got[high.id][0].slender > calc_columns.SLENDER


def test_a_cantilever_does_not_hold_the_top_of_its_column():
    def make(link, level):
        return {"c": link.run("column_create", position=(0, 0),
                              level=level[0], height=3)["id"],
                "b": link.run("beam_create", start=(0, 0), end=(2, 0),
                              level=level[1], top_offset=0)["id"]}
    h = House(make, (0, 3))
    s = h.now()
    ways = next(iter(calc_columns.buckling(s, h.scene).values()))
    assert {w.why for w in ways} == {"free"}
    assert all(w.length == pytest.approx(6) for w in ways)


def test_two_beams_a_hand_apart_make_no_lift():
    def make(link, level):
        out = {"c": link.run("column_create", position=(0, 0),
                             level=level[0], height=6,
                             top_level=level[2])["id"]}
        for n, (p, z) in enumerate((((4, 0), 0), ((0, 4), -.45),
                                    ((-4, 0), 0))):
            out[f"c{n}"] = link.run("column_create", position=p,
                                    level=level[0], height=3)["id"]
            out[f"b{n}"] = link.run("beam_create", start=(0, 0), end=p,
                                    level=level[1], top_offset=z)["id"]
        for n, p in enumerate(((4, 0), (0, 4))):
            out[f"u{n}"] = link.run("column_create", position=p,
                                    level=level[1], height=3)["id"]
            out[f"t{n}"] = link.run("beam_create", start=(0, 0), end=p,
                                    level=level[2], top_offset=0)["id"]
        return out
    h = House(make)
    s = h.now()
    for ways in calc_columns.buckling(s, h.scene).values():
        assert all(w.length > 0 and w.slender > 0 for w in ways)
    for zs in calc_columns.long_ones(s).values():
        assert all(b - a >= calc_columns.SHORT for a, b in zip(zs, zs[1:]))
    if calc_columns.long_ones(s):
        h.run(calc_columns.one_each(s, h.scene))
        assert all(c.z[1] - c.z[0] > .5 for c in h.now().read.columns)
        assert not calc_columns.long_ones(h.now())


def test_a_foundation_takes_what_the_column_pushes():
    def make(link, level):
        return {"c": link.run("column_create", position=(0, 0),
                              level=level[0], height=3)["id"],
                "b": link.run("beam_create", start=(0, 0), end=(3, 0),
                              level=level[1], top_offset=0)["id"]}
    h = House(make, (0, 3))
    s = h.now()
    a = Answer(s, results(s))
    f = a.feet()[0]["f"][a.order.index("own")]
    q = s.bars[s.lines[0].bars[0]].weight
    # The weight past the column on +x turns it that way: about +y.
    assert f[2] > 0
    assert f[4] == pytest.approx(q * 9 / 2, rel=.02)


def test_open_windows_follow_a_new_calculation(house):
    d = result_dialogs.ResultsDialog(house.window)
    c = result_dialogs.CalculateDialog(house.window)
    assert d.answer is None and c.state == "none"
    keep(house)
    for w in (d, c):
        assert w._now() != w._state       # seen the next time it looks
        w.refresh()
    assert d.answer is not None and c.state == "current"
    house.history.undo()
    assert c._now() != c._state
    c.refresh()
    assert c.state == "none"
    d.close()
    c.close()


def test_the_forces_of_a_calculation_cancelled_go_with_it(house):
    s = house.now()
    made = results(s)
    house.link.working = (made, s)
    d = result_dialogs.ResultsDialog(house.window)
    assert d.answer is not None and not d.late
    house.run(presize.apply([presize.Size(
        "beam", "", (house.ids["v0"],), (.15, .4), (.15, .7), "")]))
    d.refresh()
    assert d.late
    house.link.working = None             # cancelled
    assert d._now() != d._state
    d.refresh()
    assert d.answer is None
    d.close()


def test_it_ends_in_its_own_document(house):
    d = result_dialogs.CalculateDialog(house.window)
    d.show()
    d.begin()
    other = House(room, (0, 3))
    front = house.window.viewport.scene, house.window.viewport.history
    house.window.viewport.scene = other.scene
    house.window.viewport.history = other.history
    _wait(house, lambda: d.run is None)
    assert house.scene.calc_results is not None
    assert other.scene.calc_results is None
    house.window.viewport.scene, house.window.viewport.history = front
    d.close()


def test_only_the_page_looked_at_is_filled(house):
    keep(house)
    d = result_dialogs.ResultsDialog(house.window)
    assert d._stale == {1, 2, 3, 4, 5, 6}
    d.tabs.setCurrentIndex(3)
    assert d._stale == {1, 2, 4, 5, 6}
    # What is selected in the model fills nothing again.
    house.scene.selection.clear()
    assert d._now() == d._state
    house.scene.selection.add(next(iter(house.link.shown.values())).group)
    assert d._now() == d._state
    d.close()


def test_a_window_is_opened_once(house):
    from views.calc_dialogs import opened
    one = opened(house.window, result_dialogs.CalculateDialog)
    assert opened(house.window, result_dialogs.CalculateDialog) is one
    one.close()


def test_an_overhang_that_rises_adds_nothing_to_the_sag():
    def make(link, level):
        out = {}
        for i in range(3):
            for j in range(3):
                out[f"c{i}{j}"] = link.run(
                    "column_create", position=(1 + 5 * i, 1 + 5 * j),
                    level=level[0], height=3)["id"]
        out["s"] = link.run("floor_create", boundary=(
            (0, 0), (12, 0), (12, 12), (0, 12)), level=level[1],
            structural=True, **solid(link, .18))["id"]
        return out
    h = House(make, (0, 3))
    s = h.now()
    a = Answer(s, results(s))
    p = s.panels[0]
    _found, rows = a.combos("rare")
    u = rows @ a.down
    held = u[:, [int(np.linalg.norm(a.points - np.array((
        x, y, 3.0)), axis=1).argmin()) for x in (1, 6, 11)
        for y in (1, 6, 11)]].max()
    assert a.under(p, "rare").value == pytest.approx(held - u.min(),
                                                     rel=1e-3)


def test_the_foundation_goes_down_with_its_column():
    def make(link, level):
        out = room(link, level)
        kind = link.run("footing_type_create", width=1.0, length=1.0,
                        thickness=.4)["type"]
        out["f"] = link.run("footings_under_columns", columns=[
            out[f"c{n}"] for n in range(4)], type=kind)["created"]
        return out
    h = House(make, (0, 3))
    tops = {g.id: g.top for g in h.now().read.ground}
    assert len(tops) == 4
    step = calc_columns.lowered(h.now(), [h.ids["c0"]], -1.5)
    assert not step.stay
    h.run(step)
    s = h.now()
    moved = {g.id: g.top - tops[g.id] for g in s.read.ground}
    assert sorted(round(v, 3) for v in moved.values()) == [-1.5, 0, 0, 0]
    assert "no-foundation" not in {p.code for p in s.problems}


def test_one_each_keeps_what_is_said_of_the_column():
    h = House(tall, (0, 3, 6, 9))
    c0 = h.ids["c0"]
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "element_set", id=c0, mark="P9", comments="keep") or {}))
    h.run(calc_columns.one_each(h.now(), h.scene))
    stack = next(k for k in h.now().stacks if c0 in k.pieces)
    assert stack.name == "P9" and len(stack.pieces) == 3
    for n in stack.pieces:
        got = h.link.query("element_get", id=n)
        assert got["mark"] == "P9" and got["comments"] == "keep"


def test_a_diagram_of_a_turned_column_is_on_its_own_side():
    def make(link, level):
        out = room(link, level)
        for n in range(4):
            link.run("element_set", id=out[f"c{n}"],
                     params={"rotation_deg": 90})
        return out
    h = House(make, (0, 3))
    s = h.now()
    a = Answer(s, results(s))
    for what, axis in (("moment-y", 0), ("moment-z", 1)):
        shown = calc_diagram.over_model(s, a, "p1", what, "case:own",
                                        "ultimate", True)
        ticks = np.concatenate([row for row, _i, _w in shown.lines])
        flat = ticks[np.abs(ticks[:, 0, 2] - ticks[:, 1, 2]) < 1e-9]
        size = np.abs(flat[:, 1] - flat[:, 0]).max(0)
        assert size[axis] > .1 and size[1 - axis] < 1e-6


def test_four_storeys_are_worked_out_in_seconds():
    """The plan asks for 30 s; it is held to a third of them."""
    def make(link, level):
        for k in range(1, 5):
            for x in (0, 5, 10, 15):
                for y in (0, 4, 8):
                    link.run("column_create", position=(x, y),
                             level=level[k - 1], height=3)
            for y in (0, 4, 8):
                link.run("beam_create", start=(0, y), end=(15, y),
                         level=level[k], top_offset=0)
            for x in (0, 5, 10, 15):
                link.run("beam_create", start=(x, 0), end=(x, 8),
                         level=level[k], top_offset=0)
            link.run("floor_create", boundary=(
                (0, 0), (15, 0), (15, 8), (0, 8)), level=level[k],
                structural=True, **solid(link, .10))
        return {}
    h = House(make, (0, 3, 6, 9, 12))
    start = time.monotonic()
    results(h.now())
    assert time.monotonic() - start < 10


def test_the_reactions_of_every_combination_add_up(house):
    a = keep(house)
    d = result_dialogs.ResultsDialog(house.window)
    d.tabs.setCurrentIndex(3)
    found, rows = a.combos("ultimate", False, True)
    assert len(found) > 3
    whole = np.array([v[0] for v in (a.summary["sums"][i]
                                     for i in a.order)])

    def number(table, r, c) -> float:
        return float(table.cellWidget(r, c).findChild(QLabel).text().replace(
            ",", "."))
    for k, c in enumerate(found):
        d._which = f"combo:ultimate:{c.id}"
        d.refresh()
        table = d.tabs.widget(3).findChild(QTableWidget)
        feet = a.feet()
        assert table.rowCount() == len(feet) + 1
        for r, foot in enumerate(feet):
            assert number(table, r, 1) == pytest.approx(
                rows[k] @ foot["f"][:, 2], abs=.06), c.id
        assert number(table, len(feet), 1) == pytest.approx(
            rows[k] @ whole, abs=.1)
    d.close()


def test_worked_out_again_and_cancelled_the_old_one_is_still_read(house):
    keep(house)
    d = result_dialogs.ResultsDialog(house.window)
    assert d.answer is not None
    house.run(presize.apply([presize.Size(
        "beam", "", (house.ids["v0"],), (.15, .4), (.15, .7), "")]))
    d.refresh()
    assert d.late and d.answer is not None
    c = result_dialogs.CalculateDialog(house.window)
    c.show()
    c.begin()
    _wait(house, lambda: c.run is None or house.link.working is not None)
    if c.run is not None:
        c._cancel()
        _wait(house, lambda: c.run is None)
        d.refresh()
        assert d.late and d.answer is not None
    c.close()
    d.close()


def test_a_document_closed_in_the_middle_closes_the_window(house):
    d = result_dialogs.CalculateDialog(house.window)
    d.show()
    d.begin()
    run = d.run
    house.scene.clear()
    _wait(house, lambda: not d.isVisible())
    run.join(10)
    assert not run.is_alive()


# ---- loads of the user's own in the windows ------------------------------------------------

def test_they_are_kept_and_reach_the_forces():
    h = House(room, (0, 3))
    a = keep(h)
    was = a.combos("ultimate")[1].max()
    h.run(calc_loads.put_factors(h.scene, gamma={"concrete": {
        "normal": [2.0, None, None, None]}}))
    s, now, late = calc_run.answer_of(h.scene)
    assert not late and s.factors["gamma"]
    assert now.combos("ultimate")[1].max() == 2.0 > was
    # What is put by hand and taken away leaves them there.
    h.run(calc_loads.put_case(h.scene, {"name": "K", "nature": "use",
                                        "sort": "store"}))
    h.run(calc_loads.drop_case(h.scene, "k1"))
    assert calc_loads.by_hand(h.scene)["factors"]["gamma"]
    for bad in ({"gamma": {"steel": {"normal": [4.0, None, None, None]}}},
                {"psi": {"home": [.4, .6, .2]}}):
        with pytest.raises(calc_loads.Refused):
            calc_loads.put_factors(h.scene, **bad)
    h.run(calc_loads.put_factors(h.scene, gamma={}))
    assert not calc_store.section(h.scene, "loads")


def test_what_the_use_weighs_as_it_swings_is_the_users_too():
    h = House(room, (0, 3))

    def weighs(s) -> dict:
        (a,) = [a for a in s.model["analyses"] if a["id"] == "cases"]
        of = {c.id: c for c in s.cases}
        return {i: k for i, k in a["periods"]["factors"].items()
                if of[i].nature == "use"}
    assert set(weighs(h.now()).values()) == {.3}
    h.run(calc_loads.put_factors(h.scene, psi={"home": [.7, .65, .6]}))
    assert set(weighs(h.now()).values()) == {.6}


def test_a_load_given_to_a_curved_beam_follows_it():
    def curved(link, level):
        out = room(link, level, slab=False, beams=False)
        for j, p in enumerate(ROOM):
            out[f"v{j}"] = link.run(
                "beam_create", start=p, end=ROOM[(j + 1) % 4], level=level[1],
                top_offset=0, **({"bulge": .3} if j == 2 else {}))["id"]
        return out
    h = House(curved, (0, 3))
    d = load_dialogs.LoadsDialog(_Views(h.scene, h.history))
    d._storey = h.now().storeys[0].key
    d._new.update(kind="line", value=6.0)
    d._give()
    assert d._given(h.ids["v2"])
    items = calc_loads.by_hand(h.scene)["items"]
    s = h.now()
    long = sum(b.length for b in s.bars.values() if b.piece == h.ids["v2"])
    assert long > math.dist(ROOM[2], ROOM[3]) + .2 and len(items) > 1
    assert sum(math.dist(*i["points"]) for i in items) == pytest.approx(
        long, abs=.01)
    row = next(r for r in s.table if r["name"] == "N1")
    assert row["hand"] == pytest.approx(6 * long, rel=.01)
    assert not [p for p in s.problems if "hand" in p.code or p.code
                == "lost"]
    # A straight one is one load still, whatever stands on it.
    assert d._given(h.ids["v1"])
    assert len(calc_loads.by_hand(h.scene)["items"]) == len(items) + 1
    d.close()


def test_loads_given_to_the_pieces_clicked():
    h = House(lambda link, level: room(link, level, **solid(link, .12)),
              (0, 3))
    d = load_dialogs.LoadsDialog(_Views(h.scene, h.history))
    page = [p[1] for p in d._pages].index("hand")
    d.tabs.setCurrentIndex(page)
    s = d.structure
    d._new.update(kind="line", value=6.0)
    d._give()
    beams = [s.bars[ln.bars[0]] for ln in s.lines[:2]]
    for b in beams:
        d.pick(b.piece)
    d.pick(s.panels[0].piece)             # not a beam: nothing
    items = calc_loads.by_hand(h.scene)["items"]
    assert len(items) == 2 and all(i["value"] == 6 for i in items)
    for i, b in zip(items, beams):
        assert math.dist(*i["points"]) == pytest.approx(b.length, abs=1e-3)
    d._drop()
    # To a slab, all over it; then the first one moved and said again.
    d._new.update(kind="area", value=.5)
    d._give()
    d.pick(s.panels[0].piece)
    d._drop()
    i = calc_loads.by_hand(h.scene)["items"][0]
    d._move(i)
    d._placed(1.0, 2.0)
    j = calc_loads.by_hand(h.scene)["items"][0]
    assert j["points"][0] == [1.0, 2.0] and j["id"] == i["id"]
    assert math.dist(*j["points"]) == pytest.approx(math.dist(*i["points"]))
    d._alike(j)
    assert d._new["value"] == 6 and "points" not in d._new
    # Half a kN on each metre of the slab, as the analysis has it.
    row = next(r for r in h.now().table if r["name"] == "N1")
    assert row["hand"] > .5 * 20
    factors = [p[1] for p in d._pages].index("factors")
    d.tabs.setCurrentIndex(factors)
    d.close()


def test_how_stiff_the_columns_are_by_the_criteria():
    """The last column of a stack held in part by its floor, a spring of
    4EI/L · k / (1 - k) after it; the one below as it is; and what was worked
    out is out of date."""
    h = House(frame, (0, 3, 6))

    def told(**change):
        new, _ = calc_criteria.changed(calc_criteria.of(h.scene), **change)
        h.run(calc_criteria.keep(h.scene, new))
        return h.now(), {m["id"]: m for m in h.now().model["members"]}
    s, was = told()
    mark, top = calc_run.mark(s), f"c{h.ids['c02']}.1"
    assert "release" not in was[top]
    s, now = told(head=.30, twist=.16)
    m = now[top]
    full = 4 * m["e"] * m["iy"] / 3
    spring = m["release"][1][4]
    assert spring * full / (spring + full) == pytest.approx(.30 * full)
    assert "release" not in now[f"c{h.ids['c01']}.1"]
    assert calc_run.mark(s) != mark
    assert all(a["torsion"]["column"] == .16 for a in s.model["analyses"])
    free = results(s)
    assert free.summary["sums"]

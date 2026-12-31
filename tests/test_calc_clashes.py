# SPDX-License-Identifier: GPL-3.0-or-later
"""What runs into the structure (core/calc_clashes.py): each case inside its
limit and out of it."""
from __future__ import annotations

import pytest

from core import calc_clashes, calc_criteria, calc_design
from tests.test_calc_model import House, room, solid, solved
from tests.test_steel_code import real

pytestmark = real


def found(make, bars=False) -> tuple:
    """A room of 4 x 6 m, beams of 15 x 40, with what ``make`` adds."""
    def work(link, level):
        out = room(link, level, **solid(link, .12))
        for t in link.types("beam"):
            link.run("type_set", type=t["id"], params={
                "width": .20, "height": .50})
        return {**out, **(make(link, level, out) or {})}
    h = House(work)
    rows = calc_clashes.found(h.link, h.now(), calc_criteria.Criteria())
    # Not calculated: that the side the holes are on is not known is told.
    return h, [p for p in rows if p.code != "pipe-zone"]


def pipe(link, d, a, b, level):
    kind = next(t for t in link.types("pipe"))["id"]
    link.run("type_set", type=kind, params={"diameter": d, "series": None,
                                            "size": None})
    return link.run("pipe_create", start=a[:2], end=b[:2], type=kind,
                    level=level, offset=a[2], end_offset=b[2])["id"]


@pytest.mark.parametrize("d,x,z,want", [
    (.10, 2.0, -.25, set()),              # 10 cm in the middle: it may
    (.14, 2.0, -.25, {"pipe-beam"}),      # over 12 cm
    (.10, 2.0, -.08, {"pipe-beam"}),      # 3 cm from the top
    (.10, 0.6, -.25, {"pipe-support"})])  # under 2h = 1 m from the column
def test_a_pipe_across_a_beam(d, x, z, want):
    _h, rows = found(lambda link, level, out: {"t": pipe(
        link, d, (x, -1, z), (x, 1, z), level[1])})
    assert {p.code for p in rows} == want, [p.text for p in rows]


def test_two_pipes_near_one_another():
    def make(link, level, out):
        for x in (1.8, 2.3):
            pipe(link, .05, (x, -1, -.25), (x, 1, -.25), level[1])
    _h, rows = found(make)
    assert {p.code for p in rows} == {"pipe-next"}
    assert "45 cm" in rows[0].text


@pytest.mark.parametrize("d,y,want", [
    (.05, 0.0, set()), (.075, 0.0, {"pipe-beam"}),
    (.05, .04, {"pipe-beam"})])
def test_an_upright_pipe_in_a_beam(d, y, want):
    """Up to a third of 20 cm, 5 cm and twice the cover from its face."""
    _h, rows = found(lambda link, level, out: {"t": pipe(
        link, d, (2, y, -1), (2, y, 1), level[1])})
    assert {p.code for p in rows} == want, [p.text for p in rows]


@pytest.mark.parametrize("a,b,want", [
    ((2, .13, -1), (2, .13, 1), {"pipe-beam", "pipe-slab-near"}),
    ((1, .13, -.25), (3, .13, -.25), {"pipe-beam"}),
    ((2, .16, -1), (2, .16, 1), {"pipe-slab-near"})])
def test_a_pipe_that_bites_a_beam_from_its_side(a, b, want):
    """Its axis 3 cm out of the face, 2 cm of it inside; at 6 cm it does not
    touch it."""
    _h, rows = found(lambda link, level, out: {"t": pipe(
        link, .10, a, b, level[1])})
    assert {p.code for p in rows} == want, [p.text for p in rows]


def test_the_support_is_that_of_the_line():
    """A beam that crosses it does not hold it; the one its end comes to
    does."""
    def crossed(link, level, out):
        link.run("beam_create", start=(.5, 0), end=(.5, 6), level=level[1],
                 top_offset=0)
        pipe(link, .10, (.8, -1, -.25), (.8, 1, -.25), level[1])

    def carried(x):
        def make(link, level, out):
            link.run("beam_create", start=(0, 3), end=(4, 3),
                     level=level[1], top_offset=0)
            pipe(link, .10, (x, 2, -.25), (x, 4, -.25), level[1])
        return make
    for make, want in ((crossed, True), (carried(.40), True), (
            carried(2.0), False)):
        _h, rows = found(make)
        assert ("pipe-support" in {p.code for p in rows}) == want


@solved
def test_a_hole_where_the_beam_is_pressed():
    from core import calc_run
    from tests.test_calc_run import keep
    for z, want in ((-.13, True), (-.37, False)):
        h, _rows = found(lambda link, level, out, z=z: {"t": pipe(
            link, .10, (2, -1, z), (2, 1, z), level[1])})
        told = calc_clashes.found(h.link, h.now(), calc_criteria.Criteria())
        assert "pipe-zone" in {p.code for p in told}      # not known yet
        keep(h)
        s, answer, _late = calc_run.answer_of(h.scene)
        rows = calc_clashes.found(h.link, s, calc_criteria.of(h.scene), None,
                                  answer)
        assert ("pipe-zone" in {p.code for p in rows}) == want


def test_pipes_by_a_beam_and_near_one_another_in_a_slab():
    """A quarter of 4 m from the axis of a beam, 2 m from one another."""
    def make(*at):
        def work(link, level, out):
            for x, y in at:
                pipe(link, .10, (x, y, -1), (x, y, 1), level[1])
        return work
    assert not found(make((2, 3)))[1]
    (near,) = found(make((2, 3), (2.3, 3), (2.6, 3)))[1]
    assert near.code == "pipe-slab-near" and len(near.pieces) == 4
    (edge,) = found(make((.5, 3)))[1]
    assert edge.code == "pipe-slab-near"


def test_a_pipe_by_a_column_that_no_beam_comes_to():
    def make(x):
        def work(link, level, out):
            link.run("column_create", position=(2, 3), level=level[0],
                     height=3)
            pipe(link, .05, (x, 3, -.5), (x, 3, .5), level[1])
        return work
    assert "pipe-punch" in {p.code for p in found(make(2.30))[1]}
    assert "pipe-punch" not in {p.code for p in found(make(3.40))[1]}


def test_a_column_that_begins_on_a_beam_runs_into_nothing():
    _h, rows = found(lambda link, level, out: {"c": link.run(
        "column_create", position=(2, 0), level=level[1], height=3)["id"]})
    assert "born" not in {p.code for p in rows}


def test_a_pipe_in_a_column_and_one_that_opens_a_slab():
    _h, rows = found(lambda link, level, out: {"t": pipe(
        link, .05, (0, -1, -1.5), (0, 1, -1.5), level[1])})
    assert {p.code for p in rows} == {"pipe-column"}
    # A tenth of 4 m is 40 cm.
    for d, want in ((.35, set()), (.45, {"pipe-slab"})):
        _h, rows = found(lambda link, level, out, d=d: {"t": pipe(
            link, d, (2, 3, -1), (2, 3, 1), level[1])})
        assert {p.code for p in rows} == want


def test_a_door_behind_a_column():
    def make(x):
        def work(link, level, out):
            w = link.run("wall_create", start=(0, 0), end=(4, 0),
                         level=level[0], height=2.5)["id"]
            return {"d": link.run("door_create", wall=w, point=(x, 0))["id"]}
        return work
    h, rows = found(make(.45))
    assert {p.code for p in rows} == {"door"}
    assert h.ids["d"] in rows[0].pieces
    _h, rows = found(make(2.0))
    assert not rows


def test_foundations_on_one_another_and_at_different_depths():
    def pads(size, down=0.0, gap=0.0):
        def work(link, level, out):
            kind = link.run("footing_type_create", width=size, length=size,
                            thickness=.40)["type"]
            ids = link.run("footings_under_columns", columns=[
                out[f"c{j}"] for j in range(4)], type=kind)["created"]
            if down:
                link.run("element_set", id=ids[0], params={
                    "top_offset": -down})
        return work
    _h, rows = found(pads(1.5))
    assert not rows
    _h, rows = found(pads(4.4))           # columns 4 m apart
    assert "pads" in {p.code for p in rows}
    # 2 m from one to the next: 1.5 m deeper leans 53°, 2.5 m 39°.
    _h, rows = found(pads(2.0, 1.5))
    assert {(p.code, p.weight) for p in rows if p.code == "depths"} == {
        ("depths", "tells")}
    _h, rows = found(pads(2.0, 2.5))
    assert ("depths", "stops") in {(p.code, p.weight) for p in rows}
    # One over the other in plan, the lower one 1 m deeper: no angle at all.
    _h, rows = found(pads(4.4, 1.0))
    told = [p for p in rows if p.code == "depths" and ": 0°" in p.text]
    assert told and told[0].weight == "stops"


@solved
def test_bars_that_do_not_fit_in_a_joint():
    from core.bim_bars import bar_sets
    from tests.test_calc_run import keep
    h, _rows = found(lambda *a: None)
    keep(h)
    w = calc_design.read(h.scene)
    plan = calc_design.Arming(w, w.groups).work()
    h.run(calc_design.put(h.scene, w, plan))
    sets: dict = {}
    for v in bar_sets(h.link):
        sets.setdefault(int(v.host), []).append(v)
    s, c = h.now(), calc_criteria.of(h.scene)
    assert not [p for p in calc_clashes.found(h.link, s, c, sets)
                if p.code == "joint"]
    # The same bars three times over do not.
    more = {n: rows * 3 if n in s.names() and any(
        b.id == n for b in s.read.beams) else rows
        for n, rows in sets.items()}
    rows = [p for p in calc_clashes.found(h.link, s, c, more)
            if p.code == "joint"]
    assert rows and "cm" in rows[0].text


def test_they_are_told_in_the_window():
    from PySide6.QtWidgets import QApplication
    from tests.test_calc_dialogs import _Views
    from views import load_dialogs
    h, rows = found(lambda link, level, out: {"t": pipe(
        link, .14, (2, -1, -.25), (2, 1, -.25), level[1])})
    h.app = QApplication.instance() or QApplication([])
    h.window = _Views(h.scene, h.history)
    d = load_dialogs.StructureDialog(h.window)
    d.show()
    from PySide6.QtWidgets import QTableWidget
    texts = [t.item(r, 1).text() for t in d.findChildren(QTableWidget)
             for r in range(t.rowCount()) if t.columnCount() == 2
             and t.item(r, 1)]
    assert rows[0].text in texts
    d.close()

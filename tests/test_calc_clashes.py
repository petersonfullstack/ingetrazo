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
    return h, calc_clashes.found(h.link, h.now(), calc_criteria.Criteria())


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

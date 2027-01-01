# SPDX-License-Identifier: GPL-3.0-or-later
"""Beams with a ledge at their bottom (core/ledge.py): read from their
profile, made and taken away, what lies on them, their bars, and the sheet."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core import (bim_members, calc_beam_bars, calc_beams, calc_design,
                  calc_drawings, ledge, rebar_code)
from core.calc_checks import FAIL, PASS
from core.calc_design import Arming
from core.history import CommandRejected
from core.ledge import Bars, Held, Shape
from core.nbr6118 import Concrete
from tests.test_calc_beams import solved
from tests.test_calc_model import House, solid
from tests.test_calc_run import keep
from tests.test_steel_code import real


def profile(ring) -> dict:
    return {"material": "concrete", "outline": {"outer": ring, "holes": []}}


@pytest.mark.parametrize("shape", [
    Shape(.15, 0.0, .18), Shape(0.0, .20, .15), Shape(.12, .25, .20)])
def test_a_section_is_read_as_it_was_drawn(shape):
    web, got, off = ledge.read(profile(ledge.outline(.20, .50, shape)))
    assert web == pytest.approx(.20) and got == shape
    assert off == pytest.approx((shape.right - shape.left) / 2)


def test_what_is_no_ledge_is_not_taken_for_one():
    box = [(0, 0), (.2, 0), (.2, .5), (0, .5)]
    # A T with its flange on top, and steps at two heights.
    tee = [(-.1, 0), (.1, 0), (.1, .4), (.3, .4), (.3, .5), (-.3, .5),
           (-.3, .4), (-.1, .4)]
    uneven = [(-.3, 0), (.3, 0), (.3, .2), (.1, .2), (.1, .5), (-.1, .5),
              (-.1, .15), (-.3, .15)]
    for ring in (box, tee, uneven):
        assert ledge.read(profile(ring)) is None
    steel = profile(ledge.outline(.2, .5, Shape(.15, 0.0, .18)))
    assert ledge.read({**steel, "material": "steel"}) is None


def line(load, shape, cover=.03):
    return Held(shape, .20, load), SimpleNamespace(
        concrete=Concrete(25, rock="basalt"), cover=cover, spans=[
            SimpleNamespace(middle=2.0)])


def test_a_corbel_and_a_cantilever_by_hand():
    # 50 kN/m on a ledge 15 x 25: 10 cm out, 21,75 cm deep: a corbel whose
    # arm is .5 d and goes on to the leg that hangs it.
    h, run = line((50.0, 0.0), Shape(.15, 0.0, .25))
    want = ledge.asked(h, run.concrete, .03, .005)
    d = .25 - .03 - .0025
    m = 50 * (.5 * d + .03 + .0025)
    z = .975 * d
    assert want["corbel"]
    assert want["need"] == pytest.approx(max(m / z / (500e3 / 1.15),
                                             .0015 * .25), rel=.03)
    assert want["strut"] == 50 and want["shear"] == 0
    # 30 cm out and 12 deep: 20 cm against 8,7.
    h, run = line((50.0, 0.0), Shape(.30, 0.0, .12))
    want = ledge.asked(h, run.concrete, .03, .005)
    d = .12 - .0325
    assert not want["corbel"] and want["shear"] == 50
    m = 50 * (.20 + .0325)
    x = (d - (d * d - 1.6 * m / (.68 * 25e3 / 1.4)) ** .5) / .8
    assert want["need"] == pytest.approx(m / (d - .4 * x) / (500e3 / 1.15),
                                         rel=.01)


def test_one_leg_hangs_what_lies_at_one_side():
    shape = Shape(.15, .15, .2)
    assert Held(shape, .2, (30.0, 30.0)).hang == 60
    assert Held(shape, .2, (30.0, 10.0)).hang == 60
    assert Held(shape, .2, (30.0, 30.0)).turn == pytest.approx(0)
    assert Held(shape, .2, (30.0, 10.0)).turn == pytest.approx(20 * .20)


def test_no_bars_and_few_bars_do_not_pass():
    h, run = line((60.0, 0.0), Shape(.15, 0.0, .20))
    by = {c.name: c for _x, c in ledge.verify(h, run, None)}
    assert by["Bars across the ledge"].result == FAIL
    assert by["Stitching bars of the ledge"].result == FAIL
    few = Bars("CA-50", .005, .25, ("CA-50", .008))
    by = {c.name: c for _x, c in ledge.verify(h, run, few)}
    assert by["Bars across the ledge"].result == FAIL
    criteria = SimpleNamespace(bars=lambda role: [
        ("CA-60", .005), ("CA-50", .0063), ("CA-50", .008)])
    good = ledge.design(h, run, criteria)
    assert .07 <= good.apart <= .20 and good.stitch
    assert all(c.result == PASS for _x, c in ledge.verify(h, run, good))


def house(link, level) -> dict:
    """A room whose slab lies between two beams to be given a ledge."""
    beam = link.types("beam")[0]["id"]
    link.run("type_set", type=beam, params={"width": .20, "height": .50})
    for t in link.types("column"):
        link.run("type_set", type=t["id"], params={"section": {
            "Rectangular": {"width": .20, "depth": .40}}})
    out = {}
    corners = ((0, 0), (5, 0), (0, 4), (5, 4))
    for n, p in enumerate(corners):
        out[f"c{n}"] = link.run("column_create", position=p, level=level[0],
                                height=3)["id"]
    # "b" goes the other way: the room is at the left of both.
    for name, a, b in (("a", (0, 0), (5, 0)), ("b", (5, 4), (0, 4)), (
            "c", (0, 0), (0, 4)), ("d", (5, 0), (5, 4))):
        out[name] = link.run("beam_create", start=a, end=b, level=level[1],
                             top_offset=0)["id"]
    out["s"] = link.run("floor_create", boundary=(
        (0, 0), (5, 0), (5, 4), (0, 4)), level=level[1], structural=True,
        **solid(link, .12))["id"]
    return out


@real
def test_the_web_stays_where_it_was():
    h = House(house, (0, 3))
    two = [h.ids["a"], h.ids["b"]]
    before = {n: bim_members.read(h.link).all[n] for n in two}
    h.run(ledge.make(two, Shape(.15, 0.0, .18)))
    after = bim_members.read(h.link).all
    for n in two:
        assert after[n].ledge == Shape(.15, 0.0, .18) and not after[n].why
        assert (after[n].width, after[n].height) == (.20, .50)
        assert after[n].at == pytest.approx(before[n].at)
    # The slab is .12: what is under it is the top of the ledge.
    h.run(ledge.fit(two))
    for n in two:
        m = bim_members.read(h.link).all[n]
        assert m.at[2] + .18 == pytest.approx(3 - .12)
    # Its bars come with the calculation alone.
    step = rebar_code.typical(h.scene, two, {"beam"})
    assert h.run(step) == [] and len(step.left()) == 2
    h.run(ledge.make(two, None))
    for n in two:
        m = bim_members.read(h.link).all[n]
        assert m.ledge is None and m.at[:2] == pytest.approx(
            before[n].at[:2])
    while h.history.undo():
        if bim_members.read(h.link).all[two[0]].at == pytest.approx(
                before[two[0]].at) and bim_members.read(h.link).all[
                    two[0]].ledge is None:
            break
    for bad in (Shape(.02, 0.0, .18), Shape(.15, 0.0, .05)):
        with pytest.raises(CommandRejected):
            ledge.make(two, bad)
    assert not h.history.execute(ledge.make(two, Shape(.15, 0.0, .45)))


@real
@solved
def test_a_slab_on_ledges_from_the_load_to_the_sheet():
    QApplication.instance() or QApplication([])
    h = House(house, (0, 3))
    two = [h.ids["a"], h.ids["b"]]
    h.run(ledge.make(two, Shape(.15, 0.0, .18)))
    h.run(ledge.fit(two))
    keep(h)
    w = calc_design.read(h.scene)
    plan = Arming(w, w.groups).work()
    assert not plan.left
    h.run(calc_design.put(h.scene, w, plan))
    w = calc_design.read(h.scene)
    asked = {g.pieces[0]: d for g, d in plan.beams}
    for n in two:
        g = w.of_piece(n)
        run, found = g.of, w.look(g)
        # What the supports take, with no weight of the web in it.
        i, j = run.at(run.spans[0].low), run.at(run.spans[0].high)
        long = run.x[j] - run.x[i]
        load = max(run.ledge.load)
        assert min(run.ledge.load) == 0
        assert load == pytest.approx(float((
            run.v[:, i] - run.v[:, j]).max()) / long - 25 * .2 * .5)
        assert run.ledge.turn == pytest.approx(load * (.10 + .10))
        assert not [c.name for _x, c in found.verdict.rows
                    if c.result == FAIL]
        names = {c.name for _x, c in found.verdict.rows}
        assert {"Bars across the ledge", "Stitching bars of the ledge",
                "Bars on each side, torsion"} <= names
        back = calc_beam_bars.read_back(run, w.sets)
        mine = next(d for k, d in asked.items() if k == n)
        assert back.ledge.d == mine.ledge.d
        assert back.ledge.apart <= mine.ledge.apart + 1e-4
        assert sum(b.count for b in back.bars) == sum(
            b.count for b in mine.bars)
        # Nothing of it out of the concrete.
        m = bim_members.read(h.link).all[n]
        at = np.vstack([m.local(b.points) for s in w.sets[n]
                        for b in s.bars])
        low = at[:, 2] < .18 + 1e-3
        assert at[:, 1].max() <= .10 + .15 - .02 and at[:, 1].min() >= -.08
        assert np.abs(at[~low][:, 1]).max() <= .08
    sheet = calc_drawings.beam(w, w.of_piece(two[0]))
    assert sheet and sheet[0].amounts
    # Of bars by hand, it says they come with the calculation.
    assert calc_beams.bars_in(w.of_piece(two[0]).of, w.sets)[1]

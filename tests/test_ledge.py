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
    # 50 kN/m on a ledge 15 x 25: at its tip, 21,75 cm deep: a corbel whose
    # arm goes on to the leg that hangs it.
    h, run = line((50.0, 0.0), Shape(.15, 0.0, .25))
    want = ledge.asked(h, run.concrete, .03, .005)
    d = .25 - .03 - .0025
    m = 50 * (.15 + .03 + .0025)
    z = .965 * d
    assert want["corbel"]
    assert want["need"] == pytest.approx(max(m / z / (500e3 / 1.15),
                                             .0015 * .25), rel=.03)
    assert want["strut"] == 50 and want["shear"] == 0
    # 30 cm out and 12 deep: 30 cm against 8,7.
    h, run = line((50.0, 0.0), Shape(.30, 0.0, .12))
    want = ledge.asked(h, run.concrete, .03, .005)
    d = .12 - .0325
    assert not want["corbel"] and want["shear"] == 50
    m = 50 * (.30 + .0325)
    x = (d - (d * d - 1.6 * m / (.68 * 25e3 / 1.4)) ** .5) / .8
    assert want["need"] == pytest.approx(m / (d - .4 * x) / (500e3 / 1.15),
                                         rel=.01)


def test_one_leg_hangs_what_lies_at_one_side():
    shape = Shape(.15, .15, .2)
    assert Held(shape, .2, (30.0, 30.0)).hang == 60
    assert Held(shape, .2, (30.0, 10.0)).hang == 60
    assert Held(shape, .2, (30.0, 30.0)).turn == pytest.approx(0)
    assert Held(shape, .2, (30.0, 10.0)).turn == pytest.approx(20 * .25)


def test_use_on_one_side_alone_turns_it_more():
    shape, run = Shape(.15, .15, .2), SimpleNamespace(
        x=np.linspace(0, 5, 51), spans=[SimpleNamespace(
            a=0, b=5, low=.0, high=5.0)])
    whole = ((0.0, 5.0),)
    h = Held(shape, .2, (14.0, 14.0), (14.0, 14.0), (6.0, 6.0), (whole,
                                                                whole))
    assert h.turn == pytest.approx((14 - 6) * .25)
    assert h.twists(run)[0] == pytest.approx(8 * .25 * 2.5, rel=.01)
    # On the first 2 m of 5: most of it goes to the end that is near.
    h = Held(shape, .2, (14.0, 0.0), (14.0, 0.0), (6.0, 0.0), ((
        (0.0, 2.0),), ()))
    t = h.twists(run)
    assert t[0] == pytest.approx(14 * .25 * 2 * 4 / 5, rel=.02)
    assert t[-1] == pytest.approx(14 * .25 * 2 * 1 / 5, rel=.06)


def test_smooth_stitching_is_worth_less():
    h, run = line((60.0, 0.0), Shape(.15, 0.0, .20))

    def mid(steel):
        return next(c.value for _x, c in ledge.verify(h, run, Bars(
            steel, .0063, .08, ("CA-50", .008), .0063))
            if c.name == "Stitching bars of the ledge")
    assert mid("CA-25") == pytest.approx(mid("CA-50") / 2)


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


def designed(h):
    keep(h)
    w = calc_design.read(h.scene)
    h.run(calc_design.put(h.scene, w, Arming(w, w.groups).work()))
    return calc_design.read(h.scene)


def house(link, level, long=5.0) -> dict:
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
        (0, 0), (long, 0), (long, 4), (0, 4)), level=level[1],
        structural=True,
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
        load, even = max(run.ledge.load), max(run.ledge.even)
        assert min(run.ledge.load) == 0
        assert even == pytest.approx(float((
            run.v[:, i] - run.v[:, j]).max()) / long - 25 * .2 * .5, rel=.02)
        # The worst metre has more than that.
        assert even < load < 1.5 * even
        assert run.ledge.turn == pytest.approx(even * (.10 + .15))
        assert run.ledge.twists(run).max() == pytest.approx(
            even * .25 * long / 2, rel=.01)
        assert not [c.name for _x, c in found.verdict.rows
                    if c.result == FAIL]
        names = {c.name for _x, c in found.verdict.rows}
        # At the tip of 15 cm over 15 of depth it is no corbel.
        assert {"Bars across the ledge", "Bars on each side, torsion"} \
            <= names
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


@real
@solved
def test_a_slab_on_a_part_of_the_beam_and_what_the_columns_take():
    """The slab ends 2 m along: the middle of the beam has none."""
    def part(link, level):
        out = house(link, level, 2.0)
        out["e"] = link.run("beam_create", start=(2, 0), end=(2, 4),
                            level=level[1], top_offset=0)["id"]
        return out
    h = House(part, (0, 3))
    a = h.ids["a"]
    plain = House(part, (0, 3))
    h.run(ledge.make([a], Shape(.15, 0.0, .18)))
    assert h.run(ledge.fit([a])) == {"changed": [a], "no_slab": []}
    w = designed(h)
    run = w.of_piece(a).of
    assert run.ledge.load[0] > 1 and run.ledge.load[1] == 0
    ((x0, x1),) = run.ledge.on[0]
    assert x1 - x0 == pytest.approx(2, abs=.15)
    assert not [c.name for _x, c in w.look(w.of_piece(a)).verdict.rows
                if c.result == FAIL]
    # The column at that end takes most of the turn: more than without it.
    keep(plain)
    was = calc_design.read(plain.scene)
    now, before = (q.of_piece(q_h.ids["c0"]).of[0] for q, q_h in (
        (w, h), (was, plain)))
    twist = run.ledge.twists(run)
    assert any("turns it by" in n for n in now.notes)
    assert not any("turns it by" in n for n in before.notes)
    assert twist[run.at(run.spans[0].low)] > twist[run.at(
        run.spans[0].high)] > 0
    assert np.abs(now.ends[:, 1]).max() > np.abs(before.ends[:, 1]).max()


@real
@solved
def test_ledges_at_both_sides_pass_as_they_were_designed():
    def two(link, level):
        out = house(link, level)
        for n, p in enumerate(((0, 8), (5, 8))):
            out[f"e{n}"] = link.run("column_create", position=p,
                                    level=level[0], height=3)["id"]
        for name, a, b in (("f", (0, 8), (5, 8)), ("g", (0, 4), (0, 8)), (
                "h", (5, 4), (5, 8))):
            out[name] = link.run("beam_create", start=a, end=b,
                                 level=level[1], top_offset=0)["id"]
        out["t"] = link.run("floor_create", boundary=(
            (0, 4), (5, 4), (5, 8), (0, 8)), level=level[1],
            structural=True, **solid(link, .12))["id"]
        return out
    h = House(two, (0, 3))
    b = h.ids["b"]
    h.run(ledge.make([b], Shape(.15, .20, .18)))
    h.run(ledge.fit([b]))
    w = designed(h)
    run = w.of_piece(b).of
    assert min(run.ledge.load) > 5 and run.ledge.turn > .3
    assert not [c.name for _x, c in w.look(w.of_piece(b)).verdict.rows
                if c.result == FAIL]


@real
@pytest.mark.parametrize("sort", ["clay", "hollow"])
def test_slabs_of_other_kinds_lie_on_the_ledge_too(sort):
    from core import form_code

    def of_kind(link, level):
        out = house(link, level)
        link.run("element_set", id=out["s"], type=form_code.slab_type(
            link, sort, form_code.SLABS[sort].sizes))
        return out
    h = House(of_kind, (0, 3))
    two = [h.ids["a"], h.ids["b"]]
    h.run(ledge.make(two, Shape(.15, 0.0, .18)))
    assert h.run(ledge.fit(two)) == {"changed": two, "no_slab": []}
    members = bim_members.read(h.link).all
    for n in two:
        assert members[n].at[2] + .18 == pytest.approx(
            members[h.ids["s"]].z[0])


def test_a_slab_that_pulls_its_ledge():
    """22.5.1.2 d: a half of 300 kN/m pulls 150 / fyd more of its bars, turns
    the ledge about them by 3.5 cm, and the web by it."""
    concrete = Concrete(30)
    still = ledge.Held(Shape(.15, 0.0, .25), .20, (300.0, 0.0), off=.05)
    pulled = ledge.Held(Shape(.15, 0.0, .25), .20, (300.0, 0.0), pull=.5,
                        off=.05)
    a, b = (ledge.asked(h, concrete, .03, .01)["need"]
            for h in (still, pulled))
    d, fyd = .25 - .035, 500e3 / 1.15

    def bent(m):
        x = (d - (d * d - 1.6 * m / (.68 * 30e3 / 1.4)) ** .5) / .8
        return m / (d - .4 * x) / fyd
    m = 300 * (.15 + .035)
    assert b - a == pytest.approx(
        bent(m + 150 * .035) - bent(m) + 150 / fyd, rel=.01)
    assert pulled.turn - still.turn == pytest.approx(300 * .5 * .05)


@real
@solved
def test_the_turn_goes_into_the_beam_and_the_foundation_under_it():
    """Two beams with a ledge, one on columns with footings and one between
    two other beams."""
    def make(link, level):
        out = {}
        for k, p in enumerate(((0, 0), (6, 0), (6, 5), (0, 5))):
            out[f"c{k}"] = link.run("column_create", position=p, level=level[
                0], height=3)["id"]
        for n, p, q in (("a", (0, 0), (6, 0)), ("b", (6, 0), (6, 5)), (
                "c", (6, 5), (0, 5)), ("d", (0, 5), (0, 0)), (
                    "m", (0, 2.5), (6, 2.5))):
            out[n] = link.run("beam_create", start=p, end=q, level=level[1],
                              top_offset=0)["id"]
        link.run("floor_create", boundary=((0, 0), (6, 0), (6, 2.5), (
            0, 2.5)), level=level[1], structural=True)
        link.run("footings_under_columns", columns=[
            out[f"c{k}"] for k in range(4)], type=min(
                t["id"] for t in link.types("foundation")
                if t["sort"] == "Pad"))
        return out

    def forces(step):
        h = House(make, (0, 3))
        if step:
            ids = [h.ids["a"], h.ids["m"]]
            h.run(ledge.make(ids, Shape(.15, .15, .18)))
            h.run(ledge.fit(ids))
        w = designed(h)
        held = w.of_piece(h.ids["d"]).of
        foot = [b.of for b in w.groups if b.kind == "footings" and b.of]
        return w, h, held, foot
    _w, _h, held, foot = forces(True)
    _w, _h, plain, bare = forces(False)
    assert any("rests on it" in n for n in held.notes)
    assert np.abs(held.m).max() > np.abs(plain.m).max()
    most = [max(np.abs(b.posts[0].ultimate[:, 3:]).max() for b in some)
            for some in (foot, bare)]
    assert len(foot) == 4 and most[0] > most[1]


def test_a_turn_at_the_tip_of_an_overhang_counts_once_at_its_root():
    """20 kN.m at the tip of 2 m, 6 m behind it: 20 at the support and down
    to nothing at the other one, with 20/6 kN of shear."""
    x = np.array([0, 2, 4, 6, 7, 8.0])
    way = np.array((1.0, 0.0))
    side = SimpleNamespace(x=0.0)
    beam = SimpleNamespace(
        name="V2", storey="n1", x=x, notes=[], m=-np.ones((1, 6)), v=np.ones(
            (1, 6)), t=np.zeros((1, 6)), stretches=[SimpleNamespace(
                member=SimpleNamespace(at=np.zeros(3), along=way, length=8.0),
                x=lambda u: u)],
        spans=[SimpleNamespace(a=0.0, b=6.0, left=side, right=side,
                               held=True),
               SimpleNamespace(a=6.0, b=8.0, left=side, right=None,
                               held=False)])
    run = SimpleNamespace(name="V1", storey="n1")
    assert ledge._into_beam(run, [beam], SimpleNamespace(name="V2"), np.array(
        (8.0, 0.0)), way, 20.0)
    assert beam.m[0] == pytest.approx(-1 - np.array(
        [0, 20 / 3, 40 / 3, 20, 20, 20]))
    assert beam.v[0, 1] == pytest.approx(1 + 20 / 6)

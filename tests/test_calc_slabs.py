# SPDX-License-Identifier: GPL-3.0-or-later
"""The slabs of a storey held against the forces and given their bars
(core/calc_slabs.py, core/calc_slab_bars.py): the ones of P. S. Bastos,
*Lajes de Concreto* (Unesp Bauru, 2023), and small floors by hand."""
from __future__ import annotations

import math
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
import shapely
from shapely.geometry import box

from core import (bim_link, bim_members, calc_criteria, calc_run,
                  calc_slab_bars, calc_slabs)
from core import nbr6118 as code
from core.calc_checks import FAIL, PASS
from core.calc_slabs import Field, Floor, Mat
from core.nbr6118 import Concrete
from tests.test_calc_beams import solved
from tests.test_calc_model import House, solid
from tests.test_steel_code import real

CM2 = 1e-4
HOW = {**calc_criteria.SUGGESTED["design"], "loaded": 1.0}


def plate(lx, ly, h, m, *, grade=25, cover=.02, hangs=False, step=.5):
    """A panel under the moments ``m(x, y) -> (mx, my, mxy)``, design."""
    xs, ys = (np.arange(0, v + 1e-9, step) for v in (lx, ly))
    at = np.array([(x, y) for x in xs for y in ys])
    area = box(0, 0, lx, ly)
    got = np.array([m(x, y) for x, y in at], float).T[:, None, :]
    f = Field("L1", "l1", 1, area, area, h, Concrete(grade), (cover, cover),
              0.0, at=at, inner=np.ones(len(at), bool), spot=at, m=got,
              q=np.zeros((1, len(at))), names=["N1"], spans=(min(lx, ly),
                                                             max(lx, ly)),
              hangs=hangs, uses=("home.living",))
    zero = np.zeros((1, len(at)))
    f.service = {k: (zero, got / 1.4, ["S1"]) for k in (
        "quasi", "frequent", "rare")}
    f.use_down = f.own_down = zero[0]
    return Floor("s", "s", [f], [], [], [], (1,), area, [], dict(HOW), 1,
                 {1: (0.0, h)})


def mesh(floor, steel, d, apart, turn, top=False, inner=0.0):
    f = floor.fields[0]
    deep = f.cover[0] + d / 2 + inner
    s = calc_slab_bars.Sheet("high" if top else "low", steel, d, apart,
                             turn, f.area, deep, 1, "mesh")
    return calc_slab_bars.mats(floor, [s])[0]


def named(rows, name):
    return next(c for c in rows if c.name == name)


@pytest.mark.parametrize("h, d, m, want", [
    # 3.17.5: L2 over L1, L3, the cantilever L1 and the span of L2.
    (.12, .10, 1.4 * 14.25, 4.99), (.13, .11, 1.4 * 16.63, 5.30),
    (.12, .10, 1.4 * 1.35 * 13.14, 6.21), (.12, .095, 1.4 * 5.84, 2.07)])
def test_the_steel_of_the_building_of_the_book(h, d, m, want):
    f = plate(4, 4, h, lambda x, y: (0, 0, 0)).fields[0]
    a, _p, x = calc_slabs.steel_for(f, m, d)
    assert float(a) / CM2 == pytest.approx(want, rel=.025)
    # What that steel takes is that moment.
    assert float(calc_slabs.moment_of(f, float(a), d, "CA-50")) == \
        pytest.approx(m, rel=1e-3)
    assert float(x) < .45


def test_the_growth_of_a_cantilever():
    assert calc_slabs.least_by_edge(.12) == pytest.approx(1.35)
    assert calc_slabs.least_by_edge(.10) == pytest.approx(1.45)
    assert calc_slabs.least_by_edge(.19) == pytest.approx(1.00)


def test_the_least_steel_of_the_table():
    f = plate(4, 5, .10, lambda x, y: (0, 0, 0)).fields[0]
    both = calc_slabs.least_of(f)
    assert both["main"] / CM2 == pytest.approx(.67 * 1.5)
    assert both["top"] / CM2 == pytest.approx(1.5)
    one = calc_slabs.least_of(plate(3, 7, .10, lambda x, y: (0, 0, 0))
                              .fields[0])
    assert one["main"] / CM2 == pytest.approx(1.5)
    assert one["other"] / CM2 == pytest.approx(.9)


def test_bars_take_the_moment_each_way():
    """10 kNm one way and 4 the other, with 3 of twist, by bars along the
    axes: no way is left short, and less steel is told."""
    floor = plate(4, 4, .12, lambda x, y: (10, 4, 3) if min(
        x, y, 4 - x, 4 - y) > .6 else (0, 0, 0))
    f = floor.fields[0]
    asked = [float(calc_slabs.steel_for(f, m, d)[0]) for m, d in (
        (13, .0975), (7, .0925))]
    rows = {}
    for part in (1.0, .85):
        mats = [mesh(floor, "CA-50", .005, code.area(.005) / (a * part), t,
                     inner=i) for a, t, i in zip(asked, (0, 90), (0, .005))]
        rows[part] = named(calc_slabs.verify(floor, mats).rows["L1"],
                           "Bottom steel")
    assert rows[1.0].result == PASS and rows[1.0].used > .97
    assert rows[.85].result == FAIL


def test_a_bar_grows_from_its_end():
    floor = plate(6, 2, .12, lambda x, y: (0, 0, 0))
    m = mesh(floor, "CA-50", .010, .10, 0)
    hold = calc_slabs.hold_of(floor.fields[0], m)
    at = np.array([(0, 1), (hold / 2, 1), (hold, 1), (3, 1)], float)
    assert m.over(at, hold) == pytest.approx((0, .5, 1, 1), abs=1e-6)
    bent = replace(m, legs=(.08, .08))
    assert bent.over(at, hold) == pytest.approx((.3, .8, 1, 1), abs=1e-6)


def test_the_sag_of_the_book():
    """L2 of 3.17.6.1: 0.36 cm at once, 0.85 in time, and not cracked."""
    floor = plate(5.86, 6.06, .12, lambda x, y: (1.4 * 5.84, 1.4 * 5.32, 0))
    f = floor.fields[0]
    f.service["quasi"] = np.full((1, len(f.at)), .0036), \
        f.service["quasi"][1], ["Q1"]
    mats = [mesh(floor, "CA-50", .0063, .14, t) for t in (0, 90)]
    got = calc_slabs.verify(floor, mats)
    assert got.sags["L1"]["now"] == pytest.approx(.0036)
    assert got.sags["L1"]["whole"] == pytest.approx(.0085, abs=2e-4)
    assert got.sags["L1"]["limit"] == pytest.approx(.0234, abs=1e-4)


def test_a_cracked_slab_sags_more():
    floor = plate(4, 4, .10, lambda x, y: (1.4 * 12, 1.4 * 12, 0))
    f = floor.fields[0]
    mats = [mesh(floor, "CA-50", .010, .15, t) for t in (0, 90)]
    times = calc_slabs._softer(f, mats, (0, .10), f.service["rare"][1], f.at)
    assert 2 < times < 8


def test_a_mesh_is_picked_from_the_bars_of_the_work():
    got = calc_slab_bars.pick([("CA-60", .005), ("CA-50", .0063), (
        "CA-50", .0125)], 1.5e-4, .08)
    assert all(d <= .08 / 8 + 1e-9 for _s, d, _a in got)
    for steel, d, apart in got:
        assert apart <= min(.16, .20) + 1e-9
        assert code.area(d) / apart * code.YIELD[steel] / 500e3 >= 1.5e-4


# ---- floors of the model --------------------------------------------------------------------------------

def beams(link, level, xs, ys, *, width=.20, height=.50):
    kind = link.types("beam")[0]["id"]
    link.run("type_set", type=kind, params={"width": width,
                                            "height": height})
    for x in xs:
        for y in ys:
            link.run("column_create", position=(x, y), level=level[0],
                     height=3)
    for y in ys:
        link.run("beam_create", start=(xs[0], y), end=(xs[-1], y),
                 level=level[1], top_offset=0)
    for x in xs:
        link.run("beam_create", start=(x, ys[0]), end=(x, ys[-1]),
                 level=level[1], top_offset=0)


def floor_of(make):
    from tests.test_calc_run import keep
    h = House(make, (0, 3))
    keep(h)
    s, a, _late = calc_run.answer_of(h.scene)
    c = calc_criteria.of(h.scene)
    members = bim_members.read(h.link)
    st = next(st for st in s.storeys if st.slabs)
    return calc_slabs.floor_of(s, a, st, members, c), c, h


def porch(link, level):
    beams(link, level, (0, 5, 11), (0, 4, 9))
    link.run("floor_create", boundary=((-1.5, 0), (11, 0), (11, 9), (0, 9),
                                       (0, 4), (-1.5, 4)), level=level[1],
             structural=True, **solid(link, .12))


def on_columns(link, level, h=.20, **more):
    for t in link.types("column"):
        link.run("type_set", type=t["id"], params={"section": {
            "Rectangular": {"width": .40, "depth": .30}}})
    for x in (.2, 4.5, 8.8):
        for y in (.15, 4.5, 8.85):
            link.run("column_create", position=(x, y), level=level[0],
                     height=3)
    link.run("floor_create", boundary=((0, 0), (9, 0), (9, 9), (0, 9)),
             level=level[1], structural=True, **solid(link, h), **more)


@real
@solved
def test_a_floor_on_beams_is_given_bars_that_pass():
    floor, c, _h = floor_of(porch)
    assert [f.name for f in floor.fields if f.hangs] == ["L103"]
    hung = floor.field("L103")
    assert hung.more == pytest.approx(1.35)
    assert hung.spans[0] == pytest.approx(1.40)
    # Six stretches at the edges, five between two panels, the root.
    assert sum(not (s.left and s.right) for s in floor.sides) == 7
    d = calc_slab_bars.design(floor, c)
    assert not d.left and not d.verdict.fails
    # As much steel as such a floor has.
    assert 3 < d.kg / floor.whole.area < 7
    uses = {s.use for s in d.sheets}
    assert {"mesh", "support", "edge", "hold", "keep"} <= uses
    # The bars over a support go a quarter of the span into each panel.
    over = next(s for s in d.sheets if s.use == "support"
                and s.panel == "L101 | L102")
    x0, _y0, x1, _y1 = over.region.bounds
    assert x0 <= 5 - 1.25 and x1 >= 5 + 1.25


@real
@solved
def test_a_slab_on_columns_has_its_bars_against_punching():
    floor, c, _h = floor_of(on_columns)
    assert len(floor.posts) == 9
    load = 81 * 1.4 * (.20 * 25 + 1.5)
    most = max(sum(p.f[k] for p in floor.posts)
               for k in range(len(floor.posts[0].f)))
    assert most == pytest.approx(load, rel=1e-3)
    # At an edge the moment pushes the inner side of the column.
    side = next(p for p in floor.posts if p.plan.centroid.distance(
        shapely.Point(.2, 4.5)) < .1)
    assert side.m[:, 0].max() > 10
    d = calc_slab_bars.design(floor, c)
    # Too thin is not a matter of bars.
    assert {q.name for q in d.verdict.fails} <= {
        "Sag after the walls are up (l/500 and 10 mm)",
        "Sag in time (l/250)"}
    assert len(d.rings) == 9
    middle = next(p for p in floor.posts if p.plan.centroid.distance(
        shapely.Point(4.5, 4.5)) < .1)
    rows = next(q for q in d.verdict.punches if q.post is middle).rows
    half = named(rows, "Punching: bars that take half of the force")
    depth = .20 - max(floor.fields[0].cover) - .010
    ring = d.rings[middle.name]
    assert half.limit == pytest.approx(.5 * middle.f.max() / (
        1.5 * depth / ring.apart * 296.25e3), rel=.01)
    # Without them it does not pass, whatever the concrete takes.
    bare = calc_slabs.punched(floor, middle, calc_slab_bars.mats(
        floor, d.sheets))
    assert named(bare.rows, "Punching: bars at the columns").result == FAIL
    thin, _c, _h = floor_of(lambda link, level: on_columns(link, level, .14))
    rows = calc_slabs.verify(thin, []).rows["L101"]
    assert named(rows, "Thickness of the slab").result == FAIL


@real
@solved
def test_a_column_that_begins_on_a_slab_punches_it():
    """One in the middle of a panel: from over, against the bars below."""
    def make(link, level):
        out = beams(link, level, (0, 5), (0, 5))
        link.run("floor_create", boundary=((0, 0), (5, 0), (5, 5), (0, 5)),
                 level=level[1], structural=True, **solid(link, .16))
        link.run("column_create", position=(2.5, 2.5), level=level[1],
                 height=3)
        for x in (0, 5):
            for y in (0, 5):
                link.run("column_create", position=(x, y), level=level[1],
                         height=3)
        link.run("floor_create", boundary=((0, 0), (5, 0), (5, 5), (0, 5)),
                 level=level[2], structural=True, **solid(link, .12))
        return out
    from tests.test_calc_run import keep
    h = House(make, (0, 3, 6))
    keep(h)
    s, a, _late = calc_run.answer_of(h.scene)
    c = calc_criteria.of(h.scene)
    st = next(st for st in s.storeys if abs(st.z - 3) < .1)
    floor = calc_slabs.floor_of(s, a, st, bim_members.read(h.link), c)
    (post,) = floor.posts
    assert post.born and post.f.max() > 10
    foot = next(b for b in s.bars.values() if b.kind == "column"
                and b.piece == post.piece)
    assert post.f.max() == pytest.approx(-(a.combos("ultimate")[1] @ a.bar(
        foot.id)[1][:, 0, 0]).min(), rel=1e-6)
    d = calc_slab_bars.design(floor, c)
    rows = next(q for q in d.verdict.punches if q.post is post).rows
    names = {r.name for r in rows}
    assert "Punching: 2d from the column, without bars" in names
    assert "Bottom bars over the column that hang the floor" not in names
    # Four times the load asks for bars against it.
    post.f = post.f * 400 / post.f.max()
    rows = calc_slabs.punched(floor, post, calc_slab_bars.mats(
        floor, d.sheets)).rows
    assert named(rows, "Punching: 2d from the column, without bars"
                 ).result == FAIL


@real
@solved
def test_a_small_hole_by_a_column_counts_against_punching():
    def holed(link, level):
        on_columns(link, level, openings=[(
            (4.9, 4.3), (5.3, 4.3), (5.3, 4.7), (4.9, 4.7))])
    plain, _c, _h = floor_of(on_columns)
    floor, _c, _h = floor_of(holed)
    assert not plain.holes and [round(q.area, 2) for q in floor.holes] == [
        .16]
    middle = shapely.Point(4.5, 4.5)

    def ring(f):
        post = next(p for p in f.posts if p.plan.centroid.distance(
            middle) < .1)
        return calc_slabs.punched(f, post, []).around.length
    assert ring(floor) < .95 * ring(plain)


def _edge(h=.12):
    """A panel held by a beam at its left, with no slab beyond."""
    floor = plate(4, 5, h, lambda x, y: (5, 5, 0), step=.25)
    floor.sides.append(calc_slabs.Side((0, 0), (0, 5), .075, "", "L1", "V1"))
    return floor


def test_the_least_steel_on_top_at_an_edge():
    floor = _edge()
    f = floor.fields[0]

    def rows(*on):
        out = []
        calc_slabs._least_top(floor, f, on, out)
        return {c.name: c for c in out}
    name = "Least steel of the top at an edge"
    assert rows()[name].result == FAIL
    want = calc_slabs.least_of(f)["edge"]
    assert rows()[name].limit == pytest.approx(want)
    good = mesh(floor, "CA-60", .005, .10, 0, top=True)
    got = rows(good)
    assert not [c for c in got.values() if c.result == FAIL]
    # The same steel in bars far apart, and bars that stop short.
    far = mesh(floor, "CA-50", .010, .33, 0, top=True)
    assert rows(far)["Distance between the bars of the top"].result == FAIL
    lines = good.lines.copy()
    lines[:, :, 0] = np.clip(lines[:, :, 0], 0, .30)
    assert "How far the bars of an edge go" in rows(replace(
        good, lines=lines))


def test_what_goes_across_the_bars_of_a_cantilever():
    floor = _edge()
    f = floor.fields[0]
    f.hangs, f.spans = True, (4.0, 5.0)
    out = []
    calc_slabs._least_top(floor, f, [mesh(floor, "CA-50", .008, .10, 0,
                                          top=True)], out)
    row = named(out, "Bars across those of a cantilever")
    # A fifth of the main ones is more than 0.9 cm².
    assert row.limit == pytest.approx(.2 * code.area(.008) / .10)
    assert row.result == FAIL


def test_the_moments_are_shifted_along_the_bars():
    """A bar that ends where the moment does is short by 1.5 d."""
    def bent(x, y):
        return 20 * max(1 - abs(x - 2) / 1.0, 0), 0, 0
    f = plate(4, 2, .20, bent, step=.10).fields[0]
    wide, _by = f.shifted[False]
    k = np.flatnonzero(np.isclose(f.at[:, 1], 1.0) & np.isclose(
        f.at[:, 0], 2.5))[0]
    far = 1.5 * .9 * .20
    assert wide[0, k] == pytest.approx(20 * (.5 + far), rel=.02)
    # Across them nothing is shifted.
    assert wide[6, k] == pytest.approx(0, abs=1e-6)


def test_the_shift_reaches_as_far_as_a_thick_plate_asks():
    """h = 80: 1.08 m, over a mesh of 25 cm."""
    f = plate(6, 2, .80, lambda x, y: (20 * max(3 - x, 0) / 3, 0, 0),
              step=.25).fields[0]
    wide, _by = f.shifted[False]
    k = np.flatnonzero(np.isclose(f.at[:, 1], 1.0) & np.isclose(
        f.at[:, 0], 3.0))[0]
    assert wide[0, k] == pytest.approx(20 * 1.08 / 3, rel=.02)


def test_the_topping_between_ribs_far_apart():
    """Ribs 90 cm apart (13.2.4.2 b)."""
    from core.calc_slabs import _topping
    floor = plate(6, 7, .25, lambda x, y: (1, 1, 0))
    f = floor.fields[0]
    f.system = {"kind": "Joist", "spacing": .90, "rib": .12, "topping": .05}
    f.load, f.cover = 10.0, (.02, .02)
    f.joists = [calc_slabs.Joist((0, 1), (6, 1), .9, np.zeros(2), np.zeros(
        (1, 2)), np.zeros((1, 2)), {}, np.zeros((1, 2)))]
    on = [mesh(floor, "CA-60", .005, .10, t, top=True) for t in (0, 90)]
    name = "Bending of the topping between the ribs"
    rows = []
    _topping(f, on, rows)
    assert named(rows, name).limit in (
        pytest.approx(10 * .78 ** 2 / 12), pytest.approx(10 * .78 ** 2 / 24))
    assert named(rows, name).result == PASS
    f.load, rows = 60.0, []
    _topping(f, on, rows)
    assert named(rows, name).result == FAIL
    f.system["spacing"], rows = .50, []
    _topping(f, on, rows)
    assert name not in {c.name for c in rows}
    f.walled = True
    _topping(f, on, rows)
    assert named(rows, "Joists side by side, or a beam, under a wall along "
                       "them").result == calc_slabs.UNVERIFIED


@real
@solved
def test_a_wall_along_the_joists():
    """On the line between two strips of joists it weighs once; and the floor
    asks for what goes under it."""
    from core import calc_loads, form_code
    from tests.test_calc_model import room, tried

    def make(link, level):
        kind = form_code.slab_type(link, "clay", {
            **form_code.sizes_of("clay"), "fill": .16})
        out = room(link, level, ring=((0, 0), (4, 0), (4, 6), (0, 6)),
                   type=kind)
        return {**out, "at": level[1]}
    h = House(make)
    s = h.now()
    (p,) = s.panels
    bar = p.ribs[0][0]
    way = np.subtract(bar.b, bar.a) / math.dist(bar.a, bar.b)
    edge = p.ribs[0][1].buffer(.001).intersection(min(
        (band for _b, band in p.ribs[1:]), key=lambda band: band.centroid
        .distance(p.ribs[0][1].centroid)))
    c = np.array(edge.centroid.coords[0])
    before = tried(s)
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "wall_create", start=tuple(map(float, c - way)), end=tuple(
            map(float, c + way)), level=h.ids["at"], height=2.5)))
    h.run(calc_loads.keep_walls(h.scene, block="clay"))
    s = h.now()
    after = tried(s)
    (w,) = s.read.walls
    assert after["dead"] - before.get("dead", 0) == pytest.approx(
        w.load * 2.0, rel=.01)
    assert s.panels[0].walled


# ---- ribs both ways ---------------------------------------------------------------------------

RIBS = {"kind": "Waffle", "both": True, "spacing": .44, "cross_spacing": .46,
        "rib": .08, "cross_rib": .08, "topping": .04}


def test_the_waffle_of_the_book():
    """*Lajes*, example 4.7: 6 x 7 m, 23 cm, ribs of 8 cm every 44 and 46
    cm: 14.67 and 11.20 kNm on a metre in the middle."""
    def bent(x, y):
        k = math.sin(math.pi * x / 6) * math.sin(math.pi * y / 7)
        return 1.4 * 14.67 * k, 1.4 * 11.20 * k, 0
    floor = plate(6, 7, .23, bent, grade=30, step=.25)
    f = floor.fields[0]
    f.system, f.qs = RIBS, np.zeros((2, 1, len(f.at)))
    calc_slabs.waffled(f, floor)
    along = [j for j in f.joists if j.a[1] == pytest.approx(j.b[1])]
    assert len(along) == int(7 / .44) and len(f.joists) == 15 + 13
    assert max(j.m.max() for j in along) * .44 == pytest.approx(9.03,
                                                                 rel=1e-2)
    rib = along[0].rib
    need = float(calc_slabs.cs.flexure(
        f.concrete, code.fyd("CA-50"), 9.03, rib["web"], .205,
        flange=(rib["pitch"], rib["top"]))[0])
    assert need / CM2 == pytest.approx(1.01, rel=.02)
    # The topping is the flange of the ribs: 1.5 cm² a metre each way.
    d = calc_slab_bars.options(floor, calc_criteria.Criteria())["mesh"]
    rows = calc_slab_bars.judge(floor, d).checks
    assert named(rows, "Bars of the topping, along the joists").limit \
        == pytest.approx(1.5 * CM2)
    assert named(rows, "Bottom steel of a joist").result == PASS
    # The bars of another panel, which lie higher, are not of these ribs.
    def asked(more=()):
        found = []
        calc_slabs._joist_rows(floor, f, [
            *calc_slab_bars.mats(floor, d.sheets), *more], found,
            SimpleNamespace(maps={}, sags={}))
        return named(found, "Bottom steel of a joist").used
    assert asked([calc_slabs.Mat(False, .005, "CA-60", .2, np.array(
        [[(20, 0), (20, 7)], [(20, 0), (26, 0)]][k:k + 1], float), .20)
        for k in (0, 1)]) == pytest.approx(asked())
    # A bar in each rib serves; the book has two of 8 mm.
    low = [s for s in d.sheets if s.use == "joist" and s.face == "low"]
    assert sum(len(s.lines) for s in low) == 28


@solved
@real
@pytest.mark.parametrize("long", [(8, 5), (5, 8)])
def test_the_ribs_of_the_short_way_take_more(long):
    """Whichever way the engine has the ribs of a floor run, its moments and
    shears are those along x and y."""
    from core import calc_design, form_code
    from tests.test_calc_model import room
    from tests.test_calc_run import keep
    a, b = long

    def make(link, level):
        for t in link.types("beam"):      # which hardly give
            link.run("type_set", type=t["id"], params={"width": .30,
                                                       "height": 1.20})
        return room(link, level, ring=((0, 0), (a, 0), (a, b), (0, b)),
                    type=form_code.slab_type(
                        link, "waffle", form_code.sizes_of("waffle")))
    h = House(make)
    keep(h)
    (f,) = [f for g in calc_design.read(h.scene).groups
            if g.kind == "slabs" for f in g.of.fields]
    short = int(b < a)
    mid = np.hypot(*(f.at - (a / 2, b / 2)).T).argmin()
    assert f.m[short, :, mid].max() > 1.3 * f.m[1 - short, :, mid].max() > 0
    # What goes down through a line across the ribs of the short way is the
    # load beyond it: it grows with the distance from the middle.
    for j in f.joists:
        way = np.abs(np.subtract(j.b, j.a))
        k = [np.abs(j.v[:, np.abs(j.x - t * j.x[-1]).argmin()]).max()
             for t in (.5, .75)]
        if way.argmax() == short and np.hypot(
                *(np.add(j.a, j.b) / 2 - (a / 2, b / 2))) < 1:
            assert k[1] > 3 * k[0]


@solved
@real
@pytest.mark.parametrize("sort,sizes,column", [
    ("waffle", {"solid_column": 1.2, "fill": .32}, True),
    ("clay", {"fill": .16}, False), ("cast", {}, False)])
def test_floors_with_ribs_get_bars_that_pass(sort, sizes, column):
    from core import calc_design, form_code, rebar_check
    from core.calc_checks import FORCE
    from tests.test_calc_model import room
    from tests.test_calc_run import keep
    long = 7 if column else 4

    def make(link, level):
        kind = form_code.slab_type(link, sort, {
            **form_code.sizes_of(sort), **sizes})
        out = room(link, level, ring=((0, 0), (long, 0), (long, long),
                                      (0, long)), type=kind)
        if column:
            for t in link.types("column"):
                link.run("type_set", type=t["id"], params={"section": {
                    "Rectangular": {"width": .40, "depth": .40}}})
            link.run("column_create", position=(long / 2, long / 2),
                     level=level[0], height=3)
        return out
    h = House(make)
    keep(h)
    whole = calc_design.read(h.scene)
    mine = [g for g in whole.groups if g.kind == "slabs"]
    plan = calc_design.Arming(whole, mine).work()
    assert not plan.short and not plan.left, [
        c for _g, d in plan.slabs for c in d.verdict.fails]
    h.run(calc_design.put(h.scene, whole, plan))
    whole = calc_design.read(h.scene)
    (g,) = [g for g in whole.groups if g.kind == "slabs"]
    assert whole.look(g).result == PASS
    report = rebar_check.check(h.link, whole.criteria, None, whole.checks())
    assert not [(r.name, c.name, c.note) for r in report for c in r.checks
                if r.kind == "slab" and c.result in (FAIL, FORCE)]


@solved
@real
def test_a_floor_of_joists_is_closed_by_two_bars():
    """The free edge past the beams and round an opening."""
    from core import calc_design, form_code
    from tests.test_calc_run import keep

    def make(link, level):
        for x in (0, 4):
            for y in (0, 5):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3)
            link.run("beam_create", start=(x, 0), end=(x, 5),
                     level=level[1], top_offset=0)
        return link.run("floor_create", boundary=(
            (0, 0), (4, 0), (4, 5), (0, 5)), level=level[1],
            structural=True, type=form_code.slab_type(link, "clay", {
                **form_code.sizes_of("clay"), "fill": .16}), span=0)["id"]
    h = House(make)
    keep(h)
    whole = calc_design.read(h.scene)
    (g,) = [g for g in whole.groups if g.kind == "slabs"]
    d = calc_slab_bars.design(g.of, whole.criteria)
    (rim,) = [s for s in d.drawn if s.use == "rim"]
    assert len(rim.lines) == 4            # two edges, one over the other
    assert {round(v[0][1], 2) for v in rim.lines} == {.04, 4.96} or {
        round(v[0][1], 1) for v in rim.lines} == {0.0, 5.0}
    for v in rim.lines:
        assert abs(v[1][0] - v[0][0]) > 3.8


def _sheet(floor, **change):
    f = floor.fields[0]
    return calc_slab_bars.Sheet(**{**dict(
        face="low", steel="CA-50", d=.008, apart=.15, turn=0.0,
        region=f.area.buffer(-.02), deep=f.cover[0] + .004, host=1,
        use="mesh", panel="L1"), **change})


def test_two_sizes_one_between_the_other():
    """Every second bar of 8 is one of 10, each where a bar was; and back."""
    floor = plate(4, 3, .12, lambda x, y: (0, 0, 0))
    s = _sheet(floor)
    two = calc_slab_bars.mixed(s, ("CA-50", .010))
    at = np.sort(np.concatenate([b.bars()[:, 0, 1] for b in two]))
    assert np.diff(at) == pytest.approx(.15)
    assert abs(len(at) - len(s.bars())) <= 1
    assert two[1].deep - .005 == pytest.approx(s.deep - .004)
    sheets = [_sheet(floor, turn=90.0), *two]
    assert [calc_slab_bars.mate(sheets, k) for k in range(3)] == [None, 2, 1]
    for k in (1, 2):
        back, j = calc_slab_bars.alone(sheets, k)
        assert len(back) == 2 and j == 1
        assert (back[1].d, back[1].apart) == (.008, pytest.approx(.15))


def test_a_mesh_goes_to_other_places_and_apart_in_bands():
    floor = plate(4, 3, .12, lambda x, y: (0, 0, 0))
    s = _sheet(floor, region=box(1, 1, 3, 2))
    got = calc_slab_bars.resized(floor, s, (.5, 9.0), (1.2, 2.5))
    assert got.region.bounds == pytest.approx((.5, 1.2, 3.98, 2.5), abs=1e-3)
    assert calc_slab_bars.resized(floor, s, (8.0, 9.0), (1, 2)) is None
    turned = _sheet(floor, turn=90.0, region=box(1, 1, 3, 2))
    along, across = turned.spans()
    assert along == pytest.approx((1, 2)) and across == pytest.approx((-3, -1))
    got = calc_slab_bars.resized(floor, turned, (.5, 2), (-3.5, -1))
    assert got.region.bounds == pytest.approx((1, .5, 3.5, 2))
    bands = calc_slab_bars.parted(s)
    assert sum(len(b.bars()) for b in bands) == len(s.bars())
    assert calc_slab_bars.parted(_sheet(floor, region=box(1, 1, 3, 1.1))) \
        is None
    bands = [bands[0], calc_slab_bars.replace(bands[1], d=.010)]
    assert calc_slab_bars.beside(bands, 0) == 1
    one, = calc_slab_bars.joined(bands, 0)
    assert one.d == .010 and one.region.bounds == pytest.approx(
        s.region.bounds, abs=3e-3)


def test_the_bends_at_the_two_ends_may_be_others():
    floor = plate(4, 3, .12, lambda x, y: (0, 0, 0))
    s = _sheet(floor, leg=.08, leg_far=.0)
    assert s.long == pytest.approx(_sheet(floor).long + .08 * len(s.bars()))
    row, = calc_slab_bars.placed(floor, calc_slab_bars.Design([s]), {
        ("CA-50", .008): 7}, 12.0)
    assert (row["edge_hook"], row["edge_hook_far"]) == (.08, 0.0)
    m, = calc_slab_bars.mats(floor, [s])
    assert m.legs == (.08, 0.0) if hasattr(m, "legs") else True


def test_the_sag_between_two_points():
    """A floor that bows: nothing between its ends past the line, the whole
    of it from side to side."""
    floor = plate(4, 4, .12, lambda x, y: (0, 0, 0))
    f = floor.fields[0]
    down = .010 * np.sin(np.pi * f.at[:, 0] / 4)[None]
    f.service["quasi"] = (down, *f.service["quasi"][1:])
    got = calc_slabs.sag_between(floor, None, (0, 2), (4, 2))
    assert got["most"] == pytest.approx(10, rel=.03)
    assert got["part"] == pytest.approx(400, rel=.03)
    assert got["at"] == pytest.approx(2, abs=.3)
    along = calc_slabs.sag_between(floor, None, (2, 0), (2, 4))
    assert abs(along["most"]) < .2 and along["ends"][0] == pytest.approx(
        10, rel=.03)
    assert calc_slabs.sag_between(floor, None, (1, 1), (9, 1)) is None


def test_the_stiffness_the_user_says():
    floor = plate(4, 4, .12, lambda x, y: (8, 8, 0))
    f = floor.fields[0]
    f.service["quasi"] = (np.full((1, len(f.at)), .004),
                          *f.service["quasi"][1:])
    mats = [mesh(floor, "CA-50", .008, .15, t) for t in (0, 90)]
    f.stiff = .5
    got = calc_slabs.verify(floor, mats).sags["L1"]
    assert got["now"] == pytest.approx(.008)


def _two(h):
    """A panel of 12 and, beside it, one of ``h`` with its top as high."""
    floor = plate(4, 3, .12, lambda x, y: (0, 0, 0))
    other = plate(4, 3, h, lambda x, y: (0, 0, 0)).fields[0]
    other.name, other.piece = "L2", 2
    other.area = other.clear = box(4, 0, 8, 3)
    floor.fields.append(other)
    floor.whole = box(0, 0, 8, 3)
    floor.z = {1: (2.88, 3.0), 2: (3.0 - h, 3.0)}
    return floor


def test_a_mesh_goes_into_the_next_slab_where_its_face_is_as_high():
    for h, far in ((.12, 7.98), (.08, 3.98)):
        floor = _two(h)
        s = _sheet(floor, region=box(1, 1, 3, 2))
        got = calc_slab_bars.resized(floor, s, (1, 9), (1, 2))
        assert got.region.bounds[2] == pytest.approx(far, abs=2e-3), h
        top = calc_slab_bars.resized(floor, calc_slab_bars.replace(
            s, face="high"), (1, 9), (1, 2))
        assert top.region.bounds[2] == pytest.approx(7.98, abs=2e-3)


def test_an_outline_cut_in_pieces_loses_no_bars():
    floor = plate(6, 4, .12, lambda x, y: (0, 0, 0))
    c = box(0, 0, 6, 4).difference(box(2, 1, 6, 3))
    s = _sheet(floor, region=c, turn=0.0)
    along, across = s.spans()
    bands = calc_slab_bars.parted(calc_slab_bars.replace(s, turn=90.0))
    assert len(bands) == 3
    assert sum(b.region.area for b in bands) == pytest.approx(c.area)
    wide = _sheet(floor, region=box(0, 0, 6, 4).difference(
        box(2, 0, 4, 3.95)), turn=0.0)
    assert calc_slab_bars.mixed(wide, ("CA-50", .010)) is None


@real
@solved
def test_bars_over_a_beam_turn_down_no_farther_than_each_slab():
    def make(link, level):
        out = beams(link, level, (0, 4, 8), (0, 4))
        for (a, b), h in (((0, 4), .18), ((4, 8), .10)):
            link.run("floor_create", level=level[1], structural=True,
                     boundary=((a, 0), (b, 0), (b, 4), (a, 4)),
                     **solid(link, h))
        return out
    floor, criteria, _h = floor_of(make)
    d = calc_slab_bars.design(floor, criteria)
    thin = next(f for f in floor.fields if f.h < .12)
    for s in d.sheets:
        if s.use == "support":
            z = floor.z[s.host][1] - s.deep
            for (p, q) in s.bars():
                for end, leg in zip((p, q), s.legs):
                    if thin.area.buffer(.2).contains(shapely.Point(end)):
                        assert z - leg > floor.z[thin.piece][0] + .01


def test_ribs_side_by_side_take_one_sort_or_two():
    """A floor is tied with one sort of bar in all the ribs of a way, or one
    in those of the middle and another at the sides, never rib by rib."""
    def s(d, n=1):
        return calc_slab_bars.Sheet("low", "CA-50", d, .61 / n, 0.0, box(
            0, 0, 1, 1), .03, 1, "joist")
    small, big = s(.0125), s(.016)
    i, e, rest = calc_slab_bars._band([small, small, big, big, big, small,
                                       small, small], [4.0] * 8)
    assert (i, e, rest) == (2, 5, small)
    # One by turns: all as the strongest.
    i, e, _rest = calc_slab_bars._band([small, big] * 4, [4.0] * 8)
    assert (i, e) in ((0, 8), (1, 8))
    assert calc_slab_bars._band([big] * 6, [4.0] * 6)[:2] == (0, 6)


@real
@solved
def test_a_floor_is_armed_evenly_and_passes():
    """Waffle slabs on beams: in each panel and way no more than two sorts
    below, and no bars added here and there."""
    from core import form_code

    def make(link, level):
        beams(link, level, (0, 5), (0, 4.5))
        kind = form_code.slab_type(link, "waffle", form_code.sizes_of(
            "waffle"))
        link.run("floor_create", boundary=((0, 0), (5, 0), (5, 4.5), (0, 4.5)),
                 level=level[1], structural=True, type=kind)
    floor, criteria, _h = floor_of(make)
    even = calc_slab_bars.design(floor, criteria)
    assert not even.verdict.fails
    for turn in {x.turn for x in even.sheets if x.use == "joist"}:
        low = {(x.d, round(x.apart, 3)) for x in even.sheets
               if x.use == "joist" and x.face == "low" and x.turn == turn}
        assert len(low) <= 2
    assert not [x for x in even.sheets if x.use == "more"]


@real
@solved
def test_the_bars_of_slabs_by_the_criteria():
    """Least steels, how far the top goes, no bends over a beam and a cover
    of its own on top: each in what is laid, which still passes."""
    from dataclasses import replace as other
    floor, c, _h = floor_of(porch)
    was = calc_slab_bars.design(floor, c)
    ruled = other(floor, rules={**c["slab"], "low": .003, "top": .004,
                                "other": .9, "over": .35, "rim": .25,
                                "fold": False})
    d = calc_slab_bars.design(ruled, c)
    assert not d.verdict.fails and d.kg > was.kg
    for f in floor.fields:
        if f.hangs:
            continue
        low = [s for s in d.sheets if s.panel == f.name and s.use == "mesh"
               and s.face == "low"]
        assert all(s.area >= .003 * f.h * .999 for s in low)
    top = [s for s in d.sheets if s.use == "support"]
    assert top and not any(s.leg for s in top)
    over = next(s for s in top if s.panel == "L101 | L102")
    x0, _y0, x1, _y1 = over.region.bounds
    far = min(f.spans[0] for f in floor.fields if f.name in (
        "L101", "L102"))
    assert min(5 - x0, x1 - 5) >= .35 * far - .01
    assert {s.leg > 0 for s in was.sheets if s.use == "support"} == {True}
    new, _ = calc_criteria.changed(c, cover={"slab_over": .04})
    assert new.over_cover("slab") == .04 and c.over_cover("slab") \
        == c.cover("slab")

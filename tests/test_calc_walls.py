# SPDX-License-Identifier: GPL-3.0-or-later
"""The concrete walls and the strips under them (core/calc_shells.py,
calc_walls.py, calc_strips.py): a basement in the analysis, what the earth
pushes it with, its bars, and the strip of the example of Bastos."""
from __future__ import annotations

import math

import numpy as np
import pytest

from core import (calc_criteria, calc_design, calc_model, calc_shells,
                  calc_strips, calc_walls, form_code)
from core import nbr6118 as code
from core.calc_checks import FAIL, PASS, UNVERIFIED
from tests.test_calc_model import House, solid, solved, tried
from tests.test_calc_run import keep
from tests.test_steel_code import real

pytestmark = real
RING = ((0, 0), (6, 0), (6, 4), (0, 4))
CM2 = 1e-4
C25 = code.Concrete(25)


def basement(width=1.60, door=True, floor=False, **held) -> House:
    """A room of 6 x 4 m, 3 m under the ground, its walls of 20 cm."""
    def make(link, level):
        kind = next(t["id"] for t in link.project["types"]
                    if t["name"] == "Concrete wall 20 cm")
        out = {f"w{j}": link.run("wall_create", start=p, end=RING[(j + 1) % 4],
                                 level=level[0], height=3.0, type=kind)["id"]
               for j, p in enumerate(RING)}
        out["s"] = link.run("floor_create", boundary=(
            (-.1, -.1), (6.1, -.1), (6.1, 4.1), (-.1, 4.1)), level=level[1],
            structural=True, **solid(link, .12))["id"]
        if floor:                         # on the ground, between the strips
            link.run("floor_create", boundary=(
                (.1, .1), (5.9, .1), (5.9, 3.9), (.1, 3.9)), level=level[0],
                structural=True, **solid(link, .10))
        if door:
            link.run("wall_opening_create", wall=out["w0"], point=(3, 0))
        return out
    h = House(make, (-3, 0))
    h.run(form_code.make_footing(
        "strip", {"width": width, "thickness": .50}, walls=[
            h.ids[f"w{k}"] for k in range(4)]))
    h.run(calc_criteria.keep_values(h.scene, "soil", weight=18, angle=30,
                                    pressure=200, friction=.5))
    for k in range(4):
        h.run(calc_model.keep_held(h.scene, "walls", h.ids[f"w{k}"],
                                   earth="right", **held))
    return h


# ---- in the analysis ------------------------------------------------------------------

@solved
def test_a_basement_stands_and_carries_all_of_it():
    h = basement()
    s = h.now()
    assert s.ready and not h.codes()
    assert [w.name for w in s.shells] == ["PAR3", "PAR4", "PAR2", "PAR1"]
    # Its opening of 90 x 210 is kept off the foot.
    (u, z), = s.shells[0].holes
    assert u == pytest.approx((2.55, 3.45)) and z == pytest.approx(
        (-2.95, -.90))
    back = tried(s)
    walls = 20 * 3 * .20 * 25 - .90 * 2.05 * .20 * 25
    assert back["own"] == pytest.approx(walls + 24 * 3.0)
    assert "earth" in {c.id for c in s.cases}


def test_what_the_earth_pushes():
    """At rest 1 - sin 30° = 0.5, active 1/3; 10 kN/m² on it, and water from
    1 m down."""
    soil = {"weight": 18.0, "angle": 30.0, "water": 1.0}
    earth, water = calc_shells.pushed({"load": 10}, soil, 0.0, True)
    assert (earth["q"], earth["more"]) == pytest.approx((5.0, 9.0))
    assert (water["top"], water["more"]) == pytest.approx((-1.0, 5.0))
    free, _w = calc_shells.pushed({}, soil, 0.0, False)
    assert free["more"] == pytest.approx(6.0)


def test_a_wall_under_the_ground_asks_for_its_side():
    h = basement()
    h.run(calc_model.keep_held(h.scene, "walls", h.ids["w0"], earth=None))
    assert h.codes() == {"earth-side"}
    h.run(calc_model.keep_held(h.scene, "walls", h.ids["w0"], none=True))
    assert not h.codes()
    h.run(calc_criteria.keep_values(h.scene, "soil", weight=None))
    assert h.codes() == {"earth"} and not h.now().ready


# ---- a metre of wall ---------------------------------------------------------------------

def test_the_steel_of_a_metre():
    from core import concrete_strength as cs
    t, d = .20, .16
    fy = code.fyd("CA-50")
    bent = float(cs.flexure(C25, fy, 30.0, 1.0, d)[0])
    assert calc_walls.steel_for(C25, t, d, 0.0, 30.0) == pytest.approx(bent)
    # Pulled alone, half of it in each face.
    assert calc_walls.steel_for(C25, t, d, 100.0, 0.0) == pytest.approx(
        50 / fy)
    # Pressed, the force does part of the work of the bars: the section with
    # them is just enough.
    area = float(calc_walls.steel_for(C25, t, d, -100.0, 30.0))
    assert area < bent
    bars = [(x, y * (d - t / 2), area / 4) for x in (-.4, -.1, .1, .4)
            for y in (1, -1)]
    cut = cs.Cut.rectangle(C25, fy, 1.0, t, bars, cells=40)
    assert cut.used(100.0, 0.0, 30.0) == pytest.approx(1.0, abs=.06)


@solved
def test_a_basement_gets_its_bars():
    h = basement(floor=True)
    keep(h)
    whole = calc_design.read(h.scene)
    walls = [g for g in whole.groups if g.kind == "walls"]
    assert len(walls) == 4
    # Held at its foot and by the slab: qh²/15 of a triangle of 27 kN/m²,
    # less what its ends take of it (6 m by 3 m).
    side = next(g.of for g in walls if g.pieces == (h.ids["w2"],))
    foot = side.parts[0].at[:, 1] < .01
    strip_ = 1.4 * 27 * 9 / 15
    assert .8 * strip_ < -side.parts[0].f[:, foot, 1].min() < strip_
    plan = calc_design.Arming(whole, whole.groups).work()
    assert not plan.short and not plan.left
    h.run(calc_design.put(h.scene, whole, plan))
    whole = calc_design.read(h.scene)
    for g in whole.groups:
        found = whole.look(g)
        assert found.result in (PASS, UNVERIFIED), (g.name, [
            c for c in found.all if c.result == FAIL])
    uses = {r.use for g, d in plan.others for r in d.rods}
    assert {"up", "along", "starter", "tie", "hole"} <= uses
    # A thinner strip cannot hold the foot of the wall.
    strip = next(g for g in whole.groups if g.kind == "footings")
    sliding = next(c for c in whole.look(strip).all if c.name == "Sliding")
    assert "floor on the ground" in sliding.note
    strip.of.width = .60
    assert "The footing turns over" in {
        c.name for c in calc_strips.verify(strip.of, []).fails}


@solved
def test_a_wall_free_at_its_top_and_with_water():
    """A tank of 2 m: γh³/6 at the foot of a wall far from its ends."""
    def make(link, level):
        kind = next(t["id"] for t in link.project["types"]
                    if t["name"] == "Concrete wall 20 cm")
        out = {"w": link.run("wall_create", start=(0, 0), end=(12, 0),
                             level=level[0], height=2.0, type=kind)["id"]}
        for x in (20, 24):
            for y in (0, 4):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3)
        link.run("floor_create", boundary=((20, 0), (24, 0), (24, 4), (
            20, 4)), level=level[1], structural=True)
        return out
    h = House(make, (0, 3))
    h.run(calc_model.keep_held(h.scene, "walls", h.ids["w"], liquid="left"))
    keep(h)
    wall, = [g.of for g in calc_design.read(h.scene).groups
             if g.kind == "walls"]
    part = wall.parts[0]
    assert wall.free and wall.widest == calc_walls.TIGHT
    middle = (part.at[:, 1] < .01) & (abs(part.at[:, 0] - 6) < 1)
    moment = part.f[:, middle, 1]
    assert abs(moment).max() == pytest.approx(1.4 * 10 * 8 / 6, rel=.04)
    # The water is on the left: it is that face that is pulled.
    assert moment.max() > 0 and moment.max() == abs(moment).max()
    want = calc_walls.asked(wall, part)
    assert want["left", "up"][0].max() > 2 * want["right", "up"][0].max()


# ---- the strip -------------------------------------------------------------------------------

def strip(n, width, h, wall=.20, m=0.0, push=0.0, grade=20, **soil):
    row = np.array([[[n, m, push]]])
    return calc_strips.Strip(
        "S", (1,), (0, 0), (10, 0), width, (-h, 0.0), h, wall, row,
        1.4 * row, ["N1"], np.array([False]), code.Concrete(grade), .045,
        soil, 0.0)


def test_the_strip_of_the_book():
    """Bastos, *Sapatas*, example 7: 200 kN/m on 1.90 m by 50 cm."""
    b = strip(200, 1.90, .50, pressure=110)
    m, v = calc_strips.moment(b)
    assert m == pytest.approx(1.4 * 42.50, rel=2e-3)
    # At d past the face; at the face it is 125.3 there.
    assert v == pytest.approx(1.4 * 200 / 1.90 * (.85 - .45), rel=2e-3)
    d = calc_strips.design(b, calc_criteria.Criteria())
    steel = next(c for c in d.verdict.rows if c.name
                 == "Bottom steel of the footing")
    assert steel.limit / CM2 == pytest.approx(3.58, rel=5e-3)
    shear = next(c for c in d.verdict.rows if c.name
                 == "Shear of the footing without stirrups")
    assert shear.value == pytest.approx(175.9, rel=.02)
    along = next(c for c in d.verdict.rows if c.name
                 == "Bars along the strip")
    assert along.limit / CM2 == pytest.approx(.90)
    # With its own weight and that of the earth over it: 105.3 + 12.5.
    ground = next(c for c in d.verdict.rows if c.name
                  == "Pressure on the ground")
    assert ground.value == pytest.approx(200 / 1.9 + 12.5, rel=1e-3)
    assert ground.result == FAIL          # 117.8 over 110


def test_a_strip_pushed_aside():
    b = strip(100, 1.60, .50, m=15, push=12, pressure=200, friction=.5)
    rows = {c.name: c for c in calc_strips.design(
        b, calc_criteria.Criteria()).verdict.rows}
    n = 100 + b.weight
    assert rows["Pressure on the ground"].value == pytest.approx(
        n / 1.6 * (1 + 6 * 15 / n / 1.6))
    assert rows["Turning over"].value == pytest.approx(
        1.4 * 15 / (n / 1.2 * .8), rel=1e-6)
    assert rows["Sliding"].value == pytest.approx(16.8)
    assert rows["Sliding"].result == PASS
    # Half of what bends it goes to each side.
    m, _v = calc_strips.moment(b)
    assert m == pytest.approx(1.4 * (100 * 1.4 / 8 + 7.5), rel=1e-3)
    assert math.isinf(calc_strips.moment(strip(20, 1.0, .5, m=15))[0])

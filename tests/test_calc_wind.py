# SPDX-License-Identifier: GPL-3.0-or-later
"""The wind (core/nbr6123.py, core/calc_wind.py) and how the whole stands
(core/calc_sway.py): against the tables of the code, by hand, and against
buildings worked out by others."""
from __future__ import annotations

import math

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QLineEdit, QTableWidget

from core import (calc_answer, calc_criteria, calc_engine, calc_loads,
                  calc_model, calc_run, calc_store, calc_sway, calc_wind,
                  combinations, presize)
from core import nbr6123 as code
from core.calc_answer import MY, N, Answer
from core.combinations import Case
from tests.test_calc_dialogs import _Views
from tests.test_calc_model import House, room, solid
from tests.test_calc_run import keep, results
from tests.test_steel_code import real
from views import load_dialogs, result_dialogs, wind_dialog

run = pytest.mark.skipif(calc_engine.find_calc() is None,
                         reason="the analysis is not installed")


# ---- the code -------------------------------------------------------------------------

def test_s2_is_that_of_table_3():
    rows = {5: (1.06, 1.04, 1.01, .94, .92, .89, .88, .86, .82, .79, .76, .73,
                .74, .72, .67),
            20: (1.15, 1.14, 1.12, 1.06, 1.04, 1.02, 1.01, .99, .96, .93, .91,
                 .88, .82, .80, .76),
            50: (1.21, 1.21, 1.19, 1.15, 1.13, 1.12, 1.10, 1.09, 1.06, 1.04,
                 1.02, .99, .94, .93, .89),
            200: (1.32, 1.32, 1.31, 1.29, 1.28, 1.28, 1.27, 1.26, 1.25, 1.23,
                  1.21, 1.20, 1.16, 1.16, 1.14)}
    for z, want in rows.items():
        got = [code.s2(z, c, k) for c in range(1, 6) for k in "ABC"]
        assert got == pytest.approx(want, abs=.0051)
    assert code.s2(2, 4, "A") == code.s2(5, 4, "A")
    assert code.s2(8, 5, "A") == code.s2(10, 5, "A") != code.s2(12, 5, "A")
    assert [code.size_class(v) for v in (20, 20.1, 50, 51)] == list("ABBC")


def test_the_drag_of_figure_4():
    # V. Cardoso Santos reads 1.20 and 1.10 on it for his building.
    assert code.drag(14.74, 12, 15.3) == pytest.approx(1.20, abs=.015)
    assert code.drag(12, 14.74, 15.3) == pytest.approx(1.10, abs=.015)
    # On its curves.
    assert code.drag(2.75, 1, 2.75 * .94) == pytest.approx(1.3, abs=.005)
    assert code.drag(.45, 1, .45 * 4.98) == pytest.approx(1.0, abs=.005)
    # Less where the wind is rough (Figure 5), more the taller.
    for r in (.3, .5, 1, 2, 4):
        got = [code.drag(r, 1, r * h) for h in (.5, 1, 3, 6, 15, 40)]
        assert got == sorted(got)
        assert code.drag(r, 1, 2 * r, True) <= code.drag(r, 1, 2 * r) + .01


def test_hills_and_neighbours():
    assert code.s1(5) == 1 and code.s1(5, "valley") == .9
    assert code.s1(5, "top", 2, 20) == 1
    want = 1 + (2.5 - 5 / 20) * math.tan(math.radians(7))
    assert code.s1(5, "top", 10, 20) == pytest.approx(want)
    assert code.s1(5, "top", 50, 20) == pytest.approx(1 + 2.25 * .31)
    assert code.s1(5, "top", 4.5, 20) == pytest.approx(
        1 + 2.25 * math.tan(math.radians(3)) / 2)
    assert code.s1(60, "top", 10, 20) == 1
    assert code.neighbour(5, 20, 10) == 1.3
    assert code.neighbour(20, 20, 10) == pytest.approx(1.15)
    assert code.neighbour(40, 20, 10) == 1


def test_walls_and_roofs_of_tables_6_to_8():
    w = code.walls(30, 10, 5)
    assert (w["A"], w["B"], w["C"], w["D"]) == (.7, -.5, .7, -.3)
    assert (w["A1"], w["A2"], w["A3"], w["C1"], w["C2"]) == (
        -.8, -.4, -.2, -.9, -.5)
    assert code.walls(17.5, 10, 4)["B"] == pytest.approx(-.45)
    assert code.walls(15, 10, 20)["A"] == .8
    assert code.walls(50, 10, 5) is None
    r = code.gable(30, 10, 5, 10)
    assert (r["EFI"], r["GHJ"], r["EG"], r["FH"], r["IJ"]) == (
        -1.2, -.4, -.8, -.6, -.2)
    assert code.gable(10, 10, 5, 25)["EFI"] == pytest.approx(-.2)
    s = code.shed(20, 10, 5, 10)
    assert (s["H"], s["L"], s["near"], s["far"], s["H-"], s["L-"]) == (
        -1, -.5, -1, -.5, -.4, -1)
    assert code.shed(20, 10, 25, 10) is None


# ---- combinations -----------------------------------------------------------------------

OWN = Case("g", "G")
USE = Case("q", "Q", "use", "home", action="q")
WIND = [Case(f"w{k}", "W", "wind", action="w", way=str(k)) for k in (0, 1)]
TILT = [Case(f"t{k}", "T", "tilt", action="t", way=str(k)) for k in (2, 3)]


def test_out_of_plumb_goes_with_the_weights_when_no_wind_blows():
    found = [c.factors for c in combinations.ultimate(
        [OWN, USE, *WIND, *TILT])]
    assert {"g": 1.4, "q": 1.4, "t2": 1.4} in found
    assert {"g": 1.4, "t3": 1.4} in found
    assert not [f for f in found if {"t2", "t3"} <= set(f)]
    assert not [f for f in found if {"w0", "w1"} & set(f)
                and {"t2", "t3"} & set(f)]
    for kind in combinations.SERVICE:
        assert not [c for c in combinations.service([OWN, USE, *TILT], kind)
                    if "t2" in c.factors]


def test_what_is_imposed_counts_or_not():
    moved = Case("s", "S", "set")
    found = [c.factors for c in combinations.ultimate([OWN, USE, moved])]
    for base in ({"g": 1.4}, {"g": 1.4, "q": 1.4}):
        assert base in found and {**base, "s": 1.2} in found
    # Two of them, each by itself, too: one may help where the other harms.
    more = Case("k", "K", "set")
    found = [c.factors for c in combinations.ultimate([OWN, moved, more])]
    assert found == [{"g": 1.4}, {"g": 1.4, "s": 1.2}, {"g": 1.4, "k": 1.2},
                     {"g": 1.4, "s": 1.2, "k": 1.2}]
    warm = [Case("r", "+", "heat", action="h", way="rise"),
            Case("f", "-", "heat", action="h", way="fall")]
    found = [c.factors for c in combinations.ultimate([OWN, USE, *warm])]
    assert {"g": 1.4, "q": 1.4, "r": .72} in found
    assert {"g": 1.4, "q": .7, "f": 1.2} in found
    assert not [f for f in found if {"r", "f"} <= set(f)]


# ---- on a building ------------------------------------------------------------------------

def tower(n: int, side: float = .20, wide=(0, 5, 10), deep=(0, 4),
          high: float = 3.0, more=None):
    def make(link, level):
        kind = presize._sized(link, "column", link.types("column")[0]["id"],
                              (side, side))
        for k in range(1, n + 1):
            for x in wide:
                for y in deep:
                    link.run("column_create", position=(x, y), type=kind,
                             level=level[k - 1], height=high)
            for y in deep:
                link.run("beam_create", start=(wide[0], y), end=(wide[-1], y),
                         level=level[k], top_offset=0)
            for x in wide:
                link.run("beam_create", start=(x, deep[0]), end=(x, deep[-1]),
                         level=level[k], top_offset=0)
            link.run("floor_create", boundary=(
                (wide[0], deep[0]), (wide[-1], deep[0]), (wide[-1], deep[-1]),
                (wide[0], deep[-1])), level=level[k], structural=True,
                **solid(link, .10))
        return more(link, level) if more else {}
    return House(make, tuple(high * k for k in range(n + 1)))


def blow(h, **more) -> None:
    h.run(calc_wind.keep(h.scene, "wind", speed=40.0, **more))


pytestmark = real


def test_the_wind_is_asked_for_and_kept():
    h = House(room, (0, 3))
    assert "wind" not in h.codes()
    h.run(calc_store.set_sections(h.scene, wind=None))
    assert "wind" in h.codes()
    with pytest.raises(calc_wind.Refused):
        calc_wind.keep(h.scene, "wind", speed=80.0)
    blow(h, category=2)
    got = calc_wind.said(h.scene, "wind")
    assert (got["speed"], got["category"], got["group"]) == (40.0, 2, 3)
    assert calc_store.section(h.scene, "wind") == {"speed": 40.0,
                                                   "category": 2}


def test_the_forces_of_the_wind_by_hand():
    h = tower(3)
    blow(h, category=2)
    s = h.now()
    w = s.wind
    assert [round(v, 3) for v in w.sides] == [10, 4] and w.high == 9
    # Along X it is on 4 m, along Y on 10 m.
    assert w.drag == pytest.approx([code.drag(4, 10, 9), code.drag(10, 4,
                                                                   9)])
    q5 = .613 * (40 * .94275) ** 2 / 1000
    assert code.s2(4, 2, "A") == pytest.approx(.94275, abs=1e-4)
    first = w.floors[0]
    assert (first.low, first.high) == (1.5, 4.5)
    assert first.force[0] == pytest.approx(w.drag[0] * q5 * 4 * 3, rel=1e-4)
    assert first.force[1] == pytest.approx(w.drag[1] * q5 * 10 * 3, rel=1e-4)
    assert w.floors[-1].high == 9
    winds = [c for c in s.cases if c.nature == "wind"]
    assert len(winds) == 8
    loads = {c["id"]: c["loads"] for c in s.model["cases"]}
    along = loads["wind|0+"][0]
    # Off the middle by 7.5 % of the side it is on.
    assert along["at"] == pytest.approx([5, 2 + .075 * 4])
    assert loads["wind|3-"][0]["at"] == pytest.approx([5 - .75, 2])
    assert loads["wind|1+"][0]["f"][0] == pytest.approx(-along["f"][0])
    # With neighbours twice as much, and a floor of another width.
    blow(h, neighbours=True, width={"n2": [0.0, None]}, drag=[1.0, None])
    s = h.now()
    loads = {c["id"]: c["loads"] for c in s.model["cases"]}
    assert loads["wind|0+"][0]["at"] == pytest.approx([5, 2.6])
    assert s.wind.floors[1].force[0] == 0 and s.wind.drag[0] == 1
    blow(h, off={"2": True, "3": True})
    assert len([c for c in h.now().cases if c.nature == "wind"]) == 4


def test_a_building_askew_is_pushed_square_to_its_sides():
    turn = math.radians(30)

    def make(link, level):
        def at(x, y):
            return (x * math.cos(turn) - y * math.sin(turn),
                    x * math.sin(turn) + y * math.cos(turn))
        ring = [at(*p) for p in ((0, 0), (8, 0), (8, 4), (0, 4))]
        return room(link, level, ring)
    h = House(make, (0, 3))
    blow(h)
    s = h.now()
    assert s.wind.turn == pytest.approx(30, abs=.1)
    assert sorted(s.wind.sides) == pytest.approx([4, 8], abs=.01)
    f = next(c["loads"][0]["f"] for c in s.model["cases"]
             if c["id"] == "wind|0+")
    assert math.degrees(math.atan2(f[1], f[0])) == pytest.approx(30, abs=.1)


def test_out_of_plumb_against_the_wind():
    h = tower(3)
    h.run(calc_wind.keep(h.scene, "sway", tilt=True))
    s = h.now()
    # No wind: by itself, no less than 1/300 (11.3.3.4.1).
    spread = math.sqrt((1 + 1 / 6) / 2)
    whole = sum(r[k] for r in s.table for k in ("own", "use"))
    each = whole / 3
    assert [p[3] for p in s.wind.plumb] == ["tilt", "tilt"]
    # 1/(100·√9) is 1/300 as it is.
    assert s.wind.plumb[0][2] == pytest.approx(spread / 300)
    assert s.wind.plumb[0][1] == pytest.approx(
        spread / 300 * each * (3 + 6 + 9), rel=1e-3)
    assert {c.id for c in s.cases if c.nature == "tilt"} == {
        f"tilt|{k}" for k in range(4)}
    f = next(c["loads"] for c in s.model["cases"] if c["id"] == "tilt|0")
    assert sum(x["f"][0] for x in f) == pytest.approx(whole * spread / 300,
                                                      rel=1e-3)
    # A strong wind is alone; one in between goes with it.
    blow(h)
    s = h.now()
    assert [p[3] for p in s.wind.plumb] == ["wind", "wind"]
    assert not [c for c in s.cases if c.nature == "tilt"]
    h.run(calc_wind.keep(h.scene, "wind", drag=[.12, None]))
    s = h.now()
    assert [p[3] for p in s.wind.plumb] == ["both", "wind"]
    loads = {c["id"]: c["loads"] for c in s.model["cases"]}
    assert s.wind.beside["wind|0+"] == "tilt|0"
    pushed = sum(x["f"][0] for c in ("wind|0+", "tilt|0") for x in loads[c])
    assert pushed == pytest.approx(sum(
        r.force[0] for r in s.wind.floors) + whole * spread / 300, rel=1e-3)
    sets = {a["id"]: {x["id"]: x["factors"] for x in a["sets"]}
            for a in s.model["analyses"]}
    assert sets["sway"]["wind|0+"] == {"wind|0+": 1, "tilt|0": 1}
    # In service it is not out of plumb.
    assert sets["cases"]["plain|wind|0+"] == {"wind|0+": 1}
    # Where no wind blows that way, by itself.
    assert not [c for c in s.cases if c.nature == "tilt"]
    h.run(calc_wind.keep(h.scene, "wind", off={"1": True}))
    assert [c.id for c in h.now().cases if c.nature == "tilt"] == ["tilt|1"]
    h.run(calc_wind.keep(h.scene, "wind", off={}))
    # Next to none: only out of plumb, and the wind is for the drift alone.
    h.run(calc_wind.keep(h.scene, "wind", drag=[.01, None]))
    s = h.now()
    assert s.wind.plumb[0][3] == "tilt"
    assert not [c for c in combinations.ultimate(s.cases)
                if any(k.startswith(("wind|0", "wind|1")) for k in c.factors)]
    assert [c for c in combinations.service(s.cases, "frequent")
            if "wind|0+" in c.factors]


def _blocks(*of, high: float = 1.5):
    """Buildings of 8 x 6 m side by side: ``(x, levels of its floors)``."""
    def make(link, level):
        for x, floors in of:
            ring = [(x, 0), (x + 8, 0), (x + 8, 6), (x, 6)]
            for a, b in zip((0, *floors), floors):
                for p in ring:
                    link.run("column_create", position=p, level=level[a],
                             height=high * (b - a))
                for p, q in zip(ring, ring[1:] + ring[:1]):
                    link.run("beam_create", start=p, end=q, level=level[b],
                             top_offset=0)
                link.run("floor_create", boundary=ring, level=level[b],
                         structural=True, **solid(link, .10))
        return {}
    return House(make, tuple(high * k for k in range(6)))


def _forces(s) -> dict:
    out: dict = {}
    for f in s.wind.floors:
        out.setdefault(round(f.plan[0]), []).append(f.force)
    return out


def test_each_building_has_its_own_wind():
    """Two side by side, their floors at other heights, have each what it has
    by itself; and are two plates on a storey they share."""
    one, two = (0, (2, 4)), (14, (3, 5))
    alone = {}
    for b in (one, two):
        h = _blocks(b)
        blow(h)
        alone.update(_forces(h.now()))
    h = _blocks(one, two)
    blow(h)
    s = h.now()
    assert len(s.wind.blocks) == 2
    got = _forces(s)
    for x in (0, 14):
        assert np.array(got[x]) == pytest.approx(np.array(alone[x]))
    h = _blocks(one, (14, (2, 4)))
    blow(h)
    s = h.now()
    assert [len(f["nodes"]) for f in s.model["floors"]] == [4] * 4
    assert [f["id"] for f in s.model["floors"]] == ["p1", "p1/2", "p2",
                                                    "p2/2"]
    got = _forces(s)
    assert np.array(got[0]) == pytest.approx(np.array(alone[0]))
    assert np.array(got[14]) == pytest.approx(np.array(alone[0]))
    # Each weighs on its own.
    kn = calc_sway.weights(s)["own"]
    assert kn["p1"][0] == pytest.approx(kn["p1/2"][0])
    assert (kn["p1"][1], kn["p1/2"][1]) == pytest.approx((4, 18), abs=.05)


def test_beams_make_one_building_of_two_slabs():
    def make(link, level):
        for x in (0, 7):
            room(link, level, [(x, 0), (x + 4, 0), (x + 4, 6), (x, 6)],
                 beams=False)
            for u in (x, x + 4):
                link.run("beam_create", start=(u, 0), end=(u, 6),
                         level=level[1], top_offset=0)
        for y in (0, 6):                  # drawn whole over both
            link.run("beam_create", start=(0, y), end=(11, y),
                     level=level[1], top_offset=0)
        return {}
    h = House(make, (0, 3))
    blow(h)
    s = h.now()
    assert len(s.model["floors"]) == 2 and len(s.wind.blocks) == 1
    # The face the wind along X is on is one, and theirs in halves.
    front = [f.force[0] for f in s.wind.floors]
    q = code.pressure(40 * code.s2(3, 4, "A"))
    assert front[0] == pytest.approx(front[1])
    assert sum(front) == pytest.approx(s.wind.drag[0] * q * 6 * 1.5, rel=.02)
    # Each is pushed at its own middle.
    assert [f.plan for f in s.wind.floors] == [
        pytest.approx((x, 0, x + 4, 6), abs=.01) for x in (0, 7)]
    assert [f.middle[1] for f in s.wind.floors] == pytest.approx([2, 9])


def test_a_floor_that_is_mostly_open_is_told():
    def make(link, level):
        out = room(link, level, slab=False)
        link.run("floor_create", boundary=[(0, 0), (4, 0), (4, 4), (0, 4)],
                 level=level[1], structural=True, **solid(link, .10))
        return out
    assert "floor-open" not in House(make, (0, 3)).codes()
    area = calc_model.Polygon([(0, 0), (4, 0), (4, 4), (0, 4)], [
        [(1, 1), (3.2, 1), (3.2, 3.2), (1, 3.2)]])
    h = House(make, (0, 3))
    s = h.now()
    told = []

    class Make:
        floors: list = []

        @staticmethod
        def tell(code_, *_a, **_k):
            told.append(code_)
    calc_model._Make._as_one(Make(), s.storeys[0], calc_model.Plate(
        "p1", "p1", "1", 3, area), ["a", "b"])
    assert told == ["floor-open"]


def test_the_ground_is_at_zero_over_a_basement():
    h = _blocks((0, (2, 4)))
    assert h.now().wind.base == 0

    def make(link, level):
        for k in (1, 2, 3):
            room(link, level, k=k)
        return {}
    h = House(make, (-3, 0, 3, 6))
    blow(h)
    w = h.now().wind
    assert w.base == 0 and w.high == pytest.approx(6, abs=.05)
    assert w.floors[1].force[0] > w.floors[0].force[0] > 0


def test_a_lobby_leaves_no_wind_out():
    """A floor under a part of the next one takes the wind of its own width;
    the rest goes to the one over."""
    def make(link, level):
        for y in (0, 10):
            for x in (0, 5):
                link.run("column_create", position=(x, y), level=level[0],
                         height=6)
        for x in (0, 5):
            link.run("column_create", position=(x, 4), level=level[0],
                     height=6)
        for k, deep in ((1, 4), (2, 10)):
            ring = [(0, 0), (5, 0), (5, deep), (0, deep)]
            for p, q in zip(ring, ring[1:] + ring[:1]):
                link.run("beam_create", start=p, end=q, level=level[k],
                         top_offset=0)
            link.run("floor_create", boundary=ring, level=level[k],
                     structural=True, **solid(link, .10))
        return {}
    h = House(make, (0, 3, 6))
    blow(h, category=2, drag=[1.0, 1.0])
    w = h.now().wind
    q = code.pressure(40 * code.s2(4, 2, "A"))
    low, top = (f.force[0] for f in w.floors)
    assert low == pytest.approx(q * 4 * 3, rel=.01)
    assert top == pytest.approx(q * (4 * 1.5 + 6 * 3), rel=.03)
    # And is pushed nearer to where nothing else holds the face.
    assert w.floors[1].middle[0] > 5.5


def test_a_tall_building_beside_and_a_rough_wind():
    # 6.4.4: s/d* of 1 and 3; of the roof, 0.5 and 3.
    assert code.neighbour(5, 20, 10, roof=True) == pytest.approx(1.3)
    assert code.neighbour(30, 20, 10, roof=True) == 1
    assert code.neighbour(10, 20, 10, roof=True) == pytest.approx(1.24)
    assert code.neighbour(10, 20, 10) == pytest.approx(1.3)
    # 6.1.3.1: over a third as deep as wide, and up to 80 m.
    assert code.is_rough(9, 4, 20) and not code.is_rough(12, 4, 20)
    assert not code.is_rough(10, 10, 81)
    h = tower(2, wide=(0, 6, 12), deep=(0, 3.5))
    blow(h, rough=True)
    s = h.now()
    assert "wind-calm" in {p.code for p in s.problems}
    assert s.wind.drag[1] == pytest.approx(code.drag(12, 3.5, 6))
    assert s.wind.drag[0] == pytest.approx(code.drag(3.5, 12, 6, True))
    assert s.wind.figure == [5, 4]
    blow(h, rough=False, neighbours=True)
    assert "wind-gap" in {p.code for p in h.now().problems}


def test_what_swings_slowly_is_refused():
    assert code.period(63) < 1 < code.period(64)

    def make(link, level):
        for p in ((0, 0), (8, 0), (8, 8), (0, 8)):
            link.run("column_create", position=p, level=level[0], height=70)
        ring = [(0, 0), (8, 0), (8, 8), (0, 8)]
        for p, q in zip(ring, ring[1:] + ring[:1]):
            link.run("beam_create", start=p, end=q, level=level[1],
                     top_offset=0)
        link.run("floor_create", boundary=ring, level=level[1],
                 structural=True, **solid(link, .10))
        return {}
    h = House(make, (0, 70))
    blow(h)
    s = h.now()
    assert not s.ready and "wind-slow" in {p.code for p in s.problems}
    assert not [c for c in s.cases if c.nature == "wind"]
    # With walls that take it, 0.012 h; with no wind, it goes on.
    blow(h, walls=True)
    assert h.now().ready and h.now().wind.period == pytest.approx(.89)
    h.run(calc_wind.keep(h.scene, "wind", speed=0, walls=False))
    assert h.now().ready


def test_how_far_out_of_plumb_by_what_it_is():
    def one(link, level):
        link.run("column_create", position=(0, 0), level=level[0], height=3)
        link.run("beam_create", start=(0, 0), end=(1.5, 0), level=level[1],
                 top_offset=0)
        return {}

    def flat(link, level):
        out = room(link, level)
        for n in range(4):
            link.run("elements_delete", ids=[out[f"v{n}"]])
        return out
    slants = {}
    for name, make in (("one", one), ("flat", flat), ("beams", room)):
        h = House(make, (0, 4))
        h.run(calc_wind.keep(h.scene, "sway", tilt=True))
        slants[name] = h.now().wind.plumb[0][2]
    assert slants["one"] == pytest.approx(1 / 200)
    assert slants["flat"] == pytest.approx(1 / 200)     # θa = θ1
    assert slants["beams"] == pytest.approx(math.sqrt(1.25 / 2) / 200)


# ---- how the whole stands ---------------------------------------------------------------------

def ideal(floors: int, side: float, middle: float) -> House:
    """The idealised buildings of V. Vieira, S. Rodrigues Junior and L.
    Veloso, *Global stability analysis of reinforced concrete buildings using
    the γz coefficient*, IBRACON Structures and Materials Journal 10 (2017):
    two bays of 5 m each way, beams of 20 x 45, slabs of 12 cm, C30."""
    zs = (0, *(1.5 + 3 * k for k in range(floors)))

    def make(link, level):
        like = link.types("column")[0]["id"]
        outer, inner = (presize._sized(link, "column", like, (v, v))
                        for v in (side, middle))
        beam = presize._sized(link, "beam", link.types("beam")[0]["id"],
                              (.20, .45))
        slab = solid(link, .12)
        for k in range(1, floors + 1):
            for x in (0, 5, 10):
                for y in (0, 5, 10):
                    link.run("column_create", position=(x, y),
                             level=level[k - 1], height=zs[k] - zs[k - 1],
                             type=inner if x == y == 5 else outer)
            for v in (0, 5, 10):
                for ends in (((0, v), (10, v)), ((v, 0), (v, 10))):
                    link.run("beam_create", start=ends[0], end=ends[1],
                             level=level[k], top_offset=0, type=beam)
            link.run("floor_create", boundary=((0, 0), (10, 0), (10, 10),
                                               (0, 10)), level=level[k],
                     structural=True, **slab)
        return {}
    h = House(make, zs)
    h.run(calc_criteria.keep(h.scene, calc_criteria.changed(
        calc_criteria.of(h.scene), grade=dict.fromkeys(
            ("foundation", "column", "beam", "slab"), 30))[0]))
    for k in range(1, floors + 1):
        h.run(calc_loads.keep(h.scene, "storeys", f"n{k}", use="home.living",
                              finish=1.0))
        for v in (0, 5, 10):
            for ends in ([[0, v], [10, v]], [[v, 0], [v, 10]]):
                h.run(calc_loads.put_item(h.scene, {
                    "kind": "line", "name": "wall", "level": f"n{k}",
                    "value": 5.4, "points": ends}))
    h.run(calc_wind.keep(h.scene, "wind", speed=30.0))
    # As they do: 15.3.1, with γf3 = 1.1.
    h.run(calc_wind.keep(h.scene, "sway", gf3=True))
    return h


@run
@pytest.mark.parametrize("side, middle, gz, how", [
    (.22, .25, 1.10, "gz"), (.16, .19, 1.31, "pdelta")])
def test_gamma_z_of_buildings_worked_out_by_others(side, middle, gz, how):
    h = ideal(5, side, middle)
    made = results(h.now())
    for case in ("wind|0+", "wind|2-"):
        row = made.summary["sway"]["cases"][case]
        assert row["gz"] == pytest.approx(gz, rel=.012)
        assert row["how"] == how
    # With P-Δ the feet ask for about as much more.
    if how == "pdelta":
        assert row["more"] == pytest.approx(row["gz"], rel=.10)


def post(h: float = 4.0, side: float = .30):
    """A slab on four columns whose beams bend next to nothing: each column
    is held at its foot and guided at its top."""
    def make(link, level):
        out = room(link, level)
        kind = presize._sized(link, "column", link.types("column")[0]["id"],
                              (side, side))
        link.run("elements_set_type", type=kind, ids=[
            out[f"c{n}"] for n in range(4)])
        beam = presize._sized(link, "beam", link.types("beam")[0]["id"],
                              (.40, 1.60))
        link.run("elements_set_type", type=beam, ids=[
            out[f"v{n}"] for n in range(4)])
        return out
    return House(make, (0, h))


@run
def test_alpha_and_the_drift_by_hand():
    h = post()
    blow(h, drag=[1.0, 1.0])
    s = h.now()
    made = results(s)
    w = made.summary["sway"]
    force = s.wind.floors[0].force[0]
    e = s.bars[next(iter(s.bars))].section.e
    bar = next(b for b in s.bars.values() if b.kind == "column")
    # Between the foot and 0.3 h under the axis of the beam it bends.
    row = next(r for r in w["drift"] if r["axis"] == 0)
    free = 4 - .8 - .8 + .3 * .3
    low = force * free ** 3 / (12 * 4 * e * bar.section.i)
    high = force * 4 ** 3 / (12 * 4 * e * bar.section.i)
    assert .3 * low < row["whole"] < 1.25 * .3 * high
    assert row["between"] == pytest.approx(row["whole"])
    assert w["limits"] == (1700, 850) and w["part"] == .3
    # α: a cantilever as stiff has EI = F H³ / 3δ.
    drift = row["whole"] / .3
    got = w["cases"]["wind|0+"]
    whole = sum(r[k] for r in s.table for k in ("own", "use"))
    assert got["alpha"] == pytest.approx(4 * math.sqrt(whole / (
        1.1 * force * 4 ** 3 / (3 * drift))), rel=.06)
    assert got["alpha_limit"] == pytest.approx(.3) and w["storeys"] == 1
    assert got["how"] == ("first" if got["alpha"] <= .3 else "pdelta")


@run
def test_p_delta_against_the_exact_solution():
    """Four columns held at the foot and guided at the top, slender and
    heavy: the drift grows by 1/(1 - P/Pcr), near enough."""
    h = post(6.0, .20)
    h.run(calc_loads.put_item(h.scene, {
        "kind": "area", "name": "load", "level": "n1", "value": 25.0,
        "points": [[0, 0], [4, 0], [4, 6], [0, 6]]}))
    blow(h)
    h.run(calc_wind.keep(h.scene, "sway", second="always"))
    s = h.now()
    made = results(s)
    row = made.summary["sway"]["cases"]["wind|0+"]
    assert row["how"] == "pdelta"
    a = Answer(s, made)
    k = a.order.index("wind|0+")
    foot = abs(sum(f["f"][k, 4] for f in a.feet()))
    h.run(calc_wind.keep(h.scene, "sway", second="auto"))
    down, whole = calc_sway.heaviest(s, next(
        c for c in s.cases if c.id == "wind|0+"))
    bar = next(b for b in s.bars.values() if b.kind == "column")
    ei = .88 * bar.section.e * bar.section.i
    free = 6 - .8
    grown = 1 / (1 - whole / 4 / (math.pi ** 2 * ei / free ** 2))
    assert row["more"] == pytest.approx(grown, rel=.12) and grown > 1.05
    assert foot > 0 and row["turns"] >= 2


@run
def test_by_gamma_z_the_wind_pushes_harder():
    h = ideal(5, .22, .25)
    s = h.now()
    made = results(s)
    row = made.summary["sway"]["cases"]["wind|0+"]
    assert row["how"] == "gz"
    calc = calc_engine.Calc()
    got = calc.analyse(s.model)
    calc.close()
    soft = next(x for x in got["analyses"] if x["id"] == "sway")
    one = next(r for r in soft["sets"] if r["id"] == "wind|0+")
    a = Answer(s, made)
    push = sum(f["f"][a.order.index("wind|0+"), 0] for f in a.feet())
    first = -one["reacted"][0]
    assert push == pytest.approx(.95 * row["gz"] * first, rel=1e-4)
    assert first == pytest.approx(sum(f.force[0] for f in s.wind.floors),
                                  rel=1e-4)


@run
def test_in_service_the_wind_is_of_the_whole_section():
    """What the ultimate takes is cracked and in the second order; in service
    it is neither, nor out of plumb."""
    h = ideal(5, .22, .25)
    h.run(calc_wind.keep(h.scene, "sway", tilt=True))
    h.run(calc_wind.keep(h.scene, "wind", drag=[.12, .12]))
    s = h.now()
    assert s.wind.beside
    made = results(s)
    a = Answer(s, made)
    calc = calc_engine.Calc()
    got = calc.analyse(s.model)
    whole = calc.bars("cases", count=calc_run.PLACES)
    calc.close()
    b = next(b.id for b in s.bars.values() if b.kind == "beam")
    p, q = a._at[b]
    at = {i: k for k, i in enumerate(a.order)}
    case, plain = "wind|0+", calc_wind.PLAIN + "wind|0+"
    assert a.f[at[plain], p:q, MY] == pytest.approx(np.asarray(
        whole[b][plain])[:, 1 + MY], abs=1e-3)
    assert np.abs(a.f[at[case], p:q, MY]).max() > 1.2 * np.abs(
        a.f[at[plain], p:q, MY]).max()
    for kind, own, other in (("ultimate", case, plain),
                             ("frequent", plain, case)):
        _found, rows = a.combos(kind)
        assert rows[:, at[own]].any() and not rows[:, at[other]].any()
    # The drift is that of the wind alone.
    sets = {x["id"]: x for x in got["analyses"][0]["sets"]}
    moved = calc_sway.Moved(s, list(sets.values()), list(sets))
    most = max(abs(moved.node(calc_wind.PLAIN + c, b.j)[0])
               for c in s.wind.beside if c[5] in "01"
               for b in s.bars.values() if b.kind == "column")
    row = made.summary["sway"]["drift"]
    assert max(r["whole"] for r in row if r["axis"] == 0) == pytest.approx(
        .3 * most, rel=1e-3)


@run
def test_a_low_building_beside_does_not_make_a_tower_low():
    """Each is taken by its own storeys, and the case as the one that asks for
    the most is."""
    def tower_(annex):
        def more(link, level):
            if annex:
                room(link, level, [(20, 0), (24, 0), (24, 4), (20, 4)])
            return {}
        h = tower(5, .16, more=more)
        blow(h)
        s = h.now()
        return s, results(s).summary["sway"]
    s, alone = tower_(False)
    s2, both = tower_(True)
    assert len(s2.wind.blocks) == 2 and both["storeys"] == 5
    for case, row in alone["cases"].items():
        assert row["how"] in ("gz", "pdelta", "none")
        assert both["cases"][case]["how"] == row["how"]
        assert both["cases"][case]["gz"] == pytest.approx(row["gz"], rel=1e-3)
    assert "gz" in {r["how"] for r in alone["cases"].values()}
    assert not any(r["few"] for r in both["cases"].values())
    assert not [t for t, _i in result_dialogs.judged(s2, both)
                if "15.7.3" in t]


@run
def test_too_slender_to_stand_says_which_case_and_how_much():
    h = ideal(8, .14, .14)
    last = calc_run.Run(h.now())
    last.run()
    events = []
    while not last.events.empty():
        events.append(last.events.get())
    kind, text, _pieces = events[-1]
    assert kind == "wrong" and "Wind" in text and "γz" in text
    assert "|" not in text


@run
def test_under_four_storeys_p_delta_is_said_not_to_be_backed():
    h = shed({"Gable": {"slope": .18, "ridge_deg": 0.0}})
    blow(h, category=2)
    h.run(calc_wind.keep(h.scene, "sway", second="always"))
    s = h.now()
    w = results(s).summary["sway"]
    assert w["storeys"] == 1 and len(w["light"]) == len(s.stacks)
    said = " ".join(t for t, _i in result_dialogs.judged(s, w))
    assert "15.7.3" in said and "0.1·Ac·fcd" in said and "P-Δ" in said
    # And from four up what is said is what was done.
    h = ideal(5, .22, .25)
    h.run(calc_wind.keep(h.scene, "sway", second="always"))
    s = h.now()
    said = " ".join(t for t, _i in result_dialogs.judged(
        s, results(s).summary["sway"]))
    assert "P-Δ" in said and "0.95" not in said


@run
def test_the_middles_of_mass_and_of_stiffness():
    h = tower(1, more=lambda link, level: {"big": link.run(
        "column_create", position=(0, 2), level=level[0], height=3,
        type=presize._sized(link, "column", link.types("column")[0]["id"],
                            (.20, 1.20)))["id"]})
    blow(h)
    s = h.now()
    w = results(s).summary["sway"]["centres"][0]
    assert w["mass"][1] == pytest.approx(2, abs=.02)
    assert 4 < w["mass"][0] < 5.05
    # The wide column holds along y: a push that way turns the floor unless
    # it is by it.
    assert w["stiff"][0] < 2.0
    assert w["stiff"][1] == pytest.approx(2, abs=.05)
    plain = results(tower(1).now()).summary["sway"]["centres"][0]
    assert plain["stiff"] == pytest.approx((5, 2), abs=.02)


@run
def test_the_period_is_that_of_a_mass_on_springs():
    h = post()
    s = h.now()
    w = results(s).summary["sway"]
    blow(h, drag=[1.0, 1.0])
    s = h.now()
    got = results(s).summary["sway"]
    # Its stiffness from the drift under the wind.
    row = next(r for r in got["drift"] if r["axis"] == 1)
    k = s.wind.floors[0].force[1] / (row["whole"] / .3)
    dead = sum(r["own"] for r in s.table) + .3 * sum(
        r["use"] for r in s.table)
    columns = 4 * 4 * bar_weight(s)
    want = 2 * math.pi * math.sqrt((dead - columns / 2) / 9.80665 / k)
    assert w["period"] == pytest.approx(want, rel=.10)


def bar_weight(s) -> float:
    return next(b.weight for b in s.bars.values() if b.kind == "column")


# ---- imposed ------------------------------------------------------------------------------------

@run
def test_a_support_that_goes_down():
    def make(link, level):
        out = {}
        for n, x in enumerate((0, 5, 10)):
            out[f"c{n}"] = link.run("column_create", position=(x, 0),
                                    level=level[0], height=3)["id"]
        out["b"] = link.run("beam_create", start=(0, 0), end=(10, 0),
                            level=level[1], top_offset=0)["id"]
        return out
    h = House(make, (0, 3))
    c = h.ids["c1"]
    h.run(calc_wind.keep(h.scene, "sway", settle={str(c): .01}))
    s = h.now()
    assert [k.nature for k in s.cases if k.id == "set|settle"] == ["set"]
    a = Answer(s, results(s))
    of = a.line(s.lines[0])
    m = a.summed(of, "case:set|settle")[:, MY]
    e, i = (getattr(s.bars[s.lines[0].bars[0]].section, k) for k in "ei")
    middle = m[np.abs(of.x - 5).argmin()]
    # Between 3EIδ/L² (ends free to turn) and 6EIδ/L² (held).
    assert 3 * e * i * .01 / 25 < middle < 6.6 * e * i * .01 / 25


@run
def test_warmer_a_frame_opens_and_a_free_one_feels_nothing():
    h = tower(1)
    h.run(calc_wind.keep(h.scene, "sway", rise=15.0, fall=10.0, shrink=True))
    s = h.now()
    a = Answer(s, results(s))
    assert {"heat|rise", "heat|fall", "set|shrink"} <= set(a.order)
    k = a.order.index("heat|rise")
    # The outer columns lean out by αΔT·L of half the floor.
    corner = next(b for b in s.bars.values() if b.kind == "column"
                  and b.a == (0, 0))
    x, f = a.bar(corner.id)
    assert abs(f[k, 0, MY]) > .5
    assert np.abs(f[k, :, N]).max() < 5
    warm, cold, dry = (a.f[a.order.index(i)] for i in (
        "heat|rise", "heat|fall", "set|shrink"))
    assert cold == pytest.approx(-warm * 10 / 15, abs=.02)
    # Shrinking is being 15 °C colder.
    assert dry == pytest.approx(-warm, abs=.02)
    assert sum(f["f"][k, 2] for f in a.feet()) == pytest.approx(0, abs=.01)


# ---- a shed ------------------------------------------------------------------------------------------

def shed(shape, long: int = 4):
    """Frames 5 m apart, 10 m wide and 5 m high, under a light roof; its wall
    and roof coefficients are those of a/b and h/b."""
    def make(link, level):
        out = {}
        for k in range(long + 1):
            for y in (0, 10):
                link.run("column_create", position=(5 * k, y),
                         level=level[0], height=5)
            link.run("beam_create", start=(5 * k, 0), end=(5 * k, 10),
                     level=level[1], top_offset=0)
        for y in (0, 10):
            link.run("beam_create", start=(0, y), end=(5 * long, y),
                     level=level[1], top_offset=0)
        out["roof"] = link.run("roof_create", boundary=(
            (0, 0), (5 * long, 0), (5 * long, 10), (0, 10)), level=level[1],
            offset=0, overhang=0)["id"]
        link.run("element_set", id=out["roof"], params={"shape": shape})
        return out
    h = House(make, (0, 5))
    h.run(calc_loads.keep(h.scene, "roofs", h.ids["roof"], finish=.2,
                          way=0.0))
    return h


def _sum(s, case: str) -> np.ndarray:
    """All that a case puts on, kN."""
    out = np.zeros(3)
    at = {m["id"]: m for m in s.model["members"]}
    for x in next(c["loads"] for c in s.model["cases"] if c["id"] == case):
        if x["type"] == "line":
            out += np.array(x["dir"]) * sum(x["q"]) / 2 * (x["to"]
                                                           - x["from"])
        elif x["type"] == "point":
            out += x["f"][:3]
        assert x["type"] in ("line", "point") and x["member"] in at
    return out


def test_the_wind_on_a_shed_by_hand():
    slope = math.tan(math.radians(10))
    h = shed({"Gable": {"slope": slope, "ridge_deg": 0.0}})
    blow(h, category=2)
    s = h.now()
    assert not s.wind.floors
    assert len([c for c in s.cases if c.nature == "wind"]) == 8
    q = code.pressure(40 * code.s2(5, 2, "A"))
    # Across the ridge (+Y), 20 x 10 x 5: +0.7 and -0.5 on the long walls;
    # -1.2 and -0.4 on the roof; -0.3 inside.
    got = _sum(s, "wind|2" + "0")
    walls = q * (.7 + .3 - (-.5 + .3)) * 20 * 5
    up = -q * ((-1.2 + .3) + (-.4 + .3)) * 20 * 5
    # The roof pushes along its slopes, too.
    along = q * slope * ((-1.2 + .3) - (-.4 + .3)) * 20 * 5
    assert got[1] == pytest.approx(walls + along, rel=.01)
    assert got[2] == pytest.approx(up, rel=.01)
    assert abs(got[0]) < 1e-6
    # Along it (+X), nothing inside: +0.7 and -0.3 on the ends.
    got = _sum(s, "wind|01")
    assert got[0] == pytest.approx(q * 1.0 * 10 * 5, rel=.02)
    # Near, then farther, then the other half: 0.8, 0.6, 0.2.
    want = q * 10 * (5 * .8 + 5 * .6 + 10 * .2)
    assert got[2] == pytest.approx(want, rel=.02)
    assert abs(got[1]) < .02 * want
    # What is inside pushes every way alike.
    more = _sum(s, "wind|00") - got
    assert more[0] == pytest.approx(0, abs=.02 * q * 50)
    assert more[2] == pytest.approx(-q * .3 * 200, rel=.01)


def test_each_frame_has_the_roof_that_is_over_it():
    """The parts of Table 7 end between the frames: what is between two of
    them goes to both, the nearer the more, whatever part it is of."""
    slope = math.tan(math.radians(10))
    h = shed({"Gable": {"slope": slope, "ridge_deg": 0.0}}, 5)
    blow(h, category=2, inside="own", inside_own=[0.0, 0.0])
    s = h.now()
    q = code.pressure(40 * code.s2(5, 2, "A"))
    ce, deep = code.gable(25, 10, 5, 10), code.end_zone(25, 10, 5)
    got: dict = {}
    for x in next(c["loads"] for c in s.model["cases"]
                  if c["id"] == "wind|0"):
        if x["type"] == "point":
            b = s.bars[x["member"]]
            got[b.a[0]] = got.get(b.a[0], 0.0) + x["f"][2]

    at = (np.arange(25000) + .5) / 1000
    on = np.where(at < deep, ce["EG"], np.where(at < 12.5, ce["FH"],
                                                ce["IJ"]))
    for x, kn in got.items():
        near = np.clip(1 - np.abs(at - x) / 5, 0, 1)
        assert kn == pytest.approx(-q * 10 * (on * near).sum() / 1000,
                                   rel=1e-3)
    assert len(got) == 6
    # On the beams of the eaves, the wind across it: the moments add up, too.
    h.run(calc_loads.keep(h.scene, "roofs", h.ids["roof"], way=90.0))
    got = {}
    for x in next(c["loads"] for c in h.now().model["cases"]
                  if c["id"] == "wind|2"):
        if x["type"] == "point":
            b = s.bars[x["member"]]
            got[b.a[1]] = got.get(b.a[1], 0.0) + x["f"][2]
    q = code.pressure(40 * code.s2(5, 2, "B"))
    assert got[0] == pytest.approx(q * 25 * 5 * (.75 * 1.2 + .25 * .4),
                                   rel=1e-3)
    assert got[10] == pytest.approx(q * 25 * 5 * (.25 * 1.2 + .75 * .4),
                                    rel=1e-3)


def test_a_part_floor_in_a_shed_leaves_the_walls_to_the_columns():
    def make(floor):
        def made(link, level):
            for k in range(5):
                for y in (0, 10):
                    for j in (0, 1):
                        link.run("column_create", position=(5 * k, y),
                                 level=level[j], height=3)
                link.run("beam_create", start=(5 * k, 0), end=(5 * k, 10),
                         level=level[2], top_offset=0)
            for y in (0, 10):
                link.run("beam_create", start=(0, y), end=(20, y),
                         level=level[2], top_offset=0)
            if floor:
                ring = [(0, 0), (5, 0), (5, 4), (0, 4)]
                for p in ring[2:]:
                    link.run("column_create", position=p, level=level[0],
                             height=3)
                for p, q in zip(ring, ring[1:] + ring[:1]):
                    link.run("beam_create", start=p, end=q, level=level[1],
                             top_offset=0)
                link.run("floor_create", boundary=ring, level=level[1],
                         structural=True, **solid(link, .10))
            return {"roof": link.run("roof_create", boundary=(
                (0, 0), (20, 0), (20, 10), (0, 10)), level=level[2],
                offset=0, overhang=0)["id"]}
        h = House(made, (0, 3, 6))
        h.run(calc_loads.keep(h.scene, "roofs", h.ids["roof"], finish=.2))
        blow(h, category=2)
        return h.now()
    bare, with_ = make(False), make(True)
    assert not with_.wind.floors
    assert "wind-inside" in {p.code for p in with_.problems}
    for case in ("wind|00", "wind|21"):
        assert _sum(with_, case) == pytest.approx(_sum(bare, case), abs=.01)


def test_over_a_core_with_shafts_the_wind_starts_at_the_last_floor():
    """Four columns go past the roof about a core of stairs and lifts, which
    the floors leave open: what they take is over the last floor alone, the
    rest is on the floors already."""
    def make(link, level):
        core = [(x, y) for x in (4, 7) for y in (0, 6)]
        for p in [(x, y) for x in (0, 11) for y in (0, 6)] + core:
            for k in range(3 if p in core else 2):
                link.run("column_create", position=p, level=level[k],
                         height=3)
        for k in (1, 2):
            for y in (0, 6):
                link.run("beam_create", start=(0, y), end=(11, y),
                         level=level[k], top_offset=0)
            for x in (0, 4, 7, 11):
                link.run("beam_create", start=(x, 0), end=(x, 6),
                         level=level[k], top_offset=0)
            for a, b in ((0, 4), (7, 11)):
                link.run("floor_create", boundary=(
                    (a, 0), (b, 0), (b, 6), (a, 6)), level=level[k],
                    structural=True, **solid(link, .10))
            link.run("floor_create", boundary=(
                (4, 2), (7, 2), (7, 4), (4, 4)), level=level[k],
                structural=True, **solid(link, .10))
    h = House(make, (0, 3, 6, 9))
    blow(h, category=2)
    s = h.now()
    low = [s.nodes[s.bars[x["member"]].i][2] for c in s.model["cases"]
           if c["id"].startswith("wind") for x in c["loads"]
           if x["type"] == "line"]
    assert low and min(low) == 6


def test_what_is_inside_goes_by_the_faces_that_let_air_through():
    h = shed("Flat")
    blow(h, inside="two_x")
    s = h.now()
    ci = {f[0]: f[3] for f in s.wind.faces}
    assert ci == {"wind|0": .2, "wind|1": .2, "wind|2": -.3, "wind|3": -.3}
    blow(h, inside="two_y")
    assert {f[0]: f[3] for f in h.now().wind.faces} == {
        "wind|0": -.3, "wind|1": -.3, "wind|2": .2, "wind|3": .2}


def test_a_shed_beside_a_tall_building():
    h = shed("Flat")
    blow(h, inside="own", inside_own=[0.0, 0.0])
    before = {f[:2]: f[2] for f in h.now().wind.faces}
    blow(h, neighbours=True, gap=2.0)
    after = {f[:2]: f[2] for f in h.now().wind.faces}
    for (case, part), ce in before.items():
        along = part in ("A1", "A2", "A3", "C1", "C2") or " " in part
        assert after[case, part] == pytest.approx(ce * (1.3 if along else 1))


def test_a_flat_roof_askew_goes_by_the_sides_of_the_building():
    got = []
    for turn in (0.0, 30.0):
        way = complex(math.cos(math.radians(turn)), math.sin(math.radians(
            turn)))

        def at(x, y, way=way):
            p = complex(x, y) * way
            return p.real, p.imag

        def make(link, level, at=at):
            for k in range(5):
                for y in (0, 10):
                    link.run("column_create", position=at(5 * k, y),
                             level=level[0], height=5)
                link.run("beam_create", start=at(5 * k, 0), end=at(
                    5 * k, 10), level=level[1], top_offset=0)
            for y in (0, 10):
                link.run("beam_create", start=at(0, y), end=at(20, y),
                         level=level[1], top_offset=0)
            return {"roof": link.run("roof_create", boundary=[
                at(0, 0), at(20, 0), at(20, 10), at(0, 10)], level=level[1],
                offset=0, overhang=0)["id"]}
        h = House(make, (0, 5))
        h.run(calc_loads.keep(h.scene, "roofs", h.ids["roof"], finish=.2))
        blow(h, inside="own", inside_own=[0.0, 0.0])
        got.append([_sum(h.now(), f"wind|{k}")[2] for k in range(4)])
    assert got[0] == pytest.approx(got[1], rel=1e-3)


def test_a_coefficient_of_ones_own_pushes_along_the_slope_too():
    slope = math.tan(math.radians(10))
    h = shed({"Shed": {"slope": slope, "direction_deg": 90.0}})
    blow(h, inside="own", inside_own=[0.0, 0.0])
    walls = _sum(h.now(), "wind|2")[1]
    q = code.pressure(40 * code.s2(5, 4, "A"))
    walls -= q * 100 * slope * -(1.0 + .4)
    blow(h, roofs={str(h.ids["roof"]): -.7})
    got = _sum(h.now(), "wind|2")
    assert got[2] == pytest.approx(q * 200 * .7, rel=.01)
    assert got[1] - walls == pytest.approx(-q * 200 * .7 * slope, rel=.02)


def test_the_way_of_a_roof_along_x_is_kept():
    h = shed("Flat")
    assert calc_loads.uses(h.scene)["roofs"][str(h.ids["roof"])]["way"] == 0


def test_a_roof_of_one_slope_and_one_with_hips():
    h = shed({"Shed": {"slope": math.tan(math.radians(10)),
                       "direction_deg": 90.0}})
    blow(h, category=2, inside="own", inside_own=[0.0, 0.0])
    s = h.now()
    q = code.pressure(40 * code.s2(5, 2, "A"))
    # It climbs along +Y: the wind from +Y (−Y) meets its high side.
    assert _sum(s, "wind|3")[2] == pytest.approx(q * 100 * (1 + .5), rel=.01)
    assert _sum(s, "wind|2")[2] == pytest.approx(q * 100 * (1 + .4), rel=.01)
    h = shed({"Hip": {"slope": .3}})
    blow(h)
    assert "wind-roof" in {p.code for p in h.now().problems}
    blow(h, roofs={str(h.ids["roof"]): -.9}, inside="own",
         inside_own=[0.0, 0.0])
    s = h.now()
    assert "wind-roof" not in {p.code for p in s.problems}
    q = code.pressure(40 * code.s2(5, 4, "A"))
    assert _sum(s, "wind|0")[2] == pytest.approx(q * 200 * .9, rel=.01)


def test_a_long_shed_is_rubbed_too():
    h = shed("Flat", 8)                   # 40 x 10 x 5: over 4 x 5 m
    blow(h, category=2, inside="own", inside_own=[0.0, 0.0])
    s = h.now()
    # The gust is that of the side the wind is on, 10 m wide.
    assert s.wind.size == ["A", "B"]
    q = code.pressure(40 * code.s2(5, 2, "A"))
    got = _sum(s, "wind|0")[0]
    rub = .04 * q * (10 * 20 + 2 * 5 * 20)
    assert got == pytest.approx(q * 1.0 * 50 + rub, rel=.02)


@run
def test_a_shed_is_worked_out_with_its_wind():
    h = shed({"Gable": {"slope": .18, "ridge_deg": 0.0}})
    blow(h, category=2)
    h.run(calc_wind.keep(h.scene, "sway", tilt=True))
    a = keep(h)
    s = h.now()
    for case in (c.id for c in s.cases if c.nature == "wind"):
        k = a.order.index(case)
        want = _sum(s, case)
        got = sum(f["f"][k] for f in a.feet())
        factor = a.summary["sway"]["factors"][case]
        if factor:
            assert got[0] == pytest.approx(want[0] * factor, abs=.05)
            assert -got[2] == pytest.approx(want[2] * factor, abs=.05)
    assert a.summary["sway"]["drift"]
    assert calc_answer.KINDS


def test_a_way_with_a_wind_of_its_own():
    """S1 and the drag of +X alone: the others blow as they did."""
    h = House(lambda link, level: room(link, level, **solid(link, .12)),
              (0, 3))
    h.run(calc_wind.keep(h.scene, "wind", speed=40))
    was = [list(f.forces) for f in h.now().wind.floors]
    assert was[0][0] == was[0][1] == h.now().wind.floors[0].force[0]
    h.run(calc_wind.keep(h.scene, "wind", s1s=[1.2, None, None, None],
                         drags=[None, None, None, 2.0]))
    s = h.now()
    now = [list(f.forces) for f in s.wind.floors]
    for a, b in zip(was, now):
        assert b[0] == pytest.approx(a[0] * 1.44)
        assert (b[1], b[2]) == (a[1], a[2])
        assert b[3] == pytest.approx(a[2] / s.wind.drag[1] * 2.0)
    # And so does the analysis have them.
    loads = {c["id"]: sum(x["f"][0] for x in c["loads"] if "f" in x)
             for c in s.model["cases"]}
    by = {c.way[0]: loads[c.id] for c in s.cases if c.nature == "wind"}
    assert by["0"] == pytest.approx(-1.44 * by["1"], rel=1e-3)
    h.run(calc_wind.keep(h.scene, "wind", s1s=[None] * 4, drags=[None] * 4))
    assert "s1s" not in calc_wind.calc_store.section(h.scene, "wind")


# ---- the windows ------------------------------------------------------------------------------------

@pytest.fixture
def window():
    app = QApplication.instance() or QApplication([])
    made = []

    def open_(h):
        made.append(_Views(h.scene, h.history))
        return made[-1]
    yield open_
    for w in app.topLevelWidgets():
        if isinstance(w, load_dialogs.ModelDialog) and w._window in made:
            w.close()


def _field(dialog, name: str) -> QLineEdit:
    return next(e for e in dialog.tabs.currentWidget().findChildren(QLineEdit)
                if e.accessibleName() == name)


def _type(dialog, name: str, text: str) -> None:
    edit = _field(dialog, name)
    edit.setText(text)
    edit.editingFinished.emit()
    dialog.refresh()


def test_the_wind_is_said_in_its_window(window):
    h = tower(2)
    h.run(calc_store.set_sections(h.scene, wind=None))
    d = wind_dialog.WindDialog(window(h))
    assert not h.now().wind.floors and h.scene.calc_shown is None
    _type(d, "Basic speed, V0", "38")
    rep = h.now().wind
    assert len(rep.floors) == 2 and rep.floors[0].force[0] > 0
    assert h.scene.calc_shown.lines and len(h.scene.calc_shown.words) == 2
    assert 3 in [t.rowCount() for t in d.tabs.widget(0).findChildren(
        QTableWidget)]
    _type(d, "Drag along X, Ca", "1,5")
    assert calc_wind.said(h.scene, "wind")["drag"] == [1.5, None]
    assert h.now().wind.figure == [4, 4]
    # The least of the map is told, not taken.
    _type(d, "Basic speed, V0", "70")
    assert calc_wind.said(h.scene, "wind")["speed"] == 38
    for page in (1, 2, 3):
        d.tabs.setCurrentIndex(page)
    _type(d, "Warmer than the mean by", "12")
    assert calc_wind.said(h.scene, "sway")["rise"] == 12
    edit = [e for e in d.tabs.currentWidget().findChildren(QLineEdit)
            if e.accessibleName() == "Its foot goes down by"][0]
    edit.setText("5")
    edit.editingFinished.emit()
    assert list(calc_wind.said(h.scene, "sway")["settle"].values()) == [.005]
    h.history.undo()
    assert not calc_wind.said(h.scene, "sway")["settle"]
    d.show()
    d.close()
    assert h.scene.calc_shown is None


@run
def test_how_it_stands_is_shown(window):
    h = tower(2)
    blow(h)
    keep(h)
    d = result_dialogs.ResultsDialog(window(h))
    d.tabs.setCurrentIndex(6)
    tables = d.tabs.widget(6).findChildren(QTableWidget)
    assert [t.rowCount() for t in tables] == [8, 4, 2]
    said = [t for t, _i in result_dialogs.judged(
        h.now(), h.scene.calc_results.summary["sway"])]
    assert any("α" in t for t in said) and any("H/1700" in t or "drifts more"
                                               in t for t in said)
    h.run(calc_store.set_sections(h.scene, wind=None))
    keep(h)
    assert any("No wind" in t for t, _i in result_dialogs.judged(
        h.now(), h.scene.calc_results.summary["sway"]))
    d.close()


def test_the_wind_makes_the_results_out_of_date():
    h = tower(1)
    first = calc_run.mark(h.now())
    blow(h)
    assert calc_run.mark(h.now()) != first


@run
def test_a_frame_of_steel_keeps_its_stiffness():
    """What cracks is of concrete: a member of steel is not made softer."""
    def make(link, level):
        out = room(link, level, slab=False)
        for category, n in (("column", "c"), ("beam", "v")):
            kind = next(t["id"] for t in link.types(category)
                        if t["sort"] == "Steel")
            link.run("elements_set_type", type=kind, ids=[
                out[f"{n}{k}"] for k in range(4)])
        return out
    h = House(make, (0, 3))
    blow(h)
    s = h.now()
    kinds = {m["kind"] for m in s.model["members"]}
    assert "steel" in kinds and "beam" not in kinds
    w = results(s).summary["sway"]
    assert {r["how"] for r in w["cases"].values()} == {"steel"}
    assert w["part"] == 1 and w["kind"] == "shed"
    # Not beside the wind (NBR 8800, 4.10.7.1.1), and 0.3 %.
    h.run(calc_wind.keep(h.scene, "sway", tilt=True))
    s = h.now()
    assert {p[2:4] for p in s.wind.plumb} == {(.003, "apart")}
    assert not s.wind.beside
    assert not [c for c in combinations.ultimate(s.cases, "steel") if {
        i.partition("|")[0] for i in c.factors} >= {"wind", "tilt"}]
    # Of more than one storey, with slabs or not, it is held to more.
    kinds = [calc_sway.kind_of(House(lambda link, level, n=n: [make_(
        link, level, k) for k in range(1, n + 1)] and {}, (0, 3, 6)).now())
        for n in (1, 2)]
    assert kinds == ["shed", "steel"]

    def girt(link, level):
        """A shed with a girt half way up at one end, and along."""
        kinds = {c: next(t["id"] for t in link.types(c)
                         if t["sort"] == "Steel") for c in ("column", "beam")}
        made = [link.run("column_create", position=(5 * k, y), level=level[0],
                         height=6)["id"] for k in range(4) for y in (0, 10)]
        link.run("elements_set_type", type=kinds["column"], ids=made)
        made = [link.run("beam_create", start=a, end=b, level=level[n],
                         top_offset=0)["id"] for n, a, b in (
            *((2, (5 * k, 0), (5 * k, 10)) for k in range(4)),
            *((n, (0, y), (15, y)) for n in (1, 2) for y in (0, 10)),
            (1, (0, 0), (0, 10)))]
        link.run("elements_set_type", type=kinds["beam"], ids=made)
        return {}
    assert calc_sway.kind_of(House(girt, (0, 3, 6)).now()) == "shed"


def make_(link, level, k: int) -> None:
    out = room(link, level, slab=False, k=k)
    for category, n in (("column", "c"), ("beam", "v")):
        kind = next(t["id"] for t in link.types(category)
                    if t["sort"] == "Steel")
        link.run("elements_set_type", type=kind, ids=[
            out[f"{n}{j}"] for j in range(4)])

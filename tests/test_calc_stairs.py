# SPDX-License-Identifier: GPL-3.0-or-later
"""Concrete stairs (core/calc_stairs.py): read from their underside whatever
their shape, put on what holds them, worked out as folded plates and given
bars that do not burst their folds."""
from __future__ import annotations

import numpy as np
import pytest
from shapely.geometry import Polygon

from core import (bim_link, calc_criteria, calc_design, calc_model, calc_read,
                  calc_stairs, nbr6120)
from core.calc_checks import FAIL, PASS
from tests.test_calc_model import House, solved, tried
from tests.test_calc_run import keep
from tests.test_steel_code import real

pytestmark = real
WALLS = {"types": {}, "block": None, "open": True, "frames": "aluminium"}


def stair(shape, waist=.14, landings=True, build="CastInPlace", **more
          ) -> House:
    """A stair of 3 m by itself, with a beam under its top and, when it has
    landings, one along the far side of each."""
    def make(link, level):
        kind = next(t["id"] for t in link.types("stair"))
        own = link.query("type_get", type=kind)["params"]["build"]
        link.run("type_set", type=kind, params={"build": {
            **own, "construction": build, "waist": waist}})
        return {"s": link.run("stair_create", level=level[0], start=(0, 0),
                              direction=90, top_level=level[1], shape=shape,
                              **more)["id"], "lv": level}
    h = House(make)
    if build != "CastInPlace":
        return h

    def beams(link, _scene):
        (s,) = calc_read.read(link, calc_criteria.of(h.scene), WALLS).stairs
        middle = np.mean([p.ring.mean(0)[:2] for p in s.plates], 0)
        sides = [(e, 3.0, h.ids["lv"][1], 0.0) for e in s.edges
                 if e.kind == "top"]
        for x in s.plates if landings else ():
            mine = [e for e in s.edges if e.kind == "landing" and abs(
                e.a[2] - x.ring[:, 2].min()) < .01 and abs(
                    e.a[2] - x.ring[:, 2].max()) < .01]
            if mine:
                e = max(mine, key=lambda e: (round(e.long, 1), np.linalg.norm(
                    (e.a + e.b)[:2] / 2 - middle)))
                sides.append((e, float(e.a[2]), h.ids["lv"][0],
                              float(e.a[2]) + waist / 2))
        for e, high, level, top in sides:
            a, b = e.a[:2], e.b[:2]
            way = (b - a) / np.hypot(*(b - a))
            out = np.array((-way[1], way[0]))
            if (a - middle) @ out < 0:
                out = -out
            a, b = a - way + out * .07, b + way + out * .07
            for p in (a, b):
                link.run("column_create", position=tuple(map(float, p)),
                         level=h.ids["lv"][0], height=high)
            link.run("beam_create", start=tuple(map(float, a)), end=tuple(
                map(float, b)), level=level, top_offset=top)
    h.run(bim_link.BimCommand(beams))
    return h


def piece(h):
    return h.now().read.stairs[0]


# ---- what it is ---------------------------------------------------------------------------

@pytest.mark.parametrize("shape,more,flights,flat", [
    ("straight", {}, 1, 0), ("straight_landing", {}, 2, 1),
    ("l_shaped", {}, 2, 1), ("u_shaped", {}, 2, 1),
    ("three_flight", {}, 3, 2), ("l_shaped", {"winders": 3}, 2, 1)])
def test_every_shape_is_read(shape, more, flights, flat):
    s = piece(stair(shape, **more))
    level = [np.ptp(p.ring[:, 2]) < 1e-6 for p in s.plates]
    assert (level.count(False), level.count(True)) == (flights, flat)
    # Plates meet along whole edges, one height to both.
    for p, q in zip(s.plates, s.plates[1:]):
        a, b = (Polygon(x.ring[:, :2]).buffer(.002) for x in (p, q))
        assert a.intersection(b).length > 1.9
    assert not s.why
    kinds = [e.kind for e in s.held]
    assert kinds.count("top") == kinds.count("foot") == 1
    assert kinds.count("landing") == flat


def test_a_curved_one_and_one_that_is_a_block():
    s = piece(stair("spiral", inner_radius=1.0))
    assert s.curved and len(s.plates) == 32
    assert s.plates[-1].ring[:, 2].max() < 3.0
    h = stair("straight", build="Solid")
    assert "left" in {p.code for p in h.now().problems}


def test_a_stair_that_turns_asks_for_its_landing():
    s = piece(stair("l_shaped", landings=False))
    assert "landing" in s.why
    assert not piece(stair("straight_landing", landings=False)).why


# ---- what it brings --------------------------------------------------------------------------

@solved
def test_what_a_straight_one_weighs_goes_on_its_beam():
    h = stair("straight")
    s, back = piece(h), tried(h.now())
    (p,) = s.plates
    # A waist of 14 cm on the slope and half of a step of 17.65 cm.
    climb = np.hypot(.28, 3 / 17) / .28
    dead = 25 * (.14 * climb + 3 / 17 / 2)
    assert s.dead(p) == pytest.approx(dead, rel=1e-3)
    assert s.q == nbr6120.USES["stairs.home_common"].q == 3.0
    assert back["dead"] == pytest.approx(dead * p.area / 2, rel=1e-6)
    assert back["use|home|stairs|1|"] == pytest.approx(3 * p.area / 2)
    h.run(calc_model.keep_held(h.scene, "stairs", h.ids["s"],
                               use="stairs.assembly", finish=1.0))
    s = piece(h)
    assert s.q == 5.0 and s.dead(p) == pytest.approx(dead + 1.0, rel=1e-3)


def test_three_edges_share_it_in_balance():
    s = piece(stair("u_shaped"))
    parts = np.array(calc_stairs.shares(s))
    whole = sum(s.dead(p) * p.area for p in s.plates)
    assert parts[:, 0].sum() == pytest.approx(whole)
    # The landing between the two flights takes the most.
    assert s.held[int(parts[:, 0].argmax())].kind == "landing"


# ---- its strength -------------------------------------------------------------------------------

@solved
def test_a_flight_is_a_beam_between_its_ends():
    h = stair("straight")
    keep(h)
    (g,) = [g.of for g in calc_design.read(h.scene).groups
            if g.kind == "stairs"]
    (p,) = g.piece.plates
    q = 1.4 * (g.piece.dead(p) + 3.0)
    assert g.m["low", "along"] == pytest.approx(q * g.span ** 2 / 8, rel=.03)
    # Square to the slope, at d from the end and what shares the peak.
    assert g.shear == pytest.approx(q * (g.span / 2 - g.d - .05) / p.climb,
                                    rel=.07)
    # It opens nowhere: 5/384·q·L⁴/EI on the plan, of what stays.
    stays = g.piece.dead(p) + .3 * 3.0
    rigid = g.concrete.ecs * .14 ** 3 / 12
    climb = p.climb
    assert g.sag == pytest.approx(
        5 / 384 * stays * g.span ** 4 / rigid * climb, rel=.05)


@solved
@pytest.mark.parametrize("shape,more", [
    ("straight", {}), ("straight_landing", {}), ("l_shaped", {}),
    ("u_shaped", {}), ("three_flight", {}), ("l_shaped", {"winders": 3})])
def test_every_shape_gets_bars_that_pass(shape, more):
    h = stair(shape, waist=.15, **more)
    keep(h)
    whole = calc_design.read(h.scene)
    mine = [g for g in whole.groups if g.kind == "stairs"]
    plan = calc_design.Arming(whole, mine).work()
    assert not plan.short and not plan.left
    h.run(calc_design.put(h.scene, whole, plan))
    whole = calc_design.read(h.scene)
    (g,) = [g for g in whole.groups if g.kind == "stairs"]
    found = whole.look(g)
    assert found.result == PASS, [c for c in found.all if c.result == FAIL]


@solved
def test_the_bars_cross_where_the_fold_opens():
    """From a flight up to its landing the pulled face below opens: the bar
    goes on straight to the top of the landing; from the landing to the next
    flight it only bends."""
    h = stair("straight_landing", waist=.16, landings=False)
    keep(h)
    (g,) = [g.of for g in calc_design.read(h.scene).groups
            if g.kind == "stairs"]
    d = calc_stairs.design(g, calc_criteria.of(h.scene))
    lines = [np.array(v) for r in d.rods if r.use == "along"
             for v in r.lines]
    level = g.piece.plates[1].ring[0, 2]
    first = [v for v in lines if v[:, 2].min() < .10 and len(v) > 3]
    assert first and all(v[-1, 2] > level + .04 for v in first)
    third = [v for v in lines if v[:, 2].max() > 2.5]
    assert third and all(v[0, 2] < level - .04 for v in third)
    # Inside the concrete everywhere: half a waist, less the cover.
    for v in lines:
        for p in v[1:-1]:
            on = min(abs((p - q.ring[0]) @ _normal(q.ring))
                     for q in g.piece.plates)
            assert on < .08 - g.cover + .002


def _normal(ring):
    n = np.cross(ring[1] - ring[0], ring[2] - ring[1])
    return n / np.linalg.norm(n)


def test_the_tool_makes_one_the_calculation_reads():
    from core import bim_place
    h = House(lambda link, level: {})
    what = bim_place.PLACES["concrete_stair"]
    values = {o.key: o.default for o in what.options}
    for k, more in enumerate(({}, {"shape": "spiral"}, {
            "shape": "l_shaped", "winders": 3})):
        h.run(bim_place.place(what, [(10 * k, 0), (10 * k, 1)], 0.0,
                              {**values, **more}))
    got = h.now().read.stairs
    assert [bool(s.curved) for s in got] == [False, True, False]
    assert all(s.waist == pytest.approx(.12) for s in got)
    kinds = {r["type"] for r in h.link.project["elements"].values()
             if r["category"] == "stair"}
    assert len(kinds) == 1                # one type for all three


@solved
def test_what_leans_on_a_wall_goes_down_with_it():
    """A straight stair whose top is on a wall where there is no storey: of
    masonry, its foot has what the edge took; of concrete, the analysis
    carries it."""
    for name, concrete in (("masonry", False), ("concrete", True)):
        def make(link, level, concrete=concrete):
            own = [t for t in link.types("wall")
                   if t["name"].startswith("Concrete") == concrete]
            kind = next(t["id"] for t in link.types("stair"))
            build = link.query("type_get", type=kind)["params"]["build"]
            link.run("type_set", type=kind, params={"build": {
                **build, "construction": "CastInPlace", "waist": .14}})
            out = {"s": link.run(
                "stair_create", level=level[0], start=(0, 0), direction=90,
                top_level=level[1], shape="straight")["id"], "lv": level}
            ring = ((10, 0), (14, 0), (14, 4), (10, 4))
            for p, q in zip(ring, (*ring[1:], ring[0])):
                for at in level[:2]:
                    link.run("column_create", position=p, level=at, height=3)
                link.run("beam_create", start=p, end=q, level=level[2],
                         top_offset=0)
            link.run("floor_create", boundary=ring, level=level[2],
                     structural=True)
            return {**out, "wall": own[0]["id"]}
        h = House(make)
        (s,) = calc_read.read(h.link, calc_criteria.of(h.scene),
                              WALLS).stairs
        e = next(e for e in s.edges if e.kind == "top")
        a, b = (np.array(q[:2]) for q in (e.a, e.b))
        way = (b - a) / np.hypot(*(b - a))
        h.run(bim_link.BimCommand(lambda link, _s, a=a, b=b, w=way: link.run(
            "wall_create", start=tuple(map(float, a - w)), end=tuple(
                map(float, b + w)), level=h.ids["lv"][0], height=3.0,
            type=h.ids["wall"])))
        now = h.now()
        (s,) = now.read.stairs
        held = next(e for e in s.held if e.kind == "top")
        assert held.wall and held.on, name
        put = calc_stairs.shares(s)[[id(e) for e in s.held].index(id(held))]
        assert put[0] > 5
        if concrete:
            assert not now.walls_take
            back = tried(now)
            assert back["dead"] >= put[0] * .999
        else:
            assert any(p.code == "no-foundation" and p.pieces == (
                held.wall,) for p in now.problems)
            (wall, p, q, by), = now.walls_take
            assert wall == held.wall
            assert by["dead"] * np.hypot(*np.subtract(q, p)) == \
                pytest.approx(put[0])


@solved
def test_the_pull_of_the_folds_adds_steel():
    """Never less than what the bending alone asks for."""
    from core import concrete_strength as cs
    from core import nbr6118 as code
    h = stair("straight_landing")
    keep(h)
    (g,) = [g.of for g in calc_design.read(h.scene).groups
            if g.kind == "stairs"]
    alone = float(cs.flexure(g.concrete, code.fyd("CA-50"), g.m[
        "low", "along"], 1.0, g.d)[0])
    assert g.steel["low", "along"] >= alone * .999


@solved
@pytest.mark.parametrize("waist,ends", [(.22, PASS), (.12, FAIL)])
def test_a_curved_one_is_worked_out(waist, ends):
    h = stair("spiral", waist=waist, inner_radius=.5)
    keep(h)
    whole = calc_design.read(h.scene)
    (g,) = [g for g in whole.groups if g.kind == "stairs"]
    assert g.of.piece.curved and not g.why, g.why
    d = calc_stairs.design(g.of, whole.criteria)
    assert (FAIL if d.left or d.verdict.fails else PASS) == ends, [
        (c.name, c.value, c.limit) for c in d.verdict.fails]

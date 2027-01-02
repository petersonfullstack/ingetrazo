# SPDX-License-Identifier: GPL-3.0-or-later
"""Concrete stairs (core/calc_stairs.py): read from their underside whatever
their shape, put on what holds them, worked out as folded plates and given
bars that do not burst their folds."""
from __future__ import annotations

import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, Point, Polygon

from core import (bim_link, calc_criteria, calc_design, calc_model, calc_read,
                  calc_stairs, nbr6120)
from core.calc_checks import FAIL, PASS
from tests.test_calc_model import House, solid, solved, tried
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
    ("three_flight", {}, 3, 2), ("l_shaped", {"winders": 3}, 2, 1),
    ("free", {"legs": [{"risers": 6, "turn": 90}, {"risers": 6, "turn": -90},
                       {}]}, 3, 2),
    ("free", {"legs": [{"turn": 180}, {}], "gap": .2}, 2, 1)])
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
    ("u_shaped", {}), ("three_flight", {}), ("l_shaped", {"winders": 3}),
    ("free", {"legs": [{"risers": 8, "turn": 60}, {}]}),
    ("free", {"legs": [{"risers": 8, "turn": 90}, {
        "risers": 5, "bend": 45, "joined": True}, {}]})])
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


def by_a_wall(shape, concrete: bool, waist=.14) -> tuple:
    """A stair beside a room, its top on a wall where there is no storey:
    the house and the stair."""
    def make(link, level):
        own = [t for t in link.types("wall")
               if t["name"].startswith("Concrete") == concrete]
        kind = next(t["id"] for t in link.types("stair"))
        build = link.query("type_get", type=kind)["params"]["build"]
        link.run("type_set", type=kind, params={"build": {
            **build, "construction": "CastInPlace", "waist": waist}})
        out = {"s": link.run(
            "stair_create", level=level[0], start=(0, 0), direction=90,
            top_level=level[1], shape=shape)["id"], "lv": level}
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
    return h


@solved
def test_what_leans_on_a_wall_goes_down_with_it():
    """A straight stair whose top is on a wall where there is no storey: of
    masonry, its foot has what the edge took; of concrete, the analysis
    carries it."""
    for name, concrete in (("masonry", False), ("concrete", True)):
        h = by_a_wall("straight", concrete)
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


def test_a_flight_that_turns_is_read_by_its_facets():
    """A quarter turn of six treads, straight on into the next: twelve
    facets from one flight to the other, with no landing between."""
    s = piece(stair("free", legs=[
        {"risers": 6, "joined": True}, {"risers": 6, "bend": 90,
                                        "joined": True}, {}]))
    (first, last, _c, r0, r1, angles, z), = s.arcs
    assert last - first == 12 and len(s.plates) == 14
    assert np.degrees(angles[-1] - angles[0]) == pytest.approx(90)
    assert r1 - r0 == pytest.approx(s.width)
    assert np.hypot(*(s.plates[-1].way - (-1, 0))) < 1e-6
    for p, q in zip(s.plates, s.plates[1:]):
        a, b = (Polygon(x.ring[:, :2]).buffer(.002) for x in (p, q))
        assert a.intersection(b).area > 0
    assert s.clamped and not s.why


@solved
def test_the_bars_stay_in_a_flight_that_turns():
    """All of them, from one flight into the other, inside its plan but where
    they end in what holds it."""
    h = stair("free", waist=.15, legs=[
        {"risers": 7, "turn": 90}, {"risers": 5, "bend": 60, "joined": True},
        {}])
    keep(h)
    g = next(g.of for g in calc_design.read(h.scene).groups
             if g.kind == "stairs")
    d = calc_stairs.design(g, calc_criteria.of(h.scene))
    assert not d.verdict.fails
    c, r0, r1 = g.piece.arcs[0][2:5]
    ends = shapely.union_all([LineString([e.a[:2], e.b[:2]]).buffer(.40)
                              for e in g.piece.held])
    plan = shapely.union_all([Polygon(p.ring[:, :2]).buffer(1e-4)
                              for p in g.piece.plates])
    # The facets cut the curve short: it is the round one that is made.
    about = Point(c)
    plan = plan.union(about.buffer(r1, 64).difference(about.buffer(
        r0, 64)).intersection(plan.buffer(.06)))
    for r in d.rods:
        for v in r.lines:
            out = LineString(np.array(v)[:, :2]).difference(plan).difference(
                ends)
            assert out.length < .03, r.use


def test_flights_over_one_another_are_two_lots():
    s = piece(stair("free", legs=[{"turn": 180}] * 2 + [{}]))
    lots = calc_stairs.turns_of(s)
    assert len(lots) == 2 and len(lots[0][2]) + len(lots[1][2]) == len(
        s.plates)
    assert lots[1][0] > lots[0][0] + .5


def test_steps_of_brick_and_the_railings_weigh():
    h = stair("straight")
    s = piece(h)
    was = s.dead(s.plates[0])
    h.run(calc_model.keep_held(h.scene, "stairs", h.ids["s"], steps="brick",
                               rail=.5))
    s = piece(h)
    p = s.plates[0]
    assert s.dead(p) - was == pytest.approx(
        (18 - 25) * s.riser / 2 + 2 * .5 * p.climb / s.width)


@solved
def test_a_landing_held_by_nothing():
    """It has to be said free; then the top is pulled towards it and the foot
    pushed away with what the couple of its weight asks, and it is given bars
    that pass."""
    h = stair("u_shaped", waist=.18, landings=False)
    assert "landing" in piece(h).why
    h.run(calc_model.keep_held(h.scene, "stairs", h.ids["s"], free=True))
    now = h.now()
    s = now.read.stairs[0]
    assert not s.why and {e.kind for e in s.held} == {"foot", "top"}
    parts = np.array(calc_stairs.shares(s))
    whole = sum(s.dead(p) * p.area for p in s.plates)
    assert parts[:, 0].sum() == pytest.approx(whole)
    aside = np.sum([v["f"][:2] for v in now.model["cases"] and next(
        c for c in now.model["cases"] if c["id"] == "dead")["loads"]
        if v["type"] == "point" and abs(v["f"][1]) > 1e-9], axis=0)
    # About the foot: the weight, the top's part of it and the pull there.
    foot, top = ((e.a + e.b)[:2] / 2 for e in s.held)
    turns = sum(s.dead(p) * p.area * (np.array(Polygon(
        p.ring[:, :2]).centroid.coords[0]) - foot) for p in s.plates)
    left = turns - parts[1, 0] * (top - foot)
    assert [e.kind for e in s.held] == ["foot", "top"]
    assert aside * 3.0 == pytest.approx(left, rel=.02, abs=.05)
    assert aside[1] > 10
    keep(h)
    g = next(g for g in calc_design.read(h.scene).groups
             if g.kind == "stairs")
    assert np.ptp(g.of.fields["sag"]) > 0
    d = calc_stairs.design(g.of, calc_criteria.of(h.scene))
    assert not d.left and not d.verdict.fails


def test_each_landing_is_held_by_the_beam_at_its_own_height():
    """A storey of 2.75 m round a well, its landings at 52, 138 and 189 cm:
    beams so near one another are of one storey, and still each holds the
    landing that is at its height."""
    def make(link, level):
        kind = next(t["id"] for t in link.types("stair"))
        own = link.query("type_get", type=kind)["params"]
        link.run("type_set", type=kind, params={
            "build": {**own["build"], "construction": "CastInPlace",
                      "waist": .12}, "tread": .275, "width": 1.2,
            "rules": {**own["rules"], "min_tread": .25, "blondel_min": .6}})
        return {"lv": level, "s": link.run(
            "stair_create", level=level[0], start=(0, 0), direction=90,
            top_level=level[1], shape="free", gap=.55, legs=[
                {"risers": n, "turn": 90} for n in (3, 5, 3)] + [{}])["id"]}
    h = House(make, (0, 2.75))
    flat = [e for e in piece(h).edges if e.kind == "landing"]
    far = [max((e for e in flat if abs(e.a[2] + .06 - z) < .01), key=lambda e:
               e.long) for z in (.516, 1.375, 1.891)]
    assert not any(e.on for e in flat)

    def beams(link, _scene):
        # As deep as they have to be to overlap: of one storey.
        link.run("type_set", type=link.types("beam")[0]["id"], params={
            "width": .12, "height": .55})
        for e in far:
            a, b = e.a[:2], e.b[:2]
            way = (b - a) / np.hypot(*(b - a))
            for p in (a - way * .2, b + way * .2):
                link.run("column_create", position=tuple(map(float, p)),
                         level=h.ids["lv"][0], height=2.75)
            link.run("beam_create", start=tuple(map(float, a - way * .2)),
                     end=tuple(map(float, b + way * .2)), level=h.ids[
                         "lv"][0], top_offset=float(e.a[2]) + .06)
        # Those of the two floors, one of them at 52 cm from the first.
        ring = ((-.7, -3.4), (.7, -3.4), (.7, -2.0), (-.7, -2.0))
        for p in ring:
            link.run("column_create", position=p, level=h.ids["lv"][0],
                     height=2.75)
        for at in h.ids["lv"][:2]:
            for p, q in zip(ring, ring[1:] + ring[:1]):
                link.run("beam_create", start=p, end=q, level=at,
                         top_offset=0)
    h.run(bim_link.BimCommand(beams))
    held = [e for e in piece(h).edges if e.kind == "landing" and e.on]
    assert sorted({round(float(e.a[2]) + .06, 2) for e in held}) == [
        .52, 1.38, 1.89]


def test_a_stair_that_begins_off_the_floor():
    """Twenty centimetres over the floor it still leans on it; a metre over
    it nothing holds it."""
    def make(link, level):
        out = {"lv": level}
        kind = next(t["id"] for t in link.types("stair"))
        own = link.query("type_get", type=kind)["params"]["build"]
        link.run("type_set", type=kind, params={"build": {
            **own, "construction": "CastInPlace", "waist": .14}})
        out["f"] = [link.run("floor_create", level=lv, boundary=[
            (-3, -3), (3, -3), (3, y), (-3, y)], **solid(link, .12))["id"]
            for lv, y in zip(level[1:3], (6, 0))]
        for p in ((-3, -3), (3, -3), (3, 6), (-3, 6)):
            link.run("column_create", position=p, level=level[0], height=3.0)
        out["s"] = link.run("stair_create", level=level[1], start=(0, 0),
                            direction=90, height=2.5)["id"]
        return out
    h = House(make)
    for up, held in ((.0, True), (.20, True), (1.0, False)):
        h.run(bim_link.BimCommand(lambda link, _s, up=up: link.run(
            "element_set", id=h.ids["s"], params={"base_offset": up})))
        s = piece(h)
        foot = next(e for e in s.edges if e.kind == "foot")
        assert bool(foot.on and foot.storey) == held, up
    assert "foot" in s.why


def _out_of_it(h, rods) -> float:
    """How far over or under the concrete of the model the bars go, m, where
    there is concrete in plan and they are not in what holds the stair."""
    held = [shapely.LineString([e.a, e.b]) for e in piece(h).held]
    faces = []
    for f in h.link.shown[h.link.id_of(h.ids["s"])].group.mesh.faces:
        r = np.array([v.toTuple() for v in f.vertices], float)
        n = np.cross(r - r[0], np.roll(r, -1, 0) - r[0]).sum(0)
        n = n / max(np.linalg.norm(n), 1e-9)
        if abs(n[2]) > .05:
            faces.append((Polygon(r[:, :2]).buffer(1e-3), r[0], n))
    worst = 0.0
    points = [a + (b - a) * t for r in rods for v in r.lines for a, b in zip(
        np.array(v), np.array(v)[1:]) for t in (0, .5)]
    for x, y, z in points:
        if any(np.linalg.norm(np.array(line.interpolate(line.project(Point(
                x, y))).coords[0]) - (x, y, z)) < .45 for line in held):
            continue
        at = [(o[2] - ((x - o[0]) * n[0] + (y - o[1]) * n[1]) / n[2], n[2] > 0)
              for g, o, n in faces if shapely.contains_xy(g, x, y)]
        off = [max(low - z, z - min(u for u, up in at if up and u > low), 0)
               for low, top in at if not top
               and any(up and u > low for u, up in at)]
        worst = max(worst, min(off, default=0.0))
    return worst


@solved
@pytest.mark.parametrize("legs", [
    [{"turn": 90}, {"turn": 90}, {}], [{"turn": 180}] * 2 + [{}],
    [{"risers": 7, "turn": 90}, {"risers": 5, "bend": 60, "joined": True},
     {}]])
def test_a_free_stair_is_where_it_is_drawn(legs):
    """Its landings are as high as the engine has them, and its bars are in
    its concrete, up and down too."""
    h = stair("free", waist=.15, legs=legs, gap=.2)
    s = piece(h)
    told = h.link.query("stair_check", id=h.ids["s"])
    flat = [p.ring[0, 2] + s.waist / 2 for p in s.plates if not p.steps]
    assert flat == pytest.approx(np.cumsum(told["flights"])[:-1], abs=1e-3)
    top = next(e for e in s.edges if e.kind == "top")
    under = s.waist / 2 * np.hypot(told["tread"], s.riser) / told["tread"]
    assert top.a[2] == pytest.approx(3.0 - s.riser - under, abs=1e-3)
    keep(h)
    g = next(g.of for g in calc_design.read(h.scene).groups
             if g.kind == "stairs")
    assert not g.why
    assert _out_of_it(h, calc_stairs.design(g, calc_criteria.of(
        h.scene)).rods) < .025


@solved
def test_a_landing_in_line_is_free_with_no_thrust():
    """It is over the line of its two ends: nothing is pulled along the
    ground, and it bends as much as with its top free to slide."""
    moments = []
    for free in (None, True):
        h = stair("straight_landing", landings=False, split=4)
        h.run(calc_model.keep_held(h.scene, "stairs", h.ids["s"], free=free))
        keep(h)
        g = next(g.of for g in calc_design.read(h.scene).groups
                 if g.kind == "stairs")
        moments.append(g.m["low", "along"])
    assert moments[1] == pytest.approx(moments[0], rel=.01)


@solved
def test_a_free_landing_pulls_the_wall_that_holds_the_top():
    """The top of a U on a wall: of concrete, what the landing asks along the
    ground goes on it at the height of the stair; of masonry nothing takes it,
    and it is told."""
    for concrete in (True, False):
        h = by_a_wall("u_shaped", concrete, .18)
        h.run(calc_model.keep_held(h.scene, "stairs", h.ids["s"], free=True))
        now = h.now()
        s = now.read.stairs[0]
        assert next(e for e in s.held if e.kind == "top").wall and not s.why
        loads = next(c for c in now.model["cases"] if c["id"] == "dead")[
            "loads"]
        pull = sum((np.array(v["f"][:2]) for v in loads
                    if v["type"] == "node"), np.zeros(2))
        said = [p for p in now.problems if "along the ground" in p.text]
        assert (np.hypot(*pull) > 10) == concrete == (not said)


@solved
def test_the_bars_of_a_stair_by_the_criteria():
    """Top and bottom alike, distances that are multiples, and farther past
    the folds."""
    h = stair("u_shaped", waist=.15)
    keep(h)
    whole = calc_design.read(h.scene)
    (g,) = [g.of for g in whole.groups if g.kind == "stairs"]
    was = calc_stairs.design(g, whole.criteria)
    new, _ = calc_criteria.changed(whole.criteria, stair={
        "same": True, "multiple": True, "into": .80})
    d = calc_stairs.design(g, new)
    assert not d.verdict.fails
    by = {r.use: r for r in d.rods}
    worth = {u: r.d ** 2 / r.apart for u, r in by.items()}
    for low, top in (("along", "top"), ("across", "top_across")):
        if top in by:
            assert worth[top] == pytest.approx(worth[low], rel=.35)
    ratio = by["across"].apart / by["along"].apart
    assert min(abs(ratio - round(ratio)), abs(1 / ratio - round(
        1 / ratio))) < 1e-6

    def long(design) -> float:
        return max(sum(float(np.linalg.norm(np.subtract(p, q)))
                       for p, q in zip(r, r[1:])) for x in design.rods
                   if x.use == "along" for r in x.lines)
    assert long(d) > long(was) + .5

# SPDX-License-Identifier: GPL-3.0-or-later
"""An earthquake on a structure (core/calc_quake.py), against the real
engines: what pushes it, what it goes with and how far it goes."""
from __future__ import annotations

import numpy as np
import pytest

from core import (calc_engine, calc_footings, calc_quake, calc_report,
                  combinations, nbr15421)
from core.calc_answer import Answer
from core.combinations import Case
from tests.test_calc_model import House, solid
from tests.test_calc_run import results
from tests.test_steel_code import real

solved = pytest.mark.skipif(calc_engine.find_calc() is None,
                            reason="the analysis is not installed")
RING = ((0, 0), (5, 0), (5, 4), (0, 4))


def tower(link, level) -> None:
    for k in range(3):
        for p in RING:
            link.run("column_create", position=p, level=level[k], height=3)
        for a, b in zip(RING, (*RING[1:], RING[0])):
            link.run("beam_create", start=a, end=b, level=level[k + 1],
                     top_offset=0)
        link.run("floor_create", boundary=RING, level=level[k + 1],
                 structural=True, **solid(link, .12))


def shaken(**said):
    h = House(tower, (0, 3, 6, 9))
    h.run(calc_quake.keep(h.scene, **{"ag": .10, "ground": "D", **said}))
    return h


@real
def test_what_pushes_each_floor():
    s = shaken().now()
    rep = s.wind.quake
    push, _y = rep.blocks[0]["ways"]
    assert (rep.zone, rep.category, push.system) == (2, "B", "frames")
    whole = push.part * rep.blocks[0]["weight"]
    assert sum(f.force[0] for f in rep.floors) == pytest.approx(whole)
    want = nbr15421.shared([(f.weight, f.z) for f in rep.floors], push.power)
    assert [f.force[0] / whole for f in rep.floors] == pytest.approx(want)
    cases = [c for c in s.cases if c.nature == "quake"]
    assert len(cases) == 8 and {c.way for c in cases} == {
        f"{k}{e}" for k in range(4) for e in "+-"}
    # Off the middle by 5 % of the side across.
    loads = {c["id"]: c["loads"] for c in s.model["cases"]}
    a, b = (loads[f"quake|0{e}"][0]["at"] for e in "+-")
    plan = 4 + 2 * .1
    assert abs(a[1] - b[1]) == pytest.approx(.10 * plan, abs=.03)
    assert cases[0].upright == pytest.approx(.5 * 1.6 * .10)


@real
def test_where_little_or_nothing_is_asked_for():
    s = shaken(ag=.025).now()
    assert s.wind.quake.zone == 0
    assert not [c for c in s.cases if c.nature == "quake"]
    s = shaken(ag=.05).now()
    for f in s.wind.quake.floors:
        assert f.force == pytest.approx((.01 * f.weight,) * 2)
    assert not s.wind.quake.upright
    s_ = House(tower, (0, 3, 6, 9))
    assert s_.now().wind.quake is None
    with pytest.raises(calc_quake.Refused):
        calc_quake.keep(s_.scene, ag=.20)
    both = shaken(both=True).now()
    assert sum(c.nature == "quake" for c in both.cases) == 16


def test_what_goes_with_a_quake():
    """1.2 + 0.08 of what is permanent, or 1 − 0.08; the use by ψ2; neither
    the wind nor what is out of plumb or settles."""
    cases = [Case("own", "Own"), Case("u", "Use", "use", "home"),
             Case("w", "Wind", "wind", action="wind", way="0"),
             Case("t", "Tilt", "tilt", action="tilt", way="0"),
             Case("s", "Settle", "set"),
             Case("q", "Quake", "quake", action="quake", way="0+",
                  upright=.08)]
    got = [c for c in combinations.ultimate(cases) if "q" in c.factors]
    assert {c.kind for c in got} == {"exceptional"}
    assert {tuple(sorted(c.factors.items())) for c in got} == {
        (("own", 1.28), ("q", 1.0)), (("own", 1.28), ("q", 1.0), ("u", .3)),
        (("own", .92), ("q", 1.0)), (("own", .92), ("q", 1.0), ("u", .3))}
    # NBR 8681:2003, Table 6, 3): the use may be left out.
    cases[-1] = Case("q", "Quake", "quake", action="quake", way="0+",
                     psi=(0.0,) * 3)
    got = [c for c in combinations.ultimate(cases) if "q" in c.factors]
    assert {tuple(sorted(c.factors.items())) for c in got} == {
        (("own", 1.2), ("q", 1.0)), (("own", 1.0), ("q", 1.0))}
    for kind in combinations.SERVICE:
        assert not [c for c in combinations.service(cases, kind)
                    if "q" in c.factors]
    assert all(c.factors["q"] == 1 for c in combinations.service(
        cases, "shaken"))


@real
@solved
def test_how_far_it_goes_and_what_comes_down():
    h = shaken()
    s = h.now()
    a = Answer(s, results(s))
    rep = s.wind.quake
    whole = sum(f.force[0] for f in rep.floors)
    k = a.order.index("quake|0+")
    # What the feet hold, along X, is the whole push, by 1/(1 − θ).
    got = a.summary["sway"]["quake"]
    factor = got["factors"]["quake|0+"]
    assert abs(sum(f["f"][k, 0] for f in a.feet())) == pytest.approx(
        whole * factor, rel=1e-3)
    assert {(r["storey"], r["axis"]) for r in got["rows"]} == {
        (f.key, n) for f in rep.floors for n in (0, 1)}
    for r in got["rows"]:
        assert r["limit"] == pytest.approx(.020 * r["high"])
        assert r["between"] > 0 and 0 < r["theta"] < .25
        assert r["twist"] == 1.0           # not asked of category B
    told = calc_report._quake(s, got)
    assert "NBR 15421:2023" in told and told.count("<tr>") >= 9
    # A hospital is pushed by half more; what it goes is over I, and θ has no
    # I of its own (9.5, 9.6).
    other = shaken(use=3)
    t = other.now()
    far = Answer(t, results(t)).summary["sway"]["quake"]
    assert far["rows"][0]["theta"] == pytest.approx(
        got["rows"][0]["theta"] / 1.5, rel=.02)
    assert far["rows"][0]["between"] == pytest.approx(
        got["rows"][0]["between"], rel=.05)
    assert far["rows"][0]["limit"] == pytest.approx(
        .5 * got["rows"][0]["limit"])


def test_the_ground_takes_no_more_in_a_quake_unless_it_is_said():
    of = type("Of", (), {"windy": np.array([False, True, False]),
                         "quaked": np.array([False, False, True]),
                         "soil": {}})()
    assert calc_footings.allowed(of, 200).tolist() == pytest.approx(
        [200, 230, 200])
    of.soil = {"shock": 300}
    assert calc_footings.allowed(of, 200)[2] == 300

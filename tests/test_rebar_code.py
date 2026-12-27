# SPDX-License-Identifier: GPL-3.0-or-later
"""The bars laid by the criteria and NBR 6118 (core/rebar_code.py) and the
pieces read out of the engine (core/bim_members.py), against the real one."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from core import bim_engine, bim_link, bim_members, levels, rebar_check
from core import calc_criteria as cc
from core import nbr6118 as code
from core import rebar_code
from core.bim_bars import bar_sets
from core.calc_checks import FAIL, FORCE
from core.calc_criteria import Criteria
from core.history import History, SetPluginDataCommand
from core.scene import Scene

os.environ.setdefault(bim_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
pytestmark = pytest.mark.skipif(bim_engine.find_engine() is None,
                                reason="the BIM engine is not installed")


class _House:
    """Two spans of 5 m on 20 x 20 columns, two storeys at the first one, a
    beam carried by them, and a slab."""

    def __init__(self) -> None:
        self.scene = Scene()
        self.history = History(self.scene)
        self.history.execute(SetPluginDataCommand(
            levels.KEY, levels.payload([
                {"id": "g", "name": "Ground", "z": 0.0},
                {"id": "a", "name": "First", "z": 3.0},
                {"id": "b", "name": "Second", "z": 6.0}])))
        self.ids = self.run(self._make)
        self.link = self.scene.bim

    def run(self, work):
        step = work if isinstance(work, bim_link.BimCommand) else \
            bim_link.BimCommand(work)
        assert self.history.execute(step), (self.history.last_rejected,
                                            self.history.last_error)
        return step.result

    @staticmethod
    def _make(link, _scene):
        at = [lv["id"] for lv in link.levels()]
        out = {}
        for name, x, level in (("c0", 0, 0), ("c1", 5, 0), ("c2", 10, 0),
                               ("c0b", 0, 1)):
            out[name] = link.run("column_create", position=[x, 0],
                                 level=at[level])["id"]
        for name, a, b in (("v1", (0, 0), (5, 0)), ("v2", (5, 0), (10, 0)),
                           ("main", (20, -3), (20, 3)),
                           ("carried", (20, 0), (24, 0))):
            out[name] = link.run("beam_create", start=a, end=b,
                                 level=at[0])["id"]
        out["slab"] = link.run("floor_create", level=at[1], boundary=[
            [0, 0], [10, 0], [10, 4], [0, 4]])["id"]
        return out

    def confirm(self, **change) -> Criteria:
        new = cc.changed(cc.shown(self.scene), **change)[0]
        assert self.history.execute(rebar_code.change(self.scene, new))
        return new

    def arm(self, *names, kinds=("column", "beam", "slab", "raft")):
        self.run(rebar_code.typical(
            self.scene, [self.ids[n] for n in names], kinds))
        return self.sets(*names)

    def sets(self, *names):
        return [s for n in names for s in bar_sets(self.link,
                                                   [self.ids[n]])]

    def reports(self) -> dict:
        found = rebar_check.check(self.link, cc.of(self.scene))
        by = {n: name for name, n in self.ids.items()}
        return {by[r.piece]: r for r in found if r.piece in by}


@pytest.fixture
def house():
    made = _House()
    yield made
    bim_link.close(made.scene)


def test_the_pieces_as_they_stand(house):
    members, ids = bim_members.read(house.link), house.ids
    column = members.all[ids["c0"]]
    assert column.size == (.2, .2) and column.z == (0.0, 3.0)
    v1 = members.all[ids["v1"]]
    first, last = v1.supports
    assert (first.id, last.id) == (ids["c0"], ids["c1"])
    assert v1.clear == pytest.approx((.1, 4.9))
    assert last.next == (ids["v2"],) and not first.next
    carried = members.all[ids["carried"]]
    assert carried.supports[0].id == ids["main"]
    assert carried.supports[1] is None
    assert carried.clear == pytest.approx((.075, 4))
    slab = members.all[ids["slab"]]
    assert slab.thickness == pytest.approx(.12) and slab.covered
    assert [m.id for m in members.over(column)] == [ids["c0b"]]
    assert members.under(members.all[ids["c0b"]]) == [column]


def test_nothing_is_laid_before_the_criteria(house):
    with pytest.raises(rebar_code.Needed):
        rebar_code.typical(house.scene, [house.ids["v1"]], ("beam",))
    assert not bar_sets(house.link)


def test_the_typical_bars_pass_all_that_waits_for_no_force(house):
    house.confirm()
    before = house.link.project["undo"]
    house.arm(*house.ids)
    assert house.link.project["undo"] == before + 1, "one step"
    for name, report in house.reports().items():
        assert not [c for c in report.checks if c.result == FAIL], name
        assert report.result == FORCE, name
    house.history.undo()
    assert not bar_sets(house.link)


def test_the_lengths_are_those_of_the_code(house):
    c = house.confirm()
    low, high, _hoops = house.arm("v1")
    lb = code.basic_anchorage(c.concrete("beam"), "CA-50", .010, True)
    assert low.diameter == .010 and low.set["cover"] == .030
    assert low.set["splice"]["lap"] == rebar_code.up(1.8 * lb)
    assert low.set["anchorage"]["over"] == rebar_code.up(2 * lb)
    assert low.set["anchorage"]["length"] == pytest.approx(lb / .010,
                                                           abs=1e-3)
    # 8 diameters straight past the bend: 11 to the line of the bar.
    assert low.set["anchorage"]["leg"] == pytest.approx(11)
    poor = code.basic_anchorage(c.concrete("beam"), "CA-50", .008, False)
    assert high.set["splice"]["lap"] == rebar_code.up(1.8 * poor)
    main, _hoops = house.arm("c0")
    assert main.set["splice"]["lap"] == rebar_code.up(lb)
    assert max(p[2] for p in main.bars[0].points) == pytest.approx(
        3 + main.set["splice"]["lap"])
    top, _hoops = house.arm("c0b")
    assert max(p[2] for p in top.bars[0].points) == pytest.approx(5.97)


def test_the_bars_follow_the_criteria_and_undo_with_them(house):
    house.confirm()
    was = {s.id: s.set for s in house.arm("v1", "c0")}
    by_hand = next(i for i, s in was.items() if "splice" in s)
    house.run(lambda link, _s: link.run("element_set", id=int(by_hand),
                                        params={"splice": {
                                            **was[by_hand]["splice"],
                                            "lap": 1.5}}))
    c = house.confirm(exposure=3)                   # C30 and 4 cm
    now = {s.id: s.set for s in house.sets("v1", "c0")}
    assert {s["cover"] for s in now.values()} == {.040}
    assert now[by_hand]["splice"]["lap"] == 1.5, "changed by hand, it stays"
    lb = code.basic_anchorage(c.concrete("beam"), "CA-50", .010, True)
    assert now[by_hand]["anchorage"]["length"] == pytest.approx(
        lb / .010, abs=1e-3)
    for name, report in house.reports().items():
        if name in ("v1", "c0"):
            assert not [x for x in report.checks if x.result == FAIL], name
    house.history.undo()
    assert cc.of(house.scene)["exposure"] == 2
    assert {s.set["cover"] for s in house.sets("v1", "c0")} == {.030}


def test_a_long_beam_has_stirrups_across_its_laps(house):
    house.confirm()
    house.ids["long"] = house.run(lambda link, _s: link.run(
        "beam_create", start=[0, 10], end=[15, 10],
        level=link.levels()[0]["id"])["id"])
    sets = house.arm("long")
    assert any(s.set.get("placement") for s in sets)
    found = {c.name: c for c in house.reports()["long"].ordered()[::-1]}
    assert found["Laps of the bottom bars"].result == "pass"
    assert found["Stirrups across the laps"].result == "pass"


def test_a_piece_nothing_serves_is_left_and_told(house):
    house.confirm(bars={"beam_main": [["CA-50", .040]]})
    step = rebar_code.typical(house.scene, [house.ids["c0"],
                                            house.ids["v1"]],
                              ("column", "beam"))
    house.run(step)
    assert house.sets("c0") and not house.sets("v1")
    assert len(step.left()) == 1 and str(house.ids["v1"]) in step.left()[0]


def test_repairs_put_right_what_has_a_single_way(house):
    c = house.confirm()
    house.arm("v1", "v2", "c0")

    def spoil(link, _scene):
        for s in bar_sets(link):
            kind = rebar_check.layout_of(s)
            params = {"cover": .015}
            if kind == "Stirrups":
                params["layout"] = {kind: {"spacing": .35, "hooks": None}}
            else:
                params |= {"splice": None, "anchorage": None,
                           "lap_at_joins": False}
            link.run("element_set", id=int(s.id), params=params)
    house.run(spoil)
    bad = {n: {x.fix for x in r.checks if x.result == FAIL}
           for n, r in house.reports().items() if n in ("v1", "v2", "c0")}
    assert bad["v1"] >= {"cover", "stirrups", "hooks", "anchor"}
    # With so little cover its bars do not even fit in the column above.
    assert bad["c0"] >= {"cover", "stirrups", "hooks", "starters"}
    house.run(rebar_code.fix(c, {house.ids[n]: k for n, k in bad.items()}))
    for name, report in house.reports().items():
        if name in bad:
            assert not [x for x in report.checks if x.result == FAIL], name


def test_another_bar_takes_its_own_lengths(house):
    c = house.confirm()
    low = house.arm("v1")[0]
    house.run(rebar_code.set_bar(c, low, "CA-50", .020))
    low = house.sets("v1")[0]
    assert low.diameter == pytest.approx(.020) and low.grade == "CA-50"
    assert low.mass == pytest.approx(2.466, abs=.003)
    lb = code.basic_anchorage(c.concrete("beam"), "CA-50", .020, True)
    assert low.set["splice"]["lap"] == rebar_code.up(1.8 * lb)
    house.run(rebar_code.set_layout(c, low, count=3))
    low = house.sets("v1")[0]
    # Two of three lapped together: over half of them.
    assert low.set["splice"]["lap"] == rebar_code.up(2 * lb)
    house.run(rebar_code.remove(low))
    assert low.id not in {s.id for s in house.sets("v1")}


def test_what_did_not_change_is_not_checked_again(house, monkeypatch):
    c = house.confirm()
    house.arm("v1", "v2", "c0")
    kept, asked = {}, []
    real = rebar_check.report
    monkeypatch.setattr(rebar_check, "report", lambda m, *a: (
        asked.append(m.id), real(m, *a))[1])
    first = rebar_check.check(house.link, c, kept)
    asked.clear()
    assert rebar_check.check(house.link, c, kept) == first and not asked
    low = house.sets("v2")[0]
    house.run(rebar_code.set_bar(c, low, "CA-50", .016))
    rebar_check.check(house.link, c, kept)
    # The beam that changed and the one that laps with it.
    assert sorted(asked) == sorted((house.ids["v1"], house.ids["v2"]))


def test_the_other_pieces_take_the_cover_and_the_laps(house):
    """Walls, strips, caps and piles are laid by the engine, with what the
    criteria give; a raft has the least mesh, as a slab."""
    c = house.confirm()

    def make(link, _scene):
        at = link.levels()[0]["id"]
        cap = link.run("pile_cap_create", position=[40, 0], level=at)["id"]
        return {
            "wall": link.run("wall_create", start=[30, 10], end=[36, 10],
                             level=at)["id"],
            "strip": link.run("strip_footing_create", start=[30, 20],
                              end=[36, 20], level=at)["id"],
            "cap": cap,
            "raft": link.run("foundation_slab_create", level=at, boundary=[
                [50, 0], [56, 0], [56, 4], [50, 4]])["id"]}
    house.ids |= house.run(make)
    for command, name in (("strip_rebar_create", "strip"),
                          ("pile_cap_rebar_create", "cap")):
        house.run(rebar_code.others(house.scene, command,
                                    [house.ids[name]]))
        sets = house.sets(name)
        assert sets, name
        assert {s.set["cover"] for s in sets} == {c.cover("foundation")}
    house.arm("raft")
    report = house.reports()["raft"]
    assert not [x for x in report.checks if x.result == FAIL]
    assert "Thickness of the slab" not in {x.name for x in report.checks}


def _beam(house, name, start, end, w=.2, h=.5):
    """A beam of its own section, called ``name``."""
    def make(link, _scene):
        kind = link.run("type_duplicate", name=f"{name} type", type=next(
            t["id"] for t in link.types("beam") if "40" in t["name"]))["id"]
        link.run("type_set", type=kind, params={"width": w, "height": h})
        return link.run("beam_create", start=start, end=end, type=kind,
                        level=link.levels()[0]["id"])["id"]
    house.ids[name] = house.run(make)
    return house.ids[name]


def _column(house, name, at, size, level=0, turn=0.0):
    def make(link, _scene):
        kind = link.run("type_duplicate", name=f"{name} type", type=next(
            t["id"] for t in link.types("column") if "20 x" in t["name"]))[
                "id"]
        link.run("type_set", type=kind, params={"section": {
            "Rectangular": {"width": size[0], "depth": size[1]}}})
        return link.run("column_create", position=at, type=kind,
                        rotation=turn, level=link.levels()[level]["id"])["id"]
    house.ids[name] = house.run(make)
    return house.ids[name]


def _wrong(house, *names) -> dict:
    return {n: [x.name for x in r.checks if x.result == FAIL]
            for n, r in house.reports().items() if n in names}


def test_a_type_of_bar_without_steel_stops_nothing(house):
    house.confirm()
    house.run(lambda link, _s: link.run("type_set", type=link.run(
        "type_duplicate", type=link.types("rebar")[0]["id"],
        name="#4")["id"], params={"grade": ""}))
    house.arm("v1", "c0")
    assert house.sets("v1") and house.sets("c0")


def test_a_bar_of_an_unknown_steel_is_told_and_stops_nothing(house):
    c = house.confirm()
    house.arm("v1", "v2")
    odd = house.sets("v1")[0]

    def spoil(link, _scene):
        kind = link.run("type_duplicate", type=odd.type, name="G60")["id"]
        link.run("type_set", type=kind, params={"grade": "Grade 60"})
        link.run("elements_set_type", type=kind, ids=[int(odd.id)])
    house.run(spoil)
    reports = house.reports()
    assert "Steel of the bars" in {x.name for x in reports["v1"].checks}
    assert reports["v2"].checks
    house.confirm(exposure=3)
    odd = house.sets("v1")[0]
    house.run(rebar_code.fix(c, {house.ids["v1"]: {"cover", "lap"}}))
    house.run(rebar_code.set_layout(c, odd, count=3))
    house.run(rebar_code.set_bar(c, house.sets("v1")[0], "CA-50", .010))
    assert "Steel of the bars" not in {
        x.name for x in house.reports()["v1"].checks}


def test_a_repair_never_takes_away(house):
    """5 cm of cover and a lap of 2.5 m, asked for by hand, stay when the
    stirrups are put right."""
    c = house.confirm()
    _beam(house, "long", [0, 20], [14, 20], .15, .4)
    low, high, hoops, *_more = house.arm("long")

    def spoil(link, _scene):
        link.run("element_set", id=int(low.id), params={"cover": .05})
        link.run("element_set", id=int(high.id), params={"splice": {
            **high.set["splice"], "lap": 2.5}})
        link.run("element_set", id=int(low.id), params={"splice": {
            **low.set["splice"], "lap": .30}})
        link.run("element_set", id=int(hoops.id), params={"cover": .01})
    house.run(spoil)
    house.run(rebar_code.fix(c, {house.ids["long"]: {"cover", "lap"}}))
    now = {s.id: s for s in house.sets("long")}
    assert now[low.id].set["cover"] == .05
    assert now[high.id].set["splice"]["lap"] == 2.5
    assert now[low.id].set["splice"]["lap"] == low.set["splice"]["lap"]
    assert now[hoops.id].set["cover"] == .03


def test_top_bars_at_each_end_are_not_one_bar_cut(house):
    c = house.confirm()
    n = _beam(house, "v", [0, 20], [6, 20])

    def lay(link, _scene):
        link.run("rebar_place", sets=[
            {"host": n, "layout": "top", "diameter": .0125, "count": 2,
             "cover": .035, "from": a, "to": b}
            for a, b in ((.03, 1.5), (4.5, 5.97))])
    house.run(lay)
    names = {x.name for x in house.reports()["v"].checks}
    assert "Laps of the top bars" not in names
    before = [s.set for s in house.sets("v")]
    house.run(rebar_code.fix(c, {n: {"lap", "anchor", "lap_steel"}}))
    assert [s.set for s in house.sets("v")] == before


def test_a_narrow_beam_is_served(house):
    house.confirm()
    _beam(house, "thin", [0, 20], [5, 20], .12, .30)
    house.arm("thin")
    assert house.sets("thin") and _wrong(house, "thin") == {"thin": []}


def test_a_column_thinner_above_has_starter_bars(house):
    c = house.confirm()
    _column(house, "low", [30, 0], (.4, .4))
    _column(house, "high", [30, 0], (.2, .2), 1)
    house.arm("low", "high")
    assert _wrong(house, "low", "high") == {"low": [], "high": []}
    main = house.sets("low")[0]
    assert max(b.points[:, 2].max() for b in main.bars) == pytest.approx(2.97)
    down = next(s for s in house.sets("high") if s.set.get("placement"))
    assert {round(float(v), 3) for v in down.bars[0].points[:, 2]} == {
        2.62, 3.38}
    # Laid in the other order, or taken away and asked for again, the same.
    house.run(rebar_code.remove(down))
    assert _wrong(house, "low")["low"] == ["Main bars into the column above"]
    house.run(rebar_code.fix(c, {house.ids["low"]: {"starters"}}))
    assert _wrong(house, "low", "high") == {"low": [], "high": []}


@pytest.mark.parametrize("low, high, bars", [
    ((.30, .30), (.25, .25), True), ((.40, .40), (.36, .36), True),
    ((.30, .30), (.28, .28), True), ((.20, .20), (.40, .40), False),
    ((.30, .30), (.30, .30), False)])
def test_columns_that_change_a_little(house, low, high, bars):
    """The cover above is kept by starter bars; a column that grows has the
    bars from below aside of its own, and longer laps."""
    c = house.confirm()
    _column(house, "low", [30, 0], low)
    _column(house, "high", [30, 0], high, 1)
    house.arm("low", "high")
    assert _wrong(house, "low", "high") == {"low": [], "high": []}
    assert any(s.set.get("placement") for s in house.sets("high")) == bars
    # And they follow the criteria and the bar of the column above.
    house.confirm(badly_cast=True)
    assert _wrong(house, "low", "high") == {"low": [], "high": []}
    main = next(s for s in house.sets("high") if rebar_check.layout_of(s)
                == "Longitudinal" and not s.set.get("placement"))
    house.run(rebar_code.set_bar(cc.of(house.scene), main, "CA-50", .016))
    assert _wrong(house, "low", "high") == {"low": [], "high": []}
    found = {x.name: x for x in house.reports()["high"].checks}
    if bars:
        assert found["Starter bars against the main ones"].result == "pass"
    assert "Starter bars at the base of the column" not in found
    assert c.gamma() == 1.4


def test_a_bar_longer_than_those_sold_is_put_right(house):
    c = house.confirm()
    _beam(house, "long", [0, 20], [14, 20], .15, .4)
    house.arm("long")

    def spoil(link, _scene):
        for s in house.sets("long"):
            if s.set.get("splice"):
                link.run("element_set", id=int(s.id), params={"splice": {
                    **s.set["splice"], "max_length": 14.5}})
    house.run(spoil)
    assert "Longest bar" in _wrong(house, "long")["long"]
    house.run(rebar_code.fix(c, {house.ids["long"]: {"lap"}}))
    assert "Longest bar" not in _wrong(house, "long")["long"]


def test_a_beam_on_a_wall_and_on_a_steel_column(house):
    house.confirm()

    def make(link, _scene):
        at = link.levels()[0]["id"]
        for x in (0, 5):
            link.run("wall_create", start=[x, 48], end=[x, 52], level=at)
        steel = next(t["id"] for t in link.types("column")
                     if "H 200" in t["name"])
        link.run("column_create", position=[10, 60], level=at, type=steel)
        link.run("column_create", position=[5, 60], level=at)
        made = [link.run("beam_create", start=[a, y], end=[b, y],
                         level=at)["id"] for a, b, y in (
                             (0, 5, 50), (5, 10, 60))]
        cross = [link.run("beam_create", start=a, end=b, level=at)["id"]
                 for a, b in (((60, 0), (60, 8)), ((56, 4), (64, 4)))]
        return dict(zip(("walls", "steel", "x1", "x2"), made + cross))
    house.ids |= house.run(make)
    members = bim_members.read(house.link).all
    assert [s.kind for s in members[house.ids["walls"]].supports] == [
        "wall"] * 2
    assert members[house.ids["steel"]].supports[1].kind == "other"
    assert members[house.ids["x1"]].crossed == (house.ids["x2"],)
    house.arm("walls", "steel", "x1")
    assert _wrong(house, "steel", "x1") == {"steel": [], "x1": []}


def test_what_the_option_shown_leaves_out_is_not_there(house):
    house.confirm()
    link = house.link

    house.run(lambda link, _s: link.run(
        "option_set_create", name="Set", options=["A", "B"]))
    ids = [o["id"] for o in link.query("options_list")["sets"][0]["options"]]
    away = house.ids["c2"]
    house.run(lambda link, _s: link.run("elements_option_set", ids=[away],
                                        option=ids[1]))
    assert not link.project["elements"][str(away)]["option"] is None
    assert away not in bim_members.read(link).all
    level = link.levels()[0]["id"]
    house.run(rebar_code.typical(house.scene, [], ("column", "beam"), level))
    assert not house.sets("c2") and house.sets("c0")


def test_the_stirrups_follow_the_main_bar_and_the_concrete(house):
    c = house.confirm()
    main, hoops = house.arm("c0")
    assert hoops.set["layout"]["Stirrups"]["spacing"] == .10    # 12 x 10 mm
    house.run(rebar_code.set_bar(c, main, "CA-50", .016))
    main, hoops = house.sets("c0")
    assert hoops.set["layout"]["Stirrups"]["spacing"] == .15    # 12 x 16
    house.run(rebar_code.set_layout(c, hoops, spacing=.08))
    house.run(rebar_code.set_bar(c, main, "CA-50", .010))
    _main, hoops = house.sets("c0")
    assert hoops.set["layout"]["Stirrups"]["spacing"] == .08, "by hand"
    # 25 x 70: 5 mm every 15 cm in C25; C50 has 1.6 times its tension.
    _beam(house, "v", [0, 20], [6, 20], .25, .70)
    house.arm("v")

    def apart():
        return next(s.set["layout"]["Stirrups"]["spacing"]
                    for s in house.sets("v") if "Stirrups" in s.set["layout"])
    assert apart() == .15
    house.confirm(grade={"beam": 50})
    assert apart() == .10
    # A better concrete asks for more steel below too (0.208 %): that is not
    # a length, and the check tells it.
    assert _wrong(house, "v") == {"v": ["Least bottom steel at mid-span"]}


def test_a_beam_wider_than_its_column(house):
    """The bars that go by the column lap over it with those of the next
    beam."""
    house.confirm()
    for name, x in (("p0", 0), ("p1", 6), ("p2", 12)):
        _column(house, name, [x, 30], (.4, .2))
    _beam(house, "a", [0, 30], [6, 30], .30, .5)
    _beam(house, "b", [6, 30], [12, 30], .30, .5)
    house.arm("a", "b")
    found = {x.name: x for x in house.reports()["a"].checks}
    assert found["Top bars over the inner supports"].result == "pass"
    assert _wrong(house, "a", "b") == {"a": [], "b": []}


def test_a_wide_flat_beam_has_its_legs(house):
    c = house.confirm()
    _beam(house, "flat", [0, 20], [5, 20], .80, .30)
    house.arm("flat")
    assert "Distance between legs of the stirrups" not in _wrong(
        house, "flat")["flat"]
    hoops = next(s for s in house.sets("flat")
                 if "Stirrups" in s.set["layout"])
    house.run(lambda link, _s: link.run("element_set", id=int(hoops.id),
                                        params={"legs": 2}))
    assert "Distance between legs of the stirrups" in _wrong(
        house, "flat")["flat"]
    house.run(rebar_code.fix(c, {house.ids["flat"]: {"legs"}}))
    assert "Distance between legs of the stirrups" not in _wrong(
        house, "flat")["flat"]


def test_a_tie_beam_rests_on_its_caps_and_a_beam_on_a_wall(house):
    house.confirm()

    def make(link, _scene):
        at = link.levels()[0]["id"]
        for x in (0, 5):
            link.run("pile_cap_create", position=[x, 40], level=at)
        wall = next(t["id"] for t in link.types("wall"))
        return {"tie": link.run("beam_create", start=[0, 40], end=[5, 40],
                                level=at, top_offset=0.0)["id"],
                "wall": link.run("wall_create", start=[30, 38], end=[30, 42],
                                 level=at, type=wall)["id"]}
    house.ids |= house.run(make)
    tie = bim_members.read(house.link).all[house.ids["tie"]]
    assert [s.kind for s in tie.supports] == ["foundation"] * 2
    house.arm("tie")
    assert "Distance between stirrups" not in _wrong(house, "tie")["tie"]


def test_each_command_takes_its_own_pieces_and_the_bars_of_the_work(house):
    c = house.confirm(bars={"foundation_main": [["CA-50", .008]]})

    def make(link, _scene):
        at = link.levels()[0]["id"]
        link.run("wall_create", start=[30, 10], end=[36, 10], level=at)
        return {
            "strip": link.run("strip_footing_create", start=[30, 20],
                              end=[36, 20], level=at)["id"],
            "cap": link.run("pile_cap_create", position=[40, 0],
                            level=at)["id"]}
    house.ids |= house.run(make)
    level = house.link.levels()[0]["id"]
    house.run(rebar_code.others(house.scene, "strip_rebar_create", [],
                                level))
    assert house.sets("strip") and not house.sets("cap")
    assert {s.diameter for s in house.sets("strip")} == {.008}
    house.run(rebar_code.others(house.scene, "pile_cap_rebar_create", [],
                                level))
    assert house.sets("cap")
    assert not [x for n in ("strip", "cap") for x in
                house.reports()[n].checks if x.result == FAIL]
    step = rebar_code.others(house.scene, "wall_rebar_create",
                             [house.ids["cap"]])
    assert not house.history.execute(step)
    assert house.history.last_rejected
    assert c.bars("foundation_main") == [("CA-50", .008)]


def test_a_piece_that_is_gone_keeps_no_criteria(house):
    c = house.confirm()
    n = house.ids["v2"]
    house.history.execute(rebar_code.change(house.scene, cc.with_piece(
        c, "beam", n, grade=25, cover=.05)))
    house.run(lambda link, _s: link.run("elements_delete", ids=[n]))
    there = house.link.project["elements"]
    assert str(n) not in there
    new = cc.changed(cc.pruned(cc.of(house.scene), there), exposure=3)[0]
    assert new["pieces"] == {}
    assert house.history.execute(rebar_code.change(house.scene, new))


def test_the_bars_meet_the_faces_of_a_turned_column(house):
    house.confirm()
    for name, x in (("t0", 0), ("t1", 6)):
        _column(house, name, [x, 30], (.2, .6), turn=45.0)
    _beam(house, "skew", [0, 30], [6, 30], .30, .5)
    house.arm("skew")
    found = {x.name: x for x in house.reports()["skew"].checks}
    assert found["Cover at the ends of the bars"].value == pytest.approx(
        .03, abs=.004)
    assert _wrong(house, "skew") == {"skew": []}

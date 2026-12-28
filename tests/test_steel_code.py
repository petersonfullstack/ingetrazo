# SPDX-License-Identifier: GPL-3.0-or-later
"""The usual steel joints (core/steel_code.py): sizes against the pages of the
Gerdau manual, what NBR 8800 says of them, and in the model."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from core import bim_engine, bim_link, bim_place, levels, steel_code
from core import steel_tables as tables
from core.history import History, SetPluginDataCommand
from core.scene import Scene
from core.steel_code import Piece

os.environ.setdefault(bim_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
real = pytest.mark.skipif(bim_engine.find_engine() is None,
                          reason="the BIM engine is not installed")


def beam(name, d, b, tw, tf, **more) -> Piece:
    return Piece(1, more.pop("category", "beam"), name, d * .001, b * .001,
                 tw * .001, tf * .001, **more)


W200 = beam("W200x15", 200, 100, 4.3, 5.2)
W360 = beam("W360x51", 355, 171, 7.2, 11.6)
W460 = beam("W460x89", 463, 192, 10.5, 17.7)
W530 = beam("W530x92", 533, 209, 10.2, 15.6)
H200 = beam("W200x46,1 (H)", 203, 203, 7.2, 11, category="column")


def mm(joint, *keys):
    return tuple(round(joint.params[k] * 1000, 1) for k in keys)


# ---- the tables, page by page -----------------------------------------------------

def test_angles_and_plates_are_those_of_the_manual() -> None:
    # LCPP 30-B, page 33: 3 bolts of 3/4", L 76 x 76 x 6,4 x 230.
    j = steel_code.usual("clip", W360)
    assert (j.standard, j.params["rows"]) == ("LCPP 30-B", 3)
    assert mm(j, "bolt_diameter", "hole", "leg", "thickness", "gauge",
              "spacing", "first", "edge", "clearance") == (
        19, 21, 76, 6.4, 45, 75, 75, 40, 10)
    # W 530, page 39: 4 bolts of 7/8" and L 102 x 102 x 8.
    j = steel_code.usual("clip_welded", W530)
    assert j.standard == "LCSP 40-C" and j.params["shop_welded"]
    assert mm(j, "leg", "gauge", "bolt_diameter", "weld") == (102, 65, 22, 6)
    # The fillet of the angles: pages 46, 50 and 57.
    assert [mm(steel_code.usual("clip_welded", p), "weld")[0]
            for p in (W200, W360, W530)] == [4, 5, 6]
    assert [o.standard for o in steel_code.joints("clip", W530)] == [
        "LCPP 40-C", "LCPP 50-C", "LCPP 60-C"]
    # LCHE 30-B, page 75; LCHS 30-B, page 102; LCHS 20-A, page 100.
    j = steel_code.usual("end_flexible", W360)
    assert (j.standard, mm(j, "thickness", "width", "gauge", "weld")) == (
        "LCHE 30-B", (6.3, 200, 120, 5))
    j = steel_code.usual("shear_tab", W360)
    assert (j.standard, mm(j, "thickness", "standoff", "edge", "weld")) == (
        "LCHS 30-B", (6.3, 75, 40, 5))
    j = steel_code.usual("shear_tab", W200)
    assert (j.standard, mm(j, "first", "spacing", "edge_end")) == (
        "LCHS 20-A", (70, 60, 25))
    # LMSS of the W 530, page 152: 6 of 7/8", Ch 9,5, fillet of 8.
    j = steel_code.usual("flange_welds", W530)
    assert j.params["rows"] == 6 and j.params["penetration"]
    assert mm(j, "bolt_diameter", "thickness", "weld") == (22, 9.5, 8)


def test_the_rigid_end_plate_is_the_example_of_the_manual() -> None:
    """6.3.1 and 6.3.2: 220 x 563 with 6 bolts of 1", 623 with 8."""
    for kind, high in (("end_rigid", 563), ("end_rigid_both", 623)):
        j = steel_code.usual(kind, W460)
        width, t, up, down, bolt = mm(j, "width", "thickness", "extend_top",
                                      "extend_bottom", "bolt_diameter")
        assert (width, t, bolt) == (220, 31.5, 25)
        assert 463 + up + down == high
    # Fillets on a light one (page 117), penetration on that one.
    j = steel_code.usual("end_rigid", W200)
    assert mm(j, "weld_flange", "weld", "thickness") == (5, 4, 16)
    assert not j.params["penetration"]
    assert steel_code.usual("end_rigid", W460).params["web_penetration"]


def test_bases_are_those_of_the_manual() -> None:
    # PBE, page 251: 450 x 350 x 37,5 with 4 anchors of 1 1/2".
    j = steel_code.joints("base_fixed", H200)[0]
    assert j.standard == "PBE W200x46,1"
    assert mm(j, "length", "width", "thickness", "spacing", "gauge",
              "bolt_diameter", "hole", "anchor_length", "projection") == (
        450, 350, 37.5, 330, 190, 38, 60, 750, 250)
    assert (j.params["rows"], j.params["columns"]) == (2, 2)
    # Three lines of anchors on a wide one (page 291).
    wide = beam("HP310x125 (H)", 312, 312, 17.4, 17.4, category="column")
    assert steel_code.usual("base_fixed", wide).params["columns"] == 3
    # PBR, page 206: three plates, two anchors 150 apart.
    found = steel_code.joints("base_hinged", H200)
    assert [mm(j, "length", "width", "thickness") for j in found] == [
        (250, 250, 19), (300, 300, 25), (350, 300, 31.5)]
    assert found[0].params["rows"] == 1 and mm(found[0], "gauge") == (150,)
    # Its fillets, on the flanges and the web, are each profile's (10.6).
    for name, legs in (("W150x13", (5, 5)), ("W200x22,5", (0, 6)),
                       ("W200x15", (6, 5)), ("W250x25,3", (8, 6)), ("W250x73", (0, 0))):
        one = steel_code.joints("base_hinged", beam(
            name, 250, 150, 7, 10, category="column"))[0]
        assert mm(one, "weld_flange", "weld") == legs, name
        assert (one.params["penetration"], one.params["web_penetration"]) == (
            legs[0] == 0, legs[1] == 0)
    assert len(tables.hinged()["W200x100"][1]) == 3


def test_anchors_are_as_far_apart_as_table_18_asks() -> None:
    """The manual has those of 1 1/2" 60 mm from the edge, where 80 are
    asked: the same base is offered with its anchors farther."""
    manual, spaced = steel_code.joints("base_fixed", H200)
    bad = {c.name for c in steel_code.checks("base_fixed", manual.params,
                                             H200) if c.result == "fail"}
    assert bad == {"Anchor to the plate's edge", "Anchor to the column"}
    assert spaced.standard == steel_code.SPACED
    # 203 + 2 x 80 up to 370, and 80 past them on each side.
    assert mm(spaced, "spacing", "length", "gauge", "width", "thickness",
              "anchor_length") == (370, 530, 190, 350, 37.5, 750)
    assert steel_code.usual("base_fixed", H200) == spaced
    for name in tables.hinged():
        high = int(name.split("x")[0].lstrip("WHP"))
        piece = beam(name, high, high if high < 400 else 200, 8, 12,
                     category="column")
        for kind in ("base_fixed", "base_hinged"):
            j = steel_code.usual(kind, piece)
            assert not [c for c in steel_code.checks(kind, j.params, piece)
                        if c.clause == "Tab. 18" and c.result == "fail"], (
                name, kind)


def test_every_profile_of_the_catalogue_has_its_bases() -> None:
    fixed, hinged, rigid = tables.fixed(), tables.hinged(), tables.rigid()
    assert len(fixed) == 107 and set(fixed) < set(hinged)
    assert set(hinged) - set(fixed) == {"W610x101"}
    assert set(rigid) - set(fixed) == {"W610x101"}
    # Every base holds its own anchors, by the least edge of Table 16.
    for name, b in fixed.items():
        edge = (b["length"] - b["along"]) / 2
        assert edge >= steel_code.least_edge(b["bolt"] / 1000) * 1000 - 3, name


def test_what_the_manual_has_not_comes_from_the_section() -> None:
    welded = beam("CVS 500x123", 500, 350, 9.5, 16)
    for kind in steel_code.KINDS:
        if kind == "column_splice":
            continue
        j = steel_code.usual(kind, welded)
        assert j.standard == ""
        assert not [c for c in steel_code.checks(kind, j.params, welded)
                    if c.result == "fail"], kind
    assert steel_code.usual("end_rigid", welded).standard == ""
    tube = Piece(1, "beam", "SHS 100x100x4", .1, .1)
    with pytest.raises(steel_code.NoJoint):
        steel_code.usual("shear_tab", tube)
    assert steel_code.usual("base_fixed", tube).standard == ""
    assert steel_code.joints("gusset", tube)


def test_a_standard_is_for_the_profiles_the_manual_gives_it() -> None:
    assert steel_code.usual("clip", W360).standard == "LCPP 30-B"
    other = beam("W360x101", 357, 255, 10.5, 18.3)
    found = steel_code.joints("clip", other)
    assert {j.standard for j in found} == {""} and mm(
        found[0], "leg", "gauge") == (76, 45)
    titles = [j.title() for j in steel_code.joints("shear_tab", other)]
    assert len(set(titles)) == len(titles) > 1


def test_names_are_read_as_they_are_written() -> None:
    for text in ("W 360 x 51,0", "W360x51 (H)", "W360X51.0"):
        assert steel_code.designation(text) == "W360x51"
    assert steel_code.designation("W360x44") == "W360x44,6"


# ---- NBR 8800:2024 ---------------------------------------------------------------

def test_edges_and_fillets_of_the_code() -> None:
    least = [round(steel_code.least_edge(d / 1000) * 1000, 1)
             for d in (16, 19, 20, 22, 24, 25, 27, 30, 32, 38)]
    assert least == [22, 25, 26, 28, 30, 32, 34, 38, 41, 47.5]
    assert [round(steel_code.least_fillet(t / 1000) * 1000)
            for t in (4, 6.3, 8, 12.5, 16, 19, 25)] == [3, 3, 5, 5, 6, 6, 8]


def test_a_fillet_goes_by_what_it_joins() -> None:
    """On the flanges by the flange (11,6) or the plate, not by the web."""
    j = steel_code.usual("end_rigid", beam("X", 355, 171, 6, 20))
    p = {**j.params, "weld": .003, "weld_flange": .003, "thickness": .0315}
    bad = [(c.name, round(c.limit, 4)) for c in steel_code.checks(
        "end_rigid", p, beam("X", 355, 171, 6, 20)) if c.result == "fail"]
    assert bad == [("Fillet on the flanges", .008)]


def _room(**more) -> dict:
    return {"of": "fin", "thickness": .0063, "edge": .040, "edge_far": .040,
            "apart": .075, "apart_far": .075, **more}


def test_bolts_are_checked_where_they_are() -> None:
    j = steel_code.usual("shear_tab", W360)

    def bad(*rooms) -> set:
        return {(c.name, c.clause) for c in steel_code.checks(
            "shear_tab", j.params, W360, rooms) if c.result == "fail"}
    assert not bad(_room())
    assert bad(_room(edge=.020)) == {("Bolt to the edge", "Tab. 16")}
    # 12 x 6,3 = 75,6 mm; 24 x 6,3 = 151 mm; 2,7 x 19 = 51,3 mm.
    assert bad(_room(edge_far=.130)) == {
        ("Farthest edge from a bolt", "6.3.12")}
    assert bad(_room(apart_far=.160)) == {
        ("Farthest bolt from another", "6.3.10")}
    assert bad(_room(apart=.045)) == {("Bolt to bolt", "6.3.9")}
    support = _room(of="support", edge=.020, edge_far=None, apart=None,
                    apart_far=None)
    assert bad(_room(), support) == {
        ("Bolt to the edge of the column", "Tab. 16")}


# ---- in the model ----------------------------------------------------------------

class _Frame:
    """Two columns, a beam between them, one that rests on it, a brace, and a
    column on another."""

    def __init__(self) -> None:
        self.scene = Scene()
        self.history = History(self.scene)
        self.history.execute(SetPluginDataCommand(
            levels.KEY, levels.payload([
                {"id": "g", "name": "Ground", "z": 0.0},
                {"id": "a", "name": "First", "z": 4.0},
                {"id": "b", "name": "Second", "z": 8.0}])))
        self.ids = self.run(bim_link.BimCommand(self._make))
        self.link = self.scene.bim

    def run(self, step):
        assert self.history.execute(step), (self.history.last_rejected,
                                            self.history.last_error)
        return step.result

    @staticmethod
    def _make(link, _scene):
        at = [lv["id"] for lv in link.levels()]

        def kind(category, series, row):
            link.run("profile_import", series=series, designations=[row])
            return link.run("profile_type_create", category=category,
                            profile=row)["id"]
        column = kind("column", "HP", "HP310x93 (H)")
        w = kind("beam", "W", "W360x51")
        angle = kind("beam", "L-LAM", "L 76x6,4")
        out = {}
        for name, x, level in (("c0", 0, 0), ("c1", 6, 0), ("up", 0, 1)):
            out[name] = link.run("column_create", position=[x, 0], type=column,
                                 rotation=90, level=at[level])["id"]
        for name, a, b in (("v1", (0, 0), (6, 0)), ("v2", (3, 0), (3, 4))):
            out[name] = link.run("beam_create", start=a, end=b, type=w,
                                 level=at[0], top_offset=3.5)["id"]
        out["brace"] = link.run("brace_create", start=[0, 0, .1],
                                end=[6, 0, 3.3], type=angle,
                                level=at[0])["id"]
        out["concrete"] = link.run("column_create", position=[20, 0],
                                   level=at[0])["id"]
        return out

    def connect(self, kind, *names, **more):
        step = steel_code.Connect(kind, [self.ids[n] for n in names], **more)
        return self.run(step), step

    def joint(self, i) -> dict:
        return self.link.query("element_get", id=bim_link.number(i))


@real
def test_joints_go_where_they_belong() -> None:
    f = _Frame()
    made, step = f.connect("shear_tab", "v1")
    assert len(made) == 2 and not step.left()
    got = f.joint(made[0])
    assert got["params"]["spec"]["standard"] == "LCHS 30-B"
    assert got["derived"]["bolt_count"] == 3
    # The other beam rests on that one and its far end is free: no news.
    made, step = f.connect("clip", "v2")
    assert len(made) == 1 and not step.left()
    # Over the other one, the joint for equal columns; the lower has none.
    made, step = f.connect("column_splice", "up", "c1")
    assert len(made) == 1 and "no member" in " ".join(step.left())
    assert f.joint(made[0])["params"]["spec"]["standard"] == "EP 1"
    # The concrete column takes no steel base, even with all of the level.
    level = f.link.levels()[0]["id"]
    made = f.run(steel_code.Connect("base_fixed", (), level=level))
    assert len(made) == 2
    made, _ = f.connect("gusset", "brace")
    assert len(made) == 2
    # Undone, the beam is whole again.
    assert f.history.undo()
    assert f.link.query("steel_list")["bolts"]


@real
def test_the_manual_against_the_code_in_force() -> None:
    """Measured on what is drawn: its joints pass but for the flexible end
    plate, whose bottom is 130 mm from its last bolt (6.3.12)."""
    f = _Frame()
    piece = steel_code.pieces(f.link)[f.ids["v1"]]
    for kind in ("clip", "clip_welded", "end_flexible", "shear_tab",
                 "end_rigid", "end_rigid_both", "flange_welds",
                 "flange_plates"):
        for j in steel_code.joints(kind, piece):
            got = steel_code.tried(f.link, j, piece)
            assert got["rooms"], (kind, got)
            bad = [(c.name, round(c.value * 1000), round(c.limit * 1000, 1))
                   for c in steel_code.checks(kind, j.params, piece,
                                              got["rooms"])
                   if c.result == "fail"]
            assert bad == ([("Farthest edge from a bolt", 130, 75.6)]
                           if kind == "end_flexible" else []), (
                kind, j.standard, bad)


@real
def test_angles_are_named_after_the_notches() -> None:
    f = _Frame()
    made, _ = f.connect("clip", "v2")
    assert f.joint(made[0])["params"]["spec"]["standard"] == "LCPP 32-B"
    made, _ = f.connect("clip", "v1")
    assert {f.joint(i)["params"]["spec"]["standard"] for i in made} == {
        "LCPP 30-B"}


@real
def test_a_rigid_plate_cut_at_the_columns_top_loses_its_name() -> None:
    """The lower columns end at 4 m: a beam there has no room over it on the
    one with nothing on top, and all of it on the one that goes on."""
    f = _Frame()
    level = f.link.levels()[0]["id"]
    kind = f.link.row(f.link.id_of(f.ids["v1"]))["type"]
    f.ids["top"] = f.run(bim_link.BimCommand(lambda link, _s: link.run(
        "beam_create", start=[0, 0], end=[6, 0], type=kind, level=level,
        top_offset=4.0)["id"]))
    made, _ = f.connect("end_rigid", "top")
    got = {g["params"]["end"].lower(): g for g in map(f.joint, made)}
    assert [(got[e]["derived"]["short"],
             got[e]["params"]["spec"].get("standard"))
            for e in ("start", "end")] == [(False, "LMPA W360x51"),
                                           (True, None)]


@real
def test_a_size_changes_alone_and_a_new_profile_is_told() -> None:
    f = _Frame()
    made, _ = f.connect("shear_tab", "v1")
    one, two = (bim_link.number(i) for i in made)
    f.run(steel_code.change([one], None, {"forces": {"v": 100.0}}))
    f.run(steel_code.change([one, two], None, {"steel": "ASTM A572"}))
    f.run(steel_code.change([one, two], {"thickness": .008}))
    a, b = (f.link.query("element_get", id=n)["params"]["spec"]
            for n in (one, two))
    assert (a["forces"]["v"], a["steel"], b["steel"]) == (
        100.0, "ASTM A572", "ASTM A572")
    assert not b.get("forces"), "the forces are the other one's"
    # The beam changes: its joints are for another, until made again.
    def grow(link, _scene):
        link.run("profile_import", series="W", designations=["W530x92"])
        kind = link.run("profile_type_create", category="beam",
                        profile="W530x92")["id"]
        link.run("elements_set_type", ids=[f.ids["v1"]], type=kind)
    f.run(bim_link.BimCommand(grow))
    assert f.link.query("element_get", id=one)["params"]["spec"][
        "profile"] == "W360x51"
    again = [f.joint(i)["params"] for i in f.run(steel_code.renew(
        [one, two]))]
    assert {p["spec"]["profile"] for p in again} == {"W530x92"}
    assert {p["spec"]["standard"] for p in again} == {"LCHS 40-B"}
    assert {p["spec"]["steel"] for p in again} == {"ASTM A572"}
    assert [p["spec"].get("forces", {}) and p["spec"]["forces"]["v"]
            for p in again if p["spec"].get("forces")] == [100.0]


@real
def test_what_takes_no_joint_says_why() -> None:
    f = _Frame()
    step = steel_code.Connect("base_fixed", [f.ids["concrete"]])
    assert not f.history.execute(step)
    assert "not of steel" in f.history.last_rejected
    # A beam with both ends free; and one served by one end.
    f.ids["free"] = f.run(bim_link.BimCommand(lambda link, _s: link.run(
        "beam_create", start=[40, 0], end=[44, 0],
        type=link.row(link.id_of(f.ids["v1"]))["type"])["id"]))
    made, step = f.connect("shear_tab", "free", "v2")
    assert len(made) == 1 and step.left() == ["nothing there takes it (1)"]
    made, step = f.connect("shear_tab", "v2")
    assert not made and step.there == 1 and not step.left()


@real
def test_limits_and_accesses_are_told() -> None:
    f = _Frame()
    with pytest.raises(Exception) as refused:
        f.link.run("steel_platform_create", origin=[0, 0], height=40)
    assert bim_link.why(str(refused.value)).endswith("300 mm to 30000 mm")
    # What is not a size of steel is said as the engine says it.
    other = "ports must be between 1 and 8"
    assert bim_link.why(other) == f"BIM engine: {other}"

    def notes(key, points, **more) -> list:
        what = bim_place.PLACES[key]
        step = bim_place.place(what, points, 0.0, {
            **{o.key: o.default for o in what.options}, **more})
        f.run(step)
        return step.notes
    assert not notes("ladder", [(40, 0)], height=6.0)
    assert "10 m" in notes("ladder", [(42, 0)], height=12.0)[0]
    assert "0.60" in notes("ladder", [(44, 0)], width=.80)[0]
    # The storeys are 4 m: with a landing, no flight is of more than 3.
    assert not notes("steel_stair", [(50, 0), (50, 1)])
    assert "4 m" in notes("steel_stair", [(55, 0), (55, 1)],
                          shape="straight")[0]
    steel = {p["category"] for p in f.link.query("steel_list")["pieces"]}
    assert "stair" in steel, "of steel in a project that had no metal"


@real
def test_all_of_a_level_and_what_is_told() -> None:
    f = _Frame()
    level = f.link.levels()[0]["id"]
    made = f.run(steel_code.Connect("end_rigid", (), level=level))
    assert len(made) == 2, "both ends of the beam between the columns"
    step = steel_code.Connect("base_fixed", [f.ids["v1"]])
    assert not f.history.execute(step)
    assert "steel columns" in f.history.last_rejected
    # Another in its place, in one step.
    made, _ = f.connect("shear_tab", "v1", again=True)
    assert len(made) == 2
    kinds = {j["kind"] for j in f.link.query("steel_list")["joints"]}
    assert kinds == {"fin_plate"}
    f.run(steel_code.change([bim_link.number(made[0])], {"rows": 4}))
    assert f.joint(made[0])["derived"]["bolt_count"] == 4


@real
@pytest.mark.parametrize("key,points,count", [
    ("platform", ((0, 0), (6, 3)), 6 + 7 + 4 + 2),
    ("pipe_rack", ((0, 0), (12, 0)), 6 + 6 + 8),
    ("ladder", ((0, 0),), 1), ("guardrail", ((0, 0), (4, 0)), 1),
    ("steel_stair", ((0, 0), (0, 1)), 1)])
def test_steel_is_placed_with_the_sizes_of_the_code(key, points, count
                                                    ) -> None:
    f = _Frame()
    what = bim_place.PLACES[key]
    values = {o.key: o.default for o in what.options}
    made = f.run(bim_place.place(what, [(x + 40, y) for x, y in points], 0.0,
                                 values))
    assert len(made) == count, made
    if key == "guardrail":
        tubes = f.link.query("type_get", type=f.link.row(made[0])["type"])[
            "params"]
        assert (tubes["height"], tubes["tubes"]["mid_rail"],
                tubes["tubes"]["toe_board"]) == (1.10, .70, .20)
    if key == "steel_stair":
        n = bim_link.number(made[0])
        report = f.link.query("stair_check", id=n)
        assert not report["issues"], report
        assert report["riser"] <= .25 and report["tread"] >= .15
        rails = [r for r in f.link.project["elements"].values()
                 if r["category"] == "railing"]
        assert len(rails) == 2


@real
def test_a_grating_weighs_what_it_is_said_to() -> None:
    f = _Frame()
    values = {o.key: o.default for o in bim_place.PLACES["platform"].options}
    values.update(deck="grating", deck_weight=25, rails=False)
    f.run(bim_place.place(bim_place.PLACES["platform"], [(40, 0), (43, 6)],
                          0.0, values))
    got = f.link.query("steel_list")
    deck = next(p for p in got["pieces"] if p["category"] == "floor")
    assert abs(deck["mass"] - 25 * got["floors"]) < .1
    assert not [p for p in got["pieces"] if p["category"] == "railing"]

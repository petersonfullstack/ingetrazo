# SPDX-License-Identifier: GPL-3.0-or-later
"""The structure read out of the drawing for the analysis (core/calc_read.py,
calc_model.py, calc_carry.py), first sizes and tied storeys put in the model,
and their windows. Loads are counted by hand, and what goes on the structure
comes out at its supports."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QComboBox, QTableWidget

from core import (bim_link, calc_criteria, calc_engine, calc_loads,
                  calc_model, form_code, levels, presize, storeys)
from core.calc_read import arc
from core.history import History, SetPluginDataCommand
from core.scene import Scene
from tests.test_bim_phases import _named, _press, _Window
from tests.test_steel_code import real
from views import load_dialogs

os.environ.setdefault(calc_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
solved = pytest.mark.skipif(calc_engine.find_calc() is None,
                            reason="the analysis is not installed")
pytestmark = real
ROOM = ((0, 0), (4, 0), (4, 6), (0, 6))


class House:
    """A document with levels every 3 m, ``n0`` at the ground, its criteria
    confirmed and its storeys used as homes."""

    def __init__(self, make, heights=(0, 3, 6)) -> None:
        self.scene = Scene()
        self.history = History(self.scene)
        self.run(SetPluginDataCommand(levels.KEY, levels.payload(
            [{"id": f"n{k}", "name": f"N{k}", "z": float(z)}
             for k, z in enumerate(heights)])))
        self.run(calc_criteria.keep(self.scene, calc_criteria.Criteria()))
        self.run(calc_loads.keep_walls(self.scene, block="clay"))
        for k in range(1, len(heights)):
            self.run(calc_loads.keep(self.scene, "storeys", f"n{k}",
                                     use="home.living", finish="none"))
        self.ids = self.run(bim_link.BimCommand(lambda link, _s: make(
            link, [lv["id"] for lv in link.levels()])))
        self.link = self.scene.bim

    def run(self, step):
        assert self.history.execute(step), (self.history.last_rejected,
                                            self.history.last_error)
        return getattr(step, "result", None)

    def now(self):
        return calc_model.now(self.scene)

    def codes(self) -> set:
        return {p.code for p in self.now().problems} - {"no-foundation"}


def room(link, level, ring=ROOM, slab=None, k=1, beams=True, **more) -> dict:
    out = {}
    for j, p in enumerate(ring):
        out[f"c{j}"] = link.run("column_create", position=p,
                                level=level[k - 1], height=3)["id"]
        if beams:
            out[f"v{j}"] = link.run(
                "beam_create", start=p, end=ring[(j + 1) % len(ring)],
                level=level[k], top_offset=0)["id"]
    if slab is not False:
        out["s"] = link.run("floor_create", boundary=slab or ring,
                            level=level[k], structural=True, **more)["id"]
    return out


def solid(link, thickness: float) -> dict:
    return {"type": form_code.slab_type(link, "solid",
                                        {"thickness": thickness})}


def tried(s) -> dict:
    """Each load on the structure, and that it comes out below."""
    calc = calc_engine.Calc()
    got = calc_model.tried(s, calc)
    calc.close()
    assert not got["wrong"], got
    for put, back in got["cases"].values():
        assert back == pytest.approx(put, rel=1e-6, abs=1e-6)
    whole = sum(v[0] for v in got["cases"].values())
    assert whole == pytest.approx(sum(sum(
        r[k] for k in calc_model.TABLE) for r in s.table), rel=1e-6)
    return {k: v[0] for k, v in got["cases"].items()}


# ---- what is read ----------------------------------------------------------------------

@solved
def test_a_room_counted_by_hand():
    h = House(lambda link, level: room(link, level, **solid(link, .10)))
    s = h.now()
    assert h.codes() == set()
    (panel,) = s.panels
    assert panel.area.area == pytest.approx(24)
    # Columns of 20 x 20 of 3 m; beams of 15 x 40 without the half of their
    # width that the slab of 10 cm takes; the slab to their axes.
    columns = 4 * .04 * 3 * 25
    beams = 20 * (.15 * .40 - .075 * .10) * 25
    assert tried(s) == {
        "own": pytest.approx(columns + beams + 24 * 2.5),
        "use|home|p1|1|": pytest.approx(24 * 1.5)}


def test_three_beams_in_line_and_four_panels():
    """A storey counted by hand: V101 to V103 lying, V104 to V107 standing."""
    def make(link, level):
        for x in (0, 4, 8, 12):
            for y in (0, 5):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3)
        for a, b in ((0, 4), (8, 4), (8, 12)):    # one drawn backwards
            link.run("beam_create", start=(a, 5), end=(b, 5), level=level[1],
                     top_offset=0)
        link.run("beam_create", start=(0, 0), end=(12, 0), level=level[1],
                 top_offset=0)
        for x in (0, 4, 8, 12):
            link.run("beam_create", start=(x, 0), end=(x, 5), level=level[1],
                     top_offset=0)
        link.run("beam_create", start=(8, 2), end=(12, 2), level=level[1],
                 top_offset=0)
        return link.run("floor_create", boundary=(
            (-.075, -.075), (12.075, -.075), (12.075, 5.075), (-.075, 5.075)),
            level=level[1], structural=True)["id"]
    h = House(make)
    s = h.now()
    assert h.codes() == set()
    assert [(line.name, len(line.pieces), len(line.bars)) for line
            in s.lines] == [("V101", 3, 3), ("V102", 1, 1), ("V103", 1, 3),
                            ("V104", 1, 1), ("V105", 1, 1), ("V106", 1, 2),
                            ("V107", 1, 2)]
    assert presize.held_at(s, s.lines[0]) == pytest.approx([0, 4, 8, 12])
    assert [p.name for p in s.panels] == ["L101", "L102", "L103", "L104"]
    assert sorted(round(p.area.area, 2) for p in s.panels) == [8, 12, 20, 20]
    assert [st.name for st in s.stacks] == [f"P{k}" for k in range(1, 9)]
    # A mark written by hand is the name.
    mark = s.lines[1].pieces[0]
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "element_set", id=mark, mark="V9")))
    assert "V9" in {line.name for line in h.now().lines}


@solved
def test_joists_carry_to_the_beams_across_them_alone():
    """A panel of 4 x 6 m with 6 kN/m² gives 12 kN/m to the two beams its
    joists rest on, and nothing to the others."""
    def make(link, level):
        return room(link, level, type=form_code.slab_type(
            link, "clay", form_code.sizes_of("clay")), span=0)
    h = House(make)
    h.run(calc_loads.put_item(h.scene, {
        "kind": "area", "name": "Q", "level": "n1", "value": 6.0,
        "nature": "dead", "points": [list(p) for p in ROOM]}))
    s = h.now()
    (panel,) = s.panels
    assert panel.angle == 0 and len(panel.ribs) == 15
    calc = calc_engine.Calc()
    calc.analyse(s.model)
    rows = calc.bars("cases", "dead", count=40)
    calc.close()
    for bar in s.bars.values():
        if bar.kind == "beam":
            shear = abs(rows[bar.id]["dead"][:, 3]).max()
            if abs(bar.a[0] - bar.b[0]) < .1:          # 6 m, across them
                assert shear == pytest.approx(12 * 6 / 2, rel=1e-3)
            else:
                assert shear < 1.0
    tried(s)


@solved
def test_beams_flush_with_the_face_of_the_columns():
    def make(link, level):
        kind = link.run("type_duplicate", type=min(
            t["id"] for t in link.types("column")), name="20x40")["id"]
        link.run("type_set", type=kind, params={"section": {"Rectangular": {
            "width": .2, "depth": .4}}})
        for p in ((.1, .2), (4.9, .2), (4.9, 5.8), (.1, 5.8)):
            link.run("column_create", position=p, level=level[0], height=3,
                     type=kind)
        for a, b in (((0, .075), (5, .075)), ((4.925, 0), (4.925, 6)),
                     ((5, 5.925), (0, 5.925)), ((.075, 6), (.075, 0))):
            link.run("beam_create", start=a, end=b, level=level[1],
                     top_offset=0)
        link.run("floor_create", boundary=((0, 0), (5, 0), (5, 6), (0, 6)),
                 level=level[1], structural=True)
    h = House(make)
    s = h.now()
    assert h.codes() == set() and len(s.panels) == 1
    stubs = [m for m in s.model["members"] if m["kind"] == "stub"]
    assert len(stubs) == 8, "two beams beside the axis of each column"
    tried(s)


@solved
def test_a_balcony_and_a_hole():
    def make(link, level):
        out = room(link, level, slab=((-.075, -1.5), (4.075, -1.5),
                                      (4.075, 6.075), (-.075, 6.075)),
                   openings=[((1, 1), (2.5, 1), (2.5, 3), (1, 3)),
                             ((3, 5), (3.2, 5), (3.2, 5.2), (3, 5.2))],
                   **solid(link, .12))
        return out
    h = House(make)
    s = h.now()
    # The shaft of 1.5 x 2 m is a hole; the pipe of 20 cm is not.
    inner, outer = sorted(s.panels, key=lambda p: -p.area.area)
    assert inner.area.area == pytest.approx(21)
    assert outer.area.area == pytest.approx(4.15 * 1.5, rel=.01)
    # All of it a balcony: 2 kN/m on its three free edges, and 0.5 of rail.
    h.run(calc_loads.keep(h.scene, "slabs", h.ids["s"], use="balcony.home",
                          rail=.5))
    s = h.now()
    use = 2.5 * (inner.area.area + outer.area.area)
    row = s.table[0]
    rim = row["walls"] / .5
    # Its rim: the free edges of the balcony, and round the beams.
    assert rim == pytest.approx(4.15 + 2 * 1.5 + 2 * 6 + 4, abs=.35)
    assert row["use"] == pytest.approx(use + 2 * rim)
    tried(s)


@solved
def test_a_ramp_a_curved_beam_steel_and_ribs_both_ways():
    def ramp(link, level):
        out = room(link, level)
        r = link.run("floor_create", boundary=((4, 0), (8, 0), (8, 6),
                                               (4, 6)), level=level[1],
                     structural=True, **solid(link, .12))["id"]
        link.run("element_set", id=r, params={"slope": [.25, 0.0]})
        for p in ((8, 0), (8, 6)):
            link.run("column_create", position=p, level=level[0], height=4)
        for y in (0, 6):
            link.run("beam_create", start=(4, y), end=(8, y), level=level[1],
                     top_offset=0, end_offset=1.0)
        link.run("beam_create", start=(8, 0), end=(8, 6), level=level[1],
                 top_offset=1.0)
        return {**out, "ramp": r}

    def curved(link, level):
        out = room(link, level, slab=[*ROOM[:2], *arc(ROOM[2], ROOM[3], .3)],
                   beams=False)
        for j in range(4):
            link.run("beam_create", start=ROOM[j], end=ROOM[(j + 1) % 4],
                     level=level[1], top_offset=0,
                     **({"bulge": .3} if j == 2 else {}))
        return out

    def steel(link, level):
        of = {c: next(t["id"] for t in link.types(c) if t["sort"] == "Steel")
              for c in ("column", "beam")}
        for j, p in enumerate(ROOM):
            link.run("column_create", position=p, level=level[0], height=3,
                     type=of["column"])
            link.run("beam_create", start=p, end=ROOM[(j + 1) % 4],
                     level=level[1], top_offset=0, type=of["beam"])
        return link.run("floor_create", boundary=ROOM, level=level[1],
                        structural=True, type=form_code.slab_type(
                            link, "deck", form_code.sizes_of("deck")))["id"]

    def waffle(link, level):
        return room(link, level, type=form_code.slab_type(
            link, "waffle", form_code.sizes_of("waffle")))
    for make, codes in ((ramp, set()), (curved, set()), (steel, set()),
                        (waffle, set())):
        h = House(make)
        assert h.codes() == codes, make.__name__
        tried(h.now())
        if make is steel:
            weigh = next(b.section for b in h.now().bars.values()
                         if b.kind == "beam")
            assert weigh.steel and weigh.weight == pytest.approx(.407, rel=.01)
        if make is ramp:
            # The use is on its plan, the concrete along its slope.
            row = next(r for r in h.now().table if "·" in r["name"])
            assert row["use"] == pytest.approx(24 * 1.5)


# ---- what it carries ----------------------------------------------------------------------

@solved
def test_walls_rooms_and_roofs():
    def make(link, level):
        out = room(link, level, **solid(link, .10))
        kind = min(t["id"] for t in link.types("wall")
                   if t["name"].startswith("Masonry"))
        out["w"] = [link.run("wall_create", start=a, end=b, level=level[1],
                             height=2.8, type=kind)["id"] for a, b in (
            ((0, 0), (4, 0)), ((4, 0), (4, 6)), ((4, 6), (0, 6)),
            ((0, 6), (0, 0)), ((0, 2), (4, 2)))]
        out["kind"] = kind
        out["small"] = link.run("room_create", point=(2, 1), level=level[1],
                                name="Laundry")["id"]
        out["large"] = link.run("room_create", point=(2, 4), level=level[1],
                                name="Bedroom")["id"]
        return out
    h = House(make)
    # Bastos, Lajes, 3.17.3: 13 kN/m³ x 0,13 m on 2,80 m: 4,73 kN/m.
    h.run(calc_loads.keep_walls(h.scene, types={str(h.ids["kind"]):
                                                13 * .13}, open=False))
    h.run(calc_loads.keep(h.scene, "rooms", h.ids["small"],
                          use="home.laundry"))
    s = h.now()
    assert h.codes() == set()
    row = s.table[0]
    assert row["walls"] == pytest.approx(13 * .13 * 2.8 * 24, rel=.002)
    got = tried(s)
    # The room to its walls has 2.0; the strip under the wall between, too.
    small = 3.85 * 1.85
    assert got["use|home|p1|1|"] == pytest.approx(
        24 * 1.5 + .5 * small, abs=.6)
    # On the beams all but the wall across, which is on the slab.
    dead = next(c for c in s.model["cases"] if c["id"] == "dead")["loads"]
    strips = [ld for ld in dead if ld["type"] == "strip"]
    assert sum(abs(ld["to"][0] - ld["from"][0]) for ld in strips) == \
        pytest.approx(4, abs=.01)
    # With their doors taken out they weigh less.
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "door_create", wall=h.ids["w"][4], offset=2.0)))
    h.run(calc_loads.keep_walls(h.scene, types={}, open=True))
    lighter = calc_model.calc_read.read(
        h.link, calc_criteria.of(h.scene), calc_loads.uses(h.scene)["walls"])
    door = next(w for w in lighter.walls if w.id == h.ids["w"][4])
    # 11 cm of block, 0,9, and 4 of mortar: 1,66; between the other walls,
    # less a door of 0,80 x 2,10.
    assert door.load * 4 == pytest.approx(
        1.66 * (3.85 * 2.8 - 1.68) + .2 * 1.68, rel=.01)


@solved
def test_a_roof_goes_to_the_beams_across_it():
    def make(link, level):
        out = room(link, level, slab=False)
        out["roof"] = link.run("roof_create", boundary=ROOM, level=level[1],
                               offset=0, overhang=0)["id"]
        return out
    h = House(make)
    assert h.codes() == {"roof-weight"}
    h.run(calc_loads.keep(h.scene, "roofs", h.ids["roof"], finish="clay"))
    assert h.codes() == set()
    got = tried(h.now())
    # Flat: 0,50 kN/m² of use.
    assert (got["dead"], got["use|store|roof"]) == (
        pytest.approx(24 * .7), pytest.approx(24 * .5))


@solved
def test_loads_by_hand_find_what_is_under_them():
    def make(link, level):
        return room(link, level, **solid(link, .10))
    h = House(make)
    put = [{"kind": "point", "points": [[2, 0]], "value": 10},
           {"kind": "point", "points": [[1, 1]], "value": 7},
           {"kind": "line", "points": [[1, 1], [1, 5]], "value": 2, "end": 4},
           {"kind": "tank", "points": [[2, 2], [3, 2], [3, 3], [2, 3]],
            "value": 1.5, "weight": .5, "nature": "use", "sort": "store"}]
    for k, item in enumerate(put):
        h.run(calc_loads.put_item(h.scene, {
            "nature": "dead", "name": f"q{k}", "level": "n1", **item}))
    assert h.codes() == set()
    got = tried(h.now())
    assert got["dead"] == pytest.approx(10 + 7 + 12 + .5)
    assert got["use|store|p1|1|"] == pytest.approx(15)
    h.run(calc_loads.put_item(h.scene, {
        "kind": "point", "nature": "dead", "name": "off", "level": "n1",
        "points": [[9, 9]], "value": 1}))
    assert h.codes() == {"load-off"}


def test_much_load_of_use_goes_from_one_panel_to_the_next():
    def make(link, level):
        room(link, level)
        return room(link, level, ((4, 0), (8, 0), (8, 6), (4, 6)))["s"]
    h = House(make)
    assert [c.side for c in h.now().cases if c.nature == "use"] == [""]
    h.run(calc_loads.keep(h.scene, "storeys", "n1", use="market.sales"))
    assert {c.side for c in h.now().cases if c.nature == "use"} == {"a", "b"}


def test_many_floors_carry_less_on_the_columns():
    def make(link, level):
        for k in range(1, 6):
            room(link, level, k=k)
    h = House(make, tuple(3 * k for k in range(6)))
    h.run(calc_loads.keep(h.scene, "storeys", "n5", use="roof.upkeep"))
    assert {c.less for c in h.now().cases} == {1.0}
    h.run(calc_loads.keep_less(h.scene, True))
    use = {c.id.split("|")[2]: c.less for c in h.now().cases
           if c.nature == "use"}
    assert use == {"p5": 1.0, "p4": 1.0, "p3": 1.0, "p2": 1.0, "p1": .8}


# ---- what is wrong --------------------------------------------------------------------------

def test_each_slip_is_told_with_its_piece():
    def make(link, level):
        out = room(link, level)
        beam = {"level": level[1], "top_offset": 0}
        out["short"] = link.run("beam_create", start=(1, 0), end=(1, 5.7),
                                **beam)["id"]
        out["again"] = link.run("beam_create", start=(0, 0), end=(3.9, 0),
                                **beam)["id"]
        out["alone"] = link.run("beam_create", start=(12, 0), end=(15, 0),
                                **beam)["id"]
        out["high"] = link.run("column_create", position=(9, 9),
                               level=level[1], height=3)["id"]
        out["loose"] = link.run("floor_create", boundary=(
            (6, 0), (8, 0), (8, 2), (6, 2)), level=level[1],
            structural=True)["id"]
        out["twice"] = link.run("floor_create", boundary=(
            (0, 0), (2, 0), (2, 3), (0, 3)), level=level[1],
            structural=True)["id"]
        out["wall"] = link.run("wall_create", start=(4, 3), end=(7, 3),
                               level=level[1], height=2.5)["id"]
        out["concrete"] = link.run(
            "wall_create", start=(0, 8), end=(4, 8), level=level[0],
            height=2.5, type=next(t["id"] for t in link.types("wall")
                                  if t["name"].startswith("Concrete")))["id"]
        return out
    h = House(make)
    s = h.now()
    assert not s.ready
    found = {p.code: p for p in s.problems}
    for code, piece in (("short-of", "short"), ("twice", "again"),
                        ("floating", "high"), ("slab-loose", "loose"),
                        ("slabs-twice", "twice"), ("wall-loose", "wall"),
                        ("left", "concrete")):
        assert h.ids[piece] in found[code].pieces, code
    assert any(p.code == "loose" and h.ids["alone"] in p.pieces
               for p in s.problems)
    assert "22 cm" in found["short-of"].text
    assert "\0" not in "".join(p.text for p in s.problems)


def test_joists_that_reach_no_beam():
    def make(link, level):
        out = room(link, level, beams=False, type=form_code.slab_type(
            link, "clay", form_code.sizes_of("clay")), span=0)
        for a, b in ((ROOM[0], ROOM[1]), (ROOM[3], ROOM[2])):
            link.run("beam_create", start=a, end=b, level=level[1],
                     top_offset=0)
        return out
    h = House(make)
    assert h.codes() == {"joists-loose"}
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "element_set", id=h.ids["s"], params={"span_deg": 90.0})))
    assert h.codes() == set()


def test_a_column_born_on_a_beam_and_the_ground():
    def make(link, level):
        out = room(link, level)
        out["born"] = link.run("column_create", position=(2, 0),
                               level=level[1], height=3)["id"]
        out["floor"] = link.run("floor_create", boundary=ROOM, level=level[0],
                                structural=True)["id"]
        return out
    h = House(make)
    s = h.now()
    assert s.ready and h.codes() == {"born"}
    assert s.on_ground == (h.ids["floor"],)
    assert len(s.model["supports"]) == 4
    h.run(calc_model.keep_held(h.scene, "slabs", h.ids["floor"],
                               ground=False))
    assert h.now().on_ground == ()


def test_how_ends_are_held():
    h = House(lambda link, level: room(link, level))
    beam, column = h.ids["v0"], h.ids["c0"]
    h.run(calc_model.keep_held(h.scene, "beams", beam, **{"0": "hinged"}))
    h.run(calc_model.keep_held(h.scene, "columns", column, base="pinned"))
    model = h.now().model
    member = next(m for m in model["members"]
                  if m["id"].startswith(f"b{beam}."))
    assert member["release"][0][4] == 0 and member["release"][1][4] is None
    assert sum(not r["fix"][3] for r in model["supports"]) == 1
    h.history.undo()
    h.history.undo()
    assert "release" not in next(m for m in h.now().model["members"]
                                 if m["id"].startswith(f"b{beam}."))


# ---- in the model ------------------------------------------------------------------------------

def test_a_slab_for_each_panel_keeps_what_was_said_of_it():
    def make(link, level):
        out = room(link, level, ((0, 0), (8, 0), (8, 6), (0, 6)))
        link.run("beam_create", start=(4, 0), end=(4, 6), level=level[1],
                 top_offset=0)
        return out
    h = House(make)
    h.run(calc_loads.keep(h.scene, "slabs", h.ids["s"], use="home.laundry"))
    assert len(h.now().panels) == 2
    h.run(calc_model.split_slabs(h.now(), h.scene))
    s = h.now()
    pieces = {p.piece for p in s.panels}
    assert len(pieces) == 2 and h.ids["s"] not in pieces
    assert set(calc_loads.uses(h.scene)["slabs"]) == {str(n) for n in pieces}
    assert calc_model.split_slabs(s, h.scene) is None
    assert sum(p.area.area for p in s.panels) == pytest.approx(48)
    h.history.undo()
    assert set(calc_loads.uses(h.scene)["slabs"]) == {str(h.ids["s"])}


def test_first_sizes_are_put_in_the_model():
    h = House(lambda link, level: room(link, level))
    h.run(calc_criteria.keep_values(h.scene, "soil", pressure=150.0))
    s, criteria = h.now(), calc_criteria.of(h.scene)
    sizes = [*presize.slabs(s, h.scene, criteria), *presize.beams(s),
             *presize.columns(s, criteria), *presize.footings(s, h.scene)]
    assert [z.kind for z in sizes] == ["slab"] + ["beam"] * 4 + [
        "column"] * 4 + ["footing"] * 4
    # 24 m² at 10 kN/m², a quarter to each column.
    assert presize.influence(s)[h.ids["c0"]] == (pytest.approx(60), False)
    h.run(presize.apply(sizes))
    s = h.now()
    again = [*presize.slabs(s, h.scene, criteria), *presize.beams(s),
             *presize.columns(s, criteria)]
    assert not [z.name for z in again if z.changes]
    assert "no-foundation" not in {p.code for p in s.problems}
    feet = [st.pieces[0] for st in s.stacks]
    assert len(h.run(presize.tie_columns(s, feet))) == 4
    assert len(h.run(presize.tie_columns(h.now(), feet))) == 0
    assert {line.name for line in h.now().lines} >= {"VB1", "V101"}


# ---- storeys -------------------------------------------------------------------------------------

def _count(h, level, *what) -> int:
    return len(storeys.on_level(h.link, level, what or tuple(storeys.KINDS)))


def test_a_storey_copied_to_another_of_another_height():
    def make(link, level):
        out = room(link, level, k=2)
        # A beam and a wall drawn from the floor below hang from the next.
        out["hung"] = link.run("beam_create", start=(1, 0), end=(1, 6),
                               level=level[1], top_offset=3)["id"]
        return out
    h = House(make, (0, 3, 6, 10, 13))
    h.run(calc_loads.keep(h.scene, "storeys", "n1", use="home.laundry"))
    h.run(storeys.copy_storey("n1", ["n2"], ("columns", "beams", "loads")))
    new = [h.link.query("element_get", id=n) for n in storeys.on_level(
        h.link, "n2", ("columns", "beams"))]
    tops = [g["params"]["top_offset"] for g in new
            if g["category"] == "beam"]
    assert sorted(tops)[-1] == 4.0, "of 4 m, the storey above it"
    assert all(g["params"]["top"]["Level"]["level"]
               == h.link.level_ids["n3"] for g in new
               if g["category"] == "column")
    assert calc_loads.uses(h.scene)["storeys"]["n2"]["use"] == "home.laundry"
    h.history.undo()
    assert calc_loads.uses(h.scene)["storeys"]["n2"]["use"] == "home.living"
    assert _count(h, "n2", "columns") == 0


def test_tied_storeys_change_together_in_one_step():
    def make(link, level):
        out = room(link, level, k=1)
        out["w"] = link.run("wall_create", start=(0, 0), end=(4, 0),
                            level=level[1], height=2.6)["id"]
        return out
    h = House(make, (0, 3, 6, 9))
    h.run(calc_loads.put_item(h.scene, {
        "kind": "point", "nature": "dead", "name": "q", "level": "n1",
        "points": [[1, 1]], "value": 3}))
    what = ("beams", "slabs", "walls", "loads")
    h.run(storeys.tie("n1", ["n2", "n3"], what))
    assert [_count(h, lv, *what) for lv in ("n1", "n2", "n3")] == [6, 6, 6]
    assert len(calc_loads.by_hand(h.scene)["items"]) == 3
    kept = {n: r[0] for n, r in storeys.ties(h.scene)[0]["made"][
        "n2"].items()}

    # One beam more, and a door in the wall.
    def change(link, _scene):
        link.run("beam_create", start=(2, 0), end=(2, 6),
                 level=link.level_ids["n1"], top_offset=0)
        link.run("door_create", wall=h.ids["w"], offset=2.0)
    steps = len(h.history.undo_stack)
    h.run(bim_link.BimCommand(change))
    assert len(h.history.undo_stack) == steps + 1
    assert [_count(h, lv, *what) for lv in ("n1", "n2", "n3")] == [7, 7, 7]

    def doors() -> int:
        return sum(r["category"] == "door" for r in h.link.project[
            "elements"].values())
    assert doors() == 3
    now = {n: r[0] for n, r in storeys.ties(h.scene)[0]["made"]["n2"].items()}
    beam = str(h.ids["v0"])
    assert now[beam] == kept[beam], "what did not change is the same piece"
    # What the slab is used for goes along too.
    h.run(calc_loads.keep(h.scene, "slabs", h.ids["s"], use="home.gym"))
    twin = str(now[str(h.ids["s"])])
    assert calc_loads.uses(h.scene)["slabs"][twin] == {"use": "home.gym"}
    h.history.undo()
    h.history.undo()
    assert doors() == 0 and _count(h, "n3", *what) == 6
    h.history.redo()
    assert doors() == 3 and _count(h, "n3", *what) == 7
    # Untied, each goes its own way.
    h.run(storeys.untie(h.scene, "n1"))
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "elements_delete", ids=[h.ids["w"]])))
    assert [_count(h, lv, "walls") for lv in ("n1", "n2")] == [0, 1]


def test_a_storey_is_tied_to_one_alone():
    h = House(lambda link, level: room(link, level), (0, 3, 6, 9))
    h.run(storeys.tie("n1", ["n2"], ("beams",)))
    assert not h.history.execute(storeys.tie("n3", ["n2"], ("beams",)))
    assert h.history.last_rejected


# ---- the windows ---------------------------------------------------------------------------------

@pytest.fixture
def window():
    def make(link, level):
        out = room(link, level, ((0, 0), (8, 0), (8, 6), (0, 6)))
        link.run("beam_create", start=(4, 0), end=(4, 6), level=level[1],
                 top_offset=0)
        out["w"] = link.run("wall_create", start=(0, 0), end=(8, 0),
                            level=level[1], height=2.6)["id"]
        return out
    h = House(make)
    h.window = _Window(h.scene, h.history)
    h.window.viewport.notify_scene_changed = lambda: None
    h.window._on_zoom_selection = lambda: None
    return h


def _settle() -> None:
    for _ in range(4):
        QApplication.processEvents()


def _take(combo: QComboBox, start: str) -> None:
    k = next(k for k in range(combo.count())
             if combo.itemText(k).startswith(start))
    combo.setCurrentIndex(k)
    combo.activated.emit(k)
    _settle()


def test_the_window_of_loads(window):
    h = window
    d = load_dialogs.LoadsDialog(h.window)
    d.show()
    page = d.tabs.widget(0)
    _take(_named(page, QComboBox, "Place")[0], "Schools")
    _take(_named(d.tabs.widget(0), QComboBox, "Use")[0], "Classroom")
    assert calc_loads.uses(h.scene)["storeys"]["n1"]["use"] == "school.class"
    # A load by hand, clicked in the plan.
    d._new.update(value=12.0, name="Safe")
    d.tabs.setCurrentIndex(3)
    d._place()
    _settle()
    at = d._plan.to(2.0, 3.0)
    d._plan.placed.emit(*d._plan.snapped(QPointF(at)))
    _settle()
    (item,) = calc_loads.by_hand(h.scene)["items"]
    assert item["points"] == [[2.0, 3.0]] and item["level"] == "n1"
    # A corner near the mouse is the point meant.
    at = d._plan.to(4.02, .03)
    assert d._plan.snapped(at) == (4.0, 0.0)
    _press(d, "Add a case")
    assert calc_loads.by_hand(h.scene)["cases"]
    sums = d.tabs.widget(5).findChildren(QTableWidget)[0]
    assert sums.rowCount() == 2
    d.close()


@solved
def test_the_window_that_checks_the_structure(window):
    h = window
    d = load_dialogs.StructureDialog(h.window)
    d.show()
    _settle()
    assert not h.scene.calc_failed
    d._try()
    _settle()
    assert d._tried[1]["wrong"] == ""
    d.tabs.setCurrentIndex(2)
    _press(d, "One slab for each panel")
    assert len({p.piece for p in h.now().panels}) == 2
    piece = d._plan.piece_at(d._plan.to(0.0, 3.0))
    assert piece == h.ids["v3"]
    d._plan.picked.emit(piece)
    _settle()
    assert d.picked == piece
    h.run(calc_loads.keep(h.scene, "storeys", "n1", use=None))
    d.refresh()
    assert h.scene.calc_failed == {p.piece for p in h.now().panels}
    d.close()
    assert not h.scene.calc_failed


def test_the_windows_of_first_sizes_and_storeys(window):
    h = window
    d = load_dialogs.PresizeDialog(h.window)
    d.show()
    _settle()
    chosen = [z for z in presize.beams(h.now()) if z.changes]
    assert chosen
    d._use(chosen)
    _settle()
    assert not [z for z in presize.beams(h.now()) if z.changes]
    d.close()
    d = load_dialogs.StoreysDialog(h.window, "n1")
    d.show()
    d._set(d._to, "n2", True)
    _settle()
    _press(d, "Tie")
    assert storeys.ties(h.scene)[0]["to"] == ["n2"]
    _press(d, "Untie")
    assert not storeys.ties(h.scene)
    d.close()


def test_the_windows_wait_for_the_criteria():
    scene = Scene()
    window = _Window(scene, History(scene))
    bim_link.of(scene).ready()
    for made in (load_dialogs.LoadsDialog, load_dialogs.StructureDialog,
                 load_dialogs.PresizeDialog):
        d = made(window)
        assert d.structure is None
        d.close()

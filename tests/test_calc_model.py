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
                  calc_model, calc_wind, form_code, levels, nbr6120, presize,
                  storeys)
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
        # Only weights, unless a test says otherwise.
        self.run(calc_wind.keep(self.scene, "wind", speed=0))
        self.run(calc_wind.keep(self.scene, "sway", tilt=False))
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
    # 11 cm of block and 2 of mortar on each face: 1,7; between the other
    # walls, less a door of 0,80 x 2,10.
    assert door.load * 4 == pytest.approx(
        1.7 * (3.85 * 2.8 - 1.68) + .2 * 1.68, rel=.01)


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


@solved
def test_a_load_along_the_free_edge_of_a_slab_is_on_it():
    """A parapet on the edge of a balcony, of which the last digit of a number
    leaves it out."""
    def make(link, level):
        out = room(link, level, **solid(link, .10))
        link.run("floor_create", boundary=((4, .49), (5.46, .49), (
            5.46, 3.16), (4, 3.16)), level=level[1], structural=True,
                 **solid(link, .10))
        return out
    h = House(make)
    for k, y in enumerate((.49, 3.16, .485)):
        h.run(calc_loads.put_item(h.scene, {
            "kind": "line", "nature": "dead", "name": f"q{k}", "level": "n1",
            "points": [[4, y], [5.46, y]], "value": 2}))
    assert "load-off" not in h.codes()
    assert tried(h.now())["dead"] == pytest.approx(3 * 2 * 1.46, rel=1e-3)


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
        return out
    h = House(make)
    s = h.now()
    assert not s.ready
    found = {p.code: p for p in s.problems}
    for code, piece in (("short-of", "short"), ("twice", "again"),
                        ("floating", "high"), ("slab-loose", "loose"),
                        ("slabs-twice", "twice"), ("wall-loose", "wall")):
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
                               **{"as": "slab"}))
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


# ---- what a review found ----------------------------------------------------------------

@solved
def test_a_slab_on_the_top_of_its_beams():
    """As steel has it: one storey, and the beams with all their weight."""
    def make(link, level):
        out = room(link, level, beams=False, **solid(link, .12))
        for j, p in enumerate(ROOM):
            link.run("beam_create", start=p, end=ROOM[(j + 1) % 4],
                     level=level[1], top_offset=-.12)
        return out
    h = House(make)
    s = h.now()
    assert len(s.storeys) == 1 and len(s.lines) == 4 and s.ready
    beam = next(b for b in s.bars.values() if b.kind == "beam")
    assert beam.weight == pytest.approx(.15 * .40 * 25)
    tried(s)


@solved
def test_slabs_side_by_side_with_no_beam_between():
    for rise, thick in ((0, .12), (0, .20), (.05, .12), (.10, .12)):
        def make(link, level):
            out = room(link, level, ((0, 0), (8, 0), (8, 6), (0, 6)),
                       slab=((-.075, -.075), (4, -.075), (4, 6.075),
                             (-.075, 6.075)), **solid(link, .12))
            link.run("floor_create", boundary=(
                (4, -.075), (8.075, -.075), (8.075, 6.075), (4, 6.075)),
                level=level[1], structural=True, offset=rise,
                **solid(link, thick))
            return out
        h = House(make)
        s = h.now()
        assert h.codes() == ({"steps"} if rise else set())
        assert sum(p.area.area for p in s.panels) == pytest.approx(48)
        tried(s)


@solved
def test_a_hole_in_a_slab_of_joists():
    """Each side of it carries to its middle, once; joists that end at it
    are told."""
    def make(link, level):
        return room(link, level, type=form_code.slab_type(
            link, "clay", form_code.sizes_of("clay")), span=0,
            openings=[((1, 2), (3, 2), (3, 4), (1, 4))])
    h = House(make)
    assert h.codes() == {"joists-one"}
    h.run(calc_model.keep_held(h.scene, "slabs", h.ids["s"],
                               cantilever=True))
    s = h.now()
    assert h.codes() == set()
    (panel,) = s.panels
    assert sum(band.area for _bar, band in panel.ribs) == pytest.approx(20)
    tried(s)


@solved
def test_a_wall_on_the_ground_and_one_in_the_air():
    def make(link, level):
        out = room(link, level)
        for j, p in enumerate(ROOM):          # beams along the ground
            link.run("beam_create", start=p, end=ROOM[(j + 1) % 4],
                     level=level[0], top_offset=0)
        link.run("floor_create", boundary=ROOM, level=level[0],
                 structural=True)
        out["in"] = link.run("wall_create", start=(0, 3), end=(4, 3),
                             level=level[0], height=2.5)["id"]
        return out
    h = House(make)
    assert h.codes() == set(), "the ground has the wall inside"
    air = h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "wall_create", start=(0, 1), end=(4, 1), level=link.level_ids["n0"],
        base_offset=1.5, height=1)["id"]))
    (told,) = [p for p in h.now().problems if p.code == "wall-loose"]
    assert told.pieces == (air,)


def test_a_slab_cut_by_panels_keeps_its_way_and_its_shafts():
    def make(link, level):
        out = room(link, level, ((0, 0), (8, 0), (8, 6), (0, 6)), span=30,
                   type=form_code.slab_type(link, "clay",
                                            form_code.sizes_of("clay")),
                   openings=[((1, 1), (1.4, 1), (1.4, 1.5), (1, 1.5))])
        link.run("beam_create", start=(4, 0), end=(4, 6), level=level[1],
                 top_offset=0)
        return out
    h = House(make)
    h.run(calc_model.split_slabs(h.now(), h.scene))
    pieces = {p.piece for p in h.now().panels}
    got = [h.link.query("element_get", id=n)["params"] for n in pieces]
    assert [g["span_deg"] for g in got] == [30, 30]
    assert sum(len(g.get("openings", ())) for g in got) == 1


def test_a_load_goes_to_the_storey_it_was_put_on():
    """Two storeys of one level, and one that slopes."""
    def make(link, level):
        out = room(link, level)
        for j, p in enumerate(ROOM):
            link.run("beam_create", start=p, end=ROOM[(j + 1) % 4],
                     level=level[1], top_offset=1.3)
        link.run("floor_create", boundary=ROOM, level=level[1], offset=1.3,
                 structural=True)
        for p in ROOM:
            link.run("column_create", position=p, level=level[1],
                     height=1.3, top_offset=-1.7)
        return out
    h = House(make)
    low, high = [st for st in h.now().storeys if st.slabs]
    assert low.level == high.level == "n1"
    h.run(calc_loads.put_item(h.scene, {
        "kind": "point", "nature": "dead", "name": "q", "level": "n1",
        "up": high.z - 3, "points": [[2, 3]], "value": 12}))
    hand = {r["storey"]: r["hand"] for r in h.now().table}
    assert (hand[low.key], hand[high.key]) == (0, 12)
    # The level goes up with its two storeys: the load stays on its own.
    h.run(SetPluginDataCommand(levels.KEY, levels.payload([
        {**lv, "z": lv["z"] + (1.3 if lv["id"] == "n1" else 0)}
        for lv in levels.items_of(h.scene)])))
    assert [r["hand"] for r in h.now().table if r["area"]] == [12, 0]


def test_no_slab_is_left_out_in_silence():
    def make(link, level):
        out = room(link, level, ((0, 0), (10, 0), (10, 10), (0, 10)),
                   slab=((0, 0), (1.4, 0), (1.4, 1.4), (0, 1.4)))
        out["thin"] = link.run("floor_create", boundary=(
            (5, .1), (6, .1), (6, .15), (5, .15)), level=level[1],
            structural=True)["id"]
        return out
    h = House(make)
    s = h.now()
    assert [round(p.area.area, 1) for p in s.panels] == [2.0]
    (told,) = [p for p in s.problems if p.code == "slab-lost"]
    assert told.pieces == (h.ids["thin"],)


@solved
def test_a_truss_and_the_rafters_of_a_shed():
    """The bars of a frame are no storeys: they meet in space."""
    def make(link, level):
        of = {c: next(t["id"] for t in link.types(c) if t["sort"] == "Steel")
              for c in ("column", "beam")}

        def bar(a, za, b, zb):
            return link.run("beam_create", start=a, end=b, level=level[0],
                            top_offset=za, type=of["beam"],
                            **({} if za == zb else {"end_offset": zb}))["id"]
        out = {"bars": []}
        for y in (0, 5):
            for x in (0, 8):
                link.run("column_create", position=(x, y), level=level[0],
                         height=4, top_level=level[2], top_offset=-2,
                         type=of["column"])
            bar((0, y), 4, (8, y), 4)
            out["bars"] += [bar((0, y), 4, (4, y), 6),
                            bar((4, y), 6, (8, y), 4),
                            bar((2, y), 4, (4, y), 6),
                            bar((6, y), 4, (4, y), 6)]
        for x, z in ((2, 5.2), (4, 6.2), (6, 5.2)):   # purlins over them
            bar((x, 0), z, (x, 5), z)
        return out
    h = House(make)
    s = h.now()
    assert h.codes() == set()
    names = {line.name for line in s.lines if line.storey == "bars"}
    # Eight that slope and three purlins; the chords are on the columns.
    assert names == {f"T{k}" for k in range(1, 12)}
    assert [(st.z, len(st.beams)) for st in s.storeys if not st.alone] == [
        (4.0, 2)]
    tried(s)


@solved
def test_a_ramp_that_rests_on_the_beams_at_its_ends_alone():
    def make(link, level):
        out = room(link, level, **solid(link, .12))
        for p in ((10, 0), (10, 6)):
            link.run("column_create", position=p, level=level[0], height=4.5,
                     top_level=level[2], top_offset=-1.5)
        link.run("beam_create", start=(10, 0), end=(10, 6), level=level[1],
                 top_offset=1.5)
        r = link.run("floor_create", boundary=((4, 0), (10, 0), (10, 6),
                                               (4, 6)), level=level[1],
                     structural=True, **solid(link, .15))["id"]
        link.run("element_set", id=r, params={"slope": [.25, 0.0]})
        return out
    h = House(make)
    assert h.codes() == set()
    tried(h.now())


def test_a_roof_far_past_its_beams_and_one_too_steep():
    def make(link, level):
        out = room(link, level, slab=False)
        out["roof"] = link.run("roof_create", boundary=(
            (-6, 0), (10, 0), (10, 6), (-6, 6)), level=level[1], offset=0,
            overhang=0)["id"]
        return out
    h = House(make)
    h.run(calc_loads.keep(h.scene, "roofs", h.ids["roof"], finish="clay",
                          way=0.0))
    assert h.codes() == {"roof-far"}
    h.run(calc_loads.keep(h.scene, "roofs", h.ids["roof"], way=90.0))
    assert h.codes() == {"roof-far"}
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "element_set", id=h.ids["roof"], params={"shape": {"Shed": {
            "slope": .8, "direction_deg": 0}}})))
    assert "roof-steep" in h.codes()


def test_what_only_weighs_and_what_is_not_counted():
    def make(link, level):
        out = room(link, level, **solid(link, .12))
        like = link.query("type_get", type=min(
            t["id"] for t in link.types("floor")))["params"]["layers"]
        screed = link.run("type_duplicate", type=min(
            t["id"] for t in link.types("floor")), name="Screed")["id"]
        link.run("type_set", type=screed, params={"layers": [{
            **like[0], "function": "Structure", "material": "Screed",
            "thickness": .06}]})
        out["screed"] = link.run("floor_create", boundary=ROOM,
                                 level=level[1], offset=.06,
                                 type=screed)["id"]
        out["top"] = link.run("floor_create", boundary=ROOM, level=level[1],
                              offset=.20, **solid(link, .08))["id"]
        return out
    h = House(make)
    h.run(calc_model.keep_held(h.scene, "slabs", h.ids["top"],
                               **{"as": "weight"}))
    s = h.now()
    assert h.codes() == set() and len(s.panels) == 1
    # 6 cm of screed of 1.800 kg/m³, and 8 cm of concrete.
    assert s.table[0]["finish"] == pytest.approx(
        24 * (1800 * 9.81e-3 * .06 + 2.0))


def test_beams_over_one_another_and_columns_that_a_car_may_hit():
    def make(link, level):
        out = room(link, level)
        for a, b in ((0, 5), (3.5, 8)):
            link.run("beam_create", start=(a, 3), end=(b, 3), level=level[1],
                     top_offset=0)
        for p in ROOM:
            link.run("column_create", position=p, level=level[1], height=3)
        return out
    h = House(make)
    assert "twice" in h.codes()
    h.run(calc_loads.keep(h.scene, "storeys", "n1", use="garage.i"))
    s = h.now()
    assert "hits" in h.codes()
    assert {(a, b, z) for _n, a, b, z in s.hits} == {(100.0, 50.0, .5)}
    assert len(s.hits) == 4


def test_partly_held_ends_and_edges_that_rest():
    h = House(lambda link, level: room(link, level, **solid(link, .10)))
    h.run(calc_model.keep_held(h.scene, "beams", h.ids["v0"],
                               **{"1": "half"}))
    h.run(calc_model.keep_held(h.scene, "slabs", h.ids["s"],
                               edges="hinged"))
    s = h.now()
    bar = next(b for b in s.bars.values() if b.piece == h.ids["v0"])
    member = next(m for m in s.model["members"] if m["id"] == bar.id)
    assert member["release"][1][4] == pytest.approx(
        3 * bar.section.e * bar.section.i / 4)
    assert s.model["slabs"][0]["hinged"] == [0, 1, 2, 3]


@solved
def test_half_held_has_half_the_moment():
    calc = calc_engine.Calc()

    def moment(release) -> float:
        got = calc.analyse({
            "nodes": [{"id": "1", "at": [0, 0, 0]},
                      {"id": "2", "at": [6, 0, 0]}],
            "supports": [{"node": n, "fix": [True] * 6} for n in "12"],
            "members": [{"id": "b", "kind": "beam", "i": "1", "j": "2",
                         "e": 25e6, "g": 1e7, "a": .1, "iy": 2e-3,
                         "iz": 3e-4, "it": 1e-3, "release": [
                             [None] * 4 + [release, None],
                             [None] * 4 + [0.0, None]]}],
            "cases": [{"id": "q", "loads": [{
                "type": "line", "member": "b", "dir": [0, 0, -1],
                "q": [10, 10]}]}],
            "analyses": [{"id": "a", "sets": [{"id": "q", "factors": {
                "q": 1.0}}]}]})
        assert got["analyses"]
        return calc.bars("a")["b"]["q"][0][5]
    whole = moment(None)
    assert whole == pytest.approx(-10 * 36 / 8)
    assert moment(3 * 25e6 * 2e-3 / 6) == pytest.approx(whole / 2)
    calc.close()


def test_the_loads_of_the_building_of_bastos():
    """Lajes, 3.17, Table 16: what is permanent on L5, L8 and L9, each of its
    spans, with its walls of 2,80 m."""
    for lx, ly, thick, walls, total in (
            (4.86, 4.86, .10, (4.35, 4.35), 5.40),
            (2.86, 4.86, .09, (2.86,), 4.38),
            (2.56, 2.86, .08, (2.86, 2.86), 6.86)):
        def make(link, level):
            ring = ((0, 0), (lx, 0), (lx, ly), (0, ly))
            out = room(link, level, ring, **solid(link, thick))
            for k, long in enumerate(walls):
                x = lx * (k + 1) / (len(walls) + 1)
                off = (ly - long) / 2
                link.run("wall_create", start=(x, off), end=(x, off + long),
                         level=level[1], height=2.8)
            return out
        h = House(make)
        kind = next(r["type"] for r in h.link.project["elements"].values()
                    if r["category"] == "wall")
        h.run(calc_loads.keep_walls(h.scene, types={str(kind): 13 * .13}))
        h.run(calc_loads.keep(h.scene, "storeys", "n1", finish=.78,
                              under="coat2"))
        s = h.now()
        row, area = s.table[0], lx * ly
        got = thick * 25 + (row["finish"] + row["walls"]) / area
        assert got == pytest.approx(total, abs=.02), (lx, ly)


@solved
def test_a_roof_goes_to_the_frame_right_under_it():
    """Over a floor with its slab, trusses up to 7 m and a roof on them."""
    def make(link, level):
        ring = ((0, 0), (8, 0), (8, 5), (0, 5))
        out = room(link, level, ring)
        for y in (0, 5):
            for x in (0, 8):
                link.run("column_create", position=(x, y), level=level[1],
                         height=4, top_level=level[2], top_offset=1)
            for a, za, b, zb in ((0, 4, 8, 4), (0, 4, 4, 6), (4, 6, 8, 4)):
                link.run("beam_create", start=(a, y), end=(b, y),
                         level=level[1], top_offset=za,
                         **({} if za == zb else {"end_offset": zb}))
        out["roof"] = link.run("roof_create", boundary=ring, level=level[1],
                               offset=4, overhang=0)["id"]
        return out
    h = House(make)
    h.run(calc_loads.keep(h.scene, "roofs", h.ids["roof"], finish="fibre",
                          way=90.0))
    s = h.now()
    assert h.codes() == set()
    dead = next(c for c in s.model["cases"] if c["id"] == "dead")["loads"]
    on = [s.bars[ld["member"]] for ld in dead if ld["type"] == "point"]
    assert on and all(min(s.nodes[b.i][2], s.nodes[b.j][2]) >= 6.99
                      for b in on)
    slanted = {b.piece for b in s.bars.values() if b.kind == "beam"
               and abs(s.nodes[b.i][2] - s.nodes[b.j][2]) > .1}
    assert {b.piece for b in on} <= slanted, "the uppermost, not the chords"
    tried(s)


def test_one_beam_that_slopes_leaves_the_storeys_as_they_are():
    def make(link, level):
        out = room(link, level)
        room(link, level, k=2, slab=False)
        for j, p in enumerate(ROOM):          # parapets on the beams above
            link.run("wall_create", start=p, end=ROOM[(j + 1) % 4],
                     level=level[2], height=1)
        link.run("beam_create", start=(0, 1), end=(4, 1), level=level[1],
                 top_offset=0, end_offset=1.6)
        return out
    h = House(make)
    s = h.now()
    assert h.codes() == set()
    assert [(st.name, len(st.beams)) for st in s.storeys if not st.alone] == [
        ("N1", 4), ("N2", 4)]
    assert "V201" in {line.name for line in s.lines}


@solved
def test_the_trusses_of_the_program_stand():
    for pattern in ("pratt", "howe", "warren"):
        def make(link, level):
            for x in (0, 8):
                link.run("column_create", position=(x, 0), level=level[0],
                         height=4, top_level=level[1], top_offset=1)
            link.run("truss_create", start=(0, 0), end=(8, 0),
                     level=level[0], bottom_offset=3.0, height=1.0, pattern=pattern)
        h = House(make)
        assert h.codes() == set(), pattern
        tried(h.now())


@solved
def test_a_floor_with_no_slab_under_it_is_on_the_beams():
    def make(link, level):
        out = room(link, level, slab=False)
        like = link.query("type_get", type=min(
            t["id"] for t in link.types("floor")))["params"]["layers"]
        deck = link.run("type_duplicate", type=min(
            t["id"] for t in link.types("floor")), name="Boards")["id"]
        link.run("type_set", type=deck, params={"layers": [{
            **like[0], "function": "Structure", "material": "Screed",
            "thickness": .05}]})
        link.run("floor_create", boundary=ROOM, level=level[1], type=deck)
        return out
    h = House(make)
    assert h.codes() == set()
    assert tried(h.now())["dead"] == pytest.approx(
        24 * 1800 * 9.81e-3 * .05)


@solved
def test_a_flat_slab_that_slopes_on_its_columns():
    def make(link, level):
        s = link.run("floor_create", boundary=ROOM, level=level[1],
                     structural=True, **solid(link, .18))["id"]
        link.run("element_set", id=s, params={"slope": [.1, 0.0]})
        for x, y in ROOM:
            link.run("column_create", position=(x, y), level=level[0],
                     height=3, top_offset=.1 * x)
        return s
    h = House(make)
    assert h.codes() == set()
    tried(h.now())


def test_beams_that_both_go_to_the_far_face_of_what_carries_them():
    def make(link, level):
        out = room(link, level, ((0, 0), (8, 0), (8, 6), (0, 6)))
        link.run("beam_create", start=(4, 0), end=(4, 6), level=level[1],
                 top_offset=0)
        for a, b in ((0, 4.075), (3.925, 8)):
            link.run("beam_create", start=(a, 3), end=(b, 3), level=level[1],
                     top_offset=0)
        return out
    h = House(make)
    assert h.codes() == set()


def test_a_wall_on_a_slab_the_ground_carries_higher_up():
    def make(link, level):
        out = room(link, level)
        out["wall"] = link.run("wall_create", start=(0, 3), end=(4, 3),
                               level=level[1], height=2.5)["id"]
        return out
    h = House(make)
    h.run(calc_model.keep_held(h.scene, "slabs", h.ids["s"],
                               **{"as": "ground"}))
    assert "wall-loose" not in h.codes()


def test_beams_that_stop_short_of_the_slab_over_them():
    def make(link, level):
        out = room(link, level, beams=False, **solid(link, .12))
        for j, p in enumerate(ROOM):
            link.run("beam_create", start=p, end=ROOM[(j + 1) % 4],
                     level=level[1], top_offset=-.17)
        return out
    h = House(make)
    assert "gap" in h.codes()


# ---- first sizes, reviewed ------------------------------------------------------------------

def test_a_column_born_on_a_beam_hands_its_force_down():
    def make(link, level):
        out = room(link, level, k=1)
        room(link, level, k=2)
        for p in ((2, 0), (2, 6)):            # two more, over the beams
            link.run("column_create", position=p, level=level[1], height=3)
        return out
    h = House(make)
    s = h.now()
    forces = presize.influence(s)
    held = {b.piece for b in s.bars.values() if b.i in {
        r["node"] for r in s.model["supports"]}}
    assert sum(forces[n][0] for n in held) == pytest.approx(2 * 24 * 10)


def test_round_columns_cantilevers_and_footings_that_meet():
    def make(link, level):
        of = next(t["id"] for t in link.types("column")
                  if t["name"].startswith("Round"))
        for x in (0, 1.2):
            for y in (0, 6):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3, type=of)
        for y in (0, 6):
            link.run("beam_create", start=(-3, y), end=(1.2, y),
                     level=level[1], top_offset=0)
        for x in (-3, 0, 1.2):
            link.run("beam_create", start=(x, 0), end=(x, 6), level=level[1],
                     top_offset=0)
        return link.run("floor_create", boundary=(
            (-3, 0), (1.2, 0), (1.2, 6), (-3, 6)), level=level[1],
            structural=True)["id"]
    h = House(make)
    h.run(calc_criteria.keep_values(h.scene, "soil", pressure=30.0))
    s, criteria = h.now(), calc_criteria.of(h.scene)
    columns = presize.columns(s, criteria)
    assert all(z.round and len(z.then) == 1 for z in columns)
    assert columns[0].text[0] == "ø 30 cm"
    assert any("3.00" in z.why or "3,00" in z.why for z in presize.beams(s)
               if z.now == z.then), "the cantilever is told"
    feet = presize.footings(s, h.scene)
    assert all("P" in z.why for z in feet), "each runs into another"
    h.run(presize.apply([*columns, *feet]))
    again = presize.footings(h.now(), h.scene)
    assert not [z for z in again if z.changes], "it reads what is there"
    kinds = {next(iter(h.link.query("type_get", type=r["type"])["params"][
        "section"])) for r in h.link.project["elements"].values()
        if r["category"] == "column"}
    assert kinds == {"Round"}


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


def test_the_names_of_tied_storeys_are_their_own():
    h = House(lambda link, level: room(link, level), (0, 3, 6, 9))
    for k in (1, 2):
        h.run(bim_link.BimCommand(lambda link, _s, k=k: [link.run(
            "column_create", position=p, level=link.level_ids[f"n{k}"],
            height=3) for p in ROOM]))
    h.run(storeys.tie("n1", ["n2", "n3"], ("beams", "slabs", "loads")))
    before = {t: r for t, r in storeys.ties(h.scene)[0]["made"].items()}
    h.run(calc_model.write_names(h.now()))
    assert storeys.ties(h.scene)[0]["made"] == before, "nothing made again"
    marks = {r["mark"] for r in h.link.project["elements"].values()}
    assert {"V101", "V201", "V301", "L101", "L201", "L301"} <= marks


def test_a_tie_goes_with_its_level():
    h = House(lambda link, level: room(link, level), (0, 3, 6, 9))
    h.run(storeys.tie("n1", ["n2"], ("beams", "loads")))
    assert storeys.master(h.scene, "n2") == "n1"
    h.run(SetPluginDataCommand(levels.KEY, levels.payload([
        lv for lv in levels.items_of(h.scene) if lv["id"] != "n1"])))
    assert storeys.ties(h.scene) == []
    h.run(storeys.tie("n2", ["n3"], ("beams",)))
    assert [g["of"] for g in storeys.ties(h.scene)] == ["n2"]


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
    d.tabs.setCurrentIndex(4)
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
    sums = d.tabs.widget([p[1] for p in d._pages].index("sums")
                         ).findChildren(QTableWidget)[0]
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
    # The names of the window are those written in the drawing.
    d.tabs.setCurrentIndex(1)
    _press(d, "Write the names")
    rows = h.link.project["elements"]
    assert {rows[str(n)]["mark"] for n in h.now().names()} == set(
        h.now().names().values()) >= {"V101", "P1", "L101"}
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


# ---- feet, stages and storeys at once --------------------------------------------------------

def test_a_foot_may_turn_about_one_axis_alone():
    h = House(room, (0, 3))
    c = h.ids["c0"]
    want = {"fixed": (True, True), "pinned": (False, False),
            "turns_x": (False, True), "turns_y": (True, False)}
    for base, held in want.items():
        h.run(calc_model.keep_held(h.scene, "columns", c, base=base))
        s = h.now()
        node = next(b.i for b in s.bars.values() if b.piece == c)
        fix = next(r["fix"] for r in s.model["supports"] if r["node"] == node)
        assert tuple(fix[3:5]) == held and all(fix[:3]) and fix[5]


def test_floors_that_go_up_together_are_one_stage():
    def make(link, level):
        out = room(link, level)
        for n in (1, 2):
            for p in ((0, 0), (4, 0), (4, 6), (0, 6)):
                link.run("column_create", position=p, level=level[n],
                         height=3)
            for p, q in zip(((0, 0), (4, 0), (4, 6), (0, 6)), (
                    (4, 0), (4, 6), (0, 6), (0, 0))):
                link.run("beam_create", start=p, end=q, level=level[n + 1],
                         top_offset=0)
        return out
    h = House(make, (0, 3, 6, 9))

    def stages():
        s = h.now()
        by = {m["id"]: m["stage"] for m in s.model["members"]}
        return {round(max(s.nodes[b.i][2], s.nodes[b.j][2]), 1): by[b.id]
                for b in s.bars.values() if b.kind == "beam"}
    assert stages() == {3.0: 0, 6.0: 1, 9.0: 2}
    low = next(st for st in h.now().storeys if abs(st.z - 3) < .3)
    h.run(calc_model.keep_held(h.scene, "floors", low.level, with_next=True))
    assert stages() == {3.0: 0, 6.0: 0, 9.0: 1}


def test_many_storeys_at_once():
    from core.bim_link import BimCommand
    use = next(iter(nbr6120.USES))
    h = House(lambda link, level: {}, (0, 3))
    rows = [("Type 1", 3.0), ("", 3.0), ("Roof", 2.5)]
    h.run(storeys.new_ones(h.scene, rows, True, use=use, q=2.0))
    made = levels.items_of(h.scene)[:3][::-1]
    assert [lv["z"] for lv in made] == [6.0, 9.0, 11.5]
    assert [lv["name"] for lv in made] == ["Type 1", "", "Roof"]
    uses = calc_loads.uses(h.scene)["storeys"]
    assert all(uses[lv["id"]]["q"] == 2.0 for lv in made)
    (g,) = storeys.ties(h.scene)
    assert (g["of"], g["to"]) == (made[0]["id"], [lv["id"] for lv in made[1:]])
    # What is drawn on the first of them is on the others.
    h.run(BimCommand(lambda link, _s: link.run(
        "beam_create", start=(0, 0), end=(4, 0),
        level=link.level_ids[made[0]["id"]], top_offset=0)))
    zs = sorted(r["level"] for r in h.link.project["elements"].values()
                if r["category"] == "beam")
    assert len(zs) == 3 and len(set(zs)) == 3
    assert h.history.undo() and h.history.undo()
    assert len(levels.items_of(h.scene)) == 2


def test_the_window_makes_storeys():
    from tests.test_calc_dialogs import _Views
    h = House(lambda link, level: {}, (0,))
    h.window = _Views(h.scene, h.history)
    d = load_dialogs.StoreysDialog(h.window)
    assert d.tabs.currentIndex() == 1
    d._new = [["", 3.0], ["", 2.8]]
    d._make()
    assert [lv["z"] for lv in levels.items_of(h.scene)] == [5.8, 3.0, 0.0]
    d.close()
    s = load_dialogs.StructureDialog(h.window)
    s.close()


def test_a_column_that_begins_on_another_is_told():
    """In line it is the same column; 15 cm aside, or of another name, it is
    one that begins there."""
    def make(at, **more):
        def drawn(link, level):
            out = room(link, level)
            out["high"] = link.run("column_create", position=at,
                                   level=level[1], height=3, **more)["id"]
            return out
        return drawn

    def told(h):
        return [p for p in h.now().problems if p.code == "born-on"]
    assert not told(House(make(ROOM[0]), (0, 3)))
    (p,) = told(h := House(make((.15, 0)), (0, 3)))
    assert p.weight == calc_model.TELLS and "15" in p.text
    assert set(p.pieces) == {h.ids["high"], h.ids["c0"]}


def test_pieces_are_numbered_by_the_criteria():
    """From the top down and from left to right, or as it is said."""
    def make(link, level):
        out = {}
        for x in (0, 5, 10):
            for y in (0, 4):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3)
        for n, y in enumerate((0, 4)):
            out[f"h{n}"] = link.run("beam_create", start=(0, y), end=(10, y),
                                    level=level[1], top_offset=0)["id"]
        for n, x in enumerate((0, 5, 10)):
            out[f"v{n}"] = link.run("beam_create", start=(x, 0), end=(x, 4),
                                    level=level[1], top_offset=0)["id"]
        out["s"] = link.run("floor_create", boundary=(
            (0, 0), (10, 0), (10, 4), (0, 4)), level=level[1],
            structural=True, **solid(link, .10))["id"]
        return out
    h = House(make, (0, 3))

    def called() -> tuple:
        s = h.now()
        names = s.names()
        slabs = sorted(s.panels, key=lambda p: p.area.centroid.x)
        return tuple(names[h.ids[k]] for k in ("h0", "h1", "v0", "v2")), \
            tuple(p.name for p in slabs), s.stacks[0].name
    assert called() == (("V102", "V101", "V103", "V105"), ("L101", "L102"),
                        "P1")
    beam = {"stem": "VT", "first": "y", "x": -1, "y": 1}
    new, _ = calc_criteria.changed(calc_criteria.of(h.scene), names={
        "beam": beam, "slab": {"stem": "L", "first": "x", "x": -1, "y": -1},
        "column": {"stem": "C"}})
    h.run(calc_criteria.keep(h.scene, new))
    assert called() == (("VT104", "VT105", "VT103", "VT101"), (
        "L102", "L101"), "C1")

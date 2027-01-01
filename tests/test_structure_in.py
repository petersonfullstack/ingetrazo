# SPDX-License-Identifier: GPL-3.0-or-later
"""The structure made from a drawing or from an IFC (core/structure_in.py)
and its window (views/structure_in_dialog.py)."""
from __future__ import annotations

import math
from pathlib import Path

import ezdxf
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core import drawing_masks, i18n, levels, structure_in
from core.history import CommandRejected
from core.structure_in import Profile, from_lines, material_of
from tests.test_calc_beams import solved
from tests.test_calc_design import two_rooms
from tests.test_calc_model import House, tried
from tests.test_steel_code import real


def ring(points) -> list:
    return [[p, q] for p, q in zip(points, [*points[1:], points[0]])]


def box(x, y, w, d, turn=0.0) -> list:
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return ring([(x + u * c - v * s, y + u * s + v * c) for u, v in (
        (-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))])


def faces(a, b, wide=.15) -> list:
    """The two faces of a beam from ``a`` to ``b``."""
    a, b = np.array(a, float), np.array(b, float)
    d = (b - a) / np.linalg.norm(b - a)
    off = np.array((-d[1], d[0])) * wide / 2
    return [[tuple(a + off), tuple(b + off)], [tuple(a - off),
                                               tuple(b - off)]]


def _told(step) -> dict:
    """What a step made, without what it made none of."""
    return {k: v for k, v in structure_in.told(step).items() if v or k in (
        "columns", "beams", "slabs", "there")}


def plan() -> tuple[list, list]:
    """Six columns 20 x 40, the beams between their faces, one that rests on
    two others and one that goes out."""
    columns, beams = [], []
    for x in (0, 5, 10):
        for y in (0, 4):
            columns += box(x, y, .2, .4)
    for y in (0, 4):
        for x in (0, 5):
            beams += faces((x + .1, y), (x + 4.9, y))
    for x in (0, 5, 10):
        beams += faces((x, .2), (x, 3.8))
    beams += faces((5.075, 2), (9.925, 2), .12)
    beams += faces((5, 4.2), (5, 5.5))
    return columns, beams


def test_columns_by_their_outline():
    lines = box(0, 0, .2, .4) + box(3, 1, .2, .5, 30) + box(6, 0, .6, .15, 90)
    turn = np.linspace(0, 2 * math.pi, 33)
    lines += ring([(9 + .2 * math.cos(a), .2 * math.sin(a))
                   for a in turn[:-1]])
    # An L, a letter and a line alone.
    lines += ring([(12, 0), (12.6, 0), (12.6, .2), (12.2, .2), (12.2, .6),
                   (12, .6)])
    lines += box(14, 0, .03, .05) + [[(20, 0), (21, 0)]]
    # The cross inside one, as it is drawn where it ends.
    lines += [[(-.1, -.2), (.1, .2)], [(-.1, .2), (.1, -.2)]]
    out, left = structure_in.columns_of(lines, (0, 3))
    by = {round(c.at[0]): c for c in out}
    assert sorted(by) == [0, 3, 6, 9, 12]
    assert by[0].size == (.2, .4) and by[0].turn == 0
    assert by[3].size == (.2, .5) and by[3].turn == pytest.approx(30, abs=.1)
    assert by[6].size == (.15, .6) and by[6].turn == pytest.approx(0, abs=.1)
    assert by[9].size == pytest.approx((.4,))
    ell = by[12]
    assert isinstance(ell.size, Profile) and not ell.size.steel
    assert ell.at == (12.3, .3) and ell.outline().area == pytest.approx(
        .6 * .2 + .4 * .2)
    assert len(left) == 1 and left[0].startswith("1 ")


def test_beams_go_from_column_to_column_and_to_the_axis_of_others():
    columns, beams = plan()
    f = from_lines(columns, beams, (0, 3), .45, .12)
    got = {(b.a, b.b): b.size for b in f.beams}
    assert got == {
        ((0, 0), (10, 0)): (.15, .45), ((0, 4), (10, 4)): (.15, .45),
        ((0, 0), (0, 4)): (.15, .45), ((5, 0), (5, 5.5)): (.15, .45),
        ((10, 0), (10, 4)): (.15, .45), ((5, 2), (10, 2)): (.12, .45)}
    assert all(b.z == (3, 3) for b in f.beams)
    (slab,) = f.slabs
    assert sorted(slab.ring) == [(0, 0), (0, 4), (10, 0), (10, 4)]
    assert slab.top == 3 and slab.thick == .12 and not slab.holes
    (free,) = f.left
    assert "5.50" in free


def test_beams_by_their_axis_and_what_closes_nothing():
    columns, _beams = plan()
    axes = [[(0, 0), (5, 0)], [(5, 0), (10, 0)], [(0, 0), (0, 4)]]
    f = from_lines(columns, axes, (0, 3), .40, .10, wide=.14)
    assert {(b.a, b.b, b.size) for b in f.beams} == {
        ((0, 0), (10, 0), (.14, .40)), ((0, 0), (0, 4), (.14, .40))}
    assert not f.slabs and len(f.left) == 1
    assert not from_lines([], [], (0, 3)).columns


@pytest.mark.parametrize("wide, apart", [(.2, .5), (.15, .25)])
def test_two_beams_side_by_side_are_two(wide, apart):
    """Nearer to one another than each is wide, too."""
    lines = faces((0, 0), (5, 0), wide) + faces((0, apart), (5, apart), wide)
    out, _left = structure_in.beams_of(lines, [], .4, 3.0)
    assert sorted((b.a[1], b.size[0]) for b in out) == [(0, wide), (
        apart, wide)]


@pytest.mark.parametrize("wide, apart, n", [
    (.2, .5, 3), (.12, .5, 5), (.15, .25, 3), (.2, .4, 4)])
def test_beams_alike_at_the_same_distance(wide, apart, n):
    """What is between them repeats, too."""
    lines = [f for k in range(n) for f in faces((0, k * apart), (
        5, k * apart), wide)]
    out, _left = structure_in.beams_of(lines, [], .4, 3.0)
    assert sorted((round(b.a[1], 3), b.size[0]) for b in out) == [
        (round(k * apart, 3), wide) for k in range(n)]


def test_beams_flush_with_the_columns_close_their_slab():
    """An L at a corner, and columns whose middle no beam goes through."""
    columns = ring([(0, 0), (.6, 0), (.6, .2), (.2, .2), (.2, .6), (0, .6)])
    for x, y in ((5, .2), (.1, 4), (5, 4)):
        columns += box(x, y, .2, .4)
    beams = faces((.6, .075), (4.9, .075)) + faces((.2, 4.125), (4.9, 4.125))
    beams += faces((.075, .6), (.075, 3.8)) + faces((5, .4), (5, 3.8))
    f = from_lines(columns, beams, (0, 3), .4, .1)
    assert (len(f.columns), len(f.beams)) == (4, 4) and not f.left
    (slab,) = f.slabs
    area = structure_in.Polygon(slab.ring).area
    assert area == pytest.approx(4.925 * 4.05, rel=.01)


def test_beams_that_cross_with_no_column_are_whole():
    """Each is cut where the other goes by."""
    columns = [c for x, y in ((0, 2), (10, 2), (5, 0), (5, 4))
               for c in box(x, y, .3, .3)]
    beams = faces((.15, 2), (4.9, 2), .2) + faces((5.1, 2), (9.85, 2), .2) \
        + faces((5, .15), (5, 1.9), .2) + faces((5, 2.1), (5, 3.85), .2)
    f = from_lines(columns, beams, (0, 3), .4)
    assert {(b.a, b.b) for b in f.beams} == {((0, 2), (10, 2)), ((5, 0), (
        5, 4))}
    assert not f.left


def test_many_columns_are_read_in_time():
    import time
    columns, beams = [], []
    for x in range(20):
        for y in range(20):
            columns += box(x * 5, y * 5, .3, .3)
            if x:
                beams += faces((x * 5 - 4.85, y * 5), (x * 5 - .15, y * 5))
            if y:
                beams += faces((x * 5, y * 5 - 4.85), (x * 5, y * 5 - .15))
    start = time.perf_counter()
    f = from_lines(columns, beams, (0, 3), .4, .1)
    assert time.perf_counter() - start < 12
    assert (len(f.columns), len(f.beams), len(f.slabs)) == (400, 40, 1)


def test_a_turned_building():
    a = math.radians(20)
    m = np.array(((math.cos(a), -math.sin(a)), (math.sin(a), math.cos(a))))
    columns, beams = (np.array(q) @ m.T for q in plan())
    f = from_lines(columns, beams, (0, 3), .45, .12)
    assert len(f.columns) == 6 and len(f.beams) == 6 and len(f.slabs) == 1
    assert all(c.turn == pytest.approx(20, abs=.1) and c.size == (.2, .4)
               for c in f.columns)
    long = max(math.dist(b.a, b.b) for b in f.beams)
    assert long == pytest.approx(10, abs=.01)


@pytest.mark.parametrize("name, what", [
    ("Concrete - Cast In Situ", "concrete"), ("Concreto armado C30",
                                              "concrete"),
    ("C25/30", "concrete"), ("Reinforced steel concrete", "concrete"),
    ("Aço A36", "steel"), ("S355", "steel"), ("ASTM A572 Gr.50", "steel"),
    ("Madeira laminada", "other"), ("Masonry", "other"), ("IFC", ""),
    ("", "")])
def test_what_the_name_of_a_material_says(name, what):
    assert material_of(name) == what


def test_an_ifc_at_the_coordinates_of_a_survey():
    at = (350000.0, 7400000.0)
    f = structure_in.Found(
        [structure_in.Column((at[0] + x, at[1]), 0.0, (.2, .4), (0, 3))
         for x in (0, 5)],
        [structure_in.Beam(at, (at[0] + 5, at[1]), (.2, .4), (3, 3))])
    structure_in._near(f, None)
    assert [c.at for c in f.columns] == [(0, 0), (5, 0)]
    assert f.beams[0].b == (5, 0) and "350000" in f.notes[0]
    near = structure_in.Found([structure_in.Column((5, 5), 0.0, (.2,), (
        0, 3))])
    assert not structure_in._near(near, None).notes and near.columns[
        0].at == (5, 5)


def test_two_files_of_one_survey_stay_apart(tmp_path):
    from core.scene import Scene
    from tests.test_drawing_masks import plan as sketch
    scene = Scene()
    scene.plugin_data = {}

    def block(x):
        return structure_in._near(structure_in.Found([structure_in.Column(
            (350000.0 + x, 7400000.0), 0.0, (.2, .4), (0, 3))]), scene)
    first = block(0)
    assert first.columns[0].at == (0, 0)
    scene.plugin_data = {drawing_masks.SURVEY: list(first.off)}
    assert block(37.4).columns[0].at == (37.4, 0)
    # And a drawing of it that comes after.
    from core.levels import KEY, payload
    scene.plugin_data[KEY] = payload([{"id": "n", "name": "N", "z": 0.0}])
    path = sketch(tmp_path / "b.dxf", far=(350050e3, 7400010e3))
    m = drawing_masks.AddMask(scene, "n", path, path, .001)
    m.do(scene)
    p = np.concatenate(drawing_masks.lines(scene, "n")).reshape(-1, 2)
    assert p.min(0) == pytest.approx((50, 10), abs=.01)


@real
def test_sections_of_one_name_and_pieces_that_come_twice():
    def ell(w, d, x):
        return structure_in.Column((x, 0.0), 0.0, Profile("Section 120", (
            (0, 0), (w, 0), (w, .2), (.2, .2), (.2, d), (0, d)), steel=False),
            (0.0, 3.0))
    h = House(lambda link, level: {}, (0, 3))
    for made in ([ell(.6, .6, 0)], [ell(1.2, 1.0, 5)], [ell(.6, .6, 10)]):
        h.run(structure_in.put(h.scene, structure_in.Found(made)))

    def size(kind) -> tuple:
        name = h.link.query("type_get", type=kind)["params"]["profile"]
        ring = h.link.query("profile_get", profile=name)["outline"]["outer"]
        return tuple(np.ptp(np.array(ring), axis=0).round(2).tolist())
    sizes = [size(row["type"]) for row in h.link.project["elements"].values()]
    assert sorted(sizes) == [(.6, .6), (.6, .6), (1.2, 1.0)]
    # A piece twice in a file is one; a beam over a longer one is there.
    Beam, Column = structure_in.Beam, structure_in.Column
    one = Column((0.0, 5.0), 0.0, (.2, .4), (0.0, 3.0))
    long = Beam((0.0, 5.0), (10.0, 5.0), (.2, .4), (3.0, 3.0))
    step = structure_in.put(h.scene, structure_in.Found([one, one], [
        long, long]))
    h.run(step)
    assert _told(step) == {"columns": 1, "beams": 1, "slabs": 0,
                                       "there": 2}
    step = structure_in.put(h.scene, structure_in.Found([], [
        Beam((0.0, 5.0), (5.0, 5.0), (.2, .4), (3.0, 3.0)),
        Beam((5.0, 5.0), (10.0, 5.0), (.2, .4), (3.0, 3.0)),
        Beam((10.0, 5.0), (14.0, 5.0), (.2, .4), (3.0, 3.0))]))
    h.run(step)
    assert (structure_in.told(step)["beams"], structure_in.told(step)[
        "there"]) == (1, 2)
    # One over several in line is there; one that goes on past them is not.
    step = structure_in.put(h.scene, structure_in.Found([], [
        Beam((0.0, 5.0), (14.0, 5.0), (.2, .4), (3.0, 3.0)),
        Beam((0.0, 5.0), (16.0, 5.0), (.2, .4), (3.0, 3.0))]))
    h.run(step)
    assert (structure_in.told(step)["beams"], structure_in.told(step)[
        "there"]) == (1, 1)


def drawn(path: Path) -> Path:
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 6
    for name, lines in zip(("PILARES", "VIGAS"), plan()):
        doc.layers.add(name)
        for p, q in lines:
            doc.modelspace().add_line(p, q, dxfattribs={"layer": name})
    doc.saveas(path)
    return path


@real
@solved
def test_from_the_layers_of_a_drawing_to_a_structure_that_stands(tmp_path):
    h = House(lambda link, level: {}, (0, 3))
    path = drawn(tmp_path / "a.dxf")
    h.run(drawing_masks.AddMask(h.scene, "n1", path, path, 1.0))
    by = drawing_masks.by_layer(drawing_masks.of(h.scene)[0])
    found = from_lines(by["PILARES"], by["VIGAS"], (0.0, 3.0), .45, .12)
    step = structure_in.put(h.scene, found)
    h.run(step)
    told = structure_in.told(step)
    assert [told[k] for k in ("columns", "beams", "slabs", "there")] == [
        6, 6, 1, 0]
    assert not h.codes()
    s = h.now()
    assert len(s.stacks) == 6 and len(s.panels) == 3
    tried(s)                              # every load comes out below
    # Once more, all is there.
    step = structure_in.put(h.scene, found)
    h.run(step)
    assert _told(step) == {"columns": 0, "beams": 0, "slabs": 0,
                                       "there": 13}
    h.history.undo()
    h.history.undo()
    assert not h.link.project["elements"]
    with pytest.raises(CommandRejected):
        structure_in.put(h.scene, found, columns=False, beams=False,
                         slabs=False)


def building(link, level) -> dict:
    """Two storeys of concrete, with a beam of steel and a wall."""
    out = two_rooms(link, level)
    steel = next(t["id"] for t in link.types("beam")
                 if t["sort"] == "Steel")
    link.run("beam_create", start=(0, 2), end=(4, 2), level=level[1],
             top_offset=0, type=steel)
    link.run("wall_create", start=(0, 0), end=(4, 0), level=level[0])
    return out


@real
def test_an_ifc_comes_in_with_its_levels(tmp_path):
    h = House(building)
    path = tmp_path / "a.ifc"
    h.link.write("ifc_export", path=str(path))
    found = structure_in.from_ifc(path)
    assert (len(found.columns), len(found.beams), len(found.slabs)) == (
        12, 13, 2)
    assert found.levels == [("N0", 0), ("N1", 3), ("N2", 6)]
    assert found.left == ["1 × walls that are not of concrete"]
    assert not found.notes
    (steel,) = [b for b in found.beams if isinstance(b.size, Profile)]
    assert steel.size.steel and steel.size.name.startswith("I 300")
    # Into a project with the ground alone.
    new = House(lambda link, level: {}, (0,))
    step = structure_in.put(new.scene, found)
    new.run(step)
    assert _told(step) == {
        "columns": 12, "beams": 13, "slabs": 2, "there": 0}
    assert [lv["z"] for lv in levels.levels_of(new.scene)] == [6, 3, 0]
    s, was = new.now(), h.now()
    assert sorted(b.section.size for b in s.read.beams) == pytest.approx(
        sorted(b.section.size for b in was.read.beams))
    assert sorted(c.section.size for c in s.read.columns) == sorted(
        c.section.size for c in was.read.columns)
    assert sorted((p.top, p.thickness) for p in s.read.slabs) == sorted(
        (p.top, p.thickness) for p in was.read.slabs)
    # Into the one it came from, it is all there.
    step = structure_in.put(h.scene, found)
    h.run(step)
    assert structure_in.told(step)["there"] == 27


def whole(link, level) -> dict:
    """Pads, caps, a wall of concrete, a stair of two flights and a slab that
    slopes."""
    c = [link.run("column_create", position=p, level=level[0], height=3)["id"]
         for p in ((0, 0), (6, 0), (6, 5), (0, 5), (12, 0))]
    link.run("footings_under_columns", columns=c[:2], type=min(
        t["id"] for t in link.types("foundation") if t["sort"] == "Pad"))
    pile = link.run("pile_type_create", diameter=.3)["id"]
    sizes = {"pile_type": pile, "thickness": .6, "pile_length": 8,
             "embedment": .05, "edge_distance": .45}
    for column, more in ((c[2], {"layout": "triangle", "spacing": .9}), (
            c[3], {"layout": "pair", "spacing": .9}), (
                c[4], {"layout": "grid", "count": 2, "rows": 2, "spacing": .9,
                       "row_spacing": .7})):
        link.run("pile_caps_under_columns", columns=[column], type=link.run(
            "pile_cap_type_create", **sizes, **more)["id"])
    kind = next(t["id"] for t in link.types("wall")
                if t["name"].startswith("Concrete wall 20"))
    link.run("wall_create", level=level[0], start=(0, 0), end=(6, 0),
             type=kind, top_level=level[1])
    wall = link.run("wall_create", level=level[0], start=(0, 5), end=(6, 5),
                    type=kind, top_level=level[1])["id"]
    link.run("door_create", wall=wall, offset=3, type=link.types("door")[0][
        "id"])
    link.run("stair_create", level=level[0], start=(3, 1), direction=90,
             top_level=level[1], shape="u_shaped", turn="right")
    s = link.run("floor_create", boundary=((0, 0), (6, 0), (6, 5), (0, 5)),
                 level=level[1], structural=True)["id"]
    link.run("element_set", id=s, params={"slope": [.05, 0.0]})
    return {"c": c, "s": s}


@real
def test_all_of_a_structure_comes_from_its_ifc(tmp_path):
    h = House(whole, (0, 3))
    path = tmp_path / "a.ifc"
    h.link.write("ifc_export", path=str(path))
    found = structure_in.from_ifc(path)
    assert found.left == ["1 × doors"]
    assert (len(found.walls), len(found.feet), len(found.stairs)) == (2, 5, 1)
    (hole,) = [o for w in found.walls for o in w.holes]
    assert hole == pytest.approx((3, .80, 2.10, 0))
    (slab,) = found.slabs
    assert slab.slope == pytest.approx((.05, 0)) and slab.thick == \
        pytest.approx(.15, abs=.001)
    (stair,) = found.stairs
    assert stair.shape == "u_shaped" and stair.turn == "right"
    assert stair.at == pytest.approx((3, 1), abs=.01)
    new = House(lambda link, level: {}, (0,))
    step = structure_in.put(new.scene, found)
    new.run(step)
    told = structure_in.told(step)
    assert [told[k] for k in ("walls", "feet", "stairs", "slabs")] == [
        2, 5, 1, 1]

    def rows(house, what):
        link, out = house.link, []
        for n, row in link.project["elements"].items():
            if row["category"] == what:
                p = link.query("element_get", id=int(n))
                out.append((p["params"], link.query("type_get", type=row[
                    "type"])["params"]))
        return out

    def piles(house):
        return sorted((*(round(float(v), 2) for v in p["position"]), round(
            p["cut_off"], 2), round(p["toe"], 2)) for p, _t in rows(
                house, "pile"))
    assert len(piles(h)) == 9 and piles(new) == pytest.approx(piles(h))
    (a, kind), (b, same) = (rows(q, "stair")[0] for q in (h, new))
    assert b["layout"]["shape"] == a["layout"]["shape"]
    assert same["width"] == pytest.approx(kind["width"], abs=.01)
    assert rows(new, "floor")[0][0]["slope"] == pytest.approx([.05, 0])
    assert [w.thickness for w in new.now().read.shells] == pytest.approx(
        [.20, .20])
    assert any(row["category"] not in ("wall", "door") and "opening" in row[
        "category"] for row in new.link.project["elements"].values())
    step = structure_in.put(h.scene, found)
    h.run(step)
    assert structure_in.told(step)["there"] == 14


def test_the_flights_of_a_stair():
    """One flight; two with a landing, in line and in L; three, which the
    engine has no shape for, are told and not made in part."""
    Flight, box_ = structure_in._Flight, structure_in.shapely.box

    def flight(at, way, low, many=8):
        return Flight(np.array(at, float), np.array(way, float), (
            low + .15, low + .15 * many), 1.0, .30, .15, many)
    one = flight((0, 0), (0, 1), 0.0, 19)
    (s,), left = structure_in._stairs([one], [0.0, 3.0])
    assert s.shape == "straight" and s.risers == 20 and not left
    first = flight((0, 0), (0, 1), 0.0, 9)
    flat = box_(-.5, 2.7, .5, 3.7), 1.5, .15
    for at, way, shape, turn in (((0, 3.7), (0, 1), "straight_landing", None),
                                 ((.5, 3.2), (1, 0), "l_shaped", "right")):
        (s,), left = structure_in._stairs([first, flight(
            at, way, 1.5, 9), flat], [0.0, 3.0])
        assert (s.shape, s.risers, s.split, left) == (shape, 20, 10, 0)
        assert turn in (None, s.turn) and s.waist == .15
    got, left = structure_in._stairs([
        flight((0, 0), (0, 1), 0.0, 7), flight((.5, 2.6), (1, 0), 1.2, 7),
        flight((3.1, 2.1), (0, -1), 2.4, 7), (box_(-.5, 2.1, .5, 3.1), 1.2,
                                               .15),
        (box_(2.6, 2.1, 3.6, 3.1), 2.4, .15)], [0.0, 3.6])
    assert not got and left == 5


@real
def test_caps_whose_piles_the_file_has_not(tmp_path):
    h = House(whole, (0, 3))
    path = tmp_path / "a.ifc"
    h.link.write("ifc_export", path=str(path))
    rows = [r for r in path.read_text(encoding="utf-8").splitlines()
            if "=IFCPILE(" not in r]
    rows = [r.replace(".PAD_FOOTING.", ".PILE_CAP.") if "IFCFOOTING(" in r
            else r for r in rows]
    path.write_text("\n".join(rows), encoding="utf-8")
    assert structure_in._caps_told(path) == (5, 0)
    found = structure_in.from_ifc(path)
    assert not [f for f in found.feet if not f.piles]
    assert any("whose piles" in words for words in found.left)


def test_the_ribs_tqs_tells(tmp_path):
    """Its sets of properties: a waffle slab of 5 + 10 cm, ribs of 6 every
    58,1 cm; and two of one storey that differ say nothing."""
    def slab(n, ribs, storey="TIPO-001") -> str:
        said = {"Capa_cm": 5, "Altura_Nervura_cm": ribs, "CapaInf_cm": 0,
                "Largura_inferior_X_cm": 6, "Distancia_inferior_X_cm": 52.1,
                "Largura_inferior_Y_cm": 6, "Distancia_inferior_Y_cm": 52.1,
                "Planta": storey}
        lines = [f"#{n}=IFCSLAB('a',#5,'L1','Lajes',$,#1,#2,$,.FLOOR.);"]
        for k, (name, v) in enumerate(said.items(), n + 1):
            lines.append(f"#{k}=IFCPROPERTYSINGLEVALUE('{name}',$,"
                         f"IFCLABEL('{v}'),$);")
        k = n + len(said) + 1
        refs = ",".join(f"#{i}" for i in range(n + 1, k))
        return "\n".join([*lines, f"#{k}=IFCPROPERTYSET('b',#5,"
                          f"'Pset_TQS_Geometria',$,({refs}));",
                          f"#{k + 1}=IFCRELDEFINESBYPROPERTIES('c',#5,$,$,"
                          f"(#{n}),#{k});"])
    path = tmp_path / "t.ifc"
    path.write_text("\n".join([slab(100, 10), slab(200, 10)]))
    (key,), (row,) = zip(*structure_in._ribs_told(path).items())
    assert key == ("TIPO001", .05, .10)
    sort, sizes = row[0], dict(row[1])
    assert sort == "waffle" and sizes["spacing"] == pytest.approx(.581)
    assert sizes["rib"] == .06 and sizes["fill"] == .10
    other = slab(300, 10).replace("'52.1'", "'60'")
    path.write_text("\n".join([slab(100, 10), other]))
    assert list(structure_in._ribs_told(path).values()) == [None]


def test_beams_written_from_face_to_face():
    """As TQS writes them: each stretch alone, with bits at the joints."""
    Beam, Column = structure_in.Beam, structure_in.Column
    columns = [Column((x, y), 0.0, (.2, .4), (0, 3)) for x in (0, 5)
               for y in (0, 4)]
    size, z = (.15, .5), (3, 3)
    beams = [Beam((.1, 0), (4.9, 0), size, z), Beam((.1, 4), (4.9, 4), size,
                                                    z),
             # Cut where the one that rests on it goes in.
             Beam((5, .2), (5, 1.925), size, z), Beam((5, 2.075), (5, 3.8),
                                                      size, z),
             Beam((5, 1.925), (5, 2.075), size, z),
             Beam((4.925, 2), (2, 2), size, z),
             # Inside a column, and one of another storey over it.
             Beam((-.1, 0), (.1, 0), size, z),
             Beam((.1, 0), (4.9, 0), size, (9, 9))]
    got = {(b.a, b.b, b.z[0]) for b in structure_in._mended(beams, columns)}
    assert ((0, 0), (5, 0), 3) in got and ((0, 4), (5, 4), 3) in got
    assert ((5, 2), (2, 2), 3) in got
    assert ((.1, 0), (4.9, 0), 9) in got
    parts = sorted((a[1], b[1]) for a, b, _z in got if a[0] == b[0] == 5)
    assert parts == [(0, 2.075), (2.075, 4)] or parts == [(0, 1.925), (
        1.925, 4)]
    assert len(got) == 6


def test_slabs_in_layers_are_one():
    Slab = structure_in.Slab
    ring = [(0, 0), (4, 0), (4, 4), (0, 4)]
    beside = [(4, 0), (8, 0), (8, 4), (4, 4)]
    slabs = [Slab(ring, [], 3.0, .05), Slab(ring, [], 2.95, .10),
             Slab(beside, [], 2.95, .10), Slab(ring, [], 6.0, .12)]
    assert structure_in._in_one(slabs) == 1
    assert sorted((s.top, s.thick) for s in slabs) == [
        (2.95, .10), (3.0, .15), (6.0, .12)]
    hole = [(1, 1), (3, 1), (3, 3), (1, 3)]
    slabs = [Slab(ring, [], 3.0, .05), Slab(ring, [hole], 2.95, .10)]
    structure_in._in_one(slabs)
    assert structure_in.Polygon(slabs[0].holes[0]).area == 4


@real
def test_an_ifc_of_others(tmp_path):
    h = House(two_rooms)
    path = tmp_path / "a.ifc"
    h.link.write("ifc_export", path=str(path))
    text = path.read_text(encoding="utf-8")
    assert "'Concrete'" in text

    def read(material):
        path.write_text(text.replace("'Concrete'", f"'{material}'"),
                        encoding="utf-8")
        f = structure_in.from_ifc(path)
        return len(f.columns), len(f.beams), len(f.slabs), len(f.notes)
    assert read("C25/30") == (12, 12, 2, 0)
    assert read("Estrutural") == (12, 12, 2, 1)
    assert read("Madeira") == (0, 0, 0, 0)
    # In another language of the program.
    i18n.set_language("pt-BR")
    try:
        assert read("Concrete") == (12, 12, 2, 0)
    finally:
        i18n.set_language("en")
    path.write_text("nothing", encoding="utf-8")
    with pytest.raises(CommandRejected):
        structure_in.from_ifc(path)


@real
def test_the_window_finds_the_layers_by_their_names(tmp_path):
    from tests.test_calc_dialogs import _Views
    from views.structure_in_dialog import StructureInDialog
    QApplication.instance() or QApplication([])
    h = House(lambda link, level: {}, (0, 3))
    d = StructureInDialog(_Views(h.scene, h.history))
    d.show()
    path = drawn(tmp_path / "a.dxf")
    h.run(drawing_masks.AddMask(h.scene, "n1", path, path, 1.0))
    d.refresh()
    assert d._roles[drawing_masks.of(h.scene)[0].uid] == {
        "columns": "PILARES", "beams": "VIGAS"}
    assert (len(d._found.columns), len(d._found.beams)) == (6, 6)
    d._want["slabs"] = False
    d._make()
    assert len(h.link.project["elements"]) == 12
    QApplication.processEvents()
    d.refresh()
    ifc = tmp_path / "a.ifc"
    h.link.write("ifc_export", path=str(ifc))
    d.tabs.setCurrentIndex(1)
    d._take(ifc)
    QApplication.processEvents()
    d.refresh()
    assert len(d._found.columns) == 6 and d.wrong.text() == ""
    ifc.write_text("nothing")
    d._take(ifc)
    assert d.wrong.text()
    d.close()

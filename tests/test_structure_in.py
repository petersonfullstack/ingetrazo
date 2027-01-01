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
    assert sorted(by) == [0, 3, 6, 9]
    assert by[0].size == (.2, .4) and by[0].turn == 0
    assert by[3].size == (.2, .5) and by[3].turn == pytest.approx(30, abs=.1)
    assert by[6].size == (.15, .6) and by[6].turn == pytest.approx(0, abs=.1)
    assert by[9].size == pytest.approx((.4,))
    assert len(left) == 2 and "(12." in left[0] and left[1].startswith("1 ")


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


def test_two_beams_side_by_side_are_two():
    lines = faces((0, 0), (5, 0), .2) + faces((0, .5), (5, .5), .2)
    out, _left = structure_in.beams_of(lines, [], .4, 3.0)
    assert sorted(b.a[1] for b in out) == [0, .5]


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
    assert structure_in.told(step) == {"columns": 6, "beams": 6, "slabs": 1,
                                       "there": 0}
    assert not h.codes()
    s = h.now()
    assert len(s.stacks) == 6 and len(s.panels) == 3
    tried(s)                              # every load comes out below
    # Once more, all is there.
    step = structure_in.put(h.scene, found)
    h.run(step)
    assert structure_in.told(step) == {"columns": 0, "beams": 0, "slabs": 0,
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
    assert found.left == ["1 × walls"] and not found.notes
    (steel,) = [b for b in found.beams if isinstance(b.size, Profile)]
    assert steel.size.steel and steel.size.name.startswith("I 300")
    # Into a project with the ground alone.
    new = House(lambda link, level: {}, (0,))
    step = structure_in.put(new.scene, found)
    new.run(step)
    assert structure_in.told(step) == {"columns": 12, "beams": 13,
                                       "slabs": 2, "there": 0}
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

# SPDX-License-Identifier: GPL-3.0-or-later
"""The surveyor's work (core/site_studies/survey.py), against sums done by
hand."""
from __future__ import annotations

import math

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core import civil, roads
from core import site_studies as studies
from core.site_studies import survey
from core.site_studies.commands import AddStudyCommand, EditStudyCommand
from tests.test_roads import _add, _hill, _model


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def _study(history, terrain, kind, **values):
    command = AddStudyCommand(terrain, kind, **values)
    assert history.execute(command), (history.last_rejected,
                                      history.last_error)
    return command.group


def _table(terrain, group, n=0):
    return studies.made(terrain, group).tables[n].rows


def _n(text) -> float:
    return float(text.replace(",", "."))


@pytest.mark.parametrize("text", (
    "n;e;n;z;d\nA;500010,5;7000010;12,3;pole\nB;500030;7000020;13;",
    "A,500010.5,7000010,12.3,pole\nB,500030,7000020,13,",
    "A 500010.5 7000010 12.3 pole\nB 500030 7000020 13"))
def test_a_list_of_points_is_read_as_it_comes(text):
    rows = survey.read_rows(text)
    assert rows == [["A", 500010.5, 7000010.0, 12.3, "pole"],
                    ["B", 500030.0, 7000020.0, 13.0, ""]]
    _s, _h, terrain = _model()
    near, shift = survey.placed_rows(terrain, rows)
    assert shift is not None and 0 <= near[0][1] < 80
    assert near[1][1] - near[0][1] == pytest.approx(19.5)


def test_points_go_out_and_make_a_terrain():
    scene, history, terrain = _model(_hill)
    group = _study(history, terrain, "points", pts=[[10, 10], [50, 10],
                                                    [50, 50], [10, 50]])
    kind = studies.kind_of(group)
    rows = survey.read_rows(kind.write_points(terrain, group))
    assert [r[0] for r in rows] == ["P1", "P2", "P3", "P4"]
    assert rows[0][3] == pytest.approx(_hill(10, 10), abs=0.1)
    assert history.execute(kind._terrain(scene, terrain, group))
    made = scene.groups[-1]
    assert len(made.mesh.faces) == 2
    # Moved by hand, the point keeps its name; taken away, the rest too.
    values = kind.reshaped(studies.Ground(terrain), {
        **studies.data(group), "rows": rows}, [[12, 10], [50, 50], [10, 50]])
    assert [r[0] for r in values["rows"]] == ["P2", "P3", "P4"]


def test_a_traverse_closes_by_the_compass_rule():
    _s, history, terrain = _model()
    group = _study(history, terrain, "traverse", pts=[[20, 10]],
                   mode="bearings", legs="N 90 00 00 E 30.00 A\n"
                   "N 0 00 00 E 30.00 B\nS 90 00 00 W 30.00 C\n"
                   "S 0 00 00 E 29.88 D")
    rows = _table(terrain, group)
    whole, missed = 119.88, 0.12
    for row, gone in zip(rows, (30, 60, 90, whole)):
        assert _n(row[6]) - _n(row[4]) == pytest.approx(
            -missed * gone / whole, abs=2e-3)
    assert _n(rows[-1][6]) == pytest.approx(10, abs=1e-3)
    facts = dict((f[0], f[1]) for f in studies.made(terrain, group).facts)
    assert "1 : 999" in facts.values()


def test_a_field_book_is_reduced_and_put_right():
    _s, history, terrain = _model()
    # P is seen from both stations: 5 mm short from the second.
    a, b, p = (10.0, 10.0), (50.0, 10.0), (30.0, 40.0)

    def azimuth(q, r):
        return math.degrees(math.atan2(r[0] - q[0], r[1] - q[1])) % 360
    one = (azimuth(a, p) - azimuth(a, b)) % 360
    two = (azimuth(b, p) - azimuth(b, a)) % 360
    far = math.dist(a, p)
    text = (f"point,A,{a[1]},{a[0]},0\npoint,B,{b[1]},{b[0]},0\n"
            f"A,B,B,0,90,40,0,\nA,B,P,{one:.6f},90,{far:.4f},0,tree\n"
            f"B,A,A,0,90,40,0,\nB,A,P,{two:.6f},90,{far - 0.005:.4f},0,tree")
    group = _study(history, terrain, "fieldbook", text=text, sd_angle=60.0)
    out = studies.made(terrain, group)
    row = next(r for r in out.tables[0].rows if r[0] == "P")
    assert (_n(row[1]), _n(row[2])) == pytest.approx(p, abs=0.005)
    assert _n(row[1]) > 30.0005           # drawn towards the short distance
    assert len(out.tables) == 2


def test_what_was_built_is_checked_against_the_road():
    _s, history, terrain = _model()
    _add(history, terrain, [(10, 30, 0), (70, 30, 0)],
         pvis=[[0, 1, 0], [60, 1, 0]], given=True)
    group = _study(history, terrain, "asbuilt", against="road", rows=[
        ["a", 20, 30.01, 1.005, ""], ["b", 40, 30.20, 1.0, ""],
        ["c", 50, 30, 1.05, ""], ["d", 60, 30, None, ""]])
    got = [r[5] for r in _table(terrain, group)]
    from core.i18n import tr
    assert got == [tr("Approved"), tr("Not approved"), tr("Not approved"), tr("Not told")]
    assert history.execute(EditStudyCommand(terrain, group, side=0.3,
                                            high=0.1))
    assert [r[5] for r in _table(terrain, group)][:3] == [tr("Approved")] * 3


def test_points_by_calculation():
    def found(how, **values):
        got = civil.call("cogo", how=how, **{"a": [0, 0], **values})
        return [p[:2] for p in got.get("points") or []]
    assert found("polar", az=30, d=10) == [pytest.approx(
        [5, 5 * math.sqrt(3)])]
    assert found("turned", b=[0, 10], angle=90, d=7) == [
        pytest.approx([7, 0], abs=1e-9)]
    assert found("directions", az=45, b=[10, 0], az2=315) == [
        pytest.approx([5, 5])]
    assert found("distances", b=[6, 0], d=5, d2=5) == [
        pytest.approx([3, 4]), pytest.approx([3, -4])]
    assert found("between", b=[10, 0], spacing=4) == [
        pytest.approx([4, 0]), pytest.approx([8, 0])]


@pytest.mark.parametrize("method", [m for m, _w in survey.METHODS
                                    if m != "krigerr"])
def test_a_surface_by_a_method_keeps_an_even_slope(method):
    _s, _h, terrain = _model()
    points = [[x, y, 0.1 * x] for x in range(0, 61, 10)
              for y in range(0, 41, 10)]
    group = survey.terrain_through(terrain, points, "T", {
        "method": method, "step": 5.0}).group
    miss = [abs(v.position.z() - 0.1 * v.position.x())
            for v in group.mesh.vertices]
    exact = method in ("natural", "polyreg", "localpoly")
    assert max(miss) < (0.02 if exact else 1.01)
    assert len(group.mesh.vertices) == 13 * 9


def test_round_contours_keep_their_height():
    from core import terrain_contours as tc
    from core.terrain_sculpt import Ground
    _s, _h, terrain = _model(_hill)
    ground = Ground(terrain.mesh, None)
    ends, level = tc.curves(ground.points, ground.tris, 0.5, "strong")
    flat, plain = tc.lines(ground.points, ground.tris, 0.5)
    assert set(level) == set(plain) and len(ends) > len(flat)
    assert np.abs(ends[:, :, 2] - (level * 0.5)[:, None]).max() < 0.25 * 0.5 \
        + tc.HAIR


def test_the_description_of_a_lot():
    from core.lots import AddBlockCommand
    from views.survey_dialogs import deeds
    _s, history, terrain = _model()
    command = AddBlockCommand(terrain, [(10, 10), (40, 10), (40, 35),
                                        (10, 35)], front=10, deep=25)
    assert history.execute(command)
    text = deeds(terrain, command.group)
    assert text.count("250") >= 2 and "25.00" in text and "10.00" in text
    assert roads.roads_of(terrain) == []


def test_the_levels_of_a_drawing(tmp_path):
    import ezdxf
    from views.survey_dialogs import levels_of_dxf
    drawing = ezdxf.new()
    space = drawing.modelspace()
    space.add_text("104.37", dxfattribs={"insert": (10, 20)})
    space.add_text("LOT 12", dxfattribs={"insert": (30, 20)})
    space.add_mtext("+105,20", dxfattribs={"insert": (40, 25)})
    path = tmp_path / "levels.dxf"
    drawing.saveas(path)
    rows = levels_of_dxf(path)
    assert [r[3] for r in rows] == pytest.approx([104.37, 105.20])

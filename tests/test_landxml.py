# SPDX-License-Identifier: GPL-3.0-or-later
"""LandXML in and out (formats/landxml.py) and breaklines
(core/breaklines.py)."""
from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import QApplication

from core import roads
from core import terrain_platform as tp
from core.breaklines import BreaklineCommand, chains
from core.history import History
from core.scene import Scene
from formats import landxml
from tests.test_roads import _add, _hill, _model


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def _back(path):
    scene = Scene()
    return scene, landxml.bring(scene, History(scene), path)


def test_a_terrain_and_its_road_go_and_come_back(tmp_path):
    scene, history, terrain = _model(_hill)
    road = _add(history, terrain, [(10, 12, 0), (40, 20, 12), (70, 45, 0)])
    assert history.execute(roads.EditRoadCommand(terrain, road, pvis=[
        [0, 1.0, 0], [30, 2.0, 10], [roads.length_of(roads.data(road)),
                                     1.5, 0]]))
    assert landxml.save(scene, tmp_path / "a.xml") == 1
    _other, got = _back(tmp_path / "a.xml")
    natural, as_built = got["terrains"]
    assert got["roads"] == 1
    back, = roads.roads_of(natural)
    was, now = roads.data(road), roads.data(back)
    assert np.allclose(was["pis"], now["pis"], atol=1e-3)
    assert np.allclose(was["pvis"], now["pvis"], atol=1e-3)
    assert roads._plan_area(roads.bare(natural)).sum() == pytest.approx(
        4800, rel=1e-6)
    assert len(as_built.mesh.faces) > len(roads.bare(natural))


def test_survey_coordinates_come_near_the_origin_and_go_back(tmp_path):
    text = """<?xml version="1.0"?>
<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2" version="1.2">
<Units><Metric linearUnit="meter" areaUnit="squareMeter"
 volumeUnit="cubicMeter" temperatureUnit="celsius" pressureUnit="HPA"/></Units>
<Surfaces><Surface name="Lote"><Definition surfType="TIN"><Pnts>
<P id="1">7400000 500000 780</P><P id="2">7400000 500020 781</P>
<P id="3">7400030 500020 783</P><P id="4">7400030 500000 782</P></Pnts>
<Faces><F>1 2 3</F><F>1 3 4</F></Faces></Definition></Surface></Surfaces>
</LandXML>"""
    (tmp_path / "s.xml").write_text(text, encoding="utf-8")
    scene, got = _back(tmp_path / "s.xml")
    terrain, = got["terrains"]
    points = np.array([v.position.toTuple() for v in terrain.mesh.vertices])
    assert points.min(0).tolist() == [0, 0, 780]
    assert points.max(0).tolist() == [20, 30, 783]
    assert all(f.normal().z() > 0 for f in terrain.mesh.faces)
    landxml.save(scene, tmp_path / "t.xml")
    again = landxml.read(tmp_path / "t.xml")["surfaces"][0]["pts"]
    assert min(p["x"] for p in again) == pytest.approx(500000)
    assert min(p["y"] for p in again) == pytest.approx(7400000)


def test_a_file_with_no_ground_says_so(tmp_path):
    (tmp_path / "v.xml").write_text("<LandXML/>", encoding="utf-8")
    with pytest.raises(landxml.LandXmlError):
        _back(tmp_path / "v.xml")


def test_the_ground_goes_to_a_breakline_and_the_road_with_it():
    _s, history, terrain = _model()
    road = _add(history, terrain, [(5, 20, 0), (75, 20, 0)])
    line = [(5.0, 45.0, 1.0), (75.0, 45.0, 2.0)]
    command = BreaklineCommand(terrain, [line])
    assert history.execute(command) and command.result
    assert tp.ground_z(terrain, 40, 45) == pytest.approx(1.5, abs=1e-3)
    on = [v.position.z() for v in terrain.mesh.vertices
          if abs(v.position.y() - 45) < 1e-3 and 5 <= v.position.x() <= 75]
    assert min(on) == pytest.approx(1.0, abs=1e-3)
    assert max(on) == pytest.approx(2.0, abs=1e-3)
    assert road.mesh.faces and tp.has_base(terrain)
    history.undo()
    assert tp.ground_z(terrain, 40, 45) == pytest.approx(0)


def test_edges_make_lines_end_to_end():
    a, b, c, d = (0, 0, 0), (1, 0, 0), (2, 0, 1), (5, 5, 0)
    lines = chains([(b, c), (a, b), (d, (6, 5, 0))])
    assert sorted(len(line) for line in lines) == [2, 3]
    long = max(lines, key=len)
    assert long in ([a, b, c], [c, b, a])


def test_a_terrain_of_points_keeps_to_the_lines_selected_with_them():
    from types import SimpleNamespace

    from core.mesh import Mesh
    from tools.terrain import TerrainFromPointsTool
    mesh = Mesh()
    ridge = mesh.add_edge(QVector3D(0, 5, 3), QVector3D(20, 5.5, 3))
    others = [mesh.add_edge(QVector3D(0, y, 0), QVector3D(20, y, 0))
              for y in (0, 11)]
    tool = TerrainFromPointsTool()
    source = tool.source(SimpleNamespace(selection=[ridge, *others]))
    points, tris = tool.make(source)
    ends = {k for k, p in enumerate(points) if p.z() == 3}
    assert any(ends <= set(t) for t in tris)

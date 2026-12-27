# SPDX-License-Identifier: GPL-3.0-or-later
"""The actions of the Topography tab that bring files and drive roads."""
from __future__ import annotations

import numpy as np
import pytest

from core import roads
from core import site_studies as studies
from georef import maplayer
from tests.test_roads import _add
from tests.test_site_checks import _epw
from tests.test_site_maps import _osm, _site
from views import site_dialogs


@pytest.fixture(scope="module")
def window():
    from PySide6.QtWidgets import QApplication

    from views.main_window import MainWindow
    _app = QApplication.instance() or QApplication([])
    w = MainWindow()
    yield w
    w.viewport.scene.version_saved = w.viewport.scene.version
    w.deleteLater()


@pytest.fixture
def site(window):
    from tests.test_roads import _model
    from georef.datum import SceneDatum
    scene = window.viewport.scene
    before = list(scene.groups)
    _s, _h, terrain = _model(lambda x, y: x / 30, 120, 90, 6.0)
    scene.groups.append(terrain)
    scene.georef = SceneDatum(-23.6, -46.6, 750.0)
    scene.select([])
    yield window, terrain
    window._activate_tool("select")
    scene.groups[:] = before
    scene.select([])


def _pick(monkeypatch, path):
    monkeypatch.setattr(site_dialogs.file_dialogs, "getOpenFileName",
                        lambda *a, **k: (str(path), ""))


def test_every_action_of_the_tab_has_what_it_calls(window):
    from views.site_actions import ACTIONS, SiteActions
    assert all(hasattr(SiteActions, "_" + key) for key in ACTIONS)


def test_the_weather_goes_in_the_terrain(site, tmp_path, monkeypatch):
    window, terrain = site
    path = tmp_path / "town.epw"
    path.write_text(_epw())
    _pick(monkeypatch, path)
    site_dialogs.import_weather(window)
    assert terrain.ext["weather"]["name"] == "Town BRA"


def test_a_map_is_laid_on_the_terrain(site, tmp_path, monkeypatch):
    window, terrain = site
    scene = window.viewport.scene
    spots = [scene.georef.local_to_geodetic(p)[:2] for p in _corners(
        terrain, [(20, 20), (50, 20), (50, 50)])]
    path = tmp_path / "zones.kml"
    where = " ".join(f"{lon},{lat},0" for lat, lon in [*spots, spots[0]])
    path.write_text(
        "<kml><Placemark><name>Z1</name><ExtendedData><Data name='USE'>"
        "<value>green</value></Data></ExtendedData><Polygon>"
        "<outerBoundaryIs><LinearRing><coordinates>" + where +
        "</coordinates></LinearRing></outerBoundaryIs></Polygon>"
        "</Placemark></kml>")
    _pick(monkeypatch, path)
    site_dialogs.import_map(window)
    (group,) = studies.studies_of(terrain)
    out = studies.made(terrain, group)
    assert out.tables[0].rows == [["Z1", "green"]]


def _corners(terrain, spots):
    from tools.road import world
    return [world(terrain, x, y, 0) for x, y in spots]


def test_the_surroundings_are_laid_in_one_step(site):
    window, terrain = site
    got = maplayer.answer(_osm(window.viewport.scene, terrain))
    assert site_dialogs.put_surroundings(window, terrain, got) == 2
    assert len(studies.studies_of(terrain)) == 2
    window.viewport.history.undo()
    assert not studies.studies_of(terrain)


def test_driving_goes_down_the_lane_and_leaves_the_view_as_it_was(site):
    from tools.drive import drive
    window, terrain = site
    history, camera = window.viewport.history, window.viewport.camera
    _add(history, terrain, [[10, 45, 0], [110, 45, 0]])
    was = camera.yaw, camera.pitch, camera.distance
    assert drive(window)
    tool = window._tools["drive"]
    tool._timer.stop()
    first = np.array(camera.eye().toTuple())
    tool.going, tool.speed = True, 36.0
    tool._last -= 0.1                                  # a tenth of a second
    tool.tick()
    now = np.array(camera.eye().toTuple())
    assert 1.0 <= np.hypot(*(now - first)[:2]) <= 2.1
    d = roads.data(roads.roads_of(terrain)[0])
    top = studies.Ground(terrain).heights([[10, 45]])[0]
    from tools.road import world
    assert first[2] == pytest.approx(world(terrain, 0, 0, top).z() + 1.2,
                                     abs=0.05)
    assert first[1] == pytest.approx(world(terrain, 0, 45, 0).y()
                                     - d["width"] / 4, abs=0.01)
    window._activate_tool("select")
    assert (camera.yaw, camera.pitch, camera.distance) == was

# SPDX-License-Identifier: GPL-3.0-or-later
"""Roads laid in a terrain (core/roads.py) with CivilCraft's calculations
(core/civil.py): what is built, what it moves and what it leaves alone."""
from __future__ import annotations

import math

import numpy as np
import pytest
import shapely
from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import QApplication

from core import civil, roads
from core import terrain_platform as tp
from core.history import History
from core.scene import Scene
from core.terrain_mesh import grid_terrain, terrain_group


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def _model(height=lambda x, y: 0.0, wide=80, deep=60, cell=4.0):
    scene = Scene()
    history = History(scene)
    points, tris = grid_terrain(QVector3D(0, 0, 0), QVector3D(wide, deep, 0),
                                cell)
    points = [QVector3D(p.x(), p.y(), height(p.x(), p.y())) for p in points]
    terrain = terrain_group(points, tris)
    scene.groups.append(terrain)
    return scene, history, terrain


def _hill(x, y):
    return 2.0 * math.sin(x / 20) + math.cos(y / 15)


def _add(history, terrain, pis, **values):
    command = roads.AddRoadCommand(terrain, pis, **values)
    assert history.execute(command), (history.last_rejected,
                                      history.last_error)
    return command.group


def _area(tris):
    return float(roads._plan_area(tris).sum())


def _heights(tris):
    return tris[:, :, 2]


def test_a_road_on_level_ground_has_its_parts_at_their_widths():
    _s, history, terrain = _model()
    road = _add(history, terrain, [(10, 30, 0), (70, 30, 0)], width=6.0)
    area: dict = {}
    from core.site_lay import triangles_of
    tris, face = triangles_of(road.mesh)
    for size, k in zip(roads._plan_area(tris), face):
        part = road.mesh.faces[k].attrs[roads.KEY]
        area[part] = area.get(part, 0.0) + size
    assert area["lane"] == pytest.approx(60 * 6.0, abs=0.1)
    assert area["walk"] == pytest.approx(60 * 2 * 2.0, abs=0.1)
    assert area["gutter"] == pytest.approx(60 * 2 * 0.3, abs=0.2)
    # Straight from the ground at one end to the ground at the other.
    assert [p[1] for p in roads.data(road)["pvis"]] == [0, 0]


@pytest.mark.parametrize("lines", (
    [[(8, 12, 0), (40, 20, 12), (72, 50, 0)]],
    [[(8, 12, 0), (40, 20, 12), (72, 50, 0)], [(30, 52, 0), (36, 19, 0)]],
    [[(5, 30, 0), (75, 30, 0)], [(40, 5, 0), (40, 55, 0)]]))
def test_the_ground_is_covered_whole_and_once(lines):
    _s, history, terrain = _model(_hill)
    for pis in lines:
        _add(history, terrain, pis)
    tris, _owner = roads.built(terrain)
    assert _area(tris) == pytest.approx(80 * 60, abs=0.05)
    whole = shapely.union_all(shapely.polygons(tris[:, :, :2]),
                              grid_size=1e-5)
    left = shapely.box(0, 0, 80, 60).difference(whole.buffer(1e-4))
    assert left.area < 0.01


def test_what_the_road_does_not_reach_stays_as_it_was_painted():
    _s, history, terrain = _model(_hill)
    far = [f for f in terrain.mesh.faces if f.centroid().y() > 50]
    for f in far:
        f.attrs.update({"color": [1.0, 0.0, 0.0], "mat": "Clay"})
    _add(history, terrain, [(10, 12, 0), (70, 12, 0)])
    painted = [f for f in terrain.mesh.faces
               if (f.attrs or {}).get("mat") == "Clay"]
    assert len(painted) == len(far)
    history.undo()
    assert len(terrain.mesh.faces) == 600 and not terrain.children


def test_the_levels_move_the_earth_there_is_between_road_and_ground():
    _s, history, terrain = _model()
    road = _add(history, terrain, [(10, 30, 0), (70, 30, 0)], width=6.0,
                left=False, right=False, fall=0.0, cut=1.0, fill=1.0)
    assert history.execute(roads.EditRoadCommand(
        terrain, road, pvis=[[0, -1.0, 0], [60, -1.0, 0]]))
    got = roads.volumes(terrain)[road.uid]
    # A trench one metre deep, six wide at its foot and eight at its top.
    assert got["cut"] == pytest.approx(60 * 7.0, rel=0.005)
    assert got["fill"] == pytest.approx(0, abs=0.01)
    assert got["maxCut"] == pytest.approx(1.0, abs=1e-3)
    assert history.execute(roads.EditRoadCommand(terrain, road, thick=0.5))
    boxed = roads.volumes(terrain)[road.uid]["cut"]
    assert boxed == pytest.approx(60 * (7.0 + 3.0), rel=0.005)


def test_a_road_moved_takes_its_line_and_is_laid_there():
    from core.history import MoveGroupCommand
    _s, history, terrain = _model(_hill)
    road = _add(history, terrain, [(10, 12, 0), (60, 12, 0)])
    assert history.execute(MoveGroupCommand(road, QVector3D(5, 20, 0)))
    assert [p[:2] for p in roads.data(road)["pis"]] == [
        [pytest.approx(15), pytest.approx(32)],
        [pytest.approx(65), pytest.approx(32)]]
    assert road.xform.isIdentity()
    history.undo()
    assert roads.data(road)["pis"][0][:2] == [10, 12]


def test_a_side_road_ends_level_with_the_one_it_joins():
    _s, history, terrain = _model(_hill)
    main = _add(history, terrain, [(5, 15, 0), (75, 15, 0)])
    side = _add(history, terrain, [(40, 55, 0), (40, 15, 0)])
    key = roads.ground_key(terrain, works=True)
    across = civil.call("along", key=key, line=[(40, 25), (40, 15)])
    line = np.array([q for run in across["runs"] for q in run])
    # No step on the way in: the paving goes on from one to the other.
    steps = np.abs(np.diff(line[:, 1]) / np.maximum(np.diff(line[:, 0]),
                                                    1e-3))
    assert steps.max() < 0.2
    assert not side.ext[roads.KEY]["problems"]
    assert not main.ext[roads.KEY]["problems"]


def test_a_bend_too_tight_is_refused_in_words():
    scene, history, terrain = _model()
    assert not history.execute(roads.AddRoadCommand(
        terrain, [(10, 10, 0), (20, 10, 50), (20, 20, 0)]))
    assert history.last_rejected
    assert not terrain.children and not tp.has_base(terrain)


def test_a_saved_road_is_the_same_road(tmp_path):
    from formats import igz
    scene, history, terrain = _model(_hill)
    road = _add(history, terrain, [(10, 12, 0), (60, 40, 0)])
    for f in road.mesh.faces:
        if f.attrs[roads.KEY] == "walk":
            f.attrs.update({"color": [0.0, 0.0, 1.0], "mat": "Blue"})
            f.attrs.pop("texture", None)
    before = roads.volumes(terrain)[road.uid]
    igz.save_scene(scene, tmp_path / "a.igz")
    other = Scene()
    igz.load_into(other, tmp_path / "a.igz")
    terrain = next(g for g in other.groups if roads.roads_of(g))
    road, = roads.roads_of(terrain)
    after = roads.volumes(terrain)[road.uid]
    assert after["cut"] == pytest.approx(before["cut"], rel=1e-3)
    assert after["fill"] == pytest.approx(before["fill"], rel=1e-3)
    history = History(other)
    assert history.execute(roads.EditRoadCommand(terrain, road, width=8.0))
    assert {f.attrs["mat"] for f in road.mesh.faces
            if f.attrs[roads.KEY] == "walk"} == {"Blue"}


def test_stations_read_as_they_are_staked():
    assert roads.station_text(0) in ("0 + 0.00", "0 + 0,00")
    assert roads.station_text(107.5).startswith("5 + 7")


def _bars(road):
    """The crosswalks' and the lines' faces of a road, in plan."""
    from core import road_marks
    return [np.array([p.toTuple() for p in f.vertices])
            for f in road_marks.group_in(road).mesh.faces]


def test_a_crosswalk_is_square_to_the_road_in_a_bend_too():
    _s, history, terrain = _model()
    road = _add(history, terrain, [(10, 10, 0), (45, 14, 20), (70, 50, 0)],
                line="none", walks=[38.0])
    (_x, _y, way), = civil.call("pointAt", road=roads.asked(
        "r", roads.data(road)), stas=[38.0])
    bars = _bars(road)
    assert bars
    along = np.array((math.cos(way), math.sin(way)))
    for bar in bars:
        sides = np.roll(bar, -1, 0)[:, :2] - bar[:, :2]
        sides /= np.linalg.norm(sides, axis=1)[:, None]
        # Each triangle is half of a rectangle that stands along the road.
        turned = np.abs(sides @ along)
        assert turned.max() == pytest.approx(1, abs=1e-4)
        assert turned.min() == pytest.approx(0, abs=1e-4)
    assert history.execute(roads.EditRoadCommand(terrain, road, walks=[]))
    assert not _bars(road)


def test_the_line_in_the_middle_stops_at_the_corners():
    _s, history, terrain = _model()
    main = _add(history, terrain, [(5, 20, 0), (75, 20, 0)], line="solid",
                corner_walks=False)
    def painted():
        return sum(roads._plan_area(np.array([b]))[0] for b in _bars(main))
    whole = painted()
    assert whole == pytest.approx(70 * 0.12, rel=0.01)
    _add(history, terrain, [(40, 55, 0), (40, 20, 0)], corner_walks=False)
    assert painted() < whole - 7 * 0.12


def test_a_corner_near_the_end_of_a_road_stops_where_the_road_does():
    _s, history, terrain = _model()
    _add(history, terrain, [(5, 45, 0), (75, 45, 0)])
    # It crosses and ends eleven metres on: the corners do not all fit.
    _add(history, terrain, [(40, 5, 0), (40, 55, 0)], radius=8.0)
    far = max(v.position.y() for r in roads.roads_of(terrain)
              for v in r.mesh.vertices)
    assert far == pytest.approx(55, abs=1e-3)


def test_undo_takes_the_paint_back_too():
    _s, history, terrain = _model()
    road = _add(history, terrain, [(5, 20, 0), (75, 20, 0)])
    before = len(_bars(road))
    assert history.execute(roads.EditRoadCommand(terrain, road, line="none"))
    assert not _bars(road)
    history.undo()
    assert len(_bars(road)) == before


def test_a_road_is_shown_at_the_level_it_is_laid_at_where_it_meets_another():
    _s, history, terrain = _model(_hill)
    main = _add(history, terrain, [(5, 20, 0), (75, 20, 0)])
    side = _add(history, terrain, [(40, 5, 0), (40, 55, 0)])
    assert history.execute(roads.EditRoadCommand(
        terrain, side, pvis=[[0, 0.0, 0], [50, 0.0, 0]]))
    levels = roads.levels(roads.data(side))
    (sta, z, _l, met), = [p for p in levels if p[3]]
    assert met == main.uid and sta == pytest.approx(15, abs=1e-6)
    line = np.array(civil.call("profile", key=roads.ground_key(terrain),
                               road=roads.asked("r", roads.data(main)))[
                                   "design"])
    assert z == pytest.approx(np.interp(35, *line.T), abs=1e-3)
    # What the profile says is what stands there.
    high, = civil.call("heights", key=roads.ground_key(terrain, works=True),
                       at=[(40, 20)])
    assert high == pytest.approx(z, abs=0.02)
    # Its own levels are still the ones it was given.
    assert roads.data(side)["pvis"] == [[0, 0.0, 0], [50, 0.0, 0]]
    terrain_level = roads.EditRoadCommand(terrain, main, pvis=[
        [0, 3.0, 0], [70, 3.0, 0]])
    assert history.execute(terrain_level)
    assert [p[1] for p in roads.levels(roads.data(side)) if p[3]] == [
        pytest.approx(3.0)]


def test_the_sheets_of_a_road_are_a_pdf_of_its_plan_and_its_sections(
        tmp_path):
    from core import road_sheets
    _s, history, terrain = _model(_hill)
    road = _add(history, terrain, [(5, 20, 0), (75, 40, 0)])
    made = road_sheets.sheets(terrain, road, "a4", 200, 5, "Rua A")
    assert len(made["sheets"]) >= 3         # two stretches and the sections
    count = road_sheets.write(tmp_path / "r.pdf", made)
    data = (tmp_path / "r.pdf").read_bytes()
    assert data.startswith(b"%PDF") and data.count(b"/Type /Page\n") in (
        0, count) and count == len(made["sheets"])
    assert road_sheets.said("est. 0+107.50 sq m") in (
        "est. 5 + 7.50 m²", "est. 5 + 7,50 m²")

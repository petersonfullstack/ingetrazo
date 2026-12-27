# SPDX-License-Identifier: GPL-3.0-or-later
"""Railways, power lines, buried services, radio, solar fields, pits and soils
(core/site_studies/other.py), and the files for maps, against sums done by
hand and known answers."""
from __future__ import annotations

import json
import math

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core import civil, roads
from core import site_studies as studies
from core.site_studies.commands import AddStudyCommand
from core.site_studies.slices import safety, worst
from tests.test_roads import _add, _model


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def _more(history, terrain, kind, **values):
    command = AddStudyCommand(terrain, kind, **values)
    assert history.execute(command), (history.last_rejected,
                                      history.last_error)
    return command.group, studies.made(terrain, command.group)


def _made(kind, ground=lambda x, y: 0.0, cell=4.0, **values):
    _s, history, terrain = _model(ground, 120, 90, cell)
    return (*_more(history, terrain, kind, **values), history, terrain)


def _n(text) -> float:
    return float(str(text).split()[0].replace(",", "."))


def test_a_railway_is_laid_with_its_sleepers():
    group, out, _h, terrain = _made("railway", pts=[[10, 45], [110, 45]],
                                    up=0.8, every=0.5)
    assert out.facts[0][1] == pytest.approx(100)
    assert int(out.facts[1][1]) == 201
    assert out.facts[2][1] == pytest.approx(200, abs=0.01)
    assert not out.notes
    got = roads.volumes(terrain)[group.uid]
    assert got["fill"] > 0 and got["cut"] == pytest.approx(0, abs=1e-6)
    top = max(v.position.z() for v in group.mesh.vertices)
    assert top == pytest.approx(0.8, abs=1e-3)          # the head of the rail


def test_the_cant_of_a_bend_balances_the_speed():
    _g, out, _h, _t = _made(
        "railway", pts=[[5, 10], [60, 10], [100, 60]], radius=60.0,
        ease=10.0, speed=20.0, gauge="1000")
    (bend,) = out.tables[0].rows
    radius = _n(bend[1])
    even = 1070 * (20 / 3.6) ** 2 / (9.81 * radius)
    assert _n(bend[3]) == pytest.approx(even, rel=0.02)
    assert _n(bend[2]) == pytest.approx(even, abs=1.0)


def test_the_wires_sag_as_a_parabola():
    _g, out, _h, _t = _made("powerline", pts=[[10, 45], [110, 45]],
                            span=50.0, pole=9.0, clear=8.5)
    rows = out.tables[0].rows
    assert len(rows) == 2
    wire = next(w for w in civil.call("conductors")
                if w["key"] == "s-aluminium-steel-26-7-3-0-mm")
    pull = 0.18 * wire["rts_N"]
    sag = wire["mass_kg_m"] * 9.80665 * 50 ** 2 / (8 * pull)
    assert _n(rows[0][2]) == pytest.approx(sag, abs=0.02)
    assert _n(rows[0][4]) == pytest.approx(9.0 - _n(rows[0][3]), abs=0.02)
    assert len(out.notes) == (2 if _n(rows[0][4]) < 8.5 else 0)


def test_two_services_that_pass_too_close():
    _g, _out, history, terrain = _made(
        "service", pts=[[60, 10], [60, 80]], deep=0.9, size=200,
        service="water")
    _group, out = _more(history, terrain, "service", pts=[[10, 45],
                                                          [110, 45]],
                        deep=0.7, size=100, room=0.15, bed=0.1)
    assert _n(out.facts[3][1]) == pytest.approx(100 * 0.4 * 0.9, rel=1e-3)
    (row,) = out.tables[0].rows
    assert _n(row[1]) == pytest.approx(60) and _n(row[2]) == pytest.approx(45)
    assert _n(row[3]) == pytest.approx(0.1, abs=1e-6)
    assert out.notes


def test_a_hill_stands_in_the_way_of_a_radio_link():
    def hill(x, y):
        return 30 * math.exp(-((x - 60) / 12) ** 2)
    pts = [[5, 45], [115, 45]]
    _g, clear, _h, _t = _made("radiolink", pts=pts, a=10.0, b=10.0)
    long = 110.0
    loss = 20 * math.log10(long / 1000) + 20 * math.log10(5800) + 32.44
    assert _n(clear.facts[3][1]) == pytest.approx(
        25 + 23 + 23 - 2 - loss, abs=0.1)
    assert not clear.notes
    _g, shut, _h, _t = _made("radiolink", hill, pts=pts, a=10.0, b=10.0)
    assert shut.notes


def test_a_mast_covers_what_it_sees():
    def wall(x, y):
        return 40.0 if 70 < x < 78 else 0.0
    _g, free, _h, _t = _made("radiocover", pts=[[60, 45]], reach=50.0,
                             ear=-45.0)
    _g, shut, _h, _t = _made("radiocover", wall, pts=[[60, 45]], reach=50.0,
                             ear=-45.0)
    assert free.facts[0][1] > shut.facts[0][1]


def test_the_rows_of_a_solar_field_clear_their_shade():
    _g, out, _h, _t = _made(
        "solarfield", pts=[[10, 10], [110, 10], [110, 80], [10, 80]],
        lat=-23.5, tilt=22.0, stack=2, long=2.0, row=10, wide=1.0,
        watts=500.0, hours=0.0)
    tables = int(out.facts[0][1])
    assert int(out.facts[1][1]) == tables * 20
    assert _n(out.facts[2][1]) == pytest.approx(tables * 20 * 0.5)
    slant, tilt = 2 * 2.0 + 0.02, math.radians(22)
    noon = math.radians(90 - 23.5 - 23.44)           # the sun in June
    pitch = slant * (math.cos(tilt) + math.sin(tilt) / math.tan(noon))
    assert out.facts[5][1] == pytest.approx(pitch, abs=0.15)


def test_a_pit_comes_out_as_its_benches_say():
    group, out, _h, terrain = _made(
        "pit", lambda x, y: 0.0, pts=[[20, 15], [100, 15], [100, 75],
                                      [20, 75]], benches=2, high=5.0,
        face=60.0, berm=4.0, road=0.0)
    inward, whole, a = 5 / math.tan(math.radians(60)), 0.0, (80.0, 60.0)
    for _k in range(2):
        b = tuple(s - 2 * inward for s in a)
        whole += 5 / 6 * (a[0] * a[1] + b[0] * b[1] + (a[0] + b[0])
                          * (a[1] + b[1]))
        a = tuple(s - 8 for s in b)
    assert roads.volumes(terrain)[group.uid]["cut"] == pytest.approx(
        whole, rel=1e-3)
    assert _n(out.facts[1][1]) == pytest.approx(whole, rel=0.002)
    flat = math.degrees(math.atan2(10, 2 * inward + 4))
    assert out.facts[4][1] == pytest.approx(flat, abs=0.01)


def test_the_safety_of_a_slope_as_published():
    # Taylor: clay without friction at 45°, a circle through the toe:
    # N = c / (γ H F) = 0.170.
    ground = [[0, 20], [30, 20], [40, 10], [80, 10]]
    clay = [{"from": 0, "gamma": 20.0, "c": 34.0, "phi": 0.0}]
    assert worst(ground, clay, 9.0)["fs"] == pytest.approx(1.0, abs=0.02)
    # The same circle by CivilCraft's own code.
    soil = [{"from": 0, "gamma": 20.0, "c": 20.0, "phi": 10.0}]
    circle = [38.13, 21.96, 12.1]
    mine = safety(ground, soil, [circle], slices=80, steps=800)
    his = civil.call("slip", ground=ground, circle=circle, floor=0.0,
                     layers=[{"name": "", "gamma": 20.0, "c": 20.0,
                              "phi": 10.0, "top": [
                                  {"x": x, "z": z} for x, z in ground]}])
    assert float(mine[0][0]) == pytest.approx(his["fs"], rel=0.005)
    assert float(mine[1][0]) == pytest.approx(his["ordinary"], rel=0.01)


def test_a_slope_on_the_ground_is_told():
    def bank(x, y):
        return 10.0 + min(max((45 - y) * 0.5, -5), 5)
    _g, out, _h, _t = _made("slopesafety", bank, cell=3.0,
                            pts=[[60, 10], [60, 80]],
                            soils="30; Clay; 18; 25; 25")
    assert 1.8 < _n(out.facts[0][1]) < 4.0
    _g, wet, _h, _t = _made("slopesafety", bank, cell=3.0, water=0.5,
                            pts=[[60, 10], [60, 80]],
                            soils="30; Clay; 18; 25; 25")
    assert _n(wet.facts[0][1]) < _n(out.facts[0][1])


def test_a_clay_settles_by_its_log():
    _g, out, _h, _t = _made(
        "settlement", pts=[[40, 40], [80, 80]], load=50.0, deep=0.0,
        water=0.0, soils="2; Clay; 18; 0.3/0.9", most=1.0)
    # Under 40 m by 40 m the load arrives whole: 8 slices of 0.25 m.
    whole = sum(0.3 * 0.25 / 1.9 * math.log10((18 * z + 50) / (18 * z))
                for z in (np.arange(8) + 0.5) * 0.25)
    assert _n(out.facts[1][1]) == pytest.approx(whole * 1000, rel=0.01)


def test_the_soils_between_the_holes():
    _g, out, _h, _t = _made("borings", pts=[[20, 45], [100, 45]],
                            soils="2; A; 17; 5; 25\n6; B; 18; 10; 20",
                            other="F2=2", water=0.0)
    assert out.facts[1][1] == pytest.approx(6 + 12)
    second = next(s for s in out.plots[0].series if s[0] == "A")
    assert second[1][0][1] == pytest.approx(-2)
    assert second[1][-1][1] == pytest.approx(-4)


def test_a_strip_takes_from_the_lots():
    from core.lots import AddBlockCommand
    _s, history, terrain = _model(wide=120, deep=90)
    block = AddBlockCommand(terrain, [(20, 40), (60, 40), (60, 65),
                                      (20, 65)], front=10, deep=25)
    assert history.execute(block)
    _g, out = _more(history, terrain, "strip", pts=[[10, 35], [110, 35]],
                    left=15.0, right=5.0)
    assert _n(out.facts[1][1]) == pytest.approx(100 * 20, rel=1e-3)
    assert len(out.tables[0].rows) == 4
    assert all(_n(r[3]) == pytest.approx(100, abs=0.1)
               for r in out.tables[0].rows)


# ---- Maps -----------------------------------------------------------------------

def _site():
    from core.lots import AddBlockCommand
    from georef.datum import SceneDatum
    scene, history, terrain = _model(wide=120, deep=90)
    _add(history, terrain, [(10, 20, 0), (110, 20, 0)])
    assert history.execute(AddBlockCommand(terrain, [
        (20, 40), (60, 40), (60, 65), (20, 65)], front=10, deep=25))
    _more(history, terrain, "points", pts=[[80, 60], [90, 70]])
    scene.georef = SceneDatum(-23.55, -46.63, 760.0)
    return scene


def test_the_site_goes_to_a_shapefile_and_comes_back(tmp_path):
    from formats import shapefile, site_gis
    from georef.geoimport import load_features
    scene = _site()
    assert site_gis.save(scene, tmp_path / "site.shp") == 1 + 4 + 2
    from core.i18n import tr
    areas = tmp_path / f"site_{tr('areas')}.shp"
    lots = shapefile.read(areas)
    assert len(lots) == 4 and lots[0].kind == shapefile.AREA
    assert abs(shapefile._signed(lots[0].parts[0][:-1])) == pytest.approx(
        250, abs=0.01)
    assert lots[0].row["AREA"] == pytest.approx(250, abs=0.01)
    assert shapefile.projection(areas) == ("utm", 23, False)
    back = load_features(areas)
    spot = scene.georef.geodetic_to_local(*back[0].points[0])
    corners = {(20, 40), (30, 40), (30, 65), (20, 65)}
    assert min(math.dist((spot.x(), spot.y()), c) for c in corners) < 0.01


@pytest.mark.parametrize("name", ("site.kml", "site.geojson"))
def test_the_site_goes_to_a_map(tmp_path, name):
    from formats import site_gis
    from georef.geoimport import load_features
    scene = _site()
    path = tmp_path / name
    assert site_gis.save(scene, path) == 7
    found = load_features(path)
    assert sum(f.closed for f in found) == 4
    lat, lon = found[-1].points[0]
    assert lat == pytest.approx(-23.55, abs=0.002)
    assert lon == pytest.approx(-46.63, abs=0.002)
    if name.endswith("json"):
        rows = json.loads(path.read_text(encoding="utf-8"))["features"]
        assert {r["geometry"]["type"] for r in rows} == {
            "Point", "LineString", "Polygon"}


def test_a_site_nowhere_says_so(tmp_path):
    from formats import site_gis
    scene = _site()
    scene.georef = None
    with pytest.raises(site_gis.NoPlaceError):
        site_gis.save(scene, tmp_path / "site.kml")
    assert site_gis.save(scene, tmp_path / "site.shp") == 7


def test_an_object_rests_on_the_terrain():
    from PySide6.QtGui import QVector3D

    from core.group import Group
    from core.site_settle import settling
    scene, history, _terrain = _model(lambda x, y: x * 0.1)
    box = Group(name="Box")
    box.mesh.add_face([QVector3D(*p) for p in (
        (20, 20, 9), (30, 20, 9), (30, 30, 9), (20, 30, 9))])
    scene.groups.append(box)
    scene.select([box])
    assert history.execute(settling(scene))
    assert min(v.position.z() for v in box.mesh.vertices) == pytest.approx(
        3.0, abs=1e-4)
    scene.select([box])
    assert settling(scene) is None


def test_the_panels_are_put_in_series_on_their_inverters():
    _g, out, _h, _t = _made("solarfield", pts=[
        [10, 10], [110, 10], [110, 80], [10, 80]], inverter=100.0,
        volts=1100.0, coldest=0.0)
    (table,) = [t for t in out.tables if t.title == "Panels and inverters"]
    rows = dict(table.rows)
    series = int(rows["Panels in series"])
    cold = 49.5 * (1 + 0.0025 * 25)
    assert series == 20 or series * cold <= 1100 < (series + 1) * cold \
        or int(rows["Panels left over"]) == 0
    assert series * cold <= 1100

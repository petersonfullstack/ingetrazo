# SPDX-License-Identifier: GPL-3.0-or-later
"""Sight at a crossing, the parts of a road and its check, slopes out of a
line, lines through points, bearings, notes, ore, and the climate of a site,
against sums done by hand."""
from __future__ import annotations

import math

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core import roads, site_weather
from core import site_studies as studies
from tests.test_roads import _add, _model
from tests.test_site_other import _made, _more, _n


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def _fact(out, name):
    return next(v for n, v, _k in out.facts if n == name)


# ---- Sight ---------------------------------------------------------------------

def test_the_distance_a_driver_must_see():
    _g, out, _h, _t = _made("sight", pts=[[60, 5], [60, 10]], speed=20.0,
                            gap=7.5)
    assert out.facts[0][1] == pytest.approx(0.278 * 20 * 7.5)
    assert not out.notes and [r[3] for r in out.tables[0].rows] == [
        "100", "100"]


def test_a_building_at_the_corner_hides_the_cars():
    _s, history, terrain = _model(lambda x, y: 0.0, 120, 90, 4.0)
    _more(history, terrain, "mass", pts=[[40, 0], [57, 0], [57, 8], [40, 8]],
          floors=2)
    _g, out = _more(history, terrain, "sight", pts=[[60, 5], [60, 10]],
                    speed=20.0)
    left, right = out.tables[0].rows
    assert _n(left[2]) < _n(left[1]) and _n(left[3]) < 50
    assert right[3] == "100"
    assert len(out.notes) == 1


def test_a_hill_hides_the_cars_too():
    _g, out, _h, _t = _made(
        "sight", ground=lambda x, y: 3.0 * math.exp(
            -((x - 80) ** 2 + (y - 10) ** 2) / 40),
        cell=2.0, pts=[[60, 5], [60, 10]], speed=25.0)
    left, right = out.tables[0].rows
    assert left[3] == "100" and _n(right[3]) < 100


# ---- The parts of a road -----------------------------------------------------------

def test_the_parts_of_a_road_add_up_to_it():
    _s, history, terrain = _model(lambda x, y: 0.0, 160, 120, 4.0)
    road = _add(history, terrain, [[10, 60, 0], [80, 60, 30], [120, 100, 0]])
    _g, out = _more(history, terrain, "roadcheck", road=road.uid)
    rows = out.tables[0].rows
    assert [r[1] for r in rows].count("Bend") == 1
    assert sum(_n(r[4]) for r in rows) == pytest.approx(
        roads.length_of(roads.data(road)), abs=0.02)
    assert out.facts[1][1] == pytest.approx(30)
    assert not out.notes
    _g, out = _more(history, terrain, "roadcheck", road=road.uid,
                    standard="ictaal-2015/L1")
    assert any("600" in n for n in out.notes)       # the least radius of L1


# ---- Slope from a line --------------------------------------------------------------

def test_a_bank_from_a_line_has_the_earth_of_its_section():
    # 2 m high, 2 m of berm each side, 1 up in 2 along
    group, out, _h, terrain = _made(
        "lineslope", pts=[[20, 45], [100, 45]], z0=2.0, z1=2.0, berm=2.0,
        fall=0.0, slope0=0.5, slope1=0.5)
    assert [r[1] for r in out.tables[0].rows] == ["4.00", "4.00"]
    got = roads.volumes(terrain)[group.uid]
    assert got["fill"] == pytest.approx(80 * (4 * 2 + 2 * 4), rel=0.03)
    assert got["cut"] == pytest.approx(0, abs=0.5)


def test_a_slope_on_one_side_only():
    group, out, _h, terrain = _made(
        "lineslope", pts=[[20, 45], [100, 45]], side="left", z0=-1.0,
        z1=-1.0, berm=0.0, slope0=1.0, slope1=1.0)
    assert len(out.tables[0].rows) == 1
    got = roads.volumes(terrain)[group.uid]
    assert got["cut"] == pytest.approx(80 * 0.5, rel=0.08)


# ---- Lines through points, bearings, notes ------------------------------------------

def test_the_bend_through_points_finds_its_radius():
    spots = [[60 + 40 * math.cos(t), 20 + 40 * math.sin(t)]
             for t in np.linspace(0.6, 2.2, 9)]
    _g, out, history, terrain = _made("fit", pts=spots, shape="arc")
    assert _fact(out, "Radius") == pytest.approx(40, abs=1e-6)
    assert not out.notes
    spots[4] = [spots[4][0], spots[4][1] + 0.5]
    _g, out = _more(history, terrain, "fit", pts=spots, shape="arc")
    assert "5" in out.notes[0]


def test_a_road_is_made_of_the_line():
    group, _out, history, terrain = _made(
        "fit", pts=[[10, 45], [50, 45.02], [100, 44.98]])
    kind = studies.kind_of(group)
    assert history.execute(kind._road(None, terrain, group))
    (road,) = roads.roads_of(terrain)
    assert roads.length_of(roads.data(road)) == pytest.approx(90, abs=0.1)


def test_bearings_are_told_from_the_north():
    _g, out, _h, _t = _made("bearings", pts=[
        [10, 10], [40, 40], [40, 10], [10, 10]])
    a, b, c = out.tables[0].rows
    assert a[1].startswith("N 45°00") and a[1].endswith("E")
    assert b[2].startswith("180°") and c[2].startswith("270°")
    assert a[3] == "42.426"
    assert _fact(out, "From the first to the last") == pytest.approx(0)


def test_notes_are_all_in_one_table():
    _g, _o, history, terrain = _made("issue", pts=[[20, 20]], what="Wall")
    _g, out = _more(history, terrain, "issue", pts=[[60, 20]], what="Drain",
                    state="done")
    assert [r[1] for r in out.tables[0].rows] == ["Wall", "Drain"]
    assert out.facts[0][1] == "1"


# ---- Ore ----------------------------------------------------------------------------

def _ore(**values):
    rich = [(x, y, -7.5, 3.0) for x in (50, 60, 70) for y in (40, 50)]
    poor = [(x, y, z, 0.0) for x in (15, 105) for y in (12, 78)
            for z in (-2.5, -12.5)]
    return _made("ore", ground=lambda x, y: 0.0, pts=[
        [10, 10], [110, 10], [110, 80], [10, 80]], samples="\n".join(
            " ".join(map(str, s)) for s in (*rich, *poor)), block=5.0,
        high=5.0, floor=-25.0, **values)


def test_the_best_pit_pays_and_grows_with_the_price():
    _g, low, _h, _t = _ore(price=15.0)
    _g, high, _h, _t = _ore(price=60.0)

    def tons(out, name):
        return float(_fact(out, name).replace(" ", ""))
    assert 0 < tons(low, "Ore (t)") < tons(high, "Ore (t)")
    assert tons(high, "What it leaves") > tons(low, "What it leaves") > 0
    phases = [float(r[1].replace(" ", "")) for r in high.tables[2].rows]
    assert phases == sorted(phases)
    # the benches together are the pit
    assert sum(float(r[1].replace(" ", "")) for r in high.tables[1].rows
               ) == pytest.approx(tons(high, "Ore (t)"), abs=5)


def test_the_walls_of_the_best_pit_lean_as_asked():
    _g, _out, _h, terrain = _ore(price=60.0)
    on = studies.Ground(terrain)
    x = np.arange(12, 109, 2.5)
    z = np.array(on.heights(np.column_stack([x, np.full(len(x), 45.0)])))
    assert z.min() < -5
    assert np.abs(np.diff(z)).max() <= 2.5 * 1.2          # 45 degrees
    # and it stays in the lot
    assert on.heights([(9, 45), (60, 9)]) == pytest.approx([0, 0])


def test_flat_blocks_cannot_make_a_leaning_wall():
    _g, out, _h, _t = _ore(slope=60.0)
    assert "8.7" in out.notes[0]


def test_nothing_is_dug_when_it_does_not_pay():
    _g, out, _h, _t = _ore(price=0.1)
    assert _fact(out, "Ore (t)") == "0" and out.notes


def test_the_years_of_the_mine():
    _g, out, _h, _t = _ore(price=60.0, plant=60000.0)
    years = out.tables[-1].rows
    assert len(years) > 1
    assert all(float(r[1].replace(" ", "")) <= 60000 for r in years)
    worth = float(_fact(out, "Worth today").replace(" ", ""))
    assert 0 < worth < float(_fact(out, "What it leaves").replace(" ", ""))


# ---- Weather -------------------------------------------------------------------------

def _epw(ta=lambda h: 25.0, wind=(90, 3.0)) -> str:
    days = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    rows = ["LOCATION,Town,ST,BRA,X,1,-23.6,-46.6,-3.0,800"] + ["X"] * 6 + [
        "DATA PERIODS,1,1,Data,Sunday,1/1,12/31"]
    for m, many in enumerate(days, 1):
        for d in range(1, many + 1):
            for h in range(1, 25):
                sun = max(0.0, math.sin((h - 6.5) / 12 * math.pi))
                rows.append(",".join(map(str, [
                    2020, m, d, h, 0, "?", ta(h), 15, 60, 92000, 0, 0, 360,
                    int(800 * sun), int(700 * sun), int(150 * sun), 0, 0, 0,
                    0, *wind, *([0] * 13)])))
    return "\n".join(rows)


def _with_weather(**values):
    _s, history, terrain = _model(lambda x, y: 0.0, 120, 90, 6.0)
    assert history.execute(site_weather.WeatherCommand(
        terrain, site_weather.read(_epw(**values))))
    return history, terrain


def test_the_weather_is_read_and_can_be_undone():
    history, terrain = _with_weather()
    year = site_weather.of(terrain)
    assert len(year["ta"]) == 8760 and np.all(year["ta"] == 25)
    noon = (year["month"] == 12) & (year["day"] == 21) & (year["hour"] == 12)
    assert year["altitude"][noon][0] > 80        # the sun over the tropic
    history.undo()
    assert site_weather.of(terrain) is None
    with pytest.raises(site_weather.WeatherError):
        site_weather.read("hello")


def test_the_rose_points_to_where_the_wind_comes_from():
    history, terrain = _with_weather(wind=(135, 5.0))
    group, out = _more(history, terrain, "weather", pts=[[60, 45]])
    assert _fact(out, "The wind comes most from").startswith("SE")
    middle = np.mean([v.toTuple() for f in group.mesh.faces
                      for v in f.vertices], 0)
    assert middle[0] > 65 and middle[1] < 40       # east and south of it


def test_the_index_of_comfort_is_the_published_one():
    # the values of the UTCI calculator for a person at 25 °C, still air
    assert float(site_weather.feels(
        np.array(25.0), 25.0, 1.0, 50.0)) == pytest.approx(24.6, abs=0.15)
    assert float(site_weather.feels(
        np.array(19.0), 24.0, 1.0, 50.0)) == pytest.approx(20.2, abs=0.4)


def test_the_shade_of_a_building_is_cooler():
    history, terrain = _with_weather(ta=lambda h: 32.0)
    _more(history, terrain, "mass", pts=[[50, 35], [70, 35], [70, 55],
                                         [50, 55]], floors=6)
    _g, out = _more(history, terrain, "comfort", ask="hot", fine=6.0)
    assert float(_fact(out, "Least").strip("%")) < float(
        _fact(out, "Most").strip("%"))
    feels = {r[0]: (_n(r[1]), _n(r[2])) for r in out.tables[0].rows}
    assert sum(a for a, _b in feels.values()) == pytest.approx(100, abs=0.5)


def test_the_north_wall_takes_the_sun_in_the_south():
    history, terrain = _with_weather()
    _more(history, terrain, "mass", pts=[[50, 35], [70, 35], [70, 55],
                                         [50, 55]], floors=3)
    _g, out = _more(history, terrain, "sunenergy", wall=0.3)
    each = {r[1]: _n(r[3]) for r in out.tables[0].rows}
    assert each["Roof"] > each["North"] > each["South"]
    assert _n(_fact(out, "Energy of the roofs a year")) == pytest.approx(
        400 * 0.6 * each["Roof"] / 1000, rel=0.01)


def test_the_flood_to_come_is_higher():
    _g, out, _h, _t = _made(
        "risks", ground=lambda x, y: x / 20, pts=[[50, 40], [20, 40]],
        flood=2.0, deep=1.0, rain=0.2, spare=0.5, fuel="forest")
    later = 2.0 + 1.2 ** 0.6 - 1
    assert out.facts[0][1] == pytest.approx(later)
    assert out.facts[1][1] == pytest.approx(later + 0.5)
    wet = np.concatenate([t for t, p in out.flat if "today" in str(p)
                          ] or [out.flat[-1][0]])
    a, b, c = wet[:, 0], wet[:, 1], wet[:, 2]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2
    assert area == pytest.approx(40 * 90, rel=0.01)      # up to 2 m: x < 40


def test_the_heat_to_come():
    history, terrain = _with_weather(ta=lambda h: 29.0)
    _g, out = _more(history, terrain, "risks", pts=[[50, 40], [20, 40]],
                    days=2.0, nights=2.0)
    assert _fact(out, "Hours at 30 °C or more") == "0 → 8760"


def test_the_storm_leaves_what_it_brings():
    _g, out, _h, _t = _made(
        "drains", ground=lambda x, y: -x / 50, pts=[
            [10, 45], [40, 45], [80, 45]], links=[[0, 1], [1, 2]],
        reach=15.0, C=1.0, lasts=30.0)
    (storm,) = [t for t in out.tables if t.title == "The storm over time"]
    rain = _n(_fact(out, "Rain in that storm"))
    ground = _n(_fact(out, "Ground it drains"))
    assert _n(storm.rows[0][3]) == pytest.approx(
        rain / 1000 * 0.5 * ground, rel=0.04)


def test_a_building_is_fitted_in_the_room_of_its_lot():
    _s, history, terrain = _model(lambda x, y: 0.0, 120, 90, 6.0)
    _more(history, terrain, "limits", pts=[[10, 10], [40, 10], [40, 60],
                                           [10, 60]], front=5.0, side=2.0,
          rear=3.0)
    group, _out = _more(history, terrain, "mass", pts=[
        [80, 20], [100, 30], [92, 46], [72, 36]])
    before = _area(studies.data(group)["pts"])
    assert history.execute(studies.kind_of(group)._fit(None, terrain, group))
    x, y = np.array(studies.data(group)["pts"]).T
    assert x.min() >= 12 - 1e-3 and x.max() <= 38 + 1e-3
    assert y.min() >= 15 - 1e-3 and y.max() <= 57 + 1e-3
    assert _area(studies.data(group)["pts"]) == pytest.approx(before)


def _area(pts):
    import shapely
    return shapely.Polygon(pts).area


def test_the_pit_is_dug_in_the_terrain_and_the_ore_is_lifted_to_be_seen():
    group, out, history, terrain = _ore(price=60.0)
    got = roads.volumes(terrain)[group.uid]
    tons = sum(float(_fact(out, k).replace(" ", "")) for k in (
        "Ore (t)", "Waste (t)"))
    assert got["cut"] == pytest.approx(tons / 2.7, rel=0.15)
    from core.site_studies.commands import EditStudyCommand
    assert history.execute(EditStudyCommand(terrain, group, show="ore"))
    assert group.uid not in roads.volumes(terrain)
    assert min(v.position.z() for v in group.mesh.vertices) >= -0.1
    assert not roads.dug_in(group).mesh.faces


# ---- What the review found -----------------------------------------------------------

def _turned(degrees):
    """A model with its north turned, with the weather in it."""
    s, history, terrain = _model(lambda x, y: 0.0, 120, 90, 6.0)
    s.north_deg = degrees
    history.execute(site_weather.WeatherCommand(
        terrain, site_weather.read(_epw(wind=(0, 5.0)))))
    return s, history, terrain


def _faces_at(group):
    return np.mean([v.toTuple() for f in group.mesh.faces
                    for v in f.vertices], 0)


def test_directions_follow_the_north_and_the_turn_of_the_terrain():
    from PySide6.QtGui import QMatrix4x4

    from core.history import SetNorthCommand
    s, history, terrain = _turned(90.0)          # the north at +X
    group, _o = _more(history, terrain, "weather", pts=[[60, 45]])
    assert _faces_at(group)[0] > 65                   # it blows from there
    line, out = _more(history, terrain, "bearings", pts=[[10, 10], [10, 50]])
    assert out.tables[0].rows[0][2].startswith("270°")
    assert history.execute(SetNorthCommand(0.0))
    assert _faces_at(group)[1] > 50                   # drawn again
    assert studies.made(terrain, line).tables[0].rows[0][2].startswith("0°")
    history.undo()
    assert _faces_at(group)[0] > 65
    s.north_deg = 0.0
    m = QMatrix4x4()
    m.rotate(90, 0, 0, 1)                      # the terrain turned, its +X
    terrain.xform = m                          # to the north
    assert studies.north_of(terrain) == pytest.approx(90)


def test_the_panels_look_to_the_true_north():
    s, history, terrain = _turned(0.0)
    ring = [[10, 10], [110, 10], [110, 80], [10, 80]]

    def way(group):
        # the panels fall to where they look
        for f in group.mesh.faces:
            n = f.normal()
            if 0.5 < abs(n.z()) < 0.99:
                n = n if n.z() > 0 else -n
                return math.degrees(math.atan2(n.x(), n.y())) % 360
    a, _o = _more(history, terrain, "solarfield", pts=ring)
    assert way(a) == pytest.approx(0, abs=1) or way(a) == pytest.approx(
        360, abs=1)
    s.north_deg = 40.0
    b, _o = _more(history, terrain, "solarfield", pts=ring)
    assert way(b) == pytest.approx(40, abs=1)


def test_a_weather_with_no_sun_stops_nothing():
    _s, history, terrain = _model(lambda x, y: 0.0, 120, 90, 6.0)
    dark = "\n".join(
        ",".join([*c[:13], "0", "0", "0", *c[16:]]) if len(c := row.split(
            ",")) > 22 else row for row in _epw().split("\n"))
    assert history.execute(site_weather.WeatherCommand(
        terrain, site_weather.read(dark)))
    _more(history, terrain, "mass", pts=[[50, 35], [70, 35], [70, 55]])
    kind = studies.kinds()["sunenergy"]
    out = kind.make(studies.Ground(terrain), studies.defaults(kind))
    assert "no sun" in out.notes[0]
    with pytest.raises(site_weather.WeatherError):
        site_weather.read(_epw().replace("\n2020,1,2,3,", "\n2020,13,2,3,"))
    with pytest.raises(site_weather.WeatherError):
        site_weather.read(_epw().replace("\n2020,1,2,3,", "\n2020,x,2,3,"))


def test_a_study_that_breaks_does_not_break_the_terrain(monkeypatch):
    _s, history, terrain = _model(lambda x, y: 0.0, 120, 90, 6.0)
    kind = studies.kinds()["issue"]
    _more(history, terrain, "issue", pts=[[20, 20]])
    faces = len(terrain.mesh.faces)

    def broken(on, d):
        raise ZeroDivisionError("float division by zero")
    monkeypatch.setattr(kind, "make", broken)
    _add(history, terrain, [[10, 45, 0], [110, 45, 0]])
    assert len(roads.roads_of(terrain)) == 1
    history.undo()
    assert not roads.roads_of(terrain)
    assert len(terrain.mesh.faces) == faces


def test_a_hill_inside_the_lot_is_dug_too():
    values = dict(samples="60 45 -10 3\n20 20 -10 0\n100 70 -10 0",
                  block=5.0, high=5.0, floor=-25.0, price=60.0)
    ring = [[10, 10], [110, 10], [110, 80], [10, 80]]
    _g, flat, _h, _t = _made("ore", pts=ring, **values)
    _g, hill, _h, _t = _made("ore", ground=lambda x, y: 12 * math.exp(
        -((x - 60) ** 2 + (y - 45) ** 2) / 100), pts=ring, **values)

    def dug(out):
        return sum(float(_fact(out, k).replace(" ", "")) for k in (
            "Ore (t)", "Waste (t)"))
    # the hill weighs 12 · π · 100 · 2.7 = 10 179 t, in blocks of 337 t
    assert 5000 < dug(hill) - dug(flat) < 12000


@pytest.mark.parametrize("kind", ["lineslope", "bearings", "powerline",
                                  "railway", "service"])
def test_a_line_may_be_taken_from_a_road(kind):
    _s, history, terrain = _model(lambda x, y: 0.0, 160, 120, 4.0)
    road = _add(history, terrain, [[10, 60, 0], [80, 60, 30], [120, 100, 0]])
    group, _out = _more(history, terrain, kind, road=road.uid)
    pts = studies.data(group)["pts"]
    assert pts[0][:2] == pytest.approx([10, 60], abs=0.01)
    assert pts[-1][:2] == pytest.approx([120, 100], abs=0.01)


def test_a_renamed_note_has_its_new_name():
    group, _out, _h, terrain = _made("issue", pts=[[20, 20]], what="Wall")
    group.name = "Gate"
    assert studies.made(terrain, group).tables[0].rows[0][0] == "Gate"


def test_a_pit_past_the_edge_is_refused():
    _g, out, _h, _t = _made("pit", pts=[[500, 500], [530, 500], [530, 530],
                                        [500, 530]])
    assert out.notes and not out.facts

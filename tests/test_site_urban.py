# SPDX-License-Identifier: GPL-3.0-or-later
"""A site laid out (core/site_studies/urban.py): what fits, what it takes and
what it does to the ground, against what is worked out by hand."""
from __future__ import annotations

import math

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core import roads
from core import site_studies as studies
from core.i18n import tr
from core.site_studies import urban
from core.site_studies.commands import AddStudyCommand, EditStudyCommand
from tests.test_roads import _add, _model


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def _made(kind, ground=lambda x, y: 0.0, cell=4.0, **values):
    _s, history, terrain = _model(ground, 80, 60, cell)
    return (*_more(history, terrain, kind, **values), history, terrain)


def _more(history, terrain, kind, **values):
    command = AddStudyCommand(terrain, kind, **values)
    assert history.execute(command), (history.last_rejected,
                                      history.last_error)
    return command.group, studies.made(terrain, command.group)


def _n(text) -> float:
    return float(str(text).split()[0].replace(",", "."))


def _square(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def test_the_stalls_of_a_parking_lot():
    # 25 m by 16 m: ten stalls of 2.5 m on each side of a 6 m aisle.
    _g, out, history, terrain = _made(
        "parking", pts=_square(10, 10, 35, 26), back=0.0, special=0.0)
    assert out.facts[0][1] == "20"
    group, more = _more(history, terrain, "parking", special=0.1, back=0.0,
                        pts=_square(40, 10, 65, 26))
    assert more.facts[1][1] == "2"
    assert int(more.facts[0][1]) < 20         # the room beside them


def test_a_parking_lot_falls_to_its_drains():
    group, _out, history, terrain = _made(
        "parking", pts=_square(10, 10, 50, 40), grade=True, fall=0.02)
    got = roads.volumes(terrain)[group.uid]
    assert got["area"] == pytest.approx(1200, rel=5e-3)
    assert got["cut"] == pytest.approx(got["fill"], rel=0.2)
    assert 0.1 < got["maxCut"] + got["maxFill"] < 1.0
    assert history.execute(EditStudyCommand(terrain, group, grade=False))
    assert group.uid not in roads.volumes(terrain)


def test_a_fence_with_its_gate():
    _g, out, _h, _t = _made("fence", pts=[[10, 10], [34, 10]], spacing=2.4,
                            gates="10=3")
    rows = {r[0]: r for r in out.tables[0].rows}
    assert out.facts[0][1] == pytest.approx(24)
    assert _n(rows[tr("Fence gate")][2]) == pytest.approx(3)
    assert _n(rows[tr("Panel")][2]) == pytest.approx(21, abs=0.01)
    posts = [int(r[1]) for k, r in rows.items() if k.startswith(tr("Post"))]
    # Two at the ends, two at the gate, four in the 10 m and in the 11 m.
    assert sum(posts) == 12


def test_a_wall_and_its_footing():
    _g, out, _h, _t = _made("gardenwall", pts=[[10, 10], [30, 10]],
                            height=2.0, thick=0.2, wide=0.6, deep=0.4)
    assert _n(out.facts[2][1]) == pytest.approx(40, rel=0.01)
    assert _n(out.facts[3][1]) == pytest.approx(
        20 * 0.2 * (2.0 + 0.4), rel=0.1)


def test_steps_reach_the_other_level():
    _g, out, _h, _t = _made("steps", lambda x, y: x * 0.5, cell=2.0,
                            pts=[[20, 20], [28, 20]], riser=0.17, going=0.28)
    count = int(out.facts[0][1])
    assert count == math.ceil(4.0 / 0.17)
    assert out.facts[1][1] == pytest.approx(4.0 / count)
    assert not out.notes
    _g, tight, _h, _t = _made("steps", lambda x, y: x * 0.9, cell=2.0,
                              pts=[[20, 20], [24, 20]], riser=0.17)
    assert tight.notes


def test_a_ramp_for_wheelchairs_rests_on_its_way():
    _g, out, _h, _t = _made("accessramp", lambda x, y: x * 0.06, cell=2.0,
                            pts=[[10, 20], [40, 20]], most=0.0833, rise=0.8)
    up, long, slope, rests = (f[1] for f in out.facts)
    assert up == pytest.approx(1.8) and long == pytest.approx(30)
    assert int(rests) == 2
    assert slope == pytest.approx(1.8 / (30 - 2 * 1.5), rel=1e-3)
    _g, steep, _h, _t = _made("accessramp", lambda x, y: x * 0.15, cell=2.0,
                              pts=[[10, 20], [40, 20]])
    assert steep.notes


def test_a_ditch_and_a_mound_move_the_earth_they_say():
    group, _out, _h, terrain = _made("ditch", pts=[[10, 30], [60, 30]],
                                     deep=0.5, bottom=0.5, side=0.5)
    got = roads.volumes(terrain)[group.uid]
    assert got["cut"] == pytest.approx(50 * (0.5 + 2 * 0.5) * 0.5, rel=0.03)
    group, _out, _h, terrain = _made("mound", pts=_square(20, 20, 40, 35),
                                     high=1.0, side=0.5)
    got = roads.volumes(terrain)[group.uid]
    assert got["fill"] == pytest.approx(
        (20 * 15 + 4 * 22 * 17 + 24 * 19) / 6, rel=0.02)


def test_the_ground_by_its_slope():
    _g, out, _h, _t = _made("slopes", lambda x, y: 0.10 * max(x - 40, 0))
    rows = out.tables[0].rows
    assert _n(rows[0][1]) == pytest.approx(2400, rel=1e-3)
    assert _n(rows[1][1]) == pytest.approx(2400, rel=1e-3)


def test_plants_fill_a_bed_and_a_row():
    _g, out, history, terrain = _made("bed", pts=_square(10, 10, 30, 30),
                                      apart=1.0, pattern="square")
    assert int(out.facts[0][1]) == pytest.approx(400, rel=0.12)
    _g, row = _more(history, terrain, "treerow", pts=[[40, 5], [40, 55]],
                    apart=10.0)
    assert int(row.facts[0][1]) == 6
    known = urban.species()
    assert len(known) > 400
    choice = next(f for f in studies.kinds()["trees"].fields
                  if f.key == "plant").choices.now()
    assert len(choice) > 200 and choice[0][0] == "own"
    group, tree = _more(history, terrain, "trees", pts=[[60, 20]],
                        plant="acer-campestre")
    high = max(v.position.z() for v in group.mesh.vertices)
    assert high == pytest.approx(10, rel=0.13)


def test_a_garden_is_watered_in_zones_it_can_feed():
    _g, out, _h, _t = _made("watering", pts=_square(10, 10, 30, 30),
                            head="rotary-5", flow=30.0, pressure=45.0)
    each = 10 * 25 / 60                     # 10 mm/h over 5 m by 5 m
    for row in out.tables[0].rows:
        assert _n(row[2]) <= 30 + 1e-6
        assert _n(row[2]) == pytest.approx(int(row[1]) * each, abs=0.06)
        assert _n(row[5]) == pytest.approx(25 / 10 * 60, rel=0.01)
    assert sum(int(r[1]) for r in out.tables[0].rows) == 25


@pytest.mark.parametrize("kind,much", (
    ("erosion_line", 30), ("erosion_area", 0), ("erosion_point", 3)))
def test_the_erosion_control_is_measured(kind, much):
    _g, out, _h, _t = _made(kind, pts=[[10, 10], [25, 10], [25, 25]])
    assert _n(out.tables[0].rows[0][2]) == pytest.approx(much or 112.5,
                                                         abs=0.1)


def test_a_lot_and_the_building_on_it():
    _g, lot, history, terrain = _made(
        "limits", pts=_square(10, 10, 30, 40), front=5.0, side=2.0, rear=3.0,
        cap=9.0, far=1.0, cover=0.5)
    assert _n(lot.facts[1][1]) == pytest.approx(16 * 22, rel=1e-3)
    limits = _g
    top = max(v.position.z() for v in limits.mesh.vertices)
    assert top == pytest.approx(9.0, abs=0.01)
    _more(history, terrain, "mass", pts=_square(14, 17, 26, 35), floors=4,
          storey=3.0)
    out = studies.made(terrain, limits)
    results = {r[0]: r[4] for r in out.tables[0].rows}
    assert results[tr("Height")] == tr("Not approved")
    assert results[tr("Outside the setbacks")] == tr("Approved")
    assert len(out.notes) == 2                       # height and floor area


def test_a_building_cuts_and_fills_alike_when_half_in():
    _g, out, _h, _t = _made("mass", lambda x, y: x * 0.1,
                            pts=_square(20, 20, 40, 30), floors=2)
    cut, fill = (_n(out.facts[k][1]) for k in (4, 5))
    assert cut == pytest.approx(20 * 10 * 1.0 / 4, rel=0.05)
    assert cut == pytest.approx(fill, rel=0.02)
    assert out.facts[3][1] == pytest.approx(3.0, abs=0.02)


def test_the_sun_leaves_the_south_wall_in_the_shade_in_june():
    _g, _out, history, terrain = _made(
        "mass", pts=_square(30, 25, 50, 35), floors=3)
    _group, out = _more(history, terrain, "sunhours", days="06-21", fine=4.0)
    rows = {r[1]: _n(r[3]) for r in out.tables[0].rows}
    assert rows[tr("North")] > 8              # São Paulo: the sun is north
    assert rows[tr("South")] < 0.5
    assert 10 < _n(out.facts[0][1]) < 11.5


def test_a_path_along_a_road_goes_with_it():
    _s, history, terrain = _model()
    road = _add(history, terrain, [(10, 30, 0), (70, 30, 0)])
    group, out = _more(history, terrain, "treerow", road=road.uid,
                       beside=6.0, apart=10.0)
    places = {round(v.position.y()) for v in group.mesh.vertices}
    assert min(places) >= 33 and max(places) <= 39
    assert int(out.facts[0][1]) == 7
    assert np.isfinite(out.facts[1][1])

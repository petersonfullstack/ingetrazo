# SPDX-License-Identifier: GPL-3.0-or-later
"""The studies of water (core/site_studies/water.py), each against the
formula it is of, worked out by hand."""
from __future__ import annotations

import math

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core import roads
from core import site_studies as studies
from core.site_studies import flow, water
from core.site_studies.commands import AddStudyCommand, EditStudyCommand
from tests.test_roads import _model


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def _made(height, kind, cell=4.0, **values):
    _s, history, terrain = _model(height, 80, 60, cell)
    command = AddStudyCommand(terrain, kind, **values)
    assert history.execute(command), (history.last_rejected,
                                      history.last_error)
    return history, terrain, command.group


def _out(terrain, group):
    return studies.made(terrain, group)


def _n(text) -> float:
    return float(text.replace(",", "."))


LINE = {"pts": [[10, 30], [40, 30], [70, 30]], "links": [[0, 1], [1, 2]]}


def _down(x, _y):
    return 5 - x * 0.02


def test_a_drain_takes_the_rain_of_its_ground():
    history, terrain, group = _made(_down, "drains", **LINE, reach=8.0,
                                    C=0.5, a=1000.0, b=10.0, c=0.75, tc=10.0,
                                    long=6.0)
    out = _out(terrain, group)
    pipes, inlets = (out.tables[k].rows for k in (0, 1))
    area = math.pi * 8 ** 2 / 1e4                       # hectares
    rain = 1000 / 20 ** 0.75                            # mm/h
    taken = [_n(r[3]) for r in inlets]
    assert _n(inlets[0][2]) == pytest.approx(0.5 * rain * area / 360 * 1000,
                                             rel=0.02)
    assert _n(pipes[0][8]) == pytest.approx(taken[0], abs=0.15)
    assert _n(pipes[1][8]) == pytest.approx(sum(taken), rel=0.05)
    for row in pipes:
        assert _n(row[12]) >= 0.8 - 0.005               # its cover
        assert _n(row[9]) >= _n(row[8])                 # it carries it
        assert _n(row[5]) >= 0.5 - 0.02
    # Manning, full: 0.3 m at its own fall.
    fall, d = _n(pipes[0][5]) / 100, int(pipes[0][4]) / 1000
    assert _n(pipes[0][9]) == pytest.approx(1000 / 0.013 * math.pi * d * d / 4
                                            * (d / 4) ** (2 / 3)
                                            * math.sqrt(fall), rel=0.01)
    assert history.execute(EditStudyCommand(terrain, group, set="T1=600"))
    assert [r[4] for r in _out(terrain, group).tables[0].rows] == [
        "600", "600"]


def test_a_sewer_carries_its_people():
    _h, terrain, group = _made(_down, "sewer", **LINE, people=500.0,
                               daily=200.0, land=0.0, seep=0.0)
    rows = _out(terrain, group).tables[0].rows
    peak = 1 + 14 / (4 + math.sqrt(1.0))                # Harmon, 1000 people
    assert _n(rows[1][8]) == pytest.approx(
        1000 * 200 / 86400 * peak, rel=0.02)
    assert int(rows[0][4]) >= 150


def test_the_pressure_is_the_tank_less_the_loss():
    history, terrain, group = _made(
        lambda x, y: 0.0, "mains", **LINE, high=20.0, deep=4.0, demand=2.0,
        size=75, rough=130.0, cover=1.0)
    points, pipes = (_out(terrain, group).tables[k].rows for k in (0, 1))
    loss = 10.67 * 30 * 0.004 ** 1.852 / (130 ** 1.852 * 0.075 ** 4.871)
    assert _n(pipes[0][5]) == pytest.approx(4.0, abs=0.01)
    assert _n(pipes[0][7]) == pytest.approx(loss, abs=0.002)
    assert _n(points[1][3]) == pytest.approx(20 + 1 - loss, abs=0.06)
    # As small as the speed allows.
    assert history.execute(EditStudyCommand(terrain, group, size=0,
                                            speed=1.0))
    for row in _out(terrain, group).tables[1].rows:
        assert _n(row[6]) <= 1.0
    assert [r[4] for r in _out(terrain, group).tables[1].rows] == [
        "75", "75"]


def test_a_network_goes_to_epanet_and_back():
    _h, terrain, group = _made(lambda x, y: x / 40, "mains", **LINE,
                               size=100, demand=1.0)
    text = studies.kind_of(group).epanet(terrain, group)
    assert "[JUNCTIONS]" in text and "[PIPES]" in text
    values, _notes = water.from_epanet(text)
    assert sorted(values["pts"]) == sorted(LINE["pts"])
    _h, ground, again = _made(lambda x, y: x / 40, "mains", **values)
    was, now = (_out(t, g).tables[0].rows for t, g in (
        (terrain, group), (ground, again)))
    assert sorted(r[3] for r in now[:2]) == sorted(r[3] for r in was[1:])


def test_a_basin_is_dug_and_holds_the_storm():
    history, terrain, group = _made(
        lambda x, y: 10.0, "basin", pts=[[20, 15], [60, 15], [60, 45],
                                         [20, 45]], deep=2.0, side=0.5,
        land=1.0, C=0.5, rain=72.0, lasts=60.0, tc=10.0)
    out = _out(terrain, group)
    exact = sum((40 - 8 + 8 * h) * (30 - 8 + 8 * h) * 2 / 400
                for h in (np.arange(400) + 0.5) / 400)
    held = _n(out.tables[0].rows[-1][2])
    assert held == pytest.approx(exact, rel=0.01)
    assert roads.volumes(terrain)[group.uid]["cut"] == pytest.approx(
        exact, rel=1e-3)
    flow_in = 0.5 * 72 * 1 / 360 * 1000
    assert _n(out.facts[2][1].split()[0]) == pytest.approx(flow_in, rel=0.01)
    assert _n(out.facts[3][1].split()[0]) < flow_in * 0.8
    # Asked to let no more go than 30 L/s, it finds the pipe for it.
    assert history.execute(EditStudyCommand(terrain, group, target=30.0))
    after = _out(terrain, group)
    assert _n(after.facts[3][1].split()[0]) == pytest.approx(30, abs=0.3)
    while history.undo():
        pass
    assert max(v.position.z() for v in terrain.mesh.vertices) == min(
        v.position.z() for v in terrain.mesh.vertices)


def test_rain_is_neither_made_nor_lost():
    y, x = np.mgrid[0:30, 0:40]
    bowl = ((x - 20) ** 2 + (y - 15) ** 2) / 100.0
    got = flow.run(bowl, 2.0, 60 / 3.6e6, 1200, 2400)
    v = got["volumes"]
    assert v["rain"] == pytest.approx(0.02 * 30 * 40 * 4, rel=1e-6)
    assert v["out"] + v["stored"] == pytest.approx(v["rain"], rel=1e-9)
    assert got["depth"][15, 20] > 0.1
    # A wall round it keeps it all.
    walled = np.pad(bowl, 1, constant_values=9.0)
    wall = np.pad(np.zeros_like(bowl, bool), 1, constant_values=True)
    kept = flow.run(walled, 2.0, 60 / 3.6e6, 1200, 2400, wall=wall)
    assert kept["volumes"]["out"] == 0
    assert kept["volumes"]["stored"] == pytest.approx(96, rel=1e-6)


def test_the_rain_stands_in_the_hollows():
    _h, terrain, group = _made(
        lambda x, y: 1.0 - x * 0.01 - 0.6 * max(0, 1 - math.hypot(
            x - 40, y - 30) / 12), "rain", cell=2.0, fine=40)
    (row,) = _out(terrain, group).tables[0].rows
    assert math.hypot(_n(row[0]) - 40, _n(row[1]) - 30) < 4
    assert 0 < _n(row[5]) <= _n(row[4]) + 0.1


def test_a_river_runs_at_its_normal_depth():
    _h, terrain, group = _made(
        lambda x, y: 5 - x * 0.002 + abs(y - 30) * 0.5, "river", cell=2.0,
        pts=[[2, 30], [78, 30]], flow=2.0, slope=0.002, spacing=10.0,
        left=20.0, right=20.0, bank=19.0, n=0.03, over=0.03)
    out = _out(terrain, group)
    for row in out.tables[0].rows:
        deep = _n(row[3])
        area, wet = 2 * deep * deep, 2 * deep * math.sqrt(5)
        carried = area / 0.03 * (area / wet) ** (2 / 3) * math.sqrt(0.002)
        assert carried == pytest.approx(2.0, rel=0.05)
    assert not out.notes


def test_a_culvert_holds_a_river_back_and_a_flood_passes():
    values = {"pts": [[2, 30], [78, 30]], "flow": 6.0, "slope": 0.002,
              "spacing": 8.0, "left": 20.0, "right": 20.0, "n": 0.03}

    def ground(x, y):
        return 5 - x * 0.002 + min(abs(y - 30) * 0.5, 4)
    _h, terrain, free = _made(ground, "river", cell=2.0, **values)
    _h, other, held = _made(ground, "river", cell=2.0, **values, wave=True,
                            cross="culvert", at=40.0, wide=1.0, high=1.0,
                            deck=1.0)
    before = [_n(r[2]) for r in _out(terrain, free).tables[0].rows]
    after = [_n(r[2]) for r in _out(other, held).tables[0].rows]
    assert after[0] > before[0] + 0.3
    assert after[-1] == pytest.approx(before[-1], abs=0.01)
    wave = _out(other, held).tables[1].rows
    assert _n(wave[0][2]) == pytest.approx(6.0, abs=0.2)

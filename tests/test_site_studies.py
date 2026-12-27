# SPDX-License-Identifier: GPL-3.0-or-later
"""The studies of a terrain (core/site_studies) and the finer options of a
road, each checked against what can be worked out by hand."""
from __future__ import annotations

import math

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core import civil, roads
from core import site_studies as studies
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


def _fact(terrain, group, n):
    return studies.made(terrain, group).facts[n][1]


def _lane(road):
    from core.site_lay import triangles_of
    tris, face = triangles_of(road.mesh)
    lane = np.array([road.mesh.faces[k].attrs[roads.KEY] == "lane"
                     for k in face])
    return tris[lane]


def test_the_courses_of_a_paving_are_measured():
    _s, history, terrain = _model()
    road = _add(history, terrain, [(10, 30, 0), (70, 30, 0)], width=6.0,
                surface=0.05, base=0.2)
    volume: dict = {}
    for name, _t, _area, much in roads.data(road)["courses"]:
        volume[name] = volume.get(name, 0.0) + much
    assert volume["surface"] == pytest.approx(60 * 6 * 0.05, rel=1e-3)
    assert volume["base"] == pytest.approx(60 * 6 * 0.2, rel=1e-3)
    assert roads.thick_of(roads.data(road)) == pytest.approx(0.25)


def test_another_section_and_a_wider_stretch():
    _s, history, terrain = _model()
    road = _add(history, terrain, [(10, 30, 0), (70, 30, 0)], width=6.0,
                spans=[{"from": 40.0, "width": 10.0}],
                widths=[{"side": "R", "from": 10.0, "to": 20.0,
                         "extra": 2.0, "taper": 5.0}])
    assert not roads.data(road)["problems"]
    lane = _lane(road)
    area = float(roads._plan_area(lane).sum())
    assert area == pytest.approx(40 * 6 + 20 * 10 + 2 * 10 + 2 * 5, abs=0.5)
    flat = lane.reshape(-1, 3)
    assert flat[np.abs(flat[:, 0] - 25) < 0.1][:, 1].min() == pytest.approx(
        25.0, abs=0.01)
    assert flat[flat[:, 0] > 60][:, 1].max() == pytest.approx(35, abs=0.01)


def test_a_bend_is_tilted_and_eased_into():
    _s, history, terrain = _model(wide=400, deep=400, cell=20.0)
    pis = [(20, 20, 0), (20, 200, 150), (380, 380, 0)]
    flat = _add(history, terrain, pis, width=8.0)
    assert not roads.data(flat)["problems"]
    history.undo()
    road = _add(history, terrain, pis, width=8.0, super=True, spiral=40.0)
    assert not roads.data(road)["problems"]
    line = roads.asked("r", roads.data(road))
    made = civil.call("alignment", road=line)
    middle = made["length"] / 2
    curve = made["curves"][0]
    x, y, way = civil.call("pointAt", road=line, stas=[
        (curve["pc"] + curve["pt"]) / 2])[0]
    side = np.array((math.sin(way), -math.cos(way)))
    key = roads.ground_key(terrain, works=True)
    left, right = civil.call("heights", key=key, at=[
        ((x, y) - side * 3.9).tolist(), ((x, y) + side * 3.9).tolist()])
    # The bend turns to the right: its left is the outside, and higher.
    assert left - right == pytest.approx(7.8 * 0.06, abs=0.01)
    assert middle > 0


def test_a_lane_to_turn_opens_before_a_crossing():
    _s, history, terrain = _model()
    main = _add(history, terrain, [(5, 30, 0), (75, 30, 0)])
    _add(history, terrain, [(40, 5, 0), (40, 27, 0)])
    (jid, _other, _sta), = roads.data(main)["meets"]
    before = float(roads._plan_area(_lane(main)).sum())
    assert history.execute(roads.EditRoadCommand(terrain, main, turns=[{
        "j": jid, "approach": "before", "turn": "right", "w": 3.0,
        "taper": 8.0, "storage": 8.0}]))
    assert not roads.data(main)["problems"]
    more = float(roads._plan_area(_lane(main)).sum()) - before
    assert more == pytest.approx(3 * 8 + 3 * 4, abs=12)
    # (and the mouth of the side road goes on level into it)
    assert history.execute(roads.EditRoadCommand(terrain, main, turns=[{
        "j": jid, "approach": "before", "turn": "right", "w": 3.0,
        "taper": 8.0, "storage": 8.0}], pvis=[[0, 0, 0], [70, 1.5, 0]]))
    for road in roads.roads_of(terrain):
        lane = _lane(road)
        n = np.cross(lane[:, 1] - lane[:, 0], lane[:, 2] - lane[:, 0])
        size = np.linalg.norm(n, axis=1)
        assert (np.abs(n[:, 2]) / size)[size > 0.1].min() > 0.99
    history.undo()
    history.undo()
    assert float(roads._plan_area(_lane(main)).sum()) == pytest.approx(
        before, abs=1e-6)


def test_a_truck_sweeps_more_in_a_bend_than_straight():
    _s, history, terrain = _model()
    straight = _study(history, terrain, "swept", pts=[[5, 5], [65, 5]],
                      vehicle="semi")
    bent = _study(history, terrain, "swept", vehicle="semi",
                  pts=[[5, 10], [35, 10], [35, 40]])
    wide = next(v["width"] for v in civil.call("vehicles")
                if v["key"] == "semi")
    assert _fact(terrain, straight, 2) == pytest.approx(
        wide * (60 + 18) / 60, abs=0.6)
    assert _fact(terrain, bent, 2) > _fact(terrain, straight, 2) + 0.4


def test_a_line_beside_a_road_and_the_road_made_of_it():
    scene, history, terrain = _model()
    road = _add(history, terrain, [(10, 30, 0), (70, 30, 0)])
    beside = _study(history, terrain, "beside", road=road.uid, far=8.0,
                    far_end=14.0)
    line = np.array(studies.made(terrain, beside).lines[0])
    assert line[0][:2] == pytest.approx((10, 22), abs=1e-3)
    assert line[-1][:2] == pytest.approx((70, 16), abs=1e-3)
    command = studies.kind_of(beside)._road(scene, terrain, beside)
    assert history.execute(command)
    assert len(roads.roads_of(terrain)) == 2


def test_the_stakes_say_where_to_cut():
    _s, history, terrain = _model()
    road = _add(history, terrain, [(10, 30, 0), (70, 30, 0)],
                pvis=[[0, -1, 0], [60, -1, 0]], given=True)
    group = _study(history, terrain, "stakes", road=road.uid, step=20.0,
                   offsets="0")
    rows = studies.made(terrain, group).tables[0].rows
    assert [r[0] for r in rows] == ["E1", "E2", "E3", "E4"]
    assert all(float(r[7].replace(",", ".")) == pytest.approx(1.0)
               for r in rows)


def test_what_is_cut_makes_the_fill_in_the_mass_diagram():
    _s, history, terrain = _model(lambda x, y: (x - 40) / 20)
    road = _add(history, terrain, [(10, 30, 0), (70, 30, 0)],
                pvis=[[0, 0, 0], [60, 0, 0]], given=True, left=False,
                right=False, fall=0.0, cut=1.0, fill=1.0)
    group = _study(history, terrain, "haul", road=road.uid, step=5.0)
    out = studies.made(terrain, group)
    points = out.plots[0].series[0][1]
    assert min(m for _s, m in points) < -50
    assert abs(points[-1][1]) < 1.0


def test_a_free_section_reads_the_ground():
    _s, history, terrain = _model(lambda x, y: x / 10)
    group = _study(history, terrain, "section", pts=[[10, 30], [70, 30]])
    ground = studies.made(terrain, group).plots[0].series[0][1]
    assert ground[0] == pytest.approx([0, 1.0], abs=1e-6)
    assert ground[-1] == pytest.approx([60, 7.0], abs=1e-6)


def test_the_best_route_goes_no_steeper_than_asked():
    _s, history, terrain = _model(lambda x, y: x / 5)
    group = _study(history, terrain, "route", pts=[[5, 30], [35, 30]],
                   grade=0.15, radius=0.0, width=0.0)
    out = studies.made(terrain, group)
    assert not out.notes
    assert out.facts[1][1] <= 0.15 + 1e-6
    assert out.facts[0][1] >= 6 / 0.15 - 3


def test_a_study_follows_the_ground_and_goes_with_undo():
    scene, history, terrain = _model()
    group = _study(history, terrain, "section", pts=[[40, 5], [40, 55]])
    _add(history, terrain, [(10, 30, 0), (70, 30, 0)],
         pvis=[[0, 2, 0], [60, 2, 0]], given=True)
    assert max(v.position.z() for v in group.mesh.vertices) == pytest.approx(
        2.05 + 0.2, abs=0.1)
    history.undo()
    assert max(v.position.z() for v in group.mesh.vertices) < 0.1
    assert history.execute(EditStudyCommand(terrain, group,
                                            pts=[[20, 5], [20, 55]]))
    assert group.mesh.vertices[0].position.x() == pytest.approx(20)
    history.undo()
    assert group.mesh.vertices[0].position.x() == pytest.approx(40)
    history.undo()
    assert not studies.studies_of(terrain)


def test_the_studies_are_kept_in_the_file(tmp_path):
    from formats.igz import load_into, save_scene
    scene, history, terrain = _model()
    pit = _study(history, terrain, "pit", benches=1, high=3.0, road=0.0, pts=[
        [20, 15], [60, 15], [60, 45], [20, 45]])
    _study(history, terrain, "drains", pts=[[5, 5], [70, 5]],
           links=[[0, 1]])
    dug = roads.volumes(terrain)[pit.uid]["cut"]
    path = tmp_path / "site.igz"
    save_scene(scene, path)
    from core.scene import Scene
    again = Scene()
    load_into(again, path)
    ground, = again.groups
    found = studies.studies_of(ground)
    assert [studies.data(g)["kind"] for g in found] == ["pit", "drains"]
    assert roads.volumes(ground)[found[0].uid]["cut"] == pytest.approx(
        dug, rel=1e-6)
    from core.history import History
    assert History(again).execute(EditStudyCommand(ground, found[0],
                                                   high=2.0))
    assert roads.volumes(ground)[found[0].uid]["cut"] < dug


def test_every_kind_has_its_words_and_an_icon():
    from core.paths import app_root
    icons = {p.stem for p in (app_root() / "resources" / "icons" / "bim")
             .iterdir()}
    for kind in studies.kinds().values():
        assert kind.name and kind.about and kind.icon in icons, kind.key


__all__ = ["_hill"]

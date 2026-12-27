# SPDX-License-Identifier: GPL-3.0-or-later
"""Elements made in the place of the faces of what was modelled
(core/bim_make.py's ``by_face``): loose, in a group, in the copies of a
component, inside another one."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtGui import QMatrix4x4, QVector3D
from shapely.geometry import Polygon, box

from core import bim_engine, bim_link, bim_make, bim_types, bim_walls
from core.group import Group, copy_group
from core.history import History
from core.mesh import Mesh
from core.scene import Scene

os.environ.setdefault(bim_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
pytestmark = pytest.mark.skipif(bim_engine.find_engine() is None,
                                reason="the BIM engine is not installed")

#: Walls of 20 cm round 8 x 6 m, 3 m high: their plan and their volume.
RING = Polygon(box(0, 0, 8, 6).exterior,
               [box(0.2, 0.2, 7.8, 5.8).exterior.coords])
RING_VOLUME = RING.area * 3


@pytest.fixture
def model():
    scene = Scene()
    history = History(scene)
    yield scene, history
    bim_link.close(scene)


def _solid(mesh, plan, z0=0.0, z1=3.0):
    bim_walls._prism(mesh, plan, z0, z1)
    return mesh


def _face(mesh, point):
    """The face of ``mesh`` whose middle is nearest ``point``."""
    return min(mesh.faces, key=lambda f: (
        bim_make.ring_of(f, None).mean(0) - point) @ (
        bim_make.ring_of(f, None).mean(0) - point))


def _made(scene, category="wall"):
    link = scene.bim
    return [i for i in link.shown if link.row(i)["category"] == category]


def _box(scene, i):
    points = scene.bim.shown[i].points
    return tuple(points.min(0).round(2)) + tuple(points.max(0).round(2))


def _volume(scene):
    return bim_walls.measure(scene.bim, _made(scene))["volume"]


def test_the_face_of_a_volume_gives_way_to_a_wall_behind_it(model):
    scene, history = model
    mesh = _solid(scene.mesh, box(0, 0, 8, 6))
    assert history.execute(bim_make.by_face(
        "wall", _face(mesh, (4, 0, 1.5)), mesh))
    wall, = _made(scene)
    assert _box(scene, wall) == (0, 0, 0, 8, 0.15, 3)
    assert len(mesh.faces) == 5
    history.undo()
    assert len(scene.mesh.faces) == 6 and not _made(scene)
    # All those of the same object, and what is level stays.
    assert history.execute(bim_make.by_face(
        "wall", _face(scene.mesh, (4, 0, 1.5)), scene.mesh, every=True))
    assert len(_made(scene)) == 4 and len(scene.mesh.faces) == 2


def test_a_modelled_wall_becomes_one_of_its_thickness_and_its_floor_stays(
        model):
    scene, history = model
    mesh = _solid(scene.mesh, RING)
    mesh.add_face([QVector3D(x, y, 0) for x, y in (
        (0.2, 0.2), (7.8, 0.2), (7.8, 5.8), (0.2, 5.8))])
    assert history.execute(bim_make.by_face(
        "wall", _face(mesh, (4, 0, 1.5)), mesh))
    wall, = _made(scene)
    kind = bim_types.of(scene.bim, wall)
    assert bim_types.thickness_of(kind) == pytest.approx(0.2)
    assert _box(scene, wall)[1::3] == (0, 0.2)
    history.undo()
    assert history.execute(bim_make.by_face(
        "wall", _face(scene.mesh, (4, 0, 1.5)), scene.mesh, every=True))
    assert _volume(scene) == pytest.approx(RING_VOLUME, abs=1e-3)
    floor, = scene.mesh.faces
    assert floor.area() == pytest.approx(7.6 * 5.6)


def _component(scene, *moves):
    group = Group(_solid(Mesh(), RING), name="House")
    group.component, group.xform = True, QMatrix4x4()
    scene.groups.append(group)
    for move in moves:
        scene.groups.append(copy_group(group, QVector3D(*move)))
    return group


def test_every_copy_of_a_component_gets_its_wall_and_goes_on_sharing(model):
    scene, history = model
    group = _component(scene, (12, 0, 0), (0, 10, 0))
    copies = list(scene.groups)
    blocks = bim_walls.pieces_in(scene.groups)
    assert len(blocks) == 3
    assert history.execute(bim_make.by_face(
        "wall", _face(group.mesh, (4, 0, 1.5)), group.mesh, blocks))
    assert {_box(scene, i)[:2] for i in _made(scene)} == {
        (0, 0), (12, 0), (0, 10)}
    assert len({id(g.mesh) for g in copies}) == 1        # still one component
    assert all(g in scene.groups for g in copies)
    history.undo()
    assert copies[0].mesh.faces and len(copies[0].mesh.faces) == 10
    assert not _made(scene)
    # The whole of it: nothing modelled is left.
    assert history.execute(bim_make.by_face(
        "wall", _face(group.mesh, (4, 0, 1.5)), group.mesh, blocks,
        every=True))
    assert _volume(scene) == pytest.approx(3 * RING_VOLUME, abs=1e-2)
    assert not any(g in scene.groups for g in copies)
    history.undo()
    assert [g for g in scene.groups if g in copies] == copies


def test_a_volume_in_a_component_loses_the_face_in_every_copy(model):
    scene, history = model
    group = Group(_solid(Mesh(), box(0, 0, 8, 6)))
    group.component, group.xform = True, QMatrix4x4()
    twin = copy_group(group, QVector3D(12, 0, 0))
    scene.groups += [group, twin]
    assert history.execute(bim_make.by_face(
        "wall", _face(group.mesh, (4, 0, 1.5)), group.mesh,
        bim_walls.pieces_in(scene.groups)))
    assert len(_made(scene)) == 2 and len(twin.mesh.faces) == 5


def test_a_block_inside_a_component_is_found(model):
    scene, history = model
    inner = Group(_solid(Mesh(), RING), name="Walls")
    house = Group(Mesh(), name="House")
    house.mesh.add_face([QVector3D(x, y, 0) for x, y in (
        (0, -3), (2, -3), (2, -2), (0, -2))])
    house.adopt([inner])
    house.component = True
    scene.groups.append(house)
    blocks = [b for b in bim_walls.pieces_in(scene.groups)
              if b.group.mesh is inner.mesh]
    assert len(blocks) == 1
    assert history.execute(bim_make.by_face(
        "wall", _face(inner.mesh, (4, 0, 1.5)), inner.mesh, blocks,
        every=True))
    assert _volume(scene) == pytest.approx(RING_VOLUME, abs=1e-3)
    assert house in scene.groups and not house.children


def test_a_modelled_slab_becomes_a_floor_of_its_thickness(model):
    scene, history = model
    mesh = _solid(scene.mesh, box(0, 0, 5, 4), 2.88, 3.0)
    # Clicked from below, too: its top is where the slab's was.
    assert history.execute(bim_make.by_face(
        "floor", _face(mesh, (2.5, 2, 2.88)), mesh))
    slab, = _made(scene, "floor")
    assert _box(scene, slab) == (0, 0, 2.88, 5, 4, 3)
    assert not scene.mesh.faces


@pytest.mark.parametrize("corners", (
    # from a block drawn on sloping ground, and a gable
    [(0, 0, .3), (4, 0, .46), (4, 0, 1.46), (0, 0, 1.3)],
    [(0, 0, .2), (4, 0, .2), (4, 0, 1), (2, 0, 1.6), (0, 0, 1)]))
def test_a_wall_of_a_sloped_face_still_goes_up_to_the_level_chosen(
        model, corners):
    from core import bim_push, bim_sheet, levels
    from core.history import SetPluginDataCommand
    scene, history = model
    history.execute(SetPluginDataCommand(levels.KEY, levels.payload(
        [{"name": "Slab", "z": 3.05}, {"name": "House", "z": 0.2}])))
    scene.mesh.add_face([QVector3D(*p) for p in corners])
    assert history.execute(bim_make.by_face(
        "wall", scene.mesh.faces[0], scene.mesh))
    link, (wall,) = scene.bim, _made(scene)
    drawn = _box(scene, wall)
    assert link.params(wall)["params"]["profile"]

    def field(word):
        return next(row for part in bim_sheet.sections(
            link, scene, [link.shown[wall].group]) for row in part.rows
            if row.name == link.word(word))
    top = field("prop-top-constraint")
    slab = next(key for key, name in top.choices if name == "Slab")
    assert history.execute(top.change(slab))
    assert _box(scene, wall)[5] == 3.05
    # Without a level over it, as a parapet: the height typed.
    assert history.execute(field("prop-top-constraint").change(0))
    assert history.execute(field("prop-unconnected-height").change(1.1))
    box = _box(scene, wall)
    assert box[5] - box[2] == pytest.approx(1.1, abs=0.011)
    history.undo()
    history.undo()
    history.undo()
    assert _box(scene, wall) == drawn
    # Its top pulled does it too.
    assert history.execute(bim_push.push(link, wall, (0, 0, 1),
                                         (2, 0, drawn[5]), 1.0))
    assert _box(scene, wall)[5] > drawn[5]


def test_a_roof_lies_on_the_slope_of_the_face(model):
    scene, history = model
    corners = [(0, 0, 3), (4, 0, 4.5), (4, 6, 4.5), (0, 6, 3)]
    scene.mesh.add_face([QVector3D(*p) for p in corners])
    assert history.execute(bim_make.by_face(
        "roof", scene.mesh.faces[0], scene.mesh))
    roof, = _made(scene, "roof")
    low = scene.bim.shown[roof].points
    assert low[:, 2].min() == pytest.approx(3, abs=1e-3)
    under = low[(abs(low[:, 0] - 4) < 1e-3)][:, 2].min()
    assert under == pytest.approx(4.5, abs=1e-3)


def _leaned(mesh, plan, degrees):
    """The solid as one pushed 3 m up from a rectangle on ground of that
    slope: the whole of it leans."""
    from PySide6.QtGui import QMatrix4x4 as M
    turn = M()
    turn.translate(90, 60, 0.4)
    turn.rotate(degrees, 0.9, 0.3, 0)
    for f in _solid(Mesh(), plan).faces:
        mesh.add_face([turn.map(p) for p in f.vertices],
                      [[turn.map(p) for p in h] for h in f.holes])
    return mesh


@pytest.mark.parametrize("degrees", (0.6, 2.0, 6.0))
@pytest.mark.parametrize("grouped", (False, True))
def test_a_mass_that_leans_with_the_ground_gives_a_wall_of_its_height(
        model, degrees, grouped):
    scene, history = model
    if grouped:
        group = Group(_leaned(Mesh(), box(0, 0, 0.2, 16), degrees))
        scene.groups.append(group)
        mesh, blocks = group.mesh, bim_walls.pieces_in(scene.groups)
    else:
        mesh, blocks = _leaned(scene.mesh, box(0, 0, 0.2, 16), degrees), []
    foot = min(p.z() for f in mesh.faces for p in f.vertices)
    side = max(mesh.faces, key=lambda f: f.area())
    if grouped:
        assert history.execute(bim_walls.convert(
            [(b, [(w, None) for w in bim_walls.read(b).walls], None)
             for b in bim_walls.blocks_in([group])]))
        history.undo()
    assert history.execute(bim_make.by_face("wall", side, mesh, blocks))
    wall, = _made(scene)
    params = scene.bim.params(wall)
    assert params["params"]["height"] == pytest.approx(3, abs=2e-4)
    assert not params["params"].get("profile")
    assert params["derived"]["length"] == pytest.approx(16, abs=2e-3)
    assert params["derived"]["thickness"] == pytest.approx(0.2)
    points = scene.bim.shown[wall].points
    assert points.min(0)[2] == pytest.approx(foot, abs=1e-3)
    assert points.max(0)[2] == pytest.approx(foot + 3, abs=1e-3)
    assert not scene.mesh.faces


def test_every_side_of_a_volume_that_leans_stands_upright_and_meets(model):
    scene, history = model
    mesh = _leaned(scene.mesh, box(0, 0, 8, 6), 1.5)
    side = max((f for f in mesh.faces if abs(f.normal().z()) < 0.5),
               key=lambda f: f.area())
    assert history.execute(bim_make.by_face("wall", side, mesh, every=True))
    walls = _made(scene)
    assert len(walls) == 4
    assert {round(scene.bim.params(w)["params"]["height"], 3)
            for w in walls} == {3.0}
    assert len({round(float(scene.bim.shown[w].points.min(0)[2]), 3)
                for w in walls}) == 1


def test_only_what_leans_as_a_whole_is_stood_upright():
    straight = _solid(Mesh(), box(0, 0, 8, 6))
    assert bim_walls.plumb(straight.faces, None) is None
    # Upright sides under a gentle slope: a roof, or a wall down a street.
    shed = Mesh()
    for ring in (((0, 0, 0), (8, 0, 0), (8, 0, 3.4), (0, 0, 3)),
                 ((0, 0, 3), (8, 0, 3.4), (8, 6, 3.4), (0, 6, 3))):
        shed.add_face([QVector3D(*p) for p in ring])
    assert bim_walls.plumb(shed.faces, None) is None
    assert bim_walls.plumb(shed.faces[1:], None) is None

# SPDX-License-Identifier: GPL-3.0-or-later
"""Topography's brushes, the wheel's radius and the lighter terrain."""
from __future__ import annotations

import math
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMatrix4x4, QVector3D as V
from PySide6.QtWidgets import QApplication

from core import terrain_sculpt as S
from core.terrain_mesh import grid_terrain, terrain_group, terrain_mesh

_app = QApplication.instance() or QApplication([])


def _mesh(side=40.0, cell=1.0, height=None):
    vertices, triangles = grid_terrain(V(0, 0, 0), V(side, side, 0), cell)
    if height is not None:
        vertices = [V(v.x(), v.y(), height(v.x(), v.y())) for v in vertices]
    return terrain_mesh(vertices, triangles)


def _hills(x, y):
    return 6 * math.exp(-((x - 15) ** 2 + (y - 25) ** 2) / 60) + x / 20


def _at(ground, x, y):
    return float(ground.hit((x, y, 99), (0, 0, -1))[2])


def _mound(ground, x, y, radius, height):
    ground.push(ground.points[:, 2].copy(),
                ground.shares((x, y), radius), height)


def test_a_push_moves_the_ground_within_the_radius_alone():
    ground = S.Ground(_mesh())
    _mound(ground, 20, 20, 8, 3)
    assert _at(ground, 20, 20) == pytest.approx(3)
    assert 0 < _at(ground, 25, 20) < _at(ground, 22, 20)
    assert _at(ground, 29, 20) == 0


def test_a_slope_to_the_sun_is_lighter_than_one_away_from_it():
    to, level, away = S.relief(np.array(
        [(-0.2, 0.2, 0.96), (0, 0, 1.0), (0.2, -0.2, 0.96)]))
    assert to > level > away and level == pytest.approx(1)


def test_flatten_goes_to_the_height_and_smooth_eases_a_peak():
    ground = S.Ground(_mesh(height=_hills))
    for _ in range(200):
        ground.dab(S.FLATTEN, (15, 25), 6, 0.05, level=2.0)
    assert _at(ground, 15, 25) == pytest.approx(2.0, abs=0.01)
    ground = S.Ground(_mesh())
    peak = int(np.argmin(np.hypot(*(ground.points[:, :2] - 20).T)))
    ground.points[peak, 2] = 5.0
    for _ in range(40):
        ground.dab(S.SMOOTH, (20, 20), 6, 0.05)
    assert 0 < ground.points[:, 2].max() < 1.0


def test_the_brush_makes_small_triangles_only_where_it_works():
    ground = S.Ground(_mesh(side=100, cell=20, height=_hills))
    few = len(ground.tris)
    before = [_at(ground, x, y) for x, y in ((50, 50), (53, 47), (12, 80))]
    fine = S.refine(ground, None, (50, 50), 6)
    near = fine.points[fine.tris].mean(1)
    size = np.linalg.norm(np.ptp(fine.points[fine.tris], axis=1), axis=1)
    here = np.hypot(near[:, 0] - 50, near[:, 1] - 50) < 5
    assert len(fine.tris) > few and size[here].max() < 6 < size.max()
    assert [_at(fine, x, y) for x, y in ((50, 50), (53, 47), (12, 80))] \
        == pytest.approx(before, abs=1e-4)
    fine.write()
    assert max(len(e.faces) for e in fine.mesh.edges) == 2
    rim = sum(e.length() if hasattr(e, "length") else (e.b - e.a).length()
              for e in fine.mesh.edges if len(e.faces) == 1)
    assert rim >= 400 - 1e-3 and rim < 420       # no slit opened inside


def test_a_placed_terrain_is_sculpted_in_the_world():
    place = QMatrix4x4()
    place.translate(100, 50, 3)
    place.rotate(90, 0, 0, 1)
    mesh = _mesh()
    ground = S.Ground(mesh, place)
    _mound(ground, 80, 70, 6, 2)
    ground.write()
    again = S.Ground(mesh, place)
    assert np.allclose(again.points, ground.points, atol=1e-4)
    assert _at(again, 80, 70) == pytest.approx(5, abs=1e-3)


def test_a_simplified_terrain_is_the_same_ground():
    ground = S.Ground(_mesh(side=60, cell=1, height=_hills))
    points, tris = S.simplified(ground.points, ground.tris, 0.05)
    assert len(tris) < len(ground.tris) / 4
    light = S.Ground(terrain_mesh([V(*p) for p in points.tolist()],
                                  [tuple(t) for t in tris.tolist()]))
    assert max(abs(_at(light, x, y) - z)
               for x, y, z in ground.points[::37].tolist()
               if 0 < x < 60 and 0 < y < 60) <= 0.051
    assert (light.normals[:, 2] > 0).all()
    assert abs(light.normals[:, 2].sum() / 2 - 3600) < 1e-2


@pytest.fixture
def win():
    from tools.terrain_sculpt import _Radius
    from views.main_window import MainWindow
    kept = _Radius._value, _Radius._chosen
    w = MainWindow()
    w.resize(1200, 800)
    yield w
    w._activate_tool("select")
    QApplication.processEvents()
    _Radius._value, _Radius._chosen = kept
    w._saved_version = w.viewport.scene.version
    w.close()


def _ctx(win, x, y, z=0.0):
    from tools.base import ToolContext
    from core.snap import SnapResult
    vp = win.viewport
    px = vp._world_to_pixel(V(x, y, z))
    return ToolContext(vp, V(x, y, z), QPointF(*px), Qt.NoModifier,
                       SnapResult(V(x, y, z), "none", (0, 0, 0)))


@pytest.fixture
def terrain(win):
    from core.history import InsertGroupCommand
    group = terrain_group(*grid_terrain(V(0, 0, 0), V(40, 40, 0), 1.0))
    win.viewport.history.execute(InsertGroupCommand(group))
    cam = win.viewport.camera
    cam.set_view("top")
    cam.fit_box(V(0, 0, 0), V(40, 40, 1))
    return group


def _top(group):
    return max(v.position.z() for v in group.mesh.vertices)


def test_a_stroke_is_one_step_and_esc_takes_it_back(win, terrain):
    vp, tool = win.viewport, win._tools["terrain_flatten"]
    ground = S.Ground(terrain.mesh)
    _mound(ground, 20, 20, 10, 4)
    ground.write()
    vp.scene.version += 1
    win._activate_tool("terrain_flatten")
    steps = len(vp.history.undo_stack)
    tool.radius = 12
    tool.on_click(_ctx(win, 20, 20, 4))
    tool._level = 0.0
    for _ in range(5):
        tool.brush(0.05, Qt.NoModifier)
    tool.on_release(vp)
    low = _top(terrain)
    assert 0 < low < 2 and len(vp.history.undo_stack) == steps + 1
    tool.on_click(_ctx(win, 20, 20, low))
    tool.brush(0.05, Qt.ShiftModifier)
    tool.on_cancel(vp)
    assert _top(terrain) == pytest.approx(low, abs=1e-5)
    assert len(vp.history.undo_stack) == steps + 1
    vp.history.undo()
    assert _top(terrain) == pytest.approx(4, abs=1e-5)
    vp.history.redo()
    assert _top(terrain) == pytest.approx(low, abs=1e-5)


def test_the_wheel_sets_the_radius_only_while_it_is_the_brushs(win, terrain):
    vp, tool = win.viewport, win._tools["terrain_smooth"]
    tool.radius = 10
    assert not tool.on_wheel(vp, 1, Qt.NoModifier)          # it zooms
    assert tool.on_wheel(vp, 1, Qt.ShiftModifier)
    assert tool.radius == pytest.approx(11.2)
    assert win._tools["terrain_deform"].radius == tool.radius
    win._activate_tool("terrain_smooth")
    tool.on_click(_ctx(win, 20, 20))
    assert tool.on_wheel(vp, -1, Qt.NoModifier)
    assert tool.radius == pytest.approx(10)
    tool.on_release(vp)


def test_a_typed_radius_is_exact_and_said_by_the_brush(win, terrain):
    from PySide6.QtTest import QTest
    from core.units import fmt_len
    vp = win.viewport
    for key in ("terrain_flatten", "terrain_contour_drag", "terrain_deform"):
        tool = win._tools[key]
        win._activate_tool(key)
        tool.radius = 3
        for letter in "7,5":
            QTest.keyClick(vp, letter)
        QTest.keyClick(vp, Qt.Key_Return)
        assert tool.radius == 7.5
        tool._at = np.array([20.0, 20.0, 0.0])
        assert fmt_len(7.5) in tool.value_label()[0]
    assert _top(terrain) == 0


def test_simplify_from_the_menu_can_be_undone(win, terrain):
    faces = len(terrain.mesh.faces)
    win._on_simplify_terrain()
    assert len(terrain.mesh.faces) < faces / 10
    win.viewport.history.undo()
    assert len(terrain.mesh.faces) == faces


# ---- contour lines, colours by height --------------------------------------

def test_contour_lines_are_at_their_heights():
    from core import terrain_contours as C
    ground = S.Ground(_mesh(side=60, height=_hills))
    ends, level = C.lines(ground.points, ground.tris, 0.5)
    assert np.allclose(ends[:, :, 2], (level[:, None] + C.HAIR) * 0.5,
                       atol=1e-5)
    # Every one of them goes on into the next, or out at the rim.
    corner, count = np.unique(ends.reshape(-1, 3).round(4), axis=0,
                              return_counts=True)
    loose = corner[count == 1]
    assert ((loose[:, :2] < 1e-3) | (loose[:, :2] > 60 - 1e-3)).any(1).all()


def test_a_level_ground_has_no_line_round_it():
    from core import terrain_contours as C
    ground = S.Ground(_mesh(side=60))
    _mound(ground, 30, 30, 10, 3.5)
    _ends, level = C.lines(ground.points, ground.tris, 1.0)
    assert set(level.tolist()) == {1, 2, 3}
    assert C.interval(ground.points[:, 2]) in (0.1, 0.2)
    assert C.interval(np.zeros(9)) == 0


def test_the_colours_are_the_legends_and_a_level_ground_keeps_its_own():
    from core import terrain_contours as C
    base, heights = (0.9, 0.9, 0.9), np.array([-30.0, -1, 1, 12.5, 62.5, 124])
    assert C.interval(np.array([0.0, 124.0])) == 5
    legend = C.bands(heights, 5.0)
    assert [b[:2] for b in legend] == [(k * 25.0, k * 25.0 + 25)
                                       for k in range(-2, 5)]
    colour = C.tinted(base, heights, 1000.0, legend)
    assert np.allclose(colour[3], legend[2][2]) \
        and np.allclose(colour[4], legend[4][2])
    assert (colour[:2, 2] > colour[:2, 0]).all()        # blue under zero
    assert colour[2, 1] > colour[2, 0] > colour[2, 2]   # green by the shore
    assert colour[5, 0] > colour[5, 1] > colour[5, 2]   # brown at the top
    assert np.allclose(C.tinted(base, np.zeros(3), 100.0, []), base)


def test_a_contour_line_is_dragged_with_the_slope(win):
    from core.history import InsertGroupCommand
    group = terrain_group(*grid_terrain(V(0, 0, 0), V(60, 60, 0), 1.0))
    for v in list(group.mesh.vertices):
        x, y, _z = v.position.toTuple()
        group.mesh.place_vertex(v, V(x, y, _hills(x, y)))
    vp = win.viewport
    vp.history.execute(InsertGroupCommand(group))
    vp.camera.set_view("top")
    vp.camera.perspective = False
    vp.camera.fit_box(V(0, 0, 0), V(60, 60, 10))
    tool = win._tools["terrain_contour_drag"]
    win._activate_tool("terrain_contour_drag")
    tool.radius = 6
    tool._take(vp, group.mesh, group, None)
    live = tool._live
    live.show = lambda: None                    # no picture without OpenGL
    from core import terrain_contours as C
    live.ends, live.level = C.lines(live.ground.points, live.ground.tris, 1.0)
    at = live.ends[live.level == 4][0].mean(0)
    tool.on_click(_ctx(win, *at))
    assert tool._line == 4
    high = 4 + C.HAIR
    tool.on_hover(_ctx(win, at[0] + 3, at[1], at[2]))
    tool.on_release(vp)
    assert _at(S.Ground(group.mesh), at[0] + 3, at[1]) == pytest.approx(
        high, abs=0.12)
    vp.history.undo()
    assert _at(S.Ground(group.mesh), *at[:2]) == pytest.approx(high, abs=1e-3)


def test_the_contour_setting_is_undone_and_travels_in_the_file(
        win, terrain, tmp_path):
    from core import terrain_contours as C
    from core.scene import Scene
    from formats import igz
    win.set_contour_lines(terrain, 2.5)
    igz.save_scene(win.viewport.scene, tmp_path / "a.igz")
    back = Scene()
    igz.load_into(back, tmp_path / "a.igz")
    assert [C.setting(g) for g in back.groups if g.name == terrain.name] \
        == [2.5]
    assert win.viewport.contour_runs() == [(b"", b"", [])]     # it is level
    win.viewport.history.undo()
    assert C.setting(terrain) is None and not win.viewport.contour_runs()


# ---- a shape pulled whole, and an island by its contours ---------------------

#: A bean, no part of it round.
BEAN = [(12, 14), (18, 10), (30, 12), (44, 11), (50, 18), (46, 26), (38, 22),
        (28, 21), (20, 27), (12, 24)]


def test_a_whole_shape_rises_and_its_slope_ends_at_the_radius():
    import shapely
    shape = shapely.Polygon(BEAN)
    ground = S.Ground(_mesh(side=60, cell=4))
    ground = S.refine(ground, None, None, 5, shape=shape)
    ground.push(ground.points[:, 2].copy(), ground.shares_round(shape, 5), 12)
    for x, y in ((15, 20), (30, 15), (47, 18)):
        assert _at(ground, x, y) == pytest.approx(12)
    assert _at(ground, 28, 30) == 0 and _at(ground, 55.5, 18) < 0.5
    assert 0 < _at(ground, 30, 24) < 12            # the bay is no circle


def test_deform_pulls_the_selected_shape(win, terrain):
    from PySide6.QtTest import QTest
    vp, tool = win.viewport, win._tools["terrain_deform"]
    half = [(x * 0.6, y * 0.9) for x, y in BEAN]
    face = vp.scene.mesh.add_face([V(x, y, 0) for x, y in half])
    vp.scene.selection = {face}
    win._activate_tool("terrain_deform")
    assert tool._shape.area == pytest.approx(face_area(half), rel=1e-4)
    if tool._live is None:                       # no picture without OpenGL
        tool._take(vp, terrain.mesh, terrain, None)
    tool._live.shown, tool._live.show = True, lambda: None
    tool._live._laid = lambda: None
    tool._live.stop = lambda: None
    tool.radius = 3
    steps = len(vp.history.undo_stack)
    tool.on_click(_ctx(win, 18, 14))
    QTest.keyClick(vp, "7")
    QTest.keyClick(vp, Qt.Key_Return)
    ground = S.Ground(terrain.mesh)
    assert [_at(ground, x, y) for x, y in ((9, 18), (18, 14), (28, 16))] \
        == pytest.approx([7, 7, 7], abs=1e-3)
    assert _at(ground, 16, 28) == 0
    assert len(vp.history.undo_stack) == steps + 1
    vp.history.undo()
    assert _top(terrain) == 0


def face_area(points):
    return abs(sum(a[0] * b[1] - b[0] * a[1]
                   for a, b in zip(points, points[1:] + points[:1]))) / 2


def _ring(points, z):
    corner = [V(x, y, z) for x, y in points]
    return list(zip(corner, corner[1:] + corner[:1]))


def test_a_terrain_by_contours_keeps_the_bays_of_its_coast():
    from core.terrain_build import contour_terrain
    hill = [(18, 14), (24, 13), (24, 18), (18, 19)]
    vertices, triangles = contour_terrain(
        _ring(BEAN, 0) + _ring(hill, 5), 1.0)
    ground = S.Ground(terrain_mesh(vertices, triangles))
    assert ground.normals[:, 2].sum() / 2 == pytest.approx(
        face_area(BEAN), rel=2e-3)
    assert (ground.normals[:, 2] > -1e-5).all()
    assert ground.hit((24, 25.5, 99), (0, 0, -1)) is None       # the bay
    assert _at(ground, 21, 16) == pytest.approx(5, abs=0.05)
    assert _at(ground, 18, 14) == pytest.approx(5, abs=1e-3)
    assert 0 < _at(ground, 35, 16) < 5


def test_open_contours_still_make_a_terrain():
    from core.terrain_build import contour_terrain
    lines = [(V(0, y, y), V(20, y, y)) for y in range(0, 21, 5)]
    vertices, triangles = contour_terrain(lines, 1.0)
    assert len(triangles) > 100 and max(v.z() for v in vertices) == 20


def test_every_hill_and_hollow_says_its_height():
    from core import terrain_contours as C
    ground = S.Ground(_mesh(side=80))
    for x, y, radius, height in ((20, 20, 10, 7), (55, 25, 12, 13),
                                 (40, 60, 10, -5)):
        _mound(ground, x, y, radius, height)
    tops = C.tops(ground.points, ground.edges,
                  np.unique(S.rim_of(ground.tris)), 1.0)
    assert sorted((h, kind) for h, _at, kind in tops) == [
        (-5, "bottom"), (7, "top"), (13, "top")]
    ends, level = C.lines(ground.points, ground.tris, 1.0)
    tags = C.tags(ends, level, 1.0)
    assert sorted(h for h, _at in tags) == [0, 0, 5, 5, 10]


def test_the_look_colours_by_height_all_but_what_is_painted():
    from core import terrain_contours as C
    mesh = _mesh(height=lambda x, y: x - 10.0)
    for f in mesh.faces[:4]:
        f.attrs = {"color": (0.2, 0.3, 0.4), "mat": "Street"}
    ground = S.Ground(mesh)
    own = [k for k, f in enumerate(ground.faces) if C.painted(f)]
    out = C.look(ground, 1.0, (own, [ground.faces[k].attrs["color"]
                                     for k in own]))
    street = out[own].reshape(-1, 3)
    assert np.allclose(street / street[:, :1], (1.0, 1.5, 2.0), atol=1e-5)
    z = ground.points[ground.tris][:, :, 2]
    rest = np.setdiff1d(np.arange(len(z)), own)
    deep = rest[z[rest].max(1) < -2]
    assert (out[deep][:, :, 2] > out[deep][:, :, 0]).all()   # water
    dry = C.look(ground, 1.0, water=False)
    assert (dry[deep][:, :, 1] > dry[deep][:, :, 2]).all()   # a cut, green
    assert [name for name, _a in C.paints(mesh.faces)] == ["Street"]


def test_the_look_is_a_setting_undone_like_any_other(win, terrain):
    from core import terrain_contours as C
    assert not C.dressed(terrain) and C.setting(terrain) is None
    win.viewport.scene.selection = {terrain}
    win._on_topographic_look(True)
    assert C.dressed(terrain) and C.setting(terrain) == C.AUTO
    assert win._topographic_look_on()
    win.viewport.history.undo()
    assert not C.dressed(terrain)

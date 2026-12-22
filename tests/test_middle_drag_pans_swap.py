"""Preferences ▸ "Middle-button drag pans" (PR #467): the bare wheel-drag pans
and Shift orbits, and it stays so while the drag moves. Shift pressed or
released during a drag switches the two live, so that switch has to read
the preference too, or the first move of a swapped drag went back to orbit."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QContextMenuEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication, QMenu

_app = QApplication.instance() or QApplication([])


def _event(kind, x, y, button, buttons, mods=Qt.NoModifier):
    p = QPointF(x, y)
    return QMouseEvent(kind, p, p, button, buttons, mods)


def _press(vp, mods=Qt.NoModifier):
    vp.mousePressEvent(_event(QEvent.MouseButtonPress, 200, 200,
                              Qt.MiddleButton, Qt.MiddleButton, mods))


def _move(vp, x, mods=Qt.NoModifier):
    vp.mouseMoveEvent(_event(QEvent.MouseMove, x, 200,
                             Qt.NoButton, Qt.MiddleButton, mods))


def _release(vp):
    vp.mouseReleaseEvent(_event(QEvent.MouseButtonRelease, 260, 200,
                                Qt.MiddleButton, Qt.NoButton))


@pytest.fixture
def vp():
    from views.main_window import MainWindow
    w = MainWindow()
    w.show()
    for _ in range(10):
        _app.processEvents()
    if getattr(w.viewport, "_gl", None) is None or not w.viewport.isValid():
        w.close()
        pytest.skip("no OpenGL context on this platform")
    yield w.viewport
    w._saved_version = w.viewport.scene.version
    w.close()


def test_by_default_the_bare_drag_orbits_and_shift_pans(vp):
    vp._middle_drag_pans = False
    _press(vp)
    assert vp._pan_mode is False
    _move(vp, 220)
    assert vp._pan_mode is False
    _move(vp, 240, Qt.ShiftModifier)
    assert vp._pan_mode is True
    _release(vp)


def test_swapped_the_bare_drag_pans_while_it_moves(vp):
    vp._middle_drag_pans = True
    _press(vp)
    assert vp._pan_mode is True
    _move(vp, 220)
    assert vp._pan_mode is True
    _move(vp, 240, Qt.ShiftModifier)
    assert vp._pan_mode is False
    _move(vp, 250)
    assert vp._pan_mode is True
    _release(vp)


def test_swapped_shift_at_the_press_orbits(vp):
    vp._middle_drag_pans = True
    _press(vp, Qt.ShiftModifier)
    assert vp._pan_mode is False
    _move(vp, 220, Qt.ShiftModifier)
    assert vp._pan_mode is False
    _release(vp)


@pytest.mark.parametrize("alternate", [False, True])
def test_right_drag_uses_preset_without_opening_the_menu(vp, monkeypatch, alternate):
    from views import main_window

    menus = []

    class RecordingMenu(QMenu):
        def exec(self, pos):
            menus.append([action.text() for action in self.actions()])
            return None

    monkeypatch.setattr(main_window, "QMenu", RecordingMenu)
    vp._middle_drag_pans = alternate
    assert not vp.scene.selection
    pos = QPoint(200, 200)
    vp.mousePressEvent(_event(QEvent.MouseButtonPress, pos.x(), pos.y(),
                              Qt.RightButton, Qt.RightButton))
    vp.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, pos, pos))
    assert not menus
    vp.mouseMoveEvent(_event(QEvent.MouseMove, 201, 200,
                             Qt.NoButton, Qt.RightButton))
    assert not vp._right_drag_active
    vp.mouseReleaseEvent(_event(QEvent.MouseButtonRelease, 201, 200,
                                Qt.RightButton, Qt.NoButton))
    vp.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, pos, pos))
    assert len(menus) == 1 and "Zoom Extents" in menus[0]

    direction = vp.camera.forward()
    target = vp.camera.target
    vp.mousePressEvent(_event(QEvent.MouseButtonPress, 200, 200,
                              Qt.RightButton, Qt.RightButton))
    vp.mouseMoveEvent(_event(QEvent.MouseMove, 260, 220,
                             Qt.NoButton, Qt.RightButton))
    assert vp._right_drag_active and vp._pan_mode is not alternate
    if alternate:
        assert (vp.camera.forward() - direction).length() > 0.01
    else:
        assert (vp.camera.forward() - direction).length() < 1e-5
        assert (vp.camera.target - target).length() > 0.01
    vp.mouseReleaseEvent(_event(QEvent.MouseButtonRelease, 260, 220,
                                Qt.RightButton, Qt.NoButton))
    vp.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, pos, pos))
    assert len(menus) == 1
    assert not vp._right_drag_active and vp._last_pos is None

    vp._invert_wheel = False
    local = QPointF(pos)
    before = vp.camera.distance
    for angle, closer in ((120, True), (-120, False)):
        wheel = QWheelEvent(local, QPointF(vp.mapToGlobal(pos)), QPoint(),
                            QPoint(0, angle), Qt.NoButton, Qt.NoModifier,
                            Qt.NoScrollPhase, False)
        vp.wheelEvent(wheel)
        after = vp.camera.distance
        assert (after < before) if closer else (after > before)
        before = after


def _pose(vp):
    return vp.camera.yaw, vp.camera.pitch


@pytest.mark.parametrize(
    "view", ["top", "bottom", "front", "back", "left", "right"])
def test_in_a_flat_view_the_bare_drag_pans_and_never_turns_it(vp, view):
    """A plan or an elevation is moved round with the wheel held, as in a
    CAD program; it turned at the first slip."""
    vp._middle_drag_pans = False
    vp.window()._on_standard_view(view)
    pose, target = _pose(vp), vp.camera.target
    _press(vp)
    _move(vp, 230)
    _move(vp, 260)
    _release(vp)
    assert _pose(vp) == pose
    assert (vp.camera.target - target).length() > 0.01


def test_moving_a_flat_view_keeps_the_pointer(vp):
    """No hand icon for a plan moved with the wheel; 3D and a Shift orbit
    show theirs."""
    vp._middle_drag_pans = False
    vp.window()._on_standard_view("top")
    vp._apply_tool_cursor()
    before = vp.cursor().pixmap().cacheKey(), vp.cursor().shape()
    _press(vp)
    _move(vp, 230)
    assert (vp.cursor().pixmap().cacheKey(), vp.cursor().shape()) == before
    _move(vp, 240, Qt.ShiftModifier)           # Shift: it turns, and says so
    assert (vp.cursor().pixmap().cacheKey(), vp.cursor().shape()) != before
    _move(vp, 250)                             # out of the plan by now
    assert (vp.cursor().pixmap().cacheKey(), vp.cursor().shape()) != before
    _release(vp)
    vp.window()._on_standard_view("top")
    _press(vp)                                 # wheel, then left as well
    both = Qt.MiddleButton | Qt.LeftButton
    vp.mousePressEvent(_event(QEvent.MouseButtonPress, 200, 200,
                              Qt.LeftButton, both))
    vp.mouseReleaseEvent(_event(QEvent.MouseButtonRelease, 200, 200,
                                Qt.LeftButton, Qt.MiddleButton))
    assert (vp.cursor().pixmap().cacheKey(), vp.cursor().shape()) == before
    _release(vp)
    vp.window()._on_standard_view("iso")
    _press(vp)
    assert (vp.cursor().pixmap().cacheKey(), vp.cursor().shape()) != before
    _release(vp)


def test_back_in_3d_the_bare_drag_orbits_again(vp):
    vp._middle_drag_pans = False
    vp.window()._on_standard_view("top")
    vp.window()._on_standard_view("iso")
    pose = _pose(vp)
    _press(vp)
    _move(vp, 230)
    _move(vp, 260)
    _release(vp)
    assert _pose(vp) != pose


def test_shift_turns_a_flat_view_through_the_whole_drag(vp):
    """The first move leaves the flat view: the drag goes on orbiting."""
    vp._middle_drag_pans = False
    vp.window()._on_standard_view("top")
    _press(vp, Qt.ShiftModifier)
    _move(vp, 220, Qt.ShiftModifier)
    first = _pose(vp)
    _move(vp, 260, Qt.ShiftModifier)
    assert vp._pan_mode is False and _pose(vp) != first
    _release(vp)


def test_walking_level_along_an_axis_is_no_elevation(vp):
    vp._middle_drag_pans = False
    vp.window()._on_standard_view("front")
    vp.active_tool = type("Walk", (), {"on_look": lambda self, *a: None})()
    assert not vp._middle_drag_slides()

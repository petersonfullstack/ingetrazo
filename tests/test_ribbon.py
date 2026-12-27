# SPDX-License-Identifier: GPL-3.0-or-later
"""The ribbon (views/ribbon.py), the panels that move between the sides
(views/side_panels.py) and the fields of a tool (views/tool_options.py)."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from views import ribbon_tabs, side_panels

_app = QApplication.instance() or QApplication([])


def _settle():
    for _ in range(4):
        QApplication.processEvents()


@pytest.fixture(scope="module")
def win():
    from views.main_window import MainWindow
    w = MainWindow()
    w.resize(1500, 900)
    w.show()
    w.ribbon_mode.show()
    w.ribbon_mode.lay_out()
    _settle()
    yield w
    w._saved_version = w.viewport.scene.version
    from core import bim_link
    bim_link.close(w.viewport.scene)
    w.close()


def test_draw_and_topography_stand_between_file_and_architecture(win):
    assert win.ribbon_mode.ribbon._keys == [
        "file", "draw", "topography", "architecture", "structure",
        "calculation", "services", "modify", "annotate", "view", "manage"]
    assert win.menuBar().isHidden()


def test_a_narrow_window_makes_the_buttons_slim_and_then_folds_groups(win):
    from views.ribbon import COMPACT, DESIGNED, FOLDED
    ribbon = win.ribbon_mode.ribbon
    seen = set()
    for key, _title, groups in ribbon_tabs.TABS:
        ribbon.show_tab(key)
        panel = ribbon._stack.currentWidget()
        assert len(panel._groups) == len(groups)
        for wide in (2400, 1400, 900):
            panel.resize(wide, panel.height())
            panel.compact()
            last = panel._groups[-1]
            assert last.geometry().right() <= wide, (key, wide)
            states = [g.state for g in panel._groups]
            seen |= set(states)
            # From the last one back, and never one of them alone as designed.
            assert states == sorted(states)
            assert DESIGNED not in states or set(states) == {DESIGNED}
            for group in panel._groups:
                for button in group.findChildren(type(group.button)):
                    if button.isVisibleTo(group):
                        assert button.geometry().right() < group.width()
    assert seen == {DESIGNED, COMPACT, FOLDED}


def test_a_tab_has_room_for_its_words_in_bold(win):
    ribbon = win.ribbon_mode.ribbon
    for tab in ribbon._tabs.buttons():
        assert tab.width() >= tab.words() + 8, tab.text()


def test_the_fields_of_a_tool_go_with_it(win):
    line = win.ribbon_mode.line
    win._activate_tool("bim_truss")
    tool = win.viewport.active_tool
    assert set(line.options.fields) == {o.key for o in tool.options}
    height = line.options.fields["height"]
    height.setText("0.9")
    height.editingFinished.emit()
    assert tool.values["height"] == pytest.approx(0.9)
    shape = line.options.fields["shape"]
    shape.setCurrentIndex(shape.findData("gable"))
    shape.activated.emit(shape.currentIndex())
    assert tool.values["shape"] == "gable"
    win._activate_tool("select")
    assert line.options is None


def test_the_panels_move_between_the_sides_and_one_over_another(win):
    left, right = Qt.LeftDockWidgetArea, Qt.RightDockWidgetArea
    nav, levels = win.navigator_dock, win.levels_dock
    assert win.dockWidgetArea(nav) == left == win.dockWidgetArea(win.tray)
    side_panels._stack(win, nav, (levels, nav))
    _settle()
    assert win.dockWidgetArea(levels) == left
    assert levels.y() < nav.y() < win.tray.y()
    win.addDockWidget(right, nav)
    _settle()
    assert win.dockWidgetArea(nav) == right
    side_panels._stack(win, win.tray, (win.tray, nav))
    _settle()
    assert win.tray.y() < nav.y() and win.dockWidgetArea(nav) == left
    menu = side_panels.panel_menu(levels)
    assert len(menu.actions()) > 4
    win.ribbon_mode.lay_out()
    win.restore_default_trays()
    _settle()


def test_the_old_bars_come_back(win):
    win.ribbon_mode.go_classic()
    _settle()
    assert not win.menuBar().isHidden() and not win.ribbon_mode.on
    win.ribbon_mode.show()
    _settle()
    assert win.menuBar().isHidden() and win.ribbon_mode.on


def test_the_legend_of_the_heights_is_for_the_topography_tab(win):
    from types import SimpleNamespace

    from views.viewport.overlay import OverlayMixin
    asked = []

    class _View:
        _export_size = plano_style = None
        _draw_height_legend = OverlayMixin._draw_height_legend

        def window(self):
            return SimpleNamespace(ribbon_mode=SimpleNamespace(
                on=True, ribbon=win.ribbon_mode.ribbon))

        def contour_runs(self):
            asked.append(win.ribbon_mode.ribbon.current())
            return []
    for key in ("architecture", "topography", "structure"):
        win.ribbon_mode.ribbon.show_tab(key)
        _View()._draw_height_legend(None)
    assert asked == ["topography"]

# SPDX-License-Identifier: GPL-3.0-or-later
"""The panels at the sides of the window — the project navigator, the
properties — each with ConstructCraft's header: dragged by it to either side,
over or under another one, or out of the window; its menu (the right button)
does the same in words."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDockWidget, QHBoxLayout, QLabel, QMenu,
                               QWidget)

from core.i18n import tr
from views import theme


#: The strip at the top of a panel.
HEAD = """
QWidget#panel_head {{ background: {surface};
    border-bottom: 1px solid {line}; }}
QLabel#panel_title {{ font-weight: 600; font-size: 13px; color: {text}; }}
QLabel#panel_about {{ font-size: 12px; color: {faint}; }}"""


class PanelHeader(QWidget):
    """The strip at the top of a panel: its name and, softer, of what."""

    def __init__(self, dock, title: str) -> None:
        super().__init__(dock)
        self._dock = dock
        self.setObjectName("panel_head")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setCursor(Qt.SizeAllCursor)
        self.setToolTip(tr("Drag it to either side of the window, over or "
                           "under another panel"))
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 7, 8, 7)
        row.setSpacing(8)
        self.title = QLabel(title)
        self.title.setObjectName("panel_title")
        self.about = QLabel()
        self.about.setObjectName("panel_about")
        row.addWidget(self.title)
        row.addWidget(self.about, 1)
        for label in (self.title, self.about):   # the drag is the dock's
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
        theme.style(self, HEAD)

    def contextMenuEvent(self, event) -> None:  # noqa: N802 — Qt override
        panel_menu(self._dock).exec(event.globalPos())


def panel_menu(dock) -> QMenu:
    """Where the panel may go."""
    window = dock.parent()
    menu = QMenu(dock)

    def move(area) -> None:
        dock.setFloating(False)
        window.addDockWidget(area, dock)
        dock.show()
    for text, area in ((tr("To the left side"), Qt.LeftDockWidgetArea),
                       (tr("To the right side"), Qt.RightDockWidgetArea)):
        act = menu.addAction(text)
        act.setEnabled(window.dockWidgetArea(dock) != area
                       or dock.isFloating())
        act.triggered.connect(lambda _on=False, a=area: move(a))
    menu.addSeparator()
    for other in side_panels(window):
        if other is dock:
            continue
        for text, order in (
                (tr("Over {name}", name=other.windowTitle()), (dock, other)),
                (tr("Under {name}", name=other.windowTitle()),
                 (other, dock))):
            menu.addAction(text).triggered.connect(
                lambda _on=False, o=order, a=other: _stack(window, a, o))
    menu.addSeparator()
    if dock.features() & QDockWidget.DockWidgetFloatable:
        menu.addAction(tr("Out of the window")).triggered.connect(
            lambda: dock.setFloating(True))
    menu.addAction(tr("Close this panel")).triggered.connect(dock.hide)
    return menu


def _stack(window, other, order) -> None:
    """``order``'s two panels one over the other, where ``other`` is; the
    tabs that share its place go on sharing it."""
    for dock in order:
        dock.setFloating(False)
    moved = next(d for d in order if d is not other)
    mates = window.tabifiedDockWidgets(other)
    window.splitDockWidget(other, moved, Qt.Vertical)
    if order[0] is moved:
        window.splitDockWidget(moved, other, Qt.Vertical)
        for mate in mates:
            window.tabifyDockWidget(other, mate)
        other.raise_()
    moved.show()


def side_panels(window) -> list:
    """The panels in sight at the sides: of those sharing a place as tabs,
    the one in front."""
    return [d for d in (window.navigator_dock, window.tray,
                        *window._sidebar_docks())
            if d.isVisible() and not d.visibleRegion().isEmpty()]


class SidePanel(QDockWidget):
    """A panel that goes to any side, alone or with others."""

    def __init__(self, title: str, name: str, window) -> None:
        super().__init__(title, window)
        self.setObjectName(name)
        self.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.setFeatures(QDockWidget.DockWidgetMovable
                         | QDockWidget.DockWidgetFloatable
                         | QDockWidget.DockWidgetClosable)
        self.head = PanelHeader(self, title)
        self.setTitleBarWidget(self.head)
        self.setMinimumWidth(220)


class NavigatorDock(SidePanel):
    def __init__(self, window) -> None:
        from views.navigator import Navigator
        super().__init__(tr("Project navigator"), "navigator", window)
        self.navigator = Navigator(window)
        self.setWidget(self.navigator)

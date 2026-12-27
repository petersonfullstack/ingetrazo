# SPDX-License-Identifier: GPL-3.0-or-later
"""The window with the ribbon (views/ribbon.py) in place of its menu bar and
toolbars, and back. The menus stay whole behind it: every one opens from the
first of the quick buttons, their shortcuts answer, and View ▸ Menus and
toolbars brings the old bars back."""
from __future__ import annotations

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QToolBar, QVBoxLayout, QWidget

from core import bim_types, style
from core.i18n import tr
from views import ribbon_tabs, theme
from views.clean_screen import keep_shortcuts_alive, release_shortcuts
from views.ribbon import Ribbon, ToolBarLine, all_menus

#: Settings: the ribbon in use (unless "0") and the bars as they were.
IN_USE, CLASSIC = "ui/ribbon", "ui/classic_state"
LOOK = "ui/cad_look"


class RibbonMode:
    def __init__(self, window) -> None:
        self._window = window
        self.ribbon = None
        self.line = None
        self._bar = None
        self._carried: list = []

    @property
    def on(self) -> bool:
        return self._bar is not None and not self._bar.isHidden()

    def start(self) -> None:
        """As the program opens: the ribbon, unless the user went back to
        the bars."""
        if str(QSettings().value(IN_USE, "1")) != "0":
            style.new_document = "CAD"
            scene = self._window.viewport.scene
            if self._window._doc_is_blank():
                scene.display_style = style.style_by_name("CAD")
            self.show()

    def _build(self) -> None:
        window = self._window
        classic = QAction(tr("Menus and toolbars"), window)
        classic.setStatusTip(tr("The menu bar and the toolbars, in place of "
                                "the ribbon."))
        classic.triggered.connect(self.go_classic)
        from views.bim_actions import BimActions
        from views.site_actions import SiteActions
        window.ribbon_actions = {"classic": classic,
                                 **BimActions(window).actions,
                                 **SiteActions(window).actions}
        every = QAction(tr("All menus"), window)
        every.setStatusTip(tr("Everything the program does, menu by menu."))
        every.setMenu(all_menus(window))
        self.ribbon = Ribbon(window)
        self.ribbon.add_quick(every, "levels", tr("All menus"))
        ribbon_tabs.fill(self.ribbon, window)
        self.line = ToolBarLine()
        self.line.kind.activated.connect(self._choose)
        self.line.edit.clicked.connect(
            lambda: window.tray.elements._edit_type())
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self.ribbon)
        box.addWidget(self.line)
        bar = self._bar = QToolBar(tr("Ribbon"), window)
        bar.setObjectName("ribbon_bar")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setAllowedAreas(Qt.TopToolBarArea)
        bar.toggleViewAction().setVisible(False)
        bar.setStyleSheet("QToolBar#ribbon_bar { border: none; padding: 0; "
                          "margin: 0; spacing: 0; }")
        bar.addWidget(holder)
        window.addToolBar(Qt.TopToolBarArea, bar)
        self.ribbon.tabChanged.connect(
            lambda _key: [view.update() for view in window.shown_viewports()])
        self.ribbon.ensurePolished()
        self.ribbon.fit()
        bar.hide()

    def show(self) -> None:
        window = self._window
        if self._bar is None:
            self._build()
        if not self.on:
            QSettings().setValue(CLASSIC, window.saveState())
        self.settle()
        QSettings().setValue(IN_USE, "1")
        if str(QSettings().value(LOOK, "")) != "1":
            # Its colours and its places, once: what the user changes from
            # then on stays.
            self.lay_out()
            QSettings().setValue(LOOK, "1")
        window._update_status_hint()

    def lay_out(self) -> None:
        """ConstructCraft's look, and the navigator over the properties at
        the left."""
        window = self._window
        theme.save_theme(theme.CAD)
        theme.save_accent("cad")
        app = QApplication.instance()
        theme.apply_theme(app)
        theme.apply_accent(app)
        window.lay_out_side_panels()

    def settle(self) -> None:
        """The bars put away and the ribbon in sight, whatever a restored
        layout showed; their shortcuts go on answering."""
        window = self._window
        release_shortcuts(window, self._carried)
        for bar in window.findChildren(QToolBar):
            if bar.parent() is window and bar is not self._bar:
                bar.hide()
        window.menuBar().hide()
        self._carried = keep_shortcuts_alive(window)
        self._bar.show()

    def go_classic(self) -> None:
        window = self._window
        release_shortcuts(window, self._carried)
        self._carried = []
        self._bar.hide()
        window.menuBar().show()
        state = QSettings().value(CLASSIC)
        if state:
            window.restoreState(state)
        self._bar.hide()
        QSettings().setValue(IN_USE, "0")

    def show_tool(self, name: str, hint: str) -> None:
        if self.line is not None:
            self.line.show_tool(name, hint)
            self.line.show_options(self._window.viewport,
                                   self.show_types)
            self.show_types()

    # ---- the type of the next element -------------------------------------------
    def _category(self) -> str | None:
        return getattr(self._window.viewport.active_tool, "category", None)

    def show_types(self) -> None:
        """The types a tool that makes elements may take."""
        link, category = self._window.viewport.scene.bim, self._category()
        combo, edit = self.line.kind, self.line.edit
        kinds = (link.types(category) if category and link is not None
                 and link.awake else [])
        combo.setVisible(bool(kinds))
        edit.setVisible(bool(kinds))
        if not kinds:
            return
        now = bim_types.next_type(link, category)
        if [combo.itemData(i) for i in range(combo.count())] != [
                t["id"] for t in kinds]:
            combo.clear()
            for t in kinds:
                combo.addItem(t["name"], t["id"])
        combo.setCurrentIndex(combo.findData(now))

    def _choose(self, index: int) -> None:
        window = self._window
        window.viewport.scene.bim.next[self._category()] = (
            self.line.kind.itemData(index))
        window.viewport.active_tool.on_activate(window.viewport)
        window.tray.properties_changed()

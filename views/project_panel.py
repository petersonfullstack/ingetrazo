# SPDX-License-Identifier: GPL-3.0-or-later
"""The side tray's **Project** tab. Its first section is the levels: type a
height and Enter, then the next one — in any order, the list keeps them by
height. Names and heights are typed over in the list."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDockWidget,
                               QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from core import levels as L
from core import units
from core.i18n import tr

COL_NAME, COL_HEIGHT = range(2)


def height_text(z: float) -> str:
    return units.localized(units.format_signed_level(
        z, units.model_unit(), units.model_precision()))


class LevelsSection(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self._window = window
        self._updating = False
        self._stale = False
        box = QVBoxLayout(self)
        box.setContentsMargins(8, 6, 8, 6)
        row = QHBoxLayout()
        row.addWidget(QLabel(f"<b>{tr('Levels')}</b>"))
        row.addStretch(1)
        self.show_here = QCheckBox(tr("Show levels"))
        self.show_here.setToolTip(tr("In the view you are in: each view "
                                     "keeps its own choice."))
        self.show_here.clicked.connect(self._show_in_view)
        row.addWidget(self.show_here)
        box.addLayout(row)
        self.entry = QLineEdit()
        self.entry.setPlaceholderText(tr("Height and Enter: 3"))
        self.entry.setToolTip(tr("Type a height and Enter, in any order. A "
                                 "name may go before it: Terrain -1.5"))
        self.entry.setAccessibleName(tr("New level"))
        self.entry.returnPressed.connect(self.add_typed)
        box.addWidget(self.entry)
        self.table = QTableWidget(0, 2)
        self.table.setFrameShape(QFrame.NoFrame)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().hide()
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(26)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(COL_NAME, QHeaderView.Stretch)
        head.setSectionResizeMode(COL_HEIGHT, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked
                                   | QAbstractItemView.EditKeyPressed)
        self.table.setToolTip(tr("Double-click to change; Del deletes"))
        self.table.itemChanged.connect(self._edited)
        delete = QShortcut(QKeySequence.Delete, self.table)
        delete.setContext(Qt.WidgetShortcut)
        delete.activated.connect(self.remove_selected)
        box.addWidget(self.table, 1)
        self.refresh()

    # ---- the document ---------------------------------------------------------
    def _scene(self):
        return self._window.viewport.scene

    def _store(self, items, shown=None) -> None:
        from core.history import SetPluginDataCommand
        if shown is None:
            shown = L.shown_in(self._scene())
        self._window.viewport.history.execute(
            SetPluginDataCommand(L.KEY, L.payload(items, shown)))
        self.refresh()
        for vp in self._window.shown_viewports():
            vp.update()

    def _view(self):
        return L.view_key(self._scene(), self._window._active_view().camera)

    def _show_in_view(self, on: bool) -> None:
        shown = set(L.shown_in(self._scene())) - {self._view()}
        self._store(L.items_of(self._scene()),
                    shown | {self._view()} if on else shown)

    def sync_view(self) -> None:
        """The switch as the view being worked in has it; off and greyed
        from above and below, where a level is no line."""
        view = self._view()
        self.show_here.setEnabled(view is not None)
        self.show_here.setChecked(view in L.shown_in(self._scene()))

    def _say(self, text: str) -> None:
        self._window.statusBar().showMessage(text, 5000)

    def add_typed(self) -> None:
        """Enter in the field: one more level, and the field ready for the
        next. A height there is already only selects its level."""
        read = L.read_entry(self.entry.text())
        if read is None:
            self._say(tr("Type a height, for example 3 or -1.5"))
            self.entry.selectAll()
            return
        name, z = read
        items = L.items_of(self._scene())
        if not any(abs(lv["z"] - z) < L.SAME for lv in items):
            self._store(items + [{"name": name, "z": z}])
        self.entry.clear()
        for row, lv in enumerate(L.items_of(self._scene())):
            if abs(lv["z"] - z) < L.SAME:
                self.table.selectRow(row)

    def remove_selected(self) -> None:
        rows = {i.row() for i in self.table.selectedItems()}
        if rows:
            self._store([lv for i, lv in enumerate(L.items_of(self._scene()))
                         if i not in rows])

    def _edited(self, item) -> None:
        if self._updating:
            return
        items = L.items_of(self._scene())
        row, text = item.row(), item.text().strip()
        if item.column() == COL_NAME:
            if text == L.levels_of(self._scene())[row]["name"]:
                return
            items[row]["name"] = text        # emptied: by its place again
        else:
            z = L.read_height(text)
            taken = z is not None and any(
                abs(lv["z"] - z) < L.SAME
                for i, lv in enumerate(items) if i != row)
            if z is None or taken:
                self._say(tr("There is a level at that height already")
                          if taken
                          else tr("Type a height, for example 3 or -1.5"))
                self.refresh()
                return
            items[row]["z"] = z
        # After the editor closes: the list is filled again, in its order.
        QTimer.singleShot(0, self, lambda: self._store(items))

    # ---- showing --------------------------------------------------------------
    def on_scene_changed(self) -> None:
        if not self.isVisible():
            self._stale = True
        elif self.table.state() != QAbstractItemView.EditingState:
            self.refresh()

    def showEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().showEvent(event)
        if self._stale:
            self.refresh()

    def refresh(self) -> None:
        self._stale = False
        levels = L.levels_of(self._scene())
        self._updating = True
        try:
            self.table.setRowCount(len(levels))
            for row, lv in enumerate(levels):
                self.table.setItem(row, COL_NAME, QTableWidgetItem(lv["name"]))
                cell = QTableWidgetItem(height_text(lv["z"]))
                cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(row, COL_HEIGHT, cell)
        finally:
            self._updating = False
        self.sync_view()


class ProjectDock(QDockWidget):
    """Sidebar tab **Project**, before Properties."""

    def __init__(self, window) -> None:
        super().__init__(tr("Project panel"), window)
        self.setObjectName("tray_project")
        self.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.setFeatures(QDockWidget.DockWidgetMovable
                         | QDockWidget.DockWidgetClosable)
        self.levels = LevelsSection(window)
        self.setWidget(self.levels)
        self.setMinimumWidth(240)

    def on_scene_changed(self) -> None:
        self.levels.on_scene_changed()

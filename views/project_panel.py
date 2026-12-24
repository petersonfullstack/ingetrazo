# SPDX-License-Identifier: GPL-3.0-or-later
"""The side tray's **Project** tab. Its first section is the levels: a name, a
height and Add, in any order — the list keeps them by height. There each is
renamed, moved or deleted."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDockWidget,
                               QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QToolButton, QVBoxLayout,
                               QWidget)

from core import levels as L
from core import units
from core.i18n import tr

COL_NAME, COL_HEIGHT, COL_DELETE = range(3)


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
        row = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("Level name"))
        self.name.setAccessibleName(tr("Level name"))
        self.height = QLineEdit()
        self.height.setPlaceholderText(tr("Height"))
        self.height.setAccessibleName(tr("Height"))
        self.height.setMaximumWidth(80)
        self.add_button = QPushButton(tr("Add"))
        # Enter goes along the row: the name, its height, one more level.
        self.name.returnPressed.connect(self.height.setFocus)
        self.height.returnPressed.connect(self.add)
        self.add_button.clicked.connect(self.add)
        row.addWidget(self.name, 1)
        row.addWidget(self.height)
        row.addWidget(self.add_button)
        box.addLayout(row)
        self.table = QTableWidget(0, 3)
        self.table.setFrameShape(QFrame.NoFrame)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().hide()
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(26)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(COL_NAME, QHeaderView.Stretch)
        head.setSectionResizeMode(COL_HEIGHT, QHeaderView.ResizeToContents)
        head.setSectionResizeMode(COL_DELETE, QHeaderView.Fixed)
        self.table.setColumnWidth(COL_DELETE, 26)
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

    def add(self) -> None:
        """One more level, and the fields ready for the next. With no name
        it is called by its place."""
        z = L.read_height(self.height.text())
        items = L.items_of(self._scene())
        if z is None or any(abs(lv["z"] - z) < L.SAME for lv in items):
            self._say(tr("Type a height, for example 3 or -1.5") if z is None
                      else tr("There is a level at that height already"))
            self.height.setFocus()
            self.height.selectAll()
            return
        self._store(items + [{"name": self.name.text().strip(), "z": z}])
        self.name.clear()
        self.height.clear()
        self.name.setFocus()

    def _delete(self, z: float) -> None:
        self._store([lv for lv in L.items_of(self._scene())
                     if abs(lv["z"] - z) >= L.SAME])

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
            if abs(items[row]["z"] - z) < L.SAME:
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
                button = QToolButton()
                button.setText("✕")
                button.setAutoRaise(True)
                button.setToolTip(tr("Delete the level"))
                # Once the click is over: the list is made again with it.
                button.clicked.connect(lambda _c=False, z=lv["z"]:
                                       QTimer.singleShot(
                                           0, self, lambda: self._delete(z)))
                self.table.setCellWidget(row, COL_DELETE, button)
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

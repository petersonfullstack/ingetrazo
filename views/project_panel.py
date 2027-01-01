# SPDX-License-Identifier: GPL-3.0-or-later
"""The **Levels** tab of the side tray: a name, a height and Add, in any
order, the list keeps them by height."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QDockWidget,
                               QFrame, QHBoxLayout, QHeaderView, QLineEdit,
                               QPushButton, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from core import levels as L
from core import units
from core.i18n import tr
from views import project_look as look
from views import theme

#: The list grows to this many levels, then scrolls: the views follow it.
ROWS_SHOWN = 8

COL_NAME, COL_HEIGHT, COL_PLAN, COL_DELETE = range(4)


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
        box.setSpacing(8)
        row = QHBoxLayout()
        row.addStretch(1)
        self.show_here = look.Switch(tr("Show levels"))
        self.show_here.setToolTip(tr("In the view you are in: each view "
                                     "keeps its own choice."))
        self.show_here.clicked.connect(self._show_in_view)
        row.addWidget(self.show_here)
        box.addLayout(row)
        # What the next level is: it stays as chosen from one to the next.
        kinds = QFrame()
        kinds.setObjectName("kinds")
        kinds.setFixedHeight(28)
        row = QHBoxLayout(kinds)
        row.setContentsMargins(2, 2, 2, 2)
        row.setSpacing(2)
        self.with_plan = QPushButton(tr("With floor plan"))
        self.with_plan.setToolTip(tr("The level gets its floor plan in "
                                     "Architecture"))
        self.reference = QPushButton(tr("Reference"))
        self.reference.setToolTip(tr("Only a height, for beams or lintels: "
                                     "it is not listed in Architecture"))
        choice = QButtonGroup(self)
        for button in (self.with_plan, self.reference):
            button.setCheckable(True)
            button.setFixedHeight(24)
            button.setCursor(Qt.PointingHandCursor)
            choice.addButton(button)
            row.addWidget(button, 1)
        self.with_plan.setChecked(True)
        box.addWidget(kinds)
        self._fields = QFrame()
        self._fields.setObjectName("new_level")
        self._fields.setFixedHeight(32)
        row = QHBoxLayout(self._fields)
        row.setContentsMargins(4, 3, 3, 3)
        row.setSpacing(5)
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("Level name"))
        self.name.setAccessibleName(tr("Level name"))
        self.height = QLineEdit()
        self.height.setPlaceholderText(tr("Height"))
        self.height.setAccessibleName(tr("Height"))
        self.height.setMaximumWidth(72)
        line = QFrame()
        line.setFixedSize(1, 18)
        self.add_button = QPushButton(tr("Add"))
        self.add_button.setObjectName("add_level")
        self.add_button.setFixedHeight(24)
        self.add_button.setCursor(Qt.PointingHandCursor)
        # Enter goes along the row: the name, its height, one more level.
        self.name.returnPressed.connect(self.height.setFocus)
        self.height.returnPressed.connect(self.add)
        self.add_button.clicked.connect(self.add)
        for field in (self.name, self.height):
            field.installEventFilter(self)
        row.addWidget(self.name, 1)
        row.addWidget(line)
        row.addWidget(self.height)
        row.addWidget(self.add_button)
        box.addWidget(self._fields)
        self.table = look.LevelTable(tr("No levels yet"))
        head = self.table.horizontalHeader()
        head.setMinimumSectionSize(20)
        head.setSectionResizeMode(COL_NAME, QHeaderView.Stretch)
        for column, width in ((COL_HEIGHT, 76), (COL_PLAN, 28),
                              (COL_DELETE, 28)):
            head.setSectionResizeMode(column, QHeaderView.Fixed)
            self.table.setColumnWidth(column, width)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked
                                   | QAbstractItemView.EditKeyPressed)
        self.table.itemChanged.connect(self._edited)
        self.table.cellClicked.connect(self._clicked)
        delete = QShortcut(QKeySequence.Delete, self.table)
        delete.setContext(Qt.WidgetShortcut)
        delete.activated.connect(self.remove_selected)
        box.addWidget(self.table)
        self.copy_button = QPushButton(tr("New, copied or tied storeys…"))
        self.copy_button.setToolTip(tr(
            "Many storeys at once, one copied to others, or typical storeys "
            "that change together."))
        self.copy_button.setCursor(Qt.PointingHandCursor)
        self.copy_button.clicked.connect(self._copy)
        box.addWidget(self.copy_button)
        self.refresh()

    def _copy(self) -> None:
        """The window that copies the level picked, or ties others to it."""
        from core import bim_link
        from views.load_dialogs import StoreysDialog
        reason = bim_link.of(self._scene()).asleep()
        if reason:
            self._say(reason)
            return
        rows = {i.row() for i in self.table.selectedItems()}
        items = L.levels_of(self._scene())
        StoreysDialog(self._window, items[min(rows)]["id"] if rows
                      else None).show()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 — Qt override
        """The two fields are one: its edge lights up with either."""
        if event.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self._fields.setProperty("typing", event.type() == QEvent.FocusIn)
            self._fields.style().unpolish(self._fields)
            self._fields.style().polish(self._fields)
        return super().eventFilter(obj, event)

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
        self._store(items + [{"name": self.name.text().strip(), "z": z,
                              "plan": self.with_plan.isChecked()}])
        self.name.clear()
        self.height.clear()
        self.name.setFocus()

    def _clicked(self, row: int, column: int) -> None:
        z = L.items_of(self._scene())[row]["z"]
        # Once the click is over: the list is made again with it.
        if column == COL_DELETE:
            QTimer.singleShot(0, self, lambda: self._delete(z))
        elif column == COL_PLAN:
            QTimer.singleShot(0, self, lambda: self.switch_plan(z))

    def switch_plan(self, z: float) -> None:
        """The level gets its floor plan, or stays as a reference alone."""
        items = L.items_of(self._scene())
        for lv in items:
            if abs(lv["z"] - z) < L.SAME:
                lv["plan"] = not lv["plan"]
        self._store(items)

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
                for column, text, tip in (
                        (COL_NAME, lv["name"],
                         tr("Double-click to change; Del deletes")),
                        (COL_HEIGHT, height_text(lv["z"]),
                         tr("Double-click to change; Del deletes")),
                        (COL_PLAN, "",
                         tr("Has a floor plan: click to keep the level only "
                            "as a reference") if lv["plan"] else
                         tr("Only a reference: click to give the level its "
                            "floor plan")),
                        (COL_DELETE, "", tr("Delete the level"))):
                    cell = QTableWidgetItem(text)
                    cell.setToolTip(tip)
                    if column in (COL_PLAN, COL_DELETE):
                        cell.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    if column == COL_PLAN:
                        cell.setData(Qt.UserRole, lv["plan"])
                    self.table.setItem(row, column, cell)
        finally:
            self._updating = False
        rows = min(max(len(levels), 1), ROWS_SHOWN)
        self.table.setFixedHeight(
            rows * self.table.verticalHeader().defaultSectionSize() + 2)
        self.sync_view()


def _page(section) -> QWidget:
    page = QWidget()
    page.setObjectName("project_page")
    theme.style(page, look.SHEET)
    box = QVBoxLayout(page)
    box.setContentsMargins(0, 0, 0, 0)
    box.addWidget(section)
    return page


class _ProjectTab(QDockWidget):
    def __init__(self, title, name, window, section) -> None:
        super().__init__(title, window)
        self.setObjectName(name)
        self.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.setFeatures(QDockWidget.DockWidgetMovable
                         | QDockWidget.DockWidgetClosable)
        self.setWidget(_page(section))
        self.setMinimumWidth(240)


class LevelsDock(_ProjectTab):
    """Sidebar tab **Levels**, the first one."""

    def __init__(self, window) -> None:
        self.levels = LevelsSection(window)
        super().__init__(tr("Levels"), "tray_levels", window, self.levels)
        self.widget().layout().addStretch(1)

    def on_scene_changed(self) -> None:
        self.levels.on_scene_changed()
        scene = self.levels._scene()
        if scene.plan_cut is not None and all(
                abs(lv["z"] - scene.plan_cut.level) >= L.SAME
                for lv in L.items_of(scene) if lv["plan"]):
            scene.plan_cut = None               # its plan is gone

    def sync_view(self) -> None:
        self.levels.sync_view()

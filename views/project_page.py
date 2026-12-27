# SPDX-License-Identifier: GPL-3.0-or-later
"""A page of the project over the modelling area: a table, a sheet, a legend
or a detail of the navigator, on its own ground, to move about and to export.
The model stays under it, as it was."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView,
                               QLabel, QPushButton, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from core.bim_engine import EngineError, EngineRefused
from core.i18n import tr
from views import panel_look, project_look, ribbon_icons, theme
from views.drawing_paint import Drawing


class Paper(QWidget):
    """A drawing on white: the wheel zooms, a drag moves, a double click
    fits."""

    def __init__(self) -> None:
        super().__init__()
        self._drawing = None
        self._paper = None
        self._unit = 1.0
        self._zoom, self._origin = 1.0, QPointF()
        self._held = None
        self._fitted = False
        self.setMouseTracking(True)

    def show_drawing(self, answer: dict, paper=None, scale=1) -> None:
        """``paper``: the sheet's size in millimetres, whose drawing is in
        millimetres too; without it, metres at that ``scale``."""
        first = self._drawing is None
        self._drawing, self._paper = Drawing(answer), paper
        #: Millimetres of paper in a unit of the drawing.
        self._unit = 1.0 if paper else 1000.0 / scale
        if first:
            self.fit()
        self.update()

    def clear(self) -> None:
        self._drawing = None

    def _room(self):
        if self._paper:
            return (0.0, 0.0, *self._paper)
        return self._drawing.box or (0.0, 0.0, 1.0, 1.0)

    def fit(self) -> None:
        if self._drawing is None or self.width() < 50:
            self._fitted = False
            return
        x0, y0, x1, y1 = self._room()
        wide, high = max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)
        self._zoom = 0.92 * min(self.width() / wide, self.height() / high)
        self._origin = QPointF(
            (self.width() - wide * self._zoom) / 2 - x0 * self._zoom,
            (self.height() + high * self._zoom) / 2 + y0 * self._zoom)
        self._fitted = True
        self.update()

    def resizeEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().resizeEvent(event)
        if not self._fitted or event.oldSize().width() < 50:
            self.fit()

    def wheelEvent(self, event) -> None:  # noqa: N802 — Qt override
        k = 1.0015 ** event.angleDelta().y()
        at = event.position()
        self._origin = at + (self._origin - at) * k
        self._zoom *= k
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt override
        self._held = event.position()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self._held is not None and event.buttons():
            self._origin += event.position() - self._held
            self._held = event.position()
            self.update()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802 — Qt override
        self._held = None

    def mouseDoubleClickEvent(self, _event) -> None:  # noqa: N802
        self.fit()

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        p = QPainter(self)
        if self._paper:
            p.fillRect(self.rect(), project_look.ink(self, 40))
            wide, high = (k * self._zoom for k in self._paper)
            sheet = QRectF(self._origin.x(), self._origin.y() - high, wide,
                           high)
            p.fillRect(sheet.translated(3, 3), QColor(0, 0, 0, 40))
            p.fillRect(sheet, Qt.white)
        else:
            p.fillRect(self.rect(), Qt.white)
        if self._drawing is not None:
            self._drawing.paint(p, self._zoom, self._origin,
                                self._zoom / self._unit)
        p.end()


class ProjectPage(QWidget):
    """The page over the modelling area, with its name, its exports and the
    cross that closes it."""

    def __init__(self, window) -> None:
        super().__init__(window._doc_area)
        self._window = window
        self.view: int | None = None
        self._category = ""
        self._answer = None
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(14, 8, 10, 8)
        head.setSpacing(8)
        self.name = QLabel()
        self.name.setObjectName("page_name")
        head.addWidget(self.name, 1)
        self.csv = QPushButton(tr("Spreadsheet…"))
        self.csv.clicked.connect(self._export_table)
        self.pdf = QPushButton(tr("PDF…"))
        self.pdf.clicked.connect(self._export_pdf)
        close = QPushButton()
        close.setIcon(ribbon_icons.icon("close", 16))
        close.setIconSize(QSize(16, 16))
        close.setToolTip(tr("Back to the model"))
        close.clicked.connect(self.close_page)
        self.define = QPushButton(tr("Fields and Sorting…"))
        self.define.clicked.connect(self._define)
        for button in (self.define, self.csv, self.pdf, close):
            button.setCursor(Qt.PointingHandCursor)
            head.addWidget(button)
        box.addLayout(head)
        self.pages = QStackedWidget()
        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setDefaultAlignment(
            Qt.AlignLeft | Qt.AlignVCenter)
        self.table.itemSelectionChanged.connect(self._row_picked)
        self.paper = Paper()
        self.pages.addWidget(self.table)
        self.pages.addWidget(self.paper)
        box.addWidget(self.pages, 1)
        self.setAutoFillBackground(True)
        theme.style(self, panel_look.SHEET + """
QLabel#page_name {{ font-size: 14px; font-weight: 600; }}
QTableWidget {{ background: palette(base); border: none;
    alternate-background-color: palette(alternate-base);
    selection-background-color: rgba({accent_rgb}, 46);
    selection-color: palette(window-text); }}
QHeaderView::section {{ background: palette(window); color: {muted};
    border: none; border-bottom: 1px solid palette(mid); padding: 7px 10px; }}
QTableWidget::item {{ padding: 0 10px; }}""")
        window._doc_area.installEventFilter(self)
        self._busy = False
        self.hide()

    # ---- opening --------------------------------------------------------------
    def eventFilter(self, _area, event) -> bool:  # noqa: N802 — Qt override
        if event.type() == event.Type.Resize and self.isVisible():
            self._place()
        return False

    def _place(self) -> None:
        stack = self._window._doc_stack
        self.setGeometry(stack.geometry())
        self.raise_()

    def open_page(self, view: int, known: dict) -> None:
        self.view, self._category = view, known["category"]
        self.paper.clear()
        self.refresh()
        self._place()
        self.show()
        self._window.tray.properties_changed()

    def close_page(self) -> None:
        if self.isVisible():
            self.view = None
            self.hide()
            self._window._sync_project_tabs()

    def refresh(self) -> None:
        """The page as the project is now."""
        if self.view is None:
            return
        link = self._window.viewport.scene.bim
        if link is None or not link.awake:
            self.close_page()
            return
        try:
            known = link.query("view_get", view=self.view)
            self.name.setText(known["name"])
            if self._category == "schedule":
                self._fill(link.ask("schedule", view=self.view))
                self.pages.setCurrentWidget(self.table)
            elif self._category == "sheet":
                self._answer = link.ask("sheet", view=self.view)
                self.paper.show_drawing(self._answer["drawing"],
                                        self._answer["paper"])
                self.pages.setCurrentWidget(self.paper)
            else:
                self._answer = link.ask("drawing", view=self.view)
                self.paper.show_drawing(self._answer,
                                        scale=self._answer["scale"])
                self.pages.setCurrentWidget(self.paper)
        except (EngineError, EngineRefused):
            self.close_page()                    # the view is gone
            return
        self.csv.setVisible(self._category == "schedule")
        self.define.setVisible(self._category == "schedule")
        self.pdf.setVisible(self._category != "schedule")

    def _define(self) -> None:
        from views.schedule_dialog import ScheduleDialog
        ScheduleDialog(self._window, self.view).show()

    def _fill(self, table: dict) -> None:
        self._answer = table
        self._busy = True
        rows = list(table["rows"])
        if any(table["totals"]):
            rows.append({"of": 0, "cells": table["totals"], "footer": True,
                         "heading": False})
        self.table.clear()
        self.table.setColumnCount(len(table["headers"]))
        self.table.setRowCount(len(rows))
        self.table.setHorizontalHeaderLabels(table["headers"])
        for r, row in enumerate(rows):
            for c, text in enumerate(row["cells"]):
                item = QTableWidgetItem(text)
                item.setData(Qt.UserRole, row["of"])
                if row["heading"] or row["footer"]:
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                if text[:1].isdigit() and c:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(r, c, item)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setStretchLastSection(True)
        self._busy = False

    def _row_picked(self) -> None:
        """The elements of the rows picked, selected in the model."""
        if self._busy:
            return
        scene = self._window.viewport.scene
        link = scene.bim
        ids = {i.data(Qt.UserRole) for i in self.table.selectedItems()}
        groups = [link.shown[link.id_of(n)].group for n in ids
                  if link.id_of(n) in link.shown]
        scene.selection.clear()
        scene.selection.update(groups)
        self._window.viewport.notify_scene_changed()

    # ---- taking it out ----------------------------------------------------------
    def _ask_path(self, ending: str, what: str) -> str:
        from views import filedialogs
        name = self.name.text().replace("/", "-")
        path, _f = filedialogs.getSaveFileName(
            self._window, tr("Export"), f"{name}{ending}", what)
        return path if not path or path.lower().endswith(ending) \
            else path + ending

    def _export_table(self) -> None:
        path = self._ask_path(".csv", tr("Spreadsheet (*.csv)"))
        if path:
            save_table(self._answer, path)

    def _export_pdf(self) -> None:
        path = self._ask_path(".pdf", "PDF (*.pdf)")
        if path:
            link = self._window.viewport.scene.bim
            save_pdf(link, self.view, self._category, path)


def save_table(table: dict, path: str) -> None:
    """The table as a CSV any spreadsheet of the country opens."""
    import csv

    from PySide6.QtCore import QLocale
    comma = QLocale().decimalPoint() == ","
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f, delimiter=";" if comma else ",")
        out.writerow(table["headers"])
        for row in table["rows"]:
            out.writerow(row["cells"])
        if any(table["totals"]):
            out.writerow(table["totals"])


def save_pdf(link, view: int, category: str, path: str) -> None:
    """The sheet or the view as the engine writes it, in vectors."""
    link.ready()
    if category == "sheet":
        link.write("sheet_export", sheet=view, path=path)
    else:
        link.write("view_export", view=view, path=path)

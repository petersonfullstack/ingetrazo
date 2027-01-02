# SPDX-License-Identifier: GPL-3.0-or-later
"""A page of the project over the modelling area: a table, a sheet, a legend
or a detail of the navigator, on its own ground, to move about and to export.
The model stays under it, as it was."""
from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView,
                               QLabel, QMenu, QMessageBox, QPushButton,
                               QStackedWidget,
                               QTableWidget, QTableWidgetItem, QToolButton,
                               QVBoxLayout, QWidget)

from core import calc_sheets, calc_store, sheet_views
from core.bim_engine import EngineError, EngineRefused
from core.composition import Composicion
from core.i18n import tr
from core.sheet_props import title_of
from views import (panel_look, project_look, ribbon_icons, sheet_drawing,
                   theme)
from views.drawing_paint import Drawing
from views.icons import tool_icon
from views.sheet_page import TOOLS, SheetDesk, Waiting, shelf_of

#: The keys of the navigator that go on a sheet.
PUT = ("view", "piece", "table", "three")


class Paper(QWidget):
    """A drawing on white: the wheel zooms, a drag moves, a double click
    fits. On a sheet a view is dragged by itself, taken off with Delete and
    opened with a double click."""

    #: ``(view, its new centre in millimetres)``.
    moved = Signal(int, list)
    removed = Signal(int)
    opened = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._drawing = None
        self._paper = None
        self._unit = 1.0
        self._zoom, self._origin = 1.0, QPointF()
        self._held = None
        self._fitted = False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        #: The views on a sheet, to pick and to drag, and the one picked.
        self._placed: list = []
        self.picked: int | None = None
        self._drag = None

    def show_placed(self, placed) -> None:
        """``placed``: ``[{"view", "center", "half"}]`` in millimetres."""
        self._placed = list(placed)
        if self.picked not in {p["view"] for p in self._placed}:
            self.picked = None
        self.update()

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

    def _on_paper(self, at: QPointF) -> tuple:
        return ((at.x() - self._origin.x()) / self._zoom,
                (self._origin.y() - at.y()) / self._zoom)

    def _under(self, at: QPointF) -> dict | None:
        x, y = self._on_paper(at)
        return next((p for p in reversed(self._placed)
                     if abs(x - p["center"][0]) <= p["half"][0]
                     and abs(y - p["center"][1]) <= p["half"][1]), None)

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt override
        self._held = event.position()
        under = (self._under(event.position())
                 if event.button() == Qt.LeftButton else None)
        self.picked = under and under["view"]
        self._drag = (under, QPointF()) if under else None
        self.update()

    def keyPressEvent(self, event) -> None:  # noqa: N802 — Qt override
        if (event.key() in (Qt.Key_Delete, Qt.Key_Backspace)
                and self.picked is not None):
            self.removed.emit(self.picked)
        else:
            super().keyPressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self._drag = (self._drag[0], event.position() - self._held)
            self.update()
        elif self._held is not None and event.buttons():
            self._origin += event.position() - self._held
            self._held = event.position()
            self.update()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802 — Qt override
        self._held = None
        if self._drag is None:
            return
        (one, by), self._drag = self._drag, None
        if by.manhattanLength() > 4:
            self.moved.emit(one["view"], [
                one["center"][0] + by.x() / self._zoom,
                one["center"][1] - by.y() / self._zoom])
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        under = self._under(event.position())
        if under is not None:
            self.opened.emit(under["view"])
        else:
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
        self._frame_picked(p)
        p.end()

    def _frame_picked(self, p) -> None:
        """The outline of the view picked on the sheet, where it is being
        dragged to."""
        from views.theme import accent_color
        one = next((v for v in self._placed if v["view"] == self.picked),
                   None)
        if one is None:
            return
        x, y = one["center"]
        w, h = one["half"]
        box = QRectF(self._origin.x() + (x - w) * self._zoom,
                     self._origin.y() - (y + h) * self._zoom,
                     2 * w * self._zoom, 2 * h * self._zoom)
        if self._drag is not None:
            box.translate(self._drag[1])
        p.setPen(QPen(accent_color(), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRect(box)


class _Strokes(QWidget):
    """A drawing of the structure by itself, as large as it goes; the wheel
    zooms and a drag moves."""

    def __init__(self) -> None:
        super().__init__()
        self._item = self._picture = None
        self._zoom, self._by, self._held = 1.0, QPointF(), None

    @property
    def item(self):
        """The drawing or the table shown; None for a picture."""
        return self._item

    def show_item(self, item) -> None:
        item.rule, self._item, self._picture = "", item, None
        self._zoom, self._by = 1.0, QPointF()
        self.update()

    def show_picture(self, picture) -> None:
        self._item, self._picture = None, picture
        self._zoom, self._by = 1.0, QPointF()
        self.update()

    def wheelEvent(self, event) -> None:  # noqa: N802 — Qt override
        k = 1.0015 ** event.angleDelta().y()
        at = event.position() - QPointF(self.width(), self.height()) / 2
        self._by = at + (self._by - at) * k
        self._zoom *= k
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt override
        self._held = event.position()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self._held is not None:
            self._by += event.position() - self._held
            self._held = event.position()
            self.update()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        self._held = None

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing
                         | QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), Qt.white)
        one = self._item
        if one is None and self._picture is None:
            return
        w, h = (one.w_mm, one.h_mm) if one is not None else (
            self._picture.width(), self._picture.height())
        k = .94 * min(self.width() / max(w, 1), self.height() / max(h, 1)
                      ) * self._zoom
        p.translate(self.width() / 2 + self._by.x() - w * k / 2,
                    self.height() / 2 + self._by.y() - h * k / 2)
        p.scale(k, k)
        if one is None:
            p.drawImage(0, 0, self._picture)
            return
        comp = Composicion()
        comp.drawings = [one]
        sheet_drawing.paint(p, one, comp)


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
        self.put = QPushButton(tr("Place View…"))
        self.put.setMenu(QMenu(self.put))
        self.put.menu().aboutToShow.connect(self._views_to_put)
        self.dxf = QPushButton(tr("DXF…"))
        self.dxf.clicked.connect(self._export_dxf)
        self.tools = QWidget()
        bar = QHBoxLayout(self.tools)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(2)
        for mode, icon, words in TOOLS:
            tool = QToolButton()
            tool.setIcon(tool_icon(icon))
            tool.setToolTip(tr(words))
            tool.setAccessibleName(tr(words))
            tool.setAutoRaise(True)
            tool.clicked.connect(lambda _on=False, m=mode: self._tool(m))
            bar.addWidget(tool)
        head.addWidget(self.tools)
        for button in (self.put, self.define, self.csv, self.pdf, self.dxf,
                       close):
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
        self.paper.moved.connect(lambda view, at: self._sheet(
            "sheet_viewport_set", view=view, center=at))
        self.paper.removed.connect(lambda view: self._sheet(
            "sheet_remove_viewport", view=view))
        self.paper.opened.connect(
            lambda view: window.open_project_view(("view", view)))
        self.pages.addWidget(self.table)
        self.pages.addWidget(self.paper)
        self.desk = SheetDesk(window)
        self.pages.addWidget(self.desk)
        #: The sheet of the document open here, and the drawing of the
        #: structure, by its key, that is only looked at.
        self.sheet = None
        self.piece: tuple | None = None
        self.look = _Strokes()
        self.pages.addWidget(self.look)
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

    def open_sheet(self, comp) -> None:
        """A sheet of the document, to lay views on and to write on."""
        self.view, self.piece, self._category = None, None, "paper"
        self.sheet = comp
        self._place()
        self.show()
        self.refresh()
        self.desk.open(comp)
        self._window._sync_project_tabs()

    def open_piece(self, key: tuple) -> bool:
        """A drawing or a table of the structure by itself, to look at."""
        scene = self._window.viewport.scene
        with Waiting():
            item = sheet_views.item_for(scene, shelf_of(scene),
                                        Composicion(), key)
            if item is None or key[0] == "three":
                picture = self._seen_in_3d(item) if item is not None else None
                if picture is None:
                    return False
                self.look.show_picture(picture)
            else:
                self.look.show_item(item)
        self.view, self.sheet, self._category = None, None, "piece"
        self.piece = tuple(key)
        self.name.setText(title_of(item))
        self._buttons()
        self.pages.setCurrentWidget(self.look)
        self._place()
        self.show()
        self._window._sync_project_tabs()
        self._piece_checked()
        return True

    def _piece_checked(self) -> None:
        """Whether what is looked at passes, worked out beside the program."""
        item, shelf = self.look.item, shelf_of(self._window.viewport.scene)
        if self.piece is None or item is None or not item.pieces:
            return
        if shelf.checking(SimpleNamespace(drawings=[item])):
            QTimer.singleShot(500, self, self._piece_checked)
        else:
            self._window.tray.properties_changed()

    def _seen_in_3d(self, frame):
        """A view of the structure as it is on a sheet."""
        return self._window._ensure_composer().render_frame(frame)

    def _tool(self, mode: str) -> None:
        self._window._ensure_composer().canvas.clearSelection()
        self._window._ensure_composer()._set_tool_mode(mode)
        self._window._ensure_composer()._view.setFocus()

    def _buttons(self) -> None:
        kind = self._category
        self.csv.setVisible(kind == "schedule")
        self.define.setVisible(kind == "schedule")
        self.put.setVisible(kind in ("sheet", "paper"))
        self.pdf.setVisible(kind not in ("schedule", "piece"))
        self.dxf.setVisible(kind == "paper")
        self.tools.setVisible(kind == "paper")

    def open_page(self, view: int, known: dict) -> None:
        self._leave()
        self.view, self._category = view, known["category"]
        self.paper.clear()
        self.refresh()
        self._place()
        self.show()
        self._window.tray.properties_changed()

    def _leave(self) -> None:
        self.desk.release()
        self.sheet = self.piece = None

    def close_page(self) -> None:
        if self.isVisible() or self.sheet is not None:
            self._leave()
            self.view = None
            self.hide()
            self._window._sync_project_tabs()
            self._window._refresh_sheet_tabs()

    def refresh(self) -> None:
        """The page as the project is now."""
        if self.sheet is not None:
            if not any(c is self.sheet for c in
                       self._window.viewport.scene.compositions):
                self.close_page()         # it is gone
                return
            self.name.setText(self.sheet.name)
            self._buttons()
            self.desk.model_changed()
            self.pages.setCurrentWidget(self.desk)
            return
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
                self.paper.show_placed(self._answer["viewports"])
                self.pages.setCurrentWidget(self.paper)
            else:
                self.paper.show_placed(())
                self._answer = link.ask("drawing", view=self.view)
                self.paper.show_drawing(self._answer,
                                        scale=self._answer["scale"])
                self.pages.setCurrentWidget(self.paper)
        except (EngineError, EngineRefused):
            self.close_page()                    # the view is gone
            return
        self._buttons()

    def _sheet(self, command: str, **args) -> None:
        """A change of the sheet shown."""
        from core.bim_link import BimCommand
        sheet = self.view
        self._window.run_bim(BimCommand(lambda link, _s: link.run(
            command, sheet=sheet, **args)))
        self.refresh()

    def _views_to_put(self) -> None:
        """The views that may go on the sheet: those of no sheet yet; on one
        of the document, all those of the navigator, by their branches."""
        from core.bim_sheet import view_look
        link, menu = self._window.viewport.scene.bim, self.put.menu()
        menu.clear()
        if self.sheet is not None:
            for kind in self._window.navigator_dock.navigator.branches():
                if kind["kind"] == "Sheet" or not kind["views"]:
                    continue
                if kind["kind"] == "piece":     # not read yet
                    menu.addAction(ribbon_icons.icon(kind["icon"], 16), kind[
                        "views"][0]["name"]).triggered.connect(
                            lambda _on=False: self._window
                            .open_project_view(("read",)))
                    continue
                part = menu.addMenu(ribbon_icons.icon(kind["icon"], 16),
                                    kind["name"])
                for view in kind["views"]:
                    if view["key"][0] in PUT:
                        part.addAction(view["name"]).triggered.connect(
                            lambda _on=False, k=view["key"]:
                            self.desk.put(k))
            return
        views = link.query("views_list")
        there = {p["view"] for v in views if v["category"] == "sheet"
                 for p in link.query("view_get", view=v["id"])["params"][
                     "viewports"]}
        for v in views:
            if v["category"] == "sheet" or v["id"] in there:
                continue
            icon, about = view_look(link, link.query("view_get",
                                                     view=v["id"]))
            menu.addAction(ribbon_icons.icon(icon, 16),
                           f"{v['name']}  ·  {about}", lambda n=v["id"]:
                           self._sheet("sheet_place_view", view=n))
        if menu.isEmpty():
            menu.addAction(tr("Every view is on a sheet")).setEnabled(False)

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
        from views.filedialogs import file_dialogs as filedialogs
        name = self.name.text().replace("/", "-")
        path, _f = filedialogs.getSaveFileName(
            self._window, tr("Export"), f"{name}{ending}", what)
        return path if not path or path.lower().endswith(ending) \
            else path + ending

    def _export_table(self) -> None:
        path = self._ask_path(".csv", tr("Spreadsheet (*.csv)"))
        if path:
            save_table(self._answer, path)

    def _export_dxf(self) -> None:
        from formats import draft_dxf
        path = self._ask_path(".dxf", "DXF (*.dxf)")
        if path and self._goes_out():
            scene = self._window.viewport.scene
            left = calc_sheets.not_in_files([self.sheet])
            try:
                draft_dxf.document([self.sheet], (calc_store.section(
                    scene, "sheets") or {}).get("layers"), scene.bim
                    ).saveas(path)
            except OSError as why:
                self._not_saved(path, why)
                return
            self._window.statusBar().showMessage(tr(
                "Saved in {name}.", name=path) + (" " + tr(
                    "Not in a DXF: {what}. They go in the PDF.",
                    what=", ".join(left)) if left else ""), 12000)

    def _goes_out(self) -> bool:
        """The sheet as the model is; else the user says whether it goes out
        all the same."""
        why = self.desk.final()
        return not why or QMessageBox.question(
            self._window, tr("Export"), why + "\n\n" + tr(
                "Export it all the same?")) == QMessageBox.Yes

    def _not_saved(self, path, why) -> None:
        QMessageBox.warning(self._window, tr("Export"), tr(
            "{name} was not saved: {why}", name=path, why=why))

    def _export_sheet(self) -> None:
        path = self._ask_path(".pdf", "PDF (*.pdf)")
        if path and self._goes_out():
            try:                          # one open in a reader is not written
                with open(path, "ab"):
                    pass
            except OSError as why:
                self._not_saved(path, why)
                return
            self._window._ensure_composer().export_all_pdf(path, [self.sheet])
            self._window.statusBar().showMessage(tr(
                "Saved in {name}.", name=path), 5000)

    def _export_pdf(self) -> None:
        if self.sheet is not None:
            self._export_sheet()
            return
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

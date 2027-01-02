# SPDX-License-Identifier: GPL-3.0-or-later
"""A sheet opened in the modelling area, as the plans are: the canvas of the
composer with the tools a sheet needs over it. Views and tables are dragged
to it from the project navigator, or chosen from «Add view»; what is selected
on it has its properties in the Properties panel."""
from __future__ import annotations

import json
import math

from PySide6.QtCore import QEvent, QMimeData, QObject, Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from core import sheet_views
from core.composition import AddItemCommand, DesenhoItem, MarcoVista
from core.i18n import tr

#: A view of the navigator being dragged, by its key.
VIEW_MIME = "application/x-ingetrazo-view"
#: The tools over the sheet: the composer's mode, its icon and its words.
TOOLS = (("select", "select", "Select"), ("cota", "dimension", "Dimension between two points"),
         ("cota_cadena", "dimension_chain", "Chain dimension"),
         ("texto", "text", "Text"), ("etiqueta", "comp_etiqueta", "Label"),
         ("linea", "line", "Line"))


def shelf_of(scene) -> sheet_views.Shelf:
    """The drawings of the structure of a document, kept with it."""
    kept = scene.__dict__.get("_sheet_shelf")
    if kept is None:
        kept = scene.__dict__["_sheet_shelf"] = sheet_views.Shelf(scene)
    return kept


def mime_of(key: tuple) -> QMimeData:
    data = QMimeData()
    data.setData(VIEW_MIME, json.dumps(list(key)).encode("utf-8"))
    return data


def key_in(data) -> tuple | None:
    if not data.hasFormat(VIEW_MIME):
        return None
    return tuple(json.loads(bytes(data.data(VIEW_MIME)).decode("utf-8")))


class Waiting:
    """The pointer that says so, while a drawing is made."""

    def __enter__(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)

    def __exit__(self, *_what):
        QApplication.restoreOverrideCursor()


class _Keys(QObject):
    """The keys of a sheet, before the window of the model takes them."""

    def __init__(self, composer) -> None:
        super().__init__(composer)
        self.composer = composer
        c = composer
        self.does = {QKeySequence(QKeySequence.Undo): c._on_undo,
                     QKeySequence(QKeySequence.Redo): c._on_redo,
                     QKeySequence(QKeySequence.Delete): c._on_delete_item,
                     QKeySequence("Ctrl+D"): c.duplicate_selected,
                     QKeySequence("Ctrl+G"): c.group_selected}
        self.plain = [QKeySequence(k) for k in (
            QKeySequence.Copy, QKeySequence.Cut, QKeySequence.Paste)]

    def eventFilter(self, _view, event) -> bool:  # noqa: N802 — Qt override
        if event.type() not in (QEvent.ShortcutOverride, QEvent.KeyPress):
            return False
        pressed = QKeySequence(event.keyCombination())
        item = self.composer.canvas.focusItem()
        if item is not None:              # words being written
            return False
        act = next((a for k, a in self.does.items() if k == pressed), None)
        if event.type() == QEvent.ShortcutOverride:
            if act is not None or pressed in self.plain:
                event.accept()
            return False
        if act is None:
            return False
        act()
        return True


class SheetDesk(QWidget):
    """Where the canvas of the composer is while a sheet is open here."""

    def __init__(self, window) -> None:
        super().__init__()
        self._window = window
        self.composer = None
        self.comp = None
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.timeout.connect(self._checks)
        self._fitted = 0.0                # the zoom with all of it in sight
        self._box = QVBoxLayout(self)
        self._box.setContentsMargins(0, 0, 0, 0)

    # ---- opening ----------------------------------------------------------------------
    def open(self, comp) -> None:
        composer = self._window._ensure_composer()
        if composer.isVisible():
            composer.hide()
        if self.composer is not composer:    # of another document
            self.release()
            self.composer = composer
            self._keys = _Keys(composer)
            composer.canvas.selectionChanged.connect(self._selected)
        self.comp = comp
        comps = self._window.viewport.scene.compositions
        composer.borrow(self)
        if composer.comp is not comp:
            composer.comp_combo.setCurrentIndex(comps.index(comp))
        area = composer._canvas_area
        if area.parentWidget() is not self:
            self._box.addWidget(area)
            composer._view.installEventFilter(self._keys)
        area.show()
        composer._view.setFocus()         # its keys are the sheet's
        QTimer.singleShot(0, self, self.fit)
        QTimer.singleShot(0, self, self.bring_up)

    def fit(self) -> None:
        if self.comp is not None:
            self.composer.zoom_fit_page()
            self._fitted = self.composer._view.transform().m11()
            self.composer._auto_render_stale()

    def resizeEvent(self, event) -> None:  # noqa: N802 — Qt override
        """The whole sheet stays in sight until the user zooms."""
        super().resizeEvent(event)
        if self.comp is not None and abs(
                self.composer._view.transform().m11() - self._fitted) < 1e-6:
            QTimer.singleShot(0, self, self.fit)

    def release(self) -> None:
        """The canvas goes back to the composer."""
        if self.composer is not None and self.comp is not None:
            self.composer._view.removeEventFilter(self._keys)
            self.composer._set_tool_mode("select")
            self.comp = None
            self.composer.take_back()

    def touched(self) -> None:
        """A drawing was put, drawn at another scale or brought back: its
        checks are to be seen to, once nothing more comes for a while."""
        if self.comp is not None:
            self.comp.seen = self.comp.seen.removesuffix(sheet_views.CHECKED)
            self._later.start(2500)

    def _checks(self) -> None:
        """The warnings of what does not pass, while the checks are made
        beside the program."""
        scene = self._window.viewport.scene
        shelf = shelf_of(scene)
        if self.comp is None or not sheet_views.of_structure(self.comp):
            return
        if sheet_views.late(scene, self.comp) or not shelf.ready():
            self.bring_up()               # drawn before the model changed
            return
        if shelf.stamp(self.comp):
            self.composer._rebuild_canvas()
        if shelf.checking(self.comp):
            self._later.start(800)
        else:
            self.comp.seen = sheet_views.mark(scene) + sheet_views.CHECKED
            self._selected()

    def final(self) -> str:
        """The sheet as it goes out; what keeps it from being as the model
        is, in words."""
        scene = self._window.viewport.scene
        with Waiting():
            why = sheet_views.finished(scene, shelf_of(scene), self.comp)
        self.composer._rebuild_canvas()
        return why

    def _selected(self) -> None:
        if self.comp is not None:
            self._window.tray.properties_changed()

    def picked(self):
        """The one thing selected on the sheet, or None."""
        if self.comp is None:
            return None
        item = self.composer._selected_item()
        return item.model if item is not None else None

    # ---- as the model is ----------------------------------------------------------------
    def bring_up(self) -> None:
        """Draws again what changed in the model since the sheet was last
        seen, and says it."""
        comp, scene = self.comp, self._window.viewport.scene
        if comp is None:
            return
        say = self._window.statusBar().showMessage
        n, gone, why = sheet_views.refresh_views(scene, comp), [], ""
        if sheet_views.late(scene, comp):
            say(tr("Checking the sheet against the model…"))
            QApplication.processEvents()
            with Waiting():
                more, gone, why = sheet_views.bring_up(scene, shelf_of(
                    scene), comp)
            n += more
            say(why or (tr("No longer in the structure: {names}. Delete "
                           "their drawings.", names=", ".join(gone)) if gone
                        else tr("{n} drawings of the sheet were brought up "
                                "to date.", n=n) if n else tr(
                                    "The sheet is as the model is.")),
                15000 if why or gone else 5000)
        if n:
            self.composer._rebuild_canvas()
            self._selected()

    def model_changed(self) -> None:
        """The views of the project on the sheet follow it at once."""
        scene = self._window.viewport.scene
        if self.comp is not None and sheet_views.refresh_views(
                scene, self.comp):
            self.composer._rebuild_canvas()

    # ---- what is put on it -----------------------------------------------------------------
    def put(self, key: tuple, x=None, y=None):
        """A view or a table of the navigator on the sheet; what was put."""
        scene, comp = self._window.viewport.scene, self.comp
        if sheet_views.of_structure(comp) and sheet_views.late(scene, comp):
            self.bring_up()               # the others, before one more
        say = self._window.statusBar().showMessage
        with Waiting():
            if key[0] == "view" and scene.bim.query("view_get", view=key[1])[
                    "category"] in ("3d", "three_d"):
                item = self._whole_model()
            else:
                item = sheet_views.item_for(scene, shelf_of(scene), comp,
                                            tuple(key))
        if item is None:
            say(tr("This view cannot go on a sheet."), 6000)
            return None
        free = sheet_views.put_at(comp, item, x, y)
        sheet_views.uid_of(item)
        item.z = self.composer._next_z()
        if isinstance(item, MarcoVista):
            item.title_number = self._next_number()
        if not sheet_views.of_structure(comp):
            comp.seen = sheet_views.mark(scene)
        self.composer.canvas.clearSelection()
        self.composer._pending_sel = item
        self.composer.history.execute(AddItemCommand(comp, item))
        self.touched()
        self.composer._view.setFocus()
        if isinstance(item, MarcoVista):
            QTimer.singleShot(0, self, self.composer._auto_render_stale)
        left, top, right, bottom = comp.sides_mm()
        w, h = comp.page_size_mm()
        if item.w_mm > w - left - right or item.h_mm > h - top - bottom:
            say(tr("It is larger than the sheet: choose a smaller scale in "
                   "its Properties, or a larger paper."), 8000)
            return item
        say(tr("«{name}» is on the sheet.", name=self._name_of(item)) if free
            else tr("There is no free place for it on the sheet: move it, or "
                    "choose a larger paper."), 6000)
        return item

    @staticmethod
    def _name_of(item) -> str:
        from core.sheet_props import title_of
        return title_of(item)

    def _next_number(self) -> str:
        from core import calc_sheets
        taken = {f.title_number for f in self.comp.frames} | {
            calc_sheets.number_of(self.comp, d) for d in self.comp.drawings
            if d.role != "table"}
        return next(str(k) for k in range(1, 9999) if str(k) not in taken)

    def _whole_model(self) -> MarcoVista:
        """The whole model in 3D."""
        from core import outliner
        from core.saved_views import SavedView
        from core.sheet_layout import PITCH, YAW
        scene = self._window.viewport.scene
        lo, hi = scene.bounds()
        middle = [0.0, 0.0, 0.0] if lo is None else [
            (lo.x() + hi.x()) / 2, (lo.y() + hi.y()) / 2,
            (lo.z() + hi.z()) / 2]
        yaw, pitch = math.radians(YAW), math.radians(PITCH)
        w, h = sheet_views.VIEW
        n = outliner.fit_scale(scene, SavedView("", middle, 50.0, yaw, pitch),
                               w, h)
        return MarcoVista(
            w_mm=w - 10, h_mm=h - 22, view_key="std:iso", scale_n=n,
            style="style:" + ("Colours by piece" if shelf_of(scene).there()
                              else "Shaded"), paper_bg=True,
            annotations=False, show_title=True, title_source="custom",
            title_text=tr("Model in 3D"), title_scale=False,
            title_style="badge", cam_target=middle, cam_yaw=yaw,
            cam_pitch=pitch)


def is_drawing(item) -> bool:
    """Whether the Properties panel itself knows the thing of a sheet; the
    others have the pages of the composer."""
    return isinstance(item, DesenhoItem) or (isinstance(item, MarcoVista)
                                             and item.title_style == "badge")

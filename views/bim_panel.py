# SPDX-License-Identifier: GPL-3.0-or-later
"""The **Properties** of what the BIM engine keeps: the elements selected,
the type of the next one while a tool that makes them is in hand, or the view
the navigator stands on — what it is, its type with **Edit type…** and its
groups of properties (core/bim_sheet.py)."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from core import (bim_link, bim_sheet, bim_types, bim_walls, road_sheet,
                  roads, sheet_props)
from core.composition import ComposerCommand, EditItemCommand
from core.i18n import tr
from views import ribbon_icons, theme
from views.property_table import PropertyTable
from views.sheet_page import is_drawing, shelf_of

#: The icon of each category, where it is not called as it.
ICONS = {
    "wallopening": "wall_opening", "foundation": "footing",
    "cabletray": "cable-tray", "roomseparator": "room-separator",
    "pile": "rebar-pile", "lightningconductor": "lightning-conductor",
    "areaboundary": "area-boundary", "propertyline": "property-line",
    "level": "levels", "detailline": "detail-line",
    "filledregion": "filled-region", "maskingregion": "masking-region",
    "revisioncloud": "revision-cloud", "detailcomponent": "detail-component",
    "levelmark": "level-mark-plan", "bartag": "structure-tags",
    "sectionmark": "section", "elevationmark": "elevation",
    "calloutmark": "callout", "cadimport": "cad-import",
    "interiormarker": "elevation", "steelbuilding": "steel-building",
    "bracing": "brace", "wallframing": "wall-framing",
    "titleblock": "title-block", "tag": "tag-types", "viewmark": "section"}


def icon_of(category: str) -> str:
    """The icon of a category, or of a ``category:sort``."""
    category = category.partition(":")[0]
    return ICONS.get(category, category)


class _Emblem(QWidget):
    """What the selection is, drawn on a plate."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(42, 42)
        self.name = "wall"

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(look["line"]), 1))
        p.setBrush(QColor(look["canvas"]))
        p.drawRoundedRect(QRectF(0.5, 0.5, 41, 41), 5, 5)
        ratio = self.devicePixelRatioF()
        p.drawPixmap(QRectF(10, 10, 22, 22), ribbon_icons.plain(
            self.name, 22, QColor(look["accent_ink"]), ratio),
            QRectF(0, 0, 22 * ratio, 22 * ratio))
        p.end()


class BimPanel(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self._window = window
        self._busy = False
        self._seen = None
        self._category = None
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        find = QHBoxLayout()
        find.setContentsMargins(8, 5, 8, 5)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Find a property"))
        self.search.setClearButtonEnabled(True)
        find.addWidget(self.search)
        box.addLayout(find)
        head = QHBoxLayout()
        head.setContentsMargins(10, 4, 10, 6)
        head.setSpacing(10)
        self.emblem = _Emblem()
        words = QVBoxLayout()
        words.setSpacing(1)
        self.title = QLabel()
        self.title.setObjectName("bim_title")
        self.about = QLabel()
        self.about.setObjectName("panel_side")
        words.addWidget(self.title)
        words.addWidget(self.about)
        head.addWidget(self.emblem)
        head.addLayout(words, 1)
        box.addLayout(head)
        self._type_row = QWidget()
        row = QHBoxLayout(self._type_row)
        row.setContentsMargins(10, 0, 10, 8)
        row.setSpacing(8)
        self.kind = QComboBox()
        self.kind.setObjectName("bim_type")
        self.kind.setAccessibleName(tr("Type"))
        self.kind.activated.connect(self._choose)
        self.edit = QPushButton(tr("Edit type…"))
        self.edit.setObjectName("bim_button")
        self.edit.setCursor(Qt.PointingHandCursor)
        self.edit.clicked.connect(self._edit_type)
        row.addWidget(self.kind, 1)
        row.addWidget(self.edit)
        box.addWidget(self._type_row)
        self.wait = QLabel(tr("Reading the project…"))
        self.wait.setObjectName("hint")
        self.wait.setWordWrap(True)
        box.addWidget(self.wait)
        self.table = PropertyTable()
        self.table.commanded.connect(self.run)
        self.table.asked.connect(self._asked)
        self.search.textChanged.connect(self.table.find)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        holder.setObjectName("prop_room")
        inner = QVBoxLayout(holder)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.addWidget(self.table)
        inner.addStretch(1)
        area.setWidget(holder)
        box.addWidget(area, 1)
        self._actions = QWidget()
        acts = QHBoxLayout(self._actions)
        acts.setContentsMargins(12, 6, 12, 8)
        acts.setSpacing(6)
        self.divide = QPushButton(tr("Split"))
        self.divide.setToolTip(tr("Click the point where the wall divides"))
        self.divide.clicked.connect(
            lambda: self._window._activate_tool("wall_split"))
        self.free = QPushButton(tr("Let go"))
        self.free.setToolTip(tr("Back to a plain group, to model by hand: it "
                                "leaves the tables"))
        self.free.clicked.connect(
            lambda: self.run(bim_walls.let_go(self._groups())))
        for button in (self.divide, self.free):
            button.setObjectName("bim_button")
            button.setCursor(Qt.PointingHandCursor)
            acts.addWidget(button, 1)
        box.addWidget(self._actions)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setObjectName("bim_panel")
        theme.style(self, """
QWidget#bim_panel, QScrollArea, QWidget#prop_room {{
    background: {panel}; border: none; }}
QLabel#bim_title {{ font-weight: 600; font-size: 13px; color: {text}; }}
QLabel#panel_side {{ color: {faint}; font-size: 12px; }}
QLabel#hint {{ color: {muted}; padding: 14px 12px; }}
QLineEdit {{ background: {canvas}; border: 1px solid {line_strong};
    border-radius: 5px; padding: 3px 8px; color: {text}; }}
QLineEdit:focus {{ border-color: {accent}; }}
QComboBox#bim_type, QPushButton#bim_button {{ background: {canvas};
    border: 1px solid {line_strong}; border-radius: 5px; color: {text};
    padding: 2px 8px; min-height: 18px; }}
QComboBox#bim_type:hover, QPushButton#bim_button:hover {{
    border-color: {accent}; }}
QComboBox#bim_type::drop-down {{ border: none; width: 20px; }}
QComboBox#bim_type::down-arrow {{ image: url({arrow}); width: 9px;
    height: 9px; }}""")
        # The engine of a document just opened comes up on its own time.
        self._poll = QTimer(self)
        self._poll.setInterval(120)
        self._poll.timeout.connect(self._engine_up)

    # ---- what it is about -----------------------------------------------------
    def _scene(self):
        return self._window.viewport.scene

    def _groups(self) -> list:
        return bim_types.selected(self._scene())

    def _making(self) -> str | None:
        """The category the tool in hand makes."""
        return getattr(self._window.viewport.active_tool, "category", None)

    def _view(self) -> int | None:
        """The engine's view to show when nothing is selected."""
        if self._scene().selection:
            return None
        page = self._window.tray.page.view
        if page is not None:
            return page
        picked = self._window.navigator_dock.navigator.picked()
        if picked and picked[0] == "view":
            return picked[1]
        return self._window._active_view().drawing_view

    def _on_sheet(self) -> tuple | None:
        """``(sheet, what is selected on it or None)`` of the sheet open in
        the modelling area."""
        tray = getattr(self._window, "tray", None)   # not while it is made
        page = getattr(tray, "page", None)
        if page is not None and page.piece is not None:
            return None, page.look.item   # looked at by itself
        if page is None or page.sheet is None:
            return None
        one = page.desk.picked()
        return page.sheet, one if is_drawing(one) else None

    def concerns(self) -> bool:
        if self._on_sheet() is not None:
            return True
        if road_sheet.the_work(self._scene()) is not None:
            return True
        link = self._scene().bim
        return link is not None and bool(
            self._groups() or link.picked is not None or self._making()
            or self._view() is not None)

    def _engine_up(self) -> None:
        link = self._scene().bim
        if link is None:
            self._poll.stop()
        elif link.warmed():
            self._poll.stop()
            reason = link.asleep()
            if reason:
                self.wait.setText(reason)
            self._window.tray.properties_changed()

    # ---- showing --------------------------------------------------------------
    def refresh(self) -> None:
        if not self.concerns():
            self._seen = None
            return
        sheet = self._on_sheet()
        if sheet is not None:
            self._show_sheet(*sheet)
            return
        work = road_sheet.the_work(self._scene())
        if work is not None:
            self._show_work(work)
            return
        link = self._scene().bim
        if not link.awake:
            link.warm()
            self._poll.start()
            self.wait.setText(tr("Reading the project…"))
        self.wait.setVisible(not link.awake)
        for part in (self.emblem, self.title, self.about, self.table):
            part.setVisible(link.awake)
        if not link.awake:
            self._type_row.hide()
            self._actions.hide()
            return
        groups = self._groups()
        view = None if groups or link.picked is not None else self._view()
        making = None if groups else self._making()
        seen = (id(link), tuple(map(id, groups)), link.project["revision"],
                self._scene().content_version, making, view, link.picked,
                link.next.get(making))
        if seen == self._seen:
            return
        self._seen = seen
        if groups:
            self._show_elements(link, groups)
        elif making:
            self._show_next(link, making)
        elif link.picked is not None:
            self._show_picked(link)
        elif view is not None:
            self._show_view(link, view)

    def _head(self, icon: str, title: str, about: str) -> None:
        self.emblem.name = icon
        self.emblem.update()
        self.title.setText(title)
        self.about.setText(about)

    def _show_sheet(self, comp, one) -> None:
        """A sheet, or a drawing, a table or a view in 3D on it."""
        for part in (self.wait, self._type_row, self._actions):
            part.hide()
        for part in (self.emblem, self.title, self.about, self.table):
            part.show()
        self._seen = None
        if comp is None:
            self._head("structural-plan", sheet_props.title_of(one)
                       if one is not None else tr("Model in 3D"), tr(
                           "Drag it from the navigator to a sheet"))
            self.table.show_sections(sheet_props.read_sections(
                one, shelf_of(self._scene())))
            return
        if one is None:
            self._head("sheet", comp.name, tr("Drawing sheet"))
            self.table.show_sections(sheet_props.sheet_sections(comp))
            return
        kind = ("view-3d", tr("Model in 3D")) if not hasattr(one, "role") \
            else ("schedule", tr("Table")) if one.role == "table" else (
                "structural-plan", tr("View on the sheet"))
        self._head(kind[0], sheet_props.title_of(one), kind[1])
        self.table.show_sections(sheet_props.item_sections(
            self._scene(), shelf_of(self._scene()), comp, one))

    def _show_work(self, work) -> None:
        """A road or a platform of a terrain: none of the engine's."""
        seen = id(work), self._scene().content_version
        if seen == self._seen:
            return
        self._seen = seen
        for part in (self.wait, self._type_row, self._actions):
            part.hide()
        for part in (self.emblem, self.title, self.about, self.table):
            part.show()
        icon, about = road_sheet.look(work)
        self._head(icon, work.name, about)
        self.table.show_sections(road_sheet.sections(self._scene(), work))

    def _show_elements(self, link, groups) -> None:
        ids = [bim_link.element_id(g) for g in groups]
        rows = [link.row(i) for i in ids]
        kinds = {r["category"] for r in rows}
        self._actions.show()
        self.divide.setVisible(kinds == {"wall"})
        if len(kinds) > 1:
            self._category = None
            self._type_row.hide()
            self._head("select", tr("{n} elements", n=len(ids)), ", ".join(
                sorted(link.names_of(c) for c in kinds)))
            self.table.show_sections([])
            return
        category, = kinds
        worn = {r["type"] for r in rows}
        kind = bim_types.read(link, rows[0]["type"])
        number = bim_link.number(ids[0])
        self._head(icon_of(category), kind["name"] if
                   len(worn) == 1 else tr("Several types"),
                   f"{link.names_of(category)}  ·  "
                   + (f"E{number}" if len(ids) == 1 else str(len(ids))))
        self._types(link, category, next(iter(worn)) if len(worn) == 1
                    else None)
        self.table.show_sections(
            bim_sheet.sections(link, self._scene(), groups),
            self._colors(link))

    def _show_picked(self, link) -> None:
        self._actions.hide()
        row = link.project["elements"].get(str(link.picked))
        if row is None:
            link.picked = None
            self.table.show_sections([])
            return
        kind = bim_types.read(link, row["type"])
        self._head(icon_of(row["category"]), kind["name"],
                   f"{link.names_of(row['category'])}  ·  E{link.picked}")
        self._types(link, row["category"], row["type"])
        self.table.show_sections(bim_sheet.sections_of(
            link, self._scene(), [link.picked]), self._colors(link))

    def _show_next(self, link, category: str) -> None:
        self._actions.hide()
        now = bim_types.next_type(link, category)
        self._head(icon_of(category), link.name_of(category),
                   tr("The next one drawn"))
        self._types(link, category, now)
        kind = bim_types.read(link, now) if now else None
        self.table.show_sections(bim_sheet.type_sections(link, kind)
                                 if kind else [], self._colors(link))

    def _show_view(self, link, view: int) -> None:
        self._actions.hide()
        self._type_row.hide()
        known = link.query("view_get", view=view)
        icon, about = bim_sheet.view_look(link, known)
        self._head(icon, known["name"], about)
        self.table.show_sections(bim_sheet.view_sections(link, known))

    def _colors(self, link) -> dict:
        out = {m["name"]: tuple(c / 255 for c in m["color"])
               for m in link.project["materials"]}
        for name, material in self._scene().materials.items():
            if material.color is not None:
                out[name] = material.color
        return out

    def _types(self, link, category: str, now: int | None) -> None:
        self._category = category
        self._busy = True
        self.kind.clear()
        for t in link.types(category):
            self.kind.addItem(t["name"], t["id"])
        self.kind.setPlaceholderText(tr("Several types"))
        self.kind.setCurrentIndex(self.kind.findData(now) if now else -1)
        self._busy = False
        self.edit.setEnabled(now is not None)
        self._type_row.setVisible(self.kind.count() > 0)

    # ---- doing ----------------------------------------------------------------
    def run(self, command) -> bool:
        if command is None:               # not a value it can have
            self._seen = None
            self.refresh()
            return False
        if isinstance(command, ComposerCommand):
            page = self._window.tray.page
            was = [id(d.marks) for d in page.sheet.drawings]
            page.desk.composer.history.execute(command)
            if was != [id(d.marks) for d in page.sheet.drawings]:
                page.desk.touched()
            page.refresh()
            self._window.navigator_dock.navigator.refresh()
            QTimer.singleShot(0, self, self.refresh)
            return True
        return self._window.run_bim(command)

    def _choose(self, index: int) -> None:
        if self._busy or index < 0:
            return
        kind, groups = self.kind.itemData(index), self._groups()
        link = self._scene().bim
        if groups:
            self.run(bim_types.set_type(groups, kind))
        elif self._making():
            link.next[self._category] = kind
            self._window.viewport.active_tool.on_activate(
                self._window.viewport)
            self.refresh()
        elif link.picked is not None:
            picked = link.picked
            self.run(bim_link.BimCommand(lambda link, _s: link.run(
                "elements_set_type", type=kind, ids=[picked])))

    def _edit_type(self) -> None:
        from views.type_editor import TypeDialog
        link = self._scene().bim
        kind = bim_types.read(link, self.kind.currentData())
        groups = self._groups()
        dialog = TypeDialog(self._scene(), kind,
                            bim_types.count(link, kind["id"]), len(groups),
                            self._window)
        if dialog.exec() == QDialog.Accepted:
            self.run(dialog.command(groups))

    def _balance(self) -> None:
        """The platform at the level at which its cut makes its fill."""
        from core import pads, roads
        from core import terrain_platform as tp
        pad = road_sheet.the_work(self._scene())
        terrain = roads.terrain_of(self._scene(), pad)
        loss = (tp._entry(terrain).get("earth") or {}).get("loss", 0.0) / 100
        level = pads.balanced_level(terrain, pad, loss)
        poly, _now, slopes = tp.describe(pad)
        self.run(None if level is None else tp.EditPlatformCommand(
            pad, poly, round(level, 3), slopes))

    def _asked(self, action: str) -> None:
        if action == "road_profile":
            self._window.show_road(road_sheet.the_work(self._scene()), 0)
        elif action == "road_widths":
            self._window.show_road(road_sheet.the_work(self._scene()), 5)
        elif action == "study_show":
            self._window.show_road(road_sheet.the_work(self._scene()), 4)
        elif action == "study_last":
            from core.site_studies.commands import LastCommand
            work = road_sheet.the_work(self._scene())
            self.run(LastCommand(roads.terrain_of(self._scene(), work),
                                 work))
        elif action.startswith("study_do:"):
            from core import site_studies as studies
            work = road_sheet.the_work(self._scene())
            command = getattr(studies.kind_of(work), action.split(":")[1])(
                self._scene(), roads.terrain_of(self._scene(), work), work)
            self.run(command)
            if getattr(command, "said", ""):
                self._window.viewport.flash_status(command.said, 9000)
        elif action.startswith("study_lines:"):
            from views.survey_dialogs import edit_lines
            edit_lines(self._window, road_sheet.the_work(self._scene()),
                       action.split(":")[1])
        elif action.startswith("study_file:"):
            from views.study_page import write_file
            write_file(self._window, road_sheet.the_work(self._scene()),
                       action.split(":")[1])
        elif action == "lots_table":
            self._window.show_road(None, 3)
        elif action == "pad_balance":
            self._balance()
        elif action == "opening":
            self._window._activate_tool("bim_hole")
        elif action.startswith("block_"):
            from views import block_list
            block_list.ask(self, action, self._groups())
        elif action == "sheet_add":
            self._window.tray.page.put.showMenu()
        elif action == "sheet_words":
            one = self._on_sheet()[1]
            self.run(EditItemCommand(one, {"own": {
                k: v for k, v in one.own.items() if k != "moved"}}))
        elif action == "sheet_frame":
            composer = self._window.tray.page.desk.composer
            composer.zoom_extents(composer._selected_item())
        elif action == "open":
            view = self._view()
            if view is not None:
                self._window.open_project_view(("view", view))

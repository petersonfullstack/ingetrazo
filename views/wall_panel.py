# SPDX-License-Identifier: GPL-3.0-or-later
"""Walls on screen (core/bim_walls.py): the **Wall** card of the Properties
tab, the window of a type's layers and the one that turns modelled blocks
into walls."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog,
                               QDoubleSpinBox, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QRadioButton, QTableWidget,
                               QTableWidgetItem, QToolButton, QVBoxLayout,
                               QWidget)

from core import bim_link, bim_walls
from core.i18n import tr
from core.units import fmt_len, localized
from views import panel_look, project_look, theme
from views.theme import accent_color


def _color(rgb) -> QColor:
    return QColor.fromRgbF(*(min(1.0, max(0.0, c)) for c in rgb[:3]))


def _swatch(widget, rgb, side: int = 14) -> QPixmap:
    ratio = widget.devicePixelRatioF()
    pm = QPixmap(round(side * ratio), round(side * ratio))
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(project_look.ink(widget, 60), 1))
    p.setBrush(_color(rgb))
    p.drawRoundedRect(QRectF(0.5, 0.5, side - 1, side - 1), 3, 3)
    p.end()
    return pm


def cm(metres: float) -> str:
    return localized(f"{round(metres * 100, 2):g} cm")


def square(metres: float) -> str:
    """Quantities are read in m² and m³ whatever the drawing's unit is."""
    return localized(f"{metres:.2f} m²")


def cubic(metres: float) -> str:
    return localized(f"{metres:.3f} m³")


class LayerSketch(QWidget):
    """The wall cut across: every layer at its thickness, the thin ones
    never under two pixels."""

    def __init__(self, height: int = 64, parent=None) -> None:
        super().__init__(parent)
        self._layers: list = []
        self.setMinimumHeight(height)
        self.lit = -1

    def show_layers(self, layers, lit: int = -1) -> None:
        self._layers, self.lit = list(layers), lit
        self.setToolTip("\n".join(f"{lay['material']} · "
                                  f"{cm(lay['thickness'])}"
                                  for lay in self._layers))
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        if not self._layers:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        room = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        total = sum(lay["thickness"] for lay in self._layers) or 1.0
        wide = [max(3.0, lay["thickness"] / total * room.width())
                for lay in self._layers]
        scale = room.width() / sum(wide)
        x = room.left()
        for k, (lay, w) in enumerate(zip(self._layers, wide)):
            box = QRectF(x, room.top(), w * scale, room.height())
            p.fillRect(box, _color(lay["color"]))
            if k == self.lit:
                p.setPen(QPen(accent_color(), 2))
                p.drawRect(box.adjusted(1, 1, -1, -1))
            x += w * scale
        p.setPen(QPen(project_look.ink(self, 90), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(room)
        p.end()


#: The tab's look, for a window: what is on a card there stands on the plain
#: ground here.
DIALOG = panel_look.SHEET + """
QPushButton, QComboBox, QLineEdit, QAbstractSpinBox {{
    background: palette(base); }}
QFrame#layer QComboBox, QFrame#layer QAbstractSpinBox {{
    background: palette(window); }}
QFrame#layer {{ background: palette(base); border-radius: 8px; }}
QFrame#layer QToolButton {{ background: transparent; border: none;
    border-radius: 6px; padding: 3px; }}
QFrame#layer QToolButton:hover {{ background: rgba({accent_rgb}, 36); }}
QTableWidget {{ background: palette(base); border: none;
    border-radius: 10px; selection-background-color: rgba({accent_rgb}, 46);
    selection-color: palette(window-text); }}
QTableWidget::item {{ padding: 0 8px; }}
QHeaderView::section {{ background: palette(base); color: {muted};
    border: none; padding: 7px 8px; text-align: left; }}
"""


# ---- The card in Properties --------------------------------------------------

class WallPanel(QWidget):
    """The selected walls together: their type, layers and quantities. With
    the Wall tool in hand and none selected, the type of the next one."""

    def __init__(self, window) -> None:
        super().__init__()
        self._window = window
        self._busy = False
        self._seen = None
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 2, 12, 12)
        box.setSpacing(8)
        self.kind = QComboBox()
        self.kind.setAccessibleName(tr("Wall type"))
        self.kind.activated.connect(self._choose)
        box.addWidget(self.kind)
        self.sketch = LayerSketch(34)
        box.addWidget(self.sketch)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.layers = QPushButton(tr("Layers…"))
        self.divide = QPushButton(tr("Split"))
        self.divide.setToolTip(tr("Click the point where the wall divides"))
        self.free = QPushButton(tr("Let go"))
        self.free.setToolTip(tr("Back to a plain group, to model by hand: it "
                                "leaves the tables"))
        self.layers.clicked.connect(self._edit_layers)
        self.divide.clicked.connect(
            lambda: self._window._activate_tool("wall_split"))
        self.free.clicked.connect(self._let_go)
        for button in (self.layers, self.divide, self.free):
            button.setCursor(Qt.PointingHandCursor)
            row.addWidget(button, 1)
        box.addLayout(row)
        self.wait = QLabel(tr("Reading the quantities…"))
        self.wait.setObjectName("caption")
        box.addWidget(self.wait)
        self._data = QWidget()
        box.addWidget(self._data)
        # The engine of a document just opened comes up on its own time.
        self._poll = QTimer(self)
        self._poll.setInterval(200)
        self._poll.timeout.connect(self._engine_up)

    # ---- what it is about -----------------------------------------------------
    def _scene(self):
        return self._window.viewport.scene

    def _walls(self) -> list:
        return bim_walls.selected(self._scene())

    def concerns(self) -> bool:
        from tools.wall import WallTool
        return bool(self._walls()) or isinstance(
            self._window.viewport.active_tool, WallTool)

    def _engine_up(self) -> None:
        link = self._scene().bim
        if link is None or not self.concerns():
            self._poll.stop()
        elif link.warmed():
            self._poll.stop()
            reason = link.asleep()
            if reason:
                self.wait.setText(reason)
            else:
                self._seen = None
                self.refresh()

    def refresh(self) -> None:
        if not self.concerns():
            self._seen = None
            return
        scene, walls = self._scene(), self._walls()
        link = bim_link.of(scene)
        ids = [bim_link.element_id(g) for g in walls]
        seen = (id(link), tuple(ids), scene.content_version, link.wall_type)
        if seen == self._seen:
            return
        for button in (self.divide, self.free):
            button.setVisible(bool(walls))
        if not link.awake:
            if walls or link.has_project:
                link.warm()
                self._poll.start()
            self.wait.setText(tr("Reading the quantities…") if walls else
                              tr("Draw the first wall: its type shows here"))
            self.wait.show()
            for part in (self.kind, self.sketch, self._data, self.layers):
                part.hide()
            return
        self._seen = seen
        self.wait.hide()
        for part in (self.kind, self.sketch, self.layers):
            part.show()
        kinds = bim_walls.types(link)
        worn = {t["id"]: t for t in
                (bim_walls.type_of(link, i) for i in ids) if t}
        now = (next(iter(worn)) if len(worn) == 1 else
               None if worn else bim_walls.next_type(link))
        self._busy = True
        self.kind.clear()
        for t in kinds:
            self.kind.addItem(f"{t['name']}  ·  "
                              f"{cm(bim_walls.thickness_of(t))}", t["id"])
        self.kind.setCurrentIndex(self.kind.findData(now) if now else -1)
        self.kind.setPlaceholderText(tr("Several types") if worn
                                     else bim_walls.type_name(0.2))
        self._busy = False
        one = next((t for t in kinds if t["id"] == now), None)
        self.sketch.setVisible(one is not None)
        self.layers.setEnabled(one is not None)
        if one:
            self.sketch.show_layers(one["layers"])
        self._data.setVisible(bool(ids))
        if ids:
            self._fill(bim_walls.measure(link, ids), kinds, walls)

    def _fill(self, m: dict, kinds, walls) -> None:
        old, self._data = self._data, QWidget()
        self.layout().replaceWidget(old, self._data)
        old.hide()
        old.deleteLater()
        grid = QGridLayout(self._data)
        grid.setContentsMargins(0, 2, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(5)
        grid.setColumnStretch(1, 1)
        colors = {lay["material"]: lay["color"]
                  for t in kinds for lay in t["layers"]}
        for name, material in self._scene().materials.items():
            if material.color is not None:
                colors[name] = material.color

        def line(*cells, muted=False, picture=None):
            row = grid.rowCount()
            if picture is not None:
                icon = QLabel()
                icon.setPixmap(_swatch(self, picture))
                grid.addWidget(icon, row, 0)
            for column, text in enumerate(cells, 1):
                label = QLabel(text)
                if muted or column == 1 and picture is None:
                    label.setObjectName("caption")
                if column > 1:
                    label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                else:
                    label.setWordWrap(True)
                grid.addWidget(label, row, column)
        if len(walls) > 1:
            line(tr("Walls"), "", str(len(walls)))
        line(tr("Length"), "", fmt_len(m["length"]))
        line(tr("Area of one side"), "", square(m["area"]))
        if m["openings"]:
            line(tr("Openings"), "", f"{m['openings']}  ·  "
                                     f"{square(m['open'])}")
        line(tr("Volume"), "", cubic(m["volume"]))
        line(tr("Material"), tr("Area"), tr("Volume"), muted=True)
        for name, area, volume in m["materials"]:
            line(name, square(area), cubic(volume),
                 picture=colors.get(name, (0.8, 0.8, 0.8)))
        if m["painted"]:
            line(tr("Painted by hand"), tr("Area"), "", muted=True)
        for name, area in m["painted"]:
            line(name, square(area), "",
                 picture=colors.get(name, (0.8, 0.8, 0.8)))

    # ---- what it does ---------------------------------------------------------
    def run(self, command) -> bool:
        """Execute, show, and say why not when the engine refuses."""
        viewport = self._window.viewport
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            done = viewport.history.execute(command)
        finally:
            QApplication.restoreOverrideCursor()
        if not done:
            viewport.flash_status(viewport.history.last_rejected
                                  or viewport.history.last_error)
        viewport.notify_scene_changed()
        return done

    def _choose(self, index: int) -> None:
        if self._busy or index < 0:
            return
        kind, walls = self.kind.itemData(index), self._walls()
        if walls:
            self.run(bim_walls.set_type(walls, kind))
        else:
            self._scene().bim.wall_type = kind
            self._window.viewport.active_tool.on_activate(
                self._window.viewport)
            self.refresh()

    def _edit_layers(self) -> None:
        link = self._scene().bim
        kind = next(t for t in bim_walls.types(link)
                    if t["id"] == self.kind.currentData())
        walls = self._walls()
        dialog = LayersDialog(self._scene(), kind,
                              bim_walls.count(link, kind["id"]), len(walls),
                              self._window)
        if dialog.exec() != QDialog.Accepted:
            return
        name, layers = dialog.name.text().strip(), dialog.layers()
        self.run(bim_walls.new_type(self._scene(), name, layers, walls)
                 if dialog.apart else
                 bim_walls.change_type(self._scene(), kind["id"], name,
                                       layers))

    def _let_go(self) -> None:
        self.run(bim_walls.let_go(self._walls()))


# ---- The layers of a type ----------------------------------------------------

class _Centimetres(QDoubleSpinBox):
    """As written by hand: 1,25 and 15, not 15,00."""

    def textFromValue(self, value: float) -> str:  # noqa: N802 — Qt override
        return self.locale().toString(value, "g", 6)


class _LayerRow(QFrame):
    """One layer: grip, colour, material, thickness, core, out."""

    changed = Signal()
    gone = Signal(object)
    dragged = Signal(object, QPoint)
    dropped = Signal()

    def __init__(self, layer: dict, names: dict, cores) -> None:
        super().__init__()
        self.setObjectName("layer")
        self._names = names
        self.color = tuple(layer["color"])
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 4, 4, 4)
        row.setSpacing(8)
        self.grip = QLabel("⠿")
        self.grip.setCursor(Qt.SizeVerCursor)
        self.grip.setToolTip(tr("Drag to change the order"))
        self.grip.installEventFilter(self)
        self.swatch = QToolButton()
        self.swatch.setToolTip(tr("Colour"))
        self.swatch.clicked.connect(self._pick_color)
        self.material = QComboBox()
        self.material.setEditable(True)
        self.material.setInsertPolicy(QComboBox.NoInsert)
        self.material.addItems(sorted(names, key=str.casefold))
        self.material.setCurrentText(layer["material"])
        self.material.currentTextChanged.connect(self._named)
        self.thick = _Centimetres()
        self.thick.setRange(0.05, 100.0)
        self.thick.setDecimals(2)
        self.thick.setSuffix(" cm")
        self.thick.setAlignment(Qt.AlignRight)
        self.thick.setFixedWidth(92)
        self.thick.setValue(layer["thickness"] * 100)
        self.thick.valueChanged.connect(self.changed)
        self.core = QRadioButton()
        self.core.setToolTip(tr("Core: what holds the wall up"))
        self.core.setChecked(layer["core"])
        cores.addButton(self.core)
        out = QToolButton()
        out.setText("✕")
        out.setToolTip(tr("Take this layer out"))
        out.clicked.connect(lambda: self.gone.emit(self))
        for widget, stretch in ((self.grip, 0), (self.swatch, 0),
                                (self.material, 1), (self.thick, 0),
                                (self.core, 0), (out, 0)):
            row.addWidget(widget, stretch)
        self._paint_swatch()

    def _paint_swatch(self) -> None:
        self.swatch.setIcon(_swatch(self, self.color, 18))
        self.swatch.setIconSize(QSize(18, 18))

    def _named(self, name: str) -> None:
        if name in self._names:
            self.color = tuple(self._names[name])
            self._paint_swatch()
        self.changed.emit()

    def _pick_color(self) -> None:
        from views.color_dialog import get_color
        picked = get_color(_color(self.color), self, tr("Colour"))
        if picked.isValid():
            self.color = picked.getRgbF()[:3]
            self._paint_swatch()
            self.changed.emit()

    def layer(self) -> dict:
        return {"material": self.material.currentText().strip(),
                "color": self.color,
                "thickness": round(self.thick.value() / 100, 4),
                "core": self.core.isChecked()}

    def eventFilter(self, _grip, event) -> bool:  # noqa: N802 — Qt override
        kind = event.type()
        if kind == event.Type.MouseMove and event.buttons() & Qt.LeftButton:
            self.dragged.emit(self, event.globalPosition().toPoint())
            return True
        if kind == event.Type.MouseButtonRelease:
            self.dropped.emit()
        return kind == event.Type.MouseButtonPress


class LayersDialog(QDialog):
    """The layers of a wall type, from one side to the other, with the cut
    beside them as they are changed."""

    def __init__(self, scene, kind: dict, used: int, picked: int,
                 parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Wall layers"))
        self.setMinimumWidth(520)
        theme.style(self, DIALOG)
        #: Whether what was accepted is for the selected walls alone.
        self.apart = False
        self._used, self._picked = used, picked
        self._names = {tr(n): c for n, c in bim_walls.MATERIALS}
        self._names.update({n: m.color for n, m in scene.materials.items()
                            if m.color is not None})
        for lay in kind["layers"]:
            self._names.setdefault(lay["material"], lay["color"])
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(10)
        top = QHBoxLayout()
        self.name = QLineEdit(kind["name"])
        self.name.setAccessibleName(tr("Name of the type"))
        self.total = QLabel()
        self.total.setObjectName("caption")
        top.addWidget(self.name, 1)
        top.addWidget(self.total)
        box.addLayout(top)
        self.sketch = LayerSketch(92)
        box.addWidget(self.sketch)
        self._list = QVBoxLayout()
        self._list.setSpacing(5)
        box.addLayout(self._list)
        self._cores = QButtonGroup(self)
        self._rows: list = []
        for lay in kind["layers"]:
            self._insert(lay)
        more = QHBoxLayout()
        add = QPushButton(tr("Add layer"))
        add.clicked.connect(self._add)
        mirror = QPushButton(tr("Swap sides"))
        mirror.setToolTip(tr("The first layer becomes the last"))
        mirror.clicked.connect(self._mirror)
        more.addWidget(add)
        more.addWidget(mirror)
        more.addStretch(1)
        box.addLayout(more)
        foot = QHBoxLayout()
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        self.one = QPushButton(
            tr("Only the selected ones") if picked else tr("As a new type"))
        self.one.setToolTip(tr("Makes another type, and leaves this one as "
                               "it is"))
        self.one.clicked.connect(self._accept_apart)
        self.every = QPushButton(tr("Apply to {n} walls", n=used) if used != 1
                                 else tr("Apply"))
        self.every.setObjectName("main")
        self.every.setDefault(True)
        self.every.clicked.connect(self.accept)
        foot.addWidget(cancel)
        foot.addStretch(1)
        foot.addWidget(self.one)
        foot.addWidget(self.every)
        # With the only wall of its type selected both would do the same.
        self.one.setVisible(not picked or picked < used)
        box.addLayout(foot)
        self._cores.buttonClicked.connect(lambda _b: self._changed())
        self._changed()

    def layers(self) -> list[dict]:
        return [row.layer() for row in self._rows]

    def _insert(self, layer: dict, at: int | None = None) -> _LayerRow:
        row = _LayerRow(layer, self._names, self._cores)
        row.changed.connect(self._changed)
        row.gone.connect(self._remove)
        row.dragged.connect(self._drag)
        row.dropped.connect(self._changed)
        at = len(self._rows) if at is None else at
        self._rows.insert(at, row)
        self._list.insertWidget(at, row)
        return row

    def _add(self) -> None:
        material, color = bim_walls.PLASTER
        self._insert({"material": tr(material), "color": color,
                      "thickness": 0.02, "core": False})
        self._changed()

    def _remove(self, row) -> None:
        self._rows.remove(row)
        self._cores.removeButton(row.core)
        self._list.removeWidget(row)
        row.deleteLater()
        self._changed()

    def _place(self, row, at: int) -> None:
        self._rows.remove(row)
        self._rows.insert(at, row)
        self._list.removeWidget(row)
        self._list.insertWidget(at, row)

    def _mirror(self) -> None:
        for row in list(self._rows):
            self._place(row, 0)
        self._changed()

    def _drag(self, row, where: QPoint) -> None:
        y = row.parentWidget().mapFromGlobal(where).y()
        at = sum(1 for r in self._rows
                 if r is not row and r.geometry().center().y() < y)
        if self._rows.index(row) != at:
            self._place(row, at)
            self._list.activate()
        self._changed(lit=at)

    def _changed(self, lit: int = -1) -> None:
        layers = self.layers()
        self.sketch.show_layers(layers, lit)
        self.total.setText(tr("Total {size}", size=cm(
            sum(lay["thickness"] for lay in layers))))
        good = bool(layers) and all(lay["material"] for lay in layers) and any(
            lay["core"] for lay in layers) and bool(self.name.text().strip())
        self.every.setEnabled(good)
        self.one.setEnabled(good)
        for row in self._rows:
            row.findChildren(QToolButton)[-1].setEnabled(len(self._rows) > 1)

    def _accept_apart(self) -> None:
        self.apart = True
        self.accept()


# ---- Blocks into walls -------------------------------------------------------

class ConvertDialog(QDialog):
    """The walls found in the selected blocks, to look over before they
    take their place. They are drawn on the model while this is open."""

    def __init__(self, window, blocks) -> None:
        super().__init__(window)
        self._window = window
        #: ``[(bim_walls.Block, its trace)]``
        self._blocks = blocks
        self._walls = [(k, w) for k, (_b, t) in enumerate(blocks)
                       for w in t.walls]
        self._as_read = self._state()
        self.setWindowTitle(tr("Turn into Walls"))
        self.setMinimumSize(560, 460)
        theme.style(self, DIALOG)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(10)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        box.addWidget(self.summary)
        self.table = QTableWidget(len(self._walls), 5)
        self.table.setHorizontalHeaderLabels(
            [tr("Wall"), tr("Length"), tr("Height"), tr("Thickness"),
             tr("Openings")])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setDefaultAlignment(
            Qt.AlignLeft | Qt.AlignVCenter)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch)
        for row, (_k, wall) in enumerate(self._walls):
            cells = (str(row + 1), fmt_len(wall.length),
                     fmt_len(wall.top - wall.base), cm(wall.thickness),
                     str(len(wall.openings) or "—"))
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if column == 0:
                    item.setCheckState(Qt.Checked)
                self.table.setItem(row, column, item)
        self.table.itemChanged.connect(self._looked_over)
        self.table.itemSelectionChanged.connect(self._looked_over)
        box.addWidget(self.table, 1)
        caption = QLabel(tr("Type for each thickness"))
        caption.setObjectName("small")
        box.addWidget(caption)
        self._types: dict = {}
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        for row, size in enumerate(sorted({bim_walls.nominal(w.thickness)
                                           for _k, w in self._walls})):
            self._types[size] = QComboBox()
            self._types[size].setPlaceholderText(
                tr("Starting the BIM engine…"))
            grid.addWidget(QLabel(cm(size)), row, 0)
            grid.addWidget(self._types[size], row, 1)
        box.addLayout(grid)
        foot = QHBoxLayout()
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        self.apply = QPushButton()
        self.apply.setObjectName("main")
        self.apply.setDefault(True)
        self.apply.clicked.connect(self.accept)
        foot.addWidget(cancel)
        foot.addStretch(1)
        foot.addWidget(self.apply)
        box.addLayout(foot)
        # The project's types come with its engine.
        self._poll = QTimer(self)
        self._poll.setInterval(200)
        self._poll.timeout.connect(self._fill_types)
        self._ready = False
        self._fill_types()
        self._looked_over()

    def _fill_types(self) -> None:
        link = self._window.viewport.scene.bim
        if not link.warmed():
            self._poll.start()
            return
        self._poll.stop()
        reason = link.asleep()
        if reason:
            self.summary.setText(reason)
            return
        kinds = bim_walls.types(link)
        for size, combo in self._types.items():
            ours = bim_walls.masonry(link, size)
            if ours is None:
                combo.addItem(tr("{name} (new, masonry)",
                                 name=bim_walls.type_name(size)), None)
            for t in sorted(kinds, key=lambda t: (t["id"] != ours, abs(
                    bim_walls.thickness_of(t) - size))):
                combo.addItem(f"{t['name']}  ·  "
                              f"{cm(bim_walls.thickness_of(t))}", t["id"])
            combo.setCurrentIndex(0)
        self._ready = True
        self._looked_over()

    def _state(self) -> list:
        """The blocks as the walls were read from them."""
        from core.history import group_owner_list
        scene = self._window.viewport.scene
        return [(group_owner_list(scene, b.group) is not None,
                 id(b.group.mesh), b.group.mesh._mut_serial)
                for b, _t in self._blocks]

    def current(self) -> bool:
        """Whether the model still is what was read."""
        scene = self._window.viewport.scene
        now = {id(b.group): b for b in bim_walls.blocks_in(scene.groups)}
        return self._state() == self._as_read and all(
            (new := now.get(id(b.group))) is not None
            and new.matrix == b.matrix for b, _t in self._blocks)

    def taken(self) -> list:
        """``(block, wall)`` of the rows checked."""
        return [pair for row, pair in enumerate(self._walls)
                if self.table.item(row, 0).checkState() == Qt.Checked]

    def _looked_over(self, *_args) -> None:
        taken = self.taken()
        rows = {i.row() for i in self.table.selectedItems()}
        self._window._tools["wall_convert"].show(
            self._window.viewport, [w for _k, w in taken],
            [self._walls[r][1] for r in sorted(rows)])
        left = sum(t.left for _b, t in self._blocks)
        skipped = len(self._walls) - len(taken)
        text = tr("{n} walls and {m} openings found, marked on the model.",
                  n=len(self._walls),
                  m=sum(len(w.openings) for _k, w in self._walls))
        if left > 1e-3:
            text += " " + tr("{size} are not straight walls and stay as they "
                             "are.", size=cubic(left))
        if skipped:
            text += " " + tr("{n} unchecked: they stay as they are.",
                             n=skipped)
        self.summary.setText(text)
        self.apply.setText(tr("Make {n} walls", n=len(taken)))
        self.apply.setEnabled(bool(taken) and self._ready)

    def volumes(self, link, made) -> tuple:
        """``(the blocks', that of the walls made and what was left)``."""
        size = sum(t.volume for _b, t in self._blocks)
        return size, self._kept + bim_walls.measure(link, made)["volume"]

    def command(self):
        """What was accepted, as one step."""
        blocks = []
        taken = self.taken()
        # What stays modelled: a block with none checked, a wall unchecked.
        self._kept = sum(t.left for _b, t in self._blocks) + sum(
            (z1 - z0) * shape.area for k, w in self._walls
            if (k, w) not in taken for z0, z1, shape in w.parts())
        for k, (block, trace) in enumerate(self._blocks):
            walls = [w for b, w in taken if b == k]
            if walls:
                blocks.append((block, [
                    (w, self._types[bim_walls.nominal(w.thickness)]
                     .currentData()) for w in walls],
                    bim_walls.leftover(block, trace, walls)))
        return bim_walls.convert(blocks)

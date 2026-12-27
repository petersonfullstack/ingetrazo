# SPDX-License-Identifier: GPL-3.0-or-later
"""The window of a type: its layers, one under the other from the outside
in, with the cut beside them as they are changed; or the sizes of a type that
has none."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QDoubleSpinBox, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

from core import bim_types
from core.i18n import tr
from core.units import localized
from views import panel_look, project_look, theme
from views.theme import accent_color


def _color(rgb) -> QColor:
    return QColor.fromRgbF(*(min(1.0, max(0.0, c)) for c in rgb[:3]))


def swatch(widget, rgb, side: int = 14) -> QPixmap:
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


# ---- The layers of a type ----------------------------------------------------

class _Centimetres(QDoubleSpinBox):
    """As written by hand: 1,25 and 15, not 15,00."""

    def textFromValue(self, value: float) -> str:  # noqa: N802 — Qt override
        return self.locale().toString(value, "g", 6)


class _LayerRow(QFrame):
    """One layer: grip, colour, material, thickness, role, out."""

    changed = Signal()
    gone = Signal(object)
    dragged = Signal(object, QPoint)
    dropped = Signal()

    def __init__(self, layer: dict, names: dict, words) -> None:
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
        self.role = QComboBox()
        self.role.setToolTip(tr("What the layer is for"))
        for key in bim_types.FUNCTIONS:
            self.role.addItem(words(key), key)
        self.role.setCurrentIndex(self.role.findData(layer["function"]))
        self.role.activated.connect(self.changed)
        out = QToolButton()
        out.setText("✕")
        out.setToolTip(tr("Take this layer out"))
        out.clicked.connect(lambda: self.gone.emit(self))
        for widget, stretch in ((self.grip, 0), (self.swatch, 0),
                                (self.material, 1), (self.thick, 0),
                                (self.role, 0), (out, 0)):
            row.addWidget(widget, stretch)
        self._paint_swatch()

    def _paint_swatch(self) -> None:
        self.swatch.setIcon(swatch(self, self.color, 18))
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
                "function": self.role.currentData()}

    def eventFilter(self, _grip, event) -> bool:  # noqa: N802 — Qt override
        kind = event.type()
        if kind == event.Type.MouseMove and event.buttons() & Qt.LeftButton:
            self.dragged.emit(self, event.globalPosition().toPoint())
            return True
        if kind == event.Type.MouseButtonRelease:
            self.dropped.emit()
        return kind == event.Type.MouseButtonPress


class TypeDialog(QDialog):
    """A type as it will be: :meth:`command` makes it so."""

    def __init__(self, scene, kind: dict, used: int, picked: int,
                 parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Edit type"))
        self.setMinimumWidth(580)
        theme.style(self, DIALOG)
        #: Whether what was accepted is for the selected walls alone.
        self.apart = False
        self._scene, self._kind = scene, kind
        link = scene.bim
        self._words = lambda key: link.word("layer-" + key.lower())
        self._names = {m["name"]: tuple(c / 255 for c in m["color"])
                       for m in link.project["materials"]}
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
        self.sketch.setVisible(bool(kind["layers"]))
        box.addWidget(self.sketch)
        self._list = QVBoxLayout()
        self._list.setSpacing(5)
        box.addLayout(self._list)
        self._rows: list = []
        for lay in kind["layers"]:
            self._insert(lay)
        self._sizes = self._size_rows(kind)
        if self._sizes:
            box.addLayout(self._size_grid())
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
        for button in (add, mirror):
            button.setVisible(bool(kind["layers"]))
        foot = QHBoxLayout()
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        self.one = QPushButton(
            tr("Only the selected ones") if picked else tr("As a new type"))
        self.one.setToolTip(tr("Makes another type, and leaves this one as "
                               "it is"))
        self.one.clicked.connect(self._accept_apart)
        self.every = QPushButton(tr("Apply to {n} elements", n=used) if used != 1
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
        self.name.textChanged.connect(lambda _t: self._changed())
        self._changed()

    def layers(self) -> list[dict]:
        return [row.layer() for row in self._rows]

    def _insert(self, layer: dict, at: int | None = None) -> _LayerRow:
        row = _LayerRow(layer, self._names, self._words)
        row.changed.connect(self._changed)
        row.gone.connect(self._remove)
        row.dragged.connect(self._drag)
        row.dropped.connect(self._changed)
        at = len(self._rows) if at is None else at
        self._rows.insert(at, row)
        self._list.insertWidget(at, row)
        return row

    def _add(self) -> None:
        last = self._rows[-1].layer()
        self._insert({**last, "thickness": 0.02, "function": "Finish"})
        self._changed()

    def _remove(self, row) -> None:
        self._rows.remove(row)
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
        self.total.setVisible(bool(layers))
        good = all(lay["material"] for lay in layers) and bool(
            self.name.text().strip())
        self.every.setEnabled(good)
        self.one.setEnabled(good)
        for row in self._rows:
            row.findChildren(QToolButton)[-1].setEnabled(len(self._rows) > 1)

    def _accept_apart(self) -> None:
        self.apart = True
        self.accept()

    # ---- a type without layers ------------------------------------------------
    @staticmethod
    def _size_rows(kind: dict) -> list:
        """``(name, metres, what to give the engine for it)`` of the sizes
        that may be typed."""
        params = kind["params"]
        section = params.get("section") or {}
        if "Rectangular" in section:
            size = section["Rectangular"]
            return [(tr(word), size[key], ("section", key)) for word, key in (
                ("Width", "width"), ("Depth", "depth"))]
        shape = params.get("def") or {}
        if shape.get("params"):
            return [(p["name"], p["value"], ("def", k))
                    for k, p in enumerate(shape["params"])
                    if p["kind"] == "Length"]
        words = {"width": tr("Width"), "height": tr("Height"),
                 "thickness": tr("Thickness"), "diameter": tr("Diameter")}
        return [(words[k], params[k], ("plain", k)) for k in words
                if isinstance(params.get(k), float)]

    def _size_grid(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setColumnStretch(0, 1)
        self._spins = []
        for row, (name, value, _way) in enumerate(self._sizes):
            spin = _Centimetres()
            spin.setRange(0.0, 10000.0)
            spin.setDecimals(2)
            spin.setSuffix(" cm")
            spin.setValue(value * 100)
            spin.setFixedWidth(110)
            spin.setAccessibleName(name)
            grid.addWidget(QLabel(name), row, 0)
            grid.addWidget(spin, row, 1)
            self._spins.append(spin)
        return grid

    def _params(self) -> dict:
        """The sizes typed, as the engine takes them."""
        import copy
        out: dict = {}
        for (_name, was, (how, key)), spin in zip(
                self._sizes, getattr(self, "_spins", ())):
            value = round(spin.value() / 100, 5)
            if abs(value - was) < 1e-6:
                continue
            if how == "plain":
                out[key] = value
            else:
                whole = out.setdefault(how, copy.deepcopy(
                    self._kind["params"][how]))
                if how == "section":
                    whole["Rectangular"][key] = value
                else:
                    whole["params"][key]["value"] = value
        return out

    def command(self, groups):
        """What was accepted: the type changed, or another one for the
        elements in ``groups`` (the next ones drawn, with none)."""
        name = self.name.text().strip()
        layers, params = self.layers() or None, self._params()
        kind = self._kind["id"]
        if self.apart:
            return bim_types.new_type(self._scene, kind, name, layers, groups,
                                      **params)
        return bim_types.change_type(self._scene, kind, name, layers,
                                     **params)

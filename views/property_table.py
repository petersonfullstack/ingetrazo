# SPDX-License-Identifier: GPL-3.0-or-later
"""The properties of core/bim_sheet.py on screen: groups that open and close,
a line for each property — its name at the left, its value at the right to
type over, to choose or only to read."""
from __future__ import annotations

from math import isfinite

from PySide6.QtCore import QSettings, QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QSizePolicy,
                               QToolButton, QVBoxLayout, QWidget)

from core import units
from core.bim_sheet import VARIES, cubic, square
from core.i18n import tr
from core.units import fmt_len, localized
from views import ribbon_icons, theme
from views.material_widgets import ElidedLabel

SHEET = """
QWidget#props {{ background: {panel}; }}
QWidget#props QLabel {{ font-size: 12px; }}
QToolButton#prop_head {{ background: {surface}; border: none;
    border-bottom: 1px solid {line}; border-radius: 0; font-weight: 600;
    font-size: 12px; color: {text}; padding: 0 8px 0 5px;
    text-align: left; }}
QToolButton#prop_head:hover {{ background: {hover}; }}
QWidget#prop_row {{ background: {panel}; border-bottom: 1px solid {line}; }}
QLabel#prop_name {{ color: {muted}; padding: 0 6px 0 10px; }}
QLabel#prop_value {{ color: {faint}; padding: 0 6px 0 6px; }}
QFrame#prop_line {{ background: {line}; border: none; }}
QWidget#props QLineEdit, QWidget#props QComboBox {{ background: transparent;
    border: 1px solid transparent; border-radius: 4px; padding: 0 5px;
    min-height: 17px; max-height: 18px; font-size: 12px; color: {text}; }}
QWidget#props QLineEdit:hover, QWidget#props QComboBox:hover {{
    border-color: {line_strong}; background: {canvas}; }}
QWidget#props QLineEdit:focus, QWidget#props QComboBox:focus {{
    border-color: {accent}; background: {canvas}; }}
QWidget#props QComboBox::drop-down {{ border: none; width: 18px; }}
QWidget#props QComboBox::down-arrow {{ image: url({arrow}); width: 9px;
    height: 9px; }}
QPushButton#prop_act {{ background: transparent; border: 1px solid
    transparent; border-radius: 4px; color: {text}; font-size: 12px;
    padding: 0 6px; text-align: left; min-height: 17px; }}
QPushButton#prop_act:hover {{ background: {canvas};
    border-color: {line_strong}; }}
"""

#: Height of a line and of a group's header, and the names' share of the
#: width (ConstructCraft's table.rs).
ROW, NAMES = 22, 46


def shown(value, kind: str) -> str:
    """``value`` as it is read."""
    if value is VARIES:
        return tr("‹several›")
    if value is None:
        return ""
    if kind == "length":
        return fmt_len(value)
    if kind == "size":
        return localized(f"{round(value * 100, 3):g} cm")
    if kind == "percent":
        return localized(f"{round(value * 100, 2):g} %")
    if kind == "angle":
        return localized(f"{round(value, 3):g}°")
    if kind == "number":
        return localized(f"{value:g}")
    return str(value)


def typed(text: str, kind: str):
    """What was typed for a value of that kind; None when it is no such
    thing."""
    text = text.strip()
    if kind == "text":
        return text
    if kind == "length":
        read = units.parse(text, "length", units.model_unit())
        return read.value if read.ok else None
    if kind == "size":
        read = units.parse(text, "length", "cm")
        return read.value if read.ok else None
    try:
        value = float(text.rstrip("%° ").replace("−", "-").replace(",", "."))
    except ValueError:
        return None
    if not isfinite(value):
        return None
    return value / 100 if kind == "percent" else value


class _Edit(QLineEdit):
    """A value typed over: taken on Enter or on leaving, put back on Esc."""

    changed = Signal(object)

    def __init__(self, value, kind: str) -> None:
        super().__init__(shown(value, kind))
        self._was, self._kind = self.text(), kind
        self.setMinimumWidth(40)
        self.editingFinished.connect(self._take)

    def focusInEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().focusInEvent(event)
        self.selectAll()

    def keyPressEvent(self, event) -> None:  # noqa: N802 — Qt override
        if event.key() == Qt.Key_Escape:
            self.setText(self._was)
            self.clearFocus()
            return
        super().keyPressEvent(event)

    def _take(self) -> None:
        text = self.text()
        if text == self._was:
            return
        value = typed(text, self._kind)
        if value is None:
            self.setText(self._was)
            return
        self._was = text
        self.changed.emit(value)


class PropertyTable(QWidget):
    """The groups of one selection. ``commanded(command)`` when a value was
    changed; ``asked(action)`` when a line's button was clicked."""

    commanded = Signal(object)
    asked = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("props")
        self._box = QVBoxLayout(self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(0)
        self._sections, self._colors, self._wanted = [], {}, ""
        self._made: list = []
        self._closed = set(str(QSettings().value(
            "ui/properties_closed", "") or "").split(","))
        theme.style(self, SHEET)

    def show_sections(self, sections, colors=None) -> None:
        """``colors``: ``{material: (r, g, b)}``."""
        self._sections, self._colors = list(sections), dict(colors or {})
        self._build()

    def find(self, text: str) -> None:
        """Only the lines whose name has ``text``."""
        self._wanted = text.strip().casefold()
        self._build()

    def _build(self) -> None:
        for widget in self._made:
            self._box.removeWidget(widget)
            widget.hide()
            widget.deleteLater()
        self._made = []
        for section in self._sections:
            rows = [r for r in section.rows
                    if self._wanted in r.name.casefold()]
            materials = [m for m in section.materials
                         if self._wanted in m[0].casefold()]
            if not rows and not materials:
                continue
            opened = bool(self._wanted) or section.key not in self._closed
            head = QToolButton()
            head.setObjectName("prop_head")
            head.setText(section.title)
            head.setIcon(ribbon_icons.icon(
                "chevron-down" if opened else "chevron-right", 10))
            head.setIconSize(QSize(10, 10))
            head.setFixedHeight(ROW)
            head.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            head.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            head.setCursor(Qt.PointingHandCursor)
            head.setFocusPolicy(Qt.NoFocus)
            head.clicked.connect(lambda _on=False, k=section.key:
                                 self._toggle(k))
            self._add(head)
            if opened:
                for row in rows:
                    self._add(self._line(row))
                if materials:
                    self._add(self._table(materials))

    def _add(self, widget) -> None:
        self._box.addWidget(widget)
        self._made.append(widget)

    def _toggle(self, key: str) -> None:
        self._closed ^= {key}
        QSettings().setValue("ui/properties_closed", ",".join(
            sorted(k for k in self._closed if k)))
        self._build()

    def _line(self, row) -> QWidget:
        if row.kind == "note":            # words on their own, whole
            said = QLabel(row.name)
            said.setWordWrap(True)
            said.setObjectName("prop_note")
            said.setContentsMargins(12, 4, 6, 5)
            said.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
            return said
        line = QWidget()
        line.setObjectName("prop_row")
        line.setAttribute(Qt.WA_StyledBackground)
        lay = QHBoxLayout(line)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        name = ElidedLabel()
        name.setObjectName("prop_name")
        name.show_text(row.name)
        name.setToolTip(row.name)
        rule = QFrame()
        rule.setObjectName("prop_line")
        rule.setFixedWidth(1)
        line.setFixedHeight(ROW)
        lay.addWidget(name, NAMES)
        lay.addWidget(rule)
        if row.value != "" or not row.button:
            lay.addWidget(self._value(row), 0 if row.button
                          else 100 - NAMES)
        if row.button:
            text, action = row.button
            act = QPushButton(text)
            act.setObjectName("prop_act")
            act.setCursor(Qt.PointingHandCursor)
            act.clicked.connect(lambda: self.asked.emit(action))
            lay.addWidget(act, 100 - NAMES)
        return line

    def _value(self, row) -> QWidget:
        def send(value) -> None:
            self.commanded.emit(row.change(value))
        if row.kind == "info" or row.change is None:
            label = QLabel(shown(row.value, row.kind))
            label.setObjectName("prop_value")
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            label.setToolTip(label.text())
            label.setSizePolicy(QSizePolicy.Ignored if not row.button
                                else QSizePolicy.Minimum,
                                QSizePolicy.Preferred)
            return label
        if row.kind == "check":
            box = QWidget()
            lay = QHBoxLayout(box)
            lay.setContentsMargins(7, 0, 6, 0)
            switch = QCheckBox()
            switch.setChecked(row.value is True)
            switch.setAccessibleName(row.name)
            switch.clicked.connect(send)
            lay.addWidget(switch)
            lay.addStretch(1)
            return box
        if row.kind == "choice":
            combo = QComboBox()
            combo.setAccessibleName(row.name)
            combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            keys = [key for key, _text in row.choices]
            for _key, text in row.choices:
                combo.addItem(text)
            combo.setPlaceholderText(tr("‹several›"))
            combo.setCurrentIndex(keys.index(row.value)
                                  if row.value in keys else -1)
            combo.activated.connect(lambda i: keys[i] != row.value
                                    and send(keys[i]))
            combo.setFocusPolicy(Qt.StrongFocus)
            combo.wheelEvent = lambda event: event.ignore()
            return combo
        if row.kind == "edge":
            return self._edge(row, send)
        if row.kind == "color":
            return self._color(row, send)
        edit = _Edit(row.value, row.kind)
        edit.setAccessibleName(row.name)
        edit.changed.connect(send)
        return edit

    def _edge(self, row, send) -> QWidget:
        """As the roof, a gable, or a slope of its own typed in."""
        combo = QComboBox()
        combo.setAccessibleName(row.name)
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.NoInsert)
        combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        texts = dict(row.choices)
        for text in texts.values():
            combo.addItem(text)
        now = texts.get(row.value) or shown(row.value, "percent")
        combo.setCurrentText(now)
        combo.wheelEvent = lambda event: event.ignore()

        def take() -> None:
            text = combo.currentText()
            if text == combo.property("was"):
                return
            value = next((k for k, v in texts.items() if v == text),
                         typed(text, "percent"))
            if value is None and text not in texts.values():
                combo.setCurrentText(combo.property("was"))
                return
            combo.setProperty("was", text)
            send(value)
        combo.setProperty("was", now)
        combo.activated.connect(lambda _i: take())
        combo.lineEdit().editingFinished.connect(take)
        return combo

    def _color(self, row, send) -> QWidget:
        from views.type_editor import swatch
        button = QPushButton()
        button.setObjectName("prop_act")
        button.setAccessibleName(row.name)
        button.setIcon(swatch(self, [c / 255 for c in row.value], 16))

        def pick() -> None:
            from views.color_dialog import get_color
            picked = get_color(QColor(*row.value), self, row.name)
            if picked.isValid():
                send(list(picked.getRgb()[:3]))
        button.clicked.connect(pick)
        return button

    def _table(self, materials) -> QWidget:
        """Each material's colour, area and volume."""
        from views.type_editor import swatch
        holder = QWidget()
        holder.setObjectName("prop_row")
        grid = QGridLayout(holder)
        grid.setContentsMargins(14, 5, 8, 6)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(1, 1)
        for k, (name, area, volume) in enumerate(materials):
            icon = QLabel()
            icon.setPixmap(swatch(self, self._colors.get(
                name, (0.8, 0.8, 0.8))))
            grid.addWidget(icon, k, 0)
            grid.addWidget(QLabel(name), k, 1)
            for column, text in ((2, square(area) if area else ""),
                                 (3, cubic(volume) if volume else "")):
                label = QLabel(text)
                label.setObjectName("prop_value")
                label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                grid.addWidget(label, k, column)
        return holder

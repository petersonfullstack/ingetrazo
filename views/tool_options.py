# SPDX-License-Identifier: GPL-3.0-or-later
"""The fields of a tool that places elements (core/bim_place.py's
``Option``), on its line under the ribbon."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel,
                               QLineEdit, QWidget)

from core.i18n import tr
from views.property_table import shown, typed


class _Levels(QComboBox):
    def __init__(self, levels, usual: str) -> None:
        super().__init__()
        self._levels, self._usual = levels, usual
        self.setMinimumWidth(120)

    def fill(self, value) -> None:
        self.clear()
        self.addItem(self._usual, None)
        for key, name in self._levels():
            self.addItem(name, key)
        self.setCurrentIndex(max(self.findData(value), 0))

    def showPopup(self) -> None:  # noqa: N802 — Qt override
        self.fill(self.currentData())
        super().showPopup()


class ToolOptions(QWidget):
    def __init__(self, tool, viewport, changed) -> None:
        super().__init__()
        self.tool, self._viewport, self._changed = tool, viewport, changed
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.fields: dict = {}
        for option in tool.options:
            field = self._field(option)
            field.setAccessibleName(tr(option.label))
            if option.kind != "check":
                label = QLabel(tr(option.label))
                label.setObjectName("option")
                row.addWidget(label)
            row.addWidget(field)
            row.addSpacing(6)
            self.fields[option.key] = field

    def _take(self, option, value) -> None:
        self.tool.values[option.key] = value
        self._changed()
        self._viewport.setFocus()

    def _field(self, option) -> QWidget:
        value = self.tool.values[option.key]
        if option.kind == "check":
            box = QCheckBox(tr(option.label))
            box.setChecked(bool(value))
            box.toggled.connect(lambda on: self._take(option, on))
            return box
        if option.kind == "level":
            return self._level(option, value)
        if option.kind in ("choice", "system"):
            combo = QComboBox()
            choices = ([(key, tr(text)) for key, text in option.choices]
                       if option.kind == "choice"
                       else self._systems(option))
            for key, text in choices:
                combo.addItem(text, key)
            combo.setCurrentIndex(max(combo.findData(value), 0))
            combo.activated.connect(
                lambda i: self._take(option, combo.itemData(i)))
            return combo
        # Left empty, the engine says it.
        edit = QLineEdit(self._text(option, value))
        edit.setPlaceholderText(tr("Automatic"))
        edit.setFixedWidth(78)

        def take() -> None:
            text = edit.text().strip()
            now = self._read(option, text) if text else None
            if text and now is None:
                edit.setText(self._text(option, self.tool.values[option.key]))
            elif now != self.tool.values[option.key]:
                self._take(option, now)
                edit.setText(self._text(option, now))
        edit.editingFinished.connect(take)
        return edit

    def _level(self, option, value) -> QComboBox:
        """The project's levels, read when the list is opened: they change
        while the tool is in hand."""
        combo = _Levels(self._levels, tr("Next level up") if option.key
                        == "top_level" else tr("Of the view"))
        combo.fill(value)
        combo.activated.connect(
            lambda i: self._take(option, combo.itemData(i)))
        return combo

    def _levels(self) -> list:
        link = self._viewport.scene.bim
        if link is None or link.asleep():
            return []
        return [(lv["id"], lv["name"]) for lv in reversed(link.levels())]

    @staticmethod
    def _text(option, value) -> str:
        if option.kind == "percent" and value is not None:
            value /= 100                  # the engine's are percents already
        return shown(value, "number" if option.kind == "count"
                     else option.kind)

    @staticmethod
    def _read(option, text: str):
        value = typed(text, "number" if option.kind == "count"
                      else option.kind)
        if value is None:
            return None
        if option.kind == "count":
            return max(1, round(value))
        return value * 100 if option.kind == "percent" else value

    def _systems(self, option) -> list:
        link = self._viewport.scene.bim
        known = (link.query("systems_list")
                 if link is not None and link.awake else ())
        first = (None, tr("Automatic"))
        return [first, *((s["id"], f"{s['code']}  ·  {s['name']}")
                         for s in known if s["kind"] in option.choices)]

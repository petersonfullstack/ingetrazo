# SPDX-License-Identifier: GPL-3.0-or-later
"""Asks how the sheets of a road are to be — paper, scale, heights — and
writes them as a PDF."""
from __future__ import annotations

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFormLayout, QLabel,
                               QLineEdit)

from core import road_sheets
from core.i18n import tr


class RoadSheetsDialog(QDialog):
    def __init__(self, window, terrain, road) -> None:
        super().__init__(window)
        self._window, self._terrain, self._road = window, terrain, road
        self.setWindowTitle(tr("Sheets of the Road"))
        kept = QSettings()
        form = QFormLayout(self)
        self.title = QLineEdit(road.name)
        self.paper = QComboBox()
        for name in road_sheets.PAPERS:
            self.paper.addItem(name.upper(), name)
        self.scale = QComboBox()
        for n in road_sheets.SCALES:
            self.scale.addItem(f"1:{n}", n)
        self.rise = QComboBox()
        for n in road_sheets.RISES:
            self.rise.addItem(tr("{n} times", n=n), n)
        for box, key, first in ((self.paper, "paper", "a3"),
                                (self.scale, "scale", 500),
                                (self.rise, "rise", 10)):
            known = kept.value(f"road_sheets/{key}", first)
            box.setCurrentIndex(max(box.findData(type(first)(known)), 0))
        self.sections = QCheckBox(tr("With the cross sections"))
        self.sections.setChecked(True)
        self.count = QLabel()
        form.addRow(tr("Title"), self.title)
        form.addRow(tr("Paper"), self.paper)
        form.addRow(tr("Scale"), self.scale)
        form.addRow(tr("Heights drawn taller"), self.rise)
        form.addRow(self.sections)
        form.addRow(self.count)
        buttons = QDialogButtonBox(QDialogButtonBox.Save
                                   | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._write)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def made(self) -> dict:
        return road_sheets.sheets(
            self._terrain, self._road, self.paper.currentData(),
            self.scale.currentData(), self.rise.currentData(),
            self.title.text().strip(), self.sections.isChecked())

    def _write(self) -> None:
        from views.filedialogs import file_dialogs
        path, _kind = file_dialogs.getSaveFileName(
            self, tr("Sheets of the Road"), f"{self._road.name}.pdf",
            "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        kept = QSettings()
        for key in ("paper", "scale", "rise"):
            kept.setValue(f"road_sheets/{key}",
                          getattr(self, key).currentData())
        found = self.made()
        count = road_sheets.write(path, found)
        self._window.viewport.flash_status("  ·  ".join(
            [tr("{n} sheets written", n=count), *found["notes"]]), 9000)
        self.accept()

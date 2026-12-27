# SPDX-License-Identifier: GPL-3.0-or-later
"""What the BIM engine answers of a network, a check or a takeoff, read as
tables: one for each list in the answer, and its single values over them."""
from __future__ import annotations

import csv

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFileDialog, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout)

from core.i18n import tr
from core.units import localized
from views import theme
from views.type_editor import DIALOG

#: The engine's fields, as they are read.
WORDS = {
    "air_points": "Rods", "bars": "Bars", "bars_to_buy": "Bars to buy",
    "breaker_a": "Breaker (A)", "checked": "Points checked",
    "circuits": "Circuits", "class": "Protection class", "code": "Code",
    "conductor_mm2": "Conductor (mm²)", "count": "Count",
    "couplings": "Couplings", "current_a": "Current (A)",
    "cut_length": "Cut length (m)", "depth": "Depth (m)",
    "devices": "Devices", "diameter": "Diameter (m)",
    "diameter_mm": "Diameter (mm)", "drain_units": "Drainage units",
    "elements": "Elements", "excavation": "Excavation (m³)",
    "backfill": "Backfill (m³)", "bedding": "Bedding (m³)",
    "surround": "Surround (m³)", "fittings": "Fittings",
    "flow_l_s": "Flow (L/s)", "id": "Number", "kind": "Kind",
    "length": "Length (m)", "length_m": "Length (m)", "load": "Load",
    "mark": "Mark", "marks": "Marks", "members": "Members",
    "mesh_width": "Mesh (m)", "name": "Name", "nodes": "Nodes",
    "ok": "Suitable", "outlets": "Outlets", "panels": "Boards",
    "panel": "Board", "pipes": "Pipes", "power_va": "Power (VA)",
    "protected": "Protected", "racks": "Racks", "ratio": "Ratio",
    "required_mm": "Required (mm)", "roofs": "Roofs", "size": "Size",
    "spacing": "Spacing (m)", "speed_m_s": "Speed (m/s)",
    "sphere_radius": "Sphere radius (m)", "supply_weight": "Supply weight",
    "system": "System", "systems": "Systems", "total": "Total",
    "trenches": "Trenches", "type": "Type", "unprotected": "Unprotected",
    "voltage": "Voltage (V)", "voltage_drop_pct": "Voltage drop (%)",
    "wall": "Wall", "walls": "Walls", "block": "Block",
    "blocks": "Blocks", "whole": "Whole", "half": "Half", "cut": "Sawn",
    "channel": "Channel", "channel_half": "Half channel",
    "channel_cut": "Cut channel", "buy": "Whole to buy",
    "buy_half": "Half to buy", "buy_channel": "Channel to buy",
    "mortar": "Mortar (m³)", "concrete": "Concrete (m³)",
    "loss": "Loss in the cuts", "courses": "Courses",
    "notices": "To check", "notice": "Notice", "width": "Width (m)", "valves": "Valves", "weight": "Weight (kg)",
    "series": "Series", "supports": "Supports",
    "max_link_length": "Longest link (m)"}
#: Fields for the program and not for the reader.
HIDDEN = {"color", "missing", "cuts", "warnings", "size2"}


def words(key: str) -> str:
    return tr(WORDS.get(key) or key.replace("_", " ").capitalize())


def shown(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return tr("Yes") if value else tr("No")
    if isinstance(value, float):
        return localized(f"{value + 0.0:.3f}".rstrip("0").rstrip("."))
    if isinstance(value, dict):
        return str(value.get("name") or value.get("id") or ", ".join(
            f"{words(k)} {shown(v)}" for k, v in value.items()))
    if isinstance(value, list):
        return (", ".join(map(shown, value)) if len(value) < 6
                else str(len(value)))
    return str(value)


def read(answer) -> tuple:
    """``(single values, [(title, fields, rows)])`` of the answer."""
    if isinstance(answer, list):
        answer = {"systems": answer}
    single, tables = [], []
    for key, value in answer.items():
        if key in HIDDEN:
            continue
        if isinstance(value, dict):
            single += [(f"{words(key)} · {words(k)}", shown(v))
                       for k, v in value.items() if k not in HIDDEN]
        elif isinstance(value, list) and value and isinstance(value[0], dict):
            fields = [k for k in value[0] if k not in HIDDEN]
            tables.append((words(key), fields,
                           [[shown(row.get(f)) for f in fields]
                            for row in value]))
        else:
            single.append((words(key), "0" if value == [] else shown(value)))
    return single, tables


class ReportDialog(QDialog):
    def __init__(self, window, title: str, answer) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(title)
        self.resize(820, 460)
        theme.style(self, DIALOG)
        single, self.tables = read(answer)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(10)
        if single:
            form = QFormLayout()
            form.setHorizontalSpacing(18)
            for name, value in single:
                form.addRow(QLabel(name), QLabel(value))
            box.addLayout(form)
        self.tabs = QTabWidget()
        for name, fields, rows in self.tables:
            table = QTableWidget(len(rows), len(fields))
            table.setHorizontalHeaderLabels([words(f) for f in fields])
            table.verticalHeader().hide()
            table.setEditTriggers(QTableWidget.NoEditTriggers)
            table.horizontalHeader().setSectionResizeMode(
                QHeaderView.ResizeToContents)
            table.horizontalHeader().setStretchLastSection(True)
            for r, row in enumerate(rows):
                for c, text in enumerate(row):
                    table.setItem(r, c, QTableWidgetItem(text))
            self.tabs.addTab(table, f"{name} ({len(rows)})")
        if self.tables:
            box.addWidget(self.tabs, 1)
        else:
            box.addWidget(QLabel(tr("There is nothing in the project for this "
                                    "yet.")))
            box.addStretch(1)
        foot = QHBoxLayout()
        self.save = QPushButton(tr("Export CSV…"))
        self.save.setEnabled(bool(self.tables))
        self.save.clicked.connect(self._save)
        close = QPushButton(tr("Close"))
        close.setObjectName("main")
        close.clicked.connect(self.accept)
        foot.addWidget(self.save)
        foot.addStretch(1)
        foot.addWidget(close)
        box.addLayout(foot)

    def _save(self) -> None:
        _name, fields, rows = self.tables[self.tabs.currentIndex()]
        path, _kind = QFileDialog.getSaveFileName(
            self, tr("Export CSV…"), f"{self.windowTitle()}.csv", "CSV (*.csv)")
        if path:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                csv.writer(f, delimiter=";").writerows(
                    [[words(k) for k in fields], *rows])

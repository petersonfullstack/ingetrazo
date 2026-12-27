# SPDX-License-Identifier: GPL-3.0-or-later
"""The window that turns modelled blocks into walls (core/bim_walls.py)."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from core import bim_types, bim_walls
from core.bim_sheet import cubic
from core.i18n import tr
from core.units import fmt_len
from views import theme
from views.type_editor import DIALOG, cm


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
        kinds = [k for k in (bim_types.read(link, t["id"])
                             for t in link.types("wall")) if k["layers"]]
        for size, combo in self._types.items():
            own = bim_walls.fitting_type(link, size)
            if own is None:
                combo.addItem(tr("New type of {size}", size=cm(size)), None)
            for t in sorted(kinds, key=lambda t: abs(
                    bim_types.thickness_of(t) - size)):
                combo.addItem(f"{t['name']}  ·  "
                              f"{cm(bim_types.thickness_of(t))}", t["id"])
            combo.setCurrentIndex(combo.findData(own))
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

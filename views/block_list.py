# SPDX-License-Identifier: GPL-3.0-or-later
"""The user's list of blocks, to edit, and what the lines of the blocks in
the properties open."""
from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from core import bim_blocks, bim_link
from core.i18n import tr
from core.masonry import Block
from core.units import localized
from views import theme
from views.property_table import typed
from views.type_editor import DIALOG

#: No block is under a centimetre or over a metre.
LEAST, MOST = 0.02, 1.0


class BlockListDialog(QDialog):
    def __init__(self, window) -> None:
        super().__init__(window)
        self.setWindowTitle(tr("List of blocks"))
        self.resize(520, 380)
        theme.style(self, DIALOG)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(10)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([
            tr("Name"), tr("Width (cm)"), tr("Height (cm)"),
            tr("Length (cm)")])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch)
        for block in bim_blocks.blocks():
            self._row(block)
        box.addWidget(self.table, 1)
        self.wrong = QLabel()
        self.wrong.setWordWrap(True)
        self.wrong.hide()
        box.addWidget(self.wrong)
        foot = QHBoxLayout()
        for text, act in ((tr("Add"), self._add), (tr("Remove"),
                                                   self._remove)):
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _on=False, a=act: a())
            foot.addWidget(button)
        foot.addStretch(1)
        cancel = QPushButton(tr("Cancel"))
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        save = QPushButton(tr("Save"))
        save.setObjectName("main")
        save.clicked.connect(self._save)
        foot.addWidget(cancel)
        foot.addWidget(save)
        box.addLayout(foot)

    def _row(self, block: Block) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c, text in enumerate((block.name, *(
                localized(f"{round(v * 100, 2):g}") for v in (
                    block.width, block.height, block.length)))):
            self.table.setItem(r, c, QTableWidgetItem(text))

    def _add(self) -> None:
        self._row(Block(tr("New block"), 0.14, 0.19, 0.39))
        self.table.editItem(self.table.item(self.table.rowCount() - 1, 0))

    def _remove(self) -> None:
        for r in sorted({i.row() for i in self.table.selectedIndexes()},
                        reverse=True):
            self.table.removeRow(r)

    def read(self) -> list[Block] | None:
        """The rows as blocks; None, and says which, when one is not."""
        out = []
        for r in range(self.table.rowCount()):
            name, *sizes = (self.table.item(r, c).text() for c in range(4))
            sizes = [typed(s, "size") for s in sizes]
            if not name.strip() or not all(
                    s is not None and LEAST <= s <= MOST for s in sizes):
                self.wrong.setText(tr(
                    "Row {n}: a name, and sizes between {a} and {b} cm",
                    n=r + 1, a=2, b=100))
                self.wrong.show()
                self.table.selectRow(r)
                return None
            out.append(Block(name.strip(), *sizes))
        return out

    def _save(self) -> None:
        # What is being typed counts.
        self.table.setCurrentItem(None)
        rows = self.read()
        if rows is not None:
            bim_blocks.keep_blocks(rows)
            self.accept()


def ask(panel, action: str, walls) -> None:
    """What a button of the blocks' lines does, for the ``walls``."""
    window = panel._window
    if action == "block_core":
        window.run_bim(bim_blocks.fit_core(walls))
    elif action == "block_off":
        window.run_bim(bim_blocks.take_off(walls))
    elif action == "block_table":
        from views.engine_report import ReportDialog
        link = window.viewport.scene.bim
        ReportDialog(window, tr("Table of blocks"), bim_blocks.table(
            link, [bim_link.element_id(g) for g in walls])).show()
    elif BlockListDialog(window).exec() == QDialog.Accepted:
        panel._seen = None
        panel.refresh()

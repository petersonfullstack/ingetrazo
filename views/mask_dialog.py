# SPDX-License-Identifier: GPL-3.0-or-later
"""The drawings laid under the storeys (core/drawing_masks.py): which file is
under each level, its layers, how big it is, where it lies, and reading it
again."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PySide6.QtCore import QLineF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QSplitter

from core import drawing_masks, levels
from core.history import CommandRejected
from core.i18n import tr
from core.units import localized
from views import theme
from views.filedialogs import file_dialogs as filedialogs
from views.calc_dialogs import CalcDialog
from views.calc_plan import PlanView


class MaskView(PlanView):
    """The lines of a drawing, on which two points are clicked."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName(tr("The drawing"))
        self.placing = []
        self._ends = np.zeros((0, 2))

    def take(self, lines: list, key: str) -> None:
        self.structure = np.concatenate(lines) if lines else np.zeros(
            (0, 2, 2))
        self._ends = self.structure.reshape(-1, 2)
        if key != self.storey:
            self.storey, self._zoom = key, 1.0
            self._pan *= 0
        self.update()

    def _box(self) -> tuple:
        if not len(self._ends):
            return 0, 0, 1, 1
        return (*map(float, self._ends.min(0)), *map(float, self._ends.max(0)))

    def snapped(self, at) -> tuple[float, float]:
        """The end of a line near the mouse, else where it is."""
        p = self.back(at)
        if len(self._ends):
            far = np.hypot(*(self._ends - p).T)
            n = int(far.argmin())
            if far[n] < 9 / self._scale()[0]:
                return float(self._ends[n][0]), float(self._ends[n][1])
        return p

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(look["canvas"]))
        if self.structure is None:
            return
        p.setPen(QPen(QColor(look["muted"]), 1))
        p.drawLines([QLineF(self.to(*a), self.to(*b))
                     for a, b in self.structure])
        p.setPen(QPen(QColor(look["accent"]), 2))
        spots = [*self.placing] + ([self._over] if self._over else [])
        for q in spots:
            p.drawEllipse(self.to(*q), 4, 4)
        if len(self.placing) == 2:
            p.drawLine(self.to(*self.placing[0]), self.to(*self.placing[1]))


class MasksDialog(CalcDialog):
    """The drawings under the storeys."""

    def __init__(self, window) -> None:
        self._uid, self._told = "", ""
        self._points: list = []
        self._true, self._to, self._turn = 0.0, [0.0, 0.0], 0.0
        rows = levels.levels_of(window.viewport.scene)
        self._level = rows[-1]["id"] if rows else ""
        super().__init__(window, tr("Drawings under the Storeys"), (900, 640))

    # ---- what there is --------------------------------------------------------------
    def _levels(self) -> list:
        return [(lv["id"], lv["name"]) for lv in levels.levels_of(
            self._scene)]

    def _one(self):
        masks = drawing_masks.of(self._scene)
        return next((g for g in masks if g.uid == self._uid),
                    masks[0] if masks else None)

    def _now(self) -> tuple | None:
        now = super()._now()
        return now and (*now, tuple(
            id(g) for g in drawing_masks.of(self._scene)))

    def fill(self, box) -> None:
        if not self._levels():
            self.hint(box, tr("Create the levels first."))
            box.addStretch(1)
            return
        box.addWidget(self.row(
            tr("Level"), self.choice(self._level, self._levels(),
                                     lambda v: self._keep("_level", v),
                                     tr("Level")),
            self.button(tr("Add a drawing…"), self._add), None))
        self.hint(box, tr("A DXF or DWG at the height of its level, to draw "
                          "over: points are caught on it, and nothing in it "
                          "is changed."))
        if self._told:
            box.addWidget(QLabel(f"<b>{self._told}</b>"))
        masks = drawing_masks.of(self._scene)
        if not masks:
            box.addStretch(1)
            return
        one = self._one()
        table = self.grid(box, [tr("Shown"), tr("File"), tr("Level"), "", ""],
                          (1,))
        table.setMaximumHeight(170)
        for g in masks:
            own = g.ext[drawing_masks.KEY]
            name = QLabel(("<b>{}</b>" if g is one else "{}").format(
                Path(own["path"]).name))
            name.setToolTip(own["path"])
            self.line(
                table, self.check(not g.hidden, lambda on, g=g: self.apply(
                    drawing_masks.visible(g, bool(on))), ""), name,
                self.choice(own["level"], self._levels(), lambda v, g=g:
                            self._run(lambda: drawing_masks.to_level(
                                self._scene, g, v)), tr("Level")),
                self.button(tr("Read again"), lambda g=g: self._again(g)),
                self.button(tr("Remove"), lambda g=g: self.apply(
                    drawing_masks.remove([g]))))
        table.resizeColumnsToContents()
        table.cellClicked.connect(lambda r, _c: self._keep(
            "_uid", masks[r].uid))
        if len(masks) > 1:
            box.addWidget(self.row(tr("What is below is of"), self.choice(
                one.uid, [(g.uid, "{} · {}".format(g.name, dict(
                    self._levels()).get(g.ext[drawing_masks.KEY]["level"],
                                        ""))) for g in masks],
                lambda v: self._keep("_uid", v), tr("Drawing")), None))
        self._parts(box, one)

    def _keep(self, name: str, value) -> None:
        if name == "_uid":
            self._points = []
        setattr(self, name, value)
        self.later()

    def _parts(self, box, g) -> None:
        """Its layers, and its lines to measure on."""
        own = g.ext[drawing_masks.KEY]
        split = QSplitter(Qt.Horizontal)
        listed = QListWidget()
        listed.setAccessibleName(tr("Layers"))
        for c in g.children:
            item = QListWidgetItem(c.name)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked if c.hidden else Qt.Checked)
            listed.addItem(item)

        def layers(item) -> None:
            off = set(own["off"]) - {item.text()}
            if item.checkState() != Qt.Checked:
                off.add(item.text())
            self.apply(drawing_masks.show(g, off))
        listed.itemChanged.connect(layers)
        view = self._view = MaskView()
        view.take(drawing_masks.lines_of(self._scene, g), g.uid)
        view.placing = list(self._points)
        view.placed.connect(self._click)
        split.addWidget(listed)
        split.addWidget(view)
        split.setSizes([200, 600])
        box.addWidget(split, 3)
        p = self._points
        far = math.dist(*p) if len(p) == 2 else 0.0
        size = self.button(tr("Make it that big"), lambda: self._run(
            lambda: drawing_masks.sized(g, far, self._true)))
        size.setEnabled(bool(far))
        box.addWidget(self.row(
            tr("Between the two points clicked: {d} m. It is", d=localized(
                f"{far:.3f}")) if far else tr(
                "Click two points of the drawing to measure it. It is"),
            self.number(self._true, lambda v: setattr(self, "_true", v), 0,
                        1e5, " m", 3, tr("What it is")), size, None))

        def to(k):
            return lambda v: self._to.__setitem__(k, v)
        move = self.button(tr("Move it there"), lambda: self._run(
            lambda: drawing_masks.moved(g, p[0], tuple(self._to),
                                        self._turn)))
        move.setEnabled(bool(p))
        box.addWidget(self.row(
            tr("The first point goes to"), "X", self.number(
                self._to[0], to(0), -1e5, 1e5, " m", 3, "X"), "Y",
            self.number(self._to[1], to(1), -1e5, 1e5, " m", 3, "Y"),
            tr("turned"), self.number(
                self._turn, lambda v: setattr(self, "_turn", v), -360, 360,
                "°", 2, tr("turned")), move, None))
        others = [lv for lv in self._levels() if lv[0] != own["level"]]
        if others:
            self._more = others[0][0]
            box.addWidget(self.row(
                tr("The same drawing under"), self.choice(
                    self._more, others, lambda v: setattr(self, "_more", v),
                    tr("One more level")), self.button(
                        tr("Copy"), lambda: self._run(
                            lambda: drawing_masks.copied(
                                self._scene, g, self._more))), None))

    def _click(self, x: float, y: float) -> None:
        self._points = [*self._points[-1:], (x, y)] if len(
            self._points) < 2 else [(x, y)]
        self.later()

    # ---- what is done ---------------------------------------------------------------
    def _run(self, make) -> None:
        try:
            step = make()
        except CommandRejected as why:
            self.wrong.setText(str(why))
            return
        if self.apply(step):
            self._points = []

    def _open(self, path: Path):
        """``(the DXF to read, what throws it away)`` of a file."""
        if path.suffix.lower() != ".dwg":
            return path, None
        from formats.dwg_bridge import discard_temp_dxf
        dxf = self._window.dwg_as_dxf(path)
        return dxf, dxf and (lambda: discard_temp_dxf(dxf))

    def _with(self, path: Path, work) -> None:
        """``work(dxf, the document read)`` with a file of the user."""
        from formats.dxf_in import open_document
        self.wrong.clear()
        if not path.is_file():
            self.wrong.setText(tr("The file is not there any more: {path}",
                                  path=path))
            return
        read, drop = self._open(path)
        if read is None:
            return
        try:
            step = work(read, open_document(read))
        except Exception as why:  # noqa: BLE001 — of a file not ours
            self.wrong.setText(self._window._dxf_failure_text(why, path))
            return
        finally:
            if drop:
                drop()
        if step is not None and self.apply(step):
            self._told = tr("Read: {name}", name=path.name)

    def _add(self) -> None:
        said, _kind = filedialogs.getOpenFileName(
            self, tr("Add a drawing"), "", tr(
                "Drawings (*.dxf *.dwg);;All files (*)"))
        if said:
            self._put(Path(said))

    def _put(self, path: Path, unit: float | None = None) -> None:
        def work(read, doc):
            from formats.dxf_in import suggest_unit_scale
            k = unit
            if k is None:
                got = self._window._dxf_options(
                    path, suggest_unit_scale(doc)[0], ask_faces=False)
                if got is None:
                    return None
                k = got[0]
            step = drawing_masks.AddMask(self._scene, self._level, path,
                                         read, k, doc)
            self._uid = step.group.uid
            self._points = []
            return step
        self._with(path, work)

    def _again(self, g) -> None:
        self._with(Path(g.ext[drawing_masks.KEY]["path"]),
                   lambda read, doc: drawing_masks.again(g, read, doc))

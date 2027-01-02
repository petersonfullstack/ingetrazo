# SPDX-License-Identifier: GPL-3.0-or-later
"""The structure made from a drawing under a storey or from an IFC
(core/structure_in.py): which layers are columns and beams, what is found
drawn over the drawing, and the step that creates it."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QLabel

from core import drawing_masks, levels, structure_in
from core.history import CommandRejected
from core.i18n import tr
from core.structure_in import Profile
from core.units import localized
from views import theme
from views.filedialogs import file_dialogs as filedialogs
from views.calc_dialogs import CalcDialog
from views.mask_dialog import MaskView

#: Words the layers of columns and of beams have in their names.
WORDS = {"columns": ("pilar", "column", "colun", "pillar"),
         "beams": ("viga", "beam")}


class FoundView(MaskView):
    """What was found, over the lines it was found in."""

    found = None

    def _box(self) -> tuple:
        if len(self._ends) or self.found is None:
            return super()._box()
        pts = [c.at for c in self.found.columns] + [
            p for b in self.found.beams for p in (b.a, b.b)] + [
                p for s in self.found.slabs for p in s.ring]
        if not pts:
            return 0, 0, 1, 1
        xs, ys = zip(*pts)
        return min(xs), min(ys), max(xs), max(ys)

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt override
        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self._held is not None:
            super().mouseMoveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().paintEvent(event)
        if self.found is None:
            return
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        k = self._scale()[0]
        ink = QColor(look["accent"])
        pale = QColor(ink)
        pale.setAlpha(22)
        p.setPen(Qt.NoPen)
        p.setBrush(pale)
        for s in self.found.slabs:
            p.drawPolygon(QPolygonF([self.to(*q) for q in s.ring]))
        pale.setAlpha(150)
        for b in self.found.beams:
            wide = .15 if isinstance(b.size, Profile) else b.size[0]
            pen = QPen(pale, max(wide * k, 2))
            pen.setCapStyle(Qt.FlatCap)
            p.setPen(pen)
            p.drawLine(self.to(*b.a), self.to(*b.b))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(look["text"]))
        for c in self.found.columns:
            p.drawPolygon(QPolygonF([QPointF(self.to(*q[:2])) for q in
                                     c.outline().exterior.coords]))


class StructureInDialog(CalcDialog):
    """Columns, beams and slabs out of a drawing or of an IFC."""

    def __init__(self, window) -> None:
        self._uid = ""
        self._roles: dict = {}
        self._wide = 0.0
        self._deep, self._thick = .40, .10
        self._base = None
        self._ifc: tuple | None = None
        self._level = None
        self._want = dict.fromkeys(("columns", "beams", "slabs", "walls",
                                    "feet", "stairs"), True)
        self._told = ""
        #: What was found last, and for what: nothing is read twice.
        self._read: tuple | None = None
        super().__init__(window, tr("Structure from a Drawing or an IFC"), (
            940, 700), ((tr("From a drawing"), "drawing"),
                        (tr("From an IFC"), "ifc")))

    def _now(self) -> tuple | None:
        now = super()._now()
        return now and (*now, tuple(
            id(g) for g in drawing_masks.of(self._scene)))

    def _put(self, name: str, value) -> None:
        setattr(self, name, value)
        self.later()

    # ---- a drawing ------------------------------------------------------------------
    def drawing(self, box) -> None:
        masks = drawing_masks.of(self._scene)
        if not masks:
            self.hint(box, tr("Put a drawing under a storey first."))
            box.addWidget(self.row(self.button(
                tr("Drawings under the Storeys"), self._masks), None))
            box.addStretch(1)
            return
        if self._told:
            box.addWidget(QLabel(f"<b>{self._told}</b>"))
        rows = levels.levels_of(self._scene)
        names = {lv["id"]: lv["name"] for lv in rows}
        g = next((g for g in masks if g.uid == self._uid), masks[0])
        level = g.ext[drawing_masks.KEY]["level"]
        by = drawing_masks.by_layer(g)
        roles = self._roles.setdefault(g.uid, {
            what: next((n for n in by if any(w in n.casefold()
                                             for w in words)), "")
            for what, words in WORDS.items()})
        layers = [("", "—"), *((n, n) for n in by)]

        def role(what):
            def send(v) -> None:
                roles[what] = v
                self.later()
            return send
        box.addWidget(self.row(
            tr("Drawing"), self.choice(g.uid, [(m.uid, "{} · {}".format(
                m.name, names.get(m.ext[drawing_masks.KEY]["level"], "")))
                for m in masks], lambda v: self._put("_uid", v), tr(
                    "Drawing")),
            tr("Layer of the columns"), self.choice(
                roles["columns"], layers, role("columns"), tr(
                    "Layer of the columns")),
            tr("Layer of the beams"), self.choice(
                roles["beams"], layers, role("beams"), tr(
                    "Layer of the beams")), None))
        top = next((lv["z"] for lv in rows if lv["id"] == level), 0.0)
        under = [lv for lv in rows if lv["z"] < top - .30]
        base = next((lv for lv in under if lv["id"] == self._base),
                    under[0] if under else None)
        box.addWidget(self.row(
            tr("Beams drawn by"), self.choice(
                bool(self._wide), [(False, tr("their two faces")), (
                    True, tr("their axis"))], lambda v: self._put(
                        "_wide", .15 if v else 0.0), tr("Beams drawn by")),
            *((tr("Width"), self.number(
                self._wide * 100, lambda v: self._put("_wide", v / 100), 8,
                100, " cm", 1, tr("Width"))) if self._wide else ()),
            tr("Depth of the beams"), self.number(
                self._deep * 100, lambda v: self._put("_deep", v / 100), 15,
                300, " cm", 1, tr("Depth of the beams")),
            tr("Thickness of the slab"), self.number(
                self._thick * 100, lambda v: self._put("_thick", v / 100), 0,
                60, " cm", 1, tr("Thickness of the slab"), tr("no slab")),
            *((tr("Columns from"), self.choice(
                base["id"], [(lv["id"], lv["name"]) for lv in under],
                lambda v: self._put("_base", v), tr("Columns from")))
              if base else ()), None))
        if base is None:
            self.hint(box, tr("There is no level under that of the drawing "
                              "for its columns to stand on."))
            box.addStretch(1)
            return
        asked = (g, *roles.values(), float(base["z"]), float(top),
                 self._deep, self._thick, self._wide)
        if self._read is None or self._read[0] != asked:
            self._read = (asked, structure_in.from_lines(
                by.get(roles["columns"], []), by.get(roles["beams"], []),
                (float(base["z"]), float(top)), self._deep, self._thick,
                self._wide or None))
        found = self._read[1]
        view = FoundView()
        view.take(list(by.values()), g.uid)
        view.found = found
        self._shows(box, view, found)

    def _masks(self) -> None:
        from views.calc_dialogs import opened
        from views.mask_dialog import MasksDialog
        opened(self._window, MasksDialog)

    # ---- an IFC -----------------------------------------------------------------------
    def ifc(self, box) -> None:
        name = Path(self._ifc[0]).name if self._ifc else ""
        box.addWidget(self.row(self.button(tr("Choose the IFC…"),
                                           self._choose), name, None))
        self.hint(box, tr("IFC 2x3 or 4. Its columns, beams, slabs, walls of "
                          "concrete, foundations and stairs come with their "
                          "levels and sizes; what the project has already "
                          "stays as it is."))
        if self._told:
            box.addWidget(QLabel(f"<b>{self._told}</b>"))
        if not self._ifc:
            box.addStretch(1)
            return
        found = self._ifc[1]
        tops = sorted({round(b.z[0], 2) for b in found.beams} | {
            round(s.top, 2) for s in found.slabs} | {
                round(c.z[1], 2) for c in found.columns}, reverse=True)
        view = FoundView()
        view.take([], self._ifc[0])
        here = self._level if self._level in tops else tops[0] if tops \
            else 0.0

        def near(z) -> bool:
            return abs(z - here) < .30
        view.found = structure_in.Found(
            [c for c in found.columns if near(c.z[1])],
            [b for b in found.beams if near(b.z[0])],
            [s for s in found.slabs if near(s.top)])
        if len(tops) > 1:
            box.addWidget(self.row(tr("Shown at"), self.choice(
                here, [(z, localized(f"{z:+.2f} m")) for z in tops],
                lambda v: self._put("_level", v), tr("Shown at")), None))
        if found.levels:
            box.addWidget(QLabel(tr("Levels: {what}", what="  ·  ".join(
                f"{n} ({localized(f'{z:+.2f}')})"
                for n, z in found.levels))))
        self._shows(box, view, found)

    def _choose(self) -> None:
        said, _kind = filedialogs.getOpenFileName(
            self, tr("Choose the IFC"), "", tr(
                "IFC models (*.ifc);;All files (*)"))
        if said:
            self._take(Path(said))

    def _take(self, path: Path) -> None:
        self.wrong.clear()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._ifc = (str(path), structure_in.from_ifc(
                path, self._scene))
            self._told = ""
        except CommandRejected as why:
            self.wrong.setText(str(why))
        finally:
            QApplication.restoreOverrideCursor()
        self.later()

    # ---- what was found -----------------------------------------------------------------
    def _shows(self, box, view, found) -> None:
        self._view, self._found = view, found
        box.addWidget(view, 1)
        rows = (("columns", "Structural columns"), ("beams", "Beams"),
                ("slabs", "Slabs"), *((k, n) for k, n in (
                    ("walls", "Concrete walls"), ("feet", "Foundations"), (
                        "stairs", "Stairs")) if getattr(found, k)))

        def want(key):
            return lambda on: self._want.__setitem__(key, bool(on))
        make = self.button(tr("Create in the project"), self._make)
        make.setObjectName("main")
        make.setEnabled(any(getattr(found, k) for k, _n in rows))
        box.addWidget(self.row(*(self.check(
            self._want[k], want(k), f"{tr(n)}: {len(getattr(found, k))}",
            tr(n)) for k, n in rows), make, None))
        for words in found.notes:
            self.hint(box, words)
        if found.left:
            more = len(found.left) - 4
            label = QLabel(tr("Not created: {what}", what="; ".join(
                found.left[:4]) + (f"; +{more}" if more > 0 else "")))
            label.setObjectName("hint")
            label.setWordWrap(True)
            label.setToolTip("\n".join(found.left))
            box.addWidget(label)

    def _make(self) -> None:
        try:
            step = structure_in.put(self._scene, self._found, **self._want)
        except CommandRejected as why:
            self.wrong.setText(str(why))
            return
        if self.apply(step):
            n = structure_in.told(step)
            self._told = tr("Created: {c} columns, {b} beams, {s} slabs",
                            c=n["columns"], b=n["beams"], s=n["slabs"])
            for key, words in (("walls", tr("{n} walls")), (
                    "feet", tr("{n} foundations")), (
                        "stairs", tr("{n} stairs"))):
                if n[key]:
                    self._told += ", " + words.format(n=n[key])
            if n["there"]:
                self._told += "  ·  " + tr("there already: {n}", n=n["there"])

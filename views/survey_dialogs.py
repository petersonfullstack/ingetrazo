# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of the surveyor's work (core/site_studies/survey.py): lists to
type or to open, points by calculation, a terrain by a method and the
descriptions of the lots."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from core import civil, roads
from core import site_studies as studies
from core.i18n import tr
from core.site_studies import survey
from core.site_studies.commands import EditStudyCommand
from views.filedialogs import file_dialogs
from views.road_plot import typed_number

LISTS = "(*.csv *.txt *.xyz *.pnt)"
BOOKS = "(*.rw5 *.gsi *.jxl *.xml *.csv *.txt *.raw)"


def read_text(path) -> str:
    raw = Path(path).read_bytes()
    for code in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(code)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def terrain_for(window):
    """The terrain it goes on, or None with the reason said."""
    from tools.road import the_terrain
    scene = window.viewport.scene
    found = the_terrain(scene)
    if found is None:
        from core.terrain_mesh import is_terrain
        window.viewport.flash_status(tr(
            "Select the terrain too: there are several") if any(map(
                is_terrain, scene.groups)) else tr("There is no terrain yet"),
            6000)
    return found


def _chosen(window, kind: str):
    """The study of that kind that is selected, or the only one."""
    scene = window.viewport.scene
    found = [c for g in scene.groups for c in studies.studies_of(g)
             if c.ext[studies.KEY]["kind"] == kind]
    picked = [c for c in found if c in scene.selection]
    return (picked or found or [None])[0] if picked or len(found) == 1 \
        else None


# ---- Lists -----------------------------------------------------------------------

class LinesDialog(QDialog):
    def __init__(self, parent, title: str, text: str, files: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 420)
        self.text = QPlainTextEdit(text)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self._files = files
        buttons = QDialogButtonBox(QDialogButtonBox.Ok
                                   | QDialogButtonBox.Cancel)
        opened = QPushButton(tr("Open a file…"))
        opened.clicked.connect(self._open)
        buttons.addButton(opened, QDialogButtonBox.ResetRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box = QVBoxLayout(self)
        box.addWidget(self.text, 1)
        box.addWidget(buttons)

    def _open(self) -> None:
        path, _kind = file_dialogs.getOpenFileName(
            self, tr("Open a file…"), "", self._files)
        if path:
            self.text.setPlainText(read_text(path))


def edit_lines(window, group, key: str) -> None:
    """The lines a study is given, in a window of their own."""
    terrain = roads.terrain_of(window.viewport.scene, group)
    kind, d = studies.kind_of(group), studies.data(group)
    typed = getattr(kind, "typed", None) if key == "list" else None
    was = kind.text(terrain, d) if typed else d[key]
    ask = LinesDialog(window, tr(next(f.name for f in kind.fields
                                      if f.key == key)), was,
                      f"{tr('Text')} {BOOKS if key == 'text' else LISTS}")
    if ask.exec() != QDialog.Accepted:
        return
    now = ask.text.toPlainText()
    if now == was:
        return
    values = typed(terrain, d, now) if typed else {key: now}
    if typed and not values["rows"]:
        window.viewport.flash_status(tr("There is no point in that list"),
                                     6000)
        return
    window.run_bim(EditStudyCommand(terrain, group, **values))


def _put_rows(window, terrain, rows) -> bool:
    from core.terrain_platform import _entry, _set_entry
    from tools.study import put
    rows, shift = survey.placed_rows(terrain, rows)
    if not rows:
        window.viewport.flash_status(tr("There is no point in that list"),
                                     6000)
        return False
    if shift and not _entry(terrain).get("survey"):
        _set_entry(terrain, survey=list(shift))
    return put(window.viewport, terrain, "points", rows=rows,
               pts=[r[1:3] for r in rows])


def import_points(window) -> None:
    terrain = terrain_for(window)
    if terrain is None:
        return
    path, _kind = file_dialogs.getOpenFileName(
        window, tr("Import Points from a List…"), "", f"{tr('Text')} {LISTS}")
    if path:
        _put_rows(window, terrain, survey.read_rows(read_text(path)))


def import_book(window) -> None:
    from tools.study import put
    terrain = terrain_for(window)
    if terrain is None:
        return
    path, _kind = file_dialogs.getOpenFileName(
        window, tr("Import a Field Book…"), "",
        f"{tr('Field Book')} {BOOKS}")
    if path:
        put(window.viewport, terrain, "fieldbook", text=read_text(path))


def levels_of_dxf(path) -> list:
    """The levels written as texts in a drawing, as rows of points."""
    import ezdxf
    from ezdxf import units
    drawing = ezdxf.readfile(path)
    try:
        scale = units.conversion_factor(drawing.units or units.M, units.M)
    except (ezdxf.DXFValueError, TypeError, ValueError):
        scale = 1.0
    found = []
    for e in drawing.modelspace().query("TEXT MTEXT INSERT"):
        inside = list(e.attribs) if e.dxftype() == "INSERT" else [e]
        for text in inside:
            words = (text.plain_text() if text.dxftype() == "MTEXT"
                     else text.dxf.text)
            found.append((words, e.dxf.insert, e.dxf.layer))
    values = civil.call("levelsOf", texts=[w for w, _p, _l in found])
    return [[f"P{n + 1}", p.x * scale, p.y * scale, z, layer] for n, (
        z, p, layer) in enumerate((z, p, layer) for z, (_w, p, layer) in zip(
            values, found) if z is not None)]


def import_levels(window) -> None:
    terrain = terrain_for(window)
    if terrain is None:
        return
    path, _kind = file_dialogs.getOpenFileName(
        window, tr("Import Levels from a DXF…"), "", "DXF (*.dxf)")
    if path:
        _put_rows(window, terrain, levels_of_dxf(path))


# ---- Points by calculation ----------------------------------------------------------

#: How a point is found: its words, and what each asks for.
WAYS = (
    ("polar", "From a point, by azimuth and distance", ("a", "az", "d")),
    ("turned", "By the angle turned from another point and the distance",
     ("a", "b", "angle", "d")),
    ("directions", "Where two directions cross", ("a", "az", "b", "az2")),
    ("distances", "By the distances to two points", ("a", "d", "b", "d2")),
    ("direction-distance", "On a direction, at a distance from a point",
     ("a", "az", "b", "d2")),
    ("station", "At a station of a road and beside it", ("sta", "off")),
    ("along", "Along a road, one every so many metres",
     ("sta", "to", "step", "off")),
    ("between", "Between two points, one every so many metres",
     ("a", "b", "spacing")),
)
ASKS = {"a": "First point (its name, or east; north)",
        "b": "Second point (its name, or east; north)",
        "az": "Azimuth (degrees, or N 45°30' E)",
        "az2": "Azimuth from the second", "d": "Distance",
        "d2": "Distance to the second", "angle": "Angle turned (degrees)",
        "sta": "Station", "to": "To the station", "step": "One every",
        "off": "To the right (− to the left)", "spacing": "One every"}


class CogoDialog(QDialog):
    """Points worked out from others, added to the points there are."""

    def __init__(self, window, terrain, points) -> None:
        super().__init__(window)
        self._window, self._terrain, self._points = window, terrain, points
        self.found: list = []
        self.setWindowTitle(tr("Points by Calculation…").rstrip("…"))
        self.setMinimumWidth(460)
        self.way = QComboBox()
        for key, words, _asks in WAYS:
            self.way.addItem(tr(words), key)
        self.name = QLineEdit(self._next())
        self.asks = {key: QLineEdit() for key in ASKS}
        self.said = QLabel()
        self.said.setWordWrap(True)
        self.form = QFormLayout(self)
        self.form.addRow(tr("How"), self.way)
        for key, field in self.asks.items():
            self.form.addRow(tr(ASKS[key]), field)
            field.textChanged.connect(self._try)
        self.form.addRow(tr("Name of the point"), self.name)
        self.form.addRow(self.said)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        self.add = buttons.addButton(tr("Add"), QDialogButtonBox.ApplyRole)
        self.add.clicked.connect(self.put)
        buttons.rejected.connect(self.reject)
        self.form.addRow(buttons)
        self.way.currentIndexChanged.connect(self._shown)
        self._shown()

    @classmethod
    def ask(cls, window) -> None:
        terrain = terrain_for(window)
        if terrain is not None:
            cls(window, terrain, _chosen(window, "points")).exec()

    def _rows(self) -> list:
        return [] if self._points is None else survey.rows_of(
            studies.Ground(self._terrain), studies.data(self._points))

    def _next(self) -> str:
        names = {r[0] for r in self._rows()}
        return next(f"P{k}" for k in range(len(names) + 1, 99999)
                    if f"P{k}" not in names)

    def _shown(self, _k=0) -> None:
        wanted = WAYS[self.way.currentIndex()][2]
        for key, field in self.asks.items():
            self.form.setRowVisible(field, key in wanted)
        self._try()

    def _value(self, key):
        text = self.asks[key].text().strip()
        if key in ("a", "b"):
            for r in self._rows():
                if r[0].casefold() == text.casefold():
                    return r[1:4]
            cells = [typed_number(c) for c in text.replace(";", " ").split()]
            dx, dy = survey.survey_shift(self._terrain)
            return ([cells[0] - dx, cells[1] - dy, *cells[2:3]]
                    if len(cells) > 1 and None not in cells[:3] else None)
        if key in ("az", "az2") and text and not text.replace(
                ",", ".").replace(".", "").lstrip("-").isdigit():
            return civil.call("bearing", text=text)
        return typed_number(text) if text else None

    def _try(self, _text="") -> None:
        way, _words, wanted = WAYS[self.way.currentIndex()]
        values = {key: self._value(key) for key in wanted}
        self.found, why = [], ""
        if None not in values.values():
            if way in ("station", "along"):
                from tools.road import selected_road
                got = selected_road(self._window.viewport)
                there = roads.roads_of(self._terrain)
                road = got[0] if got else there[0] if there else None
                if road is None:
                    why = tr("There is no road yet")
                else:
                    values["road"] = roads.asked("r", roads.data(road))
            if not why:
                got = civil.call("cogo", how=way, **{
                    "a": None, "b": None, **values})
                self.found = got.get("points") or []
                why = "" if self.found else tr(
                    "There is no such point: check the numbers")
        dx, dy = survey.survey_shift(self._terrain)
        self.said.setText(why or "\n".join(
            f"E {x + dx:.3f}   N {y + dy:.3f}"
            for x, y, _z in self.found[:4])
            + ("\n…" if len(self.found) > 4 else ""))
        self.add.setEnabled(bool(self.found))

    def put(self) -> None:
        from tools.study import put
        rows, names = self._rows(), {r[0] for r in self._rows()}
        high = studies.Ground(self._terrain).heights(
            [p[:2] for p in self.found])
        name = self.name.text().strip() or "P"
        for k, ((x, y, z), ground) in enumerate(zip(self.found, high)):
            mine = name if len(self.found) == 1 else f"{name}.{k + 1}"
            while mine in names:
                mine += "'"
            names.add(mine)
            rows.append([mine, x, y, ground if z is None else z, ""])
        values = {"rows": rows, "pts": [r[1:3] for r in rows]}
        if self._points is not None:
            self._window.run_bim(EditStudyCommand(
                self._terrain, self._points, **values))
        elif put(self._window.viewport, self._terrain, "points", **values):
            self._points = self._window.viewport.scene.selection and next(
                iter(self._window.viewport.scene.selection))
        self.name.setText(self._next())


# ---- A terrain by a method --------------------------------------------------------------

class MethodDialog(QDialog):
    def __init__(self, window, count: int, size: float) -> None:
        super().__init__(window)
        self.setWindowTitle(tr("Terrain by a Method…").rstrip("…"))
        self.method = QComboBox()
        for key, words in survey.METHODS:
            self.method.addItem(tr(words), key)
        self.step = QLineEdit(f"{max(round(size / 50, 1), 0.1):g}")
        form = QFormLayout(self)
        form.addRow(QLabel(tr("{n} points", n=count)))
        form.addRow(tr("Method"), self.method)
        form.addRow(tr("Size of the squares (m)"), self.step)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok
                                   | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    @classmethod
    def ask(cls, window) -> None:
        import numpy as np
        terrain = terrain_for(window)
        if terrain is None:
            return
        chosen = next((c for c in window.viewport.scene.selection
                       if studies.is_study(c) and isinstance(
                           studies.kind_of(c), survey.WithPoints)),
                      None) or _chosen(window, "points")
        points = ([r[1:4] for r in studies.kind_of(chosen).rows(
            studies.Ground(terrain), studies.data(chosen))
            if r[3] is not None] if chosen else np.unique(
                roads.bare(terrain).reshape(-1, 3), axis=0).tolist())
        if len(points) < 3:
            window.viewport.flash_status(tr(
                "It needs {n} points at least", n=3), 5000)
            return
        size = float(np.ptp(np.array(points)[:, :2], axis=0).max())
        ask = cls(window, len(points), size)
        if ask.exec() != QDialog.Accepted:
            return
        step = typed_number(ask.step.text()) or size / 50
        command = survey.terrain_through(
            terrain, points, f"{tr('Terrain')} "
            f"({ask.method.currentText()})", {
                "method": ask.method.currentData(),
                "step": max(step, size / 250)})
        if command is None or not window.run_bim(command):
            window.viewport.flash_status(tr(
                "There are too few points for that method"), 6000)


# ---- What the deeds of the lots say ----------------------------------------------------------

def deeds(terrain, block) -> str:
    from core import lots
    dx, dy = survey.survey_shift(terrain)
    return "\n\n\n".join(civil.call(
        "deed", name=f"{block.name} — {tr('Lot')} {lot['name']}",
        pts=[[x + dx, y + dy] for x, y in lot["pts"]])
        for lot in lots.data(block)["lots"])


def write_deeds(window) -> None:
    from core import lots
    from core.terrain_mesh import is_terrain
    scene = window.viewport.scene
    there = [(g, b) for g in scene.groups if is_terrain(g)
             for b in lots.blocks_of(g)]
    chosen = [p for p in there if p[1] in scene.selection] or there
    if not chosen:
        window.viewport.flash_status(tr("There is no lot yet"), 6000)
        return
    path, _kind = file_dialogs.getSaveFileName(
        window, tr("Descriptions of the Lots…"), "", f"{tr('Text')} (*.txt)")
    if path:
        Path(path).write_text("\n\n\n".join(
            deeds(*p) for p in chosen) + "\n", encoding="utf-8-sig")

# SPDX-License-Identifier: GPL-3.0-or-later
"""The window of the sheets of the structure (core/calc_sheets.py): what goes
in them, on which paper; those there are, whether the model changed since, and
the files that go out."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QFileDialog, QGridLayout, QLabel, QWidget

from core import (calc_drawings, calc_plans, calc_sheets, calc_slabs,
                  calc_store, drafting, sheet_views, typical_details)
from core.composition import CUSTOM_PAPER_MAX_MM
from core.i18n import tr
from core.sheet_views import CHECKED
from formats import draft_dxf
from views import draft_paint
from views.calc_dialogs import number_text
from views.design_dialogs import WholeDialog, Working
from views.load_dialogs import AMBER, GREEN, RED
from views.sheet_standard import SheetStandard

KEY = "calc/sheets/"


def _paper_text(paper: str) -> str:
    return paper if paper in calc_sheets.PAPERS else \
        paper.replace("x", " x ") + " mm"


class _Shown(QWidget):
    """Strokes as large as they go, on white."""

    def __init__(self, marks, w: float, h: float) -> None:
        super().__init__()
        self._marks, self._size = marks, (w, h)
        self.setMinimumHeight(150)

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), Qt.white)
        w, h = self._size
        k = min((self.width() - 16) / w, (self.height() - 16) / h, 6.0)
        painter.translate((self.width() - w * k) / 2, (self.height() - h * k)
                          / 2)
        painter.scale(k, k)
        draft_paint.paint(painter, self._marks)


class SheetsDialog(SheetStandard, WholeDialog):
    def __init__(self, window) -> None:
        kept = QSettings()
        self._paper = str(kept.value(KEY + "paper", "A0"))
        try:
            calc_sheets.size_of(self._paper)
        except ValueError:
            self._paper = "A0"
        self._prefix = str(kept.value(KEY + "prefix", "EST"))
        self._three = str(kept.value(KEY + "three", "1")) == "1"
        self._each = str(kept.value(KEY + "each", "0")) == "1"
        self._kinds = set(calc_sheets.FIRST)
        self._again = True
        self._revise = False
        self._told: tuple = ("", "")
        self._working: Working | None = None
        super().__init__(window, tr("Sheets of the Structure"), (1080, 760), (
            (tr("The sheets"), "sheets"), (tr("Standard of the sheets"), "standard"), (tr("How they are drawn"), "looks"),
            (tr("Paper and title block"), "paper"),
            (tr("Lines and layers"), "lines"),
            (tr("Typical details"), "details")))

    # ---- what is chosen -----------------------------------------------------------------------
    def _keep(self, name: str, value) -> None:
        setattr(self, "_" + name, value)
        QSettings().setValue(KEY + name, "1" if value is True else "0"
                             if value is False else value)
        self.later()

    def _tick(self, kind: str, on) -> None:
        (self._kinds.add if on else self._kinds.discard)(kind)
        self.later()

    def _said(self) -> dict:
        return calc_store.section(self._scene, "sheets") or {}

    def _say(self, **change) -> None:
        """What is said of the sheets in the document; nothing, when it is as
        usual."""
        now = {**self._said(), **change}
        signed = {*(now.get("signed") or ()), *(
            v for k in ("engineer", "crea") for v in (
                now.get(k), self._said().get(k)) if v)}
        now["signed"] = sorted(signed)
        self.apply(calc_store.set_sections(self._scene, sheets={
            k: v for k, v in now.items() if v not in (None, {}, [])} or None))

    def _part(self, section: str, key: str, value) -> None:
        """One thing of a part of them; None is as usual."""
        now = {**(self._said().get(section) or {}), key: value}
        self._say(**{section: {k: v for k, v in now.items()
                               if v not in (None, [])}})

    # ---- the sheets there are ---------------------------------------------------------------------
    def sheets(self, box) -> None:
        if not self.there(box):
            return
        busy = self._working is not None
        groups = self.whole.groups
        there = {"general", "forms", "cuts", "foundation", "loads", "details"} | {
            g.kind for g in groups}
        if "slabs" in there:
            there.add("isolines")
        self.hint(box, tr(
            "The drawings come from the model, with the bars it has now. Each "
            "goes on a sheet as one block: move it, or cut it and paste it "
            "on another sheet, and the lists of steel of both follow."))
        kinds = [self.check(k in self._kinds, lambda on, k=k: self._tick(
            k, on), tr(words)) for k, words in calc_sheets.KINDS.items()
            if k in there]
        box.addWidget(self.row(tr("What to draw"), *kinds[:7], None))
        if kinds[7:]:
            box.addWidget(self.row(*kinds[7:], None))
        self._chosen(box)
        box.addWidget(self.row(
            tr("Paper"), self._papers(), tr("Numbers begin with"), self.edit(
                self._prefix, lambda v: self._keep("prefix", v or "EST"),
                tr("Numbers begin with")), None))
        mine = calc_sheets.ours(self._scene)
        old = calc_sheets.made_here(self._scene)
        fits = calc_sheets.has_room(self._paper, self._said())
        make = self.button(tr("Make the sheets"), self._make, "", bool(
            self._kinds & there) and fits and not busy)
        make.setObjectName("main")
        box.addWidget(self.row(make, self.check(
            self._again, lambda on: setattr(self, "_again", bool(on)), tr(
                "in place of the {n} there are", n=len(old)))
            if old else None, None))
        if not fits:
            self.told(box, tr("The margins and the title block leave no room "
                              "for a drawing on this paper."), RED)
        bare = calc_sheets.undrawn(self.whole, self._kinds)
        if bare:
            self.told(box, tr("{n} pieces go on no sheet: {names}", n=len(
                bare), names="; ".join(f"{name} ({why})" for _k, name, why
                                       in bare[:6])
                + ("…" if len(bare) > 6 else "")), AMBER)
        self.told(box, *self._told)
        if not mine:
            box.addStretch(1)
            return
        lost = calc_sheets.left_out(self._scene, self.whole)
        if lost:
            self.told(box, tr("{n} pieces with bars are on no sheet: "
                              "{names}", n=len(lost), names=", ".join(
                                  lost[:8]) + ("…" if len(lost) > 8 else "")),
                      AMBER)
        out = calc_sheets.over_the_paper(mine)
        if out:
            self.told(box, tr("{n} drawings go out of their sheet or lie on "
                              "another: a larger paper, or move them. "
                              "{names}", n=len(out), names="; ".join(out[:4])
                              + ("…" if len(out) > 4 else "")), RED)
        late = calc_sheets.stale(self._scene, self.whole)
        by = {id(c): 0 for c in mine}
        for c, _d in late:
            by[id(c)] += 1
        table = self.grid(box, [tr("Sheet"), tr("Paper"), tr("Drawings"),
                                tr("Steel (kg)"), tr("With the model")],
                          (0,))
        for c in mine:
            own = [d for d in c.drawings if d.role == "drawing"]
            bad = any(d.stamp for d in own)
            state = QLabel(tr("{n} changed since", n=by[id(c)])
                           if by[id(c)] else tr("does not pass") if bad
                           else tr("up to date"))
            state.setStyleSheet("color: " + (AMBER if by[id(c)] else RED
                                             if bad else GREEN))
            self.line(table, c.name, _paper_text(calc_sheets.paper_of(c)),
                      str(len(own)), number_text(calc_sheets.weight(own), 0),
                      state)
        box.addWidget(self.row(
            self.button(tr("Bring {n} drawings up to date", n=len(late)
                           + len(lost)), self._renew, "", bool(
                               late or lost) and not busy),
            self.check(self._revise, lambda on: setattr(
                self, "_revise", bool(on)), tr("as their next revision")),
            self.button(tr("Open the sheets"), self._open), None,
            self.check(self._each, lambda on: self._keep("each", bool(on)),
                       tr("A file for each sheet")),
            self.button(tr("Save as PDF…"), lambda: self._save("pdf")),
            self.button(tr("Save as DXF…"), lambda: self._save("dxf")),
            self.button(tr("Save as DWG…"), lambda: self._save("dwg"))))

    def _papers(self):
        own = [] if self._paper in calc_sheets.PAPERS else [self._paper]
        return self.choice(self._paper, [
            (p, _paper_text(p)) for p in (*calc_sheets.PAPERS, *own)],
            lambda v: self._keep("paper", v), tr("Paper"))

    def _chosen(self, box) -> None:
        """Of which storeys and which pieces."""
        only = self._said().get("only") or {}
        keys = only.get("storeys") or []

        def tick(key, on) -> None:
            every = list(self.whole.storeys)
            now = [k for k in every if (k in (keys or every) and k != key)
                   or (k == key and on)]
            self._part("only", "storeys", None if len(now) == len(every)
                       or not now else now)
        floors = [self.check(not keys or k in keys, lambda on, k=k: tick(
            k, on), name) for k, name in self.whole.storeys.items()]
        for k in range(0, len(floors), 8):
            box.addWidget(self.row(tr("Storeys") if not k else "",
                                   *floors[k:k + 8], None))
        known = {g.name.casefold(): g.name for g in self.whole.groups}

        def pieces(text) -> None:
            asked = [n.strip() for n in text.replace(";", ",").split(",")
                     if n.strip()]
            wrong = [n for n in asked if n.casefold() not in known]
            self._told = (tr("There is no piece called {names}.", names=", "
                             .join(wrong)), RED) if wrong else ("", "")
            self._part("only", "pieces", list(dict.fromkeys(
                known[n.casefold()] for n in asked
                if n.casefold() in known)) or None)
            self.later()
        edit = self.edit(", ".join(only.get("pieces") or []), pieces,
                         tr("Only these pieces"))
        edit.setPlaceholderText(tr("all of them"))
        edit.setMinimumWidth(420)
        box.addWidget(self.row(tr("Only these pieces"), edit, tr(
            "by their names, with commas between them"), None))
        if only:
            self.hint(box, tr("Foundations, the cuts and the plan of the "
                              "foundation are of no storey: they are drawn "
                              "whole while they are ticked."))

    # ---- how they are drawn ---------------------------------------------------------------------------
    def looks(self, box) -> None:
        if not self.there(box):
            return
        said, usual = self._said(), calc_drawings.USUAL

        def tick(key, text, tip=""):
            check = self.check(said.get(key, usual[key]), lambda on: self._say(
                **{key: None if bool(on) == usual[key] else bool(on)}), text)
            check.setToolTip(tip)
            return check
        self.hint(box, tr(
            "The scale of each kind of drawing; one that does not fit on the "
            "paper takes the next smaller that does. Drawings already on the "
            "sheets follow when they are brought up to date."))
        scales = said.get("scales") or {}
        rows = [(k, tr(w)) for k, w in calc_sheets.KINDS.items()
                if k != "details"]
        rows.insert([k for k, _w in rows].index("beams") + 1, (
            "section", tr("Sections of the beams")))
        cells = []
        for key, words in rows:
            cells += [QLabel(words), self.choice(scales.get(key, 0), [
                (0, tr("the one that fits")), *((n, f"1:{n}") for n in
                                                calc_drawings.SCALES)],
                lambda n, key=key: self._part("scales", key, n or None),
                tr("Scale of {what}", what=words))]
        grid = QGridLayout()
        for k, w in enumerate(cells):
            grid.addWidget(w, k // 6, k % 6)
        grid.setColumnStretch(6, 1)
        box.addLayout(grid)
        box.addWidget(self.row(tr("Formwork plans"), tick("below", tr(
            "seen from below")), tick("coordinates", tr(
                "with the coordinates of the columns")), tick("mask", tr(
                    "over the drawing of the storey")), None))
        box.addWidget(self.row(tr("Bars"), tick("pulled", tr(
            "drawn out of their piece"), tr(
                "Without it, in a table with their shape")), tick(
                    "bends", tr("with the length of each bend")), self.check(
                        self._three, lambda on: self._keep("three", bool(
                            on)), tr("Joints in 3D")), None))
        off = said.get("no_lists") or []
        box.addWidget(self.row(tr("Tables on the sheets")))
        ticks = [self.check(k not in off, lambda on, k=k: self._say(no_lists=[
            o for o in calc_sheets.LISTED if (o in off and o != k)
            or (o == k and not on)]), tr(words))
            for k, words in calc_sheets.LISTED.items()]
        for k in range(0, len(ticks), 5):
            box.addWidget(self.row(*ticks[k:k + 5], None))
        maps = calc_sheets.maps_of(self.whole)
        ticks = [self.check(k in maps, lambda on, k=k: self._say(maps=[
            m for m in calc_plans.MAPS if (m in maps and m != k)
            or (m == k and on)]), tr(calc_slabs.MAPS[k][0]))
            for k in calc_plans.MAPS]
        for k in range(0, len(ticks), 4):
            box.addWidget(self.row(tr("Lines of equal value") if not k
                                   else "", *ticks[k:k + 4], None))
        box.addStretch(1)

    # ---- the paper -------------------------------------------------------------------------------------
    def paper(self, box) -> None:
        said = self._said()
        w, h = calc_sheets.size_of(self._paper)

        def size(w, h) -> None:
            name = next((p for p in calc_sheets.PAPERS
                         if calc_sheets.size_of(p) == (w, h)), None)
            self._keep("paper", name or f"{w:g}x{h:g}")

        def side(k, v) -> None:
            now = list(said.get("margins") or list(calc_sheets.MARGINS))
            now[k] = v
            self._say(margins=None if now == list(calc_sheets.MARGINS)
                      else now)
        most = CUSTOM_PAPER_MAX_MM
        box.addWidget(self.row(
            tr("Paper"), self._papers(), tr("Width"), self.number(
                w, lambda v: size(v, h), calc_sheets.LEAST_PAPER[0], most,
                " mm", 0, tr("Width of the paper")), tr("Height"),
            self.number(h, lambda v: size(w, v), calc_sheets.LEAST_PAPER[1],
                        most, " mm", 0, tr("Height of the paper")), None))
        margins = said.get("margins") or list(calc_sheets.MARGINS)
        cells = []
        for k, words in enumerate(("Left", "Top", "Right", "Bottom")):
            cells += [tr(words), self.number(margins[k], lambda v, k=k: side(
                k, v), 0.0, 100.0, " mm", 1, tr("Margin: {side}", side=tr(
                    words)))]
        box.addWidget(self.row(tr("Margins"), *cells, None))
        box.addWidget(self.row(
            tr("Responsible engineer"), self.edit(
                said.get("engineer", ""), lambda v: self._say(
                    engineer=v or None), tr("Responsible engineer")), "CREA",
            self.edit(said.get("crea", ""), lambda v: self._say(
                crea=v or None), "CREA"), None))
        block = said.get("block")
        box.addWidget(self.row(
            tr("Sheet title block"), tr("of the program") if not block
            else block["name"], self.button(tr("From a DXF or DWG…"),
                                            self._ask_block), *([
                tr("Width"), self.number(block["w"], self._block_wide, 40.0,
                                         1500.0, " mm", 0, tr(
                                             "Width of the title block")),
                self.button(tr("That of the program"), lambda: self._say(
                    block=None))] if block else ()), None))
        there = calc_sheets.made_here(self._scene)
        if there:
            box.addWidget(self.row(self.button(
                tr("Put them on the {n} sheets there are", n=len(there)),
                lambda: self._dress(there), tr(
                    "The title block, the margins and the engineer; the "
                    "drawings go along with the corner of the margin")), tr(
                        "New sheets have them by themselves."), None))
        self.hint(box, tr(
            "Draw the title block alone in the CAD, and write where each "
            "thing goes: {fields}. An attribute with one of those names does "
            "too.", fields=" ".join("{" + f + "}" for f in (
                "PROJETO", "NUMERO", "DESENHO", "ESCALA", "ENGENHEIRO",
                "CREA", "REVISAO", "DATA"))))
        self.told(box, *self._told)
        if block:
            box.addWidget(_Shown(calc_sheets.title_block(
                [["", v] for v in ("", tr("PROJECT"), f"{self._prefix}-01",
                                   tr("DRAWING"), "1:50", said.get(
                                       "engineer", ""), said.get("crea", ""),
                                   "00", "")], block["w"], block["h"], block),
                block["w"], block["h"]), 1)
        else:
            box.addStretch(1)

    def _dress(self, sheets) -> None:
        if self.apply(calc_sheets.DressCommand(sheets, self._said())):
            self._told = tr("{n} sheets changed.", n=len(sheets)), GREEN
            self._shown()
        self.later()

    def _read(self, title: str) -> tuple | None:
        """A file of a CAD as strokes: ``(name, strokes, w, h, mm of a
        unit)``."""
        path, _filter = QFileDialog.getOpenFileName(
            self, title, "", "DXF, DWG (*.dxf *.dwg)")
        return self.drawn(path) if path else None

    def drawn(self, path) -> tuple | None:
        from formats import draft_in
        from formats.dwg_bridge import DwgBridgeError
        try:
            return (Path(path).stem, *draft_in.strokes_of(path))
        except draft_in.Unread as why:
            self._told = {"empty": tr("There is nothing drawn in this file."),
                          "big": tr("This is more than a title block or a "
                                    "detail: keep only that in the file.")
                          }.get(why.kind, str(why)), RED
        except (OSError, DwgBridgeError) as why:
            self._told = str(why), RED
        self.later()
        return None

    def _ask_block(self) -> None:
        got = self._read(tr("Title block"))
        if got is not None:
            self.take_block(*got)

    def take_block(self, name, marks, w, h, unit) -> None:
        wide = w * (unit or 1.0)
        # Drawn in another unit than the file says: as the usual one is.
        k = (wide if 60 <= wide <= 1200 else 180.0) / w
        block = {"name": name, "w": round(w * k, 2), "h": round(h * k, 2),
                 "marks": drafting.scaled(marks, k)}
        self._told = ("", "")
        if not calc_sheets.has_room(self._paper, {**self._said(),
                                                  "block": block}):
            self._told = tr("It is as large as the sheet: {w} x {h} mm. Keep "
                            "the title block alone in the file.", w=number_text(
                                block["w"], 0), h=number_text(block["h"], 0)
                            ), RED
            self.later()
            return
        self._say(block=block)
        self.later()

    def _block_wide(self, wide: float) -> None:
        block = self._said()["block"]
        k = wide / block["w"]
        self._say(block={**block, "w": wide, "h": round(block["h"] * k, 2),
                         "marks": drafting.scaled(block["marks"], k)})

    # ---- lines and layers ----------------------------------------------------------------------------------
    def lines(self, box) -> None:
        said = self._said()
        self.hint(box, tr(
            "How thick each kind of line is, of what the program draws, and "
            "its layer in a DXF or a DWG, with its colour there."))
        names = {"outline": "Outlines", "bars": "Bars", "stirrups":
                 "Stirrups", "dimensions": "Dimensions", "thin": "Thin lines",
                 "words": "Words", "others": "Other strokes", "fills": "Fills",
                 "concrete": "Concrete in section"}
        pens, layers = said.get("pens") or {}, said.get("layers") or {}
        table = self.grid(box, [tr("Line"), tr("Thickness"), tr("Layer"), tr(
            "Colour (1 to 255)")], (2,))

        def layer(role, name=None, index=None) -> None:
            now = list(layers.get(role) or draft_dxf.LAYERS[role])
            if name is not None:
                if not draft_dxf.good_name(name):
                    self._told = tr("A CAD does not take «{name}» as the "
                                    "name of a layer.", name=name), RED
                    self.later()
                    return
                now[0] = name
            if index is not None:
                now[1] = int(index)
            self._told = ("", "")
            self._part("layers", role, None if tuple(now)
                       == draft_dxf.LAYERS[role] else now)
        for role, words in names.items():
            own = layers.get(role) or draft_dxf.LAYERS[role]
            self.line(table, tr(words), self.number(
                pens.get(role, 1.0) * 100, lambda v, role=role: self._part(
                    "pens", role, None if v == 100 else v / 100), 20, 400,
                " %", 0, tr("Thickness: {what}", what=tr(words)))
                if role in calc_sheets.ROLES else "—", self.edit(
                    own[0], lambda v, role=role: layer(role, name=v), tr(
                        "Layer: {what}", what=tr(words))), self.number(
                    own[1], lambda v, role=role: layer(role, index=v), 1, 255,
                    "", 0, tr("Colour: {what}", what=tr(words))))
        self.told(box, *self._told)

    # ---- the typical details -----------------------------------------------------------------------------------
    def details(self, box) -> None:
        if not self.there(box):
            return
        said = self._said().get("details") or {}
        off, own = said.get("off") or [], said.get("own") or []
        self.hint(box, tr(
            "They go on a sheet of their own when «{kind}» is ticked. Those "
            "of the program are read from the criteria of the project; yours "
            "come from a DXF or a DWG.", kind=tr("Typical details")))
        ticks = [self.check(k not in off, lambda on, k=k: self._part(
            "details", "off", [o for o in typical_details.DETAILS
                               if (o in off and o != k)
                               or (o == k and not on)]), tr(words))
            for k, words in typical_details.DETAILS.items()]
        box.addWidget(self.row(*ticks, None))
        box.addWidget(self.row(self.button(
            tr("A detail from a DXF or DWG…"), self._ask_detail), None))
        self.told(box, *self._told)

        def change(k, **more) -> None:
            self._part("details", "own", [
                {**d, **more} if i == k else d for i, d in enumerate(own)])

        def wide(k, w) -> None:
            r = w / own[k]["w"]
            change(k, w=w, h=round(own[k]["h"] * r, 2), marks=drafting.scaled(
                own[k]["marks"], r))

        def scale(k, n) -> None:
            real = own[k].get("real")
            r = real / n / own[k]["w"] if real and n else 1.0
            change(k, scale=f"1:{n:g}" if n else "", w=round(
                own[k]["w"] * r, 2), h=round(own[k]["h"] * r, 2),
                marks=drafting.scaled(own[k]["marks"], r))

        def rename(k, name) -> None:
            if name and name not in [d["name"] for d in own]:
                change(k, name=name)
            self.later()
        if own:
            table = self.grid(box, [tr("Detail"), tr("Width"), tr(
                "Scale 1:"), ""], (0,))
            table.setMaximumHeight(46 + 38 * min(len(own), 4))
            for k, d in enumerate(own):
                self.line(table, self.edit(
                    d["name"], lambda v, k=k: rename(k, v), tr("Detail")),
                    self.number(d["w"], lambda v, k=k: wide(k, v), 20, 1000,
                                " mm", 0, tr("Width of {name}",
                                             name=d["name"])), self.number(
                        float(d.get("scale", "")[2:] or 0), lambda v, k=k:
                        scale(k, v), 0, 1000, "", 0, tr("Scale of {what}",
                                                        what=d["name"]),
                        tr("no scale")), self.button(tr("Take away"), lambda k=k:
                                                 self._part("details", "own", [
                                                     o for i, o in enumerate(
                                                         own) if i != k])))
        all_ = typical_details.drawings(self.whole, own, [
            k for k in typical_details.DETAILS if k not in off])
        if all_:
            d, x, y, high = drafting.Draft(), 0.0, 0.0, 0.0
            for one in all_:
                wide = max(one.w, drafting.text_width(one.title, 3.2, True))
                if x and x + wide > 700:
                    x, y, high = 0.0, y + high + 14, 0.0
                d.text(x, y - 3, one.title, 3.2, drafting.INK, bold=True)
                d.add(one.marks, x, y)
                x, high = x + wide + 12, max(high, one.h)
            marks, w, h = d.trimmed()
            box.addWidget(_Shown(marks, w, h), 1)
        else:
            box.addStretch(1)

    def _ask_detail(self) -> None:
        got = self._read(tr("Typical details"))
        if got is not None:
            self.take_detail(*got)

    def take_detail(self, name, marks, w, h, unit) -> None:
        own = (self._said().get("details") or {}).get("own") or []
        room = calc_sheets.room_of(self._paper, self._said())
        real = w * unit if unit else None
        # The largest of the usual scales that fits in a third of the sheet.
        n = next((n for n in (1, 2, 5, *calc_drawings.SCALES) if real / n
                  <= room[0] / 3 and h * unit / n <= room[1] / 2), None) \
            if real else None
        k = unit / n if n else min(room[0] / 3 / w, room[1] / 2 / h)
        names = [d["name"] for d in own]
        name = next(t for t in (name, *(f"{name} {i}" for i in range(
            2, 999))) if t not in names)
        self._told = ("", "")
        self._part("details", "own", [*own, {
            "id": f"d{1 + max((int(d['id'][1:]) for d in own), default=0)}",
            "name": name, "w": round(w * k, 2), "h": round(h * k, 2),
            "marks": drafting.scaled(marks, k), "scale": f"1:{n}" if n
            else "", **({"real": round(real, 2)} if real else {})}])
        self.later()

    def told(self, box, text: str, ink: str = "") -> None:
        if text:
            label = QLabel(f"<b>{text}</b>")
            label.setWordWrap(True)
            label.setStyleSheet(f"color: {ink}" if ink else "")
            box.addWidget(label)

    # ---- done ---------------------------------------------------------------------------------------
    def _work(self, work, then) -> None:
        self._told = tr("Drawing…"), ""
        self._working = Working(work)

        def ended(got) -> None:
            done, self._working = self._working, None
            if done.wrong:
                self._told = done.wrong, RED
            else:
                then(got)
            self.later()
        self._working.tell(self, ended)
        self.later()

    def _make(self) -> None:
        whole, s = self.whole, self.structure
        kinds, paper, three = set(self._kinds), self._paper, self._three
        said = self._said()
        old = calc_sheets.made_here(self._scene)
        gone = old if self._again else []
        kept = [c for c in self._scene.compositions
                if not any(c is g for g in gone)]
        taken = calc_sheets.taken(kept, self._prefix)

        def work() -> list:
            for g in whole.groups:        # what does not pass is stamped
                whole.look(g)
            return calc_sheets.laid(
                calc_sheets.drawings(whole, s, kinds, paper, three), paper,
                whole, self._prefix, 1, (said.get("engineer", ""),
                                         said.get("crea", "")),
                calc_sheets.notes_of(whole.criteria), taken=taken)

        def then(new) -> None:
            for c in new:
                c.seen = sheet_views.mark(self._scene) + CHECKED
            if not new:
                self._told = tr("There is nothing with bars to draw yet: "
                                "design the structure first."), AMBER
                return
            if self.apply(calc_sheets.SheetsCommand(new, gone)):
                self._told = tr("{n} sheets made.", n=len(new)), GREEN
                self._shown()
        self._work(work, then)

    def _renew(self) -> None:
        scene, whole, s = self._scene, self.whole, self.structure
        three, revised = self._three, self._revise

        def then(got) -> None:
            if self.apply(calc_sheets.SheetsCommand(**got, revised=revised)):
                self._told = tr("{n} drawings brought up to date.", n=len(
                    got["changes"]) + len(got["more"]) + sum(
                        d.role == "drawing" for c in got["new"]
                        for d in c.drawings)), GREEN
                self._shown()

        def work() -> dict:
            for g in whole.groups:
                whole.look(g)
            return calc_sheets.renewed(scene, whole, s, three)
        self._work(work, then)

    def _shown(self) -> None:
        """The strip of the sheets and the composer, as the document is."""
        self._window._refresh_sheet_tabs()
        composer = getattr(self._window, "_composer", None)
        if composer is not None:
            composer.document_changed()

    def _open(self) -> None:
        self._window._ensure_composer().document_changed()
        self._window.open_sheet(calc_sheets.ours(self._scene)[0])
        self._window.raise_()

    def _save(self, kind: str) -> None:
        if self._each:
            folder = QFileDialog.getExistingDirectory(
                self, tr("Sheets of the Structure"))
            if folder:
                self.write_each(Path(folder), kind)
            return
        path, _filter = QFileDialog.getSaveFileName(
            self, tr("Sheets of the Structure"), f"{self._prefix}.{kind}",
            f"{kind.upper()} (*.{kind})")
        if path:
            self.write(Path(path).with_suffix("." + kind))

    def write_each(self, folder: Path, kind: str) -> None:
        """Each sheet in a file of its own, by its name."""
        mine, taken = calc_sheets.ours(self._scene), set()
        for c in mine:
            name = "".join("-" if ch in '<>:"/\\|?*' or ord(ch) < 32 else ch
                           for ch in c.name).strip(" .") or "EST"
            name = next(n for n in (name, *(f"{name} ({i})" for i in range(
                2, 9999))) if n.casefold() not in taken)
            taken.add(name.casefold())
            if not self._written(folder / f"{name}.{kind}", [c]):
                return
        self._done(mine, folder.name, kind)

    def write(self, path: Path) -> None:
        """The sheets of the structure in a file, by its name."""
        mine = calc_sheets.ours(self._scene)
        if self._written(path, mine):
            self._done(mine, path.name, path.suffix[1:])

    def _written(self, path: Path, sheets) -> bool:
        try:
            if path.suffix == ".pdf":
                self._window._ensure_composer().export_all_pdf(
                    str(path), sheets)
            else:
                draft_dxf.save(sheets, path, self._said().get("layers"),
                               self._scene.bim)
            return True
        except FileNotFoundError:
            self._told = tr("DWG needs LibreDWG's dxf2dwg, which is not "
                            "installed with this copy: save as DXF."), AMBER
        except (OSError, RuntimeError) as why:
            self._told = str(why), RED
        self.later()
        return False

    def _done(self, mine, name: str, kind: str) -> None:
        words, ink = tr("{n} sheets in {name}", n=len(mine),
                        name=name), GREEN
        late = calc_sheets.stale(self._scene, self.whole)
        if late:
            words += ". " + tr("{n} drawings are not up to date with the "
                               "model.", n=len(late))
            ink = AMBER
        left = calc_sheets.not_in_files(mine) if kind != "pdf" else []
        if left:
            words += ". " + tr("Not in it, only in the PDF: {names}.",
                               names=", ".join(left))
            ink = AMBER
        self._told = words, ink
        self.later()

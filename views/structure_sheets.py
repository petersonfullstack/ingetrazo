# SPDX-License-Identifier: GPL-3.0-or-later
"""The window of the sheets of the structure (core/calc_sheets.py): what goes
in them, on which paper; those there are, whether the model changed since, and
the files that go out."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QFileDialog, QLabel

from core import calc_sheets, calc_store
from core.i18n import tr
from views.calc_dialogs import number_text
from views.design_dialogs import WholeDialog, Working
from views.load_dialogs import AMBER, GREEN, RED

KEY = "calc/sheets/"


class SheetsDialog(WholeDialog):
    def __init__(self, window) -> None:
        kept = QSettings()
        self._paper = str(kept.value(KEY + "paper", "A1"))
        self._prefix = str(kept.value(KEY + "prefix", "EST"))
        self._three = str(kept.value(KEY + "three", "1")) == "1"
        self._kinds = set(calc_sheets.KINDS)
        self._again = True
        self._revise = False
        self._told: tuple = ("", "")
        self._working: Working | None = None
        super().__init__(window, tr("Sheets of the Structure"), (1080, 760))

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
        self.apply(calc_store.set_sections(self._scene, sheets={
            **self._said(), **change}))

    # ---- shown ------------------------------------------------------------------------------------
    def fill(self, box) -> None:
        if not self.there(box):
            return
        busy = self._working is not None
        there = {"forms", "cuts", "foundation"} | {g.kind for g in self.whole.groups}
        self.hint(box, tr(
            "The drawings come from the model, with the bars it has now. Each "
            "goes on a sheet as one block: move it, or cut it and paste it "
            "on another sheet, and the lists of steel of both follow."))
        box.addWidget(self.row(tr("What to draw"), *(self.check(
            k in self._kinds, lambda on, k=k: self._tick(k, on), tr(words))
            for k, words in calc_sheets.KINDS.items() if k in there), None))
        box.addWidget(self.row(
            tr("Paper"), self.choice(self._paper, [
                (p, p) for p in calc_sheets.PAPERS], lambda v: self._keep(
                    "paper", v), tr("Paper")),
            tr("Numbers begin with"), self.edit(
                self._prefix, lambda v: self._keep("prefix", v or "EST"),
                tr("Numbers begin with")),
            tr("Responsible engineer"), self.edit(
                self._said().get("engineer", ""), lambda v: self._say(
                    engineer=v), tr("Responsible engineer")), "CREA",
            self.edit(self._said().get("crea", ""), lambda v: self._say(
                crea=v), "CREA"), self.check(self._three, lambda on:
                                             self._keep("three", bool(on)),
                                             tr("Joints in 3D")), None))
        mine = calc_sheets.ours(self._scene)
        old = calc_sheets.made_here(self._scene)
        make = self.button(tr("Make the sheets"), self._make, "", bool(
            self._kinds & there) and not busy)
        make.setObjectName("main")
        box.addWidget(self.row(make, self.check(
            self._again, lambda on: setattr(self, "_again", bool(on)), tr(
                "in place of the {n} there are", n=len(old)))
            if old else None, None))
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
            self.line(table, c.name, c.paper, str(len(own)), number_text(
                calc_sheets.weight(own), 0), state)
        box.addWidget(self.row(
            self.button(tr("Bring {n} drawings up to date", n=len(late)
                           + len(lost)), self._renew, "", bool(
                               late or lost) and not busy),
            self.check(self._revise, lambda on: setattr(
                self, "_revise", bool(on)), tr("as their next revision")),
            self.button(tr("Open the sheets"), self._open), None,
            self.button(tr("Save as PDF…"), lambda: self._save("pdf")),
            self.button(tr("Save as DXF…"), lambda: self._save("dxf")),
            self.button(tr("Save as DWG…"), lambda: self._save("dwg"))))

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
        first = 1 + len(old) - len(gone)

        def work() -> list:
            for g in whole.groups:        # what does not pass is stamped
                whole.look(g)
            return calc_sheets.laid(
                calc_sheets.drawings(whole, s, kinds, paper, three), paper,
                whole, self._prefix, first, (said.get("engineer", ""),
                                             said.get("crea", "")),
                calc_sheets.notes_of(whole.criteria))

        def then(new) -> None:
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
                        len(c.drawings) - 1 for c in got["new"])), GREEN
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
        from views.composer import bring_to_front
        composer = self._window._ensure_composer()
        composer.document_changed()
        composer.show_sheet(self._scene.compositions.index(
            calc_sheets.ours(self._scene)[0]))
        bring_to_front(composer)

    def _save(self, kind: str) -> None:
        path, _filter = QFileDialog.getSaveFileName(
            self, tr("Sheets of the Structure"), f"{self._prefix}.{kind}",
            f"{kind.upper()} (*.{kind})")
        if path:
            self.write(Path(path).with_suffix("." + kind))

    def write(self, path: Path) -> None:
        """The sheets of the structure in a file, by its name."""
        mine = calc_sheets.ours(self._scene)
        try:
            if path.suffix == ".pdf":
                self._window._ensure_composer().export_all_pdf(
                    str(path), mine)
            else:
                from formats import draft_dxf
                draft_dxf.save(mine, path)
        except FileNotFoundError:
            self._told = tr("DWG needs LibreDWG's dxf2dwg, which is not "
                            "installed with this copy: save as DXF."), AMBER
        except (OSError, RuntimeError) as why:
            self._told = str(why), RED
        else:
            words, ink = tr("{n} sheets in {name}", n=len(mine),
                            name=path.name), GREEN
            late = calc_sheets.stale(self._scene, self.whole)
            if late:
                words += ". " + tr("{n} drawings are not up to date with the "
                                   "model.", n=len(late))
                ink = AMBER
            left = calc_sheets.not_in_files(mine) \
                if path.suffix != ".pdf" else []
            if left:
                words += ". " + tr("Not in it, only in the PDF: {names}.",
                                   names=", ".join(left))
                ink = AMBER
            self._told = words, ink
        self.later()

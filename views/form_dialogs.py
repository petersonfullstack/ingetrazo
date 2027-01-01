# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of slabs, beams and foundations: their kinds with their sizes,
and the lists of what they are made of."""
from __future__ import annotations

from PySide6.QtWidgets import QFileDialog, QLabel, QTabWidget

from core import form_code
from core.form_code import FOOTINGS, SLABS
from core.history import CommandRejected
from core.i18n import tr
from core.units import localized
from views.calc_dialogs import COLORS
from views.engine_dialog import EngineDialog
from views.steel_dialogs import tables_page, write_tables


class SortsDialog(EngineDialog):
    """A kind chosen, its sizes, and what the codes say of them."""

    #: The kinds, what each size is called and the first of them.
    sorts: dict
    words: dict
    first = ""

    def __init__(self, window, title: str) -> None:
        self._sort = self.first
        #: What was changed by hand of each kind.
        self._own: dict[str, dict] = {}
        self._told = ""
        super().__init__(window, title, (820, 640))

    @property
    def sizes(self) -> dict:
        return {**self.sorts[self._sort].sizes,
                **self._own.get(self._sort, {})}

    def _take(self, sort: str) -> None:
        self._sort, self._told = sort, ""
        self.later()

    def _set(self, key: str, value) -> None:
        self._own.setdefault(self._sort, {})[key] = value
        self.later()

    def fill(self, box) -> None:
        what = self.sorts[self._sort]
        if self._told:
            box.addWidget(QLabel(self._told))
        box.addWidget(self.row(tr("Kind"), self.choice(
            self._sort, [(k, tr(v.name)) for k, v in self.sorts.items()],
            self._take, tr("Kind")), *self.extra(), None))
        self.hint(box, tr(what.about))
        table = self.grid(box, [tr("Size"), "", tr("Size"), ""], (0, 2))
        cells = []
        for key in what.fields:
            name = tr(self.word_of(key))
            # A sheet is told in millimetres.
            by, unit, places = (1000, " mm", 2) if key == "sheet" else (
                100, " cm", 1)
            cells.append((name, self.number(
                (self.sizes.get(key) or 0.0) * by,
                lambda v, k=key, by=by: self._set(k, round(v / by, 6)), 0.0,
                5000.0, unit, places, name, none="—")))
        for a in range(0, len(cells), 2):
            pair = cells[a:a + 2] + [("", QLabel(""))]
            self.line(table, *pair[0], *pair[1])
        self._checked(box, *self.checked())
        self.last(box)

    def word_of(self, key: str) -> str:
        return self.words[key]

    def extra(self) -> list:
        """What else is chosen beside the kind."""
        return []

    def checked(self) -> tuple:
        """``(checks, notes)`` of the sizes there are."""
        raise NotImplementedError

    def last(self, box) -> None:
        """What is done with them."""

    def _checked(self, box, checks, notes) -> None:
        for c in checks:
            if c.result == "pass":
                continue
            text = f"{c.title()}: {c.shown(c.value)} ({c.limit_text()}, " \
                   f"{c.clause})"
            label = QLabel(text + (f" – {c.note}" if c.note else ""))
            label.setWordWrap(True)
            if c.result == "fail":
                label.setStyleSheet(f"color: {COLORS['fail']}")
            box.addWidget(label)
        if checks and all(c.result == "pass" for c in checks):
            label = QLabel(tr("Its sizes are within the code."))
            label.setStyleSheet(f"color: {COLORS['pass']}")
            box.addWidget(label)
        for note in notes:
            self.hint(box, note)

    def made(self, command, text) -> None:
        """``text``: what to say of it, or how to say its answer."""
        done = self.do(command)
        if done is not None:
            self._told = text(done) if callable(text) else text


class SlabsDialog(SortsDialog):
    """The kind of the next slabs, or of the selected ones."""

    sorts, words, first = SLABS, form_code.WORDS, "clay"

    def __init__(self, window) -> None:
        super().__init__(window, tr("Kinds of Slab"))

    def read(self) -> None:
        self.floors = self.selected("floor")

    def extra(self) -> list:
        twin = [self.check(
            bool(self.sizes.get("twin")),
            lambda on: self._set("twin", bool(on)), tr("Twin joists"))] if "foot_width" in (
                SLABS[self._sort].fields) else []
        if SLABS[self._sort].engine == "joists":
            twin += [tr("Between them"), self.choice(
                self.sizes["sort"], [(k, tr(v)) for k, v in
                                     form_code.FILLERS.items()],
                self._between, tr("Between them"))]
        if SLABS[self._sort].engine not in ("joists", "panels") or (
                self._sort == "box") or "foot_width" not in SLABS[
                    self._sort].fields and self._sort != "panels" or (
                        self.sizes.get("web_height")):
            return twin
        return [*twin, tr("Lattice girder"), self.edit(
            self.sizes.get("lattice") or "",
            lambda v: self._set("lattice", v), tr("Lattice girder"))]

    def _between(self, sort: str) -> None:
        """Blocks come in lengths; foam and moulds as they are cut."""
        was = self.sorts[self._sort].sizes
        self._set("block", (was["block"] or .20) if sort in (
            "clay", "concrete") else 0.0)
        self._set("sort", sort)

    def checked(self) -> tuple:
        return (form_code.slab_checks(self._sort, self.sizes),
                form_code.slab_notes(self._sort, self.sizes))

    def last(self, box) -> None:
        name = form_code.slab_name(self._sort, self.sizes)
        box.addWidget(QLabel(name))
        buttons = [None]
        if self.floors:
            n = len(self.floors)
            buttons += [
                self.button(tr("Turn a Quarter"), lambda: self.do(
                    "slab_span_set", floors=self.floors, turn=True)),
                self.button(tr("Use in the selected ({n})", n=n),
                            lambda: self.made(form_code.use_slab(
                                self._sort, self.sizes, self.floors), tr(
                                    "Changed: {n}", n=n)))]
        buttons.append(self.button(
            tr("Use in the next slabs"), lambda: self.made(
                form_code.use_slab(self._sort, self.sizes),
                tr("The next slabs drawn: {name}", name=name))))
        box.addWidget(self.row(*buttons))


class FoundationsDialog(SortsDialog):
    """The kind of the next footings, or one for the selected columns."""

    sorts, words, first = FOOTINGS, form_code.FOOT_WORDS, "pad"

    def __init__(self, window) -> None:
        self._layout, self._pile, self._count = "pair", "bored", [3, 2]
        #: Of a footing at the boundary, the first is the one there.
        self.columns: list[int] = []
        super().__init__(window, tr("Kinds of Foundation"))

    def read(self) -> None:
        self.walls = self.selected("wall")
        now = sorted(self.selected("column"))
        if sorted(self.columns) != now:
            self.columns = now

    def word_of(self, key: str) -> str:
        own = form_code.OWN_WORDS.get(self._sort, {})
        return own.get(key) or self.words[key]

    def extra(self) -> list:
        if self._sort != "cap":
            return []

        def layout(value) -> None:
            self._layout = value
            if value == "grid":
                self._count = [min(n, 8) for n in self._count]
            self.later()

        def pile(value) -> None:
            self._pile = value
            self.later()
        def count(which: int, value) -> None:
            self._count[which] = int(value)
            self.later()
        many = [self.number(
            self._count[i], lambda v, i=i: count(i, v), 2.0, 8.0, "",
            0,
            tr(name)) for i, name in enumerate(
                ("Piles along", "Rows of piles"))]
        if self._layout == "line":
            many = [self.number(self._count[0], lambda v: count(0, v), 2.0,
                                64.0, "", 0, tr("Piles along"))]
        return [self.choice(self._layout, [
                    (k, tr(v)) for k, v in form_code.LAYOUTS], layout,
                    tr("Piles")),
                *many[:{"line": 1, "grid": 2}.get(self._layout, 0)],
                self.choice(self._pile, [
                    (k, tr(v)) for k, v in form_code.PILES], pile,
                    tr("How the piles are made"))]

    def checked(self) -> tuple:
        column = form_code.column_sides(
            self.link, self.columns[0]) if self.columns else None
        return (form_code.foot_checks(self._sort, self.sizes, self._pile,
                                      self._layout, column,
                                      form_code.across_beam(
                                          self.link, self._sort,
                                          self.columns)),
                form_code.foot_notes(self._sort))

    def last(self, box) -> None:
        what = FOOTINGS[self._sort]
        buttons = [None]
        if what.columns:
            text = tr("Columns selected: {n}", n=len(self.columns))
            if self._sort == "strap" and len(self.columns) == 2:
                text += "  ·  " + tr("at the boundary: {name}",
                                     name=self._named(self.columns[0]))
                buttons.insert(0, self.button(
                    tr("It is the other one"), self._swap))
            if self._sort == "trapezoid" and len(self.columns) > 1:
                text += "  ·  " + tr("the first one: {name}",
                                     name=self._named(form_code.ends(
                                         self.link, self.columns)[0]))
                buttons.insert(0, self.button(
                    tr("It is the other one"), self._swap))
            box.addWidget(QLabel(text))
            buttons.append(self.button(tr("Make the footing"), self.make))
        else:
            if self._sort == "cap" and len(self.columns) > 1:
                buttons.append(self.button(
                    tr("One under the {n} selected columns",
                       n=len(self.columns)), lambda: self.make(True)))
            if form_code.DRAWN.get(self._sort) == "Strip" and self.walls:
                buttons.append(self.button(
                    tr("Under the {n} selected walls", n=len(self.walls)),
                    lambda: self.make(walls=self.walls)))
            buttons.append(self.button(
                tr("Use in the next ones placed"), self.make))
        box.addWidget(self.row(*buttons))

    def _named(self, column: int) -> str:
        """Its mark, or where it is."""
        got = self.link.query("element_get", id=column)
        x, y = got["params"]["position"]
        return got.get("mark") or localized(f"x {x:.2f}, y {y:.2f}")

    def _swap(self) -> None:
        self.columns.reverse()
        self.later()

    def make(self, one=False, walls=()) -> None:
        """``one``: a cap under all the selected columns; ``walls``: a strip
        under each of them."""
        under = self.columns if (
            FOOTINGS[self._sort].columns or one is True) else []
        try:
            command = form_code.make_footing(
                self._sort, self.sizes, under, layout=self._layout,
                pile=self._pile, count=tuple(self._count), walls=walls)
        except form_code.NoSort as why:
            self.wrong.setText(str(why))
            return

        def told(done) -> str:
            if walls:
                left = len(walls) - len(done)
                return tr("Made: {n}", n=len(done)) + ("  ·  " + tr(
                    "With a strip already: {n}", n=left) if left else "")
            if under:
                return tr("Made: {n}", n=len(done) if (
                    FOOTINGS[self._sort].columns == 1) else 1)
            return tr("The next ones placed are of this kind")
        self.made(command, told)


class BeamsDialog(EngineDialog):
    """Where the selected beams are against their slab, and how deep they are
    at their ends."""

    def __init__(self, window) -> None:
        self._ends = {"start": 0.0, "end": 0.0, "start_run": 0.0,
                      "end_run": 0.0}
        self._told, self._out, self._side = "", .60, ""
        self._ledge = {"left": .15, "right": 0.0, "deep": .15}
        super().__init__(window, tr("Beam and Slab"), (640, 460))

    def read(self) -> None:
        self.beams = self.selected("beam")
        self.floors = self.selected("floor")

    def _eave(self, box) -> None:
        """A free edge, past the beams of the selected slabs."""
        def out(value) -> None:
            self._out = round(value / 100, 5)

        def side(value) -> None:
            self._side = value
        names = [("", tr("All sides"))] + [(k, tr(t)) for k, t in (
            ("left", "Left"), ("right", "Right"), ("down", "Down"),
            ("up", "Up"))]
        box.addWidget(self.row(
            tr("Free edge (eave)"), self.number(
                self._out * 100, out, 1.0, 1000.0, " cm", 1,
                tr("Free edge (eave)")),
            self.choice(self._side, names, side, tr("Side")), None,
            self.button(tr("Extend the slab"), self._extend)))
        self.hint(box, tr("The slab goes on past its beams, with no beam at "
                          "the edge."))

    def _extend(self) -> None:
        sides = (self._side,) if self._side else tuple(form_code.SIDES)
        if self.do(form_code.make_eave(self.floors, self._out,
                                       sides)) is not None:
            self._told = tr("Changed: {n}", n=len(self.floors))

    def fill(self, box) -> None:
        if self.floors:
            self._eave(box)
        if not self.beams:
            if self._told:
                box.addWidget(QLabel(self._told))
            self.hint(box, tr("Select the beams first.") if (
                not self.floors) else tr("Select beams too to fit them to "
                                         "the slab."))
            box.addStretch(1)
            return
        box.addWidget(QLabel(tr("Beams selected: {n}", n=len(self.beams))))
        if self._told:
            box.addWidget(QLabel(self._told))
        box.addWidget(self.row(tr("Against the slab"), *(self.button(
            tr(name), lambda k=key: self._fit(k)) for key, name in (
                ("under", "Under it"), ("inverted", "Inverted"),
                ("flush", "Flush with it"), ("ledge", "On the ledge"))),
                None))
        self.hint(box, tr("Inverted, it rises over the slab; flush, it is as "
                          "deep as the slab."))
        cells = []
        for key, name in (("left", "At its left"), ("right", "At its right"),
                          ("deep", "Depth of the ledge")):
            cells += [tr(name), self.number(
                self._ledge[key] * 100, lambda v, key=key: self._ledge.update(
                    {key: v / 100}), 0.0, 200.0, " cm", 1, tr(name))]
        box.addWidget(self.row(f"<b>{tr('Ledge at the bottom')}</b>", *cells,
                               self.button(tr("Give them the ledge"),
                                           lambda: self._edge(True)),
                               self.button(tr("Without it"),
                                           lambda: self._edge(False)), None))
        self.hint(box, tr("Left and right as the beam was drawn. The slab "
                          "lies on the ledge: its underside at the top of it."))
        table = self.grid(box, [tr("Depth that changes"), "", "", ""])
        for key, run, name in (("start", "start_run", "At its start"),
                               ("end", "end_run", "At its end")):
            self.line(table, tr(name), self._number(key, tr(name)),
                      tr("over a length of"),
                      self._number(run, tr("{end}: length", end=tr(name))))
        self.hint(box, tr("Without lengths the underside is one line from an "
                          "end to the other; a depth left empty is the "
                          "beam's own."))
        box.addWidget(self.row(
            self.button(tr("One depth again"), lambda: self.do(
                "beam_depths_set", beams=self.beams)), None,
            self.button(tr("Change the depths"), self._deepen)))

    def _number(self, key: str, name: str):
        def send(value) -> None:
            self._ends[key] = round(value / 100, 5)
        return self.number(self._ends[key] * 100, send, 0.0, 2000.0, " cm",
                           1, name, none="—")

    def _deepen(self) -> None:
        given = {k: v for k, v in self._ends.items() if v}
        if "start" not in given and "end" not in given:
            self.wrong.setText(tr("Say the depth of an end first"))
            return
        self.do("beam_depths_set", beams=self.beams, **given)

    def _edge(self, on: bool) -> None:
        from core import ledge
        try:
            step = ledge.make(self.beams, ledge.Shape(**self._ledge) if on
                              else None)
        except CommandRejected as why:
            self.wrong.setText(str(why))
            return
        done = self.do(step)
        if done is not None:
            self._told = tr("Changed: {n}", n=len(done["changed"]))

    def _fit(self, place: str) -> None:
        from core import ledge
        done = self.do(ledge.fit(self.beams)) if place == "ledge" else \
            self.do("beams_fit_slab", beams=self.beams, place=place)
        if done is not None:
            left = len(done.get("no_slab") or ())
            self._told = tr("Changed: {n}", n=len(done.get("changed") or ()))
            if left:
                self._told += "  ·  " + tr("Without a slab on them: {n}",
                                           n=left)


class ListDialog(EngineDialog):
    """What the slabs, or the foundations, are made of, as on their plan."""

    #: By key: its title, the engine's query, its rows and what to say when
    #: there are none.
    KINDS = {
        "slab_list": ("Slab List", "slabs", "There is no slab with joists, "
                      "forms or panels in the project."),
        "foundation_list": ("Foundation List", "foundations",
                            "There is no foundation in the project.")}

    def __init__(self, window, key: str) -> None:
        self._key = key
        super().__init__(window, tr(self.KINDS[key][0]), (980, 600))

    def read(self) -> None:
        self.list = self.link.query(self._key)

    def fill(self, box) -> None:
        _title, rows, none = self.KINDS[self._key]
        if not self.list[rows]:
            self.hint(box, tr(none))
            box.addStretch(1)
            return
        box.addWidget(self.row(None, self.button(
            tr("Export (CSV)…"), self.export)))
        tabs = QTabWidget()
        box.addWidget(tabs, 1)
        for t in self.list["tables"]:
            tabs.addTab(tables_page(self, t), t["title"])
        if self._key == "slab_list":
            self.hint(box, tr("Join the slabs to their supports, or the "
                              "concrete of the beams counts twice."))

    def export(self) -> None:
        path, _kind = QFileDialog.getSaveFileName(
            self, tr("Export (CSV)…"), tr(self.KINDS[self._key][0]) + ".csv",
            "CSV (*.csv)")
        if path:
            self.wrong.setText(write_tables(path, self.list["tables"]))

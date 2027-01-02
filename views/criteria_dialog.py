# SPDX-License-Identifier: GPL-3.0-or-later
"""The criteria of the project: every subject of the calculation in one
window, what is used each day at hand and the rest a click further in."""
from __future__ import annotations

from datetime import date

from PySide6.QtWidgets import QMenu

from core import (calc_criteria, calc_footings, calc_loads, calc_model,
                  calc_quake, calc_report, calc_store,
                  column_ties, combinations, rebar_code)
from core import nbr6118 as code
from core import nbr15421
from core.i18n import tr
from core.units import localized
from views.calc_dialogs import bar_text, number_text, opened
from views.criteria_names import KNOWN_AS
from views.load_dialogs import (SORTS, FactorsPage, LoadsDialog,
                                ModelDialog)
from views.settings_pages import Row, Settings
from views.wind_dialog import WindDialog, WindPages

CLASSES = {1: "I · rural or underwater", 2: "II · urban",
           3: "III · by the sea or industrial",
           4: "IV · splashed by the tide or industrial, harsh"}
ROCKS = {"basalt": "Basalt or diabase", "granite": "Granite or gneiss",
         "limestone": "Limestone", "sandstone": "Sandstone"}
PILES = {"auger": "Continuous flight auger", "bored_dry": "Bored, dry",
         "bored_fluid": "Bored in slurry", "strauss": "Strauss",
         "franki": "Franki", "caisson": "Caisson", "root": "Root pile",
         "micro": "Micropile", "hollow_auger": "Segmented hollow auger"}
#: The codes what is worked out follows, with the page that has more of them.
CODES = (("Concrete", "NBR 6118:2023", "sum_concrete"),
         ("Steel, rolled and welded", "NBR 8800:2024", "sum_steel"),
         ("Steel bent from a sheet", "NBR 14762:2010", ""),
         ("Composite columns and slabs", "NBR 8800:2024, M · N", ""),
         ("Steel of the bars", "NBR 7480:2024", ""),
         ("Foundations", "NBR 6122:2022", ""),
         ("Loads", "NBR 6120:2019", ""),
         ("Wind", "NBR 6123:2023", ""),
         ("Earthquake", "NBR 15421:2023", ""),
         ("Fire, concrete", "NBR 15200:2024", ""),
         ("Fire, steel and composite", "NBR 14323:2013", ""))


class CriteriaDialog(Settings, WindPages, FactorsPage, ModelDialog):
    #: Each page is made when it is looked at.
    lazy = True
    KNOWN_AS = KNOWN_AS
    ABOUT = {
        "codes": ("criteria-codes", "The code of each material and of each load.", ""),
        "sum_concrete": ("", "", "codes"), "sum_steel": ("", "", "codes"),
        "notes": ("", "", "codes"), "steels": ("", "", "metal"),
        "betas": ("", "", "design"),
        "concrete": ("criteria-concrete", "Strength, where it stands and what covers the bars.", ""),
        "pieces": ("", "", "concrete"), "cover": ("", "", "concrete"),
        "bars": ("criteria-bars", "The bars the work uses and how they are laid.", ""),
        "sizes": ("", "", "bars"), "beams": ("", "", "bars"),
        "mixes": ("", "", "beams"), "layers": ("", "", "beams"),
        "lengths": ("", "", "beams"), "skin": ("", "", "beams"),
        "columns": ("", "", "bars"),
        "corners": ("", "", "columns"), "tie_limits": ("", "", "columns"),
        "footings": ("", "", "bars"),
        "slabs": ("", "", "bars"), "stairs": ("", "", "bars"),
        "losses": ("", "", "bars"),
        "names": ("", "", "bars"),
        "soil": ("criteria-ground", "", ""),
        "piles": ("", "", "soil"),
        "metal": ("criteria-steel", "Profiles, and the slabs on a steel deck.", ""), "deck": ("", "", "metal"),
        "wind_page": ("criteria-wind", "What pushes the whole structure sideways.", ""),
        "quake_page": ("criteria-quake", "What the ground pushes the structure with.", ""),
        "zones": ("", "", "quake_page"),
        "fire": ("criteria-fire", "", ""), "shield": ("", "", "fire"),
        "loads": ("criteria-loads", "What is on the structure and how it adds up.", ""),
        "factors": ("", "", "loads"), "imposed": ("", "", "loads"),
        "design": ("criteria-calc", "How beams, columns and the whole are worked out.", ""), "plumb": ("", "", "design"),
        "margins": ("", "", "design"),
        "prices": ("criteria-prices", "", "")}

    def __init__(self, window) -> None:
        #: What is changed before it is confirmed.
        self._draft: calc_criteria.Criteria | None = None
        self._notes: list = []
        #: The steps done here, for Cancel.
        self._steps: list = []
        super().__init__(window, tr("Project Criteria"), (1240, 780), [
            (tr("Codes"), "codes"),
            (tr("Combinations for concrete"), "sum_concrete"),
            (tr("Combinations for steel"), "sum_steel"),
            (tr("Comments"), "notes"), (tr("Concrete"), "concrete"),
            (tr("Concrete of each piece"), "pieces"), (tr("Cover"), "cover"),
            (tr("Reinforcement"), "bars"), (tr("Bars by use"), "sizes"),
            (tr("Bars of the beams"), "beams"),
            (tr("Bars that go together"), "mixes"),
            (tr("Layers and bars in a layer"), "layers"),
            (tr("Lengths of the bars of the beams"), "lengths"),
            (tr("Skin of the beams"), "skin"),
            (tr("Bars of the columns"), "columns"),
            (tr("By the bar at the corners"), "corners"),
            (tr("Limits of the ties"), "tie_limits"),
            (tr("Bars of the slabs"), "slabs"),
            (tr("Bars of the stairs"), "stairs"),
            (tr("Steel lost by kind of piece"), "losses"),
            (tr("Names of the pieces"), "names"),
            (tr("Footings"), "footings"), (tr("Foundation"), "soil"),
            (tr("Piles"), "piles"), (tr("Steel structure"), "metal"),
            (tr("Steels of your own"), "steels"),
            (tr("Buckling lengths of the columns"), "betas"),
            (tr("Steel deck"), "deck"), (tr("Wind"), "wind_page"),
            (tr("Earthquake"), "quake_page"), (tr("Seismic zones"), "zones"),
            (tr("Fire"), "fire"), (tr("Protection of the steel"), "shield"),
            (tr("Loads and combinations"), "loads"),
            (tr("Factors"), "factors"),
            (tr("Temperature and supports"), "imposed"),
            (tr("Calculation"), "design"),
            (tr("Out of plumb and second order"), "plumb"),
            (tr("Forces multiplied by"), "margins"),
            (tr("Prices"), "prices")])
        self.settled(self.foot_menu)
        # What is used the most is what it opens on.
        self.go("concrete")

    def read(self) -> None:
        kept = calc_criteria.of(self._scene)
        if kept is not None:
            self._draft = None
        self.criteria = calc_criteria.pruned(
            kept or self._draft or calc_criteria.Criteria(),
            self.link.project["elements"])
        self._read_wind()
        self.by_hand = calc_loads.by_hand(self._scene)
        self._structure = None

    @property
    def structure(self):
        """Put together when a page asks for it."""
        if self._structure is None:
            self._structure = calc_model.now(self._scene)
        return self._structure

    @structure.setter
    def structure(self, _none) -> None:
        self._structure = None

    def ready(self, box) -> bool:
        if not calc_criteria.confirmed(self._scene):
            self.hint(box, tr("Take these criteria first, with the button "
                              "below: the structure needs its concrete."))
            return False
        return super().ready(box)

    def refresh(self) -> None:
        super().refresh()
        if self._notes and not self.wrong.text():
            self.wrong.setText("  ·  ".join(self._notes))
        self.ok.setText(tr("OK") if calc_criteria.confirmed(self._scene)
                        else tr("Use these criteria"))

    def change(self, **change) -> None:
        """A field changed: kept at once, or in the draft until the criteria
        are confirmed; what the code does not allow is told and not taken."""
        try:
            new, self._notes = calc_criteria.changed(self.criteria, **change)
        except calc_criteria.Refused as why:
            self._notes = []
            self.wrong.setText(str(why))
            self.later()
            return
        self._put(new)

    def _put(self, new) -> None:
        self.wrong.clear()
        if calc_criteria.confirmed(self._scene):
            self.apply(rebar_code.change(self._scene, new))
        else:
            self._draft = new
            self.later()

    def apply(self, command) -> bool:
        done = super().apply(command)
        if done:
            self._steps.append(command)
        return done

    # ---- what closes it, and the standards --------------------------------------
    def foot_menu(self) -> QMenu:
        menu = QMenu(self)
        for text, act, on in (
                (tr("Keep as my standard"), self.keep_standard, True),
                (tr("Use my standard"), self.standard,
                 calc_criteria.own_standard() is not None),
                (tr("Those of the program"), self.of_program, True),
                (tr("The bars of the program"), self.bars_of_program, True)):
            menu.addAction(text, act).setEnabled(on)
        return menu

    def accept(self) -> None:
        """Taken as it is; what was only proposed counts from now on."""
        if not calc_criteria.confirmed(self._scene) and not self.apply(
                rebar_code.change(self._scene, self.criteria)):
            return
        super().accept()

    def reject(self) -> None:
        """Closed, and what was changed here as it was before."""
        view = self._window.viewport
        if self._steps and view.scene is self._scene:
            stack = view.history.undo_stack
            while self._steps and stack and stack[-1] is self._steps[-1]:
                view.history.undo()
                self._steps.pop()
            if self._steps:
                view.flash_status(tr("What was changed in the criteria "
                                     "stays: other things were done after "
                                     "it"), 8000)
            view.notify_scene_changed()
        super().reject()

    def standard(self) -> None:
        """What the user keeps for other projects, taken here."""
        kept = calc_criteria.own_standard()
        if kept is not None:
            self._replace(kept.data)

    def of_program(self) -> None:
        """Those the program proposes, as it was installed."""
        if self._replace():
            self._notes = [tr("The criteria are those of the program again")]

    def bars_of_program(self) -> None:
        self._replace({**self.criteria.data,
                       "bars": calc_criteria.SUGGESTED["bars"]})

    def _replace(self, data=None) -> bool:
        try:
            self._put(calc_criteria.replaced(self.criteria, data))
            return True
        except calc_criteria.Refused as why:
            self.wrong.setText(str(why))
            return False

    def keep_standard(self) -> None:
        calc_criteria.keep_standard(self.criteria)
        self._notes = [tr("Kept: other projects may use them")]
        self.later()

    # ---- codes --------------------------------------------------------------------
    def codes(self, box) -> None:
        rows = self.rows(box)
        for name, which, page in CODES:
            if page:
                self.way(rows, tr(name), which, page)
            else:
                self.line(rows, tr(name), which, "")
        rows = self.rows(box, tr("Of the project"))
        many = len(calc_store.section(self._scene, "notes") or [])
        self.way(rows, tr("Comments"), str(many) if many else "", "notes")

    def notes(self, box) -> None:
        """What was decided and when, kept in the document."""
        rows = list(calc_store.section(self._scene, "notes") or [])

        def keep(new) -> None:
            self.apply(calc_store.set_sections(self._scene, notes=new or None))
        table = self.grid(box, [tr("Comment"), tr("Day"), ""])
        for k, (day, text) in enumerate(rows):
            self.line(table, self.edit(text, lambda v, k=k, day=day: keep([
                *rows[:k], [day, v], *rows[k + 1:]]), tr("Comment")),
                day, self.small("delete", tr("Remove"), lambda k=k: keep(
                    rows[:k] + rows[k + 1:])))
        box.addWidget(self.row(self.button(tr("Add a comment"), lambda: keep([
            *rows, [date.today().strftime("%d/%m/%Y"), tr(
                "Comment")]])), None))

    def sum_concrete(self, box) -> None:
        self._sums_of(box, "concrete", {
            "normal": "Fd = γg·Fgk + γεg·Fεgk + γq·(Fq1k + Σψ0j·Fqjk) + "
                      "γεq·ψ0ε·Fεqk",
            "exceptional": "Fd = γg·Fgk + γεg·Fεgk + Fq1exc + γq·Σψ0j·Fqjk + "
                           "γεq·ψ0ε·Fεqk"}, "NBR 6118:2023", (
            "11.1", "11.2"))

    def sum_steel(self, box) -> None:
        self._sums_of(box, "steel", {
            "normal": "Fd = Σ(γgi·FGi,k) + γq1·FQ1,k + Σ(γqj·ψ0j·FQj,k)",
            "exceptional": "Fd = Σ(γgi·FGi,k) + FQ,exc + Σ(γqj·ψ0j,ef·FQj,k)"
        }, "NBR 8800:2024", ("1", "2"))

    def _sums_of(self, box, which: str, ways: dict, by: str, tables) -> None:
        """How the loads are put together for a material, as it is done."""
        rows = self.rows(box, tr("How the loads add up"))
        for kind, name in (("normal", "Normal"), ("special", "Special, of "
                           "short stay"), ("exceptional", "Exceptional")):
            self.line(rows, ways.get(kind, ways["normal"]), tr(name),
                      combinations.CLAUSES[which][kind].replace(
                          "Table", tr("Table")))
        grid = self.grid(box, [f"γ · {by}, {tr('Table')} {tables[0]}", tr(
            "Permanent"), tr("Of use"), tr("Wind"), tr("Temperature")])
        for kind, name in (("normal", "Normal"), ("special", "Special, of "
                           "short stay"), ("exceptional", "Exceptional")):
            self.line(grid, tr(name), *(
                number_text(v, 2) for v in combinations.GAMMA[which][kind]))
        grid = self.grid(box, [f"ψ · {by}, {tr('Table')} {tables[1]}", "ψ0",
                               "ψ1", "ψ2"])
        for sort, name in (*SORTS.items(), ("wind", "Wind"), (
                "heat", "Temperature")):
            self.line(grid, tr(name), *(
                number_text(v, 1) for v in combinations.PSI[sort]))

    # ---- concrete -------------------------------------------------------------------
    def concrete(self, box) -> None:
        c = self.criteria
        rows = self.rows(box, tr("Strength"))
        for group, name in calc_criteria.GROUPS.items():
            self.line(rows, tr(name), self.choice(
                c["grade"].get(group), [(g, f"C{g}") for g in code.GRADES],
                lambda v, group=group: self.change(grade={group: v}),
                f"{tr(name)} · {tr('Concrete')}"))
        self.way(rows, tr("Concrete of each piece"), "", "pieces")
        self.line(rows, tr("Concrete, γc"), number_text(c.gamma()),
                  "NBR 6118:2023, 12.4.1")
        rows = self.rows(box, tr("Lasting"))
        self.way(rows, tr("Cover"), " · ".join(
            number_text(c.cover(g) * 100, 1) for g in calc_criteria.GROUPS)
            + " cm", "cover")
        yours = tr("Your choice")
        self.line(rows, tr("Aggressiveness of the environment"), self.choice(
            c["exposure"], [(k, tr(v)) for k, v in CLASSES.items()],
            lambda k: self.change(exposure=k),
            tr("Aggressiveness of the environment")),
            f"{yours} · NBR 6118:2023, {tr('Table')} 6.1")
        self.line(rows, tr("Water to cement, at most"), number_text(
            code.MOST_WATER[c["exposure"]]),
            f"NBR 6118:2023, {tr('Table')} 7.1")
        self.line(rows, tr("Dry rooms take the milder class"), self.check(
            c["dry_inside"], lambda on: self.change(dry_inside=on), "",
            tr("Dry rooms take the milder class")),
            f"{yours} · NBR 6118:2023, {tr('Table')} 6.1, 1")
        self.line(rows, tr("Rock of the aggregate"), self.choice(
            c["rock"], [(k, tr(v)) for k, v in ROCKS.items()],
            lambda k: self.change(rock=k), tr("Rock of the aggregate")),
            f"{yours} · NBR 6118:2023, 8.2.8")
        self.line(rows, tr("Largest gravel"), self.choice(
            c["aggregate"], [(a, localized(f"{a * 1000:g} mm"))
                             for a in code.AGGREGATES],
            lambda a: self.change(aggregate=a), tr("Largest gravel")),
            f"{yours} · NBR 6118:2023, 7.4.7.6")
        self.line(rows, tr("Hard to cast well (by hand, crowded with bars)"),
                  self.check(c["badly_cast"], lambda on: self.change(
                      badly_cast=on), "", tr(
                          "Hard to cast well (by hand, crowded with bars)")),
                  f"{yours} · NBR 6118:2023, 12.4.1 (γc × 1,1)")

    def pieces(self, box) -> None:
        c = self.criteria
        table = self.grid(box, [
            tr("Piece"), tr("Concrete"), tr("Aggressiveness"),
            tr("Largest gravel"), tr("Rock"), tr("Casting")])
        made = self.grid(box, [tr("What comes of it"), tr("Least"),
                               "fcd (MPa)", "fctd (MPa)", "Ecs (GPa)"])
        for key, name, group in self._kinds():
            as_ = [(None, tr("as the group"))] if group else []
            words = ("      " if group else "") + tr(name)

            def told(part, choices, usual, title, key=key, name=name,
                     as_=as_):
                """A choice of its own, or that of the group or the work."""
                return self.choice(c[part].get(key), [*(as_ or ([(
                    None, usual)] if usual else [])), *choices], lambda v,
                    part=part, key=key: self.change(**{part: {key: v}}),
                    f"{tr(name)} · {title}")
            pile = key == "pile"          # its concrete is of the kind of pile
            self.line(
                table, words, f"NBR 6122:2022, {tr('Table')} 4" if pile
                else told("grade", [(g, f"C{g}") for g in code.GRADES], "",
                          tr("Concrete")), told("exposures", [
                              (k, calc_criteria.class_name(k))
                              for k in code.CLASSES], tr(
                                  "of the project ({k})",
                                  k=calc_criteria.class_name(c["exposure"])),
                              tr("Aggressiveness")), told("gravel", [
                                  (a, localized(f"{a * 1000:g} mm"))
                                  for a in code.AGGREGATES], tr(
                                      "of the project"), tr("Largest gravel")),
                told("rocks", [(k, tr(v)) for k, v in ROCKS.items()], tr(
                    "of the project"), tr("Rock")), "—" if pile else told(
                        "hard", [(False, tr("usual, γc 1.4")), (
                            True, tr("hard, γc 1.54"))], tr(
                                "of the project"), tr("Casting")))
            if not pile:
                mix = c.concrete(key)
                self.line(made, words,
                          f"C{code.LEAST_GRADE[c.exposure(key)]}",
                          number_text(mix.fcd / code.MPA),
                          number_text(mix.fctd / code.MPA),
                          number_text(mix.ecs / code.MPA / 1000, 1))

    @staticmethod
    def _kinds() -> list:
        """The groups, each with its sorts under it: ``(key, name, group)``."""
        out = []
        for group, name in calc_criteria.GROUPS.items():
            out += [(group, name, ""), *(
                (k, words, of) for k, (of, words) in
                calc_criteria.SORTS.items() if of == group)]
        return out

    # ---- bars ---------------------------------------------------------------------
    def bars(self, box) -> None:
        c = self.criteria
        rows = self.rows(box, tr("How they are laid"))
        for name, page in ((tr("Bars by use"), "sizes"), (
                tr("Bars of the beams"), "beams"), (
                    tr("Bars of the columns"), "columns"), (
                        tr("Bars of the slabs"), "slabs"), (
                            tr("Bars of the stairs"), "stairs"), (
                                tr("Footings"), "footings"), (
                                    tr("Names of the pieces"), "names")):
            self.way(rows, name, "", page)
        rows = self.rows(box, tr("Bars bought"))
        yours = tr("Your choice")
        self.line(rows, tr("Hooks of the stirrups"), self.choice(
            c["hook"], [(135, "135°"), (90, "90°")],
            lambda a: self.change(hook=a), tr("Hooks of the stirrups")),
            f"{yours} · NBR 6118:2023, 9.4.6.1")
        self.line(rows, tr("Length of the bars bought"), self.number(
            c["stock"], lambda v: self.change(stock=v), 6.0, 15.0, " m", 2,
            tr("Length of the bars bought")), yours)
        self.line(rows, tr("Steel lost in cutting"), self.number(
            c["waste"] * 100, lambda v: self.change(waste=v / 100), 0.0,
            30.0, " %", 1, tr("Steel lost in cutting")), yours)
        self.way(rows, tr("Steel lost by kind of piece"), "", "losses")

    def losses(self, box) -> None:
        c, rows = self.criteria, self.rows(box)
        for kind, name in calc_report.KINDS.items():
            if kind != "steel":
                self.line(rows, tr(name), self.number(
                    100 * c["losses"].get(kind, 0.0), lambda v, kind=kind:
                    self.change(losses={kind: v / 100 or None}), 0, 30, " %",
                    1, tr(name), tr("as the rest")), tr("Your choice"))

    def slabs(self, box) -> None:
        """What the bars of the plates keep to over the code."""
        b, yours, rows = self.criteria["slab"], tr("Your choice"), self.rows(
            box)
        none = tr("of the code")
        for key, name, most, unit, places, where in (
                ("low", tr("Steel of the bottom, at the least"), 4, " %", 2,
                 f"{tr('Table')} 19.1"),
                ("top", tr("Steel of the top, at the least"), 4, " %", 2,
                 f"{tr('Table')} 19.1"),
                ("other", tr("Bottom steel across the main bars, at the "
                             "least"), 100, " %", 0, f"{tr('Table')} 19.1"),
                ("over", tr("Top bars past a beam between two slabs"), 100,
                 " % L", 0, "20.1"),
                ("rim", tr("Top bars past a beam at an edge"), 100, " % L", 0,
                 f"{tr('Table')} 19.1")):
            self.line(rows, name, self.number(
                b[key] * 100, lambda v, key=key: self.change(slab={
                    key: v / 100}), 0, most, unit, places, name, none),
                f"{yours} · NBR 6118:2023, {where}")
        name = tr("Lengths of the top bars by steps of")
        self.line(rows, name, self.number(
            b["step"] * 100, lambda v: self.change(slab={"step": v / 100}), 1,
            50, " cm", 0, name), yours)
        name = tr("Ends over the beams bent down to the formwork")
        self.line(rows, name, self.check(b["fold"], lambda on: self.change(
            slab={"fold": on}), "", name), yours)
        self.way(rows, tr("Cover"), "", "cover")

    def stairs(self, box) -> None:
        """What the bars of the stairs and ramps keep to over the code."""
        b, rows = self.criteria["stair"], self.rows(box)
        for key, name in (("same", tr("The same bars on top and below")), (
                "multiple", tr("Distances across a multiple of those "
                               "along"))):
            self.line(rows, name, self.check(
                b[key], lambda on, key=key: self.change(stair={key: on}), "",
                name), tr("Your choice"))
        name = tr("Bars past each fold, into the next flight or landing")
        self.line(rows, name, self.number(
            b["into"] * 100, lambda v: self.change(stair={"into": v / 100}),
            10, 200, " cm", 0, name),
            f"{tr('Your choice')} · NBR 6118:2023, 9.4.2.5")
        self.way(rows, tr("Bars by use"), "", "sizes")
        self.way(rows, tr("Cover"), "", "cover")

    def names(self, box) -> None:
        """How what has no mark of its own is called and counted."""
        for kind, head in (("beam", tr("Beams")), ("slab", tr("Slabs")), (
                "column", tr("Structural columns"))):
            own, rows = self.criteria["names"][kind], self.rows(box, head)

            def put(key, kind=kind, own=own):
                return lambda v: self.change(names={kind: {**own, key: v}})
            name = tr("Begins with")
            self.line(rows, name, self.edit(own["stem"], put("stem"),
                                            f"{head} · {name}"))
            if kind == "column":
                continue
            for key, text, choices in (
                    ("first", tr("First"), (("x", tr("those along X")), (
                        "y", tr("those along Y")))),
                    ("y", tr("Along Y"), ((1, tr("from the bottom up")), (
                        -1, tr("from the top down")))),
                    ("x", tr("Along X"), ((1, tr("from left to right")), (
                        -1, tr("from right to left"))))):
                self.line(rows, text, self.choice(
                    own[key], list(choices), put(key), f"{head} · {text}"))

    def sizes(self, box) -> None:
        c = self.criteria
        self.hint(box, tr("Tick the bars the work uses, in millimetres: the "
                          "program only chooses among them. With * they are "
                          "of CA-60, with ° of CA-25, smooth, for stirrups, "
                          "the others of CA-50. Ribs, stairs and walls have "
                          "those of the beams, the slabs and the foundations "
                          "until they are given their own."))
        known = [("CA-60", d) for d in code.DIAMETERS["CA-60"]] + [
            ("CA-50", d) for d in code.DIAMETERS["CA-50"]
            if d <= code.MOST_LAPPED] + [
                ("CA-25", d) for d in code.DIAMETERS["CA-25"] if d < .013]
        mark = {"CA-60": "*", "CA-25": "°", "CA-50": ""}
        table = self.grid(box, [tr("Use"), *(
            localized(f"{d * 1000:g}") + mark[s] for s, d in known)])
        table.verticalHeader().setDefaultSectionSize(28)
        for use, (_group, name) in calc_criteria.USES.items():
            there = [tuple(b) for b in c.bars(use)]

            def tick(on, bar, use=use, there=there) -> None:
                self.change(bars={use: [list(b) for b in there if b != bar]
                                  + ([list(bar)] if on else [])})
            words = tr(name)
            if use in calc_criteria.FOLLOW and c.data.get("bars", {}).get(
                    use) is not None:     # its own: as the others again
                words = self.row(tr(name), self.small("undo", tr(
                    "As the others again"), lambda use=use: self.change(
                        bars={use: None})), None)
            self.line(table, words, *(self.tick(
                bar in there, lambda on, bar=bar, tick=tick: tick(on, bar),
                "", f"{tr(name)} · {bar_text(*bar)}") if bar[0] != "CA-25"
                or use in calc_criteria.STIRRUPS else "" for bar in known))
    def cover(self, box) -> None:
        c = self.criteria
        table = self.grid(box, [tr("Piece"), tr("Of the code"),
                                tr("At least, by you"), tr("Used"),
                                tr("Whose")], (0, 4))
        for key, name, group in self._kinds():
            asked = c["cover"].get(key) or 0.0
            self.line(
                table, ("      " if group else "") + tr(name), number_text(
                    c.least_cover(key) * 100, 1)
                + " cm", self.number(asked * 100, lambda v, key=key:
                                     self.change(cover={key: v / 100
                                                        or None}),
                                     0.0, 15.0, " cm", 1, tr(name),
                                     tr("of the group") if group
                                     else tr("of the code")),
                number_text(c.cover(key) * 100, 1) + " cm",
                f"NBR 6118:2023, {tr('Table')} 7.2")
            if key == "slab":
                words = tr("the bars on top")
                self.line(
                    table, "            " + words, number_text(
                        c.least_cover(key) * 100, 1) + " cm", self.number(
                            (c["cover"].get("slab_over") or 0.0) * 100,
                            lambda v: self.change(cover={
                                "slab_over": v / 100 or None}), 0.0, 15.0,
                            " cm", 1, f"{tr(name)}, {words}",
                            tr("as below")), number_text(
                                c.over_cover(key) * 100, 1) + " cm",
                    f"NBR 6118:2023, {tr('Table')} 7.2")
            if key != "deck":
                continue
            for where, words in (("low", "over the sheet, in its ribs"), (
                    "side", "beside the sheet, in its ribs")):
                self.line(
                    table, "            " + tr(words), "—", self.number(
                        (c["cover"].get(f"deck_{where}") or 0.0) * 100,
                        lambda v, where=where: self.change(cover={
                            f"deck_{where}": v / 100 or None}), 0.0, 10.0,
                        " cm", 1, f"{tr(name)}, {tr(words)}", number_text(
                            calc_criteria.IN_DECK * 100, 1) + " cm"),
                    number_text(c.in_deck(where) * 100, 1) + " cm", tr(
                        "of the program: the sheet keeps them from the "
                        "weather"))
        self.line(table, tr("Columns in the soil, by the footing"),
                  number_text(code.cover("column_soil", c["exposure"], 25)
                              * 100, 1) + " cm", "—", number_text(
                      code.cover("column_soil", c["exposure"], 25) * 100, 1)
                  + " cm", f"NBR 6118:2023, {tr('Table')} 7.2, d")
        rows = self.rows(box)
        for key, text, where in (
                ("reduced_cover", tr("5 mm less where the concrete is better "
                                     "than the least one"), "7.4.7.6"),
                ("screed", tr("Slabs under a screed: 1.5 cm on top"),
                 "7.4.7.5")):
            self.line(rows, text, self.check(
                c[key], lambda on, key=key: self.change(**{key: on}), "", text),
                f"NBR 6118:2023, {where}")
        self.hint(box, tr("The bars whose cover was the one of the code "
                          "follow what is changed here."))

    def beams(self, box) -> None:
        """What the bars of the beams keep to over the code."""
        c, k = self.criteria, self.criteria["beam"]
        table = self.grid(box, [tr("Bars of the beams"), tr("Value"), tr(
            "Whose")], (0, 2))
        yours, given = tr("Your choice"), "NBR 6118:2023, "

        def whose(clause) -> str:
            return yours + (f" · {given}{clause}" if clause else "")

        def size(text, key, low, most, clause="", unit=100.0, suffix=" cm",
                 places=0, none=tr("of the code")) -> None:
            self.line(table, text, self.number(
                k[key] * unit, lambda v: self.change(beam={key: v / unit}),
                low, most, suffix, places, text, none), whose(clause))

        def pick(text, key, kinds, clause="") -> None:
            self.line(table, text, self.choice(k[key], [
                (v, tr(words)) for v, words in kinds.items()],
                lambda v: self.change(beam={key: v}), text), whose(clause))

        def tick(text, key, clause="") -> None:
            self.line(table, text, self.check(
                k[key], lambda on: self.change(beam={key: on}), "", text),
                whose(clause))
        pick(tr("Bars along the top"), "hangers", {
            "whole": "From end to end", "lapped": "Between those over the "
            "supports, only to hold the stirrups"})
        if k["hangers"] == "lapped":
            size(tr("Beside those over the supports"), "overlap", 5, 200)
            size(tr("No shorter than"), "shortest", 50, 1200)
        size(tr("Part of the top steel in the bars from end to end"),
             "part_top", 0, 100, suffix=" %", none=tr("two bars"))
        size(tr("Part of the bottom steel in the bars from end to end"),
             "part_low", 0, 100, suffix=" %", none=tr("two bars"))
        size(tr("Top bars alike at both ends of a single span, when they "
                "differ by no more than"), "alike", 0, 100, suffix=" %",
             none=tr("no"))
        size(tr("Hooks of the top bars, at the least"), "top", 0, 150,
             "9.4.2.3")
        size(tr("Hooks of the bottom bars, at the least"), "low", 0, 150,
             "9.4.2.3")
        tick(tr("Bottom bars bent at the last supports also where they are "
                "held straight"), "bend", "18.3.2.4.1")
        tick(tr("What reinforces the bottom centred in the span"), "centred")
        size(tr("Clear between the bars, at the least"), "gap", 0, 15,
             "18.3.2.2", places=1)
        into = calc_criteria.INTO
        pick(tr("Stirrups into the columns"), "column", into)
        pick(tr("Stirrups into the beams that hold it"), "beam", into)
        size(tr("Shortest stretch of stirrups at one distance"), "run", 10,
             300, none="")
        tick(tr("Stirrups the same from both ends of a span"), "even")
        tick(tr("Ties that hold every bar"), "tied")
        tick(tr("Thicker stirrups where thin ones stand too near"), "sizes")
        size(tr("Moments that pull the bottom, multiplied by"), "more_low", 1,
             2, unit=1.0, suffix="", places=2, none="")
        size(tr("Moments that pull the top, multiplied by"), "more_top", 1, 2,
             unit=1.0, suffix="", places=2, none="")
        tick(tr("Their peaks alone, and not all along"), "peaks")
        name = tr("Level force of a slab on a ledge")
        self.line(table, name, self.choice(k["pull"], [
            (v, f"{v * 100:.0f} % · {tr(words)}")
            for v, words in calc_criteria.PULLS], lambda v: self.change(
                beam={"pull": v}), name), "NBR 9062 · NBR 6118:2023, 22.5.1.2")
        for key, text in (
                ("least_low", tr("Least moment in the span, P·L² over")), (
                    "least_top", tr("Least moment over the supports, P·L² "
                                    "over"))):
            size(text, key, 0, 100, unit=1.0, suffix="", none=tr("no"))
        self.way(table, tr("Bars that go together"), "", "mixes")
        self.way(table, tr("Layers and bars in a layer"), "", "layers")
        self.way(table, tr("Lengths of the bars of the beams"), "", "lengths")
        self.way(table, tr("Skin of the beams"), "", "skin")

    def _beam_size(self, rows, text: str, key: str, most: float, k: float,
                   suffix: str, none: str, n: int | None = None,
                   low: float = 0.0, places: int = 0, whose: str = "") -> None:
        """A length or a part of the rules of the beams; ``n``, of a list."""
        b = self.criteria["beam"]
        now = b[key] if n is None else b[key][n]

        def put(v) -> None:
            self.change(beam={key: v / k if n is None else [
                v / k if j == n else q for j, q in enumerate(b[key])]})
        self.line(rows, text, self.number(now * k, put, low, most, suffix,
                                          places, text, none),
                  whose or tr("Your choice"))

    def layers(self, box) -> None:
        """How many bars there is room for, over what the code asks."""
        b, size = self.criteria["beam"], self._beam_size
        rows = self.rows(box)
        size(rows, tr("Room for the vibrator between the top bars"), "needle",
             10, 100.0, " cm", "", low=2, places=1)
        for key, head, upto in (
                ("layers", tr("Most layers"), tr("Beams up to, high")),
                ("row", tr("Most bars in a layer"), tr("Beams up to, wide"))):
            table = self.grid(box, [head, upto, ""])
            for k, (many, far) in enumerate(b[key]):
                def put(k=k, key=key, **new) -> None:
                    now = [list(q) for q in self.criteria["beam"][key]]
                    now[k] = [new.get("many", now[k][0]), new.get(
                        "far", now[k][1])]
                    self.change(beam={key: now})
                self.line(table, self.number(
                    many, lambda v, put=put: put(many=int(v)), 1, 20, "", 0,
                    f"{head} {k + 1}"), self.number(
                        far * 100, lambda v, put=put: put(far=v / 100), 10,
                        400, " cm", 0, f"{upto} {k + 1}"), self.small(
                            "delete", tr("Remove"), lambda k=k, key=key:
                            self.change(beam={key: [
                                q for j, q in enumerate(self.criteria[
                                    "beam"][key]) if j != k]})))
            new = [2, .50] if key == "layers" else [4, .30]
            box.addWidget(self.row(self.button(
                tr("Add a line"), lambda key=key, new=new: self.change(beam={
                    key: [*self.criteria["beam"][key], new]})), None))

    def lengths(self, box) -> None:
        """How long the bars of the beams are, over what the code asks."""
        size, code_, no = self._beam_size, tr("of the code"), tr("no")
        rows = self.rows(box, tr("Top reinforcement"))
        for n, name in enumerate((tr("First layer, past the support"), tr(
                "Second layer, past the support"), tr(
                    "Other layers, past the support"))):
            size(rows, name, "past", 100, 100.0, " % L", code_, n)
        size(rows, tr("Alike at both sides of a support, when they differ by "
                      "no more than"), "over", 100, 100.0, " %", no)
        size(rows, tr("Of two supports one bar, when together they pass"),
             "join", 100, 100.0, " % L", no)
        size(rows, tr("Top hooks down the whole height, up to"), "down", 300,
             100.0, " cm", no)
        rows = self.rows(box, tr("Bottom reinforcement"))
        for n, name in enumerate((tr("First layer, along the span"), tr(
                "Other layers, along the span"))):
            size(rows, name, "under", 100, 100.0, " % L", code_, n)
        rows = self.rows(box, tr("Held in the concrete"))
        size(rows, tr("Anchorage, at the least"), "hold", 300, 100.0, " cm",
             code_, whose=f"{tr('Your choice')} · NBR 6118:2023, 9.4.2.5")
        size(rows, tr("Held from the near face in columns wider than"),
             "inside", 300, 100.0, " cm", no)
        size(rows, tr("Whole lengths by steps of"), "step", 100, 100.0, " cm",
             no)
        rows = self.rows(box, tr("Stretches of stirrups"))
        size(rows, tr("Those closer together, no shorter than"), "run_part",
             50, 100.0, " % L", no)
        size(rows, tr("The middle one, no shorter than"), "run_middle", 100,
             100.0, " % L", no)

    def skin(self, box) -> None:
        now, rows = self.criteria["beam"]["skin"], self.rows(box)
        for key, name, most, suffix, places in (
                ("from", tr("In beams higher than"), 60, " cm", 0),
                ("apart", tr("Skin bars no farther apart than"), 20, " cm", 0),
                ("least", tr("Skin steel of a face, at the least, of the "
                             "section"), 1, " %", 2)):
            self.line(rows, name, self.number(
                now[key] * 100, lambda v, key=key: self.change(beam={
                    "skin": {**now, key: v / 100}}), 0, most, suffix, places,
                name, tr("of the code")),
                f"{tr('Your choice')} · NBR 6118:2023, 17.3.5.2.3")

    def mixes(self, box) -> None:
        c, k = self.criteria, self.criteria["beam"]
        mains = [d for _s, d in c.bars("beam_main")]
        for key, head, use in (
                ("with_low", tr("Bottom bar from end to end"), "beam_main"),
                ("with_top", tr("Top bar from end to end"), "beam_hanger")):
            own = k[key]
            bases = sorted({*mains, *(d for _s, d in c.bars(use))})
            grid = self.grid(box, [head, *(tr("{d} reinforces it", d="ø "
                                              + localized(f"{d * 1000:g}"))
                                           for d in mains)], (0,))
            for d in bases:
                name = f"{d * 1000:g}"
                on = own.get(name) or mains

                def put(other, yes, name=name, on=on, key=key, own=own):
                    new = sorted({v for v in on if v != other} | (
                        {other} if yes else set()))
                    self.change(beam={key: {
                        **{a: b for a, b in own.items() if a != name},
                        **({name: new} if new and new != mains else {})}})
                self.line(grid, bar_text("", d), *(self.tick(
                    other in on, lambda yes, other=other, put=put: put(
                        other, yes), "", f"{head} {name} · {other * 1000:g}")
                    for other in mains))

    def columns(self, box) -> None:
        """What the bars of the columns keep to over the code."""
        c, k = self.criteria, self.criteria["column"]
        table = self.grid(box, [tr("Bars of the columns"), tr("Value"), tr(
            "Whose")], (0, 2))
        yours, given = tr("Your choice"), "NBR 6118:2023, "

        def put(part, key, unit):
            """A field of a part of them, or of them all."""
            return lambda v: self.change(column={part: {
                **k[part], key: v / unit}} if part else {key: v / unit})

        def size(text, key, most, clause, part="", unit=100.0, suffix=" cm",
                 places=1, none=tr("of the code")) -> None:
            self.line(table, text, self.number(
                (k[part] if part else k)[key] * unit, put(part, key, unit),
                0.0, most, suffix, places, text, none), f"{yours}" + (
                    f" · {given}{clause}" if clause else ""))

        def tick(text, key, clause, part="") -> None:
            self.line(table, text, self.check(
                (k[part] if part else k)[key], lambda on: self.change(
                    column={part: {**k[part], key: on}} if part
                    else {key: on}), "", text), f"{yours}" + (
                        f" · {given}{clause}" if clause else ""))
        size(tr("Clear between the main bars, at the least"), "gap", 15,
             "18.4.2.2")
        size(tr("From bar to bar, at the most"), "apart", 40, "18.4.2.2")
        size(tr("Side from which a face has bars between its corners"),
             "face", 200, "")
        size(tr("Steel of the section, at the least"), "least", 4,
             "17.3.5.3.1", unit=100.0, suffix=" %", places=2)
        size(tr("Steel of the section with its laps, at the most"), "most", 8,
             "17.3.5.3.2", suffix=" %", places=2)
        size(tr("The same bars on the four faces, for so much more steel"),
             "even", 50, "", suffix=" %", places=0, none=tr("no"))
        tick(tr("Below, bars no thinner than those of the lift above"),
             "thick", "")
        tick(tr("Below, no fewer bars than in the lift above"), "many", "")
        tick(tr("Laps shortened by the steel there is to spare"), "short",
             "9.5.2.3")
        size(tr("Longest upright bar"), "long", 15, "", unit=1.0,
             suffix=" m", places=2, none=tr("as it is bought"))
        size(tr("Two lifts with the same bars and no lap, when together no "
                "higher than"), "join", 12, "", unit=1.0, suffix=" m",
             places=2, none=tr("no"))
        tick(tr("The bars of the column begin in the foundation, with no "
                "lap at its foot"), "whole", "", "starter")
        ties = k["ties"]

        def tie(key):
            return lambda v: self.change(column={"ties": {**ties, key: v}})
        for key, text, kinds in (
                ("form", tr("The ties"), column_ties.FORMS),
                ("each", tr("Bars that are tied"), column_ties.EACH)):
            self.line(table, text, self.choice(ties[key], [
                (v, tr(words)) for v, words in kinds.items()], tie(key),
                text), f"{yours} · {given}18.2.4")
        size(tr("From a bar that is not tied to one that is, at the most"),
             "free", 40, "18.2.4", "ties", none=tr("any"))
        tick(tr("Two stirrups that lap, in sections over 2 to 1 of 40 to "
                "150 cm"), "over", "", "ties")
        tick(tr("Closed stirrups inside, round up to three bars"), "loops",
             "18.2.4", "ties")
        tick(tr("A diamond, in sections of 40 to 120 cm that are nearly "
                "square"), "diamond", "18.2.4", "ties")
        size(tr("Stirrups nearer to one another at the ends, along"), "long",
             200, "", "dense", places=0, none=tr("no"))
        size(tr("There, every"), "apart", 20, "18.4.3", "dense", places=0,
             none=tr("no"))
        size(tr("Points of a concrete wall whose bars have to do, at the "
                "least"), "walls", 100, "", suffix=" %", places=0)
        size(tr("Bend of the starter bars in the foundation"), "bend", 100,
             "9.4.2", "starter")
        start = k["starter"]

        def starter(key):
            return lambda v: self.change(column={"starter": {**start, key: v}})
        name = tr("Stirrups of the starter bars in the foundation")
        self.line(table, name, self.choice(start["hoops"], [
            (v, tr(words)) for v, words in calc_criteria.HOOPS.items()],
            starter("hoops"), name), yours)
        if start["hoops"] == "own":
            self.line(table, tr("Those stirrups"), self.row(self.choice(
                start["d"], [(d, bar_text("", d)) for d in (
                    .005, .0063, .008, .010)], starter("d"), tr(
                        "Those stirrups")), self.number(
                    start["apart"] * 100, lambda v: starter("apart")(v / 100),
                    5, 30, " cm", 0, tr("Every"))), yours)
        tick(tr("Below, no less steel than in the lift above"), "area", "")
        name = tr("Those go on from")
        self.line(table, name, self.choice(k["since"], [
            (1, tr("the lift under the last one, down")), (2, tr(
                "the second under the last one, down"))], put(
                    "", "since", 1), name), yours)
        self.way(table, tr("By the bar at the corners"), "", "corners")
        self.way(table, tr("Limits of the ties"), "", "tie_limits")

    def tie_limits(self, box) -> None:
        """For which sections each way to tie is, and how it is laid."""
        ties = self.criteria["column"]["ties"]
        for kind, head, fields in (
                ("over", tr("Two stirrups that lap"), (
                    ("ratio", tr("Long side over the short one, at the "
                                 "least"), 1, 10, "", 2),
                    ("from", tr("Long side, from"), 100, 400, " cm", 0),
                    ("to", tr("Long side, up to"), 100, 400, " cm", 0),
                    ("long", tr("Side of a stirrup, at the most"), 100, 400,
                     " cm", 0),
                    ("least", tr("They lap, at the least"), 100, 200, " cm",
                     0),
                    ("most", tr("They lap, at the most"), 100, 200, " cm", 0),
                    ("part", tr("They lap, at the most, of the whole"), 100,
                     100, " %", 1))),
                ("loops", tr("Closed stirrups inside"), (
                    ("side", tr("Their side, at the least"), 100, 100, " cm",
                     0),
                    ("bars", tr("Bars in each, at the most"), 1, 9, "", 0))),
                ("diamond", tr("A diamond"), (
                    ("ratio", tr("Long side over the short one, at the "
                                 "most"), 1, 5, "", 2),
                    ("from", tr("Short side, from"), 100, 400, " cm", 0),
                    ("to", tr("Long side, up to"), 100, 400, " cm", 0)))):
            now, rows = column_ties.limits(ties, kind), self.rows(box, head)
            own = (ties.get("limits") or {}).get(kind, {})
            for key, text, unit, most, suffix, places in fields:
                self.line(rows, text, self.number(
                    now[key] * unit, lambda v, kind=kind, key=key, own=own,
                    unit=unit: self.change(column={"ties": {
                        **ties, "limits": {**(ties.get("limits") or {}), kind:
                                           {**own, key: v / unit}}}}),
                    0, most, suffix, places, f"{head} · {text}"),
                    tr("Your choice"))

    def corners(self, box) -> None:
        c, k = self.criteria, self.criteria["column"]
        mains = [d for _s, d in c.bars("column_main")]
        for shape, head in (("sizes", tr("Bar at the corners")), (
                "round", tr("Bar of round columns"))):
            own = k[shape]
            faces = mains if shape == "sizes" else []
            grid = self.grid(box, [head, *(tr("{d} between", d="ø " + localized(
                f"{d * 1000:g}")) for d in faces), tr("Stirrups every"),
                tr("Least side"), tr("Greatest side")], (0,))
            for d in dict.fromkeys(mains):
                name = f"{d * 1000:g}"
                row = own.get(name) or {}

                def keep(change, name=name, row=row, shape=shape, own=own):
                    kept = {a: b for a, b in {**row, **change}.items() if b}
                    self.change(column={shape: {
                        **{a: b for a, b in own.items() if a != name},
                        **({name: kept} if kept else {})}})
                cells = []
                for other in faces:
                    if other > d + 1e-6:
                        cells.append("—")
                        continue
                    on = row.get("faces") or [d]
                    cells.append(self.tick(
                        other in on, lambda yes, other=other, on=on, d=d,
                        keep=keep: keep({"faces": [] if (new := sorted({
                            v for v in on if v != other} | (
                                {other} if yes else set()))) in ([], [d])
                                else new}), "",
                        f"{bar_text('', d)} · {bar_text('', other)}"))
                for key, most, none in (("apart", 20, tr("of the code")), (
                        "from", 500, tr("any")), ("to", 500, tr("any"))):
                    cells.append(self.number(
                        (row.get(key) or 0.0) * 100, lambda v, key=key, keep=
                        keep: keep({key: v / 100}), 0, most, " cm", 1,
                        f"{head} {name} · {key}", none))
                self.line(grid, bar_text("", d), *cells)
        self.hint(box, tr("With thinner bars ticked between the corners the "
                          "program tries them too and takes what costs "
                          "less."))

    def footings(self, box) -> None:
        """How the footings are made, over what the code asks."""
        k = self.criteria["footing"]
        table = self.grid(box, [tr("Footings"), tr("Value"), tr("Whose")],
                          (0, 2))

        def put(key, unit=1.0):
            return lambda v: self.change(footing={key: v / unit if unit
                                                  != 1.0 else v})

        def tick(text, key, clause) -> None:
            self.line(table, text, self.check(k[key], put(key), "", text),
                      clause)
        tick(tr("Of plain concrete, with no bars"), "plain",
             "NBR 6118:2023, 24 · NBR 6122:2022, 7.8.2")
        name = tr("Ends of the bottom bars")
        kind = "whole" if k["bend"] < 0 else "none" if k["bend"] == 0 \
            else "own"
        self.line(table, name, self.choice(kind, [
            ("whole", tr("bent up the whole side")), ("none", tr(
                "straight")), ("own", tr("bent by so much"))],
            lambda v: self.change(footing={"bend": {
                "whole": -1.0, "none": 0.0, "own": .15}[v]}), name),
            "22.6.4.1.1")
        if kind == "own":
            name = tr("Their bend")
            self.line(table, name, self.number(
                k["bend"] * 100, put("bend", 100.0), 1, 200, " cm", 0, name),
                "")
        tick(tr("A mesh on top in all of them"), "top", "")
        tick(tr("Bars round their sides in all of them"), "belt", "")
        tick(tr("Strap beams with their bars cut where the moment has fallen, "
                "a tie from there on"), "halves", "18.3.2.3.1")
        for text, key, low, high, unit, suffix, where in (
                (tr("Least side of a footing"), "side", 60, 500, 100.0,
                 " cm", "NBR 6122:2022, 7.7.1"), (
                     tr("Sharpest corner of one of a free outline"), "corner",
                     30, 90, 1.0, "°", "")):
            self.line(table, text, self.number(
                k[key] * unit, put(key, unit), low, high, suffix, 0, text),
                where)
        self.hint(box, tr("What one footing has of its own is said in "
                          "Foundations, Walls and Stairs."))

    # ---- steel --------------------------------------------------------------------
    def metal(self, box) -> None:
        c, m = self.criteria, self.criteria["metal"]
        table = self.grid(box, [tr("Of the steel structure"), tr("Value"), tr(
            "Whose")], (0, 2))
        yours, given = tr("Your choice"), "NBR 8800:2024, "
        for text, value, where in (
                (tr("Steel, when it yields, γa1"), number_text(1.10), "4.9.2"),
                (tr("Steel, when it breaks, γa2"), number_text(1.35),
                 "4.9.2")):
            self.line(table, text, value, given + where)
        name = tr("Steel of the profiles")
        self.line(table, name, self.choice(c["steel"], [
            (k, f"{k} · fy {fy}, fu {fu} MPa")
            for k, (fy, fu) in c.steels().items()],
            lambda v: self.change(steel=v), name),
            f"{yours} · {given}{tr('Annex')} A")
        name = tr("The slab is fixed to the beams and holds them sideways")
        self.line(table, name, self.check(
            m["slab_holds"], lambda on: self.change(metal={
                "slab_holds": on}), "", name),
            tr("With connectors, or the flange within the concrete"))
        name = tr("Steel of the profiles bent from a sheet")
        self.line(table, name, self.choice(m["cold"], [
            (k, f"{k} · fy {fy}, fu {fu} MPa")
            for k, (fy, fu) in c.steels(True).items()],
            lambda v: self.change(metal={"cold": v}), name),
            f"{yours} · NBR 14762:2010, {tr('Table')} 1")
        name = tr("The roof, screwed to the purlins, holds their top flange")
        self.line(table, name, self.check(
            m["tiles_hold"], lambda on: self.change(metal={
                "tiles_hold": on}), "", name),
            f"{yours} · NBR 14762:2010, {tr('Annex')} F")
        name = tr("Look at how the floors move under who walks")
        self.line(table, name, self.check(
            m["walk"], lambda on: self.change(metal={"walk": on}), "", name),
            f"{yours} · {given}{tr('Annex')} I")
        if m["walk"]:
            name = tr("What ceilings and partitions damp")
            self.line(table, name, self.number(
                m["damps"] * 100, lambda v: self.change(metal={
                    "damps": v / 100}), 0, 6, " %", 1, name, tr("none")),
                tr("Ceilings and ducts 1 %, partitions up to the ceiling 2 "
                   "to 5 %") + f" · {given}{tr('Table')} I.2")
        self.hint(box, tr("The roof holds the purlins when it is of steel "
                          "tiles of 0.45 mm, 25 mm high at the least, with "
                          "screws of 5.5 mm and washers every 300 mm at the "
                          "most (NBR 14762:2010, Annex F)."))
        self.way(table, tr("Steel deck"), "", "deck")
        self.way(table, tr("Steels of your own"), tr(
            "{n} of them", n=len(c["steels"])) if c["steels"] else tr(
                "none"), "steels")

    def steels(self, box) -> None:
        """The steels that are in no list."""
        own = self.criteria["steels"]
        table = self.grid(box, [tr("Name"), tr("Yields at, fy"), tr(
            "Breaks at, fu"), tr("What for"), ""])

        def put(name, **new) -> None:
            self.change(steels={name: {**own[name], **new}})
        for name, s in own.items():
            self.line(table, self.edit(name, lambda v, name=name, s=s:
                                       self.change(steels={name: None, v: s})
                                       if v and v not in own else self.later(),
                                       tr("Name")), *(self.number(
                s[key], lambda v, name=name, key=key: put(name, **{key: v}),
                1, 900, " MPa", 0, f"{name} · {key}") for key in (
                    "fy", "fu")), self.choice(bool(s.get("bent")), [
                        (False, tr("rolled and welded")), (True, tr(
                            "bent from a sheet"))], lambda v, name=name: put(
                                name, bent=v), f"{name} · {tr('What for')}"),
                self.small("delete", tr("Remove"), lambda name=name:
                           self.change(steels={name: None})))

        def add() -> None:
            n = next(k for k in range(1, 99) if tr("Steel {n}", n=k)
                     not in own)
            self.change(steels={tr("Steel {n}", n=n): {
                "fy": 250, "fu": 400, "bent": False}})
        box.addWidget(self.row(self.button(tr("Add a steel"), add), None))
        self.hint(box, tr("It yields at 450 MPa at the most and breaks at no "
                          "less than 1.15 times that (NBR 8800:2024, 4.6.2.2.1), "
                          "or 1.08 times when it is bent from a sheet "
                          "(NBR 14762:2010, 4.1.1)."))

    def deck(self, box) -> None:
        m = self.criteria["metal"]
        self.hint(box, tr("Of the slabs on a steel deck, from the table of "
                          "the maker (NBR 8800, Annex N). Without the "
                          "constants of its tests, whether the sheet slides "
                          "is not verified."))
        deck = m["deck"]
        table = self.grid(box, [tr("Steel deck"), tr("Value"), ""], (0, 2))
        for key, text, k, most, unit, places, none in (
                ("fy", tr("Steel of the sheet, fy"), 1, 600, " MPa", 0, ""),
                ("area", tr("Its area on a metre"), 1e4, 50, " cm²/m", 2,
                 tr("by its shape")),
                ("m", tr("m, of its tests"), 1, 1000, " MPa", 3,
                 tr("not given")),
                ("k", tr("k, of its tests"), 1, 10, " MPa", 4,
                 tr("not given")),
                ("gamma", tr("Their coefficient"), 1, 2, "", 2, "")):
            self.line(table, text, self.number(
                deck[key] * k, lambda v, key=key, k=k: self.change(metal={
                    "deck": {**deck, key: v / k}}), 0, most, unit, places,
                text, none), "")

    # ---- wind and loads -------------------------------------------------------------
    def wind_page(self, box) -> None:
        if not self.ready(box):
            return
        self._form(self.rows(box))
        rows = self.rows(box, tr("What comes of it"))
        self.way_out(rows, tr("Forces on each floor, walls and roofs"),
                     WindDialog)

    def quake_page(self, box) -> None:
        """What is said of earthquakes, and what comes of it."""
        q = calc_quake.said(self._scene)

        def put(key):
            return lambda v: self._say_quake(**{key: v})
        rows, given = self.rows(box), "NBR 15421:2023, "
        name = tr("Acceleration of the place, ag")
        self.line(rows, name, self.number(
            q["ag"], put("ag"), 0, .15, " g", 3, name, tr("no earthquake")),
            f"{nbr15421.zone_words(q['ag'])} · {given}6.1" if q["ag"]
            else f"{given}6.1")
        self.way(rows, tr("Seismic zones"), "", "zones")
        if not q["ag"]:
            return
        name = tr("Ground")
        self.line(rows, name, self.choice(q["ground"], [
            (k, tr(v)) for k, v in nbr15421.GROUNDS.items()], put("ground"),
            name), f"{given}{tr('Table')} 2")
        name = tr("Category of use")
        self.line(rows, name, self.choice(q["use"], [
            (k, f"{tr(v[0])} · I = {number_text(v[1])}")
            for k, v in nbr15421.USES.items()], put("use"), name),
            f"{given}{tr('Table')} 4")
        for axis in (0, 1):
            name = tr("What resists along {axis}", axis="XY"[axis])
            self.line(rows, name, self.choice(q["system"][axis], [
                ("", tr("by the model")), *((k, tr(v[0])) for k, v in
                                            nbr15421.SYSTEMS.items())],
                lambda v, axis=axis: self._say_quake(system=[
                    v if k == axis else w for k, w in enumerate(
                        q["system"])]), name), f"{given}{tr('Table')} 6")
        for axis in (0, 1):
            name = tr("Period along {axis}", axis="XY"[axis])
            self.line(rows, name, self.number(
                q["period"][axis], lambda v, axis=axis: self._say_quake(
                    period=[v if k == axis else w for k, w in enumerate(
                        q["period"])]), 0, 10, " s", 3, name,
                tr("of the code")), f"{given}9.2 · " + tr(
                    "counts up to Cup·Ta"))
        rows = self.rows(box, tr("How it is worked out"))
        for key, name, where in (
                ("upright", tr("Vertical earthquake in every piece"), "8.4"),
                ("both", tr("30 % across along with each way"), "8.5"),
                ("use_too", tr("Loads of use along with it, by ψ2"),
                 "5.4 · NBR 8681:2003, " + tr("Table") + " 6"),
                ("under", tr("Floors under the ground count"), "9.3")):
            self.line(rows, name, self.check(q[key], put(key), "", name),
                      given + where)
        name = tr("Part of the loads of storage that weighs")
        self.line(rows, name, self.number(
            q["stored"] * 100, lambda v: self._say_quake(stored=v / 100), 25,
            100, " %", 0, name), f"{given}8.7.2")
        name = tr("Accidental twist multiplied by, Ax")
        self.line(rows, name, self.number(
            q["turns"], put("turns"), 1, 3, "", 2, name), f"{given}9.4.2")
        if not self.ready(box):
            return
        rep = self.structure.wind.quake
        for line in calc_quake.told(rep):
            self.hint(box, line)
        if rep is not None and rep.floors:
            table = self.grid(box, [tr("Storey"), "z (m)", tr("Weight of it")
                                    + " (kN)", "Fx (kN)", "Fy (kN)"])
            for f in reversed(rep.floors):
                self.line(table, f.name, number_text(f.z), number_text(
                    f.weight, 0), *(number_text(v, 1) for v in f.force))

    def _say_quake(self, **change) -> None:
        try:
            self.apply(calc_quake.keep(self._scene, **change))
        except calc_quake.Refused as why:
            self.wrong.setText(str(why))
            self.later()

    def zones(self, box) -> None:
        table = self.grid(box, [tr("Seismic zone"), "ag", tr("Category"), tr(
            "What is asked for")], (3,))
        for zone, ag, kind, words in (
                ("0", "0.025 g", "A", tr("nothing is asked for")),
                ("1", "0.025 – 0.05 g", "A", tr(
                    "1 % of the weight of each floor along each way")),
                ("2", "0.05 – 0.10 g", "B", tr("section 9, 10 or 11")),
                ("3", "0.10 – 0.15 g", "C", tr("section 9, 10 or 11")),
                ("4", "0.15 g", "C", tr("section 9, 10 or 11"))):
            self.line(table, zone, localized(ag), kind, words)
        self.hint(box, tr("The acceleration of the place is read on the map "
                          "of the code, NBR 15421:2023, Figure 1, between "
                          "its curves."))

    def way_out(self, rows, name: str, kind) -> None:
        """A line that opens another window."""
        rows.add(Row(name, tr("Open"), "", lambda: opened(
            self._window, kind)))

    def loads(self, box) -> None:
        rows = self.rows(box)
        self.way_out(rows, tr("Loads of the storeys, slabs and walls"),
                     LoadsDialog)
        self.way(rows, tr("Temperature and supports"), "", "imposed")
        rows = self.rows(box, tr("Combinations"))
        self.way(rows, tr("Factors"), "", "factors")
        self.way(rows, tr("Combinations for concrete"), "NBR 6118:2023",
                 "sum_concrete")
        self.way(rows, tr("Combinations for steel"), "NBR 8800:2024",
                 "sum_steel")

    # ---- fire ---------------------------------------------------------------------
    def fire(self, box) -> None:
        f = self.criteria["fire"]
        self.hint(box, tr(
            "How long each piece has to stand comes from the technical "
            "instruction of the fire brigade of the state, or from NBR 14432, "
            "by the use and the height of the building. The concrete is "
            "verified by NBR 15200:2024 and the steel by NBR 14323:2013."))
        table = self.grid(box, [tr("In a fire"), tr("Value"), tr("Whose")],
                          (0, 2))
        yours, given = tr("Your choice"), "NBR 15200:2024, "

        def put(key):
            return lambda v: self.change(fire={key: v})
        times = [(t, f"{t} min") for t in (30, 60, 90, 120, 180)]
        name = tr("Time it has to stand (TRRF)")
        self.line(table, name, self.choice(f["time"], [
            (None, tr("Choose…")), (0, tr("exempt")), *times], put("time"),
            name), f"{yours} · NBR 14432")
        name = tr("Of the storeys under the ground")
        self.line(table, name, self.choice(f["below"], [
            (None, tr("the same")), (0, tr("exempt")), *times], put("below"),
            name), f"{yours} · NBR 14432")
        name = tr("The floors keep the fire in one storey")
        self.line(table, name, self.check(f["parts"], put("parts"), "", name),
                  f"{yours} · {given}8.2.3, 8.3.2")
        for kind, name in (("beam", tr("Plaster on the beams")),
                           ("column", tr("Plaster on the columns")),
                           ("slab", tr("Plaster under the slabs"))):
            self.line(table, name, self.number(
                f["plaster"][kind] * 1000, lambda v, k=kind: self.change(
                    fire={"plaster": {**f["plaster"], k: v / 1000}}), 0, 50,
                " mm", 0, name, tr("none")), f"{yours} · {given}8.2.1")
        name = tr("What the plaster is of")
        self.line(table, name, self.choice(f["mortar"], [
            (k, tr(words)) for k, words in calc_criteria.MORTARS.items()],
            put("mortar"), name), f"{yours} · {given}8.2.1")
        name = tr("Laid on the slabs, of cement")
        self.line(table, name, self.number(
            f["floor"] * 1000, lambda v: self.change(fire={
                "floor": v / 1000}), 0, 100, " mm", 0, name, tr("none")),
            tr("It counts for the thickness that keeps the fire below, not "
               "of a flat slab"))
        self.way(table, tr("Protection of the steel"), tr(
            calc_criteria.SHIELDS[f["steel"]["kind"]]), "shield")

    def shield(self, box) -> None:
        """What protects the steel, by the tests of its maker."""
        s = self.criteria["fire"]["steel"]
        self.hint(box, tr(
            "Each bar of steel gets the thickness it needs, and no heavier "
            "profile. What the protection is like comes from the tests of its "
            "maker, which the code asks for."))
        table = self.grid(box, [tr("Steel in a fire"), tr("Value"), tr(
            "Whose")], (0, 2))
        given = tr("Tests of its maker") + " · NBR 14323:2013, 5.4"

        def put(key, k=1.0):
            return lambda v: self.change(fire={"steel": {**s, key: v / k
                                               if k != 1.0 else v}})
        name = tr("What protects it")
        self.line(table, name, self.choice(s["kind"], [
            (k, tr(words)) for k, words in calc_criteria.SHIELDS.items()],
            put("kind"), name), tr("Your choice"))
        if not s["kind"]:
            return
        name = tr("Its name")
        self.line(table, name, self.edit(s["name"], put("name"), name), tr(
            "Your choice"))
        if s["kind"] == "paint":
            self.hint(box, tr(
                "The code does not work out a paint (8.5.1.2.6): each bar "
                "says what to look for in the table of its maker."))
            return
        for key, name, most, unit, places in (
                ("k", tr("How it conducts, λ"), 2, " W/m°C", 3),
                ("c", tr("Its specific heat"), 5000, " J/kg°C", 0),
                ("rho", tr("Its weight"), 3000, " kg/m³", 0)):
            self.line(table, name, self.number(
                s[key], put(key), 0, most, unit, places, name, tr(
                    "not given")), given)
        name = tr("The least it is put")
        self.line(table, name, self.number(
            s["least"] * 1000, put("least", 1000.0), 0, 100, " mm", 0, name,
            tr("what each bar needs")), tr("Your choice"))

    # ---- the calculation --------------------------------------------------------------
    def design(self, box) -> None:
        c, d = self.criteria, self.criteria["design"]
        table = self.grid(box, [tr("How it is designed"), tr("Value"), tr(
            "Whose")], (0, 2))
        yours, given = tr("Your choice"), "NBR 6118:2023, "

        def of(key, k=1.0):
            return lambda v: self.change(design={key: v / k})
        name = tr("Class of consequence")
        self.line(table, name, self.choice(c["consequence"], [
            (0, tr("Choose…")), *((k, tr(words)) for k, words in
                                  calc_criteria.CLASSES.items())],
            lambda v: self.change(consequence=v), name),
            f"{yours} · NBR 6118:2023, Em. 1, {tr('Table')} 5.1")
        name = tr("Shear of the beams")
        self.line(table, name, self.choice(d["model"], [
            (1, tr("model I, struts at 45°")), (2, tr("model II"))],
            of("model"), name), f"{yours} · {given}17.4.2.2, 17.4.2.3")
        if d["model"] == 2:
            name = tr("Angle of the struts")
            self.line(table, name, self.number(
                d["angle"], of("angle"), 30, 45, "°", 0, name),
                f"{yours} · {given}17.4.2.3")
        for key, name, clause in (
                ("near", tr("Shear near the columns taken d/2 from their "
                            "face"), "17.4.1.2.1"),
                ("flange", tr("The slab works with the beam, as its flange"),
                 "14.6.2.2"),
                ("walls", tr("The beams carry walls: l/500 and 10 mm"),
                 f"{tr('Table')} 13.3")):
            self.line(table, name, self.check(d[key], of(key), "", name),
                      f"{yours} · {given}{clause}")
        name = tr("Part of the moments over the supports that is kept")
        self.line(table, name, self.number(
            d["redistribute"] * 100, of("redistribute", 100), 75, 100, " %", 0,
            name), f"{yours} · {given}14.6.4.3")
        name = tr("Torsion left out, of what the struts take")
        self.line(table, name, self.number(
            d["no_torsion"] * 100, of("no_torsion", 100), 0, 15, " %", 0, name,
            tr("none")), f"{yours} · {given}17.5.1.2")
        name = tr("Steel of a beam accepted short")
        self.line(table, name, self.number(
            d["short"] * 100, of("short", 100), 0, 5, " %", 0, name,
            tr("none")), f"{yours}")
        name = tr("Age at which the loads come on, months")
        self.line(table, name, self.number(
            d["loaded"], of("loaded"), .5, 70, "", 1, name),
            f"{yours} · {given}17.3.2.1.2")
        name = tr("Widest crack of what holds water")
        self.line(table, name, self.number(
            c["tight"] * 1000, lambda v: self.change(tight=v / 1000), 0, .4,
            " mm", 2, name, tr("not said")), f"{yours} · {given}13.4.3")
        name = tr("Widest crack, at the most")
        self.line(table, name, self.number(
            d["crack"] * 1000, of("crack", 1000), 0, .4, " mm", 2, name,
            tr("of the class")), f"{yours} · {given}{tr('Table')} 13.4")
        name = tr("Second order of the columns")
        self.line(table, name, self.choice(d["second"], [
            ("curvature", tr("approximate curvature")),
            ("stiffness", tr("approximate stiffness κ"))], of("second"), name),
            f"{yours} · {given}15.8.3.3")
        given = "NBR 6118:2023, "
        yours = tr("Your choice")
        self.line(table, tr("Stiffness of the beams in torsion"), self.choice(
            c["torsion"], [(.15, "15 %"), (0.0, "0 %")],
            lambda v: self.change(torsion=v),
            tr("Stiffness of the beams in torsion")),
            f"{yours} · {given}14.6.6.2")
        self.line(table, tr("How the work goes up"), self.choice(
            c["built"], [(k, tr(v)) for k, v in calc_criteria.BUILT.items()],
            lambda v: self.change(built=v), tr("How the work goes up")),
            f"{yours} · {given}11.4.1.4")
        self.line(table, tr("How much of the strength to use"), self.number(
            c["target"] * 100, lambda v: self.change(target=v / 100), 70.0,
            100.0, " %", 0, tr("How much of the strength to use")), yours)
        self.line(table, tr("Lean concrete under the foundations"),
                  self.number(c["blinding"] * 100, lambda v: self.change(
                      blinding=v / 100), 5.0, 20.0, " cm", 0, tr(
                          "Lean concrete under the foundations")),
                  f"{yours} · NBR 6122:2022, 7.7.3")
        for key, name in (("twist", tr("Stiffness of the columns in "
                                       "torsion")), ("head", tr(
                "Top of the last column of each stack, held by its floor"))):
            self.line(table, name, self.number(
                c[key] * 100, lambda v, key=key: self.change(**{key: v / 100}),
                1, 100, " %", 0, name), yours)
        self.way(table, tr("Out of plumb and second order"), "", "plumb")
        self.way(table, tr("Buckling lengths of the columns"), "", "betas")
        self.way(table, tr("Forces multiplied by"), "", "margins")

    def betas(self, box) -> None:
        """What the lengths of the columns that have none of their own are
        multiplied by."""
        b, table = self.criteria["beta"], self.grid(box, [
            tr("Structural columns"), "βx", "βy"])
        for kind, name in (("concrete", tr("Of concrete, and composite")),
                           ("steel", tr("Of steel"))):
            self.line(table, name, *(self.number(
                b[kind][k], lambda v, k=k, kind=kind: self.change(beta={
                    kind: [v if j == k else q for j, q in enumerate(
                        self.criteria["beta"][kind])]}), 0, 10, "", 3,
                f"{name} · β{'xy'[k]}", tr("by the model"))
                for k in range(2)))
        self.hint(box, tr("βx across the width of the section, βy across its "
                          "depth. Without them each length is found by what "
                          "holds the column (NBR 6118:2023, 15.6; "
                          "NBR 8800:2024, 4.10). A column may have its own in "
                          "its window."))

    def margins(self, box) -> None:
        c = self.criteria
        table = self.rows(box)
        for kind, name in (
                ("beam", tr("Forces of the beams multiplied by")),
                ("column", tr("Forces of the columns multiplied by")),
                ("slab", tr("Forces of the slabs multiplied by")),
                ("foundation", tr("Forces of the foundations multiplied "
                                  "by"))):
            self.line(table, name, self.number(
                c["margin"][kind], lambda v, k=kind: self.change(
                    margin={k: v}), 1, 2, "", 2, name), tr(
                        "Margin of the engineer; 1 is the code"))

    # ---- the ground -----------------------------------------------------------------
    def soil(self, box) -> None:
        known = calc_criteria.soil(self._scene)
        self.hint(box, tr("From the report of the soundings, by its engineer. "
                          "The program never supposes them: without them the "
                          "foundations stay not verified."))
        table = self.grid(box, [tr("Foundation soil"), tr("Value"), tr("What it is")],
                          (0, 2))
        for key, text, unit, places, most, what in (
                ("pressure", tr("Admissible pressure"), " kN/m²", 0, 5000.0,
                 tr("what the soil takes under the footings")),
                ("depth", tr("Depth of the bearing level"), " m", 2, 50.0,
                 tr("from the ground down to the bottom of the footings")),
                ("spring", tr("Coefficient of the ground"), " kN/m³", 0, 1e6,
                 tr("vertical spring, for rafts and beams on the ground")),
                ("friction", tr("Friction under the footings"), "", 2, 1.0,
                 tr("tangent of the angle between the concrete and the "
                    "ground, against sliding")),
                ("weight", tr("Weight of the earth"), " kN/m³", 1, 30.0,
                 tr("of what is against the retaining walls")),
                ("angle", tr("Friction of the earth"), "°", 1, 50.0,
                 tr("its own angle, for what it pushes the walls with")),
                ("shock", tr("Admissible pressure in an earthquake"),
                 " kN/m²", 0, 5000.0, tr("when the report gives another; the "
                                         "code gives none")),
                ("grip", tr("Adhesion under the footings"), " kN/m²", 1,
                 500.0, tr("what it holds the concrete by, against "
                           "sliding"))):
            self.line(table, text, self.number(
                known.get(key, 0.0), lambda v, key=key: self.apply(
                    calc_criteria.keep_values(self._scene, "soil",
                                              **{key: v})),
                0.0, most, unit, places, text,
                tr("not given")), what)

        def keep(**change) -> None:
            self.apply(calc_criteria.keep_values(self._scene, "soil",
                                                 **change))
        text = tr("With the wind as the main action, the pressure by")
        self.line(table, text, self.number(
            known.get("gust", calc_footings.WIND), lambda v: keep(
                gust=None if v == calc_footings.WIND else v), 1.0, 1.30, "", 2,
            text), tr("1.15 at the most, 1.30 in sheds, towers, silos and "
                      "tanks up high (NBR 6122:2022, 6.3.2)"))
        water = known.get("water")
        text = tr("Depth of the water")
        self.line(table, text, self.row(self.check(
            water is not None, lambda on: keep(water=2.0 if on else None), tr(
                "there is water")), *((self.number(
                    water, lambda v: keep(water=v), 0.0, 50.0, " m", 2,
                    text),) if water is not None else ())), tr(
                        "from the ground down, 0 at the very surface; it "
                        "pushes the walls and raises the rafts"))
        text = tr("Ground round the piles")
        self.line(table, text, self.check(
            bool(known.get("sound")), lambda on: keep(sound=on or None), tr(
                "sound"), text), tr(
                    "it neither settles beside them, which would pull them "
                    "down, nor is so soft that it leaves them free"))
        self.way(table, tr("Piles"), "", "piles")

    def piles(self, box) -> None:
        """What the ground takes from each kind of pile of the document."""
        c, known = self.criteria, calc_criteria.soil(self._scene)
        self._cast(box, c)
        kinds = calc_footings.piles_in(self.link)
        if not kinds:
            self.hint(box, tr("The load each kind of pile takes is asked here "
                              "once there are piles in the model."))
            return
        old = calc_criteria.one_load(self._scene)
        if old:
            self.hint(box, tr("This project was made with one load for all "
                              "its piles, {n} kN, which counts for none now: "
                              "each kind has its own.", n=number_text(
                                  old.get("pile", 0.0), 0)))
            box.addWidget(self.row(self.button(
                tr("Give it to the kinds that have none"), lambda: self.apply(
                    calc_criteria.share_load(self._scene, [
                        p for p, _n in kinds]))), None))
        table = self.grid(box, [tr("Piles of the model"), tr("How many"), tr(
            "Load of a pile"), tr("Load of a pile with the wind"), tr(
                "Pull on a pile")], (0,))
        for pile, many in kinds:
            name = calc_footings.pile_name(pile)
            own = calc_criteria.of_pile(known, pile)
            most = own.get("pile", 0.0) * calc_footings.WIND

            def field(key, top, nothing, pile=pile, own=own, name=name):
                text = tr({"pile": "Load of a pile", "pull": "Pull on a pile",
                           "wind": "Load of a pile with the wind"}[key])
                return self.number(
                    min(own.get(key, 0.0), top), lambda v: self.apply(
                        calc_criteria.keep_pile(self._scene, pile,
                                                **{key: v})),
                    0.0, top, " kN", 0, f"{name} · {text}", nothing)
            self.line(table, name, str(many), field("pile", 1e5, tr(
                "not given")), field("wind", most, tr("{p} % more", p=15))
                if most else "—", field("pull", 1e5, tr("not given")))
        self.hint(box, tr("With the wind as the main action the ground may "
                          "take up to 15 % more (NBR 6122:2022, 6.3.2); the report "
                          "of the soundings may say less."))

    def _cast(self, box, c) -> None:
        self.hint(box, tr("Piles cast in the ground and caissons have "
                          "coefficients of their own (NBR 6122:2022, Table 4):"))
        piles = self.grid(box, [tr("Pile"), tr("Concrete"), "γc"])
        for kind, both in code.PILES.items():
            of = both[c["exposure"] > 2]
            self.line(piles, tr(PILES[kind]), *(
                (f"C{of[0]}", number_text(of[1], 1)) if of else (
                    tr("not in this class"), "—")))

    def prices(self, box) -> None:
        known = calc_criteria.prices(self._scene)
        self.hint(box, tr("Your prices, to compare solutions in money. "
                          "Without them the program compares in kilos and "
                          "hours."))
        table = self.grid(box, [tr("Item"), tr("Price")])
        for key, text, unit in (
                ("steel", tr("Steel, cut and bent"), " /kg"),
                ("concrete", tr("Concrete, in place"), " /m³"),
                ("formwork", tr("Formwork"), " /m²"),
                ("profile", tr("Steel profiles, in place"), " /kg"),
                ("labour", tr("Steel fixer"), " /h")):
            self.line(table, text, self.number(
                known.get(key, 0.0), lambda v, key=key: self.apply(
                    calc_criteria.keep_values(self._scene, "prices",
                                              **{key: v})),
                0.0, 1e5, unit, 2, text, tr("not given")))

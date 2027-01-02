# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of the Calculation tab: the criteria of the project, the bars
checked against the code, and the bars of one piece."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QLabel, QSplitter,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from core import (calc_criteria, calc_design, calc_footings, calc_memo,
                  calc_store, column_ties, rebar_check, rebar_code)
from core import nbr6118 as code
from core.bim_bars import bar_sets
from core.bim_members import GROUP
from core.calc_checks import FAIL, FORCE, PASS, RESULTS, UNVERIFIED
from core.i18n import tr
from core.units import localized
from views.engine_dialog import EngineDialog

#: The colour each result is written in.
COLORS = {FAIL: "#d64545", FORCE: "#c98a1b", UNVERIFIED: "#7d8794",
          PASS: "#2e9d62"}
CLASSES = {1: "I · rural or underwater", 2: "II · urban",
           3: "III · by the sea or industrial",
           4: "IV · splashed by the tide or industrial, harsh"}
ROCKS = {"basalt": "Basalt or diabase", "granite": "Granite or gneiss",
         "limestone": "Limestone", "sandstone": "Sandstone"}
PILES = {"auger": "Continuous flight auger", "bored_dry": "Bored, dry",
         "bored_fluid": "Bored in slurry", "strauss": "Strauss",
         "franki": "Franki", "caisson": "Caisson", "root": "Root pile",
         "micro": "Micropile", "hollow_auger": "Segmented hollow auger"}
LAYOUTS = {"Longitudinal": "Main bars", "Stirrups": "Stirrups",
           "Ties": "Ties", "Sides": "Skin bars",
           "SlabStraight": "Mesh of the slab", "SlabTrim": "Bars round holes"}
FACES = {"Top": "Top bars", "Bottom": "Bottom bars",
         "Perimeter": "Main bars"}


def number_text(value: float, places: int = 2) -> str:
    return localized(f"{value:.{places}f}")


def bar_text(steel: str, diameter: float) -> str:
    size = f"{diameter * 1000:.1f}".rstrip("0").rstrip(".")
    return f"ø {localized(size)} mm {steel}".strip()


class CalcDialog(EngineDialog):
    """A window that also reads what the document keeps of the design."""

    def _now(self) -> tuple | None:
        now, kept = super()._now(), self._scene.calc_results
        return now and (*now, json.dumps(
            self._scene.plugin_data.get(calc_store.KEY), sort_keys=True),
            kept and (kept.mark, id(kept)), id(self._scene.bim.working))

    def apply(self, command) -> bool:
        """``command`` done as one step to undo."""
        self.wrong.clear()
        if self._window.viewport.scene is not self._scene:
            self.wrong.setText(tr("This window is of another project: bring "
                                  "it to the front first"))
            return False
        done = self._window.run_bim(command)
        if not done:
            history = self._window.viewport.history
            self.wrong.setText(history.last_rejected or history.last_error)
        self.later()
        return done


def opened(window, kind, *args) -> CalcDialog:
    """The window of that kind of the document in front: the one there is
    already, or a new one."""
    for d in window.findChildren(kind):
        if d.isVisible() and d._scene is window.viewport.scene:
            d.raise_()
            d.activateWindow()
            return d
    made = kind(window, *args)
    made.show()
    return made


# ---- the criteria -----------------------------------------------------------------

class CriteriaDialog(CalcDialog):
    #: Twelve pages of fields: each is made when it is looked at.
    lazy = True

    def __init__(self, window) -> None:
        #: What is changed before it is confirmed.
        self._draft: calc_criteria.Criteria | None = None
        self._notes: list = []
        super().__init__(window, tr("Project Criteria"), (1180, 800), [
            (tr("Concrete"), "concrete"), (tr("Steel and bars"), "bars"),
            (tr("Cover"), "cover"), (tr("Coefficients"), "coefficients"),
            (tr("Beams and columns"), "design"), (tr("Bars of the beams"),
                                                  "beams"),
            (tr("Bars of the columns"), "columns"),
            (tr("Footings"), "footings"),
            (tr("Steel structure"), "metal"),
            (tr("Fire"), "fire"),
            (tr("Foundation soil"), "soil"),
            (tr("Prices"), "prices")])

    def read(self) -> None:
        kept = calc_criteria.of(self._scene)
        if kept is not None:
            self._draft = None
        self.criteria = calc_criteria.pruned(
            kept or self._draft or calc_criteria.Criteria(),
            self.link.project["elements"])

    def refresh(self) -> None:
        super().refresh()
        if self._notes and not self.wrong.text():
            self.wrong.setText("  ·  ".join(self._notes))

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

    def head(self, box) -> None:
        """Said until they are confirmed: nothing uses them yet."""
        if calc_criteria.confirmed(self._scene):
            return
        text = QLabel(tr("These are only proposed. Look them over: nothing "
                         "uses them until you confirm them."))
        text.setWordWrap(True)
        use = self.button(tr("Use these criteria"), self.confirm)
        use.setObjectName("main")
        row = QHBoxLayout()
        row.addWidget(text, 1)
        row.addWidget(use)
        box.addLayout(row)

    def confirm(self) -> None:
        self.apply(rebar_code.change(self._scene, self.criteria))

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

    # ---- pages --------------------------------------------------------------------
    def concrete(self, box) -> None:
        c = self.criteria
        self.head(box)
        box.addWidget(self.row(None, self.button(
            tr("Keep as my standard"), self.keep_standard, tr(
                "These criteria, for other projects on this computer")),
            self.button(tr("Use my standard"), self.standard, tr(
                "The criteria kept from another project"),
                calc_criteria.own_standard() is not None), self.button(
            tr("Those of the program"), self.of_program, tr(
                "All of them as the program was installed"))))
        table = self.grid(box, [
            tr("Piece"), tr("Concrete"), tr("Least"), tr("Aggressiveness"),
            tr("Largest gravel"), tr("Rock"), "fcd (MPa)", "fctd (MPa)",
            "Ecs (GPa)"])
        for key, name, group in self._kinds():
            as_ = [(None, tr("as the group"))] if group else []

            def told(part, choices, usual, key=key, name=name, as_=as_,
                     title=""):
                """A choice of its own, or that of the group or the work."""
                return self.choice(c[part].get(key), [*(as_ or ([(
                    None, usual)] if usual else [])), *choices], lambda v,
                    part=part, key=key: self.change(**{part: {key: v}}),
                    f"{tr(name)} · {title}")
            made = c.concrete(key)
            pile = key == "pile"          # its concrete is of the kind of pile
            self.line(
                table, ("      " if group else "") + tr(name), "NBR 6122, "
                f"{tr('Table')} 4" if pile else told("grade", [
                    (g, f"C{g}") for g in code.GRADES], "", title=tr(
                        "Concrete")), "—" if pile else
                f"C{code.LEAST_GRADE[c.exposure(key)]}", told("exposures", [
                    (k, calc_criteria.class_name(k)) for k in code.CLASSES],
                    tr("of the project ({k})", k=calc_criteria.class_name(
                        c["exposure"])), title=tr("Aggressiveness")), told(
                    "gravel", [(a, localized(f"{a * 1000:g} mm"))
                               for a in code.AGGREGATES],
                    tr("of the project"), title=tr("Largest gravel")), told(
                    "rocks", [(k, tr(v)) for k, v in ROCKS.items()], tr(
                        "of the project"), title=tr("Rock")), *(
                    ("—",) * 3 if pile else (number_text(
                        made.fcd / code.MPA), number_text(
                            made.fctd / code.MPA), number_text(
                                made.ecs / code.MPA / 1000, 1))))
        table.verticalHeader().setDefaultSectionSize(32)
        table.setMinimumHeight(250)
        rows = self.grid(box, [tr("Criterion"), tr("Value"), tr("Whose")],
                         (0, 2))
        rows.setMaximumHeight(270)
        yours = tr("Your choice")
        self.line(rows, tr("Aggressiveness of the environment"), self.choice(
            c["exposure"], [(k, tr(v)) for k, v in CLASSES.items()],
            lambda k: self.change(exposure=k),
            tr("Aggressiveness of the environment")),
            f"{yours} · NBR 6118, {tr('Table')} 6.1")
        self.line(rows, tr("Water to cement, at most"), number_text(
            code.MOST_WATER[c["exposure"]]),
            f"NBR 6118, {tr('Table')} 7.1")
        self.line(rows, tr("Dry rooms take the milder class"), self.check(
            c["dry_inside"], lambda on: self.change(dry_inside=on), "",
            tr("Dry rooms take the milder class")),
            f"{yours} · NBR 6118, {tr('Table')} 6.1, 1")
        self.line(rows, tr("Rock of the aggregate"), self.choice(
            c["rock"], [(k, tr(v)) for k, v in ROCKS.items()],
            lambda k: self.change(rock=k), tr("Rock of the aggregate")),
            f"{yours} · NBR 6118, 8.2.8")
        self.line(rows, tr("Largest gravel"), self.choice(
            c["aggregate"], [(a, localized(f"{a * 1000:g} mm"))
                             for a in code.AGGREGATES],
            lambda a: self.change(aggregate=a), tr("Largest gravel")),
            f"{yours} · NBR 6118, 7.4.7.6")
        self.line(rows, tr("Hard to cast well (by hand, crowded with bars)"),
                  self.check(c["badly_cast"], lambda on: self.change(
                      badly_cast=on), "", tr(
                          "Hard to cast well (by hand, crowded with bars)")),
                  f"{yours} · NBR 6118, 12.4.1 (γc × 1,1)")

    @staticmethod
    def _kinds() -> list:
        """The groups, each with its sorts under it: ``(key, name, group)``."""
        out = []
        for group, name in calc_criteria.GROUPS.items():
            out += [(group, name, ""), *(
                (k, words, of) for k, (of, words) in
                calc_criteria.SORTS.items() if of == group)]
        return out

    def bars(self, box) -> None:
        c = self.criteria
        self.head(box)
        self.hint(box, tr("Tick the bars the work uses, in millimetres: the "
                          "program only chooses among them. With * they are "
                          "of CA-60, with ° of CA-25, smooth, for stirrups, "
                          "the others of CA-50. Ribs, stairs and walls have "
                          "those of the beams, the slabs and the foundations "
                          "until they are given their own."))
        box.addWidget(self.row(None, self.button(
            tr("The bars of the program"), self.bars_of_program, tr(
                "The tables as the program was installed"))))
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
            self.line(table, words, *(self.check(
                bar in there, lambda on, bar=bar, tick=tick: tick(on, bar),
                "", f"{tr(name)} · {bar_text(*bar)}") if bar[0] != "CA-25"
                or use in calc_criteria.STIRRUPS else "" for bar in known))
        table.setMinimumHeight(320)
        rows = self.grid(box, [tr("Criterion"), tr("Value"), tr("Whose")],
                         (0, 2))
        rows.setMaximumHeight(160)
        yours = tr("Your choice")
        self.line(rows, tr("Hooks of the stirrups"), self.choice(
            c["hook"], [(135, "135°"), (90, "90°")],
            lambda a: self.change(hook=a), tr("Hooks of the stirrups")),
            f"{yours} · NBR 6118, 9.4.6.1")
        self.line(rows, tr("Length of the bars bought"), self.number(
            c["stock"], lambda v: self.change(stock=v), 6.0, 15.0, " m", 2,
            tr("Length of the bars bought")), yours)
        self.line(rows, tr("Steel lost in cutting"), self.number(
            c["waste"] * 100, lambda v: self.change(waste=v / 100), 0.0,
            30.0, " %", 1, tr("Steel lost in cutting")), yours)

    def cover(self, box) -> None:
        c = self.criteria
        self.head(box)
        table = self.grid(box, [tr("Piece"), tr("Of the code"),
                                tr("At least, by you"), tr("Used"),
                                tr("Whose")], (0, 4))
        table.verticalHeader().setDefaultSectionSize(32)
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
                f"NBR 6118, {tr('Table')} 7.2")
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
                  + " cm", f"NBR 6118, {tr('Table')} 7.2, d")
        for key, text, where in (
                ("reduced_cover", tr("5 mm less where the concrete is better "
                                     "than the least one"), "7.4.7.6"),
                ("screed", tr("Slabs under a screed: 1.5 cm on top"),
                 "7.4.7.5")):
            box.addWidget(self.row(self.check(
                c[key], lambda on, key=key: self.change(**{key: on}),
                f"{text} (NBR 6118, {where})"), None))
        self.hint(box, tr("The bars whose cover was the one of the code "
                          "follow what is changed here."))

    def coefficients(self, box) -> None:
        c = self.criteria
        self.head(box)
        table = self.grid(box, [tr("Coefficient"), tr("Value"), tr("Whose")],
                          (0, 2))
        given = "NBR 6118, "
        for text, value, where in (
                (tr("Concrete, γc"), number_text(c.gamma()),
                 given + "12.4.1"),
                (tr("Steel of the bars, γs"), number_text(code.GAMMA_S),
                 given + "12.4.1"),
                (tr("Permanent loads, γg"),
                 f"{number_text(1.4, 1)} / {number_text(1.0, 1)}",
                 given + f"{tr('Table')} 11.1"),
                (tr("Loads of use and wind, γq"), number_text(1.4, 1),
                 given + f"{tr('Table')} 11.1"),
                (tr("Concrete over C40, ηc"), " · ".join(
                    f"C{g} {number_text(code.Concrete(g).eta)}"
                    for g in (45, 50)), given + "8.2.10.1")):
            self.line(table, text, value, where)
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
                  f"{yours} · NBR 6122, 7.7.3")
        self.hint(box, tr("Piles cast in the ground and caissons have "
                          "coefficients of their own (NBR 6122, Table 4):"))
        piles = self.grid(box, [tr("Pile"), tr("Concrete"), "γc"])
        for kind, both in code.PILES.items():
            of = both[c["exposure"] > 2]
            self.line(piles, tr(PILES[kind]), *(
                (f"C{of[0]}", number_text(of[1], 1)) if of else (
                    tr("not in this class"), "—")))

    def design(self, box) -> None:
        c, d = self.criteria, self.criteria["design"]
        self.head(box)
        table = self.grid(box, [tr("How it is designed"), tr("Value"), tr(
            "Whose")], (0, 2))
        yours, given = tr("Your choice"), "NBR 6118, "

        def of(key, k=1.0):
            return lambda v: self.change(design={key: v / k})
        name = tr("Class of consequence")
        self.line(table, name, self.choice(c["consequence"], [
            (0, tr("Choose…")), *((k, tr(words)) for k, words in
                                  calc_criteria.CLASSES.items())],
            lambda v: self.change(consequence=v), name),
            f"{yours} · NBR 6118, Em. 1, {tr('Table')} 5.1")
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
        name = tr("Second order of the columns")
        self.line(table, name, self.choice(d["second"], [
            ("curvature", tr("approximate curvature")),
            ("stiffness", tr("approximate stiffness κ"))], of("second"), name),
            f"{yours} · {given}15.8.3.3")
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

    def beams(self, box) -> None:
        """What the bars of the beams keep to over the code."""
        c, k = self.criteria, self.criteria["beam"]
        self.head(box)
        table = self.grid(box, [tr("Bars of the beams"), tr("Value"), tr(
            "Whose")], (0, 2))
        yours, given = tr("Your choice"), "NBR 6118, "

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
                beam={"pull": v}), name), "NBR 9062 · NBR 6118, 22.5.1.2")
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
                self.line(grid, bar_text("", d), *(self.check(
                    other in on, lambda yes, other=other, put=put: put(
                        other, yes), "", f"{head} {name} · {other * 1000:g}")
                    for other in mains))
            grid.setFixedHeight(44 + 38 * grid.rowCount())
        table.setMinimumHeight(360)
        box.addStretch(1)

    def columns(self, box) -> None:
        """What the bars of the columns keep to over the code."""
        c, k = self.criteria, self.criteria["column"]
        self.head(box)
        table = self.grid(box, [tr("Bars of the columns"), tr("Value"), tr(
            "Whose")], (0, 2))
        yours, given = tr("Your choice"), "NBR 6118, "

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
                    cells.append(self.check(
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
            grid.setFixedHeight(44 + 38 * grid.rowCount())
        table.setMinimumHeight(360)
        self.hint(box, tr("With thinner bars ticked between the corners the "
                          "program tries them too and takes what costs "
                          "less."))

    def footings(self, box) -> None:
        """How the footings are made, over what the code asks."""
        k = self.criteria["footing"]
        self.head(box)
        table = self.grid(box, [tr("Footings"), tr("Value"), tr("Whose")],
                          (0, 2))

        def put(key, unit=1.0):
            return lambda v: self.change(footing={key: v / unit if unit
                                                  != 1.0 else v})

        def tick(text, key, clause) -> None:
            self.line(table, text, self.check(k[key], put(key), "", text),
                      clause)
        tick(tr("Of plain concrete, with no bars"), "plain",
             "NBR 6118, 24 · NBR 6122, 7.8.2")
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
                 " cm", "NBR 6122, 7.7.1"), (
                     tr("Sharpest corner of one of a free outline"), "corner",
                     30, 90, 1.0, "°", "")):
            self.line(table, text, self.number(
                k[key] * unit, put(key, unit), low, high, suffix, 0, text),
                where)
        self.hint(box, tr("What one footing has of its own is said in "
                          "Foundations, Walls and Stairs."))
        box.addStretch(1)

    def metal(self, box) -> None:
        c, m = self.criteria, self.criteria["metal"]
        self.head(box)
        table = self.grid(box, [tr("Of the steel structure"), tr("Value"), tr(
            "Whose")], (0, 2))
        yours, given = tr("Your choice"), "NBR 8800, "
        for text, value, where in (
                (tr("Steel, when it yields, γa1"), number_text(1.10), "4.9.2"),
                (tr("Steel, when it breaks, γa2"), number_text(1.35),
                 "4.9.2")):
            self.line(table, text, value, given + where)
        name = tr("Steel of the profiles")
        self.line(table, name, self.choice(c["steel"], [
            (k, f"{k} · fy {fy}, fu {fu} MPa")
            for k, (fy, fu) in calc_criteria.STEELS.items()],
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
            for k, (fy, fu) in calc_criteria.ALL_STEELS.items()],
            lambda v: self.change(metal={"cold": v}), name),
            f"{yours} · NBR 14762, {tr('Table')} 1")
        name = tr("The roof, screwed to the purlins, holds their top flange")
        self.line(table, name, self.check(
            m["tiles_hold"], lambda on: self.change(metal={
                "tiles_hold": on}), "", name),
            f"{yours} · NBR 14762, {tr('Annex')} F")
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
                          "most (NBR 14762, Annex F)."))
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

    def fire(self, box) -> None:
        f = self.criteria["fire"]
        self.head(box)
        self.hint(box, tr(
            "How long each piece has to stand comes from the technical "
            "instruction of the fire brigade of the state, or from NBR 14432, "
            "by the use and the height of the building. The concrete is "
            "verified by NBR 15200:2024 and the steel by NBR 14323:2013."))
        table = self.grid(box, [tr("In a fire"), tr("Value"), tr("Whose")],
                          (0, 2))
        yours, given = tr("Your choice"), "NBR 15200, "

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
        self._shield(box, f["steel"])

    def _shield(self, box, s: dict) -> None:
        """What protects the steel, by the tests of its maker."""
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
                 tr("its own angle, for what it pushes the walls with"))):
            self.line(table, text, self.number(
                known.get(key, 0.0), lambda v, key=key: self.apply(
                    calc_criteria.keep_values(self._scene, "soil",
                                              **{key: v})),
                0.0, most, unit, places, text,
                tr("not given")), what)

        def keep(**change) -> None:
            self.apply(calc_criteria.keep_values(self._scene, "soil",
                                                 **change))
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
        self._piles(box, known)
        box.addStretch(1)

    def _piles(self, box, known: dict) -> None:
        """What the ground takes from each kind of pile of the document."""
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
                          "take up to 15 % more (NBR 6122, 6.3.2); the report "
                          "of the soundings may say less."))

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
        box.addStretch(1)


# ---- the check -------------------------------------------------------------------

class CheckDialog(CalcDialog):
    """Every piece on the left, the worst first; on the right what was
    verified of the one picked, here or in the model."""

    def __init__(self, window) -> None:
        self.criteria = calc_criteria.of(window.viewport.scene)
        self._reports: list = []
        self._for = None
        #: What was found of each piece, for those that do not change.
        self._kept: dict = {}
        self._picked: int | None = None
        self._chosen: tuple = ()
        self._only = None
        super().__init__(window, tr("Check Reinforcement"), (1300, 700))
        self.finished.connect(self._unmark)

    # ---- what is shown ---------------------------------------------------------------
    def read(self) -> None:
        self.criteria = calc_criteria.of(self._scene)
        kept = self._scene.calc_results
        state = (self.link.project["revision"], self.link.phase, json.dumps(
            self._scene.plugin_data.get(calc_store.KEY), sort_keys=True),
            kept and kept.mark)
        if state != self._for:
            self._for = state
            whole = calc_design.read(self._scene)
            if whole is not None and whole.looking() is not None:
                self._for = None          # read again when they are known
                QTimer.singleShot(400, self, self.later)
            self._reports = [] if self.criteria is None else \
                rebar_check.check(self.link, self.criteria, self._kept,
                                  whole and whole.checks(False))
            self._mark()
        there = {r.piece for r in self._reports}
        chosen = tuple(n for n in self.selected() if n in there)
        if chosen != self._chosen:
            self._chosen = chosen
            if len(chosen) == 1:
                self._picked = chosen[0]
                if self._only and self._report().result != self._only:
                    self._only = None
        if self._picked not in there:
            self._picked = self._reports[0].piece if self._reports else None

    def _report(self):
        return next((r for r in self._reports if r.piece == self._picked),
                    None)

    def _mark(self) -> None:
        """The pieces that do not pass, in red in the model and in the
        plans."""
        self._scene.calc_failed = frozenset(
            r.piece for r in self._reports if r.result == FAIL)
        for view in self._window.shown_viewports():
            view.update()

    def _unmark(self) -> None:
        self._scene.calc_failed = frozenset()
        for view in self._window.shown_viewports():
            view.update()

    def fill(self, box) -> None:
        if self.criteria is None:
            self.hint(box, tr("Confirm the project's criteria first: the "
                              "check needs the concrete and the exposure."))
            box.addWidget(self.row(self.button(
                tr("Project Criteria"), lambda: CriteriaDialog(
                    self._window).show()), None))
            box.addStretch(1)
            return
        box.addWidget(self._summary())
        if not self._reports:
            self.hint(box, tr("There are no concrete pieces in the project."))
            box.addStretch(1)
            return
        halves = QSplitter()
        halves.setChildrenCollapsible(False)
        left, right = QWidget(), QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        side.addWidget(self._pieces())
        self._one(QVBoxLayout(right))
        right.layout().setContentsMargins(6, 0, 0, 0)
        halves.addWidget(left)
        halves.addWidget(right)
        halves.setStretchFactor(1, 1)
        halves.setSizes([330, 930])
        box.addWidget(halves, 1)

    def _summary(self) -> QWidget:
        count = {r: sum(x.result == r for x in self._reports)
                 for r in RESULTS}
        parts = [self.choice(self._only, [
            (None, tr("All the pieces") + f" ({len(self._reports)})"), *(
                (r, f"{tr(RESULTS[r])} ({count[r]})") for r in RESULTS)],
            self._filter, tr("Show")), None]
        mending = [r for r in self._reports if any(
            c.result == FAIL and c.fix for c in r.checks)]
        parts.append(self.button(
            tr("Put right all that can be ({n})", n=len(mending)),
            lambda: self._mend(mending), tr(
                "Cover, laps, anchorage, hooks and stirrups, where there is "
                "a single way to; one step to undo."), bool(mending)))
        return self.row(*parts)

    def _filter(self, only) -> None:
        self._only = only
        self.refresh()

    def _pieces(self) -> QTableWidget:
        shown = [r for r in self._reports
                 if self._only in (None, r.result)]
        table = QTableWidget(len(shown), 2)
        table.setHorizontalHeaderLabels([tr("Piece"), tr("Result")])
        table.verticalHeader().hide()
        table.setShowGrid(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setSelectionMode(QTableWidget.SingleSelection)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeToContents)
        for k, r in enumerate(shown):
            bad = r.count(FAIL)
            table.setItem(k, 0, QTableWidgetItem(r.name))
            item = QTableWidgetItem(tr(RESULTS[r.result]) + (
                f" ({bad})" if bad else ""))
            item.setForeground(QColor(COLORS[r.result]))
            table.setItem(k, 1, item)
            if r.piece == self._picked:
                table.selectRow(k)
                table.scrollToItem(item)
        table.itemSelectionChanged.connect(lambda: self._pick(
            shown[table.currentRow()].piece))
        return table

    def _pick(self, piece: int) -> None:
        """The piece picked in the list, selected and looked at in the
        model too."""
        if piece == self._picked:
            return
        self._picked = piece
        link, viewport = self.link, self._window.viewport
        i = link.id_of(piece)
        if viewport.scene is self._scene and i in link.shown:
            self._chosen = (piece,)
            self._scene.selection.clear()
            self._scene.selection.add(link.shown[i].group)
            viewport.notify_scene_changed()
            self._window._on_zoom_selection()
        self.later()

    def _one(self, box) -> None:
        report = self._report()
        if report is None:
            return
        title = QLabel(f"<b>{report.name}</b>")
        fixes = list(dict.fromkeys(c.fix for c in report.checks
                                   if c.result == FAIL and c.fix))
        row = [title, None]
        row += [self.button(tr(rebar_code.FIXES[k]), lambda k=k: self.apply(
            rebar_code.fix(self.criteria, {report.piece: (k,)})),
            tr("Puts the bars of this piece right")) for k in fixes]
        row.append(self.button(tr("Bars of the piece…"), lambda: BarsDialog(
            self._window, report.piece).show()))
        box.addWidget(self.row(*row))
        checks = report.ordered()
        table = QTableWidget(len(checks), 6)
        table.setHorizontalHeaderLabels([
            tr("Result"), tr("Verified"), tr("Value"), tr("Limit"),
            "NBR 6118", tr("Note")])
        table.verticalHeader().hide()
        table.setShowGrid(False)
        table.setWordWrap(True)
        table.verticalHeader().setMinimumSectionSize(28)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        head = table.horizontalHeader()
        head.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for c in (0, 2, 3, 4):
            head.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        for c in (1, 5):                  # the room there is, by halves
            head.setSectionResizeMode(c, QHeaderView.Stretch)
        for k, c in enumerate(checks):
            clause = calc_memo.clause_text(c.clause) or tr(
                "of the program")
            for col, text in enumerate((
                    tr(RESULTS[c.result]), c.title(), c.shown(c.value),
                    c.limit_text(), clause, c.note)):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if col == 0:
                    item.setForeground(QColor(COLORS[c.result]))
                table.setItem(k, col, item)
        table.resizeRowsToContents()
        box.addWidget(table, 1)

    def _mend(self, reports) -> None:
        self.apply(rebar_code.fix(self.criteria, {
            r.piece: {c.fix for c in r.checks if c.result == FAIL and c.fix}
            for r in reports}))


# ---- the bars of a piece --------------------------------------------------------------

class BarsDialog(CalcDialog):
    """The sets of bars of one piece, changed by hand: the lengths that were
    the code's follow the bar."""

    def __init__(self, window, piece: int | None = None) -> None:
        self._piece = piece
        super().__init__(window, tr("Bars of the Piece"), (980, 420))

    def read(self) -> None:
        self.criteria = calc_criteria.of(self._scene)
        rows = self.link.project["elements"]
        one = [n for n in self.selected() if str(n) in rows]
        if len(one) == 1:
            self._piece = one[0]
        if str(self._piece) not in rows:
            self._piece = None

    def fill(self, box) -> None:
        if self.criteria is None:
            self.hint(box, tr("Confirm the project's criteria first: the "
                              "lengths of the bars come from them."))
            box.addWidget(self.row(self.button(
                tr("Project Criteria"), lambda: CriteriaDialog(
                    self._window).show()), None))
            box.addStretch(1)
            return
        if self._piece is None:
            self.hint(box, tr("Select a piece in the model."))
            box.addStretch(1)
            return
        row = self.link.project["elements"][str(self._piece)]
        kind = next(t["name"] for t in self.link.project["types"]
                    if t["id"] == row["type"])
        box.addWidget(QLabel(f"<b>{row['mark'] or kind} [{self._piece}]</b>"))
        group = GROUP.get(row["category"])
        if group in calc_criteria.GROUPS:
            box.addWidget(self._own(group))
        if self._on_ground(row):
            box.addWidget(self._ground())
        sets = bar_sets(self.link, [self._piece])
        if not sets:
            self.hint(box, tr("It has no bars yet: Structure › "
                              "Reinforcement puts the typical ones."))
            box.addStretch(1)
            return
        table = self.grid(box, [
            tr("Bars"), tr("Bar"), tr("How many"), tr("Every"), tr("Cover"),
            tr("Lap"), tr("Pieces"), tr("Weight"), ""])
        for s in sets:
            self._set(table, s)
        total = sum(s.weight for s in sets)
        self.hint(box, tr("{weight} kg of steel in the piece",
                          weight=number_text(total, 1)))

    def _on_ground(self, row) -> bool:
        """Whether the piece stands on the ground itself: not on piles."""
        if row["category"] not in ("foundation", "pile"):
            return False
        kind = self.link.query("type_get", type=row["type"])["params"]["kind"]
        return kind == "Caisson" if row["category"] == "pile" \
            else kind != "PileCap"

    def _ground(self) -> QWidget:
        """What the ground takes under this foundation alone."""
        c, piece = self.criteria, self._piece
        whole = calc_criteria.soil(self._scene).get("pressure")
        text = tr("Admissible pressure under it")
        return self.row(text, self.number(
            c.own(piece).get("pressure") or 0.0, lambda v: self.apply(
                calc_criteria.keep(self._scene, calc_criteria.with_piece(
                    c, "foundation", piece, pressure=v or None))), 0.0,
            5000.0, " kN/m²", 0, text, tr("of the project ({q} kN/m²)",
                                          q=number_text(whole, 0))
            if whole else tr("not given")), None)

    def _own(self, group: str) -> QWidget:
        """The concrete, the exposure and the cover of this piece alone."""
        c, piece = self.criteria, self._piece
        own = c.own(piece)
        usual = calc_criteria.Criteria({**c.data, "pieces": {}}, c.sorts)

        def put(**what) -> None:
            try:
                new = calc_criteria.with_piece(c, group, piece, **what)
            except calc_criteria.Refused as why:
                self.wrong.setText(str(why))
                self.later()
                return
            self.apply(rebar_code.change(self._scene, new))
        return self.row(
            tr("Concrete"), self.choice(own.get("grade"), [
                (None, tr("of the project (C{grade})",
                          grade=usual.grade(group, piece))),
                *((g, f"C{g}") for g in code.GRADES)],
                lambda g: put(grade=g), tr("Concrete")),
            tr("Aggressiveness"), self.choice(own.get("exposure"), [
                (None, tr("of the project ({k})", k=calc_criteria.class_name(
                    usual.exposure(group, piece)))),
                *((k, calc_criteria.class_name(k)) for k in code.CLASSES)],
                lambda k: put(exposure=k), tr("Aggressiveness")),
            tr("Cover, at least"), self.number(
                (own.get("cover") or 0.0) * 100, lambda v: put(
                    cover=v / 100 or None), 0.0, 15.0, " cm", 1,
                tr("Cover, at least"), tr("of the code")),
            *(() if group == "foundation" else (tr("In a fire"), self.choice(
                own.get("fire"), [
                    (None, tr("of the project")), (0, tr("exempt")),
                    *((t, f"{t} min") for t in (30, 60, 90, 120, 180))],
                lambda t: put(fire=t), tr("In a fire")))), None)

    def _set(self, table, s) -> None:
        kind = rebar_check.layout_of(s)
        if not kind:
            return
        layout = s.set["layout"][kind]
        name = tr(FACES[layout["face"]] if kind == "Longitudinal"
                  else LAYOUTS.get(kind, "Bars"))
        if kind == "SlabStraight":
            name = tr("Top bars" if layout["top"] else "Bottom bars") + (
                f" · {layout['angle_deg']:.0f}°")
        now = (s.grade or "?", s.diameter)
        known = sorted({now} | {(g, d) for g, all_ in code.DIAMETERS.items()
                                if g != "CA-25" for d in all_},
                       key=lambda b: (b[1], b[0]))
        many = every = "—"
        if s.set.get("faces"):
            many = " · ".join(str(f["count"]) for f in s.set["faces"])
        elif layout.get("count"):
            many = self.number(
                layout["count"], lambda v: self.apply(rebar_code.set_layout(
                    self.criteria, s, count=int(v))), 1, 200, "", 0,
                tr("How many"))
        if layout.get("spacing"):
            every = self.number(
                layout["spacing"] * 100, lambda v: self.apply(
                    rebar_code.set_layout(self.criteria, s, spacing=v / 100)),
                2.0, 100.0, " cm", 1, tr("Every"))
        splice = s.set.get("splice")
        self.line(
            table, name, self.choice(now, [(b, bar_text(*b)) for b in known],
                                     lambda b: self.apply(rebar_code.set_bar(
                                         self.criteria, s, *b)), tr("Bar")),
            many, every, self.number(
                s.set["cover"] * 100, lambda v: self.do(
                    "element_set", id=int(s.id), params={"cover": v / 100}),
                0.0, 30.0, " cm", 1, tr("Cover")),
            self.number(splice["lap"] * 100, lambda v: self.do(
                "element_set", id=int(s.id), params={"splice": {
                    **splice, "lap": v / 100}}), 5.0, 600.0, " cm", 0,
                tr("Lap")) if splice else "—",
            str(len(s.bars)), number_text(s.weight, 1) + " kg",
            self.small("delete", tr("Remove"), lambda: self.apply(
                rebar_code.remove(s))))

# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of the steel structure: its connections, by standard and by
size, and the list of what it is made of."""
from __future__ import annotations

import csv

from PySide6.QtWidgets import (QFileDialog, QLabel, QTabWidget, QVBoxLayout,
                               QWidget)

from core import steel_code
from core.i18n import tr
from core.steel_code import KINDS, Joint
from core.steel_tables import WORDS
from views.calc_dialogs import COLORS
from views.engine_dialog import EngineDialog

#: The sizes of each kind of the engine that are changed by hand.
FIELDS = {
    "base_plate": ("length", "width", "thickness", "bolt_diameter", "hole",
                   "rows", "columns", "spacing", "gauge", "anchor_length",
                   "projection", "grout", "weld", "weld_flange",
                   "stiffener"),
    "end_plate": ("thickness", "width", "bolt_diameter", "hole", "rows",
                  "columns", "spacing", "gauge", "gauge_outer", "first",
                  "pitch", "extend_top", "extend_bottom", "weld",
                  "weld_flange", "stiffener"),
    "fin_plate": ("thickness", "bolt_diameter", "hole", "rows", "columns",
                  "spacing", "first", "standoff", "clearance", "edge",
                  "edge_end", "weld"),
    "clip_angle": ("leg", "thickness", "gauge", "bolt_diameter", "hole",
                   "rows", "columns", "spacing", "first", "edge",
                   "clearance", "weld"),
    "flange_plates": ("flange_thickness", "flange_width", "flange_rows",
                      "flange_first", "gauge", "thickness", "bolt_diameter",
                      "hole", "rows", "spacing", "first", "standoff",
                      "edge", "clearance", "weld", "stiffener"),
    "flange_welds": ("thickness", "bolt_diameter", "hole", "rows", "spacing",
                     "first", "standoff", "edge", "edge_end", "clearance",
                     "weld", "stiffener"),
    "beam_splice": ("flange_thickness", "flange_width", "flange_rows",
                    "gauge", "thickness", "width", "rows", "columns",
                    "bolt_diameter", "hole", "spacing", "edge", "clearance"),
    "column_splice": ("thickness", "extend_top", "extend_bottom", "leg",
                      "leg_thickness", "gauge", "bolt_diameter", "hole",
                      "columns", "spacing", "edge", "weld"),
    "gusset": ("thickness", "bolt_diameter", "hole", "columns", "spacing",
               "edge", "clearance", "length", "weld"),
    "knee": ("haunch_length", "haunch_depth", "flange_thickness",
             "thickness", "width", "bolt_diameter", "hole", "rows",
             "columns", "gauge", "gauge_outer", "pitch", "extend_top",
             "extend_bottom", "weld", "weld_flange", "stiffener")}
#: What some of them are in some kinds.
_OWN = {("clip_angle", "gauge"): "Heel to the bolts",
        ("clip_angle", "columns"): "Angles",
        ("clip_angle", "thickness"): "Thickness of the angle",
        ("column_splice", "gauge"): "Heel to the bolts",
        ("column_splice", "extend_top"): "Plate past the depth",
        ("column_splice", "extend_bottom"): "Plate past the width",
        ("base_plate", "bolt_diameter"): "Anchor diameter",
        ("base_plate", "rows"): "Rows of anchors",
        ("base_plate", "columns"): "Anchors in a row",
        ("base_plate", "gauge"): "Between the lines of anchors",
        ("gusset", "columns"): "Bolts",
        ("gusset", "length"): "Tube over the plate"}
COUNTS = ("rows", "columns", "flange_rows")


def field_name(engine: str, key: str) -> str:
    return tr(_OWN.get((engine, key), WORDS[key]))


class JointsDialog(EngineDialog):
    """A joint for the selected members, by its standard and its sizes; with
    joints selected, theirs."""

    def __init__(self, window) -> None:
        self._kind = "shear_tab"
        #: The title of the joint chosen among those of the kind.
        self._standard = ""
        #: What was changed by hand of the joint to be made.
        self._own: dict = {}
        self._spec = dict(steel_code.SPEC)
        self._again = False
        self._told: list[str] = []
        self._was: tuple = ()
        super().__init__(window, tr("Steel Connections"), (940, 760))

    # ---- what is selected ---------------------------------------------------------
    def read(self) -> None:
        self.joints = self.selected("connection")
        known = steel_code.pieces(self.link)
        chosen = self.selected("column", "beam")
        self.members = [known[n] for n in chosen if n in known]
        self.others = len(chosen) - len(self.members)
        now = tuple(p.id for p in self.members)
        if now != self._was:
            self._was, self._own, self._standard = now, {}, ""
            self._told = []
            if self.members and KINDS[self._kind].of != (
                    self.members[0].category):
                self._turn("base_fixed" if self.members[0].category
                           == "column" else "shear_tab")
        self.mine = [p for p in self.members
                     if p.category == KINDS[self._kind].of]

    def fill(self, box) -> None:
        if self.joints:
            self._made(box)
            return
        self._told_box(box)
        kinds = [(k, tr(v.name)) for k, v in KINDS.items() if not self.members
                 or v.of == self.members[0].category]
        pick = [tr("Kind of joint"), self.choice(
            self._kind, kinds, self._take, tr("Kind of joint"))]
        options = self._options()
        if options:
            names = [(j.title(), j.title()) for j in options]
            pick += [tr("Standard joint"), self.choice(
                self._base(options).title(), names, self._pick,
                tr("Standard joint"))]
        box.addWidget(self.row(*pick, None))
        self.hint(box, tr(KINDS[self._kind].about))
        if self.others:
            label = QLabel(tr("Of the selected, not of steel: {n}",
                              n=self.others))
            label.setStyleSheet(f"color: {COLORS['fail']}")
            box.addWidget(label)
        if not self.mine:
            self.hint(box, tr(
                "Select the steel columns first: the sizes depend on their "
                "profile." if KINDS[self._kind].of == "column" else
                "Select the steel beams first: the sizes depend on their "
                "profile."))
            box.addStretch(1)
            return
        profiles = list(dict.fromkeys(p.profile for p in self.mine))
        box.addWidget(QLabel(tr("{n} selected: {what}", n=len(self.mine),
                                what=", ".join(profiles[:6]))))
        if not options:
            box.addWidget(QLabel(self._why))
            box.addStretch(1)
            return
        joint = self._now_joint(options)
        if len(profiles) > 1 and not self._own:
            self.hint(box, tr("Each profile gets its own sizes; shown are "
                              "those of {profile}.", profile=profiles[0]))
        self._sizes(box, joint.kind, joint.params, self._size)
        self._materials(box, self._spec, self._material)
        got = steel_code.tried(self.link, joint, self.mine[0])
        if got.get("warning"):
            self._not_there(box, tr("It does not go on {profile} there: "
                                    "{why}", profile=self.mine[0].profile,
                                    why=tr(steel_code.WHY[got["warning"]])))
        else:
            self._checked(box, joint, self.mine[0], got["rooms"])
        box.addWidget(self.row(
            self.check(self._again, self._replace,
                       tr("In the place of the ones there are")), None,
            self.button(tr("Make the connections"), self.make)))

    # ---- the joint to be made --------------------------------------------------------
    def _options(self) -> list[Joint]:
        self._why = ""
        if not self.mine:
            return []
        try:
            return steel_code.joints(self._kind, self.mine[0])
        except steel_code.NoJoint as why:
            self._why = str(why)
            return []

    def _base(self, options) -> Joint:
        return next((j for j in options if j.title() == self._standard),
                    steel_code.usual(self._kind, self.mine[0]))

    def _now_joint(self, options) -> Joint:
        """The standard chosen with what was changed of it."""
        base = self._base(options)
        if not self._own:
            return base
        return Joint(base.kind, base.standard, {**base.params, **self._own},
                     base.spec)

    def _turn(self, kind: str) -> None:
        """To another kind, with its usual bolts or anchors."""
        self._kind = kind
        self._spec = {**self._spec, "bolts": "ASTM A36" if kind.startswith(
            "base") else "ASTM A325N"}

    def _take(self, kind: str) -> None:
        self._turn(kind)
        self._standard, self._own, self._told = "", {}, []
        self.later()

    def _pick(self, standard: str) -> None:
        self._standard, self._own = standard, {}
        self.later()

    def _size(self, key: str, value) -> None:
        self._own[key] = value
        self.later()

    def _material(self, key: str, value) -> None:
        if key == "forces":
            value = {**(self._spec.get("forces") or {}), **value}
        self._spec[key] = value
        self.later()

    def _replace(self, on: bool) -> None:
        self._again = bool(on)

    def make(self) -> None:
        options = self._options()
        if not options:
            return
        profiles = {p.profile for p in self.mine}
        joint = None
        if self._own or self._standard or len(profiles) == 1:
            now = self._now_joint(options)
            # Changed by hand it is no more the standard's.
            joint = Joint(now.kind, "" if self._own else now.standard,
                          now.params, dict(self._spec))
        if self._kind == "column_splice" and not (self._own
                                                  or self._standard):
            joint = None                # by what the two columns are
        command = steel_code.Connect(
            self._kind, [p.id for p in self.mine], joint=joint,
            again=self._again)
        if self.do(command) is None:
            return
        made = len(command.result or ())
        self._told = [tr("Made: {n}", n=made), *command.left()]
        if command.there and (made or command.left()):
            self._told.append(tr("With a connection already: {n}",
                                 n=command.there))
        elif command.there:
            self._told = [tr("Every end has a connection already: tick "
                             "“In the place of the ones there are” to change "
                             "them.")]

    def _told_box(self, box) -> None:
        if self._told:
            label = QLabel("  ·  ".join(self._told))
            label.setWordWrap(True)
            box.addWidget(label)

    # ---- joints already made --------------------------------------------------------
    def _made(self, box) -> None:
        """The sizes of the selected joints: a change goes to all of those of
        the first one's kind."""
        got = [self.link.query("element_get", id=n) for n in self.joints]
        first = got[0]
        p = first["params"]
        engine = steel_code.engine_code(p["kind"])
        same = [g["id"] for g in got if g["params"]["kind"] == p["kind"]]
        kind = steel_code.kind_of(engine, p["params"])
        spec = {k: v for k, v in (p.get("spec") or {}).items() if v}
        member = steel_code.pieces(self.link).get(p["member"])
        title = tr(KINDS[kind].name) if kind else engine
        box.addWidget(QLabel("  ·  ".join(t for t in (
            tr("{n} selected: {what}", n=len(same), what=title),
            member.profile if member else "",
            spec.get("standard") or tr("sizes changed by hand")) if t)))
        why = first["derived"].get("warning")
        if why:
            self._not_there(box, tr("Nothing is drawn: {why}", why=tr(
                steel_code.WHY[why])))
        if first["derived"].get("short"):
            self.hint(box, tr("The column ends at the top of the beam: the "
                              "plate ends there too, without its row over "
                              "the flange."))
        steel = steel_code.pieces(self.link)
        changed = [g["id"] for g in got if _other_profile(g["params"], steel)]
        if changed:
            self._not_there(box, tr(
                "{n} with the sizes of another profile: {profile}",
                n=len(changed), profile=", ".join(sorted({
                    g["params"]["spec"]["profile"] for g in got
                    if g["id"] in changed}))))
            box.addWidget(self.row(self.button(
                tr("Make again for the profile there is"),
                lambda: self._renew(changed)), None))

        def size(key, value) -> None:
            self.do(steel_code.change(same, {key: value}))

        def material(key, value) -> None:
            self.do(steel_code.change(same, None, {key: value}))
        if kind is None:
            self.hint(box, tr("A timber joint: change it in Properties."))
            box.addStretch(1)
            return
        self._sizes(box, kind, p["params"], size)
        self._materials(box, spec, material)
        if member and not why:
            self._checked(box, Joint(kind, spec.get("standard") or "",
                                     p["params"]), member,
                          first["derived"]["rooms"])

    def _renew(self, ids) -> None:
        """Made again they are others: these are selected in their place."""
        command = steel_code.renew(ids)
        if self.do(command) is None:
            return
        scene = self._window.viewport.scene
        scene.selection.clear()
        scene.selection.update(self.link.shown[i].group
                               for i in command.result)

    @staticmethod
    def _not_there(box, text: str) -> None:
        label = QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet(f"color: {COLORS['fail']}")
        box.addWidget(label)

    # ---- pieces of both ---------------------------------------------------------------
    def _sizes(self, box, kind: str, params: dict, send) -> None:
        engine = KINDS[kind].engine
        table = self.grid(box, [tr("Joint size"), "", tr("Joint size"), ""], (0, 2))
        cells = []
        for key in FIELDS[engine]:
            value, name = params.get(key) or 0.0, field_name(engine, key)
            if key in COUNTS:
                edit = self.number(value, lambda v, k=key: send(k, int(v)),
                                   0 if key == "flange_rows" else 1, 10,
                                   "", 0, name)
            else:
                edit = self.number(
                    value * 1000, lambda v, k=key: send(k, round(
                        v / 1000, 5)), 0.0, 10000.0, " mm", 1, name,
                    none=tr("full pen.") if params.get({
                        "weld": "web_penetration", "weld_flange":
                        "penetration"}.get(key)) else "—")
            cells.append((name, edit))
        for a in range(0, len(cells), 2):
            pair = cells[a:a + 2] + [("", QLabel(""))]
            self.line(table, *pair[0], *pair[1])

    def _materials(self, box, spec: dict, send) -> None:
        cells = []
        for key, name in (("steel", "Steel of the plates"),
                          ("bolts", "Bolts"), ("electrode", "Electrode")):
            cells += [tr(name), self.edit(
                spec.get(key) or "", lambda v, k=key: send(k, v), tr(name))]
        box.addWidget(self.row(*cells, None))
        forces, cells = spec.get("forces") or {}, [tr(
            "Design forces (kept for the check)")]
        for key, name, unit in (("n", "Nd", " kN"), ("v", "Vd", " kN"),
                                ("m", "Md", " kN·m")):
            cells += [name, self.number(
                forces.get(key) or 0.0, lambda v, k=key: send(
                    "forces", {k: v}), -1e5, 1e5, unit, 1, name, none="—")]
        box.addWidget(self.row(*cells, None))

    def _checked(self, box, joint: Joint, piece, rooms) -> None:
        """Where bolts and welds are, against the code, the wrong ones first;
        and that nothing else is checked."""
        found = steel_code.checks(joint.kind, joint.params, piece, rooms)
        bad = [c for c in found if c.result == "fail"]
        for c in bad:
            label = QLabel(f"{c.title()}: {c.shown(c.value)} "
                           f"({c.limit_text()}, NBR 8800 {c.clause})")
            label.setStyleSheet(f"color: {COLORS['fail']}")
            box.addWidget(label)
        if bad and joint.standard and joint.standard != steel_code.SPACED:
            self.hint(box, tr("{standard} is so in its manual, of the 2008 "
                              "edition of NBR 8800: change its sizes to keep "
                              "to the one in force.",
                              standard=joint.standard))
        if found and not bad:
            label = QLabel(tr("Bolts, holes, edges and fillets are where NBR "
                              "8800:2024 lets them."))
            label.setStyleSheet(f"color: {COLORS['pass']}")
            box.addWidget(label)
        self.hint(box, tr("Its strength is verified with the calculation, "
                          "in Bars of Steel; till then its drawings say that "
                          "it is not."))


def _other_profile(params: dict, steel: dict) -> bool:
    """Whether a joint has the sizes of a profile its member no longer is."""
    of = (params.get("spec") or {}).get("profile")
    member = steel.get(params["member"])
    return bool(of and member and member.profile != of)


class SteelListDialog(EngineDialog):
    """What the steel structure is made of, as its tables on a sheet."""

    def __init__(self, window) -> None:
        super().__init__(window, tr("Steel Material List"), (980, 760))

    def read(self) -> None:
        self.list = self.link.query("steel_list")

    def fill(self, box) -> None:
        tables = self.list["tables"]
        if not (self.list["members"] or self.list["pieces"]):
            self.hint(box, tr("There is no steel in the project."))
            box.addStretch(1)
            return
        text = [tr("Total: {mass}", mass=steel_code.mass_text(
            self.list["mass"]["total"]))]
        if self.list["floors"] > .5:
            text.append(tr("{mass} kg/m² over {area} m² of floors",
                           mass=self._n(self.list["mass"]["total"]
                                        / self.list["floors"]),
                           area=self._n(self.list["floors"])))
        elif self.list["covered"] > .5:
            text.append(tr("{mass} kg/m² over {area} m² covered",
                           mass=self._n(self.list["mass"]["total"]
                                        / self.list["covered"]),
                           area=self._n(self.list["covered"])))
        else:
            text.append(tr("no floor to give kg/m² over"))
        box.addWidget(self.row("  ·  ".join(text), None, self.button(
            tr("Export (CSV)…"), self.export), self.button(
                tr("Steel Drawings"), lambda: self._window.ribbon_actions[
                    "steel_drawings"].trigger())))
        self._idle(box)
        tabs = QTabWidget()
        box.addWidget(tabs, 1)
        for t in tables:
            tabs.addTab(tables_page(self, t), t["title"])
        self.hint(box, tr("Bolts, nuts and washers are not in the weight. "
                          "Members are listed as they are cut."))

    def _idle(self, box) -> None:
        """The connections that draw nothing, and why."""
        idle = self.list["idle"]
        if not idle:
            return
        why: dict[str, int] = {}
        for one in idle:
            text = tr(steel_code.WHY[one["why"]])
            why[text] = why.get(text, 0) + 1
        label = QLabel(tr("Connections that are not in the list, for nothing "
                          "is drawn of them: {what}", what="; ".join(
                              f"{text} ({n})" for text, n in why.items())))
        label.setWordWrap(True)
        label.setStyleSheet(f"color: {COLORS['fail']}")
        box.addWidget(self.row(label, self.button(
            tr("Select them"), lambda: self._select([
                one["id"] for one in idle])), None))

    def _select(self, ids) -> None:
        """Those without a drawing are found by their members."""
        scene = self._window.viewport.scene
        rows = {one["id"]: one["member"] for one in self.list["idle"]}
        scene.selection.clear()
        for n in ids:
            for i in (self.link.id_of(n), self.link.id_of(rows[n])):
                if i in self.link.shown:
                    scene.selection.add(self.link.shown[i].group)
                    break
        self._window.viewport.notify_scene_changed()

    @staticmethod
    def _n(value: float) -> str:
        from core.units import localized
        return localized(f"{value:.1f}")

    def export(self) -> None:
        path, _kind = QFileDialog.getSaveFileName(
            self, tr("Export (CSV)…"), tr("steel-list") + ".csv",
            "CSV (*.csv)")
        if path:
            self.write(path)

    def write(self, path: str) -> None:
        self.wrong.setText(write_tables(path, self.list["tables"]))


def tables_page(dialog, t: dict) -> QWidget:
    """A page with one of the engine's tables."""
    page = QWidget()
    lay = QVBoxLayout(page)
    lay.setContentsMargins(8, 8, 8, 8)
    grid = dialog.grid(lay, t["headers"])
    grid.verticalHeader().setDefaultSectionSize(28)
    for row in t["rows"]:
        dialog.line(grid, *row)
    if t["totals"]:
        dialog.line(grid, *t["totals"])
    return page


def write_tables(path: str, tables) -> str:
    """The tables one under the other, for a spreadsheet here: columns by
    semicolon. What to say of it."""
    try:
        with open(path, "w", newline="", encoding="utf-8-sig") as out:
            pen = csv.writer(out, delimiter=";")
            for t in tables:
                pen.writerow([t["title"]])
                pen.writerow(t["headers"])
                pen.writerows(t["rows"])
                if t["totals"]:
                    pen.writerow(t["totals"])
                pen.writerow([])
    except OSError as why:
        return str(why)
    return tr("Saved: {path}", path=path)

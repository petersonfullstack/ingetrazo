# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of what the BIM project keeps beside its elements: design
options, clash tests, zones of rooms, parameters of its own, and systems and
circuits."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QListWidget,
                               QListWidgetItem, QVBoxLayout)

from core import bim_phases, bim_types
from core.bim_engine import EngineError, EngineRefused
from core.bim_link import element_id, number
from core.i18n import tr
from core.units import fmt_len, localized
from views.engine_dialog import EngineDialog, free_name
from views.graphics_dialog import NOTES, ListDialog, categories

KINDS = ("text", "integer", "number", "length", "area", "volume", "angle",
         "yes_no")
CLASH = ("new", "active", "reviewed", "approved", "resolved")
SYSTEMS = ("cold_water", "hot_water", "sanitary", "vent", "rainwater",
           "power", "lighting", "data", "lightning")
CIRCUITS = ("power", "lighting", "data")


def _bodies(link) -> list:
    """The categories whose elements take room."""
    return [c for c in categories(link) if c[0] not in NOTES | {
        "room", "area", "topography", "mass", "cadimport", "shaft"}]


class OptionsDialog(EngineDialog):
    def __init__(self, window) -> None:
        super().__init__(window, window.viewport.scene.bim.word(
            "dlg-design-options"), (760, 520))

    def fill(self, box) -> None:
        link = self.link
        sets = link.query("options_list")["sets"]
        self.hint(box, self.word("opt-hint") if sets
                  else self.word("opt-no-sets"))
        phase, chosen, option = link.phase
        choices = [(None, self.word("opt-main-model")), *(
            (o["id"], f"{s['name']}: {o['name']}")
            for s in sets for o in s["options"])]
        box.addWidget(self.row(
            tr("Worked on in the model"), self.choice(option, choices, lambda
                v: self.do(bim_phases.show(phase, chosen, v)),
                tr("Worked on in the model")), None,
            self.button(self.word("opt-new-set"), lambda: self.do(
                "option_set_create", name=free_name(
                    [s["name"] for s in sets], lambda n: self.word(
                        "opt-default-set-name", n=n)), options=[
                            self.word("option-default-name", n=n)
                            for n in (1, 2)]))))
        table = self.grid(box, [self.word("prop-name"),
                                self.word("opt-primary"),
                                self.word("opt-elements"), ""])
        ids = [number(element_id(g)) for g in bim_types.selected(
            self._window.viewport.scene)]
        for s in sets:
            self.line(
                table, self.edit(s["name"], lambda t, s=s: self.do(
                    "option_set_rename", set=s["id"], name=t),
                    self.word("opt-set")), "", "", self.row(
                        self.small("plus", self.word("opt-add-option"),
                                   lambda s=s: self.do("option_create",
                                                       set=s["id"])),
                        self.small("join", self.word("opt-accept-primary-tip"),
                                   lambda s=s: self.do(
                                       "option_accept_primary",
                                       set=s["id"])),
                        self.small("delete", self.word("opt-delete-set-tip"),
                                   lambda s=s: self.do("option_set_delete",
                                                       set=s["id"]))))
            for o in s["options"]:
                name = self.edit(o["name"], lambda t, o=o: self.do(
                    "option_set", option=o["id"], name=t),
                    self.word("prop-name"))
                self.line(
                    table, self.row("      ", name),
                    self.check(o["primary"], lambda _on, o=o: self.do(
                        "option_set", option=o["id"], primary=True), "",
                        f"{o['name']} · " + self.word("opt-primary")),
                    str(o["elements"]), self.row(
                        self.small("group-add", tr("Put the selected "
                                                   "elements in it"),
                                   lambda o=o: self.do(
                                       "elements_option_set", ids=ids,
                                       option=o["id"]), bool(ids)),
                        self.small("delete", self.word("opt-delete-option"),
                                   lambda o=o: self.do("option_delete",
                                                       option=o["id"]),
                                   not o["primary"])))


class ClashDialog(ListDialog):
    empty = "clash-empty"

    def __init__(self, window) -> None:
        self._closed = False
        super().__init__(window, window.viewport.scene.bim.word("dlg-clash"),
                         (980, 640))

    def rows(self) -> list[dict]:
        return self.link.query("clash_tests_list")

    def buttons(self) -> list:
        there = self.picked is not None
        return [
            self.button(self.word("clash-test-add"), lambda: self.made(
                self.do("clash_test_create", name=free_name(
                    [t["name"] for t in self.rows()], lambda n: self.word(
                        "clash-default-name", n=n))))),
            self.button(tr("Remove"), lambda: self.do(
                "clash_test_delete", test=self.picked), on=there)]

    def show_one(self, box, one: dict) -> None:
        def put(**what):
            self.do("clash_test_set", test=one["id"], **what)
        self.field(box, "prop-name", self.edit(
            one["name"], lambda t: put(name=t), self.word("prop-name")))
        self.hint(box, self.word("clash-hint"))
        both = QHBoxLayout()
        for side in ("a", "b"):
            half = QVBoxLayout()
            self.hint(half, self.word("clash-set-" + side) + (
                "" if one[side] else ": " + self.word(
                    "clash-all-categories")))
            half.addWidget(self._set(one[side], self.word(
                "clash-set-" + side), lambda v, side=side: put(**{side: v})))
            both.addLayout(half)
        box.addLayout(both)
        ran = (self.word("clash-last-run", date=one["last_run"])
               if one["last_run"] else self.word("clash-never-run"))
        box.addWidget(self.row(
            self.word("clash-tolerance"), self.number(
                one["tolerance"] * 1000, lambda v: put(tolerance=v / 1000),
                0.0, 1000.0, " mm", 1, self.word("clash-tolerance")), ran,
            None, self.button(self.word("clash-run"), lambda: self.do(
                "clash_test_run", test=one["id"]))))
        found = self.link.query("clash_test_get", test=one["id"])["clashes"]
        shown = [c for c in found if self._closed
                 or c["status"] not in ("approved", "resolved")]

        def closed(on) -> None:
            self._closed = on
            self.refresh()
        box.addWidget(self.row(
            f"{self.word('clash-clashes')}: {len(found)}", self.check(
                self._closed, closed, self.word("clash-show-closed")), None,
            self.button(self.word("bcf-export", count=len(found)),
                        lambda: self._bcf(one), on=bool(found))))
        if not shown:
            self.hint(box, self.word("clash-none") if one["last_run"]
                      else self.word("clash-run-first"))
            box.addStretch(1)
            return
        table = self.grid(box, ["#", self.word("clash-element-a"), self.word(
            "clash-element-b"), self.word("clash-depth"), self.word(
                "clash-status"), self.word("clash-note"), ""], (5,))
        table.setMinimumHeight(220)
        states = [(s, self.word("clash-status-" + s)) for s in CLASH]
        for c in shown:
            def mark(c=c, **what):
                self.do("clash_set", test=one["id"], clashes=[c["number"]],
                        **what)
            self.line(
                table, str(c["number"]), self._named(c["a"]),
                self._named(c["b"]), fmt_len(c["depth"]),
                self.choice(c["status"], states, lambda v, mark=mark: mark(
                    status=v), self.word("clash-status")),
                self.edit(c["note"], lambda t, mark=mark: mark(note=t),
                          self.word("clash-note")),
                self.small("search", self.word("clash-show"),
                           lambda c=c: self._show(c)))

    def _set(self, chosen, name: str, send) -> QListWidget:
        """The categories of one side of the test, ticked."""
        some = QListWidget()
        some.setAccessibleName(name)
        some.setFixedHeight(150)
        for key, text in _bodies(self.link):
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, key)
            item.setCheckState(Qt.Checked if key in chosen
                               else Qt.Unchecked)
            some.addItem(item)
        some.itemChanged.connect(lambda _i: send([
            some.item(k).data(Qt.UserRole) for k in range(some.count())
            if some.item(k).checkState() == Qt.Checked]))
        return some

    def _named(self, side: dict) -> str:
        if not side.get("type"):
            return self.word("clash-deleted", id=side["id"])
        return f"{side['mark'] or side['type']} [{side['id']}]"

    def _show(self, clash: dict) -> None:
        """The two elements selected, and looked at."""
        link = self.link
        groups = [link.shown[i].group for i in (
            link.id_of(clash[s]["id"]) for s in "ab") if i in link.shown]
        viewport = self._window.viewport
        viewport.scene.selection.clear()
        viewport.scene.selection.update(groups)
        viewport.notify_scene_changed()
        self._window._on_zoom_selection()

    def _bcf(self, one: dict) -> None:
        path, _kind = QFileDialog.getSaveFileName(
            self, self.windowTitle(), f"{one['name']}.bcf", "BCF (*.bcf)")
        if path:
            try:
                self.link.write("bcf_export", tests=[one["id"]], path=path)
            except (EngineError, EngineRefused) as exc:
                self.wrong.setText(str(exc))


class RevisionsDialog(EngineDialog):
    def __init__(self, window) -> None:
        super().__init__(window, window.viewport.scene.bim.word(
            "dlg-revisions"), (980, 460))

    def fill(self, box) -> None:
        known = self.link.query("revisions_list")
        rows = known["revisions"]
        self.hint(box, self.word("rev-hint") if rows
                  else self.word("rev-empty"))
        box.addWidget(self.row(
            self.word("rev-numbering"), self.choice(known["numbering"], [
                (n, self.word("rev-numbering-" + n))
                for n in ("numeric", "alphabetic")], lambda v: self.do(
                    "revision_set", numbering=v),
                self.word("rev-numbering")), None,
            self.button(self.word("rev-add"), lambda: self.do(
                "revision_create", date=date.today().isoformat()), self.word("rev-add-tip"))))
        fields = ("date", "description", "issued_by", "issued_to")
        table = self.grid(box, [self.word("rev-number"), *(
            self.word("rev-" + f.replace("_", "-")) for f in fields),
            self.word("rev-issued"), self.word("rev-clouds"), ""], (2, 3, 4))
        for k, r in enumerate(rows):
            def put(r=r, **what):
                self.do("revision_set", revision=r["id"], **what)
            other = rows[k - 1] if k else rows[1] if len(rows) > 1 else None

            def drop(r=r, other=other):
                self.do("revision_delete", revision=r["id"], **(
                    {} if not r["clouds"] else {"move_to": other["id"]}
                    if other else {"delete_clouds": True}))
            self.line(
                table, r["number"], *(self.edit(
                    r[f] or "", lambda t, f=f, put=put: put(**{f: t}),
                    self.word("rev-" + f.replace("_", "-")))
                    for f in fields),
                self.check(r["issued"], lambda on, put=put: put(issued=on),
                           "", self.word("rev-issued")),
                str(r["clouds"]), self.row(
                    self.small("chevron-up", self.word("rev-earlier"),
                               lambda put=put, k=k: put(index=k), k > 0),
                    self.small("chevron-down", self.word("rev-later"),
                               lambda put=put, k=k: put(index=k + 2),
                               k + 1 < len(rows)),
                    self.small("delete", self.word(
                        "rev-delete", number=r["number"]), drop)))


class ZonesDialog(ListDialog):
    empty = "zone-empty"

    def __init__(self, window) -> None:
        super().__init__(window, window.viewport.scene.bim.word("dlg-zones"),
                         (720, 480))

    def rows(self) -> list[dict]:
        return self.link.query("zones_list")

    def _rooms(self) -> list:
        return [number(element_id(g)) for g in bim_types.selected(
            self._window.viewport.scene, "room")]

    def buttons(self) -> list:
        rooms = self._rooms()
        there = self.picked is not None and bool(rooms)
        return [
            self.button(self.word("zone-add"), lambda: self.made(self.do(
                "zone_create", rooms=rooms, name=free_name(
                    [z["name"] for z in self.rows()], lambda n: self.word(
                        "zone-default-name", n=n)))),
                self.word("zone-add-tip", count=len(rooms))),
            self.button(self.word("zone-assign", count=len(rooms)),
                        lambda: self.do("zone_set", zone=self.picked,
                                        add=rooms), on=there),
            self.button(self.word("zone-unassign", count=len(rooms)),
                        lambda: self.do("zone_set", zone=self.picked,
                                        remove=rooms), on=there)]

    def show_one(self, box, one: dict) -> None:
        def put(**what):
            self.do("zone_set", zone=one["id"], **what)
        self.hint(box, self.word("zone-hint"))
        self.field(box, "prop-name", self.edit(
            one["name"], lambda t: put(name=t), self.word("prop-name")))
        self.field(box, "zone-number", self.edit(
            one["number"], lambda t: put(number=t),
            self.word("zone-number")))
        self.field(box, "zone-description", self.edit(
            one["description"], lambda t: put(description=t),
            self.word("zone-description")))
        self.field(box, "vg-color", self.row(self.color(
            one["color"], lambda v: v and put(color=v),
            self.word("vg-color")), None))
        self.field(box, "zone-area", self.row(
            localized(f"{one['area']:.2f} m²"), None))
        self.field(box, "zone-rooms", self.row(", ".join(
            f"{r['number']} {r['name']}".strip() for r in one["rooms"])
            or "—", None))
        box.addWidget(self.row(None, self.button(
            self.word("zone-delete", name=one["name"]),
            lambda: self.do("zone_delete", zone=one["id"]))))
        box.addStretch(1)


class ParametersDialog(ListDialog):
    empty = "pp-none"

    def __init__(self, window) -> None:
        self._kind = "text"
        super().__init__(window, window.viewport.scene.bim.word(
            "dlg-parameters"), (820, 560))

    def rows(self) -> list[dict]:
        return self.link.query("parameters_list")

    def buttons(self) -> list:
        def kind(v) -> None:
            self._kind = v
        return [
            self.choice(self._kind, [(k, self.word(
                "param-type-" + k.replace("_", "-"))) for k in KINDS], kind,
                self.word("pp-kind")),
            self.button(self.word("pp-add"), lambda: self.made(self.do(
                "parameter_create", kind=self._kind, categories=sorted({
                    self.link.row(element_id(g))["category"]
                    for g in bim_types.selected(self._window.viewport.scene)}
                    or {"wall"}), name=free_name(
                        [p["name"] for p in self.rows()], lambda n: self.word(
                            "pp-default-name", n=n)))),
                self.word("pp-add-tip")),
            self.button(self.word("pp-delete"), lambda: self.do(
                "parameter_delete", parameter=self.picked),
                on=self.picked is not None)]

    def show_one(self, box, one: dict) -> None:
        def put(**what):
            self.do("parameter_set", parameter=one["id"], **what)
        self.hint(box, self.word("pp-hint"))
        for key, word in (("name", "prop-name"),
                          ("description", "pp-description"),
                          ("group", "pp-group"), ("pset", "pp-pset")):
            self.field(box, word, self.edit(
                one[key], lambda t, key=key: put(**{key: t}),
                self.word(word)))
        self.field(box, "pp-kind", self.row(
            self.word("param-type-" + one["kind"].replace("_", "-"))
            + "  ·  " + self.word("pp-on-type" if one["by_type"]
                                  else "pp-on-instance"), None))
        self.hint(box, self.word("pp-categories"))
        self.ticks(box, one["categories"], _bodies(self.link),
                   lambda v: v and put(categories=v))
        box.addStretch(1)


class SystemsDialog(ListDialog):
    empty = "systems-plumbing"

    def __init__(self, window) -> None:
        super().__init__(window, window.viewport.scene.bim.word(
            "dlg-systems"), (820, 560))

    def rows(self) -> list[dict]:
        rows = self.link.query("systems_list")
        for r in rows:
            r["label"] = r["name"]
        return [{**r, "name": f"{r['code']}  {r['name']}".strip(),
                 "own": r["name"]} for r in rows]

    def buttons(self) -> list:
        def add(kind):
            return lambda: self.made(self.do("system_create", kind=kind))
        return [self.button(self.word("systems-add-" + word), add(kind))
                for word, kind in (("system", "cold_water"),
                                   ("circuit", "power"),
                                   ("cabling", "data"),
                                   ("lightning", "lightning"))]

    def show_one(self, box, one: dict) -> None:
        link = self.link

        def put(**what):
            self.do("system_set", system=one["id"], params=what)
        self.field(box, "prop-name", self.edit(
            one["own"], lambda t: put(name=t), self.word("prop-name")))
        self.field(box, tr("Code"), self.edit(
            one["code"], lambda t: put(code=t), tr("Code")))
        circuit = one["kind"] in CIRCUITS
        kinds = [k for k in SYSTEMS if (k in CIRCUITS) == circuit]
        self.field(box, tr("Kind"), self.row(self.choice(
            one["kind"], [(k, self.word("system-" + k.replace("_", "-")))
                          for k in kinds], lambda v: put(kind=v),
            tr("Kind")), None))
        self.field(box, "vg-color", self.row(self.color(
            one["color"], lambda v: v and put(color=v),
            self.word("vg-color")), None))
        if circuit:
            sorts = {t["id"]: t["sort"] or "" for t in link.project["types"]}
            boards = [(int(n), row["mark"] or f"E{n}")
                      for n, row in link.project["elements"].items()
                      if sorts.get(row["type"]) in ("DevicePanel",
                                                    "DeviceRack")]
            self.field(box, "prop-panel", self.row(self.choice(
                one["panel"], [(None, "—"), *boards],
                lambda v: put(panel=v), self.word("prop-panel")), None))
            self.field(box, "prop-voltage", self.row(self.number(
                one["voltage"], lambda v: put(voltage=v), 1.0, 1000.0, " V",
                0, self.word("prop-voltage")), None))
        facts = [f"{tr('Elements')}: {one['elements']}",
                 f"{tr('Length (m)')}: "
                 + localized(f"{one['length']:.2f}")]
        if circuit:
            facts += [f"{tr('Power (VA)')}: "
                      + localized(f"{one.get('power_va', 0):g}"),
                      f"{tr('Current (A)')}: "
                      + localized(f"{one.get('current_a', 0):.1f}")]
        self.hint(box, "   ·   ".join(facts))
        ids = [number(element_id(g)) for g in bim_types.selected(
            self._window.viewport.scene)]
        box.addWidget(self.row(
            self.button(tr("Put the selected elements in it"), lambda:
                        self.do("system_assign", system=one["id"],
                                elements=ids), on=bool(ids)),
            self.button(tr("Take the selected elements out"), lambda:
                        self.do("system_assign", system=one["id"],
                                elements=ids, remove=True), on=bool(ids)),
            None, self.button(tr("Remove"), lambda: self.do(
                "system_delete", system=one["id"]))))
        box.addStretch(1)

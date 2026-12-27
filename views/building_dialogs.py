# SPDX-License-Identifier: GPL-3.0-or-later
"""More windows over the BIM project: its information and units, the finishes
of the rooms, the series of pipe and the pressure in a network."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem

from core import bim_types
from core.bim_engine import EngineError, EngineRefused
from core.bim_link import BimCommand, element_id, number
from core.i18n import tr
from core.units import localized
from views.engine_dialog import EngineDialog, free_name
from views.graphics_dialog import ListDialog

INFO = ("name", "number", "client", "address", "author")
#: The units of each quantity, by the engine's names.
UNITS = {
    "length": (("Millimeter", "mm"), ("Centimeter", "cm"), ("Meter", "m"),
               ("Foot", "ft"), ("Inch", "in"), ("FeetInches", "ft-in")),
    "area": (("SquareMeter", "m²"), ("SquareCentimeter", "cm²"),
             ("SquareFoot", "ft²")),
    "volume": (("CubicMeter", "m³"), ("Liter", "L"), ("CubicFoot", "ft³")),
    "slope": (("Percent", "%"), ("Degrees", "°"), ("RisePer12", ":12"))}
SURFACES = {"floor": "square_metre", "wall": "square_metre",
            "ceiling": "square_metre", "base": "metre"}
MEASURES = {"square_metre": "m²", "metre": "m", "each": "un"}


def _amount(value: float, unit: str) -> str:
    return localized(f"{value:.2f} {unit}")


class InfoDialog(EngineDialog):
    def __init__(self, window) -> None:
        super().__init__(window, window.viewport.scene.bim.word(
            "dlg-project-info"), (560, 420))

    def fill(self, box) -> None:
        known = self.link.query("project_info")
        table = self.grid(box, [self.word("vg-property"),
                                self.word("vg-value")], (1,))
        for key in INFO:
            word = self.word("info-" + key)
            self.line(table, word, self.edit(
                known[key], lambda t, key=key: self.do(
                    "project_info_set", **{key: t}), word))
        for name, value in known["fields"].items():
            self.line(table, name, self.edit(
                value, lambda t, name=name: self.do(
                    "project_info_set", fields={name: t or None}), name))
        box.addWidget(self.row(None, self.button(
            self.word("info-add-field"), lambda: self.do(
                "project_info_set", fields={free_name(
                    known["fields"], lambda n: self.word("info-new-field")
                    + f" {n}"): " "}))))


class UnitsDialog(EngineDialog):
    def __init__(self, window) -> None:
        super().__init__(window, window.viewport.scene.bim.word("dlg-units"),
                         (560, 420))

    def fill(self, box) -> None:
        known = self.link.query("units_get")
        self.hint(box, self.word("units-intro"))
        table = self.grid(box, [
            self.word("units-quantity"), self.word("units-unit"),
            self.word("units-decimals"), self.word("units-symbol")])
        for key, units in UNITS.items():
            now, word = known[key], self.word("units-" + key)
            if word.startswith("units-"):
                word = self.word("col-" + key)

            def put(key=key, now=now, **what):
                self.do("units_set", values={key: {**now, **what}})
            self.line(
                table, word, self.choice(now["unit"], units, lambda v,
                                         put=put: put(unit=v), word),
                self.number(now["decimals"], lambda v, put=put: put(
                    decimals=int(v)), 0, 6, "", 0,
                    f"{word} · " + self.word("units-decimals")),
                self.row(self.check(now["symbol"], lambda on, put=put: put(
                    symbol=on), "", f"{word} · "
                    + self.word("units-symbol")), None))
        box.addWidget(self.row(None, self.button(
            self.word("units-reset"),
            lambda: self.do("units_set", preset="metric"))))


class FinishesDialog(EngineDialog):
    def __init__(self, window) -> None:
        link = window.viewport.scene.bim
        super().__init__(window, link.word("fm-page-finishes"), (820, 520), [
            (link.word("fm-page-finishes"), "finishes"),
            (link.word("fm-page-schemes"), "schemes")])

    def _rooms(self) -> list:
        return [number(element_id(g)) for g in bim_types.selected(
            self._window.viewport.scene, "room")]

    def finishes(self, box) -> None:
        known = self.link.query("finish_index")["finishes"]
        rooms = self._rooms()
        if not known:
            self.hint(box, self.word("fm-select-finish"))
        kinds = [(s, self.word("fm-surface-" + s)) for s in SURFACES]
        add = self.choice(None, kinds, lambda s: self.do(
            "finish_create", surface=s, unit=SURFACES[s]),
            self.word("fm-new"))
        add.setPlaceholderText(self.word("fm-new"))
        box.addWidget(self.row(None, add))
        table = self.grid(box, [
            self.word("fm-name"), self.word("fm-surface"),
            self.word("fm-description"), self.word("zone-rooms"),
            tr("Total"), ""], (0, 2))
        for f in known:
            def put(f=f, **what):
                self.do("finish_set", finish=f["id"], **what)
            unit = MEASURES.get(f["unit"], "")
            self.line(
                table, self.edit(f["name"], lambda t, put=put: put(name=t),
                                 self.word("fm-name")),
                dict(kinds).get(f["surface"], f["surface"]),
                self.edit(f["description"], lambda t, put=put: put(
                    description=t), self.word("fm-description")),
                str(len(f["rooms"])), _amount(f["total"], unit), self.row(
                    self.small("paint", tr("Finish the selected rooms with "
                                           "it"), lambda f=f: self.do(
                        "room_finish_set", rooms=rooms, finish=f["id"],
                        surface=f["surface"]), bool(rooms)),
                    self.small("delete", tr("Remove"), lambda f=f: self.do(
                        "finish_delete", finish=f["id"]),
                        not f["rooms"])))
        self.hint(box, tr("Select the rooms in the model to finish them."))

    def schemes(self, box) -> None:
        known = self.link.query("finish_scheme_list")["schemes"]
        finishes = self.link.query("finish_list")["finishes"]
        rooms = self._rooms()
        if not known:
            self.hint(box, self.word("fm-scheme-needs-finish"))
        box.addWidget(self.row(None, self.button(
            self.word("fm-new"), lambda: self.do(
                "finish_scheme_create", surfaces={
                    finishes[0]["surface"]: finishes[0]["id"]}),
            on=bool(finishes))))
        table = self.grid(box, [self.word("fm-name"), *(
            self.word("fm-surface-" + s) for s in SURFACES),
            self.word("zone-rooms"), ""])
        for s in known:
            worn = {k: v["id"] if isinstance(v, dict) else v
                    for k, v in s["surfaces"].items()}

            def put(s=s, **what):
                self.do("finish_scheme_set", scheme=s["id"], **what)

            def wear(v, surface, worn=worn, put=put):
                new = {**worn, surface: v}
                put(surfaces={k: x for k, x in new.items() if x is not None})
            self.line(
                table, self.edit(s["name"], lambda t, put=put: put(name=t),
                                 self.word("fm-name")),
                *(self.choice(worn.get(k), [
                    (None, self.word("fm-not-set")), *(
                        (f["id"], f["name"]) for f in finishes
                        if f["surface"] == k)], lambda v, k=k, wear=wear:
                    wear(v, k), self.word("fm-surface-" + k))
                  for k in SURFACES), str(s["rooms"]), self.row(
                    self.small("paint", tr("Finish the selected rooms with "
                                           "it"), lambda s=s: self.do(
                        "room_finish_set", rooms=rooms, scheme=s["id"]),
                        bool(rooms)),
                    self.small("delete", tr("Remove"), lambda s=s: self.do(
                        "finish_scheme_delete", scheme=s["id"]))))


class PipeSeriesDialog(ListDialog):
    """The built-in series, those of the project first, and the sizes to make
    pipe types of."""

    empty = "vg-no-filters"

    def __init__(self, window) -> None:
        super().__init__(window, tr("Pipe Series"), (860, 520))

    def rows(self) -> list[dict]:
        mine = {s["code"]: s
                for s in self.link.query("pipe_series_list")["series"]}
        out = [{**s, "id": s["code"], "mine": mine.get(s["code"])}
               for s in self.link.query("pipe_catalog")["series"]]
        out += [{**s, "id": s["code"], "mine": s} for code, s in mine.items()
                if code not in {o["code"] for o in out}]
        out.sort(key=lambda s: (s["mine"] is None, s["name"].casefold()))
        return [{**s, "name": ("✓ " if s["mine"] else "") + s["name"]}
                for s in out]

    def show_one(self, box, one: dict) -> None:
        for name, value in ((tr("Code"), one["code"]),
                            (tr("Standard"), one.get("standard")),
                            (tr("Material"), one.get("material")),
                            (tr("Pressure class"), one.get("pressure"))):
            self.field(box, name, self.row(str(value or "—"), None))
        has = {self.link.query("type_get", type=n)["params"].get("size")
               for n in (one["mine"] or {}).get("types", ())}
        self.hint(box, tr("Tick the sizes to use as pipe types."))
        some = QListWidget()
        some.setAccessibleName(tr("Sizes"))
        for size in one["sizes"]:
            item = QListWidgetItem(size)
            there = size in has
            item.setCheckState(Qt.Checked if there else Qt.Unchecked)
            if there:
                item.setFlags(item.flags() & ~Qt.ItemIsUserCheckable)
            some.addItem(item)
        box.addWidget(some, 1)

        def bring() -> None:
            new = [some.item(k).text() for k in range(some.count())
                   if some.item(k).checkState() == Qt.Checked
                   and some.item(k).flags() & Qt.ItemIsUserCheckable]
            if one["mine"]:
                def work(link, _scene):
                    for size in new:
                        link.run("pipe_type_create", series=one["code"],
                                 size=size)
                self.do(BimCommand(work))
            else:
                self.do("pipe_series_import", code=one["code"],
                        sizes=new or None)
        box.addWidget(self.row(None, self.button(
            tr("Use in the project"), bring)))


class PressureDialog(EngineDialog):
    """From the source to each outlet: both picked in the model."""

    def __init__(self, window) -> None:
        self._source: int | None = None
        self._outlets: dict = {}
        self._pressure, self._least = 100.0, 0.0
        self._method = "hazen_williams"
        super().__init__(window, tr("Pressure in the Network"), (860, 600))

    def _picked(self) -> list:
        link = self.link
        return [number(element_id(g)) for g in bim_types.selected(
            self._window.viewport.scene)
            if link.row(element_id(g))["category"] in ("pipe", "component")]

    def _where(self, n: int, end: str) -> dict:
        """The element, and for a pipe which of its ends."""
        known = self.link.query("element_get", id=n)["params"]
        out = {"element": n}
        if end in known:
            out["point"] = known[end][:2]
        return out

    def _named(self, n: int) -> str:
        row = self.link.project["elements"].get(str(n), {})
        kind = next((t["name"] for t in self.link.project["types"]
                     if t["id"] == row.get("type")), "")
        return f"{row.get('mark') or kind} [{n}]"

    def fill(self, box) -> None:
        there = self.link.project["elements"]
        self._outlets = {n: f for n, f in self._outlets.items()
                         if str(n) in there}
        if str(self._source) not in there:
            self._source = None
        self.hint(box, tr("Select a pipe or a fixture in the model and say "
                          "what it is: the source, or an outlet with its "
                          "flow."))

        def source() -> None:
            if self._picked():
                self._source = self._picked()[0]
            self.refresh()

        def outlet() -> None:
            for n in self._picked():
                self._outlets.setdefault(n, 1.0)
            self.refresh()

        def keep(name):
            def to(v) -> None:
                setattr(self, name, v)
                self.refresh()
            return to
        box.addWidget(self.row(
            self.button(tr("Selected is the source"), source),
            self.button(tr("Selected are outlets"), outlet), None,
            tr("Pressure at the source"), self.number(
                self._pressure, keep("_pressure"), 0, 10000, " kPa", 1,
                tr("Pressure at the source")),
            tr("Least at the outlets"), self.number(
                self._least, keep("_least"), 0, 10000, " kPa", 1,
                tr("Least at the outlets"))))
        box.addWidget(self.row(
            tr("Method"), self.choice(self._method, [
                ("hazen_williams", "Hazen-Williams"),
                ("darcy_weisbach", "Darcy-Weisbach")], keep("_method"),
                tr("Method")), None, tr("Source") + ": " + (
                    self._named(self._source) if self._source else "—")))
        answer = self._worked()
        after = {}
        if answer:
            for o in answer["outlets"]:
                after.update(dict.fromkeys(o["elements"], o))
        both = QHBoxLayout()
        table = self.grid(both, [tr("Outlet"), tr("Flow (m³/h)"),
                                 tr("Pressure (kPa)"), ""])
        for n, flow in self._outlets.items():
            def say(v, n=n):
                self._outlets[n] = v
                self.refresh()

            def drop(n=n):
                del self._outlets[n]
                self.refresh()
            got = after.get(n)
            self.line(table, self._named(n), self.number(
                flow, say, 0, 10000, "", 3, tr("Flow (m³/h)")),
                (localized(f"{got['pressure_kpa']:.1f}")
                 + ("" if got["ok"] else "  ⚠")) if got else "—",
                self.small("close", tr("Remove"), drop))
        pipes = self.grid(both, [tr("Pipe"), tr("Flow (m³/h)"),
                                 tr("Speed (m/s)"), tr("Loss (m)")])
        for p in (answer or {}).get("pipes", ()):
            if p["flow_m3_h"]:
                self.line(pipes, self._named(p["id"]), *(
                    localized(f"{v:.2f}") for v in (
                        p["flow_m3_h"], p["speed_m_s"], p["friction_m"]
                        + p["fittings_m"])))
        box.addLayout(both, 1)
        if answer:
            self.hint(box, tr(
                "The source must give {n} kPa for the farthest outlet.",
                n=localized(f"{answer['required_kpa']:.1f}")))

    def _worked(self) -> dict | None:
        if self._source is None or not self._outlets:
            return None
        try:
            return self.link.query(
                "pipe_hydraulics", source=self._where(self._source, "start"),
                source_pressure=self._pressure, method=self._method,
                outlet_pressure=self._least, outlets=[
                    {**self._where(n, "end"), "flow": f}
                    for n, f in self._outlets.items() if f > 0])
        except (EngineError, EngineRefused) as exc:
            self.wrong.setText(str(exc))
            return None

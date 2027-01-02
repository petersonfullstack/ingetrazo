# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows that make the structure ready to be analysed: its loads and
how they combine, how it was read from the drawing and what is wrong with it,
its first sizes, and storeys copied or tied to one another."""
from __future__ import annotations

import copy

import math

from PySide6.QtCore import QItemSelectionModel
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QFileDialog, QHeaderView, QLabel, QLineEdit,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from core import (calc_columns, calc_criteria, calc_loads, calc_model, calc_store,
                  combinations, levels, nbr6120, presize, storeys)
from core.calc_model import STOPS, TABLE
from core.history import CommandRejected
from core.i18n import tr
from views.calc_dialogs import CalcDialog, number_text
from views.calc_plan import PlanView

RED, AMBER, GREEN = "#d64545", "#c98a1b", "#2e9d62"
SORTS = {"home": "Homes and places few go in",
         "public": "Many people, or equipment that stays",
         "store": "Storage, garages, libraries and roofs"}
#: Of a case of the user's own: its loads are weights, down.
NATURES = {"dead": "Permanent", "use": "Of use",
           "special": "Special, of short stay",
           "exceptional": "Exceptional (explosion, a fall)"}
#: What of a column stays in place when its section changes, in plan.
KEEPS = {"middle": "The middle", "left": "The left face",
         "right": "The right face", "low": "The lower face",
         "high": "The upper face", "low-left": "The lower left corner",
         "low-right": "The lower right corner",
         "high-left": "The upper left corner",
         "high-right": "The upper right corner"}
HEADS = {"own": "Own weight", "finish": "Finishes and roofs",
         "walls": "Walls", "hand": "By hand", "use": "Of use"}


def table_choices(table: dict, none: str, own=None) -> list:
    rows = [(None, none), *((k, f"{tr(n)} ({number_text(v, 2)})")
                            for k, (n, v) in table.items())]
    if isinstance(own, (int, float)):
        rows.append((own, tr("Yours: {q} kN/m²", q=number_text(own, 2))))
    return rows


class ModelDialog(CalcDialog):
    """A window over the structure as the analysis has it, with the storey
    being looked at."""

    def __init__(self, *args, **more) -> None:
        self.structure = None
        self._storey = ""
        self.picked: int | None = None
        super().__init__(*args, **more)

    def read(self) -> None:
        self.criteria = calc_criteria.of(self._scene)
        self.structure = calc_model.now(self._scene)
        s = self.structure
        if s and self._storey not in {st.key for st in s.storeys}:
            self._storey = s.storeys[0].key if s.storeys else ""

    @property
    def storey(self):
        return next((st for st in self.structure.storeys
                     if st.key == self._storey), None)

    def ready(self, box) -> bool:
        """Whether there is something to show; what to do first, said."""
        if self.criteria is None:
            self.hint(box, tr("Confirm the project's criteria first: the "
                              "structure needs its concrete."))
            box.addWidget(self.row(self.button(
                tr("Project Criteria"), self.to_criteria), None))
            box.addStretch(1)
            return False
        if not self.structure.storeys:
            self.hint(box, tr("There is no structure in the project yet: draw "
                              "its columns, beams and slabs."))
            box.addStretch(1)
            return False
        return True

    def storey_choice(self) -> QWidget:
        return self.choice(self._storey, [
            (st.key, f"{st.name} · {number_text(st.z, 2)} m")
            for st in reversed(self.structure.storeys)], self._to_storey,
            tr("Storey"))

    def _to_storey(self, key: str) -> None:
        self._storey = key
        self.later()

    def tied(self, box, level: str) -> bool:
        """Whether what is said of a level is a copy of another's, and where
        to say it."""
        of = storeys.master(self._scene, level)
        if of is None:
            return False
        names = {lv["id"]: lv["name"] for lv in levels.levels_of(
            self._scene)}
        self.hint(box, tr("{name} is tied to {of}: say it there, or untie "
                          "them in the Levels tab.", name=names[level],
                          of=names[of]))
        return True

    def plan(self) -> PlanView:
        """The plan of the storey, kept from one filling to the next."""
        old = getattr(self, "_plan", None)
        new = PlanView()
        if old is not None:
            new._zoom, new._pan = old._zoom, old._pan
            new.structure, new.storey = self.structure, old.storey
        new.show_storey(self.structure, self._storey)
        if self.picked is not None:
            new.chosen = {self.picked}
        new.picked.connect(self.pick)
        self._plan = new
        return new

    def pick(self, piece: int) -> None:
        self.picked = piece
        self.show_piece(piece)
        self.later()

    def show_piece(self, piece: int) -> None:
        """The piece selected in the model too."""
        link, viewport = self.link, self._window.viewport
        i = link.id_of(piece)
        if viewport.scene is self._scene and i in link.shown:
            self._scene.selection.clear()
            self._scene.selection.add(link.shown[i].group)
            viewport.notify_scene_changed()

    def try_to(self, make) -> bool:
        """What ``make`` gives, done; what the code does not take is told."""
        try:
            command = make()
        except (calc_loads.Refused, calc_criteria.Refused) as why:
            self.wrong.setText(str(why))
            self.later()
            return False
        return self.apply(command)


# ---- the loads -----------------------------------------------------------------------

class FactorsPage:
    """The factors of each limit state and the combinations of the user, in
    the windows that have them (:class:`ModelDialog`)."""

    _code, _mine = "concrete", 0

    def factors(self, box) -> None:
        """The factors of each limit state, and combinations of one's own."""
        if not self.ready(box):
            return
        own = self.by_hand.get("factors") or {}
        heads = [tr("Permanent"), tr("Of use"), tr("Wind"), tr("Temperature")]
        box.addWidget(self.row(tr("Ultimate limit state"), self.choice(
            self._code, [("concrete", tr("concrete (NBR 6118)")), (
                "steel", tr("steel (NBR 8800:2024)"))], lambda v: (setattr(
                    self, "_code", v), self.later()), tr("For")), None))
        left, right = QWidget(), QWidget()
        side, other = QVBoxLayout(left), QVBoxLayout(right)
        side.setContentsMargins(0, 0, 6, 0)
        other.setContentsMargins(6, 0, 0, 0)
        table = self.grid(side, [tr("Combination"), *heads], (0,))
        table.verticalHeader().setDefaultSectionSize(34)
        gamma = own.get("gamma") or {}
        under = False
        for kind, words in (("normal", "Normal"), ("special", "Special, of "
                            "short stay"), ("exceptional", "Exceptional")):
            usual = combinations.GAMMA[self._code][kind]
            said = (gamma.get(self._code) or {}).get(kind) or [None] * 4

            def put(k, v, kind=kind, said=said, usual=usual) -> None:
                new = list(said)
                new[k] = None if not v or v == usual[k] else v
                mine = {**(gamma.get(self._code) or {}), kind: new}
                mine = {q: r for q, r in mine.items() if any(
                    x is not None for x in r)}
                all_ = {**gamma, self._code: mine}
                self.try_to(lambda: calc_loads.put_factors(
                    self._scene, gamma={q: r for q, r in all_.items() if r}))
            under |= any(a is not None and a < b
                         for a, b in zip(said, usual))
            self.line(table, tr(words), *(self.number(
                said[k] or 0.0, lambda v, k=k, put=put: put(k, v), 0, 3, "",
                2, f"{tr(words)} · {heads[k]}", number_text(usual[k], 2))
                for k in range(4)))
        if under:
            label = QLabel("<b>" + tr(
                "A factor under the one of the code is the word of the "
                "engineer.") + "</b>")
            label.setStyleSheet(f"color: {AMBER}")
            label.setWordWrap(True)
            side.addWidget(label)
        table = self.grid(other, [tr("What loads of use and others are "
                                     "reduced by"), "ψ0", "ψ1", "ψ2"], (0,))
        table.verticalHeader().setDefaultSectionSize(34)
        psi = own.get("psi") or {}
        for sort, words in (*SORTS.items(), ("wind", "Wind"), (
                "heat", "Temperature")):
            usual = combinations.PSI[sort]
            said = psi.get(sort) or usual

            def give(k, v, sort=sort, said=said, usual=usual) -> None:
                new = list(said)
                new[k] = v
                rows = {q: r for q, r in psi.items() if q != sort}
                if tuple(new) != usual:
                    rows[sort] = new
                self.try_to(lambda: calc_loads.put_factors(
                    self._scene, psi=rows))
            self.line(table, tr(words), *(self.number(
                said[k], lambda v, k=k, give=give: give(k, v), 0, 1, "", 2,
                f"{tr(words)} · ψ{k}") for k in range(3)))
        for part in (left, right):
            part.setMinimumHeight(220)
        self.halves(box, left, right, (620, 600))
        self._cases(box)
        self._own_combos(box, own.get("mine") or [])

    def _own_combos(self, box, mine: list) -> None:
        cases = self.structure.cases

        def keep(rows) -> None:
            self.try_to(lambda: calc_loads.put_factors(self._scene,
                                                       mine=rows))

        def change(k, **more) -> None:
            keep([{**r, **more} if i == k else r for i, r in enumerate(mine)])
        named = combinations.groups(cases)
        if mine:
            self._mine = min(self._mine, len(mine) - 1)
            table = self.grid(box, [tr("Combination of your own"), tr("For"),
                                    tr("What adds up"), ""], (2,))
            table.setMaximumHeight(46 + 38 * min(len(mine), 4))
            for k, r in enumerate(mine):
                words = " + ".join(
                    f"{number_text(v, 2)} × {named[g][0]}"
                    for g, v in r["factors"].items() if g in named and v)
                self.line(table, self.edit(r["name"], lambda v, k=k: change(
                    k, name=v or tr("Mine")), tr("Name")), self.choice(
                        r["state"], [(s, tr(w)) for s, w in
                                     combinations.STATES.items()],
                        lambda v, k=k: change(k, state=v), tr("For")),
                    words or "—", self.row(self.button(
                        tr("Factors…"), lambda k=k: (setattr(
                            self, "_mine", k), self.later())), self.small(
                                "delete", tr("Remove"), lambda k=k: keep([
                                    q for i, q in enumerate(mine)
                                    if i != k]))))
            one = mine[self._mine]
            cells = []
            for key, (name, _ids) in named.items():
                cells += [name, self.number(
                    one["factors"].get(key) or 0.0, lambda v, key=key: change(
                        self._mine, factors={**one["factors"], key: v}), 0, 3,
                    "", 2, f"{one['name']} · {name}", "—")]
            for k in range(0, len(cells), 8):
                box.addWidget(self.row(f"<b>{one['name']}</b>" if not k
                                       else "", *cells[k:k + 8], None))
        box.addWidget(self.row(self.button(
            tr("Add a combination"), lambda: (setattr(
                self, "_mine", len(mine)), keep([*mine, {
                    "name": tr("Mine {n}", n=len(mine) + 1),
                    "state": "ultimate", "factors": {
                        k: 1.0 for k, (_n, ids) in named.items()
                        if any(c.id in ids and c.nature == "dead"
                               for c in cases)}}])), tr(
                                   "Worked out beside those of the code")),
            None))

    def _cases(self, box) -> None:
        """The cases of the user's own, with their factors."""
        table = self.grid(box, [tr("Case of your own"), tr("What it is"),
                                "γ", "ψ0", "ψ1", "ψ2", ""], (0,))
        for c in self.by_hand["cases"]:
            def put(c=c, **change) -> None:
                self.try_to(lambda: calc_loads.put_case(
                    self._scene, {**c, **change}))
            psi = list(c.get("psi") or combinations.PSI.get(
                c.get("sort") or c["nature"], (1.0, 1.0, 1.0)))
            gamma = c.get("gamma")
            free = c["nature"] in ("use", "wind", "heat")

            def share(v, k, put=put, psi=psi) -> None:
                put(psi=[*psi[:k], v, *psi[k + 1:]])
            self.line(
                table, self.edit(c["name"], lambda v, put=put: put(name=v),
                                 tr("Name")),
                self.choice(c["nature"], [(k, tr(v)) for k, v in
                                          NATURES.items()],
                            lambda k, put=put: put(
                                nature=k, psi=None, gamma=None, sort="store"
                                if k == "use" else ""), tr("What it is")),
                self.number(gamma or 0.0, lambda v, put=put: put(
                    gamma=v or None), 0.0, 3.0, "", 2, "γ", tr("the code's")),
                *(self.number(psi[k], lambda v, k=k, share=share: share(v, k),
                              0.0, 1.0, "", 2, f"ψ{k}") if free else "—"
                  for k in range(3)),
                self.small("delete", tr("Remove, with its loads"),
                           lambda c=c: self.apply(calc_loads.drop_case(
                               self._scene, c["id"]))))
        box.addWidget(self.row(self.button(tr("Add a case"), lambda: self
                               .try_to(lambda: calc_loads.put_case(
                                   self._scene, {
                                       "name": tr("Equipment"),
                                       "nature": "use", "sort": "store"})),
                               tr("A load of your own, with its own factors")
                               ), None))


class LoadsDialog(FactorsPage, ModelDialog):
    def __init__(self, window) -> None:
        self._new: dict = {"kind": "point", "value": 0.0, "nature": "dead",
                           "sort": "home"}
        self._placing: list | None = None
        #: While loads are given to the pieces clicked; the load by hand being
        #: moved; the combination of the user's own being changed.
        self._giving = False
        self._moving: dict | None = None
        self._mine = 0
        self._code, self._show = "concrete", "normal"
        #: What is in the form of each page: ``(where, key)``; and the place
        #: its use is being chosen from.
        self._row: dict = {}
        self._place_of: str | None = None
        super().__init__(window, tr("Loads"), (1240, 780), [
            (tr("Storeys"), "storeys"), (tr("Slabs and rooms"), "slabs"),
            (tr("Walls and roofs"), "walls"), (
                tr("Concrete walls and stairs"), "ground"), (
                    tr("By hand"), "hand"),
            (tr("Combinations"), "combos"), (tr("Factors"), "factors"),
            (tr("Sum"), "sums")])

    def read(self) -> None:
        super().read()
        self.kept = calc_loads.uses(self._scene)
        self.by_hand = calc_loads.by_hand(self._scene)

    # What a storey, a slab or a room says: a list, and the one picked below.
    def _list(self, box, page: str, rows, none: str) -> None:
        """``rows``: ``(name, where, key)``."""
        table = QTableWidget(len(rows), 7)
        table.setHorizontalHeaderLabels([
            tr("Where"), tr("Use"), "kN/m²", tr("On the slab"), tr("Under it"),
            tr("Partitions"), tr("Railing")])
        table.verticalHeader().hide()
        table.setShowGrid(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setSelectionMode(QTableWidget.SingleSelection)
        head = table.horizontalHeader()
        for c in range(7):
            head.setSectionResizeMode(c, QHeaderView.Stretch if c == 1
                                      else QHeaderView.ResizeToContents)
        keys = [(where, str(key)) for _n, where, key in rows]
        if self._row.get(page) not in keys:
            self._row[page] = keys[0] if keys else None
        for k, (name, where, key) in enumerate(rows):
            said = self.kept[where].get(str(key)) or {}
            use = nbr6120.USES.get(said.get("use") or "")
            cells = [name, f"{tr(nbr6120.PLACES[use.place])} · "
                     f"{tr(use.name)}" if use else none, number_text(max(
                         use.load(said.get("stock") or 0.0),
                         said.get("q") or 0.0), 2) if use else "—", *(
                             number_text(calc_loads.worth(table_, said[key_]),
                                         2) if key_ in said else "—"
                             for key_, table_ in (("finish", nbr6120.FLOORS),
                                                  ("under", nbr6120.UNDER))),
                     *(number_text(said[f], 2) if said.get(f) else "—"
                       for f in ("parts", "rail"))]
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if c == 1 and not use and where == "storeys":
                    item.setForeground(QColor(AMBER))
                table.setItem(k, c, item)
            if self._row[page] == (where, str(key)):
                table.selectRow(k)
        table.itemSelectionChanged.connect(
            lambda: self._to_row(page, keys[table.currentRow()]))
        box.addWidget(table, 1)
        if keys:
            self._form(box, rows[keys.index(self._row[page])], none)

    def _to_row(self, page: str, row: tuple) -> None:
        if row != self._row.get(page):
            self._row[page], self._place_of = row, None
            if row[0] == "slabs":
                self.picked = int(row[1])
            self.later()

    def pick(self, piece: int) -> None:
        """A slab clicked in the plan is the one in the form."""
        if self._giving and self._pages[self.tabs.currentIndex()][
                1] == "hand":
            self._given(piece)
            return
        if any(p.piece == piece for p in self.structure.panels):
            self._row["slabs"], self._place_of = ("slabs", str(piece)), None
        super().pick(piece)

    def _form(self, box, row, none: str) -> None:
        name, where, key = row
        if self.tied(box, key if where == "storeys" else self.storey.level):
            return
        said = self.kept[where].get(str(key)) or {}

        def put(**change) -> None:
            self._place_of = None
            self.try_to(lambda: calc_loads.keep(self._scene, where, key,
                                                **change))
        use = nbr6120.USES.get(said.get("use") or "")
        place = self._place_of or (use.place if use else None)

        def to_place(k) -> None:
            if k is None:
                put(use=None)
            else:
                self._place_of = k
                self.later()
        title = QLabel(f"<b>{name}</b>")
        places = [(None, none), *((k, tr(v)) for k, v in
                                  nbr6120.PLACES.items())]
        first = [title, self.choice(place, places, to_place, tr("Place"))]
        if place:
            now = use.key if use and use.place == place else None
            first.append(self.choice(now, [(None, tr("Choose…")), *(
                (k, f"{tr(u.name)} ({number_text(u.q, 2)} kN/m²)")
                for k, u in nbr6120.USES.items() if u.place == place)],
                lambda k: put(use=k), tr("Use")))
        first += [tr("or, when more,"), self.number(
            said.get("q") or 0.0, lambda v: put(q=v), 0.0, 200.0, " kN/m²", 2,
            tr("Load of use, when yours is more"), tr("the code's"))]
        if use and use.stock:
            first += [tr("goods"), self.number(
                said.get("stock") or 0.0, lambda v: put(stock=v), 0.0, 20.0,
                " m", 2, tr("Height of the goods"), tr("not given"))]
        box.addWidget(self.row(*first, None))
        inherit = none if where != "storeys" else tr("not given")
        box.addWidget(self.row(
            tr("On the slab"), *self._finish(said, "finish", nbr6120.FLOORS,
                                             inherit, put),
            tr("Under it"), *self._finish(said, "under", nbr6120.UNDER,
                                          inherit, put), None))
        last = [tr("Partitions with no place yet"), self.number(
            said.get("parts") or 0.0, lambda v: put(parts=v), 0.0, 50.0,
            " kN/m", 2, tr("Partitions with no place yet"), tr("none"))]
        if use and use.edge:
            last += [tr("Weight of the railing"), self.number(
                said.get("rail") or 0.0, lambda v: put(rail=v), 0.0, 20.0,
                " kN/m", 2, tr("Weight of the railing"), tr("not given")),
                tr("its edge takes {down} kN/m down and {push} kN/m outwards",
                   down=number_text(nbr6120.EDGE, 1),
                   push=number_text(use.edge, 1))]
        if use and use.spot:
            kn, side, across, along = use.spot
            last.append(tr("also {n} x {q} kN on squares of {side} cm: "
                           "checked with the slabs", n=across * along,
                           q=number_text(kn, 1), side=number_text(
                               side * 100, 0)))
        box.addWidget(self.row(*last, None))

    def _finish(self, said, key, table, none, put) -> list:
        now = said.get(key)
        return [
            self.choice(now, table_choices(table, none, now),
                        lambda k: put(**{key: k}), tr("Finish")),
            self.number(calc_loads.worth(table, now),
                        lambda v: put(**{key: v or None}), 0.0, 30.0,
                        " kN/m²", 2, tr("Finish, yours"), "—")]

    def storeys(self, box) -> None:
        if not self.ready(box):
            return
        self.hint(box, tr("What is said of a storey holds for all its slabs. "
                          "A slab or a room may say otherwise in the next "
                          "page. The values are the least of NBR 6120:2019."))
        named = {lv["id"]: lv["name"] for lv in levels.levels_of(
            self._scene)}
        there = list(dict.fromkeys(
            st.level for st in reversed(self.structure.storeys)
            if any(p.storey == st.key for p in self.structure.panels)))
        self._list(box, "storeys", [(named.get(i, "—"), "storeys", i) for i in there],
                   tr("Choose…"))
        box.addWidget(self.row(self.check(
            self.kept["less"], lambda on: self.apply(calc_loads.keep_less(
                self._scene, on)), tr(
                    "Less load of use on the columns and foundations that "
                    "carry many floors (NBR 6120, 6.12)")), None))

    def slabs(self, box) -> None:
        if not self.ready(box):
            return
        box.addWidget(self.row(tr("Storey"), self.storey_choice(), None))
        st = self.storey
        seen: dict = {}
        for p in self.structure.panels:
            if p.storey == self._storey:
                seen.setdefault(p.piece, []).append(p.name)
        found = [(", ".join(dict.fromkeys(names)), "slabs", piece)
                 for piece, names in seen.items()]
        for n, row in self.link.project["elements"].items():
            if row["category"] == "room" and abs(next(
                    lv["z"] for lv in self.link.project["levels"]
                    if lv["id"] == row["level"]) - st.z) < .35:
                name = self.link.query("element_get", id=int(n))["params"][
                    "name"]
                found.append((f"{tr('Room')}: {name}", "rooms", n))
        self._list(box, "slabs", found, tr("As it is in"))
        plan = self.plan()
        plan.says = self._says()
        box.addWidget(plan, 2)

    def _says(self) -> dict:
        """What is written on each panel: its use and what is on it."""
        out = {}
        storeys = {st.key: st for st in self.structure.storeys}
        for p in self.structure.panels:
            on = calc_loads.loaded(calc_loads.entry(
                self.kept, storeys[p.storey].level, p.piece), p.slab.laid)
            text = f"{tr('own')} {number_text(p.slab.weight, 2)}"
            if on is None:
                out[p.id] = (None, f"{text}\n{tr('no use yet')}")
            else:
                out[p.id] = (on.sort, f"{text} + {number_text(on.finish, 2)}"
                             f"\n{tr('use')} {number_text(on.q, 2)} kN/m²")
        return out

    def ground(self, box) -> None:
        """What is against the concrete walls, and what the stairs carry."""
        if not self.ready(box):
            return
        s = self.structure
        held = s.held
        walls = list({w.piece: w for w in s.shells}.values())
        if walls:
            table = self.grid(box, [
                tr("Concrete wall"), tr("Earth"), tr("Ground, height (m)"),
                tr("On the ground"), tr("Water inside"), tr(
                    "Water up to (m)"), tr("Foot")], (0, 1, 4))
        for w in walls:
            own = (held.get("walls") or {}).get(str(w.piece)) or {}

            def keep(n=w.piece, **change):
                self.apply(calc_model.keep_held(self._scene, "walls", n,
                                                **change))
            earth, water = own.get("earth"), own.get("liquid")
            sides = [("none", tr("none")), ("left", tr("on the outer face")),
                     ("right", tr("on the inner face"))]
            self.line(table, w.name, self.choice(
                earth or ("none" if own.get("none") or water else ""), sides,
                lambda v, n=w.piece: keep(
                    n, earth=None if v == "none" else v,
                    none=True if v == "none" else None),
                f"{w.name} · {tr('Earth')}"),
                self.number(own.get("ground", 0.0), lambda v, n=w.piece: keep(
                    n, ground=v), -50, 50, "", 2, f"{w.name} · "
                    f"{tr('Ground, height (m)')}") if earth else "—",
                self.number(own.get("load", 0.0), lambda v, n=w.piece: keep(
                    n, load=v or None), 0, 200, " kN/m²", 1, f"{w.name} · "
                    f"{tr('On the ground')}") if earth else "—",
                self.choice(water or "none", sides, lambda v, n=w.piece: keep(
                    n, liquid=None if v == "none" else v),
                    f"{w.name} · {tr('Water inside')}"),
                self.number(own.get("level", w.z[1]), lambda v, n=w.piece:
                            keep(n, level=v), -50, 50, "", 2, f"{w.name} · "
                            f"{tr('Water up to (m)')}") if water else "—",
                self.choice(own.get("base", "fixed"), [
                    ("fixed", tr("held")), ("pinned", tr("turns"))],
                    lambda v, n=w.piece: keep(n, base=v), f"{w.name} · "
                    f"{tr('Foot')}"))
        if walls:
            self.hint(box, tr(
                "The outer face is on the left of the wall as it was drawn. "
                "The weight and the friction of the earth and the depth of "
                "the water are in Project Criteria › Foundation soil."))
        stairs = s.read.stairs
        if stairs:
            table = self.grid(box, [
                tr("Stair"), tr("Use"), "kN/m²", tr("Finish (kN/m²)"), tr(
                    "Its steps"), tr("Railing, each side (kN/m)"), tr(
                        "Landings")], (0, 1))
        uses = [(k, tr(u.name)) for k, u in nbr6120.USES.items()
                if u.place == "stairs"]
        for p in stairs:
            def kept(n=p.id, **change):
                self.apply(calc_model.keep_held(self._scene, "stairs", n,
                                                **change))
            self.line(table, p.name + (f": {p.why}" if p.why else ""),
                      self.choice(p.use, uses, lambda v, n=p.id: kept(
                          n, use=v), f"{p.name} · {tr('Use')}"), number_text(
                              p.q, 1), self.number(
                                  p.finish, lambda v, n=p.id: kept(
                                      n, finish=v), 0, 10, "", 2,
                                  f"{p.name} · {tr('Finish (kN/m²)')}"),
                      self.choice("brick" if p.brick else "cast", [
                          ("cast", tr("cast with the slab")), (
                              "brick", tr("of solid brick"))],
                          lambda v, n=p.id: kept(n, steps=v if v == "brick"
                                                 else None),
                          f"{p.name} · {tr('Its steps')}"), self.number(
                              p.rail, lambda v, n=p.id: kept(
                                  n, rail=v or None), 0, 10, "", 2,
                              f"{p.name} · {tr('Railing, each side (kN/m)')}",
                              none="—"), self.choice(p.free, [
                                  (False, tr("on what is under them")),
                                  (True, tr("free, held by the two ends"))],
                                  lambda v, n=p.id: kept(n, free=v or None),
                                  f"{p.name} · {tr('Landings')}"))
        if not walls and not stairs:
            self.hint(box, tr("There are neither concrete walls nor concrete "
                              "stairs in the structure."))
        box.addStretch(1)

    def walls(self, box) -> None:
        if not self.ready(box):
            return
        w = self.kept["walls"]

        def put(**change) -> None:
            self.apply(calc_loads.keep_walls(self._scene, **change))
        blocks = [(None, tr("Choose…")), *(
            (k, tr(n)) for k, (n, _t) in nbr6120.MASONRY.items())]
        box.addWidget(self.row(
            tr("Blocks of the masonry"), self.choice(
                w["block"], blocks, lambda k: put(block=k),
                tr("Blocks of the masonry")),
            self.check(w["open"], lambda on: put(open=bool(on)), tr(
                "Take out the doors and windows")), tr("and count them as"),
            self.choice(w["frames"], [
                (k, f"{tr(n)} ({number_text(v, 1)} kN/m²)") for k, (n, v)
                in nbr6120.FRAMES.items()], lambda k: put(frames=k),
                tr("Frames")), None))
        self.hint(box, tr("Each wall weighs what NBR 6120, Table 2, gives for "
                          "its block, plus its coats of mortar at 19 kN/m³, "
                          "and stands on the beam or the slab under it."))
        table = self.grid(box, [tr("Wall"), tr("How many"), tr("Block"), tr(
            "Yours"), tr("Height"), tr("On a metre")], (0,))
        read = self.structure.read
        kinds = {t["id"]: t["name"] for t in self.link.project["types"]}
        found: dict = {}
        for wall in read.walls:
            found.setdefault(wall.type, []).append(wall)
        for kind, those in sorted(found.items(),
                                  key=lambda f: kinds[f[0]]):
            said = w["types"].get(str(kind))

            def own(value, kind=kind) -> None:
                types = {k: v for k, v in w["types"].items()
                         if k != str(kind)}
                put(types={**types, str(kind): value} if value else types)
            some = [x.load for x in those if x.load is not None]
            self.line(
                table, kinds[kind], str(len(those)), self.choice(
                    said if isinstance(said, str) else None, [
                        (None, tr("as the others")), *blocks[1:]], own,
                    tr("Block")), self.number(
                        said if isinstance(said, (int, float)) else 0.0, own,
                        0.0, 50.0, " kN/m²", 2, tr("Yours"), "—"),
                _range([x.height for x in those]) + " m",
                _range(some) + " kN/m" if some else those[0].why)
        if not found:
            self.line(table, tr("No walls drawn."), *[""] * 5)
        if read.roofs:
            roofs = self.grid(box, [tr("Roof"), tr("Weight, on plan"), tr(
                "Yours"), tr("Slope"), tr("Load of use"), tr(
                    "Carried along")], (0,))
            for r in read.roofs:
                said = self.kept["roofs"].get(str(r.id)) or {}

                def tell(r=r, **change) -> None:
                    self.try_to(lambda: calc_loads.keep(
                        self._scene, "roofs", r.id, **change))
                now = said.get("finish")
                self.line(
                    roofs, r.name, self.choice(now, table_choices(
                        {**nbr6120.ROOFS, **nbr6120.TILES}, tr("Choose…"),
                        now), lambda k,
                        tell=tell: tell(finish=k), tr("Weight, on plan")),
                    self.number(now if isinstance(now, (int, float))
                                else 0.0, lambda v, tell=tell: tell(
                                    finish=v or None), 0.0, 20.0, " kN/m²",
                                2, tr("Yours"), "—"),
                    number_text(r.slope * 100, 0) + " %",
                    number_text(nbr6120.roof_use(r.slope), 2) + " kN/m²",
                    self.choice(said.get("way"), [
                        (None, tr("the shorter side")), (0.0, "X"),
                        (90.0, "Y")], lambda k, tell=tell: tell(way=k), tr(
                            "Carried along")))

    # ---- by hand --------------------------------------------------------------------
    def hand(self, box) -> None:
        if not self.ready(box):
            return
        n = self._new
        kinds = [(k, tr(v[0])) for k, v in calc_loads.KINDS.items()]
        cases = [("dead", tr("Permanent")), *(
            (f"use:{k}", f"{tr('Of use')} · {tr(v)}") for k, v
            in SORTS.items()), *((f"case:{c['id']}", c["name"]) for c in
                                 self.by_hand["cases"])]
        now = f"case:{n['case']}" if n.get("case") else (
            f"use:{n['sort']}" if n["nature"] == "use" else "dead")

        def case(key: str) -> None:
            n.pop("case", None)
            kind, _s, what = key.partition(":")
            n["nature"] = "use" if kind == "use" else "dead"
            if kind == "use":
                n["sort"] = what
            elif kind == "case":
                n["case"] = what
            self.later()

        def put(key):
            def take(v) -> None:
                n[key] = v
                self.later()
            return take
        unit = calc_loads.KINDS[n["kind"]][1]
        row = [tr("Load"), self.choice(n["kind"], kinds, self._kind, tr(
            "Kind of load")), self.number(
                n["value"], put("value"), 0.0, 5000.0, f" {unit}", 2,
                tr("Height of the water") if n["kind"] == "tank" else tr(
                    "How much"), "—")]
        if n["kind"] == "line":
            row += [tr("to"), self.number(
                n.get("end") or 0.0, put("end"), 0.0, 5000.0, " kN/m", 2,
                tr("At the other end"), tr("the same"))]
        if n["kind"] == "tank":
            row += [tr("empty"), self.number(
                n.get("weight") or 0.0, put("weight"), 0.0, 100.0, " kN/m²",
                2, tr("Weight of the empty tank"), tr("not given"))]
        row += [tr("in"), self.choice(now, cases, case, tr("Case")),
                self.edit(n.get("name") or "", put("name"), tr("Name")),
                None]
        box.addWidget(self.row(*row))
        need = calc_loads.KINDS[n["kind"]][2]
        self.tied(box, self.storey.level)
        if self._placing is None and not self._giving \
                and self._moving is None:
            place = self.button(tr("Place it in the plan"), self._place,
                                tr("Then click where it is"), bool(
                                    n["value"]) and not self.storey.alone)
            place.setObjectName("main")
            tools = [place]
            on = {"line": tr("Give it to beams"), "area": tr(
                "Give it to slabs")}.get(n["kind"])
            if on:
                tools.append(self.button(on, self._give, tr(
                    "Then click each one in the plan: it goes all over it"),
                    bool(n["value"]) and not self.storey.alone))
        elif self._giving:
            tools = [QLabel("<b>" + (tr("Click the beams") if n["kind"]
                                     == "line" else tr("Click the slabs"))
                            + "</b>"), self.button(tr("Done"), self._drop)]
        elif self._moving is not None:
            tools = [QLabel("<b>" + tr(
                "Click where {name} goes: its first point is put there",
                name=self._moving["name"]) + "</b>"), self.button(
                    tr("Cancel"), self._drop)]
        else:
            told = {1: tr("Click the point"), 2: tr("Click its two ends"),
                    3: tr("Click its corners, then Finish")}[need]
            tools = [QLabel(f"<b>{told}</b>"), self.button(
                tr("Cancel"), self._drop)]
            if need == 3:
                tools.insert(1, self.button(tr("Finish"), self._finish_item,
                                            "", len(self._placing) > 2))
        box.addWidget(self.row(tr("Storey"), self.storey_choice(), *tools,
                               None))
        left = QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        self._items(side)
        plan = self.plan()
        plan.says = self._says()
        plan.items = [(i["kind"], i["points"], self._worth(i)) for i in
                      self.by_hand["items"]
                      if self._here(i)]
        plan.placing = [] if self._moving is not None else self._placing
        plan.placed.connect(self._placed)
        self.halves(box, left, plan, (620, 560))

    def _level_z(self, level: str) -> float:
        return next((lv["z"] for lv in levels.levels_of(self._scene)
                     if lv["id"] == level), 0.0)

    def _here(self, item: dict) -> bool:
        """Whether a load by hand is on the storey shown."""
        if "up" not in item:
            return item["level"] == self.storey.level
        return abs(self._level_z(item["level"]) + item["up"]
                   - self.storey.height(*item["points"][0])) < .05

    def _kind(self, kind: str) -> None:
        self._new["kind"] = kind
        self._new["value"] = 0.0
        for k in ("end", "weight"):
            self._new.pop(k, None)
        if kind == "tank":                # water comes and goes
            self._new.update(nature="use", sort="store")
        self._placing = None
        self.later()

    @staticmethod
    def _worth(i: dict) -> str:
        unit = calc_loads.KINDS[i["kind"]][1]
        end = i.get("end")
        return number_text(i["value"], 2) + (
            f" – {number_text(end, 2)}" if end is not None else "") + \
            f" {unit}"

    def _items(self, box) -> None:
        table = self.grid(box, [tr("Load by hand"), tr("Storey"), tr(
            "How much"), tr("Case"), ""], (0,))
        named = {lv["id"]: lv["name"] for lv in levels.levels_of(
            self._scene)}
        cases = {c["id"]: c["name"] for c in self.by_hand["cases"]}
        for i in self.by_hand["items"]:
            where = cases.get(i.get("case")) or (
                tr("Of use") if i.get("nature") == "use" else tr("Permanent"))

            def put(v, i=i) -> None:
                self.try_to(lambda: calc_loads.put_item(
                    self._scene, {**i, "value": v}))
            self.line(table, i["name"], named.get(i["level"], "—"),
                      self.number(i["value"], put, 0.0, 5000.0, " "
                                  + calc_loads.KINDS[i["kind"]][1], 2,
                                  i["name"]), where, self.row(
                          self.small("move", tr("Move it in the plan"),
                                     lambda i=i: self._move(i), self._here(i)),
                          self.small("copy", tr("The same for other places"),
                                     lambda i=i: self._alike(i)),
                          self.small("delete", tr("Remove"), lambda i=i: self
                                     .apply(calc_loads.drop_item(
                                         self._scene, i["id"])))))
        if not self.by_hand["items"]:
            self.line(table, tr("None yet."), "", "", "", "")

    def _place(self) -> None:
        self._placing = []
        self.later()

    def _drop(self) -> None:
        self._placing = self._moving = None
        self._giving = False
        self.later()

    def _give(self) -> None:
        self._giving = True
        self.later()

    def _move(self, item: dict) -> None:
        self._drop()
        self._moving = item

    def _alike(self, item: dict) -> None:
        """What is said of one, ready for other places."""
        self._drop()
        self._new = {k: v for k, v in item.items() if k not in (
            "id", "points", "level", "up", "name")}
        self._new.setdefault("nature", "dead")

    def _given(self, piece: int) -> bool:
        """The load all along a beam, or all over a slab."""
        s, kind = self.structure, self._new["kind"]
        places = []
        if kind == "line":
            line = next((ln for ln in s.lines if piece in ln.pieces
                         and ln.storey == self._storey), None)
            bars = [s.bars[b] for b in line.bars if s.bars[b].piece == piece
                    ] if line is not None else []
            for b in bars:                # a curve, stretch by stretch
                last = places[-1] if places else None
                if last is not None and abs(math.dist(last[0], b.b) - (
                        math.dist(*last) + b.length)) < 1e-4:
                    places[-1] = (last[0], b.b)
                elif last is not None and abs(math.dist(b.a, last[1]) - (
                        b.length + math.dist(*last))) < 1e-4:
                    places[-1] = (b.a, last[1])
                else:
                    places.append((b.a, b.b))
        elif kind == "area":
            places = [list(p.area.exterior.coords)[:-1] for p in s.panels
                      if p.piece == piece and p.storey == self._storey]
        if not places:
            return False
        self.try_to(lambda: calc_loads.put_items(self._scene, [
            self._made(points, n) for n, points in enumerate(places)]))
        return True

    def _placed(self, x: float, y: float) -> None:
        if self._moving is not None:
            item, self._moving = self._moving, None
            x0, y0 = item["points"][0][:2]
            points = [[round(p[0] + x - x0, 4), round(p[1] + y - y0, 4)]
                      for p in item["points"]]
            self.try_to(lambda: calc_loads.put_item(self._scene, {
                **item, "points": points}))
            self.later()
            return
        self._placing.append((x, y))
        need = calc_loads.KINDS[self._new["kind"]][2]
        if need < 3 and len(self._placing) == need:
            self._finish_item()
        else:
            self.later()

    def _made(self, points, more: int = 0) -> dict:
        """The load being said, at those points of the storey."""
        n = {k: v for k, v in self._new.items() if v not in (None, "")}
        n.setdefault("name", f"{tr(calc_loads.KINDS[n['kind']][0])} "
                     f"{len(self.by_hand['items']) + 1 + more}")
        if not n.get("end"):
            n.pop("end", None)
        n.update(points=[[round(float(v), 4) for v in p[:2]] for p in points],
                 level=self.storey.level, up=round(self.storey.height(
                     *points[0][:2]) - self._level_z(self.storey.level), 4))
        return n

    def _finish_item(self) -> None:
        n = self._made(self._placing)
        self._placing = None
        self.try_to(lambda: calc_loads.put_item(self._scene, n))

    # ---- what they come to --------------------------------------------------------------
    def combos(self, box) -> None:
        if not self.ready(box):
            return
        cases = self.structure.cases
        kinds = [("normal", tr("Ultimate")), ("quasi", tr(
            "Service, almost permanent")), ("frequent", tr(
                "Service, frequent")), ("rare", tr("Service, rare"))]

        def to(name):
            def take(key) -> None:
                setattr(self, name, key)
                self.later()
            return take
        box.addWidget(self.row(
            tr("For"), self.choice(self._code, [
                ("concrete", tr("concrete (NBR 6118)")),
                ("steel", tr("steel (NBR 8800:2024)"))], to("_code"),
                tr("For")), self.choice(self._show, kinds, to("_show"), tr(
                    "Combinations")), None))
        own = self.structure.factors
        found = combinations.ultimate(
            cases, self._code, lighter=True, own=own) \
            if self._show == "normal" else combinations.service(
                cases, self._show, own)
        text = tr("{n} combinations of {m} cases.", n=len(found),
                  m=len(cases))
        left = [name for name, there in (
            (tr("wind"), any(c.nature == "wind" for c in cases)),
            (tr("temperature"), any(c.nature == "heat" for c in cases)),
            (tr("shrinkage"), any(c.id == "set|shrink" for c in cases)),
            (tr("supports that move"), any(c.id == "set|settle"
                                           for c in cases))) if not there]
        if left:
            text += " " + tr("Not in them, for they were not said: {what} "
                             "(Calculation › Wind and Stability).",
                             what=", ".join(left))
        self.hint(box, text)
        table = self.grid(box, [tr("Combination"), tr("What adds up"), tr(
            "Whose")], (1,))
        for c in found[:200]:
            self.line(table, c.id, c.text(cases), c.clause.replace(
                "Table", tr("Table")))

    def sums(self, box) -> None:
        if not self.ready(box):
            return
        table = self.grid(box, [tr("Storey"), tr("Slab area"), *(
            f"{tr(HEADS[k])} (kN)" for k in TABLE), tr("Total (kN)"),
            "kN/m²", tr("Use, on the columns")], (0,))
        less: dict = {}
        for c in self.structure.cases:
            if c.id.startswith("use|") and c.id.count("|") == 4:
                less.setdefault(c.id.split("|")[2], set()).add(c.less)
        whole = dict.fromkeys(TABLE, 0.0)
        area = 0.0
        for r in self.structure.table:
            total = sum(r[k] for k in TABLE)
            area += r["area"]
            for k in TABLE:
                whole[k] += r[k]
            self.line(table, r["name"], number_text(r["area"], 1) + " m²",
                      *(number_text(r[k], 1) for k in TABLE),
                      number_text(total, 1), number_text(
                          total / r["area"], 2) if r["area"] > .1 else "—",
                      " · ".join(f"× {number_text(k, 1)}" for k in sorted(
                          less.get(r["storey"], ()))) or "—")
        total = sum(whole.values())
        self.line(table, f"{tr('The whole')}", number_text(area, 1) + " m²",
                  *(number_text(whole[k], 1) for k in TABLE), number_text(
                      total, 1), number_text(total / area, 2) if area > .1
                  else "—", "")
        self.hint(box, tr("The own weight of a storey has its columns below "
                          "in it, and its beams without the slab that stands "
                          "over them."))
        left = [p for p in self.structure.problems if p.weight == STOPS]
        if left:
            label = QLabel(tr("{n} things are still wrong or missing: "
                              "Calculation › Check the Structure.",
                              n=len(left)))
            label.setStyleSheet(f"color: {RED}")
            box.addWidget(label)


def _size(section) -> str:
    w, d = section.size
    return f"ø {number_text(w * 100, 0)}" if section.round else \
        f"{number_text(w * 100, 0)} x {number_text(d * 100, 0)}"


def _range(values) -> str:
    low, high = min(values), max(values)
    return number_text(low, 2) if high - low < .005 else (
        f"{number_text(low, 2)} – {number_text(high, 2)}")


# ---- the structure as it was read ---------------------------------------------------------

class StructureDialog(ModelDialog):
    """What keeps the structure from being analysed, and how it was read."""

    def __init__(self, window) -> None:
        self._tried: tuple = (None, None)
        #: Whose problems are shown: ``all``, ``one`` or ``up``.
        self._only = "all"
        #: The columns being looked at, and what of them stays in place.
        self._stacks: list = []
        self._keep = "middle"
        #: While the way of a slab is being shown: ``along`` or ``across`` a
        #: beam, or the ``points`` so far.
        self._way: str | list | None = None
        super().__init__(window, tr("Check the Structure"), (1300, 780), [
            (tr("What is wrong"), "problems"), (tr("Beams"), "beams"),
            (tr("Slabs"), "slabs"), (tr("Structural columns"), "columns"),
            (tr("Construction"), "construction"),
            (tr("Interferences"), "clashes")])
        self.finished.connect(self._unmark)

    def construction(self, box) -> None:
        """Which floors go up together."""
        if not self.ready(box):
            return
        how = self.criteria["built"]
        box.addWidget(self.row(
            tr("How the work goes up"), self.choice(
                how, [(k, tr(v)) for k, v in calc_criteria.BUILT.items()],
                lambda v: self.apply(calc_criteria.keep(
                    self._scene, calc_criteria.changed(
                        self.criteria, built=v)[0])),
                tr("How the work goes up")), None))
        kept = (calc_store.section(self._scene, "restraints") or {}).get(
            "floors") or {}
        rows = self.grid(box, [tr("Storey"), tr("Height"), tr(
            "Goes up with the next one")], (0,))
        floors = sorted((st for st in self.structure.storeys if st.flat),
                        key=lambda st: -st.z)
        for k, st in enumerate(floors):
            self.line(rows, st.name, number_text(st.z, 2) + " m", self.check(
                (kept.get(st.level) or {}).get("with_next"),
                lambda on, st=st: self.apply(calc_model.keep_held(
                    self._scene, "floors", st.level,
                    with_next=bool(on) or None)), "", f"{st.name} · " + tr(
                        "Goes up with the next one"))
                if k and how != "once" else "—")
        self.hint(box, tr(
            "Going up floor by floor, each is cast level on columns that have "
            "shortened already. One that is still propped when the next is "
            "cast goes up with it: both take the load together."))

    def read(self) -> None:
        super().read()
        s = self.structure
        self._scene.calc_failed = frozenset(
            n for p in s.problems if p.weight == STOPS for n in p.pieces) \
            if s else frozenset()

    def _unmark(self) -> None:
        self._scene.calc_failed = frozenset()

    def clashes(self, box) -> None:
        """What runs into the structure: pipes, doors, foundations, bars."""
        if not self.ready(box):
            return
        from core import calc_clashes
        from core.bim_bars import bar_sets
        sets: dict = {}
        for row in bar_sets(self.link):
            if row.host is not None:
                sets.setdefault(int(row.host), []).append(row)
        from core import calc_run
        _s, answer, late = calc_run.answer_of(self._scene) \
            if self._scene.calc_results is not None else (None, None, True)
        found = calc_clashes.found(self.link, self.structure, self.criteria,
                                   sets, None if late else answer)
        head = QLabel("<b>" + (tr("{n} things run into the structure.", n=len(
            found)) if found else tr("Nothing runs into the structure."))
            + "</b>")
        ink = GREEN if not found else RED if any(
            p.weight == STOPS for p in found) else AMBER
        head.setStyleSheet(f"color: {ink}")
        box.addWidget(head)
        self.hint(box, tr(
            "Pipes and conduits through beams, columns and slabs, doors "
            "behind columns, foundations over one another or near at "
            "different depths, and bars that do not fit at a joint. A click "
            "shows it in the model."))
        box.addWidget(self._told_table(found), 1)

    def _told_table(self, shown) -> QTableWidget:
        """What is told, a row for each; one picked is shown in the model."""
        table = QTableWidget(len(shown), 2)
        table.setHorizontalHeaderLabels([tr("Storey"), tr("What")])
        table.verticalHeader().hide()
        table.setShowGrid(False)
        table.setWordWrap(True)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setSelectionMode(QTableWidget.SingleSelection)
        table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        names = {st.key: st.name for st in self.structure.storeys}
        for k, p in enumerate(shown):
            for c, text in enumerate((names.get(p.storey, "—"), p.text)):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                item.setForeground(QColor(RED if p.weight == STOPS
                                          else AMBER))
                table.setItem(k, c, item)
        table.resizeRowsToContents()
        table.itemSelectionChanged.connect(lambda: self._go(
            shown[table.currentRow()]))
        return table

    def problems(self, box) -> None:
        if not self.ready(box):
            return
        s = self.structure
        stops = [p for p in s.problems if p.weight == STOPS]
        only = self.choice(self._only, [
            ("all", tr("All the storeys")), ("one", tr("Only this storey")),
            ("up", tr("This one and those over it"))], self._one, tr("Show"))
        head = QLabel(f"<b>{tr('Nothing keeps it from being calculated.')}"
                      "</b>" if not stops else "<b>" + tr(
                          "{n} things keep it from being calculated.",
                          n=len(stops)) + "</b>")
        head.setStyleSheet(f"color: {GREEN if not stops else RED}")
        box.addWidget(self.row(head, None, only, tr("Storey"),
                               self.storey_choice(), self.button(
                                   tr("Try the loads on it"), self._try, tr(
                                       "Each load by itself: what goes in "
                                       "must come out at the supports"),
                                   not stops), self.button(
                                       tr("Save the list…"),
                                       self._save_list)))
        keys = [st.key for st in sorted(s.storeys, key=lambda st: st.z)]
        k = keys.index(self._storey)
        those = {"all": keys, "one": keys[k:k + 1], "up": keys[k:]}[
            self._only]
        shown = [p for p in s.problems if p.storey in ("", *those)]
        table = self._told_table(shown)
        left = QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        side.addWidget(table, 1)
        self._answer(side)
        self.halves(box, left, self.plan(), (560, 620))

    def _save_list(self) -> None:
        from core import calc_report
        from views.design_dialogs import FILES
        path, _kind = QFileDialog.getSaveFileName(self, tr(
            "Save the list…"), tr("What is wrong") + ".pdf", FILES())
        if path:
            calc_report.saved(calc_report.problems(
                self.structure, self.structure.problems, tr(
                    "Check the Structure")), path)

    def _one(self, which: str) -> None:
        self._only = which
        self.later()

    def _go(self, p) -> None:
        """The place of a problem, in the plan and in the model."""
        if p.storey:
            self._storey = p.storey
        if p.pieces:
            self.picked = p.pieces[0]
            self.show_piece(p.pieces[0])
            self._window._on_zoom_selection()
        self.later()

    def _try(self) -> None:
        from core.bim_engine import EngineError
        from core.calc_engine import Calc
        try:
            calc = Calc()
        except EngineError as exc:
            self.wrong.setText(str(exc))
            return
        try:
            self._tried = (self.structure, calc_model.tried(self.structure,
                                                            calc))
        except EngineError as exc:
            self.wrong.setText(str(exc))
        finally:
            calc.close()
        self.later()

    def _answer(self, box) -> None:
        s, got = self._tried
        if s is not self.structure or got is None:
            return
        if got["wrong"]:
            label = QLabel(got["wrong"])
            label.setWordWrap(True)
            label.setStyleSheet(f"color: {RED}")
            box.addWidget(label)
            if got["pieces"]:
                self.picked = got["pieces"][0]
            return
        table = self.grid(box, [tr("Case"), tr("Put on it (kN)"), tr(
            "At the supports (kN)")], (0,))
        names = {c.id: c.name for c in s.cases}
        for i, (put, back) in got["cases"].items():
            self.line(table, names[i], number_text(put, 1),
                      number_text(back, 1))
        put, back = (sum(v[k] for v in got["cases"].values())
                     for k in (0, 1))
        self.line(table, tr("The whole"), number_text(put, 1), number_text(
            back, 1))

    # ---- how it was read ----------------------------------------------------------------
    def beams(self, box) -> None:
        if not self.ready(box):
            return
        box.addWidget(self.row(tr("Storey"), self.storey_choice(), None,
                               self.button(tr("Write the names"),
                                           self._number, tr(
                                   "Writes the names in the drawing; a mark "
                                   "changed by hand is the name used here"))))
        s = self.structure
        table = QWidget()
        side = QVBoxLayout(table)
        side.setContentsMargins(0, 0, 6, 0)
        rows = self.grid(side, [tr("Beam"), tr("Section"), tr("Spans"), tr(
            "At the start"), tr("At the end"), tr("On a wall")], (0,))
        walls = [(None, tr("no")), ("turns", tr("yes, free to turn")),
                 ("fixed", tr("yes, and it does not turn"))]
        held = [(None, tr("held")), ("half", tr("half held")),
                ("hinged", tr("free to turn"))]
        kept = calc_store.section(self._scene, "restraints") or {}
        for line in s.lines:
            if line.storey != self._storey:
                continue
            bars = [s.bars[b] for b in line.bars]
            section = bars[0].section
            spans = presize.held_at(s, line)
            spans = [b - a for a, b in zip(spans, spans[1:])] or [
                sum(b.length for b in bars)]
            ends = [self.choice(
                ((kept.get("beams") or {}).get(str(piece)) or {}).get(
                    str(end)), held, lambda v, piece=piece, end=end:
                self.apply(calc_model.keep_held(
                    self._scene, "beams", piece, **{str(end): v})), tr(
                        "How it is held")) for piece, end in line.ends]
            on = (kept.get("beams") or {}).get(str(line.pieces[0])) or {}
            ends.append(self.choice(on.get("wall"), walls, lambda v,
                                    some=tuple(line.pieces): self._on_wall(
                                        some, v), tr("On a wall")))
            self.line(rows, line.name, f"{number_text(section.size[0] * 100, 0)}"
                      f" x {number_text(section.size[1] * 100, 0)}",
                      " · ".join(number_text(v, 2) for v in spans) + " m",
                      *ends)
        self.hint(side, tr("An end free to turn puts no twist in the beam that "
                           "carries it. A beam on a wall lies on it all "
                           "along: it hands its load down where it comes, and "
                           "the wall itself is not verified."))
        self.halves(box, table, self.plan(), (640, 520))

    def _on_wall(self, pieces, how) -> None:
        """All the beams of a line on a wall, or none of them."""
        steps = [calc_model.keep_held(self._scene, "beams", n, wall=how)
                 for n in pieces]
        if len(steps) == 1:
            self.apply(steps[0])
            return
        kept = copy.deepcopy(calc_store.section(
            self._scene, "restraints") or {})
        for n in pieces:
            own = kept.setdefault("beams", {}).setdefault(str(n), {})
            own.pop("wall", None)
            if how:
                own["wall"] = how
        self.apply(calc_store.set_sections(self._scene, restraints=kept))

    def _number(self) -> None:
        self.do(calc_model.write_names(self.structure))

    def slabs(self, box) -> None:
        if not self.ready(box):
            return
        s = self.structure
        many = {p.piece for p in s.panels if sum(
            q.piece == p.piece for q in s.panels) > 1}
        box.addWidget(self.row(
            tr("Storey"), self.storey_choice(), None, self.button(
                tr("One slab for each panel"), self._split, tr(
                    "Cuts the slabs drawn over many panels by their beams: "
                    "each then has its own kind and way"), bool(many))))
        table = QWidget()
        side = QVBoxLayout(table)
        side.setContentsMargins(0, 0, 6, 0)
        rows = self.grid(side, [tr("Slab panel"), tr("Area"), tr("Thickness"), tr(
            "It goes in as"), tr("Which way"), tr("Its edges"), tr(
                "Sag with")], (0,))
        kept = (calc_store.section(self._scene, "restraints") or {}).get(
            "slabs") or {}

        def hold(piece, **change) -> None:
            self.apply(calc_model.keep_held(self._scene, "slabs", piece,
                                            **change))

        def goes(piece, now, plate=tr("slab")):
            return self.choice(now, [
                ("slab", plate), ("ground", tr("carried by the ground")),
                ("weight", tr("weight on the slab under it"))],
                lambda v: hold(piece, **{"as": v}), tr("It goes in as"))
        for p in s.panels:
            if p.storey != self._storey:
                continue
            own = kept.get(str(p.piece)) or {}
            self.line(
                rows, p.name, number_text(p.area.area, 2) + " m²",
                number_text(p.slab.thickness * 100, 1) + " cm",
                goes(p.piece, "slab", tr("plate") if p.angle is None
                     else tr("{n} joists", n=len(p.ribs))),
                self.number(p.angle, lambda v, p=p: self.do(
                    "element_set", id=p.piece, params={"span_deg": v}),
                    -180.0, 180.0, "°", 1, tr("Which way"))
                if p.angle is not None else "—" if p.slab.system else
                self.choice(own.get("turn"), [(None, tr("as its longest side"))] + [
                    (v, number_text(v, 1) + "°") for v in (own.get("turn"),)
                    if v is not None], lambda v, p=p: hold(p.piece, turn=v),
                    tr("Which way")),
                self.choice(
                    (kept.get(str(p.piece)) or {}).get("edges"),
                    [(None, tr("go on")), ("hinged", tr("only rest"))],
                    lambda v, p=p: hold(p.piece, edges=v), tr("Its edges"))
                if p.angle is None else self.check(
                    (kept.get(str(p.piece)) or {}).get("cantilever"),
                    lambda on, p=p: hold(p.piece, cantilever=on or None),
                    tr("may cantilever")),
                self.number((own.get("stiff") or 0) * 100, lambda v, p=p: hold(
                    p.piece, stiff=v / 100 or None), 0, 100, "%", 0, tr(
                        "How much of its whole stiffness it keeps for its "
                        "sag; empty: what its bars and its cracks leave"),
                    none=tr("as it cracks")))
        rest = [(n, "ground") for n in s.on_ground]
        rest += [(c.id, "weight") for c in s.read.covers
                 if (kept.get(str(c.id)) or {}).get("as") == "weight"]
        for n, how in rest:
            row = self.link.project["elements"].get(str(n))
            if row is not None:
                self.line(rows, row["mark"] or f"[{n}]", "—", "—",
                          goes(n, how), "—", "—", "—")
        self._ways(side)
        plan = self.plan()
        if isinstance(self._way, list):
            plan.placing = self._way
            plan.placed.connect(self._shown_way)
        self.halves(box, table, plan, (820, 420))

    def _ways(self, box) -> None:
        """The way of the slab picked, shown in the plan."""
        p = next((p for p in self.structure.panels if p.piece == self.picked
                  and p.storey == self._storey and (
                      p.angle is not None or not p.slab.system)), None)
        if p is None:
            self._way = None
            self.hint(box, tr("Pick a slab in the plan to show which way it "
                              "runs by a beam or by two points."))
            return

        def ask(way) -> None:
            self._way = None if self._way == way else way
            self.later()
        box.addWidget(self.row(
            f"<b>{p.name}</b>", self.button(tr("Along a beam"), lambda: ask(
                "along")), self.button(tr("Across a beam"), lambda: ask(
                    "across")), self.button(tr("By two points"), lambda: ask(
                        [])), None))
        if self._way is not None:
            self.hint(box, tr("Click the first point, then the second.")
                      if isinstance(self._way, list) else
                      tr("Click the beam in the plan."))

    def pick(self, piece: int) -> None:
        beam = next((b for b in self.structure.bars.values() if b.piece
                     == piece and b.kind == "beam"), None)
        if isinstance(self._way, str) and beam is not None:
            self._turn_to(beam.a, beam.b, 90.0 * (self._way == "across"))
            return
        self._way = None
        super().pick(piece)

    def _shown_way(self, x: float, y: float) -> None:
        self._way.append((x, y))
        if len(self._way) == 2 and math.dist(*self._way) > .05:
            self._turn_to(*self._way)
        else:
            del self._way[1:]
            self.later()

    def _turn_to(self, a, b, more: float = 0.0) -> None:
        """The slab picked runs from one point to the other."""
        self._way = None
        p = next(p for p in self.structure.panels if p.piece == self.picked)
        turn = round((math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
                      + more) % 180, 3)
        if p.angle is not None:
            self.do("element_set", id=p.piece, params={"span_deg": turn})
        else:
            self.apply(calc_model.keep_held(self._scene, "slabs", p.piece,
                                            turn=turn))

    def _split(self) -> None:
        command = calc_model.split_slabs(self.structure, self._scene)
        if command is not None:
            self.apply(command)

    def columns(self, box) -> None:
        if not self.ready(box):
            return
        s = self.structure
        names = [k.name for k in s.stacks if any(
            b.piece in k.pieces for b in s.bars.values())]
        self._stacks = [n for n in self._stacks if n in names] or names[:1]
        long = calc_columns.long_ones(s)
        box.addWidget(self.row(
            tr("When a section changes, keep in place"), self.choice(
                self._keep, [(k, tr(v)) for k, v in KEEPS.items()],
                self._keeping, tr("What stays in place")), None, self.button(
                    tr("One column for each storey"), self._one_each, tr(
                        "Cuts the columns drawn through many storeys at each "
                        "of them; bars drawn in them stay in the lowest"),
                    bool(long))))
        left, right = QWidget(), QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        self._stack_list(side)
        self.hint(side, tr("Select more than one to change them together."))
        side = QVBoxLayout(right)
        side.setContentsMargins(6, 0, 0, 0)
        if self._stacks:
            self._lifts(side, long)
        self.halves(box, left, right, (360, 900))

    def _stack_list(self, box) -> None:
        s = self.structure
        held = {r["node"]: r["fix"] for r in s.model["supports"]}
        kept = (calc_store.section(self._scene, "restraints")
                or {}).get("columns") or {}
        rows = self.grid(box, [tr("Column"), tr("Sections, from the base up"),
                               tr("Height"), tr("At its foot")], (1,))
        rows.setSelectionMode(QTableWidget.ExtendedSelection)
        shown = []
        for stack in s.stacks:
            bars = [b for n in stack.pieces for b in s.bars.values()
                    if b.piece == n]
            if not bars:
                continue
            sizes = list(dict.fromkeys(_size(b.section) for b in bars))
            zs = [s.nodes[n][2] for b in bars for n in (b.i, b.j)]
            first = stack.pieces[0]
            foot = tr("on a beam or a slab")
            if any(b.i in held for b in bars):
                fix = tuple(next(held[b.i] for b in bars
                                 if b.i in held)[3:5])
                foot = self.choice(
                    next(k for k, v in calc_model.HELD.items() if v == fix),
                    [("fixed", tr("held")), ("pinned", tr("free to turn")),
                     ("turns_x", tr("free to turn about X")),
                     ("turns_y", tr("free to turn about Y"))],
                    lambda v, first=first: self.apply(calc_model.keep_held(
                        self._scene, "columns", first, base=v)),
                    tr("At its foot"))
            self.line(rows, stack.name, " · ".join(sizes) + " cm",
                      number_text(max(zs) - min(zs), 2) + " m", foot)
            if stack.name in self._stacks:
                rows.selectionModel().select(
                    rows.model().index(len(shown), 0),
                    QItemSelectionModel.Select | QItemSelectionModel.Rows)
            shown.append(stack.name)

        def take() -> None:
            now = [shown[i.row()] for i in
                   rows.selectionModel().selectedRows()]
            if now and set(now) != set(self._stacks):
                self._stacks = now
                stack = next(k for k in self.structure.stacks
                             if k.name == now[-1])
                self.show_piece(stack.pieces[0])
                self.later()
        rows.itemSelectionChanged.connect(take)

    def _keeping(self, how: str) -> None:
        self._keep = how

    def _one_each(self) -> None:
        command = calc_columns.one_each(self.structure, self._scene)
        if command is not None:
            self.apply(command)

    def _alike(self) -> dict:
        """The pieces of the selected columns by the storey they come up
        to."""
        s, out = self.structure, {}
        for stack in s.stacks:
            if stack.name in self._stacks:
                for b in s.bars.values():
                    if b.kind == "column" and b.piece in stack.pieces:
                        out.setdefault(b.storey, []).append(b.piece)
        return out

    def _lifts(self, box, long: dict) -> None:
        """The first of the selected columns storey by storey."""
        s, link = self.structure, self.link
        stack = next(k for k in s.stacks if k.name == self._stacks[0])
        lifts = sorted((b for b in s.bars.values() if b.kind == "column"
                        and b.piece in stack.pieces),
                       key=lambda b: -s.nodes[b.i][2])
        lengths = calc_columns.buckling(s, self._scene)
        kept = (calc_store.section(self._scene, "restraints")
                or {}).get("columns") or {}
        alike = self._alike()
        floors = {st.key: st.name for st in s.storeys}
        turns = {c.id: round(math.degrees(c.turn), 1)
                 for c in s.read.columns}
        foot = s.nodes[lifts[-1].i][2]
        feet = [k.pieces[0] for k in s.stacks if k.name in self._stacks]
        box.addWidget(self.row(
            QLabel(f"<b>{', '.join(self._stacks)}</b>"), None,
            tr("Begins at"), self.number(foot, lambda v: self._lower(
                feet, v), -50.0, min(
                    s.nodes[lifts[-1].j][2] - .3, 500.0), " m", 2, tr(
                        "Begins at"))))
        if not any(b.section.steel for b in lifts) and any(
                r["node"] == lifts[-1].i for r in s.model["supports"]):
            name = tr("Height of its support, for the starter bars")
            box.addWidget(self.row(name, self.number(
                ((kept.get(str(lifts[-1].piece)) or {}).get("stub") or 0.0)
                * 100, lambda v: self.apply(calc_columns.hold(
                    self._scene, feet, stub=v / 100 or None)), 0.0, 300.0,
                " cm", 0, name, tr("that of the foundation drawn")), None))
        table = self.grid(box, [tr("Up to"), tr("Width"), tr("Depth"), tr(
            "Turned"), tr("Top end"), tr("Foot end"), tr(
                "Buckling length over the height, across the width"), tr(
                    "across the depth"), tr("Length and slenderness")],
            (8,))
        table.horizontalHeader().setMinimumHeight(30)
        for c, words in ((6, "β " + tr("width")), (7, "β " + tr("depth"))):
            item = table.horizontalHeaderItem(c)
            item.setToolTip(item.text())
            item.setText(words)
        ground = {r["node"] for r in s.model["supports"]}
        for b in lifts:
            if len(lifts) > 1 and s.nodes[b.j][2] - s.nodes[b.i][
                    2] < calc_columns.SHORT:
                continue                  # between two beams, no lift
            pieces = alike[b.storey]
            own = kept.get(str(b.piece)) or {}
            cells = [floors.get(b.storey, "—")]
            if b.piece in long or b.section.steel:
                size = [f"{number_text(v * 100, 0)} cm" for v in
                        b.section.size]
                self.line(table, *cells, *size, f"{turns[b.piece]:g}°", "—",
                          "—", *(self._beta(own, pieces, table)
                                 if b.section.steel else ("—", "—")),
                          self._slender(lengths[b.id]))
                continue
            cells += self._sides(b, pieces)
            cells.append(self.number(
                turns[b.piece], lambda v, pieces=pieces: self.apply(
                    calc_columns.turned(pieces, v)), -360.0, 360.0, "°", 1,
                tr("Turned")))
            for end, node in (("top", b.j), ("foot", b.i)):
                if node in ground:
                    cells.append("—")     # said in the list, for its base
                    continue
                part = own.get(end)
                cells.append(self.number(
                    1.0 if part is None else part,
                    lambda v, end=end, pieces=pieces: self.apply(
                        calc_columns.hold(self._scene, pieces, **{
                            end: None if v >= 1 else v})), 0.0, 1.0, "", 2,
                    tr("Held at the top") if end == "top"
                    else tr("Held at the foot")))
            cells += self._beta(own, pieces, table)
            for cell in cells:
                if isinstance(cell, QLineEdit):
                    cell.setFixedWidth(62)
            self.line(table, *cells, self._slender(lengths[b.id]))
        if any(b.piece in long for b in lifts):
            self.hint(box, tr("It is drawn as one through many storeys: "
                              "“One column for each storey” lets each "
                              "have its own section."))
        self.hint(box, tr(
            "Held at its ends: 1 is held, 0 turns freely. The buckling length "
            "is by NBR 6118, 15.6, where nothing is said: the lesser of the "
            "clear height plus the side and of the height between axes; twice "
            "the height with a free top. The slenderness designed here goes up "
            "to 90; over 200 the code allows none (15.8.1)."))

    def _beta(self, own: dict, pieces, table) -> list:
        """The fields of its buckling length over its height, each way."""
        beta = own.get("length") or [None, None]

        def say(v, way) -> None:
            new = list(beta)
            new[way] = v or None
            self.apply(calc_columns.hold(self._scene, pieces, length=new
                                         if any(new) else None))
        return [self.number(
            beta[way] or 0.0, lambda v, way=way: say(v, way), 0.0, 5.0, "", 2,
            table.horizontalHeaderItem(6 + way).text(), tr("code"))
            for way in (0, 1)]

    def _lower(self, feet, z: float) -> None:
        command = calc_columns.lowered(self.structure, feet, z)
        if self.apply(command) and command.stay:
            self.wrong.setText(tr(
                "{n} foundations stayed where they are, for another column "
                "stands on them", n=len(command.stay)))

    def _sides(self, b, pieces) -> list:
        """The fields of its width and its depth, or of its diameter."""
        s, link = self.structure, self.link

        def give(way: int, cm: float) -> None:
            """That side alone of each: the other stays as it is; what is of
            steel, hollow, round or drawn whole is left, and told."""
            sizes, left = {}, []
            for n in dict.fromkeys(pieces):
                own = calc_columns.sized(s, link, n)
                if own is None or len(own) != len(now):
                    left.append(names[n])
                    continue
                sizes[n] = tuple(cm / 100 if k == way else v
                                 for k, v in enumerate(own))
            if sizes and self.apply(calc_columns.resized(
                    s, sizes, self._keep)) and left:
                self.wrong.setText(tr(
                    "Left as they were, for they are of steel, of another "
                    "shape or drawn whole: {names}", names=", ".join(left)))
        names = s.names()
        now = calc_columns.sized(s, link, b.piece)
        if now is None:
            return [f"{number_text(v * 100, 0)} cm" for v in b.section.size]
        if len(now) == 1:
            return [self.number(now[0] * 100, lambda v: give(0, v), 10, 400,
                                " cm", 1, tr("Diameter")), "ø"]
        return [self.number(now[way] * 100, lambda v, way=way: give(way, v),
                            10, 1000, " cm", 1, tr(name))
                for way, name in enumerate(("Width", "Depth"))]

    @staticmethod
    def _slender(ways) -> QLabel:
        text = "  /  ".join(f"{number_text(w.length, 2)} m · λ "
                            f"{number_text(w.slender, 0)}" for w in ways)
        label = QLabel(text)
        worst = max(w.slender for w in ways)
        if worst > calc_columns.SLENDER:
            label.setStyleSheet(f"color: {RED if worst > calc_columns.MOST else AMBER}")
        return label


# ---- first sizes --------------------------------------------------------------------------

class PresizeDialog(ModelDialog):
    def __init__(self, window) -> None:
        self._off: set = set()
        self._tie = False
        self._told = ""
        super().__init__(window, tr("First Sizes"), (980, 720))

    def fill(self, box) -> None:
        if not self.ready(box):
            return
        s = self.structure
        if self._told:
            box.addWidget(QLabel(f"<b>{self._told}</b>"))
        self.hint(box, tr("Where the calculation starts from, by the rules of "
                          "Bastos (Unesp): slabs by their spans, beams a "
                          "tenth or a twelfth of theirs, columns and footings "
                          "by the floor area they carry. The calculation "
                          "confirms or corrects them."))
        weights = {r["storey"]: sum(r[k] for k in TABLE) / r["area"]
                   for r in s.table if r["area"] > .1} \
            if s.ready else None
        self.hint(box, tr("The columns take the loads given to each storey.")
                  if weights else tr("The columns take 10 kN/m² a storey "
                                     "until the loads are given."))
        sizes = [*presize.slabs(s, self._scene, self.criteria),
                 *presize.beams(s), *presize.columns(
                     s, self.criteria, weights),
                 *presize.footings(s, self._scene, weights)]
        words = {"slab": tr("Slab"), "beam": tr("Beam"), "column": tr(
            "Column"), "footing": tr("Footing")}
        table = self.grid(box, ["", tr("Piece"), tr("Now"), tr("Might be"),
                                tr("By what")], (4,))
        chosen = []
        for z in sizes:
            key = (z.kind, z.pieces)
            on = z.changes and key not in self._off
            if on:
                chosen.append(z)
            now, then = z.text
            self.line(table, self.check(on, lambda v, key=key: self._tick(
                key, v), "", f"{words[z.kind]} {z.name}") if z.changes
                else "✓", f"{words[z.kind]} {z.name}", now, then, z.why)
        if not calc_criteria.soil(self._scene).get("pressure"):
            self.hint(box, tr("The footings wait for the pressure the soil "
                              "takes: Project Criteria › Foundation soil."))
        use = self.button(tr("Use the {n} ticked", n=len(chosen)),
                          lambda: self._use(chosen), "", bool(
                              chosen or self._tie))
        use.setObjectName("main")
        tie = self.check(self._tie, self._with_ties, tr(
            "and tie the columns along the ground"))
        tie.setToolTip(tr("A beam from each column to the next, at their "
                          "foot, where there is none"))
        box.addWidget(self.row(use, tie, None))

    def _tick(self, key, on) -> None:
        (self._off.discard if on else self._off.add)(key)
        self.later()

    def _with_ties(self, on) -> None:
        self._tie = bool(on)
        self.later()

    def _use(self, chosen) -> None:
        feet = [st.pieces[0] for st in self.structure.stacks]
        done = self.do(presize.apply(chosen, (self.structure, feet)
                                     if self._tie else None))
        if done is not None:
            self._told = tr("Changed or made: {n}", n=len(done))
            self._tie = False


# ---- storeys --------------------------------------------------------------------------------

class StoreysDialog(CalcDialog):
    """A storey copied to others, or others tied to it."""

    def __init__(self, window, source: str | None = None) -> None:
        self._source = source
        self._to: set = set()
        self._what = set(storeys.STRUCTURE)
        self._clear = False
        self._told = ""
        #: The new ones, from the lowest up: ``[name, height]``; and what is
        #: said of them all.
        self._new = [["", 3.0]]
        self._tied = False
        self._load: dict = {}
        self._place = None
        super().__init__(window, tr("Copy or Tie Storeys"), (760, 600), (
            (tr("Copy or tie"), "copies"), (tr("New storeys"), "many")))
        if len(levels.items_of(self._scene)) < 2:
            self.tabs.setCurrentIndex(1)

    def many(self, box) -> None:
        """Storeys made together over those there are."""
        if self._told:
            box.addWidget(QLabel(f"<b>{self._told}</b>"))
        rows = levels.levels_of(self._scene)
        new = self._new

        def count(n) -> None:
            last = new[-1][1]
            self._new = [*new, *(["", last] for _k in range(99))][:int(n)]
            self.later()

        def all_(v) -> None:
            self._new = [[name, v] for name, _h in new]
            self.later()

        def put(k, i, v) -> None:
            new[k][i] = v
            self.later()
        box.addWidget(self.row(
            tr("How many storeys"), self.number(
                len(new), count, 1, 99, "", 0, tr("How many storeys")),
            tr("Height of each"), self.number(new[0][1], all_, .5, 50, " m",
                                              2, tr("Height of each")),
            tr("over {name}", name=rows[0]["name"]) if rows
            else tr("from the ground"), None))
        z = max((lv["z"] for lv in rows), default=0.0)
        tops = []
        for _name, high in new:
            z += high
            tops.append(z)
        table = self.grid(box, [tr("Name"), tr("Height"), tr("Its level")],
                          (0,))
        for k in reversed(range(len(new))):
            name = self.edit(new[k][0], lambda v, k=k: put(k, 0, v), tr(
                "Name"))
            name.setPlaceholderText(tr("by its place"))
            self.line(table, name, self.number(
                new[k][1], lambda v, k=k: put(k, 1, v), .5, 50, " m", 2,
                tr("Height")), number_text(tops[k], 2) + " m")
        place = self._place

        def to_place(k) -> None:
            self._place = k
            self._load.pop("use", None)
            self.later()

        def say(key, v) -> None:
            self._load[key] = v
            self.later()
        first = [tr("Their use"), self.choice(place, [
            (None, tr("said later")), *((k, tr(v)) for k, v in
                                        nbr6120.PLACES.items())], to_place,
            tr("Place"))]
        if place:
            first.append(self.choice(self._load.get("use"), [
                (k, tr(u.name)) for k, u in nbr6120.USES.items()
                if u.place == place], lambda v: say("use", v), tr("Use")))
        box.addWidget(self.row(*first, None))
        if self._load.get("use"):
            box.addWidget(self.row(
                tr("At least"), self.number(
                    self._load.get("q") or 0.0, lambda v: say("q", v or None),
                    0, 100, " kN/m²", 2, tr("At least"), tr("of the code")),
                tr("On the slab"), self.number(
                    self._load.get("finish") or 0.0, lambda v: say(
                        "finish", v or None), 0, 50, " kN/m²", 2, tr(
                            "On the slab"), tr("of its layers")), None))
        box.addWidget(self.row(self.check(
            self._tied, lambda on: self._put("_tied", bool(on)), tr(
                "All alike: what is drawn on the first is on the others "
                "too")), None))
        make = self.button(tr("Create the storeys"), self._make)
        make.setObjectName("main")
        box.addWidget(self.row(make, None))

    def _make(self) -> None:
        said = self._load if self._load.get("use") else {}
        try:
            step = storeys.new_ones(self._scene, [tuple(r) for r in self._new],
                                    self._tied and len(self._new) > 1, **said)
        except CommandRejected as why:
            self.wrong.setText(str(why))
            return
        if self.apply(step):
            self._told = tr("{n} storeys created", n=len(self._new))
            self._new = [["", self._new[-1][1]]]
            self.later()

    def copies(self, box) -> None:
        rows = [lv for lv in levels.levels_of(self._scene)
                if lv.get("plan", True)]
        if len(rows) < 2:
            self.hint(box, tr("Put at least two levels in the Levels tab "
                              "first."))
            box.addStretch(1)
            return
        named = {lv["id"]: lv["name"] for lv in rows}
        if self._source not in named:
            self._source = rows[-1]["id"]
        if self._told:
            box.addWidget(QLabel(f"<b>{self._told}</b>"))
        tied = {t: g["of"] for g in storeys.ties(self._scene)
                for t in g["to"]}
        box.addWidget(self.row(tr("From"), self.choice(
            self._source, list(named.items()), self._from, tr("From")),
            None))
        kinds = [self.check(k in self._what, lambda on, k=k: self._set(
            self._what, k, on), tr(name)) for k, (name, _c) in
            storeys.KINDS.items()]
        box.addWidget(self.row(tr("What goes"), *kinds, None))
        table = self.grid(box, [tr("To"), tr("What it has of that"), tr(
            "Tied to")], (0,))
        for lv in rows:
            if lv["id"] == self._source:
                continue
            count = len(storeys.on_level(self.link, lv["id"], self._what))
            self.line(table, self.check(
                lv["id"] in self._to, lambda on, i=lv["id"]: self._set(
                    self._to, i, on), lv["name"]), tr(
                        "{n} pieces", n=count) if count else "—",
                named.get(tied.get(lv["id"]), "—"))
        to = [lv["id"] for lv in rows if lv["id"] in self._to
              and lv["id"] != self._source]
        box.addWidget(self.row(self.check(
            self._clear, lambda on: self._put("_clear", bool(on)), tr(
                "Copying, take away first what they have of that")), None))
        copy = self.button(tr("Copy"), lambda: self._go(storeys.copy_storey(
            self._source, to, tuple(self._what), self._clear), tr("Copied")),
            tr("Once: each storey then goes its own way"), bool(
                to and self._what))
        copy.setObjectName("main")
        own = next((g for g in storeys.ties(self._scene)
                    if g["of"] == self._source), None)
        box.addWidget(self.row(
            copy, self.button(tr("Tie"), lambda: self._go(storeys.tie(
                self._source, to, tuple(self._what)), tr("Tied")), tr(
                    "What they have of that gives way to a copy, and from "
                    "then on they change with it"), bool(
                        to and self._what)), self.button(
                tr("Untie"), lambda: self._untie(), tr(
                    "The storeys tied to this one go their own way, as they "
                    "are"), own is not None), None))
        self.hint(box, tr("In a storey of another height the columns, the "
                          "walls and the beams under the next storey follow "
                          "it."))

    def _put(self, name, value) -> None:
        setattr(self, name, value)
        self.later()

    def _set(self, of: set, key, on) -> None:
        (of.add if on else of.discard)(key)
        self.later()

    def _from(self, key) -> None:
        self._source = key
        self._to.discard(key)
        self.later()

    def _go(self, command, told: str) -> None:
        if self.apply(command):
            self._told = told
            self._to.clear()

    def _untie(self) -> None:
        if self.apply(storeys.untie(self._scene, self._source)):
            self._told = tr("Untied")

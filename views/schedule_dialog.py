# SPDX-License-Identifier: GPL-3.0-or-later
"""What a table of the project shows: its fields, its filters, how its rows are
sorted and gathered, its columns and its look on paper."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QGridLayout, QLabel, QListWidget,
                               QListWidgetItem)

from views.engine_dialog import EngineDialog, dashed

OPS = ("equals", "not_equals", "contains", "not_contains", "begins_with",
       "not_begins_with", "greater", "greater_or_equal", "less",
       "less_or_equal", "has_value", "has_no_value")
#: At most so many of each: the engine's own limits.
FILTERS, LEVELS = 8, 4


class ScheduleDialog(EngineDialog):
    def __init__(self, window, view: int) -> None:
        self._view = view
        link = window.viewport.scene.bim
        super().__init__(window, link.word("dlg-schedule"), (780, 520), [
            (link.word("schedule-tab-" + key), key) for key in (
                "fields", "filter", "sorting", "formatting", "appearance")])

    def refresh(self) -> None:
        known = self._known = self.link.query("schedule_get", view=self._view)
        said = self.link.ask("fields", view=self._view)
        self._names = {field: f.get("name") or self.word(f["key"])
                       for field, f in zip(known["available"], said)}
        super().refresh()

    def _put(self, **what) -> None:
        self.do("schedule_set", view=self._view, **what)

    def _fields(self, but=()) -> list:
        return [(f, name) for f, name in self._names.items() if f not in but]

    # ---- pages ----------------------------------------------------------------------
    def fields(self, box) -> None:
        chosen = self._known["fields"]
        grid = QGridLayout()
        lists = []
        for c, (word, rows) in enumerate((
                ("schedule-available", [f for f in self._names
                                        if f not in chosen]),
                ("schedule-chosen", chosen))):
            grid.addWidget(QLabel(self.word(word)), 0, 2 * c)
            some = QListWidget()
            some.setAccessibleName(self.word(word))
            for f in rows:
                item = QListWidgetItem(self._names.get(f, f))
                item.setData(Qt.UserRole, f)
                some.addItem(item)
            grid.addWidget(some, 1, 2 * c)
            grid.setColumnStretch(2 * c, 1)
            lists.append(some)
        free, taken = lists

        def picked(some):
            item = some.currentItem()
            return item.data(Qt.UserRole) if item else None

        def add() -> None:
            if picked(free):
                self._put(fields=[*chosen, picked(free)])

        def remove() -> None:
            if picked(taken) and len(chosen) > 1:
                self._put(fields=[f for f in chosen if f != picked(taken)])

        def shift(by: int) -> None:
            k = taken.currentRow()
            if 0 <= k + by < len(chosen) and k >= 0:
                moved = list(chosen)
                moved.insert(k + by, moved.pop(k))
                self._keep = k + by
                self._put(fields=moved)
        free.itemDoubleClicked.connect(lambda _i: add())
        taken.itemDoubleClicked.connect(lambda _i: remove())
        between = self.row(
            self.small("plus", self.word("schedule-add"), add),
            self.small("close", self.word("schedule-remove"), remove))
        grid.addWidget(between, 1, 1)
        grid.addWidget(self.row(
            self.small("chevron-up", self.word("vg-move-up"),
                       lambda: shift(-1)),
            self.small("chevron-down", self.word("vg-move-down"),
                       lambda: shift(1))), 1, 3)
        taken.setCurrentRow(getattr(self, "_keep", -1))
        self._keep = -1
        box.addLayout(grid, 1)

    def filter(self, box) -> None:
        rules = [{k: r[k] for k in ("field", "op", "value") if k in r}
                 for r in self._known["filters"]]
        if not rules:
            self.hint(box, self.word("schedule-filter-empty"))
        ops = [(o, self.word("filterop-" + o.replace("_", "-")))
               for o in OPS]
        for k, rule in enumerate(rules):
            def put(k=k, **what):
                self._put(filters=[{**r, **what} if n == k else r
                                   for n, r in enumerate(rules)])
            value = self.edit(rule.get("value") or "", lambda t, put=put:
                              put(value=t), self.word(
                                  "schedule-filter-value"))
            value.setPlaceholderText(self.word("schedule-filter-value"))
            value.setVisible(not rule["op"].startswith("has_"))
            box.addWidget(self.row(
                self.choice(rule["field"], self._fields(), lambda v, put=put:
                            put(field=v), self.word("schedule-tab-fields")),
                self.choice(rule["op"], ops, lambda v, put=put: put(op=v),
                            self.word("schedule-tab-filter")), value,
                None, self.small("close", self.word("vg-remove"),
                                 lambda k=k: self._put(filters=[
                                     r for n, r in enumerate(rules)
                                     if n != k]))))
        first = next(iter(self._names))
        box.addWidget(self.row(self.button(
            self.word("schedule-filter-add"), lambda: self._put(filters=[
                *rules, {"field": first, "op": "contains", "value": ""}]),
            on=len(rules) < FILTERS), None))
        box.addStretch(1)

    def sorting(self, box) -> None:
        levels = self._known["sorting"]
        if not levels:
            self.hint(box, self.word("schedule-sort-empty"))
        for k, level in enumerate(levels):
            def put(k=k, **what):
                self._put(sorting=[{**r, **what} if n == k else r
                                   for n, r in enumerate(levels)])
            others = {r["field"] for n, r in enumerate(levels) if n != k}
            box.addWidget(self.row(
                self.word("schedule-sort"), self.choice(
                    level["field"], self._fields(others),
                    lambda v, put=put: put(field=v),
                    self.word("schedule-sort")),
                *(self.check(level.get(key), lambda on, key=key, put=put: put(
                    **{key: on}), self.word(word)) for key, word in (
                        ("descending", "schedule-descending"),
                        ("header", "schedule-sort-header"),
                        ("footer", "schedule-sort-footer"),
                        ("blank_line", "schedule-sort-blank"))),
                None, self.small("close", self.word("vg-remove"),
                                 lambda k=k: self._put(sorting=[
                                     r for n, r in enumerate(levels)
                                     if n != k]))))
        left = self._fields({r["field"] for r in levels})
        box.addWidget(self.row(self.button(
            self.word("schedule-sort-add"), lambda: self._put(sorting=[
                *levels, {"field": left[0][0]}]),
            on=bool(left) and len(levels) < LEVELS), None))
        box.addSpacing(8)
        box.addWidget(self.check(self._known["itemize"], lambda on: self._put(
            itemize=on), self.word("schedule-itemize")))
        self.hint(box, self.word("schedule-itemize-hint"))
        box.addWidget(self.check(self._known["totals"], lambda on: self._put(
            totals=on), self.word("schedule-show-totals")))
        box.addStretch(1)

    def formatting(self, box) -> None:
        table = self.grid(box, [self.word("schedule-column"), self.word(
            "schedule-heading"), self.word("schedule-align"), self.word(
                "schedule-hidden"), self.word("schedule-total-column")],
            (0, 1))
        aligns = [(a, self.word("align-" + dashed(a))) for a in (
            "Auto", "Left", "Center", "Right")]
        for col in self._known["columns"]:
            def put(field=col["field"], **what):
                self._put(columns=[{"field": field, **what}])
            name = self._names.get(col["field"], col["field"])
            self.line(
                table, name, self.edit(
                    col.get("heading") or name, lambda t, put=put: put(
                        heading=t), self.word("schedule-heading")),
                self.choice(col["align"], aligns, lambda v, put=put: put(
                    align=v), self.word("schedule-align")),
                self.row(self.check(col.get("hidden"), lambda on, put=put:
                                    put(hidden=on), "", f"{name} · "
                                    + self.word("schedule-hidden")), None),
                self.row(self.check(
                    col.get("total") or False, lambda on, put=put: put(
                        total=on), "", f"{name} · " + self.word(
                            "schedule-total-column")), None))

    def appearance(self, box) -> None:
        self.hint(box, self.word("schedule-appearance-hint"))
        look = self._known["appearance"]

        def put(**what):
            self._put(appearance=what)
        for key, word in (("grid_lines", "schedule-grid-lines"),
                          ("outline", "schedule-outline"),
                          ("show_title", "schedule-show-title"),
                          ("show_headers", "schedule-show-headers")):
            box.addWidget(self.check(look[key], lambda on, key=key: put(
                **{key: on}), self.word(word)))
        for key, word in (("title_size", "schedule-title-size"),
                          ("header_size", "schedule-header-size"),
                          ("text_size", "schedule-text-size")):
            box.addWidget(self.row(self.word(word), self.number(
                look[key], lambda v, key=key: put(**{key: v}), 0.5, 20.0,
                " mm", 1, self.word(word)), None))
        box.addStretch(1)

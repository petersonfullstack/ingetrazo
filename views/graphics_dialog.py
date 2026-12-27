# SPDX-License-Identifier: GPL-3.0-or-later
"""What a view shows and how it draws it: its categories, the filters it
applies, the project's filters and the templates views follow."""
from __future__ import annotations

from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QListWidget,
                               QScrollArea, QVBoxLayout, QWidget)

from core.bim_sheet import SCALES
from core.i18n import tr
from views.engine_dialog import EngineDialog, free_name
from views.schedule_dialog import OPS

#: The categories of drawings and marks, apart from those of the model.
NOTES = {"dimension", "text", "levelmark", "bartag", "tag", "sectionmark",
         "elevationmark", "calloutmark", "detailline", "detailcomponent",
         "filledregion", "revisioncloud", "grid", "roomseparator",
         "propertyline", "areaboundary", "viewmark", "maskingregion",
         "interiormarker", "level", "titleblock"}
#: What a rule may test: the engine's name and its word.
PARAMS = {
    "type": "col-type", "mark": "col-mark", "comments": "col-comments",
    "level": "col-level", "elevation": "vg-param-elevation",
    "function": "prop-function", "structural": "prop-structural",
    "material": "col-material", "system": "col-system",
    "width": "col-width", "height": "col-height",
    "thickness": "col-thickness", "length": "col-length",
    "area": "col-area", "volume": "col-volume",
    "diameter": "col-diameter", "sill": "col-sill",
    "type_mark": "info-type-mark", "description": "info-description",
    "manufacturer": "info-manufacturer", "model": "info-model",
    "fire_rating": "info-fire-rating", "name": "col-name",
    "number": "col-number", "component_name": "col-component"}


def categories(link) -> list:
    """``[(engine's name, what they are called)]``."""
    return [(c["category"], c["label"])
            for c in link.query("categories_list")]


class GraphicsDialog(EngineDialog):
    """The graphics of a ``view``, or of a ``template``."""

    def __init__(self, window, **target) -> None:
        self._target = target
        link = window.viewport.scene.bim
        super().__init__(window, link.word("dlg-visibility-graphics"),
                         (1180, 600), [
            (link.word("vg-model-categories"), "model"),
            (link.word("vg-annotation-categories"), "notes"),
            (link.word("vg-filters"), "filters")])

    def refresh(self) -> None:
        self._known = self.link.query("view_graphics_get", **self._target)
        super().refresh()

    def _rows(self, box, notes: bool) -> None:
        table = self.grid(box, [self.word("vg-visible"),
                                *self.override_heads(), ""], ())
        names = dict(categories(self.link))
        for row in self._known["categories"]:
            key = row["category"]
            if (key in NOTES) != notes:
                continue

            def put(key=key, **what):
                self.do("view_graphics_set", category=key, **self._target,
                        **what)
            self.line(
                table, self.check(row["visible"], lambda on, put=put: put(
                    visible=on), names.get(key, key)),
                *self.override_cells(row["overrides"], lambda change,
                                     put=put: put(overrides=change)),
                self.button(self.word("vg-reset"), lambda put=put: put(
                    reset=True), on=bool(row["overrides"])))

    def model(self, box) -> None:
        self._rows(box, False)

    def notes(self, box) -> None:
        self._rows(box, True)

    def filters(self, box) -> None:
        used = self._known["filters"]
        self.hint(box, self.word("vg-filter-priority") if used
                  else self.word("vg-no-filters"))
        free = [(f["id"], f["name"]) for f in self.link.query("filters_list")
                if f["id"] not in {u["filter"] for u in used}]
        add = self.choice(None, free, lambda v: self.do(
            "view_filter_add", filter=v, **self._target),
            self.word("vg-add-filter"))
        add.setPlaceholderText(self.word("vg-add-filter"))
        add.setEnabled(bool(free))
        box.addWidget(self.row(add, None, self.button(
            self.word("vg-edit-filters"), self._edit)))
        table = self.grid(box, [
            self.word("vg-filter"), self.word("vg-enabled"),
            self.word("vg-visible"), *self.override_heads(), ""], ())
        for k, use in enumerate(used):
            def put(use=use, command="view_filter_set", **what):
                self.do(command, filter=use["filter"], **self._target,
                        **what)
            self.line(
                table, use["name"],
                self.check(use["enabled"], lambda on, put=put: put(
                    enabled=on), "", self.word("vg-enabled")),
                self.check(use["visible"], lambda on, put=put: put(
                    visible=on), "", self.word("vg-visible")),
                *self.override_cells(use["overrides"], lambda change,
                                     put=put: put(overrides=change)),
                self.row(
                    self.small("chevron-up", self.word("vg-move-up"),
                               lambda put=put, k=k: put(
                                   command="view_filter_move", index=k - 1),
                               k > 0),
                    self.small("chevron-down", self.word("vg-move-down"),
                               lambda put=put, k=k: put(
                                   command="view_filter_move", index=k + 1),
                               k + 1 < len(used)),
                    self.small("close", self.word("vg-remove"),
                               lambda put=put: put(
                                   command="view_filter_remove"))))

    def _edit(self) -> None:
        dialog = FiltersDialog(self._window)
        dialog.finished.connect(lambda _r: self.refresh())
        dialog.show()


class ListDialog(EngineDialog):
    """A list at the left and what was picked of it at the right."""

    #: The picked one's number; None with an empty list.
    picked: int | None = None

    def rows(self) -> list[dict]:
        """What there is, each with ``id`` and ``name``."""
        return []

    def buttons(self) -> list:
        """The buttons under the list."""
        return []

    def show_one(self, box, one: dict) -> None:
        """The page of ``one``."""

    #: What is said when there is nothing.
    empty = ""

    def fill(self, box) -> None:
        rows = self.rows()
        ids = [r["id"] for r in rows]
        if self.picked not in ids:
            self.picked = ids[0] if ids else None
        both = QHBoxLayout()
        both.setSpacing(12)
        left = QVBoxLayout()
        some = QListWidget()
        some.setFixedWidth(210)
        some.addItems([r["name"] for r in rows])
        if self.picked is not None:
            some.setCurrentRow(ids.index(self.picked))
        some.currentRowChanged.connect(lambda k: self.pick(ids[k]))
        left.addWidget(some, 1)
        for button in self.buttons():
            left.addWidget(button)
        both.addLayout(left)
        page = QWidget()
        inside = QVBoxLayout(page)
        inside.setContentsMargins(0, 2, 6, 2)
        inside.setSpacing(8)
        if self.picked is None:
            self.hint(inside, self.word(self.empty))
            inside.addStretch(1)
        else:
            self.show_one(inside, rows[ids.index(self.picked)])
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(page)
        both.addWidget(scroll, 1)
        box.addLayout(both, 1)

    def pick(self, one: int) -> None:
        self.picked = one
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self, self.refresh)

    def made(self, answer) -> None:
        """Pick what a command just made."""
        if answer and "id" in answer:
            self.picked = answer["id"]
            self.refresh()

    def field(self, box, word: str, widget) -> None:
        name = self.word(word) if "-" in word else word
        holder = self.row(name, widget)
        holder.layout().itemAt(0).widget().setFixedWidth(206)
        holder.layout().setStretch(1, 1)
        box.addWidget(holder)

    def ticks(self, box, chosen, choices, send) -> None:
        """Every one of ``choices``, ticked when it is in ``chosen``;
        ``send(those ticked)``."""
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        for k, (key, text) in enumerate(choices):
            grid.addWidget(self.check(key in chosen, lambda on, key=key: send(
                [c for c, _t in choices
                 if (on if c == key else c in chosen)]), text), k // 3, k % 3)
        box.addLayout(grid)


class FiltersDialog(ListDialog):
    empty = "vg-no-filters-yet"

    def __init__(self, window) -> None:
        super().__init__(window, window.viewport.scene.bim.word(
            "dlg-filters"), (860, 600))

    def rows(self) -> list[dict]:
        return self.link.query("filters_list")

    def buttons(self) -> list:
        return [self.button(self.word("vg-new-filter"), lambda: self.made(
            self.do("filter_create", categories=["wall"], name=free_name(
                [f["name"] for f in self.rows()], lambda n: self.word(
                    "vg-default-filter-name", n=n))))),
            self.button(self.word("vg-delete-filter"), lambda: self.do(
                "filter_delete", filter=self.picked),
                on=self.picked is not None)]

    def show_one(self, box, one: dict) -> None:
        def put(**what):
            self.do("filter_set", filter=one["id"], **what)
        self.field(box, "prop-name", self.edit(
            one["name"], lambda t: put(name=t), self.word("prop-name")))
        self.hint(box, self.word("vg-filter-categories") + " — "
                  + self.word("vg-filter-categories-hint"))
        self.ticks(box, one["categories"], [
            c for c in categories(self.link) if c[0] not in NOTES],
            lambda v: put(categories=v))
        rules = one["rules"]
        self.hint(box, self.word("vg-filter-rules") + " — "
                  + self.word("vg-rules-hint"))
        box.addWidget(self.row(self.choice(one["any"], [
            (False, self.word("vg-rules-all")),
            (True, self.word("vg-rules-any"))], lambda v: put(any=v),
            self.word("vg-filter-rules")), None))
        params = [(p, self.word(w)) for p, w in PARAMS.items()]
        ops = [(o, self.word("filterop-" + o.replace("_", "-")))
               for o in OPS]
        for k, rule in enumerate(rules):
            def change(k=k, **what):
                put(rules=[{**r, **what} if n == k else r
                           for n, r in enumerate(rules)])
            value = self.edit(rule.get("value") or "", lambda t,
                              change=change: change(value=t),
                              self.word("vg-value"))
            value.setVisible(not rule["op"].startswith("has_"))
            box.addWidget(self.row(
                self.choice(rule["param"], params, lambda v, change=change:
                            change(param=v), self.word("vg-property")),
                self.choice(rule["op"], ops, lambda v, change=change:
                            change(op=v), self.word("vg-filter")), value,
                None, self.small("close", self.word("vg-remove-rule"),
                                 lambda k=k: put(rules=[
                                     r for n, r in enumerate(rules)
                                     if n != k]))))
        box.addWidget(self.row(self.button(
            self.word("vg-add-rule"), lambda: put(rules=[*rules, {
                "param": "mark", "op": "contains", "value": ""}])), None))
        found = self.link.query("filter_elements", filter=one["id"])
        found = found if isinstance(found, list) else found.get(
            "elements", ())
        self.hint(box, self.word("vg-filter-matches", count=len(found)))
        box.addStretch(1)


class TemplatesDialog(ListDialog):
    empty = "vg-no-templates"

    def __init__(self, window, view: int | None) -> None:
        self._view = view
        super().__init__(window, window.viewport.scene.bim.word(
            "dlg-view-templates"), (820, 560))

    def rows(self) -> list[dict]:
        return self.link.query("templates_list")

    def buttons(self) -> list:
        there = self.picked is not None
        return [
            self.button(self.word("vg-template-from-view"), lambda: self.made(
                self.do("template_create", view=self._view, name=free_name(
                    [t["name"] for t in self.rows()],
                    lambda n: tr("Template {n}", n=n))))),
            self.button(self.word("vg-apply-template"), lambda: self.do(
                "view_template_apply", template=self.picked,
                views=[self._view]), self.word("vg-apply-template-tip"),
                there and self._view is not None),
            self.button(self.word("vg-assign-template"), lambda: self.do(
                "view_template_assign", template=self.picked,
                views=[self._view]), self.word("vg-assign-template-tip"),
                there and self._view is not None),
            self.button(self.word("vg-delete-template"), lambda: self.do(
                "template_delete", template=self.picked), on=there)]

    def show_one(self, box, one: dict) -> None:
        def put(**what):
            self.do("template_set", template=one["id"], **what)
        self.field(box, "prop-name", self.edit(
            one["name"], lambda t: put(name=t), self.word("prop-name")))
        self.hint(box, self.word("vg-include-hint"))
        choices = {
            "scale": ("prop-scale", [(n, f"1:{n}") for n in sorted(
                {*SCALES, one["scale"]})]),
            "detail": ("prop-detail-level", [
                (k, self.word("detail-" + k))
                for k in ("coarse", "medium", "fine")]),
            "visual_style": ("prop-visual-style", [
                ("default", tr("As usual")), *(
                    (k, self.word("style-" + k.replace("_", "-"))) for k in (
                        "wireframe", "hidden_line", "shaded",
                        "consistent_colors", "textures"))]),
            "phase_filter": ("prop-phase-filter", [
                (f["id"], f["name"])
                for f in self.link.query("phase_filters_list")])}
        include = one["include"]
        for key, (word, values) in choices.items():
            now = one[key]
            now = now["id"] if isinstance(now, dict) else now
            holder = self.choice(now, values, lambda v, key=key: put(
                **{key: v}), self.word(word))
            self.field(box, word, self.row(holder, None, self.check(
                include[key], lambda on, key=key: put(include={key: on}),
                self.word("vg-include"))))
        self.field(box, "prop-cut-height", self.row(self.number(
            one["cut_height"], lambda v: put(cut_height=v), 0.05, 50.0,
            " m", 2, self.word("prop-cut-height")), None, self.check(
                include["cut_height"], lambda on: put(
                    include={"cut_height": on}), self.word("vg-include"))))
        for key, word in (("categories", "vg-categories-graphics"),
                          ("filters", "vg-filters")):
            self.field(box, word, self.row(self.button(
                self.word("vg-edit"), self._graphics), None, self.check(
                    include[key], lambda on, key=key: put(include={key: on}),
                    self.word("vg-include"))))
        names = {v["id"]: v["name"] for v in self.link.query("views_list")}
        self.hint(box, self.word("vg-template-views") + ": " + (", ".join(
            names.get(v["id"] if isinstance(v, dict) else v, "?")
            for v in one["views"]) or "—"))
        box.addStretch(1)

    def _graphics(self) -> None:
        GraphicsDialog(self._window, template=self.picked).show()

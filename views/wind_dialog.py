# SPDX-License-Identifier: GPL-3.0-or-later
"""The window of what pushes the structure sideways or is imposed on it: the
wind of NBR 6123 with the force it puts on each floor, what it does to the
walls and roofs of a shed, being out of plumb, temperature, shrinkage and
supports that move."""
from __future__ import annotations

import cmath
import math

import numpy as np
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from core import calc_wind
from core import nbr6123 as code
from core.calc_wind import WAYS
from core.i18n import tr
from views.calc_dialogs import number_text
from views.calc_diagram import MOST, Shown
from views.load_dialogs import AMBER, ModelDialog

GROUNDS = {"flat": "Flat or gently rolling (S1 = 1.0)",
           "valley": "Deep valley, sheltered every way (S1 = 0.9)",
           "top": "Top of a hill or of a slope",
           "own": "Your own S1"}
SECOND = {"auto": "By γz or α: 0.95·γz up to 1.30, P-Δ over it",
          "always": "Always with P-Δ"}
#: What counts of the wind and of being out of plumb.
COUNTS = {"wind": "The wind alone", "tilt": "Out of plumb alone",
          "both": "Both together",
          "apart": "Each by itself"}
RUBS = {.01: "Smooth (0.01)", .02: "Corrugated across the wind (0.02)",
        .04: "Ribbed across the wind (0.04)"}


class WindPages:
    """What is said of the wind, of the structure out of plumb and of what is
    imposed on it, in the windows that have it (:class:`ModelDialog`)."""

    def _read_wind(self) -> None:
        self.wind = calc_wind.said(self._scene, "wind")
        self.sway = calc_wind.said(self._scene, "sway")

    def say(self, section: str = "wind", **change) -> bool:
        try:
            step = calc_wind.keep(self._scene, section, **change)
        except calc_wind.Refused as why:
            self.wrong.setText(str(why))
            self.later()
            return False
        return self.apply(step)

    def _form(self, form) -> None:
        w, rep = self.wind, self.structure.wind
        self.line(form, tr("Basic speed, V0"), self.row(self.number(
            w["speed"] or 0.0, lambda v: self.say(speed=v or None), 0, 100,
            " m/s", 1, tr("Basic speed, V0"), tr("from the map")),
            self.check(w["speed"] == 0, lambda on: self.say(
                speed=0 if on else None), tr("no wind reaches it"))))
        self.line(form, tr("Ground around it, S2"), self.choice(
            w["category"], [(k, tr(v)) for k, v in
                            code.CATEGORY_NAMES.items()],
            lambda v: self.say(category=v), tr("Ground around it, S2")))
        self.line(form, tr("What it is, S3"), self.choice(
            w["group"], [(k, f"{tr(n)} ({number_text(v, 2)})") for k, (n, v)
                         in code.GROUPS.items()],
            lambda v: self.say(group=v), tr("What it is, S3")))
        ground = "own" if w["s1"] is not None else w["ground"]
        self.line(form, tr("Where it stands, S1"), self.choice(
            ground, [(k, tr(v)) for k, v in GROUNDS.items()],
            lambda v: self.say(s1=1.0) if v == "own" else self.say(
                ground=v, s1=None), tr("Where it stands, S1")))
        if ground == "own":
            self.line(form, "S1", self.number(w["s1"], lambda v: self.say(
                s1=v), .5, 2.0, "", 2, "S1"))
        elif ground == "top":
            self.line(form, tr("Mean slope of the hill"), self.number(
                w["angle"], lambda v: self.say(angle=v), 0, 90, "°", 1,
                tr("Mean slope of the hill")))
            self.line(form, tr("Height of the hill"), self.number(
                w["drop"], lambda v: self.say(drop=v), 0, 2000, " m", 1,
                tr("Height of the hill")))
        self.line(form, tr("Size of the gust"), self.choice(
            w["size"], [(None, tr("by its sides: {x} along X, {y} along Y",
                                  x=rep.size[0], y=rep.size[1])), *(
                (k, tr("Class {k}", k=k)) for k in "ABC")],
            lambda v: self.say(size=v), tr("Size of the gust")))
        self.line(form, tr("Rough wind of a large city (6.1.3)"), self.check(
            w["rough"], lambda on: self.say(rough=on), "", tr(
                "Rough wind of a large city (6.1.3)")))
        near = [self.check(w["neighbours"], lambda on: self.say(
            neighbours=on), "", tr("Tall buildings beside it"))]
        if w["neighbours"]:
            near += [tr("at"), self.number(
                w["gap"] or 0.0, lambda v: self.say(gap=v or None), 0, 500,
                " m", 1, tr("How far the nearest is"), tr("how far"))]
        self.line(form, tr("Tall buildings beside it"), self.row(*near))
        self.line(form, tr("Walls of concrete take what pushes it sideways"),
                  self.check(w["walls"], lambda on: self.say(walls=on), tr(
                      "it swings in {t} s (Table 31)", t=number_text(
                          rep.period, 2)) if rep.period else "", tr(
                              "Walls of concrete take what pushes it "
                              "sideways")))
        for name, key, found, low, high, unit, tip in (
                (tr("Way its sides run"), "turn", rep.turn, -90, 90, "°",
                 tr("As found from its beams: X of the building against X of "
                    "the project")),
                (tr("Height of the ground"), "base", rep.base, -100, 5000,
                 " m", tr("What the height over the ground is counted from")),
                (tr("What stands over the last floor"), "above", w["above"],
                 0, 50, " m", tr("A parapet or a tank the wind is on, too"))):
            value = w[key]
            field = self.number(found if value is None else value,
                                lambda v, key=key: self.say(**{key: v}), low,
                                high, unit, 2, name)
            field.setToolTip(tip)
            self.line(form, name, self.row(field, *([self.small(
                "undo", tr("As found"), lambda key=key: self.say(
                    **{key: None}))] if value is not None and key != "above"
                    else []), None))
        for n, axis in enumerate("XY") if rep.floors else ():
            own = w["drag"][n]

            def drag(v, n=n) -> None:
                new = list(self.wind["drag"])
                new[n] = v
                self.say(drag=new)
            self.line(form, tr("Drag along {axis}, Ca", axis=axis), self.row(
                self.number(rep.drag[n] if own is None else own, drag, 0, 3,
                            "", 2, tr("Drag along {axis}, Ca", axis=axis)),
                *([self.small("undo", tr("As the code has it"),
                              lambda n=n: drag(None, n))]
                  if own is not None else [QLabel(tr("Figure {n}",
                                                     n=rep.figure[n]))])))
        for key, words, most in (("s1s", "S1 of one way alone", 2.0), (
                "drags", "Ca of one way alone", 3.0)):
            if key == "drags" and not rep.floors:
                continue

            def own(v, k, key=key) -> None:
                new = list(self.wind[key])
                new[k] = v or None
                self.say(**{key: new})
            cells = []
            for k, name in enumerate(WAYS):
                field = self.number(w[key][k] or 0.0, lambda v, k=k, own=own:
                                    own(v, k), 0, most, "", 2,
                                    f"{tr(words)} {name}", "—")
                field.setFixedWidth(48)
                cells += [name, field]
            self.line(form, tr(words), self.row(*cells, None))
        self.line(form, tr("Ways it blows"), self.row(*(self.check(
            not w["off"].get(str(k)), lambda on, k=k: self.say(off={
                **{i: v for i, v in self.wind["off"].items() if i != str(k)},
                **({} if on else {str(k): True})}), name, name)
            for k, name in enumerate(WAYS))))

    def plumb(self, box) -> None:
        if not self.ready(box):
            return
        y, rep = self.sway, self.structure.wind
        table = self.grid(box, [tr("What"), tr("Value")], (0,))
        table.setMaximumHeight(170)
        self.line(table, tr("Out of plumb (NBR 6118, 11.3.3.4.1)"),
                  self.check(y["tilt"], lambda on: self.say(
                      "sway", tilt=on), "", tr(
                          "Out of plumb (NBR 6118, 11.3.3.4.1)")))
        self.line(table, tr("Second order of the whole (15.7)"), self.choice(
            y["second"], [(k, tr(v)) for k, v in SECOND.items()],
            lambda v: self.say("sway", second=v),
            tr("Second order of the whole (15.7)")))
        self.line(table, tr("Its loads over γf3 = 1.1, as 15.3.1 allows"),
                  self.check(y["gf3"], lambda on: self.say("sway", gf3=on),
                             "", tr("Its loads over γf3 = 1.1, as 15.3.1 "
                                    "allows")))
        if rep.plumb:
            rows = self.grid(box, [tr("Along"), tr(
                "Moment of the wind at the base"), tr("Out of plumb by"), tr(
                    "Its moment at the base"), tr("What counts")], (0,))
            for axis, (wind, lean, angle, how, n) in zip("XY", rep.plumb):
                self.line(rows, axis, number_text(wind, 0) + " kNm",
                          f"1/{number_text(1 / angle, 0)}", number_text(
                              lean, 0) + " kNm", tr(COUNTS[how]))
        self.hint(box, tr(
            "Out of plumb by 1/(100·√H), at most 1/200, less the more columns "
            "there are; of steel, 0.3 % of the weights (NBR 8800, 4.10.7.1.1). "
            "Where 30 % of the wind is over it, the wind counts alone; where "
            "the wind is under 30 % of it, it counts alone, by no less than "
            "1/300; in between, both. The second order is worked out with what "
            "cracks at 0.8 (columns), 0.4 (beams) and 0.3 (slabs) of its "
            "stiffness; γz and what came of it are in Forces and Diagrams › "
            "Stability, once calculated."))
        box.addStretch(1)

    # ---- imposed ----------------------------------------------------------------------------
    def imposed(self, box) -> None:
        if not self.ready(box):
            return
        y, s = self.sway, self.structure
        table = self.grid(box, [tr("What"), tr("Value"), tr(
            "What the code says")], (0,))
        table.setMaximumHeight(170)
        for key, name in (("rise", tr("Warmer than the mean by")),
                          ("fall", tr("Colder than the mean by"))):
            self.line(table, name, self.number(
                y[key], lambda v, key=key: self.say("sway", **{key: v}), 0,
                60, " °C", 1, name, tr("not looked at")),
                tr("10 to 15 °C, up to 50 cm thick (NBR 6118, 11.4.2.1)"))
        self.line(table, tr("Shrinkage of the concrete"), self.check(
            y["shrink"], lambda on: self.say("sway", shrink=on), "",
            tr("Shrinkage of the concrete")), tr(
                "15·10⁻⁵, 75 % humid or more (NBR 6118, 11.3.3.1)"))
        rows = self.grid(box, [tr("Column"), tr("Its foot goes down by")],
                         (0,))
        held = set(r["node"] for r in s.model["supports"])
        for stack in s.stacks:
            first = str(stack.pieces[0])
            if not any(b.i in held for b in s.bars.values()
                       if b.piece in stack.pieces):
                continue

            def sink(v, first=first) -> None:
                rest = {k: x for k, x in self.sway["settle"].items()
                        if k != first}
                self.say("sway", settle={**rest, **({first: v / 1000} if v
                                                    else {})})
            self.line(rows, stack.name, self.number(
                1000 * (y["settle"].get(first) or 0.0), sink, 0, 200, " mm",
                1, tr("Its foot goes down by"), tr("nothing")))
        self.hint(box, tr(
            "What is not said is not looked at, and the report says so. They "
            "are worked out elastic, of the whole section: creep, which eases "
            "them, is not counted. Supports that move and shrinkage count by "
            "1.2 where they do harm and are left out where they help "
            "(Table 11.1)."))


class WindDialog(WindPages, ModelDialog):
    def __init__(self, window) -> None:
        #: The way it blows in the lists and over the model.
        self._way = 0
        super().__init__(window, tr("Wind and Stability"), (1300, 800), [
            (tr("Wind"), "blow"), (tr("Walls and roofs of sheds"), "faces"),
            (tr("Out of plumb and second order"), "plumb"),
            (tr("Temperature and supports"), "imposed")])
        self.finished.connect(self._leave)
        self.tabs.currentChanged.connect(lambda _k: self._arrows())

    def read(self) -> None:
        super().read()
        self._read_wind()

    def refresh(self) -> None:
        super().refresh()
        self._arrows()

    def _leave(self) -> None:
        self._scene.calc_shown = None
        for view in self._window.shown_viewports():
            view.update()

    def _arrows(self) -> None:
        """The force on each floor over the model, the greatest 3 m long."""
        shown, s = None, self.structure
        if s is not None and self.wind["speed"] and s.wind.floors \
                and self.tabs.currentIndex() == 0:
            k = self._way
            n, sign = k // 2, 1 - 2 * (k % 2)
            most = max(f.forces[k] for f in s.wind.floors)
            axis = cmath.exp(1j * math.radians(s.wind.turn))
            way = sign * (1j if n else 1) * axis
            rows, words = [], []
            for f in s.wind.floors:
                if f.forces[k] < 1e-6:
                    continue
                x0, y0, x1, y1 = f.plan
                face = complex(x0 if sign > 0 else x1, (y0 + y1) / 2) \
                    if n == 0 else complex((x0 + x1) / 2,
                                           y0 if sign > 0 else y1)
                tip = face * axis
                long = 3 * f.forces[k] / most
                tail = tip - way * long
                head = [tip - way * .45 * cmath.exp(1j * a)
                        for a in (.4, -.4)]
                for a, b in ((tail, tip), (head[0], tip), (head[1], tip)):
                    rows.append(((a.real, a.imag, f.z), (b.real, b.imag,
                                                         f.z)))
                words.append(((tail.real, tail.imag, f.z), number_text(
                    f.forces[k], 1) + " kN", MOST))
            shown = Shown([(np.array(rows, float), MOST, 2.2)] if rows
                          else [], words)
        self._scene.calc_shown = shown
        for view in self._window.shown_viewports():
            view.update()

    # ---- the wind --------------------------------------------------------------------
    def blow(self, box) -> None:
        if not self.ready(box):
            return
        w = self.wind
        if w["speed"] is None:
            label = QLabel("<b>" + tr(
                "Say the basic speed of the place, from the map of NBR 6123 "
                "(Figure 1): it goes from 30 to 50 m/s. Till then there is no "
                "wind in the calculation.") + "</b>")
            label.setWordWrap(True)
            label.setStyleSheet(f"color: {AMBER}")
            box.addWidget(label)
        left = QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        form = self.grid(side, [tr("Wind"), tr("Value")], (1,))
        self._form(form)
        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(6, 0, 0, 0)
        self._floors(side)
        self.halves(box, left, right, (640, 620))

    def _floors(self, box) -> None:
        w, rep = self.wind, self.structure.wind

        def turn(k) -> None:
            self._way = k
            self._arrows()
        several = len(rep.blocks) > 1
        said = [tr("{x} m by {y} m, {h} m high", x=number_text(b.sides[0]),
                   y=number_text(b.sides[1]), h=number_text(b.high)) + (
                       f" · Ca {number_text(b.drag[0])} / "
                       f"{number_text(b.drag[1])}" if several else "")
                for b in rep.blocks or [rep]]
        box.addWidget(self.row(
            QLabel("<b>" + "<br>".join(said) + "</b>"), None,
            tr("On the model"), self.choice(self._way, list(enumerate(WAYS)),
                                            turn, tr("On the model"))))
        if not w["speed"]:
            self.hint(box, tr("No wind."))
            box.addStretch(1)
            return
        if not rep.floors:
            self.hint(box, tr("No floors that hold as one: the wind is on its "
                              "walls and roofs, in the next page."))
            box.addStretch(1)
            return
        # The two ways of an axis by themselves when they are not alike.
        ways = [k for k in range(4) if k % 2 == 0 or any(abs(
            f.forces[k] - f.forces[k - 1]) > .05 for f in rep.floors)]
        alone = {k: k + 1 in ways or k % 2 for k in ways}
        table = self.grid(box, [tr("Storey"), tr("Height"), tr(
            "Width, wind along X"), tr("Width, wind along Y"), "q (kN/m²)",
            *((WAYS[k] if alone[k] else "XY"[k // 2]) + " (kN)"
              for k in ways)], (0,))
        whole = [0.0] * len(ways)
        for f in reversed(rep.floors):
            own = w["width"].get(f.level) or [None, None]
            x0, y0, x1, y1 = f.plan
            cells = []
            for n, found in enumerate((y1 - y0, x1 - x0)):
                def wide(v, n=n, own=own, f=f, found=found) -> None:
                    new = list(own)
                    new[n] = None if abs(v - found) < .005 else v
                    self.say(width={**self.wind["width"], f.level: new})
                cells.append(self.number(found if own[n] is None else own[n],
                                         wide, 0, 500, " m", 2, tr(
                                             "Width, wind along X") if n == 0
                                         else tr("Width, wind along Y")))
            self.line(table, f.name, number_text(f.z - rep.base) + " m",
                      *cells, f"{number_text(f.q[0], 3)}", *(number_text(
                          f.forces[k], 1) for k in ways))
            whole = [a + f.forces[k] for a, k in zip(whole, ways)]
        self.line(table, tr("The whole"), "", "", "", "", *(number_text(
            v, 1) for v in whole))
        self.hint(box, tr(
            "The force on a floor is the drag on the band of the face that "
            "comes to it, NBR 6123:2023, 6.1.2. It is put off the middle by "
            "{e} % of the side, to each side of it (6.1.4): {n} cases. A "
            "width of 0 takes the wind off a floor.", e=number_text(
                100 * code.eccentricity(w["neighbours"]), 1),
            n=sum(c.nature == "wind" for c in self.structure.cases)))

    # ---- sheds ---------------------------------------------------------------------------
    def faces(self, box) -> None:
        if not self.ready(box):
            return
        w, s = self.wind, self.structure
        own = w["inside_own"]

        def inner(n, v) -> None:
            new = list(own)
            new[n] = v
            self.say(inside_own=new)
        box.addWidget(self.row(
            tr("Pressure inside (6.3.2)"), self.choice(
                w["inside"], [(k, tr(n)) for k, (n, _v) in
                              code.INSIDE.items()],
                lambda v: self.say(inside=v), tr("Pressure inside (6.3.2)")),
            *((self.number(own[n], lambda v, n=n: inner(n, v), -1.5, 1.5, "",
                           2, f"Ci {n + 1}") for n in (0, 1))
              if w["inside"] == "own" else ()), None))
        box.addWidget(self.row(
            tr("Its skin (6.1.5)"), self.choice(
                w["rub"], [(k, tr(v)) for k, v in RUBS.items()],
                lambda v: self.say(rub=v), tr("Its skin (6.1.5)")), None))
        roofs = s.read.roofs
        if roofs:
            table = self.grid(box, [tr("Roof"), tr("Shape"), tr("Slope"),
                                    tr("Your own coefficient, all over")],
                              (0,))
            table.setMaximumHeight(60 + 38 * min(len(roofs), 4))
            for r in roofs:
                value = w["roofs"].get(str(r.id))
                self.line(table, r.name, tr(ROOFS.get(r.shape, r.shape)),
                          number_text(100 * r.slope, 1) + " %", self.number(
                              value or 0.0, lambda v, r=r: self.say(roofs={
                                  **{k: x for k, x in self.wind[
                                      "roofs"].items() if k != str(r.id)},
                                  **({str(r.id): v} if v else {})}), -3, 3,
                              "", 2, tr("Your own coefficient, all over"),
                              tr("code")))
        cases = [c for c in s.cases if c.nature == "wind"]
        rows = [f for f in s.wind.faces
                if int(f[0].split("|")[1][0]) == self._way]

        def turn(k) -> None:
            self._way = k
            self.later()
        box.addWidget(self.row(tr("Wind"), self.choice(
            self._way, list(enumerate(WAYS)), turn, tr("Wind")), None))
        if not rows:
            self.hint(box, tr("Nothing over the last floor takes the wind on "
                              "its walls or roofs.") if cases else tr(
                                  "No wind."))
            box.addStretch(1)
            return
        table = self.grid(box, [tr("Part"), "Ce", "Ci", tr(
            "Pressure (kN/m²)")], (0,))
        seen = set()
        for _case, part, ce, ci, p in rows:
            if (part, ce, ci) not in seen:
                seen.add((part, ce, ci))
                self.line(table, part, number_text(ce), number_text(ci),
                          number_text(p, 3))
        self.hint(box, tr(
            "The parts have the names of Tables 6 to 8 of NBR 6123. What "
            "pushes in is positive, what pulls out is negative. The outer "
            "columns take the walls, the beams under it the roof. The peaks "
            "at the edges (cpe) are for tiles and purlins and are not here."))

    # ---- out of plumb --------------------------------------------------------------------


#: The shapes of the roofs, in words.
ROOFS = {"Flat": "Flat", "Shed": "One slope", "Gable": "Two slopes",
         "Hip": "With hips"}

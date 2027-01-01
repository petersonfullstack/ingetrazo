# SPDX-License-Identifier: GPL-3.0-or-later
"""The window of a stair: its width and its slab, its treads and its risers,
how many go in each flight, the landings and the well between flights — and a
stair flight by flight, straight ones and ones that turn."""
from __future__ import annotations

import numpy as np
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
from shapely.geometry import Polygon

from core import bim_place
from core.bim_link import BimCommand
from core.i18n import tr
from views.calc_dialogs import number_text
from views.engine_dialog import EngineDialog
from views.field_view import RodsView

#: The shapes as the engine keeps them and as its commands call them.
SHAPES = {"Straight": "Straight", "StraightLanding": "Straight with landing",
          "LShaped": "L-shaped", "UShaped": "U-shaped",
          "ThreeFlight": "Three flights", "Spiral": "Spiral",
          "Free": "Flight by flight"}
#: What a landing turns, the other values being written.
TURNS = (0, 90, -90, 180, -180, 45, -45)
MOST = 12


class StairDialog(EngineDialog):
    def __init__(self, window) -> None:
        self._stair: int | None = None
        super().__init__(window, tr("Stair, Flight by Flight"), (1240, 720))

    def read(self) -> None:
        rows = {int(n): r for n, r in self.link.project["elements"].items()
                if r["category"] == "stair"}
        chosen = self.selected("stair")
        if chosen and chosen[0] != getattr(self, "_marked", None):
            self._marked = self._stair = chosen[0]
        if self._stair not in rows:
            self._stair = next(iter(rows), None)
        self.rows = rows
        if self._stair is not None:
            self.params = self.link.query("element_get", id=self._stair)[
                "params"]
            self.check = self.link.query("stair_check", id=self._stair)
            self.kind = self.link.query("type_get", type=rows[self._stair][
                "type"])["params"]

    # ---- what is changed ------------------------------------------------------------------------
    def _set(self, **change) -> None:
        self.do("element_set", id=self._stair, params=change)

    def _lay(self, **change) -> None:
        self._set(layout=change)

    def _to_type(self, **change) -> None:
        """Another width or another slab: of a type that has them."""
        now = {"width": self.kind["width"], "waist": self.kind["build"][
            "waist"], **change}
        n = self._stair

        def work(link, scene):
            kind = bim_place.concrete_stair_type(link, scene, **now)
            link.run("elements_set_type", type=kind, ids=[n])
            return {}
        self.do(BimCommand(work))

    def _legs(self) -> list:
        """Its flights, those of another shape as it has them."""
        lay = self.params["layout"]
        if lay["shape"] == "Free":
            return [dict(leg) for leg in lay.get("legs") or [{}]]
        turn = {"LShaped": 90.0, "UShaped": 180.0, "ThreeFlight": 90.0}.get(
            lay["shape"], 0.0)
        many = {"Straight": 1, "ThreeFlight": 3, "Spiral": 1}.get(
            lay["shape"], 2)
        given = [lay.get("split", 0), lay.get("split2", 0)]
        legs = [{"risers": given[k] if k < many - 1 and k < 2 else 0,
                 "turn": turn, "landing": lay.get("landing", 0.0)
                 if lay["shape"] != "LShaped" else 0.0} for k in range(many)]
        if lay["shape"] == "Spiral":
            far = lay["inner_radius"] + self.kind["width"] / 2
            legs = [{"bend": round(min(float(np.degrees(
                self.check["run"] / far)), 720.0), 1)}]
        return legs

    def _shaped(self, shape: str) -> None:
        self._lay(**({"shape": "Free", "legs": self._legs()}
                     if shape == "Free" else {"shape": shape}))

    def _leg(self, k: int, **change) -> None:
        legs = self._legs()
        legs[k] = {**legs[k], **change}
        self._lay(legs=legs)

    def _more(self) -> None:
        legs = self._legs()
        before = legs[-2] if len(legs) > 1 else {"turn": 180.0}
        legs[-1:] = [{**before, "bend": 0.0}, legs[-1]]
        self._lay(legs=legs)

    def _fewer(self, k: int) -> None:
        legs = self._legs()
        legs.pop(k)
        self._lay(legs=legs)

    # ---- the window --------------------------------------------------------------------------------
    def fill(self, box) -> None:
        if self._stair is None:
            self.hint(box, tr("There are no stairs yet: draw one with "
                              "Concrete Stair."))
            box.addStretch(1)
            return
        left = QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        side.addWidget(self.row(tr("Stair"), self.choice(
            self._stair, [(n, r["mark"] or f"{tr('Stair')} {n}")
                          for n, r in self.rows.items()], self._go,
            tr("Stair")), None))
        self._sizes(side)
        lay = self.params["layout"]
        if lay["shape"] == "Free":
            self._flights(side)
        side.addStretch(1)
        self._says(side)
        self.halves(box, left, self._plan(), (740, 460))

    def _go(self, n: int) -> None:
        self._stair = n
        self.later()

    def _sizes(self, box) -> None:
        lay, shape = self.params["layout"], self.params["layout"]["shape"]
        rows = [(tr("Shape"), self.choice(shape, [
            (k, tr(v)) for k, v in SHAPES.items()], self._shaped,
            tr("Shape")))]
        if shape not in ("Straight", "StraightLanding"):
            rows.append((tr("Turns to"), self.choice(lay["turn"], [
                ("Left", tr("the left")), ("Right", tr("the right"))],
                lambda v: self._lay(turn=v), tr("Turns to"))))
        cast = self.kind["build"]["construction"] == "CastInPlace"

        def cm(name, value, send, low=0.0, high=2000.0, places=1, none=""):
            rows.append((name, self.number(
                (value or 0.0) * 100, lambda v: send(v / 100), low, high,
                " cm", places, name, none=none)))

        def count(name, value, send, high=200) -> None:
            rows.append((name, self.number(
                value or 0, lambda v: send(int(v)), 0, high, "", 0, name,
                none=tr("automatic"))))
        if cast:
            cm(tr("Width"), self.kind["width"], lambda v: self._to_type(
                width=v), 60, 1000)
            cm(tr("Slab"), self.kind["build"]["waist"], lambda v:
               self._to_type(waist=v), 7, 60)
        cm(tr("Tread"), lay["tread"], lambda v: self._lay(tread=v), 0, 200, 1,
           tr("automatic"))
        count(tr("Risers"), lay["risers"], lambda v: self._lay(risers=v))
        cm(tr("Starts above the level"), self.params.get("base_offset"),
           lambda v: self._set(base_offset=v), -1000, 1000)
        if shape in ("StraightLanding", "LShaped", "UShaped", "ThreeFlight"):
            count(tr("Risers of the first flight"), lay["split"],
                  lambda v: self._lay(split=v))
        if shape == "ThreeFlight":
            count(tr("Risers of the second flight"), lay["split2"],
                  lambda v: self._lay(split2=v))
        if shape in ("StraightLanding", "UShaped"):
            cm(tr("Depth of the landing"), lay["landing"], lambda v: self._lay(
                landing=v), 0, 1000, 1, tr("as the width"))
        if shape in ("UShaped", "Free"):
            cm(tr("Well between the flights"), lay["gap"], lambda v: self._lay(
                gap=v), 0, 1000)
        if shape == "LShaped":
            count(tr("Turning steps"), lay["winders"], lambda v: self._lay(
                winders=v if v != 1 else 2), 6)
        if shape == "Spiral":
            cm(tr("Inner radius"), lay["inner_radius"], lambda v: self._lay(
                inner_radius=v), 0, 2000)
        table = self.grid(box, ["", "", "", ""], (0, 2))
        table.horizontalHeader().hide()
        for a in range(0, len(rows), 2):
            pair = [*rows[a:a + 2], ("", QLabel(""))]
            self.line(table, *pair[0], *pair[1])
        table.setFixedHeight(6 + 38 * ((len(rows) + 1) // 2))

    def _flights(self, box) -> None:
        legs = self._legs()
        runs = self.check["runs"]
        table = self.grid(box, [
            tr("Flight"), tr("Risers"), tr("It turns (°)"), tr("After it"),
            tr("Turn (°)"), tr("Depth"), ""], ())
        last = len(legs) - 1
        for k, leg in enumerate(legs):
            there = k < len(runs)
            on = not leg.get("joined")
            turn = leg.get("turn") or 0.0
            self.line(
                table, str(k + 1), self.number(
                    leg.get("risers") or 0, lambda v, k=k: self._leg(
                        k, risers=int(v)), 0, 200, "", 0, tr("Risers"),
                    none=tr("automatic")) if k < last else (
                        str(runs[k]["treads"] + 1) if there else "0"),
                self.number(leg.get("bend") or 0.0, lambda v, k=k: self._leg(
                    k, bend=v), -720, 720, "", 0, tr("It turns (°)"),
                    none=tr("straight")),
                self.choice(on, [(True, tr("a landing")), (False, tr(
                    "straight on into the next"))], lambda v, k=k: self._leg(
                        k, joined=not v), tr("After it"))
                if k < last else tr("the floor above"),
                self.choice(turn, [(v, f"{v:g}") for v in dict.fromkeys(
                    (*map(float, TURNS), turn))], lambda v, k=k: self._leg(
                        k, turn=v), tr("Turn (°)")) if k < last and on
                else "—",
                self.number((leg.get("landing") or 0.0) * 100,
                            lambda v, k=k: self._leg(k, landing=v / 100), 0,
                            1000, "", 0, tr("Depth"), none=tr(
                                "as the width")) if k < last and on else "—",
                self.small("delete", tr("Take it away"), lambda k=k:
                           self._fewer(k), len(legs) > 1))
        table.setMinimumHeight(40 + 38 * min(len(legs), 8))
        box.addWidget(self.row(
            self.button(tr("Add a flight"), self._more, "", len(legs) < MOST),
            None, tr("All alike"), self.button(tr("Half turns"), lambda:
                                               self._alike(180.0)),
            self.button(tr("Quarter turns"), lambda: self._alike(90.0))))
        self.hint(box, tr("A turn is positive to the side the stair turns to. "
                          "The risers of the last flight are those left."))

    def _alike(self, turn: float) -> None:
        self._lay(legs=bim_place.flights(turn, max(len(self._legs()), 3)))

    def _says(self, box) -> None:
        c = self.check
        box.addWidget(QLabel(tr(
            "{n} risers of {h} cm, treads of {b} cm; 2h + b = {k} cm",
            n=c["risers"], h=number_text(c["riser"] * 100, 1), b=number_text(
                c["tread"] * 100, 1), k=number_text(c["blondel"] * 100, 1))))
        for issue in c["issues"]:
            label = QLabel(issue["message"])
            label.setWordWrap(True)
            box.addWidget(label)

    def _plan(self) -> QWidget:
        """Its steps and its landings from above."""
        view = RodsView(tr("From above"))
        rings = []
        shown = self.link.shown.get(self.link.id_of(self._stair))
        for f in shown.group.mesh.faces if shown is not None else ():
            ring = np.array([v.toTuple() for v in f.vertices], float)
            n = np.cross(ring - ring[0], np.roll(ring, -1, 0) - ring[0]).sum(0)
            size = np.linalg.norm(n)
            if size > 1e-6 and n[2] / size > .99:
                rings.append((float(ring[:, 2].mean()), ring[:, :2]))
        seen = [(z, r) for z, r in rings if not any(
            o > z + .01 and Polygon(q).contains(Polygon(r).centroid)
            and z > o - .5 for o, q in rings)]
        view.show_bars([r for _z, r in sorted(seen, key=lambda r: r[0])], [])
        return view

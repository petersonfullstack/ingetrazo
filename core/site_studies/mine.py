# SPDX-License-Identifier: GPL-3.0-or-later
"""Ore in the ground: how rich each block is between the samples, and the pit
that leaves most money."""
from __future__ import annotations

import json
import math

import numpy as np
import shapely

from core import civil, roads
from core.i18n import tr
from core.site_studies import (Field, Ground, Made, Plot, Study, Table, shapes, study)
from core.site_studies.road import CUT, FILL, number
from core.units import localized

TONES = ((0.62, 0.62, 0.60), (0.45, 0.60, 0.80), (0.45, 0.75, 0.50),
         (0.95, 0.80, 0.30), (0.90, 0.45, 0.15), (0.80, 0.12, 0.12))
#: As many blocks as are worked out while one waits.
MOST = 9000


def samples_of(text) -> list:
    """``[(x, y, z, grade)]`` of the lines ``x y z grade``."""
    from core.site_studies.survey import _value
    out = []
    for line in str(text).splitlines():
        cells = line.replace(";", " ").replace("\t", " ").split()
        values = [_value(c) for c in cells[-4:]]
        if len(values) == 4 and None not in values:
            out.append(tuple(values))
    return out


def money(value: float) -> str:
    return localized(f"{value:,.0f}".replace(",", " "))


@study
class Ore(Study):
    key, name, icon = "ore", "Ore and the Best Pit", "mass"
    about = ("How rich the ground is between samples, block by block, and "
             "the pit that leaves most money, with its phases and years.")
    pick = "area"
    fields = (
        Field("samples", "Samples (X Y level grade)", "", "lines"),
        Field("block", "Side of each block", 10.0, least=0.5),
        Field("high", "Height of each block", 10.0, least=0.5),
        Field("floor", "Level of the bottom", 0.0, least=None),
        Field("weight", "Weight of the rock (t/m³)", 2.7, "number",
              least=0.5),
        Field("price", "Price of each unit of grade, per ton", 40.0,
              "number"),
        Field("kept", "Share recovered", 0.9, "percent", most=1.0),
        Field("process", "To process each ton", 12.0, "number"),
        Field("dig_cost", "To dig each ton", 2.5, "number"),
        Field("slope", "Angle of the walls", 45.0, "angle", least=10.0,
              most=80.0),
        Field("phases", "Phases", 3, "number", least=1, most=8),
        Field("plant", "Tons of ore the plant takes a year (0: no plan)",
              0.0, "number"),
        Field("fleet", "Tons the trucks move a year (0: no limit)", 0.0,
              "number"),
        Field("rate", "Interest a year", 0.10, "percent", most=1.0),
        Field("show", "Shown", "pit", "choice", (
            ("pit", "The pit"), ("ore", "The ore in the ground"))))

    def start(self, on, d):
        if d["samples"]:
            return d
        low = min(on.heights(shapes.dense(d["pts"], 5.0, True)))
        area = shapely.Polygon([p[:2] for p in d["pts"]]).area
        side = float(max(2, round(math.sqrt(area / 400))))
        return {**d, "block": side, "high": side,
                "floor": round(low - 8 * side, 1)}

    whole = True

    def digs_now(self, d) -> bool:
        return d["show"] == "pit" and len(samples_of(d["samples"])) > 1

    def dig(self, key, d, terrain=None):
        """The pit in the ground: down to the floor of each column of
        blocks."""
        got = self.worked(Ground(terrain), d)
        if isinstance(got, str):
            return None
        rows = np.argwhere(got["floor"] >= 0)
        if not len(rows):
            return None
        b = d["block"]
        (x0, y0), h = got["corner"], d["high"]
        x, y = x0 + rows[:, 1] * b, y0 + rows[:, 0] * b
        z = d["floor"] + got["floor"][got["floor"] >= 0] * h
        whole = shapely.union_all(shapely.box(x, y, x + b, y + b),
                                  grid_size=1e-4)
        return [(whole, np.column_stack([x + b / 2, y + b / 2, z]).tolist(),
                 [], shapes.paint("Rock", (0.62, 0.56, 0.48)))]

    _known: dict = {}

    def worked(self, on, d):
        """The blocks and the best pit, or why there are none."""
        name = json.dumps({k: v for k, v in d.items() if k != "show"},
                          sort_keys=True), hash(roads.bare(
                              on.terrain).tobytes())
        if name not in self._known:
            if len(self._known) > 20:
                self._known.clear()
            self._known[name] = self.dug(on, d)
        return self._known[name]

    def dug(self, on, d):
        samples = samples_of(d["samples"])
        if len(samples) < 2:
            return tr("Type at least two samples: X, Y, level and grade, one "
                      "to a line")
        lot = shapely.make_valid(shapely.Polygon(
            [p[:2] for p in d["pts"]]))
        b, h = d["block"], d["high"]
        # (a wall climbs a block of height for each one aside, or it would
        # stand upright; and a ring of blocks round the lot holds it there)
        lean = b * math.tan(math.radians(d["slope"]))
        if h < lean - 1e-6:
            return tr("With walls at {angle}° each block of {side} m must be "
                      "{high} m high at least", angle=number(d["slope"], 0),
                      side=number(b, 1), high=number(lean, 1))
        ring = max(1, round(h / math.tan(math.radians(d["slope"])) / b)) * b
        x0, y0, x1, y1 = lot.bounds
        x0, y0 = x0 - ring, y0 - ring
        x1, y1 = x1 + ring, y1 + ring
        n = [max(1, math.ceil((x1 - x0) / b)), max(1, math.ceil(
            (y1 - y0) / b))]
        cx, cy = np.meshgrid(x0 + (np.arange(n[0]) + 0.5) * b,
                             y0 + (np.arange(n[1]) + 0.5) * b)
        if len(cx.ravel()) <= MOST:       # as high as the highest column
            top = max(on.heights(np.column_stack([cx.ravel(), cy.ravel()]),
                                 bare=True))
            n.append(max(1, math.ceil((top - d["floor"]) / h)))
        if math.prod(n) > MOST:
            return tr("{n} blocks are too many: make them larger or the "
                      "bottom higher", n=math.prod(n))
        inside = shapely.contains_xy(lot, cx.ravel(), cy.ravel())
        got = civil.call(
            "ore", key=on.bare, samples=samples, origin=[x0, y0, d["floor"]],
            n=n, size=[b, b, h], density=d["weight"], price=d["price"],
            recovery=d["kept"], process=d["process"], mining=d["dig_cost"],
            slope=math.radians(d["slope"]), phases=int(d["phases"]),
            plant=d["plant"], fleet=d["fleet"], discount=d["rate"],
            inside=inside.tolist())
        shape = (n[2], n[1], n[0])
        out = inside.reshape(shape[1:])
        return {**got, "grade": np.array(got["grade"]).reshape(shape),
                "ore_there": out & ~np.array(got["air"], bool).reshape(shape)
                & np.array(got["worth"], bool).reshape(shape),
                "floor": np.array(got["floor"]).reshape(shape[1:]),
                "corner": (x0, y0), "n": n, "top": top}

    def make(self, on, d):
        out = Made(lines=[shapes.on_ground(on, d["pts"], closed=True)])
        got = self.worked(on, d)
        if isinstance(got, str):
            out.notes.append(got)
            return out
        (x0, y0), b, h, n = got["corner"], d["block"], d["high"], got["n"]
        grade, floor = got["grade"], got["floor"]
        most = max(float(grade.max()), 1e-9)
        tone = np.minimum((grade / most * 6).astype(int), 5)
        samples, lift = samples_of(d["samples"]), 0.0
        if d["show"] == "ore":            # lifted out of the ground, seen
            lift = got["top"] - d["floor"] + h
            out.notes.append(tr("The ore is drawn {high} m over its place",
                                high=number(lift, 1)))
        for k, color in enumerate(TONES):
            paint = shapes.paint(tr("Grade") + localized(
                f" {most * k / 6:.2f} – {most * (k + 1) / 6:.2f}"), color)
            if d["show"] == "ore":
                spots = np.argwhere(got["ore_there"] & (tone == k))
                if len(spots):
                    out.flat.append((np.concatenate([shapes.box(
                        x0 + (i + 0.5) * b, y0 + (j + 0.5) * b,
                        d["floor"] + z * h + lift,
                        d["floor"] + (z + 1) * h + lift, b * 0.96, b * 0.96)
                        for z, j, i in spots]), paint))
                continue
            # the grade of the rock at the bottom of each column
            j, i = np.nonzero(floor >= 0)
            mine = tone[floor[j, i], j, i] == k
            x, y = x0 + i[mine] * b, y0 + j[mine] * b
            if len(x):
                out.flat.append((shapes.draped(on, shapely.union_all(
                    shapely.box(x, y, x + b, y + b), grid_size=1e-4), 0.05),
                    paint))
        for x, y, z, g in samples:
            out.labels.append((number(g), (x, y, z + lift)))
        dug = got["ore"] + got["waste"]
        out.facts = [
            (tr("What it leaves"), money(got["value"]), "info"),
            (tr("Ore (t)"), money(got["ore"]), "info"),
            (tr("Waste (t)"), money(got["waste"]), "info"),
            (tr("Waste for each ton of ore"), number(
                got["waste"] / got["ore"]) if got["ore"] else "–", "info"),
            (tr("Blocks"), money(math.prod(n)), "info")]
        if not dug:
            out.notes.append(tr("No pit pays with those prices"))
        out.tables = [
            Table(tr("Ore by grade"), [
                tr("From the grade"), tr("Tons"), tr("Mean grade")], [[
                    number(r["cutoff"]), money(r["tonnes"]),
                    number(r["grade"], 3)] for r in got["tonnage"]]),
            Table(tr("Benches"), [
                tr("Top (m)"), tr("Ore (t)"), tr("Waste (t)"),
                tr("Mean grade"), tr("Waste for each ton of ore")], [[
                    number(r["z"]), money(r["ore"]), money(r["waste"]),
                    number(r["grade"], 3), number(r["strip"])]
                    for r in got["benches"]]),
            Table(tr("Phases"), [
                tr("Price (%)"), tr("Ore (t)"), tr("Waste (t)"),
                tr("Leaves at that price")], [[
                    number(r["factor"] * 100, 0), money(r["ore"]),
                    money(r["waste"]), money(r["value"])]
                    for r in got["phases"]])]
        out.plots = [Plot(tr("Ore by grade"), tr("From the grade"),
                          tr("Tons"), [(tr("Tons"), [[
                              r["cutoff"], r["tonnes"]]
                              for r in got["tonnage"]], FILL, "line")])]
        if got["plan"]:
            rows = got["plan"]["rows"]
            out.facts.insert(1, (tr("Worth today"), money(
                got["plan"]["npv"]), "info"))
            out.tables.append(Table(tr("Year by year"), [
                tr("Year"), tr("Ore (t)"), tr("Waste (t)"),
                tr("Mean grade"), tr("What it gives"), tr("Worth today")], [[
                    str(r["period"]), money(r["ore"]), money(r["waste"]),
                    number(r["grade"], 3), money(r["cash"]),
                    money(r["pv"])] for r in rows]))
            out.plots.append(Plot(tr("Year by year"), tr("Year"),
                                  tr("What it gives"), [(tr("What it gives"), [[
                                      r["period"], r["cash"]]
                                      for r in rows], CUT, "bars")]))
            if got["plan"]["left"]:
                out.notes.append(tr("{n} blocks do not fit in the plan",
                                    n=got["plan"]["left"]))
        return out

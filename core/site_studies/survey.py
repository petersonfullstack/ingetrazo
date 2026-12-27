# SPDX-License-Identifier: GPL-3.0-or-later
"""The surveyor's work on a terrain: points measured or worked out, a
traverse, a field book with its adjustment, and what was built checked against
what was designed."""
from __future__ import annotations

import csv
import io
import math

import shapely

from core import civil
from core.i18n import tr
from core.site_studies import (Field, Ground, Made, Study, Table, shapes,
                               study)
from core.site_studies.road import number
from core.units import localized

#: The tones of what is right, what is wrong and what could not be told.
GOOD, WRONG, UNTOLD = (0.16, 0.55, 0.25), (0.80, 0.16, 0.14), (0.5, 0.5, 0.5)


# ---- Points as rows: [name, x, y, z or None, what it is] ------------------------

def survey_shift(terrain) -> tuple:
    """What is added to a place of the terrain for its survey's
    coordinates."""
    from core.terrain_platform import _entry
    return tuple(_entry(terrain).get("survey") or (0.0, 0.0))


def _value(text):
    text = str(text).strip()
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def read_rows(text: str) -> list:
    """The points of a list: name, east, north, level and what it is, apart
    by commas, semicolons, tabs or spaces; a line of titles is left out."""
    text = text.replace("\r\n", "\n").strip("\n")
    out = []
    first = next((line for line in text.split("\n") if line.strip()), "")
    apart = next((c for c in (";", "\t", ",") if c in first), None)
    for line in csv.reader(io.StringIO(text), delimiter=apart) if apart \
            else (row.split() for row in text.split("\n")):
        cells = [c.strip() for c in line]
        if len(cells) < 3:
            continue
        name, values = cells[0], [_value(c) for c in cells[1:4]]
        if None in values[:2]:
            numbers = [_value(c) for c in cells[:3]]
            if None in numbers[:2]:
                continue
            name, values = "", numbers       # no names: the first is east
        out.append([name or f"P{len(out) + 1}", values[0], values[1],
                    values[2] if len(values) > 2 else None,
                    " ".join(cells[4:]).strip()])
    return out


def placed_rows(terrain, rows) -> tuple:
    """``(rows, shift)``: the rows of a list in the terrain's own
    coordinates. Coordinates far from it are its survey's; where it has none,
    the corner of the points goes to the corner of the terrain."""
    from core import roads
    tris = roads.bare(terrain).reshape(-1, 3)
    low, high = tris.min(0), tris.max(0)
    size = max(high[:2] - low[:2])
    dx, dy = survey_shift(terrain)

    def far(rows):
        x = sum(r[1] for r in rows) / len(rows)
        y = sum(r[2] for r in rows) / len(rows)
        return math.hypot(x - (low[0] + high[0]) / 2,
                          y - (low[1] + high[1]) / 2)
    if not rows or far(rows) < 5 * size + 100:
        return rows, None
    moved = [[r[0], r[1] - dx, r[2] - dy, *r[3:]] for r in rows]
    if far(moved) < 5 * size + 100:
        return moved, None
    dx = math.floor(min(r[1] for r in rows)) - math.floor(low[0])
    dy = math.floor(min(r[2] for r in rows)) - math.floor(low[1])
    return [[r[0], r[1] - dx, r[2] - dy, *r[3:]] for r in rows], (dx, dy)


def rows_of(on: Ground, d: dict) -> list:
    """The points of a study of points; those only clicked have the height of
    the ground."""
    if d.get("rows"):
        return d["rows"]
    return [[f"{d['prefix']}{k + 1}", x, y, z, ""] for k, ((x, y), z) in
            enumerate(zip([p[:2] for p in d["pts"]], on.heights(d["pts"])))]


def crosses(out: Made, spots, size: float, tone) -> None:
    for x, y, z in spots:
        out.lines += [[(x - size, y, z), (x + size, y, z)],
                      [(x, y - size, z), (x, y + size, z)]]
        out.flat.append((shapes.flat(shapes.rectangle(
            x, y, size, size, math.pi / 4), z + 0.01), tone))


def table_of(terrain, rows, title) -> Table:
    dx, dy = survey_shift(terrain)
    return Table(title, [tr("Point"), tr("East"), tr("North"), tr("Level"),
                         tr("What it is")], [[
                             r[0], number(r[1] + dx, 3), number(r[2] + dy, 3),
                             number(r[3], 3), r[4]] for r in rows])


def as_csv(terrain, rows) -> str:
    dx, dy = survey_shift(terrain)
    out = io.StringIO()
    write = csv.writer(out, delimiter=";", lineterminator="\r\n")
    write.writerow(["n", "e", "n", "z", "d"])
    write.writerows([[r[0], f"{r[1] + dx:.3f}", f"{r[2] + dy:.3f}",
                      "" if r[3] is None else f"{r[3]:.3f}", r[4]]
                     for r in rows])
    return out.getvalue()


class WithPoints(Study):
    """A study that comes out in points: they go to a file, and to a
    terrain."""

    def rows(self, on: Ground, d: dict) -> list:
        raise NotImplementedError

    def write_points(self, terrain, group) -> str:
        from core.site_studies import data
        return as_csv(terrain, self.rows(Ground(terrain), data(group)))

    def _terrain(self, scene, terrain, group):
        """A terrain of its own through the points."""
        from core.site_studies import data
        return terrain_through(terrain, [
            r[1:4] for r in self.rows(Ground(terrain), data(group))
            if r[3] is not None], group.name)

    files = (("Write the points…", "csv", "write_points"),)
    buttons = (("Make a terrain of them", "_terrain"),)


def terrain_through(terrain, points, name: str, opts=None):
    """The command that adds a terrain through ``points`` — triangles, or by
    a method (:data:`METHODS`) — where ``terrain`` is; None without enough
    points."""
    from PySide6.QtGui import QMatrix4x4, QVector3D

    from core.history import InsertGroupCommand
    from core.terrain_mesh import terrain_group
    if len(points) < 3:
        return None
    if opts:
        # (a hair less, for the last row to fall on the edge, not past it)
        got = civil.call("gridded", points=[list(p) for p in points],
                         opts={**opts, "step": opts["step"] * (1 - 1e-9)})
        if not got["ok"]:
            return None
        pts, tris = got["pts"], got["tris"]
    else:
        got = civil.call("mesh", points=[list(p) for p in points])
        pts, tris = got["pts"], got["tris"]
    if not tris:
        return None
    place = terrain.xform if terrain is not None else None
    group = terrain_group([
        place.map(QVector3D(*p)) if place is not None else QVector3D(*p)
        for p in pts], [tuple(t) for t in tris], name)
    if group.xform is None:
        group.xform = QMatrix4x4()
    return InsertGroupCommand(group)


#: How a surface goes through scattered points.
METHODS = (
    ("natural", "Natural neighbours"), ("kriging", "Kriging"),
    ("idw", "Inverse of the distance"), ("mincurv", "Least curvature"),
    ("rbf", "Radial functions"), ("shepard", "Shepard"),
    ("localpoly", "Local polynomials"), ("abos", "ABOS (tightened)"),
    ("nearest", "The nearest point"), ("movavg", "Mean of those around"),
    ("polyreg", "One slope for all (trend)"),
    ("krigerr", "How unsure each place is (kriging)"))


@study
class Points(WithPoints):
    key, name, icon = "points", "Survey Points", "spot-coordinates"
    about = ("Points measured or marked on the ground, with their name, "
             "coordinates and level.")
    pick = "points"
    fields = (Field("prefix", "Before the number", "P", "text",
                    when=lambda d: not d.get("rows")),
              Field("size", "Size of the crosses", 0.5, least=0.05),
              Field("joined", "Join the points of one code", True, "check",
                    when=lambda d: any(r[4] for r in d.get("rows") or ())),
              Field("list", "Points as a list", "", "lines"))

    def rows(self, on, d):
        return rows_of(on, d)

    def text(self, terrain, d) -> str:
        """The points as they are typed."""
        dx, dy = survey_shift(terrain)
        return "\n".join("; ".join((
            r[0], f"{r[1] + dx:.3f}", f"{r[2] + dy:.3f}",
            "" if r[3] is None else f"{r[3]:.3f}", r[4]))
            for r in rows_of(Ground(terrain), d))

    def typed(self, terrain, d, text: str) -> dict:
        rows, _shift = placed_rows(terrain, read_rows(text))
        return {"rows": rows, "pts": [r[1:3] for r in rows]}

    def reshaped(self, on, d, pts) -> dict:
        """Its values with its points moved by hand."""
        if not d.get("rows"):
            return {"pts": pts}
        if len(pts) != len(d["rows"]):
            gone = next((k for k, (r, p) in enumerate(zip(d["rows"], pts))
                         if math.dist(r[1:3], p) > 1e-6), len(pts))
            return {"pts": pts, "rows": d["rows"][:gone]
                    + d["rows"][gone + 1:]}
        return {"pts": pts, "rows": [[r[0], *p[:2], *r[3:]]
                                     for r, p in zip(d["rows"], pts)]}

    def make(self, on, d):
        rows, out = self.rows(on, d), Made()
        high = on.heights([r[1:3] for r in rows])
        spots = [(r[1], r[2], (z if r[3] is None else r[3]) + 0.03)
                 for r, z in zip(rows, high)]
        crosses(out, spots, d["size"] / 2, shapes.paint(
            "Survey point", (0.80, 0.16, 0.14)))
        out.labels = [(r[0], s) for r, s in zip(rows, spots)]
        known = [r[3] for r in rows if r[3] is not None]
        out.facts = [(tr("Points"), str(len(rows)), "info"),
                     *([(tr("Lowest"), min(known), "length"),
                        (tr("Highest"), max(known), "length")]
                       if known else [])]
        out.tables = [table_of(on.terrain, rows, tr("Survey Points"))]
        lines = self.walked(rows) if d["joined"] else []
        if lines:
            out.lines += [[(x, y, z + 0.03) for x, y, z in f["pts"]]
                          for f in lines]
            out.facts.append((tr("Lines of the codes"), str(len(lines)),
                              "info"))
            out.tables.append(Table(tr("Lines of the codes"), [
                tr("Code"), tr("Points"), tr("Length (m)"), tr("Closed")], [[
                    f["code"], str(len(f["pts"]) - bool(f["closed"])),
                    f"{shapely.LineString(f['pts']).length:.2f}",
                    tr("Yes") if f["closed"] else ""] for f in lines]))
        return out

    @staticmethod
    def walked(rows) -> list:
        """The lines of the points whose code is asked to be a line: some
        point of it says where one begins, ends or closes."""
        if not any(r[4] for r in rows):
            return []
        return [f for f in civil.call("codedLines", rows=rows) if f["coded"]]

    def _edges(self, scene, terrain, group):
        """The ground through the lines of the codes."""
        from core.breaklines import BreaklineCommand
        from core.site_studies import data
        lines = self.walked(data(group).get("rows") or [])
        return BreaklineCommand(terrain, [f["pts"] for f in lines]
                                ) if lines else None

    buttons = (*WithPoints.buttons, ("Ground through their lines", "_edges"))


@study
class Traverse(WithPoints):
    key, name, icon = "traverse", "Traverse", "draw-polygon"
    about = ("A line of stations from angles or bearings and distances: how "
             "well it closes, and its corners put right.")
    pick = "points"
    fields = (
        Field("legs", "Angles and distances", "", "lines"),
        Field("mode", "Each line has", "angles", "choice", (
            ("angles", "The angle to the right and the distance"),
            ("bearings", "The bearing or azimuth and the distance"))),
        Field("back", "Azimuth to the point behind", 0.0, "angle",
              least=None, when=lambda d: d["mode"] == "angles"),
        Field("ends", "It ends", "loop", "choice", (
            ("loop", "Where it started"),
            ("known", "On the second point clicked"))))
    #: What each line looks like, for who types the first one.
    sample = ("90°00'00\" 50.000 A\n90°00'00\" 40.000 B\n"
              "90°00'00\" 50.000 C\n90°00'00\" 40.000 D")

    def start(self, on, d):
        return {**d, "legs": d["legs"] or self.sample}

    def worked(self, d):
        return civil.call(
            "traverse", text=d["legs"], mode=d["mode"], start=d["pts"][0],
            backsight=d["back"], close=d["pts"][1] if d["ends"] == "known"
            and len(d["pts"]) > 1 else None)

    def rows(self, on, d):
        got = self.worked(d)
        first = [[tr("Start"), *d["pts"][0][:2], None, ""]]
        rows = first + [[s["name"] or str(k + 1), s["ax"], s["ay"], None, ""]
                        for k, s in enumerate(got.get("stations") or ())]
        for r, z in zip(rows, on.heights([r[1:3] for r in rows])):
            r[3] = z
        return rows

    def make(self, on, d):
        got = self.worked(d)
        if not got["ok"]:
            out = Made(notes=got["problems"] or [
                tr("Type the angles and the distances of the traverse")])
            crosses(out, [(x, y, z + 0.03) for (x, y), z in zip(
                [p[:2] for p in d["pts"]], on.heights(d["pts"]))], 0.25,
                shapes.steel())
            return out
        rows = self.rows(on, d)
        raw = [d["pts"][0][:2], *([s["x"], s["y"]]
                                  for s in got["stations"])]
        out = Made(notes=got["problems"], lines=[
            shapes.on_ground(on, [r[1:3] for r in rows], 0.06)])
        if got["linear"]["dist"] > 0.005:
            out.lines.append(shapes.on_ground(on, raw, 0.04))
        crosses(out, [(r[1], r[2], r[3] + 0.05) for r in rows], 0.25,
                shapes.paint("Survey point", (0.80, 0.16, 0.14)))
        out.labels = [(r[0], (r[1], r[2], r[3])) for r in rows[1:]]
        wrong = got["angular"]["misclosure"]
        out.facts = [
            (tr("Length"), got["length"], "length"),
            (tr("Misses closing by"), localized(
                f"{got['linear']['dist'] * 1000:.1f} mm"), "info"),
            (tr("Precision"), tr("Exact") if got["precision"] is None
             else f"1 : {got['precision']:.0f}", "info"),
            *([(tr("Angles miss by"), localized(f"{wrong * 3600:.1f}″"),
                "info")] if wrong is not None else [])]
        dx, dy = survey_shift(on.terrain)
        out.tables = [Table(tr("Traverse"), [
            tr("Station"), tr("Azimuth"), tr("Distance (m)"), tr("East"),
            tr("North"), tr("East put right"), tr("North put right")], [[
                s["name"] or str(k + 1), degrees(
                    90 - math.degrees(s["dir"])), number(s["dist"], 3),
                number(s["x"] + dx, 3), number(s["y"] + dy, 3),
                number(s["ax"] + dx, 3), number(s["ay"] + dy, 3)]
                for k, s in enumerate(got["stations"])])]
        return out


def degrees(value: float) -> str:
    """An azimuth in degrees, minutes and seconds."""
    total = round((value % 360) * 36000)
    return localized(f"{total // 36000:d}°{total // 600 % 60:02d}'"
                     f"{total % 600 / 10:04.1f}″")


#: What a line of a field book that could not be used lacks.
LACKS = {
    "col.nostation": "Station {name} has no coordinates: its points are "
                     "left out",
    "col.nobacksight": "Station {name} has no point behind: its points are "
                       "left out",
    "col.shot": "Line {name} could not be read",
    "col.empty": "There is no reading in the field book",
}


@study
class FieldBook(WithPoints):
    key, name, icon = "fieldbook", "Field Book", "keyboard"
    about = ("The readings of a total station as its file has them (RW5, "
             "GSI, JobXML or a list): the points, put right by least "
             "squares.")
    pick = "none"
    fields = (
        Field("text", "Readings", "", "lines"),
        Field("angle", "Angles in", "deg", "choice", (
            ("deg", "Degrees with decimals"), ("dms", "Degrees.minutes"),
            ("gon", "Grads"))),
        Field("adjust", "Put right by least squares", True, "check"),
        Field("sd_angle", "Precision of the angles (seconds)", 5.0, "number",
              least=0.01, when=lambda d: d["adjust"]),
        Field("sd_far", "Precision of the distances", 0.005, least=1e-5,
              when=lambda d: d["adjust"]))
    #: A station that sees two points, as a list.
    sample = ("point,E1,100,100,10,station\npoint,R1,150,100,10,behind\n"
              "E1,R1,R1,0,90,50,0,\nE1,R1,P1,45,90,30,0,tree\n"
              "E1,R1,P2,90,90,20,0,pole")

    def start(self, on, d):
        return {**d, "text": d["text"] or self.sample}

    def worked(self, d):
        return civil.call("fieldbook", text=d["text"], angle=d["angle"],
                          adjust=d["adjust"], sdDir=d["sd_angle"],
                          sdDist=d["sd_far"])

    def rows(self, on, d, got=None):
        got = got or self.worked(d)
        right = (got["adjusted"] or {}).get("points", {})
        rows = [[p["n"], *((right[p["n"]]["x"], right[p["n"]]["y"])
                           if p["n"] in right else (p["x"], p["y"])),
                 p["z"], p["d"]] for p in got["points"]]
        return placed_rows(on.terrain, rows)[0]

    def make(self, on, d):
        got = self.worked(d)
        out = Made(notes=[tr(LACKS[code]).format(name=where)
                          for code, where in got["codes"] if code in LACKS])
        rows = self.rows(on, d, got)
        if not rows:
            return out
        high = on.heights([r[1:3] for r in rows])
        spots = [(r[1], r[2], (z if r[3] is None else r[3]) + 0.03)
                 for r, z in zip(rows, high)]
        crosses(out, spots, 0.25, shapes.paint(
            "Survey point", (0.80, 0.16, 0.14)))
        out.labels = [(r[0], s) for r, s in zip(rows, spots)]
        out.facts = [(tr("Points"), str(len(rows)), "info"),
                     (tr("Stations"), str(got["setups"]), "info")]
        out.tables = [table_of(on.terrain, rows, tr("Survey Points"))]
        adj = got["adjusted"]
        if adj:
            test = adj["chi2"] or {}
            out.facts.append((tr("Readings to spare"), str(adj["dof"]),
                              "info"))
            if adj["dof"] > 0:
                out.facts += [
                    (tr("Error against the expected"),
                     number(adj["sigma0"]), "info"),
                    (tr("The readings agree"), tr("Yes")
                     if test.get("pass") else tr("No"), "info")]
            bad = [o for o in adj["obs"] if o["flag"]]
            out.notes += [tr("The reading from {a} to {b} does not agree "
                             "with the others", a=o["from"], b=o["to"])
                          for o in bad[:5]]
            out.tables.append(Table(tr("Readings put right"), [
                tr("From"), tr("To"), tr("Reading"), tr("Put right by"),
                tr("Strength of the doubt")], [[
                    str(o["from"]), str(o["to"]),
                    number(o["value"], 3) if o["type"] == "dist"
                    else degrees(math.degrees(o["value"])),
                    localized(f"{o['v'] * 1000:.1f} mm")
                    if o["type"] == "dist" else localized(
                        f"{math.degrees(o['v']) * 3600:.1f}″"),
                    number(abs(o["w"] or 0), 1)] for o in adj["obs"]]))
        return out


@study
class AsBuilt(Study):
    key, name, icon = "asbuilt", "Check What Was Built", "lps-check"
    about = ("Points measured on site against the design: which are where "
             "they should be, and by how much the others miss.")
    pick = "none"
    fields = (
        Field("against", "Against", "surface", "choice", (
            ("surface", "The ground as designed"),
            ("road", "The middle of the road"),
            ("drains", "The storm drains"))),
        Field("high", "May miss in height by", 0.02, least=0.0),
        Field("side", "May miss to the side by", 0.05, least=0.0,
              when=lambda d: d["against"] != "surface"),
        Field("reach", "Points looked at as far as", 5.0,
              when=lambda d: d["against"] != "surface"),
        Field("list", "Points measured", "", "lines"))
    text, typed, reshaped = Points.text, Points.typed, Points.reshaped

    def start(self, on, d):
        """With the points there are, until it is given others."""
        from core.site_studies import data, studies_of
        if d.get("rows"):
            return d
        there = [g for g in studies_of(on.terrain)
                 if g.ext["study"]["kind"] == "points"]
        rows = rows_of(on, data(there[-1])) if there else []
        return {**d, "rows": rows, "pts": [r[1:3] for r in rows]}

    def make(self, on, d):
        rows = d.get("rows")
        if not rows:
            return Made(notes=[tr("Import the points measured, or mark them "
                                  "with Survey Points, first")])
        asked = {"key": on.key, "tolV": d["high"], "tolH": d["side"],
                 "reach": d["reach"], "points": [r[:4] for r in rows]}
        if d["against"] == "road":
            from core import roads
            there = roads.roads_of(on.terrain)
            if not there:
                return Made(notes=[tr("There is no road yet")])
            near = min(there, key=lambda r: sum(self.far(r, p)
                                                for p in rows))
            asked["road"] = roads.asked(near.uid, roads.data(near))
        elif d["against"] == "drains":
            net = self.pipes(on)
            if net is None:
                return Made(notes=[tr("There are no storm drains yet")])
            asked["net"] = net
        got = civil.call("asbuilt", **asked)
        at = {r[0]: r for r in rows}
        out = Made()
        for tone, name, status in ((GOOD, "Built right", "pass"),
                                   (WRONG, "Built wrong", "fail"),
                                   (UNTOLD, "Not told", "none")):
            spots = [(at[r["n"]][1], at[r["n"]][2], (at[r["n"]][3] or 0)
                      + 0.05) for r in got["rows"] if r["status"] == status]
            if spots:
                crosses(out, spots, 0.3, shapes.paint(name, tone))
        out.labels = [(r["n"] if r.get("dz") is None else localized(
            f"{r['n']}  {r['dz'] * 1000:+.0f} mm"), (
                at[r["n"]][1], at[r["n"]][2], at[r["n"]][3] or 0.0))
            for r in got["rows"]]
        count = [sum(r["status"] == s for r in got["rows"])
                 for s in ("pass", "fail", "none")]
        out.facts = [(tr("Built right"), str(count[0]), "info"),
                     (tr("Built wrong"), str(count[1]), "info"),
                     (tr("Not told"), str(count[2]), "info")]
        words = {"pass": tr("Approved"), "fail": tr("Not approved"),
                 "none": tr("Not told")}
        out.tables = [Table(tr("Check What Was Built"), [
            tr("Point"), tr("Level"), tr("Level as designed"),
            tr("Misses in height (mm)"), tr("Misses to the side (mm)"),
            tr("Result")], [[
                r["n"], number(at[r["n"]][3], 3),
                number(r.get("design"), 3), *(
                    "" if r.get(k) is None else localized(
                        f"{r[k] * 1000:+.0f}") for k in ("dz", "off")),
                words[r["status"]]] for r in got["rows"]])]
        return out

    @staticmethod
    def far(road, row) -> float:
        from core import roads
        got = civil.call("stationOf", road=roads.asked(
            "r", roads.data(road)), at=[row[1:3]])
        return abs(got[0]["off"]) if got and got[0] else 1e9

    @staticmethod
    def pipes(on):
        """The first storm drains of the terrain as the check takes them."""
        from core.site_studies import data, kind_of, studies_of
        for group in studies_of(on.terrain):
            if group.ext["study"]["kind"] != "drains":
                continue
            kind, d = kind_of(group), data(group)
            got = kind.worked(on, d)
            if got["ok"]:
                return {"structures": [{"id": f"s{k}", "name": "", "x": p[0],
                                        "y": p[1]}
                                       for k, p in enumerate(d["pts"])],
                        "pipes": [{**p, "name": n} for p, n in zip(
                            got["pipes"], kind.called(d)[1])]}
        return None

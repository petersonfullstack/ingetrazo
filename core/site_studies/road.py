# SPDX-License-Identifier: GPL-3.0-or-later
"""Studies along a road or a line: what a vehicle sweeps, a line beside a
road, its stakes, where its earth goes, a free section and the cheapest way
between two places."""
from __future__ import annotations

import math

import shapely

from core import civil
from core.bim_sheet import cubic, square
from core.i18n import tr
from core.site_studies import (Field, Ground, Made, Plot, Study, Table, study)
from core.site_studies import shapes
from core.units import localized

GROUND, DESIGN, CUT, FILL = "#60686f", "#c41e3a", "#d0543e", "#3476c4"


def number(value, places: int = 2) -> str:
    return "" if value is None else localized(f"{value:.{places}f}")


def the_road(on: Ground, d: dict):
    """``(road, asked)`` of the study, or None with its road gone."""
    return on.road(d.get("road"))


def no_road() -> Made:
    return Made(notes=[tr("The road it followed is gone")])


def fitted(pts) -> list:
    """The bends of a road through a drawn line."""
    got = civil.call("fromLine", pts=[list(p[:2]) for p in pts])
    return [(p["x"], p["y"], p["r"]) for p in got["pis"]] if got["ok"] else []


def road_from(terrain, pts, **values):
    from core import roads
    from tools.road import _bent
    pis = _bent([[x, y, 15.0] for x, y in shapely.get_coordinates(
        shapely.simplify(shapely.LineString([p[:2] for p in pts]), 1.0))
        .tolist()])
    return roads.AddRoadCommand(terrain, pis, **values)


@study
class SweptPath(Study):
    key, name = "swept", "Path of a Vehicle"
    icon = "sweep"
    about = ("What a car, a bus or a truck sweeps along a road or a line: "
             "whether it fits.")
    pick = "line"
    fields = (
        Field("vehicle", "Vehicle", "su", "choice", (
            ("car", "Car"), ("su", "Truck"), ("bus", "Bus"),
            ("semi", "Articulated truck"),
            ("cartrailer", "Car with a trailer"))),
        Field("mode", "Way it goes", "forward", "choice", (
            ("forward", "Forward"), ("reverse", "In reverse"))),
        Field("margin", "Room at the sides", 0.3))

    def make(self, on, d):
        vehicle = next(v for v in civil.call("vehicles")
                       if v["key"] == d["vehicle"])
        road = the_road(on, d)
        if d.get("road") and road is None:
            return no_road()
        got = civil.call("swept", vehicle=vehicle, mode=d["mode"],
                         road=road and road[1], line=d.get("pts") or [])
        if not got["ok"]:
            return Made(notes=[tr("The line is too short for the vehicle")])
        rings = [shapely.Polygon(ring) for ring in got["loops"]
                 if len(ring) > 3]
        whole = shapely.make_valid(rings[0])
        for ring in rings[1:]:
            whole = whole.symmetric_difference(shapely.make_valid(ring))
        out = Made(solids=[(shapes.draped(on, whole, 0.05), shapes.paint(
            "Swept path", (0.95, 0.62, 0.15), opacity=0.45))])
        if d["margin"] > 0:
            out.solids.append((shapes.draped(on, shapely.difference(
                whole.buffer(d["margin"]), whole), 0.05), shapes.paint(
                    "Room at the sides", (0.95, 0.85, 0.35), opacity=0.35)))
        out.lines += [shapes.on_ground(on, shapely.get_coordinates(
            shapely.simplify(shapely.LineString(w), 0.02)), 0.07)
            for w in got["wheels"] if len(w) > 1]
        for bodies in got["bodies"][::max(1, len(got["bodies"]) // 6)]:
            out.lines += [shapes.on_ground(on, b, 0.08, 5.0, True)
                          for b in bodies]
        out.facts = [
            (tr("Length"), got["length"], "length"),
            (tr("Area swept"), square(got["area"]), "info"),
            (tr("Widest"), max(whole.area / max(got["length"], .1),
                               vehicle["width"]), "length"),
            (tr("Steering used"), localized(
                f"{got['maxSteer']:.0f}° / {vehicle['maxSteer']:.0f}°"),
             "info")]
        for problem in got["problems"][:4]:
            say = {"steer": tr("It would have to steer {v}°: the most is "
                               "{m}°"),
                   "articulation": tr("The trailer would fold {v}°: the most "
                                      "is {m}°")}.get(problem["kind"])
            if say:
                out.notes.append(say.format(
                    v=round(problem["value"]), m=round(problem["limit"])))
        return out


@study
class BesideRoad(Study):
    key, name, icon = "beside", "Line beside a Road", "offset"
    about = ("A line at a distance from the middle of a road, that may open "
             "or close along it.")
    pick = "road"
    fields = (
        Field("side", "Side", "right", "choice", (("left", "Left"),
                                                  ("right", "Right"))),
        Field("far", "Distance at the start", 10.0),
        Field("far_end", "Distance at the end", 10.0),
        Field("ease", "How it opens", "taper", "choice", (
            ("taper", "Along the road"), ("curve", "In an S"),
            ("straight", "In a straight line"))),
        Field("from_", "From the station", 0.0),
        Field("to", "To the station (0: its end)", 0.0),
        Field("fall", "Fall from the road", 0.0, "percent", least=None),
        Field("lies", "On the ground", True, "check"))

    def make(self, on, d):
        road = the_road(on, d)
        if road is None:
            return no_road()
        sign = -1 if d["side"] == "left" else 1
        first = road[1]["start"]
        last = first + civil.call("alignment", road=road[1])["length"]
        a, b = max(first, d["from_"]), min(last, d["to"] or last)
        if b - a < 0.5:
            return Made(notes=[tr("There is no road between those stations")])
        got = civil.call(
            "offset", road=road[1], **{"from": a}, to=b,
            hz=[{"sta": a, "off": sign * d["far"]},
                {"sta": b, "off": sign * d["far_end"], "tr": d["ease"]}],
            vt=[{"sta": a, "slope": -sign * d["fall"]}])
        if not got["ok"]:
            return Made(notes=got["problems"])
        pts = got["pts"]
        line = (shapes.on_ground(on, pts) if d["lies"] else
                [(x, y, (z or 0.0) + 0.05) for x, y, z, _s, _o in pts])
        return Made(lines=[line], facts=[
            (tr("Length"), got["length"], "length")], tables=[Table(
                tr("Line beside a Road"),
                [tr("Station"), tr("Distance"), "X", "Y", tr("Level")],
                [[number(s), number(o), number(x, 3), number(y, 3),
                  number(z, 3)] for x, y, z, s, o in pts[::5]])])

    def _road(self, scene, terrain, group):
        from core.site_studies import made
        return road_from(terrain, made(terrain, group).lines[0])

    buttons = (("Make a road of it", "_road"),)


@study
class Stakes(Study):
    key, name, icon = "stakes", "Staking", "spot-coordinates"
    about = ("The points to mark on the ground for a road: station, "
             "coordinates, level and how much to cut or fill.")
    pick = "road"
    fields = (
        Field("step", "One every", 20.0, least=0.5),
        Field("offsets", "Distances from the middle", "-3.5 0 3.5", "text"),
        Field("prefix", "Before the number", "E", "text"))

    def make(self, on, d):
        road = the_road(on, d)
        if road is None:
            return no_road()
        try:
            offsets = sorted({float(t.replace(",", ".")) for t in
                              str(d["offsets"]).replace(";", " ").split()})
        except ValueError:
            offsets = []
        got = civil.call("stakes", key=on.bare, built=on.key, road=road[1],
                         step=d["step"], offsets=offsets or [0],
                         prefix=d["prefix"])
        rows, out = got["rows"], Made()
        from core.roads import station_text
        for r in rows:
            z = r["design"] if r["design"] is not None else r["ground"]
            if z is None:
                continue
            out.lines.append([(r["x"], r["y"], z), (r["x"], r["y"],
                                                    z + 0.8)])
            out.labels.append((r["id"], (r["x"], r["y"], z + 0.8)))
        out.facts = [(tr("Stakes"), str(len(rows)), "info")]
        out.tables = [Table(tr("Staking"), [
            tr("Point"), tr("Station"), tr("Distance"), "X", "Y",
            tr("Level"), tr("Ground"), tr("Cut (+) or fill (−)")], [[
                r["id"], station_text(r["sta"]), number(r["off"]),
                number(r["x"], 3), number(r["y"], 3), number(r["design"], 3),
                number(r["ground"], 3), number(r["cf"], 3)] for r in rows])]
        return out


@study
class MassHaul(Study):
    key, name, icon = "haul", "Mass Diagram", "schedule"
    about = ("Where the earth cut along a road goes: how much, how far, what "
             "is left over.")
    pick = "road"
    fields = (Field("loss", "Loss when packed", 0.0, "percent", most=0.9),
              Field("step", "One section every", 20.0, least=1.0))

    def make(self, on, d):
        from core import roads
        road = the_road(on, d)
        if road is None:
            return no_road()
        half = roads.half_width(roads.data(road[0])) + 8
        got = civil.call("sections", key=on.bare, built=on.key, road=road[1],
                         step=d["step"], left=half, right=half,
                         factor=1 - d["loss"])
        haul = got.get("haul")
        if not haul:
            return Made(notes=[tr("There is no earth to move")])
        total, end = haul["totals"], haul["totals"]["end"]
        spans = haul["spans"]
        out = Made(facts=[
            (tr("Earth cut"), cubic(total["cut"]), "info"),
            (tr("Earth fill"), cubic(total["fill"]), "info"),
            (tr("Left over") if end > 0 else tr("Missing"), cubic(abs(end)),
             "info"),
            (tr("Mean haul"), sum(s["volume"] * s["haul"] for s in spans)
             / max(sum(s["volume"] for s in spans), 1e-9), "length")])
        out.plots = [Plot(tr("Mass Diagram"), tr("Station (m)"),
                          tr("Earth added up (m³)"),
                          [(tr("Earth added up (m³)"), haul["points"],
                            DESIGN, "area"),
                           (tr("Balance"), [[s, 0] for s in
                                            haul["balance"]], FILL,
                            "dots")])]
        out.tables = [Table(tr("Where the earth goes"), [
            tr("From"), tr("To"), tr("Volume (m³)"), tr("Way"),
            tr("Mean haul (m)")], [[
                roads.station_text(s["from"]), roads.station_text(s["to"]),
                number(s["volume"], 1), tr("Ahead") if s["dir"] == "ahead"
                else tr("Back"), number(s["haul"], 1)] for s in spans])]
        if not spans:
            out.notes.append(tr("Nothing balances along it: the earth all "
                                "leaves or all comes"))
        # (something of it in the model, to select it by)
        ends = civil.call("pointAt", road=road[1], stas=haul["balance"])
        out.labels = [(tr("Balance"), (x, y, z)) for (x, y, _w), z in zip(
            ends or (), on.heights(ends or ()))]
        return out


@study
class FreeSection(Study):
    key, name, icon = "section", "Section of the Ground", "section"
    about = ("The ground cut along a line between two places, as it was and "
             "as built.")
    pick = "two"

    def make(self, on, d):
        a, b = d["pts"][:2]
        got = civil.call("cross", key=on.bare, built=on.key, a=a, b=b)
        ground = [q for run in got["ground"] for q in run]
        built = [q for run in got["design"] for q in run]
        if not ground:
            return Made(notes=[tr("There is no ground there")])
        out = Made(lines=[shapes.on_ground(on, [a, b])])
        out.facts = [(tr("Length"), got["length"], "length"),
                     (tr("Cut"), square(got["cut"]), "info"),
                     (tr("Fill"), square(got["fill"]), "info"),
                     (tr("Lowest"), min(z for _o, z in built or ground),
                      "length"),
                     (tr("Highest"), max(z for _o, z in built or ground),
                      "length")]
        out.plots = [Plot(tr("Section of the Ground"), tr("Distance (m)"),
                          tr("Level (m)"), [
            (tr("Ground as it was"), ground, GROUND, "dash"),
            (tr("As built"), built, DESIGN, "line")])]
        return out


@study
class BestRoute(Study):
    key, name, icon = "route", "Best Route", "draw-spline"
    about = ("The cheapest way for a road between two places, no steeper "
             "and no tighter than asked.")
    pick = "two"
    fields = (
        Field("grade", "Steepest", 0.08, "percent", least=0.005, most=0.5),
        Field("radius", "Tightest bend", 15.0),
        Field("width", "Width of the road", 7.0),
        Field("earth", "What earth weighs in the choice", 0.05, "number"))

    def make(self, on, d):
        a, b = d["pts"][:2]
        far = math.dist(a, b)
        opts = {"maxGrade": d["grade"], "minRadius": d["radius"],
                "width": d["width"], "sideSlope": 1.5,
                "earthCost": d["earth"], "maxStates": 6e5,
                "cell": max(far / 60, 1.0)}
        got = civil.call("route", key=on.key, **{"from": a}, to=b, opts=opts)
        if not got["found"]:
            return Made(lines=[shapes.on_ground(on, [a, b])], notes=[tr(
                "There is no way with that slope: allow a steeper one")])
        path = [a, *(p[:2] for p in got["path"][1:-1]), b]
        out = Made(lines=[shapes.on_ground(on, path, 0.1)])
        out.facts = [(tr("Length"), got["length"], "length"),
                     (tr("Steepest"), got["maxGrade"], "percent"),
                     (tr("Earth moved, roughly"), cubic(got["earthwork"]),
                      "info")]
        out.plots = [Plot(tr("Ground along the route"), tr("Distance (m)"),
                          tr("Level (m)"), [(tr("Ground"), got["profile"],
                                             GROUND, "line")])]
        return out

    def _road(self, scene, terrain, group):
        from core.site_studies import data, made
        return road_from(terrain, made(terrain, group).lines[0],
                         width=data(group)["width"])

    buttons = (("Make a road of it", "_road"),)


@study
class Superelevation(Study):
    key, name, icon = "tilt", "Tilt of the Bends", "edit-profile"
    about = ("How the paving of a road turns through each bend, station by "
             "station.")
    pick = "road"

    def make(self, on, d):
        from core.roads import station_text
        road = the_road(on, d)
        if road is None:
            return no_road()
        got = civil.call("superelevation", road=road[1])
        out = Made(notes=list(got["problems"]))
        out.plots = [Plot(tr("Tilt of the Bends"), tr("Station (m)"),
                          tr("Fall to the side (%)"), [
            (tr("Left"), [[s, left * 100] for s, left, _r in got["rows"]],
             FILL, "line"),
            (tr("Right"), [[s, right * 100] for s, _l, right in got["rows"]],
             DESIGN, "line")])]
        names = (("nc0", tr("Starts to turn")), ("lc0", tr("Level")),
                 ("rc0", tr("One plane")), ("fs0", tr("Full tilt")),
                 ("fs1", tr("Full tilt")), ("rc1", tr("One plane")),
                 ("lc1", tr("Level")), ("nc1", tr("Back to the crown")))
        out.tables = [Table(tr("Tilt of the Bends"), [
            tr("Bend"), tr("Radius"), tr("Tilt (%)"), tr("What happens"),
            tr("Station")], [[
                str(c["i"]), number(c["R"], 1), number(c["e"] * 100, 1),
                name, station_text(c["stations"][k])]
                for c in got["curves"] for k, name in names])]
        if not got["curves"]:
            out.notes.append(tr("No bend of it is tight enough to be "
                                "tilted"))
        elif not road[1]["corridor"]["super"]["on"]:
            out.notes.append(tr("Turn on “Tilt the bends” in the road to lay "
                                "it so"))
        return out

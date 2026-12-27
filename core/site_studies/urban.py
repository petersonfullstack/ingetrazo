# SPDX-License-Identifier: GPL-3.0-or-later
"""A site laid out: parking lots, fences, walls, paths, steps, planting and
its watering, erosion control, what a lot allows, the buildings on it and the
sun they leave."""
from __future__ import annotations

import json
import math
from functools import lru_cache

import numpy as np
import shapely
from shapely import affinity

from core import civil
from core.bim_sheet import cubic, square
from core.i18n import tr
from core.site_studies import (KINDS, Field, Ground, Made, Plot, Study, Table,
                               north_of, shapes, study)
from core.site_studies.road import DESIGN, FILL, GROUND, no_road, number
from core.units import localized


def line_of(on: Ground, d: dict) -> list:
    """The line drawn for a study, or the middle of the road it follows."""
    if d.get("pts"):
        return [list(p[:2]) for p in d["pts"]]
    road = on.road(d.get("road"))
    if road is None:
        return []
    return [p[:2] for p in civil.call("alignment", road=road[1],
                                      seg=2)["line"]]


def solids(items) -> np.ndarray:
    """The outlines a calculation gives, raised between their levels."""
    rows = [shapes.prism(shapely.make_valid(shapely.Polygon(s["pts"])),
                         s["z0"], s["z1"]) for s in items
            if len(s["pts"]) > 2 and s["z1"] - s["z0"] > 1e-6]
    return np.concatenate(rows) if rows else np.empty((0, 3, 3))


def bands_on(on: Ground, lines, wide: float, above: float) -> np.ndarray:
    """Painted lines on the ground."""
    rows = [shapes.band(shapes.on_ground(on, line, above, 2.0), wide)
            for line in lines if len(line) > 1]
    return np.concatenate(rows) if rows else np.empty((0, 3, 3))


# ---- Parking -------------------------------------------------------------------

@study
class Parking(Study):
    key, name, icon = "parking", "Parking Lot", "property-line"
    about = ("The stalls and the aisles that fit an outline, counted, with "
             "those for disabled people and the islands.")
    pick = "area"
    fields = (
        Field("angle", "Angle of the stalls", "90", "choice", (
            ("90", "Square to the aisle (90°)"), ("60", "60°"),
            ("45", "45°"), ("30", "30°"), ("0", "Along the aisle"))),
        Field("way", "Cars in the aisles", "two", "choice", (
            ("two", "Both ways"), ("one", "One way"))),
        Field("wide", "Width of a stall", 2.5, least=1.5),
        Field("long", "Length of a stall", 5.0, least=2.0),
        Field("aisle", "Width of the aisles", 6.0, least=2.0),
        Field("back", "From the outline", 0.5),
        Field("run", "Stalls between islands (0: none)", 0, "number"),
        Field("special", "Share of accessible stalls", 0.02, "percent",
              most=1.0),
        Field("turn", "Way of the rows (empty: the best)", "", "text"),
        Field("grade", "Grade it to its drains", False, "check"),
        Field("drains", "One drain every", 25.0, least=5.0,
              when=lambda d: d["grade"]),
        Field("fall", "Fall to the drains", 0.015, "percent", least=0.002,
              most=0.08, when=lambda d: d["grade"]))

    def digs_now(self, d) -> bool:
        return d["grade"]

    def laid(self, key, d, streets=()) -> dict:
        try:
            turn = float(str(d["turn"]).replace(",", "."))
        except ValueError:
            turn = None
        opts = {"angle": int(d["angle"]), "traffic": d["way"],
                "stallW": d["wide"], "stallL": d["long"],
                "aisleW": d["aisle"], "setback": d["back"],
                "maxRun": int(d["run"]), "endIslands": d["run"] > 0,
                "orientation": turn}

        def asked(special):
            return civil.call(
                "parking", key=key, pts=[p[:2] for p in d["pts"]],
                opts={**opts, "accessible": special}, streets=streets,
                drains=d["drains"] if d["grade"] else 0,
                fall=d["fall"] * 100)
        first = asked(0)
        wanted = math.ceil(first["counts"]["total"] * d["special"])
        return asked(wanted) if wanted else first

    def dig(self, key, d):
        if not d["grade"]:
            return None
        got = self.laid(key, d)
        if not got["dish"]:
            return None
        edge = shapely.make_valid(shapely.Polygon(
            [p[:2] for p in d["pts"]]))
        inside = edge.buffer(-0.5)
        spots = [p for p in got["dish"]["spots"]
                 if inside.contains(shapely.Point(p[:2]))]
        return [(edge, spots, [], shapes.asphalt())]

    def make(self, on, d):
        from core import roads
        streets = [[p[:2] for p in civil.call("alignment", road=roads.asked(
            r.uid, roads.data(r)))["line"]] for r in roads.roads_of(
                on.terrain)]
        got = self.laid(on.key, d, streets)
        lot = shapely.make_valid(shapely.Polygon([p[:2] for p in d["pts"]]))
        out = Made()
        if not d["grade"]:
            out.flat.append((shapes.draped(on, lot, 0.02),
                             shapes.asphalt()))
        sides, blue = [], []
        for s in got["stalls"]:
            p = s["poly"]
            sides += [[p[k], p[(k + 1) % 4]] for k in range(4)]
            if s["kind"] != "standard":
                blue.append(shapely.Polygon(p).buffer(-0.12))
        # (a line two stalls share is painted once)
        once = {tuple(sorted((tuple(np.round(a, 2)), tuple(np.round(b, 2))))):
                (a, b) for a, b in sides}
        out.flat.append((bands_on(on, once.values(), 0.1, 0.05),
                         shapes.white()))
        if blue:
            out.flat.append((shapes.draped(on, shapely.union_all(blue), 0.04),
                             shapes.paint("Accessible stall",
                                          (0.10, 0.35, 0.75))))
        if got["access"]:
            out.flat.append((np.concatenate([shapes.draped(
                on, shapely.Polygon(p).buffer(-0.1), 0.045)
                for p in got["access"]]), shapes.paint(
                    "Room beside the stall", (0.95, 0.75, 0.15))))
        for ring in got["islands"]:
            shape = shapely.Polygon(ring)
            z = max(on.heights(ring))
            out.solids.append((shapes.prism(shape, min(on.heights(ring)),
                                            z + 0.15), shapes.grass()))
        for x, y in got["drains"]:
            z, = on.heights([(x, y)])
            out.solids.append((shapes.box(x, y, z, z + 0.03, 0.6, 0.6),
                               shapes.steel()))
        c, a = got["counts"], got["area"]
        middle = lot.representative_point()
        out.labels = [(tr("{n} stalls", n=c["total"]), (
            middle.x, middle.y, *on.heights([(middle.x, middle.y)])))]
        out.facts = [
            (tr("Stalls"), str(c["total"]), "info"),
            (tr("Accessible stalls"), str(c["accessible"]), "info"),
            (tr("Area"), square(lot.area), "info"),
            (tr("Area of each stall, with its aisle"),
             "" if not c["total"] else square(lot.area / c["total"]),
             "info")]
        if got["unreached"]:
            out.notes.append(tr("{n} stalls have no way out to a road",
                                n=got["unreached"]))
        if not c["total"]:
            out.notes.append(tr("No stall fits there"))
        out.tables = [Table(tr("Parking Lot"), [tr("What it is"),
                                                tr("How many"),
                                                tr("Area (m²)")], [
            [tr("Common stalls"), str(c["standard"]), number(
                a["stalls"], 1)],
            [tr("Accessible stalls"), str(c["accessible"]), ""],
            [tr("Aisles"), str(len(got["aisles"])), number(a["aisles"], 1)],
            [tr("Islands"), str(c["islands"]), number(a["islands"], 1)]])]
        return out


# ---- Fences, walls, paths, steps ----------------------------------------------------

@study
class Fence(Study):
    key, name, icon = "fence", "Fence", "railing"
    about = ("A fence along a line: its posts, panels or pickets and gates, "
             "on the ground as it goes.")
    pick = "line"
    fields = (
        Field("style", "Made of", "panel", "choice", (
            ("panel", "Panels"), ("rails", "Rails"),
            ("pickets", "Pickets"))),
        Field("height", "Height", 1.8, least=0.2, most=10),
        Field("spacing", "Posts at most every", 2.4, least=0.5),
        Field("post", "Side of the posts", 0.1, least=0.02),
        Field("ground", "On a slope", "raked", "choice", (
            ("raked", "It goes with the ground"),
            ("stepped", "It goes in steps"))),
        Field("closed", "Closed on itself", False, "check"),
        Field("gates", "Gates (where=width)", "", "text"),
        Field("rails", "Rails", 3, "number", least=1, most=12,
              when=lambda d: d["style"] == "rails"))

    def make(self, on, d):
        from core.site_studies.water import by_hand
        line = line_of(on, d)
        if len(line) < 2:
            return no_road()
        gates = [{"s": float(where), "width": wide, "name": ""}
                 for where, wide in by_hand(d["gates"]).items()
                 if where.replace(".", "").isdigit()]
        got = civil.call("fence", key=on.key, rec={
            "pts": line, "closed": d["closed"], "style": d["style"],
            "terrain": d["ground"], "height": d["height"],
            "postSize": d["post"], "postSpacing": d["spacing"],
            "rails": int(d["rails"]), "gates": gates})
        if not got["ok"]:
            return Made(notes=[tr("The line is too short for the fence")])
        out, rows = Made(), {}

        def add(what, tris):
            rows.setdefault(what, []).append(tris)

        def slab(a, b, low, high, thick):
            """A flat piece from ``a`` to ``b``, between two heights over
            each."""
            ax, ay, az, bx, by, bz = *a, *b
            long = math.hypot(bx - ax, by - ay) or 1.0
            nx, ny = -(by - ay) / long * thick / 2, (bx - ax) / long \
                * thick / 2
            ring = np.array([(ax, ay, az), (bx, by, bz)])
            left, right = ring + (nx, ny, 0), ring - (nx, ny, 0)
            corners = [left[0] + (0, 0, low), left[1] + (0, 0, low),
                       left[1] + (0, 0, high), left[0] + (0, 0, high),
                       right[0] + (0, 0, low), right[1] + (0, 0, low),
                       right[1] + (0, 0, high), right[0] + (0, 0, high)]
            faces = ((0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5),
                     (0, 5, 4), (3, 7, 6), (3, 6, 2), (0, 4, 7), (0, 7, 3),
                     (1, 2, 6), (1, 6, 5))
            return np.array([[corners[k] for k in f] for f in faces])
        for p in got["parts"]:
            if p["part"] == "post":
                add("post", shapes.box(p["x"], p["y"], p["ground"], p["top"],
                                       p["size"], p["size"]))
            elif p["part"] == "picket":
                add("panel", shapes.box(
                    p["x"], p["y"], p["z"], p["z"] + p["height"], p["w"],
                    got["panelThk"], math.atan2(p["dy"], p["dx"])))
            elif p.get("virtual"):
                continue
            else:
                a, b = (tuple(p[k][c] for c in "xyz") for k in "ab")
                add("gate" if p["part"] == "gate" else "panel", slab(
                    a, b, *((-p["size"] / 2, p["size"] / 2, p["size"])
                            if p["part"] == "rail" else (
                                0.0, p["height"], got["panelThk"]))))
        tones = {"post": shapes.steel(),
                 "panel": shapes.paint("Fence", (0.62, 0.50, 0.36)),
                 "gate": shapes.paint("Fence gate", (0.35, 0.38, 0.42))}
        out.solids = [(np.concatenate(t), tones[k]) for k, t in rows.items()]
        s = got["stats"]
        out.facts = [(tr("Length"), s["length"], "length"),
                     (tr("Posts"), str(sum(s["postsByKind"].values())),
                      "info")]
        names = {"post": tr("Post"), "panel": tr("Panel"), "rail": tr("Rail"),
                 "picket": tr("Picket"), "gate": tr("Fence gate")}
        sort = {"end": tr("at the ends"), "corner": tr("at the corners"),
                "gate": tr("at the gates")}
        out.tables = [Table(tr("Pieces of the fence"), [
            tr("Piece"), tr("How many"), tr("Length (m)"), tr("Size (m)")], [
                [" ".join(filter(None, (names.get(r["item"], r["item"]),
                                        sort.get(r.get("kind"))))),
                 str(r["qty"]), number(r.get("length")),
                 number(r.get("size") or None)] for r in got["schedule"]])]
        if got["problems"]:
            out.notes.append(tr("In {n} places the ground leaves too much "
                                "room under it, or is over its foot",
                                n=len(got["problems"])))
        return out


def standing(line, stations, thick: float, wide: float) -> np.ndarray:
    """A wall along ``line`` from its footing, wider, to its top: one skin,
    its stations ``[along, ground, top, footing]``."""
    whole = shapely.LineString(line)
    corners = [whole.project(shapely.Point(p)) for p in line]
    along = np.array([q[0] for q in stations])
    # Where it goes straight, only where something changes.
    keep = [k for k in range(len(stations)) if k in (0, len(stations) - 1)
            or k % 10 == 0 or min(abs(along[k] - c) for c in corners) < 1e-6
            or abs(stations[k][3] - stations[k - 1][3]) > 1e-6
            or abs(stations[k][3] - stations[k + 1][3]) > 1e-6]
    rows = [stations[k] for k in keep]
    spots = np.array([whole.interpolate(q[0]).coords[0] for q in rows])
    way = np.gradient(spots, axis=0) if len(spots) > 2 else np.repeat(
        spots[1:] - spots[:1], 2, 0)
    way /= np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
    side = np.column_stack([-way[:, 1], way[:, 0]])

    def edge(off, level):
        return np.column_stack([spots + side * off, level])
    ground, top, foot = (np.array([q[k] for q in rows]) for k in (1, 2, 3))
    shelf = np.minimum(foot + 0.25, ground)
    ring = [edge(thick / 2, top), edge(-thick / 2, top),
            edge(-thick / 2, shelf), edge(-wide / 2, shelf),
            edge(-wide / 2, foot), edge(wide / 2, foot),
            edge(wide / 2, shelf), edge(thick / 2, shelf)]
    parts = [shapes.between(a, b) for a, b in zip(ring, ring[1:] + ring[:1])]
    for k, back in ((0, False), (-1, True)):
        p = [r[k] for r in ring]
        end = np.array([[p[0], p[7], p[2]], [p[0], p[2], p[1]],
                        [p[6], p[5], p[4]], [p[6], p[4], p[3]]])
        parts.append(end[:, ::-1] if back else end)
    return np.concatenate(parts)


@study
class GardenWall(Study):
    key, name, icon = "gardenwall", "Wall on the Ground", "wall"
    about = ("A wall that stands alone or holds the earth back, with its "
             "footing in steps down the ground.")
    pick = "line"
    fields = (
        Field("wall", "It", "freestanding", "choice", (
            ("freestanding", "Stands alone"),
            ("retaining", "Holds the earth back"))),
        Field("height", "Height over the ground", 1.8, least=0.1),
        Field("thick", "Thickness", 0.2, least=0.05),
        Field("wide", "Width of the footing", 0.5, least=0.05),
        Field("deep", "Depth of the footing", 0.5, least=0.05),
        Field("step", "Steps of the footing", 0.2, least=0.05))

    def make(self, on, d):
        line = line_of(on, d)
        got = len(line) > 1 and civil.call("hard", key=on.key, item={
            "kind": "wall", "pts": line, "wall": d["wall"],
            "thickness": d["thick"], "height": d["height"], "footing": {
                "width": d["wide"], "depth": d["deep"], "step": d["step"]}})
        if not got or not got["ok"]:
            return Made(notes=[tr("The line is too short for the wall")])
        s = got["stations"]
        out = Made(solids=[(standing(line, s, d["thick"], d["wide"]),
                            shapes.concrete())])
        out.facts = [(tr("Length"), got["length"], "length"),
                     (tr("Highest"), got["maxHeight"], "length"),
                     (tr("Face"), square(got["faceArea"]), "info"),
                     (tr("Volume"), cubic(got["volume"]), "info")]
        out.plots = [Plot(tr("Wall on the Ground"), tr("Distance (m)"),
                          tr("Level (m)"), [
            (tr("Ground"), [[q[0], q[1]] for q in s], GROUND, "dash"),
            (tr("Top of the wall"), [[q[0], q[2]] for q in s], DESIGN, "line"),
            (tr("Footing"), [[q[0], q[3]] for q in s], FILL, "line")])]
        if got["engineer"] and d["wall"] == "retaining":
            out.notes.append(tr("So high, it needs the design of an "
                                "engineer"))
        return out


@study
class Path(Study):
    key, name, icon = "path", "Path", "draw-spline"
    about = ("A walk that goes with the ground, with its fall and where it "
             "is too steep.")
    pick = "line"
    fields = (
        Field("wide", "Width", 1.5, least=0.2),
        Field("fall", "Fall to the side", 0.02, "percent", most=0.2),
        Field("most", "Steepest it may be", 0.0833, "percent", least=0.005,
              most=1.0),
        Field("made", "Made of", "concrete", "choice", (
            ("concrete", "Concrete"), ("gravel", "Gravel"),
            ("asphalt", "Asphalt"))))

    def make(self, on, d):
        line = line_of(on, d)
        got = len(line) > 1 and civil.call("hard", key=on.key, item={
            "kind": "path", "pts": line, "width": d["wide"],
            "crossfall": d["fall"] * 100, "maxGrade": d["most"] * 100})
        if not got or not got["ok"] or len(got["left"]) < 2:
            return Made(notes=[tr("The line is too short for a path")])
        lift = (0, 0, 0.03)
        out = Made(solids=[(shapes.between(
            np.array(got["left"]) + lift, np.array(got["right"]) + lift),
            getattr(shapes, d["made"])())])
        out.facts = [(tr("Length"), got["length"], "length"),
                     (tr("Area"), square(got["length"] * d["wide"]), "info"),
                     (tr("Steepest"), got["steepest"] / 100, "percent")]
        if got["steep"]:
            out.notes.append(tr("In {n} places it is steeper than asked",
                                n=got["steep"]))
        return out


@study
class Steps(Study):
    key, name, icon = "steps", "Steps on the Ground", "stair"
    about = ("Steps from a low place to a high one: how many, how high and "
             "how deep, and whether they fit.")
    pick = "two"
    fields = (Field("wide", "Width", 1.5, least=0.3),
              Field("riser", "Highest riser", 0.17, least=0.05, most=0.3),
              Field("going", "Least depth of a step", 0.3, least=0.15),
              Field("flight", "Most steps in a flight", 16, "number",
                    least=2))

    def make(self, on, d):
        a, b = d["pts"][:2]
        low, high = on.heights([a, b])
        if low > high:
            a, b = b, a
        got = civil.call("hard", key=on.key, item={
            "kind": "steps", "pts": [a[:2], b[:2]], "width": d["wide"],
            "riserMax": d["riser"], "goingMin": d["going"],
            "maxRisers": int(d["flight"])})
        if not got["ok"] or not got.get("risers"):
            return Made(notes=[tr("The two places are at the same height")])
        out = Made(solids=[(solids(got["solids"]), shapes.concrete())])
        out.facts = [(tr("Number of steps"), str(got["risers"]), "info"),
                     (tr("Height of each"), got["riser"], "length"),
                     (tr("Depth of each"), got["going"], "length"),
                     (tr("They go up"), got["rise"], "length"),
                     (tr("Length on the ground"), got["run"], "length")]
        if not got["fits"]:
            out.notes.append(tr("They need more length than there is between "
                                "the two places"))
        return out


@study
class AccessRamp(Study):
    key, name, icon = "accessramp", "Accessible Ramp", "ramp"
    about = ("A ramp for wheelchairs along a line, with its level rests: "
             "whether its slope is within what is allowed.")
    pick = "line"
    fields = (Field("wide", "Width", 1.5, least=0.6),
              Field("most", "Steepest it may be", 0.0833, "percent",
                    least=0.01, most=0.3),
              Field("rise", "Level rest every (height)", 0.8, least=0.1),
              Field("rest", "Length of each rest", 1.5, least=0.5))

    def make(self, on, d):
        line = line_of(on, d)
        got = len(line) > 1 and civil.call("hard", key=on.key, item={
            "kind": "ramp", "pts": line, "width": d["wide"],
            "maxGrade": d["most"] * 100, "landingEvery": d["rise"],
            "landing": d["rest"]})
        if not got or not got["ok"]:
            return Made(notes=[tr("The line is too short for the ramp")])
        # Its rests are level, and what is between them rises evenly.
        whole = shapely.LineString(line)
        rests, up = int(got["landings"]), got["ze"] - got["zs"]
        climb = max(whole.length - rests * d["rest"], 0.1) / (rests + 1)
        far, z, marks = 0.0, got["zs"], [(0.0, got["zs"])]
        for k in range(rests + 1):
            far, z = far + climb, z + up / (rests + 1)
            marks.append((far, z))
            if k < rests:
                far += d["rest"]
                marks.append((far, z))
        corners = [whole.project(shapely.Point(p)) for p in line]
        stations = sorted({*(m[0] for m in marks), *corners})
        spots = np.array([[*whole.interpolate(s).coords[0], np.interp(
            s, *zip(*marks))] for s in stations])
        out = Made(solids=[(shapes.band(spots, d["wide"], 0.02),
                            shapes.concrete())])
        ground = on.heights(spots[:, :2])
        for sign in (1, -1):
            edge = shapes.dense(shapely.offset_curve(
                whole, sign * d["wide"] / 2, join_style="mitre").coords, 1.0)
            top = [np.interp(whole.project(shapely.Point(p)), stations,
                             spots[:, 2]) + 0.02 for p in edge]
            foot = [min(z, t) for z, t in zip(on.heights(edge), top)]
            rows = []
            for (p, t, f), (q, u, g) in zip(zip(edge, top, foot), zip(
                    edge[1:], top[1:], foot[1:])):
                rows += [[(*p, f), (*q, g), (*q, u)], [(*p, f), (*q, u),
                                                       (*p, t)]]
            out.solids.append((np.array(rows, float)[:, ::sign],
                               shapes.concrete()))
        slope = abs(up) / max(climb * (rests + 1), 0.1)
        out.facts = [(tr("It goes up"), abs(up), "length"),
                     (tr("Length"), whole.length, "length"),
                     (tr("Slope"), slope, "percent"),
                     (tr("Level rests"), str(rests), "info")]
        out.plots = [Plot(tr("Accessible Ramp"), tr("Distance (m)"),
                          tr("Level (m)"), [
            (tr("Ground"), [[s, z] for s, z in zip(stations, ground)],
             GROUND, "dash"),
            (tr("Ramp"), [list(m) for m in marks], DESIGN, "line")])]
        if slope > d["most"] + 1e-6:
            out.notes.append(tr("It is too steep: make the line longer, to "
                                "{long}", long=localized(
                                    f"{abs(up) / d['most'] + rests * d['rest']:.1f} m")))
        return out


@study
class Paving(Study):
    key, name, icon = "paving", "Paving", "fill-patterns"
    about = "An area paved with pieces laid in a pattern, on the ground."
    pick = "area"
    fields = (
        Field("pattern", "Pattern", "stretcher", "choice", (
            ("stretcher", "Running bond"), ("herringbone", "Herringbone"),
            ("basketweave", "Basket weave"), ("grid", "Grid"),
            ("bond3", "One third bond"), ("hexagon", "Hexagons"),
            ("setts", "Setts"), ("ashlar", "Ashlar"),
            ("flagstone", "Flagstone"), ("none", "None"))),
        Field("wide", "Width of a piece", 0.4, least=0.03),
        Field("long", "Length of a piece", 0.8, least=0.03),
        Field("turn", "Angle of the pattern", 0.0, "angle", least=None),
        Field("thick", "Thickness", 0.06, least=0.0))

    def make(self, on, d):
        ring = [p[:2] for p in d["pts"]]
        lot = shapely.make_valid(shapely.Polygon(ring))
        got = civil.call("hard", key=on.key, item={
            "kind": "paving", "pts": ring, "pattern": {
                "kind": d["pattern"], "w": d["wide"], "l": d["long"],
                "joint": 0.005, "angle": d["turn"]}})
        if not got["ok"]:
            return Made(notes=[tr("There is no room for the paving")])
        out = Made(solids=[(shapes.draped(on, lot, 0.03), shapes.paint(
            "Paving", file="floor/paving_concrete.png", size=1.2))])
        joints = got["joints"][:4000]
        out.lines = [[(x, y, z + 0.035) for (x, y), z in zip(
            j, on.heights(j))] for j in joints]
        area = lot.area
        out.facts = [(tr("Area"), square(area), "info"),
                     (tr("Pieces, about"), number(
                         area / (d["wide"] * d["long"]), 0)
                      if d["pattern"] != "none" else "", "info"),
                     (tr("Volume"), cubic(area * d["thick"]), "info")]
        return out


# ---- Mounds and ditches -------------------------------------------------------------------

class Shaped(Study):
    """Something laid in the ground as grass."""

    def item(self, d) -> dict:
        raise NotImplementedError

    def dig(self, key, d):
        got = civil.call("shaped", key=key, item=self.item(d))
        if not got["region"]:
            return None
        return [(shapely.make_valid(shapely.Polygon(got["region"])),
                 got["points"], got["breaklines"], shapes.grass())]

    def make(self, on, d):
        got = civil.call("shaped", key=on.bare, item=self.item(d))
        return Made(notes=got["problems"], facts=self.told(on, d))

    def told(self, on, d) -> list:
        return []


@study
class Ditch(Shaped):
    key, name, icon = "ditch", "Ditch", "trench"
    about = ("A grass ditch along a line that takes the water away: as deep "
             "as asked under the ground, or at a steady fall.")
    pick = "line"
    fields = (Field("deep", "Depth", 0.4, least=0.05),
              Field("bottom", "Width of the bottom", 0.4, least=0.05),
              Field("side", "Slope of its sides", 0.5, "percent", least=0.05,
                    most=4.0),
              Field("fall", "Steady fall (0: goes with the ground)", 0.0,
                    "percent", most=0.5),
              Field("n", "Manning n of the ditch", 0.035, "number",
                    least=0.005, most=0.5))

    def item(self, d):
        return {"kind": "swale", "pts": [p[:2] for p in d["pts"]],
                "depth": d["deep"], "bottom": d["bottom"],
                "side": 1 / d["side"],
                "fall": d["fall"] * 100 if d["fall"] else None}

    def told(self, on, d):
        line = shapely.LineString([p[:2] for p in d["pts"]])
        ends = on.heights([d["pts"][0], d["pts"][-1]], bare=True)
        fall = d["fall"] or max((ends[0] - ends[1]) / line.length, 0.0)
        h, m = d["deep"], 1 / d["side"]
        area = (d["bottom"] + m * h) * h
        wet = d["bottom"] + 2 * h * math.sqrt(1 + m * m)
        speed = (area / wet) ** (2 / 3) * math.sqrt(fall) / d["n"]
        return [(tr("Length"), line.length, "length"),
                (tr("Fall"), fall, "percent"),
                (tr("It carries, full"), localized(
                    f"{speed * area * 1000:.0f} L/s"), "info"),
                (tr("Speed of the water"), localized(f"{speed:.2f} m/s"),
                 "info")]


@study
class Mound(Shaped):
    key, name, icon = "mound", "Mound", "topography"
    about = "Earth raised over an outline, with its slopes to the ground."
    pick = "area"
    fields = (Field("high", "Height", 1.0, least=0.05),
              Field("side", "Slope of its sides", 0.333, "percent",
                    least=0.05, most=4.0))

    def item(self, d):
        return {"kind": "berm", "pts": [p[:2] for p in d["pts"]],
                "height": d["high"], "cut": 1 / d["side"],
                "fill": 1 / d["side"]}


@study
class Slopes(Study):
    key, name, icon = "slopes", "Slopes and Flow", "spot-slope"
    about = ("The terrain coloured by how steep it is, with arrows the way "
             "the water runs.")
    pick = "none"
    fields = (Field("low", "Even up to", 0.05, "percent", least=0.001),
              Field("middle", "Gentle up to", 0.15, "percent", least=0.001),
              Field("high", "Steep up to", 0.30, "percent", least=0.001),
              Field("apart", "One arrow every", 8.0, least=0.5))

    def make(self, on, d):
        limits = sorted((d["low"], d["middle"], d["high"]))
        got = civil.call("slopes", key=on.key, limits=limits,
                         spacing=d["apart"])
        tones = ((0.55, 0.80, 0.55), (0.96, 0.90, 0.45), (0.95, 0.62, 0.25),
                 (0.82, 0.25, 0.20))
        names = (tr("Even"), tr("Gentle"), tr("Steep"), tr("Very steep"))
        by: dict = {}
        for t in got["tris"]:
            by.setdefault(t["cls"], []).append(t["pts"])
        out, rows, whole = Made(), [], 0.0
        for k in range(4):
            tris = np.array(by.get(k, []), float).reshape(-1, 3, 3)
            if len(tris):
                out.flat.append((tris + (0, 0, 0.03), shapes.paint(
                    names[k], tones[k], opacity=0.75)))
            area = float(shapely.area(shapely.polygons(
                tris[:, :, :2])).sum()) if len(tris) else 0.0
            whole += area
            rows.append([names[k], area])
        if got["arrows"]:
            at = on.heights([a[:2] for a in got["arrows"]])
            out.flat.append((np.concatenate([shapes.arrow(
                a[0], a[1], z + 0.08, math.atan2(a[3], a[2]),
                d["apart"] * 0.22) for a, z in zip(got["arrows"], at)]),
                shapes.paint("Way of the water", (0.10, 0.35, 0.75))))
        out.tables = [Table(tr("Slopes and Flow"), [
            tr("Ground"), tr("Area (m²)"), tr("Share (%)")], [[
                n, number(a, 1), number(100 * a / max(whole, 1e-9), 1)]
                for n, a in rows])]
        out.facts = [(n, square(a), "info") for n, a in rows]
        return out


# ---- Planting -------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def species() -> dict:
    from core.paths import app_root
    listed = json.loads((app_root() / "vendor" / "civilcraft"
                         / "plants.json").read_text(encoding="utf-8"))
    return {s["key"]: s for s in listed["species"]}


def plant_name(s) -> str:
    """A plant as it is called here, with its botanical name."""
    from core.i18n import current_language
    names = s.get("names") or {}
    mine = names.get(current_language().split("-")[0])
    return f"{mine} ({s['botanical']})" if mine else s["botanical"]


class Choices(tuple):
    """The plants of some kinds as choices, by name when asked."""

    def __new__(cls, *types):
        return super().__new__(cls, (("own", "By its height and width"),))

    def __init__(self, *types) -> None:
        self.types = types

    def now(self) -> list:
        return [self[0], *sorted(((k, plant_name(s)) for k, s in
                                  species().items()
                                  if s["type"] in self.types),
                                 key=lambda c: c[1])]


def crown(form: str, x, y, z, high, wide, coarse: bool) -> tuple:
    """``(trunk, leaves)`` of a plant."""
    sides = 6 if coarse else 9
    if form in ("conifer", "evergreen-conifer"):
        return (shapes.cylinder(x, y, z, z + high * 0.15, wide * 0.04 + 0.03,
                                5), shapes.cylinder(
            x, y, z + high * 0.12, z + high, wide / 2, sides, 0.02))
    tall = form in ("tree", "palm")
    foot = z + (high * (0.75 if form == "palm" else 0.3) if tall else 0.0)
    top = z + high
    rings = [(0.0, 0.25), (0.3, 0.95), (0.65, 0.9), (1.0, 0.15)]
    parts = []
    for (a, r), (b, s) in zip(rings, rings[1:]):
        parts.append(shapes.cylinder(
            x, y, foot + (top - foot) * a, foot + (top - foot) * b,
            wide / 2 * r, sides, wide / 2 * s)[
                [k for k in range(sides * 4) if k % 4 < 2
                 or (k % 4 == 2 and b == 1.0) or (k % 4 == 3 and a == 0.0)]])
    trunk = shapes.cylinder(x, y, z, foot + (top - foot) * 0.2,
                            max(high * 0.015, 0.04), 5) if tall \
        else np.empty((0, 3, 3))
    return trunk, np.concatenate(parts)


class Planting(Study):
    types: tuple = ()
    line = False

    def chosen(self, d) -> dict:
        s = species().get(d["plant"])
        if s is None:
            s = {"key": "own", "botanical": tr("Plant"), "type": self.types[
                0], "form": "", "spacing": max(d["wide"] * 0.9, 0.1),
                "size": {"mature": {"h": d["high"], "s": d["wide"]},
                         "plant": {"h": d["high"], "s": d["wide"]}}}
        return s

    def spots(self, on, d, s) -> list:
        raise NotImplementedError

    def make(self, on, d):
        s = self.chosen(d)
        spots = self.spots(on, d, s)
        if not spots:
            return Made(notes=[tr("No plant fits there")])
        size = s["size"]["plant" if d["age"] == "new" else "mature"]
        high = on.heights(spots)
        form = ("conifer" if "conifer" in str(s.get("form")) else "palm"
                if "palm" in str(s.get("form")) else s["type"])
        wood, leaves = [], []
        for k, ((x, y), z) in enumerate(zip(spots[:3000], high)):
            vary = 0.88 + 0.24 * ((k * 0.618034) % 1.0)
            trunk, green = crown(form, x, y, z, size["h"] * vary,
                                 size["s"] * vary, len(spots) > 150)
            wood.append(trunk)
            leaves.append(green)
        tone = {"tree": (0.25, 0.45, 0.20), "shrub": (0.30, 0.50, 0.22),
                "hedge": (0.22, 0.42, 0.18), "grass": (0.55, 0.60, 0.28),
                "perennial": (0.45, 0.38, 0.55),
                "groundcover": (0.35, 0.55, 0.25)}.get(
                    s["type"], (0.32, 0.48, 0.22))
        # (a plant has no outline)
        out = Made(flat=[(np.concatenate(leaves), shapes.paint(
            "Leaves", tone))])
        if any(map(len, wood)):
            out.flat.append((np.concatenate(wood), shapes.paint(
                "Trunk", (0.40, 0.30, 0.22))))
        name = plant_name(s)
        out.facts = [(tr("Plants"), str(len(spots)), "info"),
                     (tr("Height"), size["h"], "length"),
                     (tr("Width"), size["s"], "length")]
        out.tables = [Table(tr("Plants to buy"), [
            tr("Plant"), tr("How many"), tr("Height (m)"), tr("Width (m)"),
            tr("Pot")], [[name, str(len(spots)), number(size["h"]),
                          number(size["s"]), s.get("container") or ""]])]
        if len(spots) > 3000:
            out.notes.append(tr("Only {n} are drawn; all are counted",
                                n=3000))
        return out

    def filled(self, d, s, **more) -> list:
        got = civil.call(
            "plants", pts=[p[:2] for p in d["pts"]], line=self.line,
            mix=[{"key": s["key"], "pct": 100}], species=[s],
            spacing=d["apart"] or None, **more)
        return [p[:2] for p in got["pts"]]


AGE = Field("age", "Shown", "grown", "choice", (
    ("grown", "As they will be"), ("new", "As they are planted")))
OWN = (Field("high", "Height of the plant", 6.0, least=0.05,
             when=lambda d: d["plant"] == "own"),
       Field("wide", "Width of the plant", 4.0, least=0.05,
             when=lambda d: d["plant"] == "own"))


@study
class Trees(Planting):
    key, name, icon = "trees", "Trees", "draw-point"
    about = "Trees where you click, from a list of 400 plants or by size."
    pick = "points"
    types = ("tree", "shrub")
    fields = (Field("plant", "Plant", "own", "choice", Choices(*types)),
              *OWN, AGE)

    def spots(self, on, d, s):
        return [p[:2] for p in d["pts"]]


@study
class TreeRow(Planting):
    key, name, icon = "treerow", "Row of Trees or Hedge", "array"
    about = ("Plants along a line, evenly apart: the trees of a street, a "
             "hedge in one row or two.")
    pick = "line"
    line = True
    types = ("tree", "hedge", "shrub", "climber")
    fields = (Field("plant", "Plant", "own", "choice", Choices(*types)),
              *OWN, Field("apart", "One every (0: as the plant asks)", 0.0),
              Field("beside", "Beside the line (− to the right)", 0.0,
                    least=None),
              Field("rows", "Rows", 1, "number", least=1, most=2),
              Field("gap", "Between rows", 0.5,
                    when=lambda d: d["rows"] > 1), AGE)

    def spots(self, on, d, s):
        line = line_of(on, d)
        if len(line) < 2:
            return []
        if d["beside"]:
            line = list(shapely.offset_curve(
                shapely.LineString(line), d["beside"],
                join_style="mitre").coords)
        return self.filled({**d, "pts": line}, s, rows=int(d["rows"]),
                           gap=d["gap"])


@study
class Bed(Planting):
    key, name, icon = "bed", "Planting Bed", "grid"
    about = ("An area filled with plants, evenly apart: how many it takes.")
    pick = "area"
    types = ("shrub", "groundcover", "perennial", "grass", "hedge", "tree")
    fields = (Field("plant", "Plant", "own", "choice", Choices(*types)),
              Field("high", "Height of the plant", 0.6, least=0.02,
                    when=OWN[0].when),
              Field("wide", "Width of the plant", 0.8, least=0.02,
                    when=OWN[1].when),
              Field("apart", "One every (0: as the plant asks)", 0.0),
              Field("pattern", "Laid", "triangular", "choice", (
                  ("triangular", "In triangles"), ("square", "In squares"))),
              AGE)

    def spots(self, on, d, s):
        return self.filled(d, s, pattern=d["pattern"])


# ---- Watering ------------------------------------------------------------------------------------

@study
class Watering(Study):
    key, name, icon = "watering", "Watering", "plumbing-fixture"
    about = ("Sprinklers laid out over a garden from its first corner, in "
             "zones the supply can feed, with their pipes and minutes.")
    pick = "area"
    fields = (
        Field("head", "Sprinkler", "rotary-5", "choice", (
            ("spray-3", "Fixed spray, 3 m"),
            ("spray-4.5", "Fixed spray, 4.5 m"),
            ("rotary-5", "Rotary nozzle, 5 m"),
            ("rotor-9", "Gear rotor, 9 m"),
            ("rotor-14", "Gear rotor, 14 m"))),
        Field("pressure", "Pressure of the supply (m)", 40.0, least=1.0),
        Field("flow", "Flow of the supply (L/min)", 40.0, "number",
              least=1.0),
        Field("weekly", "Water a week (mm)", 25.0, "number", least=1.0))

    def laid(self, d):
        """``(heads [x, y, zone], pipes [a, b, kind, flow], valves)``."""
        known = civil.call("heads")
        kind = next(h for h in known["heads"] if h["key"] == d["head"])
        apart = kind["radius"]
        lot = shapely.make_valid(shapely.Polygon([p[:2] for p in d["pts"]]))
        ring = np.array(shapely.simplify(lot, 0.3).exterior.coords) \
            if lot.geom_type == "Polygon" else np.array(
                lot.convex_hull.exterior.coords)
        sides = np.diff(ring, axis=0)
        k = int(np.hypot(*sides.T).argmax())
        way = math.atan2(sides[k][1], sides[k][0])
        flat = shapely.affinity.rotate(lot, -way, origin=(0, 0),
                                       use_radians=True)
        x0, y0, x1, y1 = flat.bounds
        across = max(1, round((x1 - x0) / apart))
        up = max(1, round((y1 - y0) / apart))
        grown = flat.buffer(0.05)
        rows = []
        for j in range(up + 1):
            row = [(x, y0 + (y1 - y0) * j / up) for x in np.linspace(
                x0, x1, across + 1) if grown.contains(shapely.Point(
                    x, y0 + (y1 - y0) * j / up))]
            if row:
                rows.append(row)
        # What one gives: its rain over the ground it covers.
        each = kind["pr"] * apart * apart / 60
        zones, now, used = [], [], 0.0
        for row in rows:
            for part in (row[i:i + max(1, int(d["flow"] / each))] for i in
                         range(0, len(row), max(1, int(d["flow"] / each)))):
                if now and used + len(part) * each > d["flow"] + 1e-6:
                    zones.append(now)
                    now, used = [], 0.0
                now.append(part)
                used += len(part) * each
        zones += [now] if now else []
        c, s = math.cos(way), math.sin(way)

        def back(p):
            return [p[0] * c - p[1] * s, p[0] * s + p[1] * c]
        heads, pipes, valves = [], [], []
        source = list(d["pts"][0][:2])
        last = source
        for z, group in enumerate(zones):
            start = back(group[0][0])
            valve = [start[0] + 0.3 * c - 0.3 * s,
                     start[1] + 0.3 * s + 0.3 * c]
            valves.append(valve)
            pipes.append([last, valve, "main", d["flow"]])
            last = valve
            left = sum(map(len, group))
            before = valve
            for row in group:
                first = back(row[0])
                pipes.append([before, first, "lateral", left * each])
                before = first
                for k, p in enumerate(row):
                    heads.append([*back(p), z])
                    if k:
                        pipes.append([back(row[k - 1]), back(p), "lateral",
                                      (len(row) - k) * each])
                left -= len(row)
        sizes = sorted(known["sizes"], key=lambda q: q["id"])
        for p in pipes:
            most = 0.8 if p[2] == "main" else 1.4        # metres a second
            wide = next((q for q in sizes if p[3] / 60000 / (
                math.pi * q["id"] ** 2 / 4) <= most), sizes[-1])
            p.append(wide)
        return heads, pipes, valves, kind, lot

    def make(self, on, d):
        heads, pipes, valves, kind, lot = self.laid(d)
        if not heads:
            return Made(notes=[tr("No sprinkler fits there")])
        got = civil.call("watering", key=on.key, area=[
            p[:2] for p in d["pts"]], irr={
            "supply": {"x": d["pts"][0][0], "y": d["pts"][0][1],
                       "pressure": d["pressure"] * 9.80665,
                       "flow": d["flow"], "loss": 20},
            "heads": [{"id": f"i{n + 1}", "x": h[0], "y": h[1],
                       "type": d["head"], "arc": 360, "rot": 0}
                      for n, h in enumerate(heads)],
            "pipes": [{"id": f"i{n + 10001}", "kind": p[2],
                       "a": dict(zip("xy", p[0])),
                       "b": dict(zip("xy", p[1])), "size": p[4]["key"]}
                      for n, p in enumerate(pipes)],
            "valves": [{"id": f"i{n + 50001}", "x": v[0], "y": v[1],
                        "name": tr("Zone {n}", n=n + 1)}
                       for n, v in enumerate(valves)],
            "settings": {"weekly": d["weekly"], "vMax": 1.5, "C": 150,
                         "valveLoss": 20, "joinTol": 0.05}})
        out = Made()
        tones = ((0.10, 0.45, 0.80), (0.15, 0.60, 0.45), (0.75, 0.45, 0.10),
                 (0.55, 0.30, 0.70), (0.75, 0.20, 0.30), (0.35, 0.50, 0.15))
        high = on.heights([h[:2] for h in heads])
        reach: dict = {}
        for (x, y, z), g in zip(heads, high):
            reach.setdefault(z, []).append(shapely.Point(x, y).buffer(
                kind["radius"], quad_segs=8))
            out.solids.append((shapes.cylinder(x, y, g, g + 0.12, 0.05, 8),
                               shapes.paint(f"{tr('Zone {n}', n=z + 1)}",
                                            tones[z % 6])))
        for z, circles in reach.items():
            wet = shapely.intersection(shapely.union_all(circles), lot)
            out.flat.append((shapes.draped(on, wet, 0.03 + 0.004 * z),
                             shapes.paint(tr("Zone {n}", n=z + 1),
                                          tones[z % 6], opacity=0.25)))
        out.flat.append((bands_on(on, [[p[0], p[1]] for p in pipes], 0.08,
                                  0.06), shapes.paint("Pipe",
                                                      (0.2, 0.2, 0.25))))
        out.labels = [(tr("Zone {n}", n=n + 1), (
            v[0], v[1], *on.heights([v]))) for n, v in enumerate(valves)]
        bought: dict = {}
        for a, b, _k, _q, size in pipes:
            bought[size["label"]] = bought.get(size["label"], 0.0) \
                + math.dist(a, b)
        words = {"velocity": tr("fast water"), "mainvel": tr("fast water"),
                 "pressure": tr("too little pressure"),
                 "underpressure": tr("too little pressure"),
                 "overpressure": tr("too much pressure"),
                 "flow": tr("more water than the supply gives")}
        out.facts = [(tr("Sprinklers"), str(len(heads)), "info"),
                     (tr("Zones"), str(len(valves)), "info"),
                     (tr("Minutes a week, all zones"), number(sum(
                         z["minutes"] or 0 for z in got["zones"]), 0),
                      "info")]
        out.notes = list(dict.fromkeys(
            f"{z['name']}: {words[p]}" for z in got["zones"]
            for p in z["problems"] if p in words))
        out.tables = [
            Table(tr("Zones"), [
                tr("Zone"), tr("Sprinklers"), tr("Flow (L/min)"),
                tr("Pressure it needs (m)"), tr("Rain (mm/h)"),
                tr("Minutes a week")], [[
                    z["name"], str(z["heads"]), number(z["flow"], 1),
                    number((z["need"] or 0) / 9.80665, 1),
                    number(z["pr"], 1), number(z["minutes"], 0)]
                    for z in got["zones"]]),
            Table(tr("Pipe to buy"), [tr("Pipe"), tr("Length (m)")],
                  [[k, number(v)] for k, v in sorted(bought.items())])]
        return out


# ---- Erosion control ------------------------------------------------------------------------------

class Erosion(Study):
    #: ``{key: (words, tone)}``
    kindsof: dict = {}

    def table(self, out, d, *cells) -> None:
        phase = dict(PHASE.choices)[d["phase"]]
        out.tables = [Table(tr("Erosion control"), [
            tr("What it is"), tr("When"), tr("How much")], [[
                tr(self.kindsof[d["measure"]][0]), tr(phase), *cells]])]


PHASE = Field("phase", "When", "during", "choice", (
    ("before", "Before the earthwork"), ("during", "During the works"),
    ("after", "After them")))


@study
class ErosionLine(Erosion):
    key, name, icon = "erosion_line", "Silt Fences and Rolls", "railing"
    about = ("What keeps the soil of a site in along a line: silt fence, "
             "fibre roll, earth berm, or the limit of the works.")
    pick = "line"
    kindsof = {"silt-fence": ("Silt fence", (0.85, 0.33, 0.04)),
               "fibre-roll": ("Fibre roll", (0.54, 0.43, 0.11)),
               "berm": ("Earth berm", (0.50, 0.36, 0.22)),
               "limit": ("Limit of the works", (0.77, 0.13, 0.23))}
    fields = (Field("measure", "What it is", "silt-fence", "choice", tuple(
        (k, v[0]) for k, v in kindsof.items())), PHASE)

    def make(self, on, d):
        line = line_of(on, d)
        if len(line) < 2:
            return no_road()
        words, tone = self.kindsof[d["measure"]]
        p = np.array(shapes.on_ground(on, line, 0.0))
        paint = shapes.paint(words, tone)
        out = Made()
        if d["measure"] == "silt-fence":
            wall = shapes.between(p + (0, 0, 0.6), p)
            out.solids = [(np.concatenate([wall, wall[:, ::-1]]), paint)]
            out.solids += [(np.concatenate([shapes.box(
                x, y, z, z + 0.75, 0.05, 0.05) for x, y, z in p[::2]]),
                shapes.paint("Wood", (0.55, 0.42, 0.28)))]
        elif d["measure"] == "limit":
            out.flat = [(shapes.band(p, 0.25, 0.05), paint)]
        else:
            r = 0.12 if d["measure"] == "fibre-roll" else 0.35
            out.solids = [(shapes.tube(p + (0, 0, r * 0.6), r, 8), paint)]
        long = float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())
        out.facts = [(tr("Length along the ground"), long, "length")]
        self.table(out, d, localized(f"{long:.1f} m"))
        return out


@study
class ErosionArea(Erosion):
    key, name, icon = "erosion_area", "Soil Covered", "filled-region"
    about = ("Ground covered to keep it in place: matting, seeding, mulch, "
             "or where the earth is piled.")
    pick = "area"
    kindsof = {"matting": ("Matting", (0.54, 0.43, 0.11)),
               "seeding": ("Seeding", (0.18, 0.55, 0.24)),
               "mulch": ("Mulch", (0.65, 0.38, 0.16)),
               "stockpile": ("Earth piled", (0.42, 0.44, 0.46))}
    fields = (Field("measure", "What it is", "seeding", "choice", tuple(
        (k, v[0]) for k, v in kindsof.items())), PHASE)

    def make(self, on, d):
        words, tone = self.kindsof[d["measure"]]
        lot = shapely.make_valid(shapely.Polygon([p[:2] for p in d["pts"]]))
        tris = shapes.draped(on, lot, 0.04)
        out = Made(solids=[(tris, shapes.paint(words, tone, opacity=0.7))])
        area = float(np.linalg.norm(np.cross(
            tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]),
            axis=1).sum() / 2)
        out.facts = [(tr("Area"), square(lot.area), "info"),
                     (tr("Area along the slope"), square(area), "info")]
        self.table(out, d, square(area))
        return out


@study
class ErosionPoint(Erosion):
    key, name, icon = "erosion_point", "Traps and Entrances", "draw-rect"
    about = ("What catches the soil at a place: inlet protection, check dam, "
             "sediment trap, the stone entrance and the washout.")
    pick = "points"
    kindsof = {"inlet": ("Inlet protection", (0.09, 0.41, 0.78)),
               "check-dam": ("Check dam", (0.45, 0.47, 0.49)),
               "trap": ("Sediment trap", (0.09, 0.41, 0.78)),
               "entrance": ("Stone entrance", (0.42, 0.44, 0.46)),
               "washout": ("Concrete washout", (0.60, 0.62, 0.64))}
    fields = (Field("measure", "What it is", "inlet", "choice", tuple(
        (k, v[0]) for k, v in kindsof.items())), PHASE)

    def make(self, on, d):
        words, tone = self.kindsof[d["measure"]]
        paint, out = shapes.paint(words, tone), Made()
        for (x, y), z in zip([p[:2] for p in d["pts"]],
                             on.heights(d["pts"])):
            if d["measure"] == "entrance":
                out.solids.append((shapes.draped(on, shapes.rectangle(
                    x, y, 15.0, 4.0), 0.1), shapes.gravel()))
            elif d["measure"] == "check-dam":
                out.solids.append((shapes.cylinder(x, y, z, z + 0.6, 1.2, 10,
                                                   0.3), shapes.gravel()))
            else:
                side = 1.2 if d["measure"] == "inlet" else 3.0
                outer = shapes.rectangle(x, y, side, side)
                out.solids.append((shapes.prism(shapely.difference(
                    outer, outer.buffer(-0.15, join_style="mitre")), z,
                    z + 0.4), paint))
            out.labels.append((tr(words), (x, y, z + 0.6)))
        out.facts = [(tr("How many"), str(len(d["pts"])), "info")]
        self.table(out, d, str(len(d["pts"])))
        return out


# ---- What a lot allows, buildings and sun ----------------------------------------------------------------

@study
class LotLimits(Study):
    sees = True
    key, name, icon = "limits", "What the Lot Allows", "area-boundary"
    about = ("The room a building may take on a lot: setbacks, height, floor "
             "area and coverage as the rules of the place you type.")
    pick = "area"
    fields = (
        Field("front", "Setback at the front (first side drawn)", 5.0),
        Field("side", "Setback at the sides", 1.5),
        Field("rear", "Setback at the back", 3.0),
        Field("cap", "Highest building (0: any)", 10.0),
        Field("far", "Floor area over the lot (0: any)", 1.0, "number"),
        Field("cover", "Share of the lot covered (0: any)", 0.5, "percent",
              most=1.0),
        Field("sky", "Slope of the light over the front (0: none)", 0.0,
              "number"),
        Field("sky0", "Where that light starts, over the front", 6.0,
              when=lambda d: d["sky"] > 0))

    def zone(self, d) -> dict:
        return {"front": d["front"], "side": d["side"], "rear": d["rear"],
                "frontCourse": 0, "heightCap": d["cap"], "far": d["far"],
                "coverage": d["cover"], "sky": {
                    "h0": d["sky0"], "rise": d["sky"], "from": "front"}
                if d["sky"] > 0 else None}

    def make(self, on, d):
        from core.site_studies import data, studies_of
        lot = shapely.make_valid(shapely.Polygon([p[:2] for p in d["pts"]]))
        inside = []
        for g in studies_of(on.terrain):
            if g.ext["study"]["kind"] == "mass":
                m = data(g)
                if shapely.intersection(lot, shapely.make_valid(
                        shapely.Polygon([p[:2] for p in m["pts"]]))
                        ).area > 0.5:
                    inside.append((g, m))
        got = civil.call("zoning", lot=[p[:2] for p in d["pts"]],
                         zone=self.zone(d), masses=[
            {"id": f"m{k + 1}", "name": g.name, "pts": [p[:2] for p in
                                                        m["pts"]],
             "floors": int(m["floors"]), "floorHeight": m["storey"]}
            for k, (g, m) in enumerate(inside)])
        out = Made(lines=[shapes.on_ground(on, d["pts"], closed=True)])
        if not got["poly"]:
            out.notes.append(tr("The setbacks leave no room to build"))
            return out
        room = shapely.Polygon(got["poly"])
        low = min(on.heights(got["poly"]))
        tops = [h or d["cap"] or 12.0 for h in got["heights"]]
        if max(tops) - min(tops) < 1e-6:
            box = shapes.prism(room, low, low + tops[0])
        else:
            # (under a light that slopes, each corner has its height)
            flat = shapely.LineString(d["pts"][0:2])

            def top(x, y):
                far = flat.distance(shapely.Point(x, y))
                return low + min(d["cap"] or 1e9, d["sky0"] + d["sky"] * far)
            roof = shapes.flat(shapely.segmentize(room, 1.0), top)
            ring = shapes.dense(list(room.exterior.coords)[:-1], 1.0, True)
            wall = shapes.between([(x, y, top(x, y)) for x, y in ring],
                                  [(x, y, low) for x, y in ring])
            box = np.concatenate([roof, wall, wall[:, ::-1]])
        out.solids = [(box, shapes.paint("Room to build", (0.35, 0.60, 0.95),
                                         opacity=0.3))]
        most = [v for v in (d["cover"] and d["cover"] * lot.area, room.area)
                if v]
        out.facts = [
            (tr("Area of the lot"), square(lot.area), "info"),
            (tr("Room between the setbacks"), square(room.area), "info"),
            (tr("Most that may be covered"), square(min(most)), "info"),
            *([(tr("Most floor area"), square(d["far"] * lot.area), "info")]
              if d["far"] else [])]
        if inside:
            words = {"setback": tr("Outside the setbacks"),
                     "height": tr("Height"), "far": tr("Floor area over the "
                                                       "lot"),
                     "coverage": tr("Share covered")}
            out.tables = [Table(tr("The buildings against the limits"), [
                tr("What it is"), tr("Building"), tr("Has"), tr("Limit"),
                tr("Result")], [[
                    words.get(i["key"], i["key"]),
                    inside[int(i["mass"][1:]) - 1][0].name
                    if i["mass"] else tr("All"),
                    number(i["value"]), number(i["limit"]),
                    tr("Approved") if i["ok"] else tr("Not approved")]
                    for i in got["items"]])]
            bad = {i["key"] for i in got["items"] if not i["ok"]}
            out.notes += [tr("Past the limit: {what}", what=words[k])
                          for k in words if k in bad]
        return out


@study
class SiteBuilding(Study):
    key, name, icon = "mass", "Building on the Site", "mass"
    about = ("A building by its outline, storeys and height: its floor area "
             "and what it does to the ground.")
    pick = "area"
    fields = (
        Field("floors", "Storeys", 2, "number", least=1, most=200),
        Field("storey", "Height of a storey", 3.0, least=1.8, most=20),
        Field("base", "On a slope", "stepped", "choice", (
            ("stepped", "Half in, half out"),
            ("podium", "On a base over the ground"),
            ("cut", "Cut into the ground"))))

    def measured(self, on, d) -> dict:
        return civil.call("mass", key=on.bare, mass={
            "pts": [p[:2] for p in d["pts"]], "floors": int(d["floors"]),
            "floorHeight": d["storey"], "base": d["base"], "ground": "eg"})

    def make(self, on, d):
        got = self.measured(on, d)
        if not got["ok"]:
            return Made(notes=[tr("There is no ground there")])
        shape = shapely.make_valid(shapely.Polygon(
            [p[:2] for p in d["pts"]]))
        out, high = Made(), d["storey"]
        out.solids = [(shapes.prism(shape, got["zBottom"], got["z0"]),
                       shapes.concrete())] if got["z0"] - got[
                           "zBottom"] > 0.01 else []
        for level in got["levels"]:
            out.solids.append((shapes.prism(shape, level["z"], level["z"]
                                            + high), shapes.paint(
                "Building", (0.90, 0.88, 0.84))))
        area = shape.area
        out.facts = [
            (tr("Area on the ground"), square(area), "info"),
            (tr("Floor area"), square(area * int(d["floors"])), "info"),
            (tr("Height"), int(d["floors"]) * high, "length"),
            (tr("Level of the ground floor"), got["z0"], "length"),
            (tr("Earth cut"), cubic(got["cut"]), "info"),
            (tr("Earth fill"), cubic(got["fill"]), "info")]
        return out

    def _fit(self, scene, terrain, group):
        """Turned along the lot and moved to where most of it is in the room
        between the setbacks."""
        from core.site_studies import data, studies_of
        from core.site_studies.commands import EditStudyCommand
        mine = shapely.Polygon([p[:2] for p in data(group)["pts"]])
        rooms = []
        for g in studies_of(terrain):
            if g.ext["study"]["kind"] == "limits":
                q = data(g)
                got = civil.call("zoning", lot=[p[:2] for p in q["pts"]],
                                 zone=KINDS["limits"].zone(q), masses=[])
                if got["poly"]:
                    rooms.append(shapely.Polygon(got["poly"]))
        if not rooms:
            return None
        room = min(rooms, key=lambda r: r.distance(mine.centroid))

        def way(shape):
            xy = np.array(shape.exterior.coords)
            step = np.diff(xy, axis=0)
            k = np.hypot(*step.T).argmax()
            return math.atan2(step[k, 1], step[k, 0])
        x, y, x1, y1 = room.bounds
        best = None
        for quarter in range(4):
            turned = affinity.rotate(mine, way(room) - way(mine) + quarter
                                     * math.pi / 2, "centroid", True)
            at, span = np.array(room.centroid.coords[0]), max(x1 - x,
                                                              y1 - y) / 2
            c, now = np.array(turned.centroid.coords[0]), None
            for _k in range(5):
                for i in range(-3, 4):
                    for j in range(-3, 4):
                        to = at + np.array((i, j)) / 3 * span
                        there = affinity.translate(turned, *(to - c))
                        what = (round(shapely.intersection(
                            there, room).area, 6), -math.dist(
                                to, room.centroid.coords[0]))
                        if now is None or what > now[0]:
                            now = what, to, there
                at, span = now[1], span / 3
            if best is None or now[0] > best[0]:
                best = now
        return EditStudyCommand(terrain, group, pts=[
            list(p) for p in best[2].exterior.coords[:-1]])

    buttons = (("Fit in what the lot allows", "_fit"),)


@study
class SunHours(Study):
    sees = north = True
    key, name, icon = "sunhours", "Hours of Sun", "sun"
    about = ("How long the sun shines on the ground and on the walls of the "
             "buildings on the site, on the days asked.")
    pick = "none"
    fields = (
        Field("days", "Days (month-day)", "06-21 12-21", "text"),
        Field("lat", "Latitude", -23.55, "number", least=-66, most=66),
        Field("lon", "Longitude", -46.63, "number", least=-180, most=180),
        Field("zone", "Hours from Greenwich", -3.0, "number", least=-12,
              most=14),
        Field("fine", "Squares of", 2.0, least=0.5))

    def start(self, on, d):
        datum = getattr(on.scene, "georef", None)
        lat, lon = (getattr(datum, k, None) for k in ("lat", "lon"))
        if lat is None or lon is None:
            return d
        return {**d, "lat": round(lat, 4), "lon": round(lon, 4),
                "zone": float(round(lon / 15))}

    @staticmethod
    def buildings(on) -> list:
        from core.site_studies import data, kind_of, studies_of
        out = []
        for g in studies_of(on.terrain):
            if g.ext["study"]["kind"] != "mass":
                continue
            m = data(g)
            got = kind_of(g).measured(on, m)
            if got["ok"]:
                out.append({"id": g.uid, "name": g.name,
                            "pts": [p[:2] for p in m["pts"]],
                            "z0": got["z0"], "zBottom": got["zBottom"],
                            "floors": int(m["floors"]),
                            "floorHeight": m["storey"]})
        return out

    def make(self, on, d):
        there = self.buildings(on)
        if not there:
            return Made(notes=[tr("Put a building on the site first")])
        days = [f"2026-{t}" for t in str(d["days"]).replace(",", " ").split()
                if len(t) == 5 and t[2] == "-"]
        if not days:
            return Made(notes=[tr("Type the days as 06-21 12-21")])
        # (all told from one level: the ground's own shade is left out)
        low = min(m["zBottom"] for m in there)
        north = north_of(on.terrain)      # (told with the north up, and back)
        got = civil.call("sun", key=on.key, masses=[{
            **m, "z0": m["z0"] - low, "zBottom": m["zBottom"] - low,
            "pts": [list(p) for p in affinity.rotate(shapely.LineString(
                m["pts"]), north, (0, 0)).coords]} for m in there], lat=d["lat"], lon=d["lon"], days=days,
            zone=d["zone"], cell=d["fine"])
        hours = np.array(got["hours"]).reshape(got["ny"], got["nx"])
        most = max(got["daylight"], 0.1)
        tones = ((0.20, 0.25, 0.55), (0.25, 0.55, 0.75), (0.55, 0.80, 0.55),
                 (0.98, 0.85, 0.35), (0.95, 0.50, 0.15))
        out, rows = Made(), []
        for k, tone in enumerate(tones):
            low_h, high_h = most * k / 5, most * (k + 1) / 5 + (k == 4)
            cells = [shapely.box(
                got["x0"] + i * got["cell"], got["y0"] + j * got["cell"],
                got["x0"] + (i + 1) * got["cell"],
                got["y0"] + (j + 1) * got["cell"]) for j, i in zip(
                    *np.nonzero((hours >= low_h) & (hours < high_h)))]
            name = localized(f"{low_h:.1f} – {min(high_h, most):.1f} h")
            rows.append([name, number(len(cells) * got["cell"] ** 2, 0)])
            if cells:
                out.flat.append((shapes.draped(on, affinity.rotate(
                    shapely.union_all(cells), -north, (0, 0)), 0.04), shapes.paint(
                    name, tone, opacity=0.6)))
        ways = (tr("East"), tr("Northeast"), tr("North"), tr("Northwest"),
                tr("West"), tr("Southwest"), tr("South"), tr("Southeast"))
        out.facts = [(tr("Hours of light"), number(most, 1), "info"),
                     (tr("Mean on the ground"), localized(
                         f"{hours[hours >= 0].mean():.1f} h"), "info")]
        out.tables = [
            Table(tr("Sun on the walls"), [
                tr("Building"), tr("Faces"), tr("Length (m)"),
                tr("Hours of sun"), tr("On the ground floor")], [[
                    f["name"], ways[round(math.degrees(f["normal"])
                                          / 45) % 8], number(f["length"]),
                    number(f["mean"], 1), number(f["floors"][0], 1)]
                    for f in got["facades"]]),
            Table(tr("Sun on the ground"), [tr("Hours of sun"),
                                            tr("Area (m²)")], rows)]
        return out

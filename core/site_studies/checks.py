# SPDX-License-Identifier: GPL-3.0-or-later
"""What is asked of works already drawn: whether a driver sees at a crossing,
a road against a standard, a slope out of a line, the line nearest to points,
bearings, and notes pinned to a place."""
from __future__ import annotations

import math

import numpy as np
import shapely

from core import civil
from core.i18n import tr
from core.site_studies import (Field, Made, Plot, Study, Table, north_of,
                               shapes, study)
from core.site_studies.road import (DESIGN, GROUND, no_road,
                                    number, road_from, the_road)
from core.site_studies.survey import crosses, degrees
from core.units import localized

#: What may stand between a driver and a car.
HIDES = ("mass", "fence", "gardenwall", "trees", "treerow", "bed")


def in_the_way(on) -> np.ndarray:
    """The triangles of what stands on the terrain."""
    from core.site_studies import made, studies_of
    out = [np.zeros((0, 3, 3))]
    for g in studies_of(on.terrain):
        if g.ext["study"]["kind"] in HIDES:
            got = made(on.terrain, g)
            out += [np.asarray(t, float).reshape(-1, 3, 3)
                    for t, _paint in (*got.solids, *got.flat)]
    return np.concatenate(out)


def seen(eye, targets, tris) -> np.ndarray:
    """Whether each target is seen from ``eye`` past the triangles."""
    eye, targets = np.asarray(eye, float), np.asarray(targets, float)
    out = np.ones(len(targets), bool)
    if not len(tris):
        return out
    reach = np.concatenate([[eye], targets])
    keep = ((tris.max(1) >= reach.min(0)) & (tris.min(1) <= reach.max(
        0))).all(1)
    a, ab, ac = tris[keep, 0], *(tris[keep, k] - tris[keep, 0]
                                 for k in (1, 2))
    for n, target in enumerate(targets):
        ray = target - eye
        p = np.cross(ray, ac)
        det = np.einsum("ij,ij->i", ab, p)
        good = np.abs(det) > 1e-12
        turn = 1 / np.where(good, det, 1.0)
        off = eye - a
        u = np.einsum("ij,ij->i", off, p) * turn
        q = np.cross(off, ab)
        v = (q @ ray) * turn
        t = np.einsum("ij,ij->i", ac, q) * turn
        out[n] = not np.any(good & (u >= 0) & (v >= 0) & (u + v <= 1)
                            & (t > 1e-4) & (t < 1 - 1e-4))
    return out


@study
class Sight(Study):
    sees = True
    key, name, icon = "sight", "Sight at a Crossing", "section"
    about = ("Whether who waits at a crossing sees the cars that come: click "
             "where the driver waits, then the middle of the road ahead.")
    pick = "two"
    fields = (
        Field("speed", "Speed on the road ahead (km/h)", 50.0, "number",
              least=5, most=130),
        Field("gap", "Seconds to go across or in", 7.5, "number", least=1,
              most=20),
        Field("lanes", "Lanes to cross besides the first", 0, "number",
              most=6),
        Field("turn", "Angle between the roads", 90.0, "angle", least=20.0,
              most=160.0),
        Field("eye", "Height of the eyes", 1.08, least=0.3),
        Field("target", "Height of the car that comes", 1.30, least=0.1))

    def make(self, on, d):
        (x, y), (cx, cy) = (p[:2] for p in d["pts"][:2])
        ahead = math.atan2(cy - y, cx - x)
        need = 0.278 * d["speed"] * (d["gap"] + 0.5 * d["lanes"])
        out, rows, tris = Made(), [], in_the_way(on)
        good, bad = (shapes.paint("Seen", (0.35, 0.72, 0.40), opacity=0.45),
                     shapes.paint("Hidden", (0.85, 0.25, 0.20),
                                  opacity=0.55))
        base = on.heights([(x, y)])[0]
        eye = (x, y, base + d["eye"])
        out.lines.append([(x, y, base), eye])
        out.labels.append((tr("Driver"), eye))
        for name, side in ((tr("Left"), 1), (tr("Right"), -1)):
            way = ahead + side * math.radians(d["turn"] if side > 0
                                              else 180 - d["turn"])
            far = np.linspace(0, need, max(int(need / 2.5), 2) + 1)
            spots = np.column_stack([cx + far * math.cos(way),
                                     cy + far * math.sin(way)])
            high = np.array(on.heights(spots)) + d["target"]
            clear = seen(eye, np.column_stack([spots, high]), tris)
            for n, spot in enumerate(spots):  # the ground itself in the way
                if clear[n]:
                    long = max(int(math.dist(spot, (x, y)) / 1.5), 2)
                    t = np.linspace(0, 1, long + 1)[1:-1, None]
                    way_there = np.array((x, y)) + t * (spot - (x, y))
                    sight = eye[2] + t[:, 0] * (high[n] - eye[2])
                    clear[n] = bool(np.all(np.array(on.heights(
                        way_there)) < sight + 0.01))
            for sees, paint in ((True, good), (False, bad)):
                parts = [shapely.Polygon([(x, y), spots[k], spots[k + 1]])
                         for k in range(len(spots) - 1)
                         if bool(clear[k] and clear[k + 1]) is sees]
                if parts:
                    out.flat.append((shapes.draped(on, shapely.union_all(
                        [p for p in parts if p.area > 1e-6]), 0.06), paint))
            until = need if clear.all() else far[int(np.argmin(clear))]
            out.lines.append(shapes.on_ground(on, [(x, y), spots[-1]]))
            out.lines.append(shapes.on_ground(on, [(cx, cy), spots[-1]]))
            rows.append([name, number(need, 1), number(until, 1),
                         number(clear.mean() * 100, 0),
                         number(until / (0.278 * max(d["speed"], 1)), 1)])
            if until < need:
                out.notes.append(tr(
                    "{side}: a car is only seen from {far} m on; it takes "
                    "{need} m", side=name, far=number(until, 0),
                    need=number(need, 0)))
        out.facts = [(tr("Distance to be seen"), need, "length"),
                     (tr("Seen to the left (%)"), rows[0][3], "info"),
                     (tr("Seen to the right (%)"), rows[1][3], "info")]
        out.tables = [Table(tr("Sight at a Crossing"), [
            tr("Side"), tr("It takes (m)"), tr("Seen without a gap (m)"),
            tr("Seen (%)"), tr("Seconds it gives")], rows)]
        return out


@study
class RoadCheck(Study):
    key, name, icon = "roadcheck", "Parts and Check of a Road", "schedule"
    about = ("Each straight, bend and transition of a road in a table, and "
             "what a published standard finds wrong in it.")
    pick, north = "road", True
    fields = (Field("standard", "Standard", "", "choice", (
        ("", "Only the table"),
        ("ictaal-2015/L1", "France, motorway L1"),
        ("ictaal-2015/L2", "France, motorway L2"),
        ("ictaal-2015/B110", "France, two-lane branch at 110 km/h"),
        ("ictaal-2015/B90-2-branch", "France, two-lane branch at 90 km/h"),
        ("ictaal-2015/B90-2-ramp", "France, two-lane ramp at 90 km/h"),
        ("ictaal-2015/B90-1-branch", "France, one-lane branch at 90 km/h"),
        ("ictaal-2015/B90-1-ramp", "France, one-lane ramp at 90 km/h"),
        ("ictaal-2015/B70-branch", "France, one-lane branch at 70 km/h"),
        ("ictaal-2015/B70-ramp", "France, one-lane ramp at 70 km/h"),
        ("ictaal-2015/R70", "France, ramp at 70 km/h or less"),
        ("ictavru-2009/A80", "France, urban expressway A 80"),
        ("ictavru-2009/A100", "France, urban expressway A 100"),
        ("ictavru-2009/U60", "France, urban expressway U 60"),
        ("ictavru-2009/U80", "France, urban expressway U 80"))),)

    def make(self, on, d):
        from core.roads import station_text
        road = the_road(on, d)
        if road is None:
            return no_road()
        standard, _bar, category = d["standard"].partition("/")
        got = civil.call("roadCheck", road=road[1], standard=standard,
                         category=category)
        if not got["ok"]:
            return Made(notes=[str(p) for p in got["problems"]])
        out = Made(notes=[f["text"] for f in got["found"]])
        for n, f in enumerate(got["found"], 1):
            if f["at"]:
                z = on.heights([f["at"]])[0]
                out.lines.append([(*f["at"], z), (*f["at"], z + 4)])
                out.labels.append((str(n), (*f["at"], z + 4)))
        north = north_of(on.terrain)
        kinds = {"line": tr("Straight stretch"), "arc": tr("Bend"),
                 "spiral": tr("Transition"), "cspiral": tr("Transition")}
        rows = got["elements"]
        out.facts = [
            (tr("Bends"), str(sum(r["kind"] == "arc" for r in rows)),
             "info"),
            (tr("Tightest radius"), min((r["R"] for r in rows
                                         if r["kind"] == "arc"),
                                        default=0.0), "length")]
        if standard:
            out.facts.append((tr("Found by the standard"),
                              str(len(got["found"])), "info"))
        out.tables = [
            Table(tr("Parts of the road"), [
                tr("No."), tr("Part"), tr("From"), tr("To"),
                tr("Length (m)"), tr("Radius (m)"), "A",
                tr("Azimuth"), "X", "Y"], [[
                    str(r["n"]), kinds[r["kind"]], station_text(r["sta0"]),
                    station_text(r["sta1"]), number(r["len"]),
                    number(r["R"]), number(r["A"]),
                    degrees(r["gisement"] * 0.9 - north), number(r["x"], 3),
                    number(r["y"], 3)] for r in rows]),
            Table(tr("Stretches of the profile"), [
                tr("From"), tr("To"), tr("Slope (%)")], [[
                    station_text(a), station_text(b), number(g * 100)]
                    for a, b, g in got["grades"]])]
        return out


@study
class LineSlope(Study):
    key, name, icon = "lineslope", "Slope from a Line", "edit-boundary"
    about = ("From a line with its levels: a berm beside it and a slope down "
             "or up until it meets the ground.")
    pick, from_road = "line", "line"
    fields = (
        Field("z0", "Level at the start", 0.0, least=None),
        Field("z1", "Level at the end", 0.0, least=None),
        Field("side", "Side", "both", "choice", (
            ("both", "Both"), ("left", "Left"), ("right", "Right"))),
        Field("berm", "Width of the berm", 2.0),
        Field("fall", "Fall of the berm", 0.02, "percent", least=-1.0,
              most=1.0),
        Field("slope0", "Slope at the start", 0.667, "percent", least=0.02,
              most=20.0),
        Field("slope1", "Slope at the end", 0.667, "percent", least=0.02,
              most=20.0))

    def start(self, on, d):
        if d["z0"] or d["z1"]:
            return d
        a, b = on.heights([d["pts"][0], d["pts"][-1]])
        return {**d, "z0": round(a, 2), "z1": round(b, 2)}

    def line(self, d) -> np.ndarray:
        p = shapely.get_coordinates(shapely.LineString(
            [q[:2] for q in d["pts"]]))
        far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(
            p, axis=0).T))])
        return np.column_stack([p, d["z0"] + (d["z1"] - d["z0"]) * far
                                / max(far[-1], 1e-9)])

    def worked(self, key, d) -> list:
        line = self.line(d).tolist()
        return [(side, civil.call(
            "lineSlope", key=key, line=line, side=side, width=d["berm"],
            fall=d["fall"], slope0=1 / d["slope0"], slope1=1 / d["slope1"]))
            for name, side in (("left", -1), ("right", 1))
            if d["side"] in (name, "both")]

    def dig(self, key, d):
        line = self.line(d).tolist()
        parts, lines = [], [line]
        for _side, got in self.worked(key, d):
            if not got["ok"]:
                continue
            ring = [*line, *reversed(got["toe"])]
            shape = shapely.make_valid(shapely.Polygon(
                [p[:2] for p in ring]))
            parts += [p for p in shapely.get_parts(shape)
                      if p.geom_type == "Polygon" and p.area > 0.05]
            lines += [got["edge"], got["toe"],
                      *([line[k], got["edge"][k], got["toe"][k]]
                        for k in (0, -1))]
        if not parts:
            return None
        # (where it ends upright, the ground goes down in these 5 cm)
        whole = shapely.union_all(parts, grid_size=1e-4).buffer(
            0.05, join_style="mitre")
        return [(shapely.simplify(whole, 1e-3), [], lines, shapes.grass())]

    def make(self, on, d):
        out, rows = Made(), []
        line = self.line(d)
        for side, got in self.worked(on.bare, d):
            name = tr("Right") if side > 0 else tr("Left")
            if not got["ok"]:
                out.notes.append(tr("{side}: the slope does not reach the "
                                    "ground there", side=name))
                continue
            if got["missed"]:
                out.notes.append(tr("{side}: a part of the slope leaves the "
                                    "terrain", side=name))
            out.lines += [got["edge"], got["toe"]]
            edge, toe = np.array(got["base"]), np.array(got["toe"])
            long = np.hypot(*(toe - edge)[:, :2].T)
            rise = toe[:, 2] - edge[:, 2]
            rows.append([name, number(long.max()), number(max(rise.max(),
                                                              0.0)),
                         number(max(-rise.min(), 0.0))])
        out.lines.append(line.tolist())
        far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(
            line[:, :2], axis=0).T))])
        ground = shapes.dense(d["pts"], 2.0)
        steps = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(
            np.array(ground)[:, :2], axis=0).T))])
        out.facts = [(tr("Length"), float(far[-1]), "length"),
                     (tr("Slope of the line"), localized(
                         f"{(d['z1'] - d['z0']) / max(far[-1], 1e-9):.2%}"),
                      "info")]
        out.plots = [Plot(tr("Profile of the line"), tr("Distance (m)"),
                          tr("Level (m)"), [
            (tr("Ground"), [[a, z] for a, z in zip(steps, on.heights(
                ground, bare=True))], GROUND, "dash"),
            (tr("Line"), [[0, d["z0"]], [far[-1], d["z1"]]], DESIGN,
             "line")])]
        out.tables = [Table(tr("Slope from a Line"), [
            tr("Side"), tr("Widest slope (m)"), tr("Highest cut (m)"),
            tr("Highest fill (m)")], rows)]
        return out


@study
class NearestLine(Study):
    key, name, icon = "fit", "Line through Points", "draw-spline"
    north = True
    about = ("The straight line or the bend nearest to points taken in the "
             "field: the axis of a road that is there, a wall, a curb.")
    pick = "points"
    fields = (
        Field("shape", "Shape", "line", "choice", (
            ("line", "Straight line"), ("arc", "Bend"))),
        Field("allowed", "How far a point may be", 0.05))

    def fitted(self, d):
        return civil.call("fit", points=[p[:2] for p in d["pts"]],
                          shape=d["shape"])

    @staticmethod
    def way(got) -> list:
        if "r" not in got:
            return [(got[k]["x"], got[k]["y"]) for k in "ab"]
        n = max(int(abs(got["L"]) / 1.0), 12)
        return [(got["c"]["x"] + got["r"] * math.cos(t),
                 got["c"]["y"] + got["r"] * math.sin(t))
                for t in np.linspace(got["a0"], got["a1"], n + 1)]

    def make(self, on, d):
        out = Made()
        spots = [(*p[:2], z) for p, z in zip(d["pts"],
                                             on.heights(d["pts"]))]
        crosses(out, spots, 0.4, shapes.paint("Survey", (0.85, 0.15, 0.15)))
        got = self.fitted(d)
        if not got["ok"]:
            out.notes.append({
                "few": tr("It takes two points for a line and three for a "
                          "bend"),
                "straight": tr("The points run straight: there is no bend"),
            }.get(got["why"], tr("The points are all in one place")))
            return out
        out.lines.append(shapes.on_ground(on, self.way(got)))
        out.facts = [(tr("Length"), got["L"] if "r" in got
                      else got["length"], "length")]
        if "r" in got:
            out.facts += [(tr("Radius"), got["r"], "length"),
                          (tr("Angle it turns"), got["deltaDeg"], "angle"),
                          (tr("Center"), f"{number(got['c']['x'], 3)}; "
                           f"{number(got['c']['y'], 3)}", "info")]
        else:
            out.facts.append((tr("Azimuth"), degrees(
                90 - math.degrees(got["dir"]) - north_of(on.terrain)),
                "info"))
        off = [r["off"] for r in got["residuals"]]
        worst = max(off, key=abs)
        out.facts += [
            (tr("Farthest point"), localized(f"{abs(worst) * 1000:.0f} mm"),
             "info"),
            (tr("Mean error"), localized(f"{got['rms'] * 1000:.1f} mm"),
             "info")]
        wrong = [k + 1 for k, v in enumerate(off) if abs(v) > d["allowed"]]
        if wrong:
            out.notes.append(tr("Farther than allowed: {points}",
                                points=", ".join(map(str, wrong[:20]))))
        for k, p in enumerate(spots):
            out.labels.append((str(k + 1), (*p[:2], p[2] + 0.4)))
        out.tables = [Table(tr("Line through Points"), [
            tr("Point"), "X", "Y", tr("Off the line (mm)")], [[
                str(k + 1), number(p[0], 3), number(p[1], 3),
                number(v * 1000, 0)] for k, (p, v) in enumerate(zip(
                    spots, off))])]
        return out

    def _road(self, scene, terrain, group):
        from core.site_studies import data
        got = self.fitted(data(group))
        return road_from(terrain, self.way(got)) if got["ok"] else None

    buttons = (("Make a road of it", "_road"),)


@study
class Bearings(Study):
    key, name, icon = "bearings", "Bearings and Distances", "measure"
    about = ("The bearing, the distance and the fall of each side of a line, "
             "written beside it.")
    pick, from_road, north = "line", "corners", True
    fields = (
        Field("how", "Direction", "bearing", "choice", (
            ("bearing", "Bearing"), ("azimuth", "Azimuth"))),
        Field("falls", "Show the fall too", False, "check"))

    @staticmethod
    def bearing(azimuth: float) -> str:
        a = azimuth % 360
        ns = "N" if a <= 90 or a >= 270 else "S"
        turn = min(a, 360 - a) if ns == "N" else abs(180 - a)
        return f"{ns} {degrees(turn)} {'E' if a < 180 else 'W'}"

    def make(self, on, d):
        out, rows, whole = Made(), [], 0.0
        north = north_of(on.terrain)
        pts = [p[:2] for p in d["pts"]]
        high = on.heights(pts)
        for k, (a, b) in enumerate(zip(pts, pts[1:])):
            dx, dy, dz = b[0] - a[0], b[1] - a[1], high[k + 1] - high[k]
            long = math.hypot(dx, dy)
            if long < 1e-6:
                continue
            whole += long
            azimuth = (math.degrees(math.atan2(dx, dy)) - north) % 360
            said = (self.bearing(azimuth) if d["how"] == "bearing"
                    else "Az " + degrees(azimuth))
            text = f"{said}   {number(long)} m"
            if d["falls"]:
                text += "   " + localized(f"{dz / long:+.1%}")
            out.lines.append(shapes.on_ground(on, [a, b]))
            out.labels.append((text, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2,
                                      (high[k] + high[k + 1]) / 2 + 0.3)))
            rows.append([f"{k + 1}–{k + 2}", self.bearing(azimuth),
                         degrees(azimuth), number(long, 3),
                         number(math.hypot(long, dz), 3), number(dx, 3),
                         number(dy, 3), number(dz, 3),
                         number(dz / long * 100)])
        out.facts = [(tr("Length"), whole, "length")]
        if len(pts) > 2:
            out.facts.append((tr("From the first to the last"), math.dist(
                pts[0], pts[-1]), "length"))
        out.tables = [Table(tr("Bearings and Distances"), [
            tr("Side"), tr("Bearing"), tr("Azimuth"), tr("Distance (m)"),
            tr("On the slope (m)"), "ΔX", "ΔY", "ΔZ", tr("Fall (%)")],
            rows)]
        return out


@study
class Pinned(Study):
    key, name, icon = "issue", "Note on the Site", "text"
    about = ("Something to solve, pinned where it is: what, whose it is and "
             "until when; all of them in one table.")
    pick = "points"
    sees = True
    fields = (
        Field("what", "What it is", "", "text"),
        Field("state", "State", "open", "choice", (
            ("open", "Still open"), ("doing", "Being solved"),
            ("done", "Solved"))),
        Field("weight", "Importance", "normal", "choice", (
            ("low", "Slight"), ("normal", "Ordinary"), ("high", "Great"))),
        Field("who", "Whose it is", "", "text"),
        Field("until", "Until", "", "text"),
        Field("more", "Notes", "", "text"))

    def make(self, on, d):
        from core.site_studies import data, studies_of
        tone = {"open": (0.85, 0.20, 0.15), "doing": (0.95, 0.65, 0.10),
                "done": (0.30, 0.65, 0.30)}[d["state"]]
        out, solids = Made(), []
        for (x, y), z in zip([p[:2] for p in d["pts"]],
                             on.heights(d["pts"])):
            solids += [shapes.cylinder(x, y, z, z + 3.0, 0.05, 8),
                       shapes.box(x, y, z + 3.0, z + 3.8, 0.8, 0.8)]
            out.labels.append((d["what"] or tr("Note on the Site"),
                               (x, y, z + 3.9)))
        out.solids = [(np.concatenate(solids), shapes.paint("Note", tone))]
        states, weights = (dict(f.choices) for f in self.fields[1:3])
        rows = []
        for g in studies_of(on.terrain):
            if g.ext["study"]["kind"] == self.key:
                q = data(g)
                rows.append([g.name, q["what"], tr(states[q["state"]]),
                             tr(weights[q["weight"]]), q["who"], q["until"],
                             q["more"], number(q["pts"][0][0]),
                             number(q["pts"][0][1])])
        out.tables = [Table(tr("Notes on the Site"), [
            tr("Note"), tr("What it is"), tr("State"), tr("Importance"),
            tr("Whose it is"), tr("Until"), tr("Notes"), "X", "Y"], rows)]
        out.facts = [(tr("Notes still open"), str(sum(
            data(g)["state"] != "done" for g in studies_of(on.terrain)
            if g.ext["study"]["kind"] == self.key)), "info")]
        return out

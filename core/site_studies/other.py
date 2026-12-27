# SPDX-License-Identifier: GPL-3.0-or-later
"""Works of other trades on a terrain: railways, power lines, buried services,
radio, solar fields, open pits, soils and strips of influence."""
from __future__ import annotations

import math

import numpy as np
import shapely

from core import civil, site_weather
from core.bim_sheet import cubic, square
from core.i18n import tr
from core.site_studies import (Field, Made, Plot, Study, Table, north_of,
                               shapes, study)
from core.site_studies.road import (CUT, DESIGN, FILL, GROUND, number)
from core.site_studies.urban import bands_on, line_of
from core.site_studies.water import by_hand
from core.units import localized


# ---- Railway ---------------------------------------------------------------------

@study
class Railway(Study):
    key, name, icon = "railway", "Railway", "grid"
    sees = True
    about = ("A railway along a line: its bed laid in the ground, sleepers "
             "and rails, the cant of its bends, switches and clearance.")
    pick, from_road = "line", "corners"
    fields = (
        Field("gauge", "Gauge", "1000", "choice", (
            ("1000", "1000 mm (metre)"), ("1067", "1067 mm"),
            ("1435", "1435 mm (standard)"), ("1520", "1520 mm"),
            ("1600", "1600 mm (broad)"), ("1668", "1668 mm"),
            ("762", "762 mm (narrow)"))),
        Field("tracks", "Tracks", 1, "number", least=1, most=6),
        Field("apart", "Between tracks", 4.0, least=2.0,
              when=lambda d: d["tracks"] > 1),
        Field("speed", "Speed (km/h)", 60.0, "number", least=5, most=400),
        Field("radius", "Radius of the bends", 300.0, least=20.0),
        Field("ease", "Transition into each bend", 40.0),
        Field("cant", "Most cant (mm)", 100.0, "number", most=200),
        Field("smooth", "Vertical curves", 60.0),
        Field("rail", "Rail", "54E1", "choice", (
            ("49E1", "49E1"), ("54E1", "54E1"), ("60E1", "60E1"),
            ("115RE", "115RE"), ("136RE", "136RE"))),
        Field("sleeper", "Sleepers", "concrete", "choice", (
            ("concrete", "Concrete"), ("timber", "Wood"),
            ("steel", "Steel"))),
        Field("every", "One sleeper every", 0.6, least=0.3, most=2.0),
        Field("ballast", "Ballast under the sleepers", 0.3, least=0.05),
        Field("up", "Rails over the ground at the ends", 0.8, least=None),
        Field("cut", "Slope of the cut", 1.0, "percent", least=0.05),
        Field("fill", "Slope of the fill", 0.667, "percent", least=0.05),
        Field("switches", "Switches (station=1:n, −n to the left)", "",
              "text"),
        Field("gabarit", "Show the clearance", False, "check"))

    def road(self, key, d) -> dict:
        pts = [p[:2] for p in d["pts"]]
        pis = []
        for k, (x, y) in enumerate(pts):
            r = 0.0
            ls = 0.0
            if 0 < k < len(pts) - 1:
                (ax, ay), (cx, cy) = pts[k - 1], pts[k + 1]
                turn = abs(math.remainder(
                    math.atan2(cy - y, cx - x)
                    - math.atan2(y - ay, x - ax), math.tau))
                room = 0.48 * min(math.dist((ax, ay), (x, y)),
                                  math.dist((x, y), (cx, cy)))
                if turn > 1e-6:
                    half = math.tan(turn / 2)
                    r = min(d["radius"], room / half)
                    ls = min(d["ease"], 0.9 * r * turn)
                    if r * half + ls / 2 > room:      # neither fits whole
                        ls = min(ls, 0.5 * room)
                        r = min(r, 0.95 * (room - ls / 2) / half)
                        ls = min(ls, 0.9 * r * turn)
            # The cant that balances the speed there, as far as allowed.
            base = int(d["gauge"]) + 70
            even = base * (d["speed"] / 3.6) ** 2 / (9.81 * r) if r else 0
            pis.append({"x": x, "y": y, "r": r, "ls": ls, "tr": "clothoid",
                        "cant": round(min(even, d["cant"]))})
        road = {"pis": pis, "start": 0.0, "pvis": []}
        # Its levels: a little over the ground at the ends and the bends.
        made = civil.call("alignment", road=road)
        if not made["ok"]:
            for p in pis:
                p["ls"] = 0.0
            made = civil.call("alignment", road=road)
        got = civil.call("stationOf", road=road, at=pts)
        stas = [0.0, *(q["sta"] for q in got[1:-1] if q), made["length"]]
        spots = civil.call("pointAt", road=road, stas=stas)
        high = civil.call("heights", key=key, at=[p[:2] for p in spots])
        road["pvis"] = [{"sta": s, "z": z + d["up"], "L": 0.0} for s, z in
                        zip(stas, high) if z is not None]
        for a, b, c in zip(road["pvis"], road["pvis"][1:],
                           road["pvis"][2:]):
            b["L"] = min(d["smooth"], 0.9 * (b["sta"] - a["sta"]),
                         0.9 * (c["sta"] - b["sta"]))
        return road

    def worked(self, key, d, obstacles=()) -> dict:
        return civil.call(
            "railway", key=key, road=self.road(key, d), speed=d["speed"],
            cut=1 / d["cut"], fill=1 / d["fill"], rail={
                "gauge": int(d["gauge"]), "tracks": int(d["tracks"]),
                "centres": d["apart"], "rail": d["rail"], "sleeper": {
                    "material": d["sleeper"], "spacing": d["every"],
                    "length": max(int(d["gauge"]) / 1000 + 0.9, 1.6),
                    "width": 0.25, "depth": 0.2},
                "ballast": {"depth": d["ballast"], "shoulder": 0.35,
                            "slope": 1.5, "crib": 0.03}},
            turnouts=[{"name": f"{tr('Switch')} {k + 1}",
                       "station": float(where), "n": abs(n),
                       "side": "L" if n < 0 else "R"}
                      for k, (where, n) in enumerate(by_hand(
                          d["switches"]).items())
                      if where.replace(".", "").isdigit() and n],
            clearance={"outline": "shaped"} if d["gabarit"] else None,
            obstacles=list(obstacles))

    def dig(self, key, d):
        got = self.worked(key, {**d, "gabarit": False})
        if not got["ok"] or not got.get("region"):
            return None
        ring = [p[:2] for p in got["region"]]
        return [(shapely.make_valid(shapely.Polygon(ring)), got["points"],
                 got["breaklines"], shapes.gravel())]

    def make(self, on, d):
        from core.site_studies.urban import SunHours
        walls = [{"id": b["id"], "name": b["name"], "kind": "building",
                  "pts": [[*p, b["z0"] + 2.0] for p in
                          [*b["pts"], b["pts"][0]]]}
                 for b in SunHours.buildings(on)] if d["gabarit"] else []
        got = self.worked(on.bare, d, walls)
        if not got["ok"]:
            return Made(notes=got["problems"])
        out = Made(notes=[*got["problems"], *got["warnings"]])
        h, wide = got["head"]["h"] / 1000, got["head"]["head"] / 1000
        steel = shapes.steel()
        for rail in got["rails"]:
            p = np.array(rail)
            top = p + (0, 0, 0)
            out.flat.append((self.bar(top, wide, h), steel))
        for t in got["turnouts"]:
            if t["ok"]:
                for rail in t["rails"]:
                    out.flat.append((self.bar(np.array(rail) + (0, 0, 0.002),
                                              wide, h), steel))
        made = shapes.concrete() if d["sleeper"] == "concrete" else (
            steel if d["sleeper"] == "steel" else shapes.paint(
                "Wood", (0.42, 0.32, 0.22)))
        rows = []
        for a, b in got["sleepers"][:6000]:
            a, b = np.array(a), np.array(b)
            way = (b - a) / max(np.linalg.norm(b - a), 1e-9)
            across = np.array((-way[1], way[0], 0)) * 0.125
            c = [a - across, b - across, b + across, a + across]
            low = [q - (0, 0, 0.2) for q in c]
            rows += [(c[0], c[1], c[2]), (c[0], c[2], c[3])]
            for i in range(4):
                j = (i + 1) % 4
                rows += [(low[i], low[j], c[j]), (low[i], c[j], c[i])]
        if rows:
            out.flat.append((np.array(rows), made))
        q = got["quantities"]
        out.facts = [
            (tr("Length"), q["length"], "length"),
            (tr("Sleepers"), str(q["sleepers"]), "info"),
            (tr("Length of rail"), q["railLength"], "length"),
            (tr("Weight of the rails"), localized(
                f"{q['railLength'] * got['head']['kg'] / 1000:.1f} t"),
             "info"),
            (tr("Ballast"), cubic(q["ballast"]), "info"),
            (tr("Layer under the ballast"), cubic(q["sub"]), "info")]
        out.plots = [Plot(tr("Cant along the track"), tr("Station (m)"),
                          tr("Cant (mm)"), [
            (tr("Cant"), got["cant"], DESIGN, "area")])]
        out.tables = [Table(tr("Bends of the track"), [
            tr("Bend"), tr("Radius"), tr("Cant (mm)"),
            tr("In balance (mm)"), tr("Cant it lacks (mm)")], [[
                str(c["i"]), number(c["R"], 0), number(c["cant"], 0),
                number(c["eq"], 0), number(c["deficiency"], 0)]
                for c in got["curves"]])]
        there = [t for t in got["turnouts"] if t["ok"]]
        if there:
            out.tables.append(Table(tr("Switches"), [
                tr("Starts at"), tr("Ends at"), tr("Radius"),
                tr("Speed (km/h)")], [[
                    number(t["toe"], 1), number(t["end"], 1),
                    number(t["R"], 0), number(t["speed"], 0)]
                    for t in there]))
        if got["clear"]:
            c = got["clear"]
            out.notes += c["warnings"]
            for edge in (c["left"], c["right"]):
                out.lines.append(shapes.on_ground(on, edge, 0.1))
        return out

    @staticmethod
    def bar(top, wide: float, high: float) -> np.ndarray:
        """A rail as a bar under the line of its head."""
        way = np.gradient(top[:, :2], axis=0)
        way /= np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
        side = np.column_stack([-way[:, 1], way[:, 0],
                                np.zeros(len(top))]) * wide / 2
        low = (0, 0, high)
        return np.concatenate([
            shapes.between(top + side, top - side),
            shapes.between(top + side - low, top + side),
            shapes.between(top - side, top - side - low)])


# ---- Power lines -----------------------------------------------------------------------

@study
class PowerLine(Study):
    key, name, icon = "powerline", "Overhead Power Line", "conduit"
    about = ("Poles and wires over the ground: the sag of each span hot and "
             "in the wind, and how high the wires stay.")
    pick, from_road = "line", "corners"
    fields = (
        Field("wire", "Wire", "s-aluminium-steel-26-7-3-0-mm", "choice", (
            ("s-aluminium-steel-26-7-3-0-mm", "Aluminium and steel 26+7"),
            ("s-aluminium-steel-6-1-3-0-mm", "Aluminium and steel 6+1"),
            ("s-aluminium-19-3-0-mm", "Aluminium 19 wires"),
            ("s-aluminium-7-3-0-mm", "Aluminium 7 wires"),
            ("s-aluminium-alloy-19-3-15-mm", "Aluminium alloy 19 wires"),
            ("s-bundled-3x70-54", "Bundled low voltage 3 × 70"))),
        Field("wires", "Wires", 3, "number", least=1, most=6),
        Field("spread", "Between the wires", 0.7, least=0.0),
        Field("pole", "Height of the wires at the poles", 9.0, least=2.0),
        Field("span", "Poles at most every", 60.0, least=5.0),
        Field("clear", "Least height over the ground", 6.0),
        Field("pull", "Everyday pull (share of its strength)", 0.18,
              "percent", least=0.02, most=0.5),
        Field("hot", "Hottest wire (°C)", 75.0, "number", least=20,
              most=150),
        Field("wind", "Wind (Pa)", 570.0, "number"),
        Field("volts", "Voltage (kV)", 13.8, "number", least=0.1),
        Field("load", "Load at the end (kW)", 0.0, "number"),
        Field("pf", "Power factor", 0.92, "number", least=0.1, most=1.0,
              when=lambda d: d["load"] > 0))

    def poles(self, d) -> list:
        """The places of the poles: the points drawn and those between."""
        pts, out = [p[:2] for p in d["pts"]], []
        for a, b in zip(pts, pts[1:]):
            n = max(1, math.ceil(math.dist(a, b) / d["span"] - 1e-6))
            out += [[a[0] + (b[0] - a[0]) * k / n,
                     a[1] + (b[1] - a[1]) * k / n] for k in range(n)]
        return [*out, list(pts[-1])]

    def make(self, on, d):
        poles = self.poles(d)
        ground = on.heights(poles)
        tops = [z + d["pole"] for z in ground]
        wire = next(w for w in civil.call("conductors")
                    if w["key"] == d["wire"])
        spans = [{"L": math.dist(a, b), "dz": q - p} for a, b, p, q in zip(
            poles, poles[1:], tops, tops[1:])]
        got = civil.call("wires", conductor=wire, spans=spans, hot=d["hot"],
                         wind=d["wind"], pct=d["pull"] * 100)
        if not got["ok"]:
            return Made(notes=[tr("The wires cannot be worked out")])
        out = Made()
        metal = shapes.paint("Wire", (0.25, 0.27, 0.30))
        arm = d["spread"] * (int(d["wires"]) - 1)
        wood = shapes.concrete()
        for k, ((x, y), low, top) in enumerate(zip(poles, ground, tops)):
            before = poles[max(k - 1, 0)]
            after = poles[min(k + 1, len(poles) - 1)]
            way = math.atan2(after[1] - before[1], after[0] - before[0])
            out.flat.append((shapes.cylinder(x, y, low, top, 0.14, 8, 0.09),
                             wood))
            if arm:
                out.flat.append((shapes.box(x, y, top - 0.12, top, 0.1,
                                            arm + 0.3, way), wood))
        hot, rows, worst = got["cases"]["hot"], [], None
        profile, wires, far = [], [], 0.0
        for k, (a, b) in enumerate(zip(poles, poles[1:])):
            long = spans[k]["L"]
            ux, uy = (b[0] - a[0]) / long, (b[1] - a[1]) / long
            line = np.array(got["cases"]["ed"]["spans"][k]["line"])
            for n in range(int(d["wires"])):
                off = (n - (int(d["wires"]) - 1) / 2) * d["spread"]
                out.flat.append((shapes.tube(np.column_stack([
                    a[0] + ux * line[:, 0] - uy * off,
                    a[1] + uy * line[:, 0] + ux * off,
                    tops[k] + line[:, 1]]), 0.02, 4), metal))
            low = np.array(hot["spans"][k]["line"])
            under = np.array(on.heights([
                (a[0] + ux * s, a[1] + uy * s) for s in low[:, 0]]))
            room = float((tops[k] + low[:, 1] - under).min())
            worst = room if worst is None else min(worst, room)
            wires += [[far + s, tops[k] + z] for s, z in low]
            profile += [[far + s, z] for s, z in zip(low[:, 0], under)]
            far += long
            rows.append([f"{k + 1}", number(long), number(
                got["cases"]["ed"]["spans"][k]["sag"]), number(
                    hot["spans"][k]["sag"]), number(room)])
            if room < d["clear"] - 1e-6:
                out.notes.append(tr("Span {n}: the wires come to {high} of "
                                    "the ground", n=k + 1,
                                    high=localized(f"{room:.2f} m")))
        cases = got["cases"].values()
        out.facts = [
            (tr("Length"), far, "length"),
            (tr("Poles"), str(len(poles)), "info"),
            (tr("Lowest the wires come"), worst, "length"),
            (tr("Strongest pull"), localized("{:.1f} kN".format(max(
                c["Tmax"] for c in cases) / 1000)), "info")]
        if d["load"] > 0:
            r, x = wire["r20_ohm_km"], wire.get("x_ohm_km") or 0.35
            amps = d["load"] / (math.sqrt(3) * d["volts"] * d["pf"])
            drop = math.sqrt(3) * amps * far / 1000 * (
                r * d["pf"] + x * math.sqrt(1 - d["pf"] ** 2))
            share = drop / (d["volts"] * 1000)
            out.facts += [(tr("Current"), localized(f"{amps:.1f} A"),
                           "info"), (tr("Voltage lost"), share, "percent")]
            if share > 0.05:
                out.notes.append(tr("The voltage lost is over 5 %"))
        out.plots = [Plot(tr("Profile of the line"), tr("Distance (m)"),
                          tr("Level (m)"), [
            (tr("Ground"), profile, GROUND, "line"),
            (tr("Hot wires"), wires, DESIGN, "line"),
            (tr("Least height"), [[s, z + d["clear"]] for s, z in profile],
             CUT, "dash")])]
        out.tables = [
            Table(tr("Spans"), [tr("Span"), tr("Length (m)"),
                                tr("Sag, everyday (m)"), tr("Sag, hot (m)"),
                                tr("Over the ground (m)")], rows),
            Table(tr("Pull of each wire"), [
                tr("When"), tr("Pull along the ground (kN)"),
                tr("Strongest (kN)"), tr("Of its strength (%)")], [[
                    c["name"], number(c["H"] / 1000), number(
                        c["Tmax"] / 1000), number(c["pct"], 1)]
                    for c in cases]),
            Table(tr("Stringing"), [tr("Temperature (°C)"), tr("Pull (kN)"),
                                    *(tr("Sag {n} (m)", n=k + 1) for k in
                                      range(min(len(spans), 8)))], [[
                number(s["temp"], 0), number(s["H"] / 1000), *(
                    number(v) for v in s["sags"][:8])]
                for s in got["stringing"]])]
        return out


# ---- Buried services ----------------------------------------------------------------------------

SERVICES = {"water": ("Water", (0.10, 0.45, 0.80)),
            "sewer": ("Sewer", (0.55, 0.36, 0.20)),
            "storm": ("Storm drain", (0.20, 0.60, 0.70)),
            "gas": ("Gas", (0.90, 0.70, 0.10)),
            "power": ("Power", (0.80, 0.16, 0.14)),
            "telecom": ("Telecommunications", (0.55, 0.30, 0.70))}


@study
class Service(Study):
    key, name, icon = "service", "Buried Service", "trench"
    sees = True
    about = ("A pipe or a cable under the ground: its trench, the earth it "
             "moves and how close it passes to the others.")
    pick, from_road = "line", "line"
    fields = (
        Field("service", "What it carries", "power", "choice", tuple(
            (k, v[0]) for k, v in SERVICES.items())),
        Field("size", "Diameter (mm)", 100, "number", least=5),
        Field("deep", "Earth over it", 0.8, least=0.0),
        Field("room", "Room at each side in the trench", 0.15),
        Field("bed", "Sand under it", 0.1),
        Field("side", "Sides of the trench lean by (m per m)", 0.0,
              "number", most=3.0),
        Field("clear", "Least room between two", 0.3),
        Field("budget", "Loss the light may have (dB)", 20.0, "number",
              when=lambda d: d["service"] == "telecom"))

    def run(self, d) -> dict:
        return {"service": d["service"], "name": "", "pts": [
            p[:2] for p in d["pts"]], "size": d["size"], "depth": d["deep"]}

    def make(self, on, d):
        from core.site_studies import data, studies_of
        others, names = [], []
        for g in studies_of(on.terrain):
            m = data(g)
            if m["kind"] == self.key and m["pts"] != d["pts"]:
                others.append(self.run(m))
                names.append(g.name)
        line = line_of(on, d)
        got = civil.call("service", key=on.key, run={**self.run(d),
                                                     "pts": line},
                         others=others, clear=d["clear"], bedding=d["bed"],
                         room=d["room"], slope=d["side"])
        words, tone = SERVICES[d["service"]]
        paint, r = shapes.paint(words, tone), d["size"] / 2000
        p = np.array(shapes.on_ground(on, line, 0.05))
        out = Made(flat=[(shapes.band(p, 0.3), paint),
                         (shapes.tube(p - (0, 0, 0.05 + d["deep"] + r), r,
                                      8), paint)])
        middle = p[len(p) // 2]
        out.labels = [(tr(words), tuple(middle))]
        t = got["trench"]
        out.facts = [(tr("Length"), got["length"], "length"),
                     (tr("Width of the trench"), t["width"], "length"),
                     (tr("Depth of the trench"), t["depthToInvert"],
                      "length"),
                     (tr("Earth dug"), cubic(t["volume"]), "info")]
        if d["service"] == "telecom":
            f = civil.call("fibre", pts=line, alpha=0.35,
                           budget=d["budget"])
            out.facts += [(tr("Cable, with its slack"), f["cable"],
                           "length"), (tr("Light lost"), localized(
                               f"{f['loss']:.1f} dB"), "info")]
            if f["headroom"] is not None and f["headroom"] < 0:
                out.notes.append(tr("More light is lost than it may"))
        rows = []
        for c in got["crossings"]:
            bad = c["clear"] is not None and c["clear"] < d["clear"]
            rows.append([names[c["other"]], number(c["x"]), number(c["y"]),
                         number(c["clear"]), tr("Not approved") if bad
                         else tr("Approved")])
            z, = on.heights([(c["x"], c["y"])])
            out.flat.append((shapes.flat(shapely.Point(
                c["x"], c["y"]).buffer(0.6), z + 0.08), shapes.paint(
                    "Crossing", (0.80, 0.16, 0.14) if bad
                    else (0.16, 0.55, 0.25))))
            if bad:
                out.notes.append(tr("It passes too close to {name}",
                                    name=names[c["other"]]))
        if rows:
            out.tables = [Table(tr("What it crosses"), [
                tr("With"), "X", "Y", tr("Room between them (m)"),
                tr("Result")], rows)]
        return out


# ---- Radio --------------------------------------------------------------------------------------

RADIO = (Field("f", "Frequency (GHz)", 5.8, "number", least=0.03, most=100),
         Field("power", "Power sent (dBm)", 25.0, "number", least=None),
         Field("gain", "Gain of each antenna (dBi)", 23.0, "number",
               least=None),
         Field("ear", "Weakest signal heard (dBm)", -80.0, "number",
               least=None))


@study
class RadioLink(Study):
    key, name, icon = "radiolink", "Radio Link", "data-outlet"
    about = ("Whether two antennas see each other over the ground, the room "
             "their beam needs and the signal that arrives.")
    pick = "two"
    fields = (Field("a", "Height of the first antenna", 15.0, least=0.5),
              Field("b", "Height of the second antenna", 15.0, least=0.5),
              Field("trees", "Trees and buildings on the way", 0.0), *RADIO)

    def make(self, on, d):
        a, b = d["pts"][0][:2], d["pts"][1][:2]
        long = math.dist(a, b)
        n = min(200, max(20, int(long / 5)))
        spots = [[a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n]
                 for k in range(n + 1)]
        high = on.heights(spots)
        got = civil.call("link", line=[[long * k / n, z] for k, z in
                                       enumerate(high)], hA=d["a"],
                         hB=d["b"], f=d["f"], clutter=d["trees"],
                         power=d["power"], gain=d["gain"],
                         sensitivity=d["ear"])
        out = Made()
        for (x, y), z, h in ((a, high[0], d["a"]), (b, high[-1], d["b"])):
            out.flat.append((shapes.cylinder(x, y, z, z + h, 0.15, 6, 0.08),
                             shapes.steel()))
            out.flat.append((shapes.cylinder(x, y, z + h - 0.4, z + h + 0.4,
                                             0.3, 10), shapes.white()))
        beam = np.array([[*a, high[0] + d["a"]], [*b, high[-1] + d["b"]]])
        good = got["clear"] and got["budget"]["margin"] > 0
        out.flat.append((shapes.tube(beam, 0.08, 6), shapes.paint(
            "Radio beam", (0.16, 0.55, 0.25) if good else (0.80, 0.16, 0.14),
            opacity=0.7)))
        m, budget = got["min"], got["budget"]
        out.facts = [
            (tr("Length"), long, "length"),
            (tr("They see each other"), tr("Yes") if got["clear"]
             else tr("No"), "info"),
            (tr("Tightest room of the beam"), localized(
                f"{m['ratio'] * 100:.0f} %"), "info"),
            (tr("Signal that arrives"), localized(
                f"{budget['pr']:.1f} dBm"), "info"),
            (tr("To spare"), localized(f"{budget['margin']:.1f} dB"),
             "info"),
            (tr("Seconds a year without it"), number(
                got["outage"]["secondsPerYear"], 1), "info")]
        s = got["samples"]
        out.plots = [Plot(tr("Beam over the ground"), tr("Distance (m)"),
                          tr("Level (m)"), [
            (tr("Ground"), [[x, z] for x, z in zip(
                [q[0] for q in s], high)], GROUND, "line"),
            (tr("Radio beam"), [[q[0], q[1]] for q in s], DESIGN, "line"),
            (tr("Room it needs"), [[q[0], q[1] - 0.6 * q[3]] for q in s],
             FILL, "dash")])]
        if not got["clear"]:
            out.notes.append(tr(
                "The ground is in the way: the first antenna at {high} "
                "would clear it", high=localized(f"{got['need']:.1f} m"))
                if got["need"] else tr("The ground is in the way"))
        if budget["margin"] <= 0:
            out.notes.append(tr("The signal that arrives is too weak"))
        return out


@study
class RadioCover(Study):
    key, name, icon = "radiocover", "Radio Coverage", "communications-plan"
    about = ("Where the signal of a mast arrives over the terrain, hills and "
             "all.")
    pick = "points"
    fields = (Field("high", "Height of the antenna", 20.0, least=0.5),
              Field("reach", "As far as", 200.0, least=5.0),
              Field("fine", "Squares across", 40, "number", least=10,
                    most=80), *RADIO)

    def make(self, on, d):
        at = d["pts"][0][:2]
        got = civil.call(
            "covered", key=on.key, at=at, height=d["high"], f=d["f"],
            power=d["power"], gain=d["gain"], sensitivity=d["ear"],
            radius=d["reach"], step=2 * d["reach"] / d["fine"])
        power = np.array([np.nan if p is None else p for p in got["power"]],
                         float).reshape(got["ny"], got["nx"])
        out, step, rows = Made(), got["step"], []
        bands = ((d["ear"], d["ear"] + 10, (0.95, 0.62, 0.25)),
                 (d["ear"] + 10, d["ear"] + 25, (0.96, 0.90, 0.45)),
                 (d["ear"] + 25, 1e9, (0.45, 0.75, 0.40)))
        for (low, high, tone), words in zip(bands, (
                tr("Weak"), tr("Good"), tr("Strong"))):
            cells = [shapely.box(
                got["x0"] + (i - 0.5) * step, got["y0"] + (j - 0.5) * step,
                got["x0"] + (i + 0.5) * step, got["y0"] + (j + 0.5) * step)
                for j, i in zip(*np.nonzero((power >= low)
                                            & (power < high)))]
            rows.append([words, number(len(cells) * step * step, 0)])
            if cells:
                out.flat.append((shapes.draped(on, shapely.intersection(
                    shapely.union_all(cells), on.outline), 0.04),
                    shapes.paint(words, tone, opacity=0.55)))
        z, = on.heights([at])
        out.flat.append((shapes.cylinder(*at, z, z + d["high"], 0.4, 6, 0.1),
                         shapes.steel()))
        out.facts = [(tr("Covered"), got["covered"], "percent")]
        out.tables = [Table(tr("Radio Coverage"), [
            tr("Signal"), tr("Area (m²)")], rows)]
        return out


# ---- Solar fields ------------------------------------------------------------------------------------

@study
class SolarField(Study):
    sees = north = True
    key, name, icon = "solarfield", "Solar Field", "array"
    about = ("Tables of solar panels over a field, each row as close as its "
             "winter shadow allows on that ground: how much power fits.")
    pick = "area"
    fields = (
        Field("lat", "Latitude", -23.55, "number", least=-66, most=66),
        Field("lon", "Longitude", -46.63, "number", least=-180, most=180),
        Field("tilt", "Tilt of the panels", 22.0, "angle", most=60),
        Field("row", "Panels across a table", 12, "number", least=1,
              most=60),
        Field("stack", "Panels up a table", 2, "number", least=1, most=6),
        Field("watts", "Power of a panel (W)", 550.0, "number", least=50),
        Field("long", "Length of a panel", 2.28, least=0.3),
        Field("wide", "Width of a panel", 1.13, least=0.3),
        Field("back", "From the outline", 3.0),
        Field("steep", "Steepest ground (degrees)", 15.0, "number", least=1,
              most=45),
        Field("hours", "Hours free of shade around noon", 2.0, "number",
              most=4),
        Field("inverter", "Power of each inverter (kW, 0: none)", 0.0,
              "number"),
        Field("volts", "Highest voltage of the inverter (V)", 1100.0,
              "number", least=100, when=lambda d: d["inverter"] > 0),
        Field("coldest", "Coldest morning (°C)", 0.0, "number", least=-50,
              most=40, when=lambda d: d["inverter"] > 0),
        Field("yield", "Energy a year of each kWp, with no weather file "
              "(kWh)", 1500.0, "number"))

    def start(self, on, d):
        datum = getattr(on.scene, "georef", None)
        lat, lon = (getattr(datum, k, None) for k in ("lat", "lon"))
        if lat is None or lon is None:
            return d
        return {**d, "lat": round(lat, 4), "lon": round(lon, 4),
                "tilt": float(max(10, round(abs(lat))))}

    def make(self, on, d):
        north = math.radians(north_of(on.terrain))
        got = civil.call("solar", key=on.key, pts=[p[:2] for p in d["pts"]],
                         site={"lat": d["lat"], "lon": d["lon"], "north": [
                             math.sin(north), math.cos(north)]}, opts={
            "tilt": d["tilt"], "perRow": int(d["row"]),
            "stack": int(d["stack"]), "setback": d["back"],
            "maxSlope": d["steep"], "hours": d["hours"], "module": {
                "id": "own", "name": "own", "wp": d["watts"], "voc": 49.5,
                "vmp": 41.0, "isc": 13.9, "imp": 13.2, "noct": 45,
                "lengthMm": d["long"] * 1000, "widthMm": d["wide"] * 1000}})
        if not got["ok"]:
            return Made(notes=[tr("No table fits there")])
        out, tops, legs = Made(), [], []
        for t in got["tables"]:
            a, b, c, e = np.array(t["corners"], float)
            down = (0, 0, 0.05)
            tops += [(a, b, c), (a, c, e), (a - down, c - down, b - down),
                     (a - down, e - down, c - down)]
            spots = [a * 0.8 + b * 0.2, a * 0.2 + b * 0.8,
                     e * 0.8 + c * 0.2, e * 0.2 + c * 0.8]
            for p, z in zip(spots, on.heights(spots)):
                legs.append(shapes.box(p[0], p[1], z, p[2], 0.1, 0.1))
        if not tops:
            return Made(notes=[tr("No table fits there")])
        out.solids = [(np.array(tops), shapes.paint(
            "Solar panel", (0.08, 0.13, 0.28)))]
        out.flat = [(np.concatenate(legs), shapes.steel())]
        lot = shapely.make_valid(shapely.Polygon([p[:2] for p in d["pts"]]))
        year = site_weather.of(on.terrain)
        gives = (site_weather.energy(year, d["tilt"], (
            0.0 if d["lat"] < 0 else 180.0) + math.degrees(north)) if year else
                 {"total": d["yield"]})
        out.facts = [
            (tr("Tables"), str(len(got["tables"])), "info"),
            (tr("Panels"), str(got["modules"]), "info"),
            (tr("Power"), localized(f"{got['kwp']:.1f} kWp"), "info"),
            (tr("Energy a year"), localized(
                f"{got['kwp'] * gives['total'] / 1000:.1f} MWh"), "info"),
            (tr("Area"), square(lot.area), "info"),
            (tr("From row to row, on average"), (got["pitch"] or {}).get(
                "mean"), "length"),
            (tr("Longest pile"), max(t["pile"] for t in got["tables"]),
             "length")]
        s = got["skipped"]
        out.tables = [Table(tr("Places left without a table"), [
            tr("Why"), tr("How many")], [
            [tr("The ground is too steep"), str(s.get("steep", 0))],
            [tr("The piles would be too long"), str(s.get("pile", 0))],
            [tr("Outside the outline"), str(s.get("outside", 0))]])]
        if d["inverter"] > 0:
            self.wired(got, d, out)
        if year:
            out.plots = [Plot(tr("Energy month by month"), tr("Month"),
                              "kWh", [(tr("Energy"), [[m, v * got["kwp"]]
                                       for m, v in enumerate(
                                  gives["months"], 1)], DESIGN, "bars")])]
        return out


    def wired(self, got, d, out) -> None:
        """The panels in series on their inverters."""
        many = max(1, math.ceil(got["kwp"] / 1.25 / d["inverter"]))
        s = civil.call(
            "strings", modules=got["modules"], inverters=many, module={
                "wp": d["watts"], "voc": 49.5, "vmp": 41.0, "isc": 13.9,
                "imp": 13.2, "betaVoc": -0.0025, "betaVmp": -0.0034},
            inverter={"pacKw": d["inverter"], "vdcMax": d["volts"],
                      "mpptMin": d["volts"] * 0.18,
                      "mpptMax": d["volts"] * 0.95, "idcMax": 0,
                      "mppts": 1}, tMin=d["coldest"], tHot=70,
            vSys=max(d["volts"], 1000))
        if not s.get("n"):
            out.notes.append(tr("The voltage of the inverter is too low for "
                                "one panel"))
            return
        out.tables.append(Table(tr("Panels and inverters"), [
            tr("What it is"), tr("Value")], [
            [tr("Inverters"), str(many)],
            [tr("Panels in series"), str(s["n"])],
            [tr("Rows in series"), str(s["count"])],
            [tr("Panels left over"), str(s["leftover"])],
            [tr("Voltage on the coldest morning (V)"),
             number(s["vocString"], 0)],
            [tr("Panels over inverters (kWp/kW)"), number(s["dcac"])]]))


# ---- Open pits ---------------------------------------------------------------------------------------------

@study
class OpenPit(Study):
    key, name, icon = "pit", "Open Pit", "shaft"
    about = ("A pit dug in benches from its rim, with the road down its "
             "walls: how much comes out and how steep it is as a whole.")
    pick = "area"
    fields = (
        Field("benches", "Benches", 3, "number", least=1, most=40),
        Field("high", "Height of each bench", 5.0, least=0.5),
        Field("face", "Angle of each face", 70.0, "angle", least=10.0,
              most=89.0),
        Field("berm", "Width of each berm", 4.0),
        Field("level", "Level of the rim", 0.0, least=None),
        Field("weight", "Weight of the rock (t/m³)", 2.6, "number",
              least=0.5),
        Field("swell", "It grows when loose", 0.35, "percent", most=2.0),
        Field("road", "Width of the road down (0: none)", 6.0),
        Field("grade", "Slope of the road", 0.10, "percent", least=0.01,
              most=0.3))

    def start(self, on, d):
        return {**d, "level": round(min(on.heights(
            shapes.dense(d["pts"], 2.0, True))), 2)}

    def rings(self, d) -> list:
        """``[(top outline, foot outline, top level, foot level)]``."""
        now = shapely.make_valid(shapely.Polygon([p[:2] for p in d["pts"]]))
        inward = d["high"] / math.tan(math.radians(d["face"]))
        out, z = [], d["level"]
        for _k in range(int(d["benches"])):
            now = max(shapely.get_parts(now), key=lambda p: p.area)
            foot = now.buffer(-inward, join_style="mitre")
            if foot.is_empty or foot.area < 1.0:
                break
            foot = max(shapely.get_parts(foot), key=lambda p: p.area)
            out.append((now, foot, z, z - d["high"]))
            z -= d["high"]
            now = foot.buffer(-d["berm"], join_style="mitre")
            if now.is_empty or now.area < 1.0:
                break
        return out

    def dig(self, key, d):
        rings = self.rings(d)
        if not rings:
            return None
        rim = rings[0][0]
        lines = []
        for k, (top, foot, high, low) in enumerate(rings):
            # (the rim is where the ground is; under it, the face)
            if k:
                lines.append([(x, y, high) for x, y in shapely.segmentize(
                    top.exterior, 4.0).coords])
            lines.append([(x, y, low) for x, y in shapely.segmentize(
                foot.exterior, 4.0).coords])
        return [(rim, [], lines, shapes.paint("Rock", (0.62, 0.56, 0.48)))]

    def make(self, on, d):
        rings = self.rings(d)
        if not rings:
            return Made(lines=[shapes.on_ground(on, d["pts"], closed=True)],
                        notes=[tr("There is no room for a bench: make it "
                                  "steeper, lower or the outline larger")])
        if not shapely.covers(on.outline.buffer(0.01), rings[0][0]):
            return Made(lines=[shapes.on_ground(on, d["pts"], closed=True)],
                        notes=[tr("The pit goes past the edge of the "
                                  "terrain")])
        out, rows, whole = Made(), [], 0.0
        ground = on.heights(shapes.dense(d["pts"], 3.0, True), bare=True)
        cap = rings[0][0].area * max(float(np.mean(ground)) - d["level"],
                                     0.0)
        for k, (top, foot, high, low) in enumerate(rings):
            much = (high - low) / 3 * (top.area + foot.area + math.sqrt(
                top.area * foot.area))
            whole += much
            rows.append([str(k + 1), number(high), number(low),
                         number(top.area, 0), number(much, 0),
                         number(much * d["weight"], 0)])
        whole += cap
        deep = d["level"] - rings[-1][3]
        reach = rings[0][0].boundary.distance(rings[-1][1])
        slope = math.atan2(deep, max(reach, 1e-6))
        out.facts = [
            (tr("Depth"), deep, "length"),
            (tr("Rock that comes out"), cubic(whole), "info"),
            (tr("Weight"), localized(f"{whole * d['weight']:.0f} t"),
             "info"), (tr("Loose, in the trucks"), cubic(
                 whole * (1 + d["swell"])), "info"),
            (tr("Slope of the whole wall"), math.degrees(slope), "angle"),
            (tr("Area of the bottom"), square(rings[-1][1].area), "info")]
        if len(rings) < int(d["benches"]):
            out.notes.append(tr("Only {n} benches fit", n=len(rings)))
        if d["road"] > 0:
            got = civil.call(
                "haulRoad", benches=[[list(p) for p in top.exterior.coords[
                    :-1]] for top, _f, _h, _l in rings], height=d["high"],
                grade=d["grade"], width=d["road"], floor=rings[-1][3],
                cell=max(d["road"] / 4, math.sqrt(rings[0][0].area) / 60))
            if len(got["pts"]) > 1:
                p = np.array(got["pts"])
                out.flat.append((shapes.band(p, d["road"], 0.1),
                                 shapes.gravel()))
                out.facts += [
                    (tr("Length of the road"), got["length"], "length"),
                    (tr("Slope of the wall with it"), math.degrees(
                        civil.call("wallWithRoad", slope=slope,
                                   height=d["high"], width=d["road"])),
                     "angle")]
                said = {"wraps": tr("The road goes round a bench more than "
                                    "once"),
                        "ring-narrow": tr("A berm is narrower than the "
                                          "road"),
                        "floor-narrow": tr("The bottom is narrower than the "
                                           "road")}
                out.notes += [said[f] for f in got["flags"] if f in said]
        out.tables = [Table(tr("Benches"), [
            tr("Pit bench"), tr("Top (m)"), tr("Bottom (m)"), tr("Area (m²)"),
            tr("Volume (m³)"), tr("Weight (t)")], rows)]
        return out


# ---- Soils -----------------------------------------------------------------------------------------------------

SOIL_TONES = ((0.76, 0.66, 0.48), (0.62, 0.48, 0.34), (0.55, 0.60, 0.62),
              (0.80, 0.55, 0.38), (0.45, 0.42, 0.40), (0.70, 0.72, 0.55))


def soils_of(text: str) -> list:
    """The soils under a point, a line each: ``to; name; weight; cohesion;
    friction``."""
    from views.road_plot import typed_number
    out, top = [], 0.0
    for line in str(text).splitlines():
        cells = [c.strip() for c in line.split(";")]
        low = typed_number(cells[0]) if cells and cells[0] else None
        if low is None or low <= top or len(cells) < 2:
            continue
        rest = [typed_number(c) if c else None for c in cells[2:5]]
        rest += [None] * (3 - len(rest))
        out.append({"from": top, "to": low, "name": cells[1],
                    "gamma": rest[0] or 18.0, "c": rest[1] or 0.0,
                    "phi": rest[2] or 0.0})
        top = low
    return out


def in_words(d: dict) -> dict:
    """The soils it starts with, called as they are here."""
    rows = [line.split(";") for line in d["soils"].splitlines()]
    return {**d, "soils": "\n".join("; ".join(
        tr(c.strip()) if k == 1 else c.strip() for k, c in enumerate(row))
        for row in rows)}


SOILS = Field("soils", "Soils from the top (to; name; kN/m³; kPa; degrees)",
              "2; Made ground; 17; 5; 25\n6; Clay; 18; 15; 22\n"
              "15; Residual soil; 19; 25; 30", "lines")


@study
class Borings(Study):
    key, name, icon = "borings", "Borings", "draw-point"
    about = ("Holes drilled in the ground with the soils they went through, "
             "and the profile of the soils between them.")
    pick = "points"
    fields = (SOILS,
              Field("water", "Water at (0: none)", 4.0),
              Field("other", "Other depths by hole (F2=1.2: 20 % deeper)",
                    "", "text"))

    def start(self, on, d):
        return in_words(d)

    def make(self, on, d):
        soils = soils_of(d["soils"])
        if not soils:
            return Made(notes=[tr("Type the soils, a line each: 2; Clay; "
                                  "18; 15; 22")])
        spots = [p[:2] for p in d["pts"]]
        high, share = on.heights(spots, bare=True), by_hand(d["other"])
        out, holes = Made(), []
        for k, ((x, y), z) in enumerate(zip(spots, high)):
            name = f"F{k + 1}"
            times = share.get(name, 1.0)
            holes.append({"name": name, "x": x, "y": y, "z": z,
                          "water": d["water"] * times or None, "layers": [
                {"from": s["from"] * times, "to": s["to"] * times,
                 "unit": s["name"], "soil": "CL"} for s in soils]})
            for n, s in enumerate(soils):
                out.solids.append((shapes.cylinder(
                    x, y, z - s["to"] * times, z - s["from"] * times, 0.25,
                    10), shapes.paint(s["name"], SOIL_TONES[n % 6])))
            out.solids.append((shapes.cylinder(x, y, z, z + 0.5, 0.05, 6),
                               shapes.steel()))
            out.labels.append((name, (x, y, z + 0.5)))
        out.facts = [(tr("Holes"), str(len(holes)), "info"),
                     (tr("Drilled"), sum(h["layers"][-1]["to"]
                                         for h in holes), "length")]
        out.tables = [Table(tr("Soils"), [
            tr("Hole"), tr("Soil"), tr("From (m)"), tr("To (m)"),
            tr("Top (m)"), tr("Bottom (m)")], [[
                h["name"], q["unit"], number(q["from"]), number(q["to"]),
                number(h["z"] - q["from"]), number(h["z"] - q["to"])]
                for h in holes for q in h["layers"]])]
        if len(holes) > 1:
            got = civil.call("strata", borings=holes, line=spots, width=1e9)
            tones = ["#%02x%02x%02x" % tuple(int(c * 255) for c in t)
                     for t in SOIL_TONES]
            series = [(tr("Ground"), got["ground"], GROUND, "line")]
            for n, s in enumerate(got["strata"]):
                low = {}
                for ring in s["polygons"]:
                    for sta, z in ring:
                        low[round(sta, 3)] = min(low.get(round(sta, 3), 1e9),
                                                 z)
                series.append((s["unit"], [[k, low[k]] for k in sorted(low)],
                               tones[n % 6], "line"))
            if got["water"]:
                series.append((tr("Water"), got["water"], FILL, "dash"))
            out.plots = [Plot(tr("Profile of the soils"),
                              tr("Distance (m)"), tr("Level (m)"), series)]
        return out


@study
class SlopeSafety(Study):
    key, name, icon = "slopesafety", "Safety of a Slope", "spot-slope"
    about = ("Whether a slope would slide, by the slices of Bishop: the "
             "circle it would go down on and how far from it it is.")
    pick = "two"
    fields = (SOILS,
              Field("water", "Water under the ground at (0: none)", 0.0),
              Field("quake", "Share of its weight sideways (earthquake)",
                    0.0, "number", most=0.5),
              Field("wanted", "Safety asked", 1.5, "number", least=1.0))

    def start(self, on, d):
        return in_words(d)

    def make(self, on, d):
        soils = soils_of(d["soils"])
        a, b = d["pts"][0][:2], d["pts"][1][:2]
        got = civil.call("cross", key=on.bare, built=on.key, a=a, b=b)
        ground = [q for run in got["design"] for q in run]
        if not soils or len(ground) < 2:
            return Made(notes=[tr("Type the soils, a line each: 2; Clay; "
                                  "18; 15; 22")])
        line = shapely.simplify(shapely.LineString(ground), 0.03)
        pts = [list(p) for p in line.coords]
        deep = soils[-1]["to"]
        from core.site_studies.slices import worst
        water = ([[x, z - d["water"]] for x, z in pts] if d["water"] > 0
                 else None)
        floor = min(z for _x, z in pts) - deep
        r = worst(pts, soils, floor, water, d["quake"])
        out = Made(lines=[shapes.on_ground(on, [a, b])])
        if r is None or not math.isfinite(r["fs"]):
            out.notes.append(tr("No circle goes through it: it is almost "
                                "level"))
            return out
        xc, zc, radius = r["circle"]
        arc = [[x, zc - math.sqrt(max(radius ** 2 - (x - xc) ** 2, 0))]
               for x in np.linspace(r["xl"], r["xr"], 40).tolist()]
        long = math.dist(a, b)
        out.lines.append([(a[0] + (b[0] - a[0]) * x / long,
                           a[1] + (b[1] - a[1]) * x / long, z)
                          for x, z in arc])
        good = r["fs"] >= d["wanted"]
        out.facts = [
            (tr("Safety (Bishop)"), number(r["fs"]), "info"),
            (tr("Safety (ordinary slices)"), number(r["ordinary"]), "info"),
            (tr("Result"), tr("Approved") if good else tr("Not approved"),
             "info"),
            (tr("Deepest it would slide"), float(max(
                np.interp(x, *zip(*pts)) - z for x, z in arc)), "length")]
        if not good:
            out.notes.append(tr("The slope is less safe than asked: make it "
                                "gentler, lower or drain it"))
        out.plots = [Plot(tr("Safety of a Slope"), tr("Distance (m)"),
                          tr("Level (m)"), [
            (tr("Ground"), pts, GROUND, "line"),
            (tr("Where it would slide"), arc, CUT, "line"),
            *((s["name"], [[x, z - s["from"]] for x, z in pts], "#a08a60",
               "dash") for s in soils[1:])], same=True)]
        return out


@study
class Settlement(Study):
    key, name, icon = "settlement", "Settlement of a Footing", "footing"
    about = ("How much a loaded footing goes down on the soils under it, at "
             "once and with the years.")
    pick = "two"
    fields = (
        Field("load", "Load (kPa)", 150.0, "number", least=1.0),
        Field("deep", "Depth of the footing", 1.0),
        Field("soils", "Soils (to; name; kN/m³; E in kPa, or Cc/e0)",
              "2; Sand; 18; 20000\n8; Clay; 17; 0.3/0.9\n"
              "15; Residual soil; 19; 40000", "lines"),
        Field("water", "Water at (0: none)", 2.0),
        Field("cv", "Speed of the clay cv (m²/year)", 2.0, "number",
              least=0.01),
        Field("years", "Years seen", 10.0, "number", least=0.1),
        Field("most", "It may go down by", 0.025))

    def start(self, on, d):
        return in_words(d)

    def make(self, on, d):
        from views.road_plot import typed_number
        a, b = d["pts"][0][:2], d["pts"][1][:2]
        wide, long = sorted((max(abs(b[0] - a[0]), 0.3),
                             max(abs(b[1] - a[1]), 0.3)))
        cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        z, = on.heights([(cx, cy)])
        layers, top, clay = [], 0.0, 0.0
        for line in str(d["soils"]).splitlines():
            cells = [c.strip() for c in line.split(";")]
            low = typed_number(cells[0]) if len(cells) > 3 else None
            if low is None or low <= top:
                continue
            one = {"top": z - top, "bottom": z - low,
                   "gamma": typed_number(cells[2]) or 18.0}
            if "/" in cells[3]:
                cc, e0 = (typed_number(c) for c in cells[3].split("/")[:2])
                one.update(cc=cc or 0.2, e0=e0 or 0.8)
                clay = max(clay, low - max(top, d["deep"]))
            else:
                one["es"] = typed_number(cells[3]) or 10000.0
            layers.append(one)
            top = low
        if not layers:
            return Made(notes=[tr("Type the soils, a line each: 2; Clay; "
                                  "18; 15; 22")])
        got = civil.call(
            "sinks", layers=layers, ground=z, load={
                "q": d["load"], "B": wide, "L": long, "depth": z - d["deep"],
                "at": "centre", "method": "boussinesq"},
            water=z - d["water"] if d["water"] > 0 else None,
            drain=clay / 2 or None, cv=d["cv"], years=d["years"])
        shape = shapely.box(min(a[0], b[0]), min(a[1], b[1]),
                            max(a[0], b[0]), max(a[1], b[1]))
        out = Made(solids=[(shapes.prism(shape, z - d["deep"],
                                         z - d["deep"] + 0.5),
                            shapes.concrete())])
        out.lines = [shapes.on_ground(on, list(shape.exterior.coords)[:-1],
                                      0.05, closed=True)]

        def said(v):
            return localized(f"{v * 1000:.1f} mm")
        out.facts = [(tr("At once"), said(got["immediate"]), "info"),
                     (tr("With the years"), said(got["consolidation"]),
                      "info"), (tr("In all"), said(got["total"]), "info"),
                     (tr("Load it carries"), localized(
                         f"{d['load'] * shape.area:.0f} kN"), "info")]
        if got["total"] > d["most"]:
            out.notes.append(tr("It goes down more than it may"))
        if got["curve"]:
            out.plots = [Plot(tr("Going down with the years"), tr("Years"),
                              tr("Settlement (mm)"), [
                (tr("Settlement (mm)"), [[
                    c["t"], -(c["s"] + got["immediate"]) * 1000]
                    for c in got["curve"]], DESIGN, "line")])]
        out.tables = [Table(tr("Each layer"), [
            tr("Depth (m)"), tr("It had (kPa)"), tr("The footing adds (kPa)"),
            tr("Goes down (mm)")], [[
                number(z - r["z"]), number(r["sigma0"], 1),
                number(r["dsigma"], 1), number(r["s"] * 1000, 2)]
                for r in got["rows"]])]
        return out


# ---- Strips of influence --------------------------------------------------------------------------------------------

@study
class Strip(Study):
    key, name, icon = "strip", "Strip along a Line", "area-plan"
    sees = True
    about = ("The strip at a distance from a line or a road — a right of "
             "way, a protected bank — and the lots it takes from.")
    pick = "line"
    fields = (Field("left", "To the left", 15.0),
              Field("right", "To the right", 15.0),
              Field("round", "Round at the ends", False, "check"))

    def make(self, on, d):
        from core import lots
        from core.lots import blocks_of
        line = line_of(on, d)
        if len(line) < 2:
            return Made(notes=[tr("The road it followed is gone")])
        whole = shapely.LineString(line)
        cap = "round" if d["round"] else "flat"
        sides = [whole.buffer(s, single_sided=True) for s in (
            d["left"], -d["right"]) if s]
        if d["round"]:
            sides.append(whole.buffer(min(d["left"], d["right"]),
                                      cap_style=cap))
        if not sides:
            return Made(notes=[tr("The strip has no width")])
        strip = shapely.intersection(shapely.make_valid(
            shapely.union_all(sides)), on.outline)
        out = Made(flat=[(shapes.draped(on, strip, 0.05), shapes.paint(
            "Strip", (0.85, 0.40, 0.15), opacity=0.35))])
        out.flat.append((bands_on(on, [line], 0.15, 0.08), shapes.paint(
            "Middle of the strip", (0.60, 0.20, 0.10))))
        rows = []
        for block in blocks_of(on.terrain):
            for lot in lots.data(block)["lots"]:
                shape = shapely.make_valid(shapely.Polygon(
                    [p[:2] for p in lot["pts"]]))
                taken = shapely.intersection(shape, strip).area
                if taken > 0.01:
                    rows.append([block.name, lot["name"],
                                 number(shape.area), number(taken),
                                 number(100 * taken / shape.area, 1),
                                 number(shape.area - taken)])
        out.facts = [(tr("Length"), whole.length, "length"),
                     (tr("Area of the strip"), square(strip.area), "info"),
                     (tr("Lots it takes from"), str(len(rows)), "info")]
        if rows:
            out.tables = [Table(tr("Lots it takes from"), [
                tr("Block"), tr("Lot"), tr("Area (m²)"), tr("Taken (m²)"),
                tr("Taken (%)"), tr("Left (m²)")], rows)]
        return out

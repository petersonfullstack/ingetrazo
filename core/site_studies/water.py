# SPDX-License-Identifier: GPL-3.0-or-later
"""Water: the storm drains and the sewers of a terrain, its mains, a basin
that holds a storm back, rain on the ground and the flood of a river."""
from __future__ import annotations

import math

import numpy as np
import shapely

from core import civil
from core.bim_sheet import cubic, square
from core.i18n import tr
from core.site_studies import (Field, Ground, Made, Plot, Study, Table,
                               shapes, study)
from core.site_studies.road import (CUT, DESIGN, FILL, GROUND, number)
from core.units import localized

KPA = 9.80665                 # one metre of water


def litres(flow) -> str:
    """A flow given in m³/s, in L/s."""
    return "" if flow is None else localized(f"{flow * 1000:.1f} L/s")


def by_hand(text: str) -> dict:
    """What was typed for some pieces: ``T3=400; PV2=50``."""
    out = {}
    for part in str(text or "").replace(";", " ").split():
        name, _is, value = part.partition("=")
        try:
            out[name.strip().upper()] = float(value.replace(",", "."))
        except ValueError:
            continue
    return out


def own_values(d) -> bool:
    """Whether a network is as its fields say, and not as a file gave it."""
    return not d.get("given")


def from_epanet(text: str) -> tuple:
    """``(what a study of mains is given, what could not be read)`` of a
    file of EPANET."""
    got = civil.call("readInp", text=text)
    water = got["water"]
    nodes = {n["id"]: k for k, n in enumerate(water["nodes"])}
    for n, p in enumerate(water["pipes"]):
        p.update(id=f"p{n}", a=f"n{nodes[p['a']]}", b=f"n{nodes[p['b']]}")
    for k, n in enumerate(water["nodes"]):
        n["id"] = f"n{k}"
    return {"pts": [[n["x"], n["y"]] for n in water["nodes"]], "links": [
        [int(p["a"][1:]), int(p["b"][1:])] for p in water["pipes"]],
        "given": water}, got.get("notes") or []


def outlets(d) -> list:
    """The nodes no pipe goes out of."""
    begins = {i for i, _j in d["links"]}
    return [k for k in range(len(d["pts"])) if k not in begins]


def main_run(d, long) -> list:
    """The links of the longest way down the network, in order."""
    into: dict = {}
    for n, (_i, j) in enumerate(d["links"]):
        into.setdefault(j, []).append(n)
    memo: dict = {}

    def best(node, seen=()):
        if node in memo or node in seen:
            return memo.get(node, (0.0, []))
        ways = [(0.0, [])]
        for n in into.get(node, ()):
            far, run = best(d["links"][n][0], (*seen, node))
            ways.append((far + long[n], [*run, n]))
        memo[node] = max(ways, key=lambda w: w[0])
        return memo[node]
    return max((best(k) for k in outlets(d) or range(len(d["pts"]))),
               key=lambda w: w[0])[1]


def direction(a, b) -> float:
    return math.atan2(b[1] - a[1], b[0] - a[0])


def on_top(on: Ground, d: dict, out: Made, names, tone) -> None:
    """The network seen from above: its lines on the ground, with an arrow
    the way the water runs, and what each piece is called."""
    marks = []
    for n, (i, j) in enumerate(d["links"]):
        a, b = d["pts"][i], d["pts"][j]
        line = shapes.on_ground(on, [a, b], 0.06)
        out.flat.append((shapes.band(line, 0.35), tone))
        middle = line[len(line) // 2]
        marks.append(shapes.arrow(*middle, direction(a, b), 1.5))
        out.labels.append((names[1][n], (middle[0], middle[1],
                                         middle[2] + 0.2)))
    if marks:
        out.flat.append((np.concatenate(marks) + (0, 0, 0.03), tone))
    for k, (p, z) in enumerate(zip(d["pts"], on.heights(d["pts"]))):
        out.labels.append((names[0][k], (p[0], p[1], z + 0.4)))


class Gravity(Study):
    """A network where water runs by its weight."""

    pick = "net"
    #: Letters of its nodes, its ends and its pipes.
    names = ("PV", "S", "T")
    sizes = None
    tone = ("Drain", (0.16, 0.42, 0.72))
    common = (
        Field("cover", "Least earth over the pipes", 0.8),
        Field("slope", "Least fall of the pipes", 0.005, "percent",
              least=0.001, most=0.3),
        Field("least", "Smallest pipe (mm)", 300, "number", least=50),
        Field("manhole", "Width of the manholes", 1.2, least=0.3),
        Field("set", "Set by hand (T3=400)", "", "text"))

    def net(self, on, d) -> dict:
        raise NotImplementedError

    def called(self, d) -> tuple:
        ends, node, count = set(outlets(d)), [], [0, 0]
        for k in range(len(d["pts"])):
            end = k in ends
            count[end] += 1
            node.append(f"{self.names[end]}{count[end]}")
        return node, [f"{self.names[2]}{n + 1}"
                      for n in range(len(d["links"]))]

    def worked(self, on, d) -> dict:
        node, pipe = self.called(d)
        net = {"rules": {"minSlope": d["slope"], "minCover": d["cover"],
                         "minDrop": 0.02},
               "structures": [{"id": f"s{k}", "name": node[k], "x": p[0],
                               "y": p[1], "rim": None, "sumpDepth": 0.0,
                               "dia": d["manhole"] * 1000}
                              for k, p in enumerate(d["pts"])],
               "pipes": [{"id": f"p{n}", "name": pipe[n], "from": f"s{i}",
                          "to": f"s{j}"}
                         for n, (i, j) in enumerate(d["links"])]}
        own = by_hand(d["set"])
        for p in net["pipes"]:
            if own.get(p["name"].upper()):
                p["fixed"] = own[p["name"].upper()]
        return civil.call("gravity", key=on.key, kind=self.kind,
                          sizes=self.sizes and list(self.sizes),
                          net=self.net(on, d, net), least=d["least"],
                          lasts=d.get("lasts") or None)

    def drawn(self, on, d, got) -> Made:
        names = self.called(d)
        out = Made(notes=list(got["problems"]))
        on_top(on, d, out, names, shapes.paint(*self.tone))
        wet = shapes.concrete()
        for (i, j), p in zip(d["links"], got["pipes"]):
            r = p["dia"] / 2000
            out.solids.append((shapes.tube([
                (*d["pts"][i][:2], p["invUp"] + r),
                (*d["pts"][j][:2], p["invDn"] + r)], r * 1.1, 12), wet))
        for p, s in zip(d["pts"], got["structs"]):
            if s["rim"] is None or s["sump"] is None:
                continue
            out.solids.append((shapes.cylinder(
                *p[:2], s["sump"] - 0.1, s["rim"], d["manhole"] / 2), wet))
            out.solids.append((shapes.cylinder(
                *p[:2], s["rim"], s["rim"] + 0.04, 0.3), shapes.steel()))
        run = main_run(d, [p["len"] for p in got["pipes"]])
        far, ground, top, low, water = 0.0, [], [], [], []
        for n in run:
            p = got["pipes"][n]
            ground += [[far + t * p["len"], z] for t, z in p["ground"]]
            for line, a, b in ((low, p["invUp"], p["invDn"]),
                               (top, p["invUp"] + p["dia"] / 1000,
                                p["invDn"] + p["dia"] / 1000),
                               (water, p["hglUp"], p["hglDn"])):
                if a is not None:
                    line += [[far, a], [far + p["len"], b]]
            far += p["len"]
        out.plots = [Plot(tr("Profile of the longest line"),
                          tr("Distance (m)"), tr("Level (m)"), [
            (tr("Ground"), ground, GROUND, "dash"),
            (tr("Top of the pipe"), top, "#8a8f96", "line"),
            (tr("Bottom of the pipe"), low, DESIGN, "line"),
            *([(tr("Water"), water, FILL, "line")] if water else [])])]
        total: dict = {}
        for p in got["pipes"]:
            total[p["dia"]] = total.get(p["dia"], 0.0) + p["len"]
        out.facts = [(tr("Length of pipe"), sum(total.values()), "length"),
                     (tr("Manholes"), str(len(d["pts"])), "info"),
                     (tr("Deepest"), max((s["rim"] - s["sump"] for s in
                                          got["structs"] if None not in (
                                              s["rim"], s["sump"])),
                                         default=0.0), "length")]
        out.tables = [
            Table(tr("Pipes"), [
                tr("Pipe"), tr("From"), tr("To"), tr("Length (m)"),
                tr("Diameter (mm)"), tr("Fall (%)"), tr("Bottom up (m)"),
                tr("Bottom down (m)"), tr("Flow (L/s)"),
                tr("Carries (L/s)"), tr("Speed (m/s)"), tr("Filled (%)"),
                tr("Least cover (m)")], [[
                    names[1][n], names[0][i], names[0][j], number(p["len"]),
                    str(p["dia"]), number((p["slope"] or 0) * 100),
                    number(p["invUp"], 3), number(p["invDn"], 3),
                    number((p["Q"] or 0) * 1000, 1),
                    number(p["cap"] * 1000, 1), number(p["V"]),
                    "100" if p["part"] is None else number(
                        p["part"] * 100, 0), number(p["cover"])]
                    for n, ((i, j), p) in enumerate(zip(
                        d["links"], got["pipes"]))]),
            Table(tr("Manholes"), [
                tr("Point"), "X", "Y", tr("Top (m)"), tr("Bottom (m)"),
                tr("Depth (m)"), tr("Water (m)")], [[
                    names[0][k], number(p[0]), number(p[1]),
                    number(s["rim"], 3), number(s["sump"], 3),
                    "" if None in (s["rim"], s["sump"]) else number(
                        s["rim"] - s["sump"]), number(s["hgl"], 3)]
                    for k, (p, s) in enumerate(zip(d["pts"],
                                                   got["structs"]))]),
            Table(tr("Pipe to buy"), [tr("Diameter (mm)"),
                                      tr("Length (m)")],
                  [[str(size), number(total[size])]
                   for size in sorted(total)])]
        return out


@study
class Drains(Gravity):
    key, name, icon = "drains", "Storm Drains", "pipe"
    about = ("The pipes that take the rain away: each sized for the ground "
             "that drains to it, laid deep enough, with its water.")
    kind = "storm"
    names = ("BL", "S", "T")
    fields = (
        Field("reach", "Ground each inlet takes, as far as", 30.0,
              least=1.0),
        Field("C", "Share of the rain that runs off", 0.7, "percent",
              most=1.0),
        Field("tc", "Minutes for the water to arrive", 10.0, "number",
              least=1.0),
        Field("a", "Rain a, of a / (t + b)^c (mm/h)", 1700.0, "number"),
        Field("b", "Rain b (minutes)", 12.0, "number"),
        Field("c", "Rain c", 0.8, "number"),
        Field("lasts", "Minutes of rain (0: what the farthest water takes)",
              0.0, "number", most=1440),
        Field("inlet", "Inlets", "combined", "choice", (
            ("grate", "Grate"), ("curb", "Opening in the curb"),
            ("combined", "Grate and opening"), ("slotted", "Slot"))),
        Field("long", "Length of the inlets", 1.0, least=0.1),
        *Gravity.common)

    def catchments(self, on, d) -> list:
        """``[(node, its ground)]``: what is nearer to an inlet than to any
        other, no farther than asked."""
        ends = set(outlets(d)) if len(d["pts"]) > 1 else set()
        nodes = [k for k in range(len(d["pts"])) if k not in ends]
        spots = [shapely.Point(d["pts"][k][:2]) for k in nodes]
        whole = shapely.intersection(on.outline, shapely.union_all(
            [p.buffer(d["reach"]) for p in spots]))
        if whole.is_empty:
            return []
        if len(spots) == 1:
            return [(nodes[0], self.largest(whole))]
        cells = shapely.get_parts(shapely.voronoi_polygons(
            shapely.MultiPoint(spots), extend_to=whole))
        out = []
        for k, p in zip(nodes, spots):
            cell = min(cells, key=lambda c, p=p: c.distance(p))
            mine = shapely.intersection(shapely.intersection(cell, whole),
                                        p.buffer(d["reach"]))
            if mine.area > 0.5:
                out.append((k, self.largest(mine)))
        return out

    @staticmethod
    def largest(shape):
        return max(shapely.get_parts(shape), key=lambda p: p.area)

    def net(self, on, d, net):
        water = {k: ground for k, ground in self.catchments(on, d)}
        falls = {i: n for n, (i, _j) in enumerate(d["links"])}
        high = on.heights(d["pts"])
        for k, s in enumerate(net["structures"]):
            if k not in water:
                continue
            j = d["links"][falls[k]][1]
            along = (high[k] - high[j]) / max(math.dist(
                d["pts"][k][:2], d["pts"][j][:2]), 0.1)
            s["inlet"] = {"kind": d["inlet"], "L": d["long"], "W": 0.5,
                          "Lc": d["long"], "Vo": 0.8, "open": 0.5, "h": 0.15,
                          "clog": 0.0,
                          "location": "grade" if along > 0.002 else "sag",
                          "gutter": {"Sx": 0.02, "SL": max(along, 0.0),
                                     "n": 0.016, "W": 0, "a": 0}}
        net["catchments"] = [{
            "id": f"k{k}", "name": "", "C": d["C"], "tc": d["tc"],
            "to": f"s{k}", "pts": [{"x": x, "y": y} for x, y in
                                   ground.exterior.coords[:-1]]}
            for k, ground in water.items()]
        net["hydro"] = {"idf": {"a": d["a"], "b": d["b"], "c": d["c"]},
                        "n": 0.013, "kj": 0.5, "minTc": d["tc"]}
        return net

    def make(self, on, d):
        got = self.worked(on, d)
        if not got["ok"]:
            return Made(lines=[shapes.on_ground(on, [d["pts"][i],
                                                     d["pts"][j]])
                               for i, j in d["links"]],
                        notes=got["problems"])
        out = self.drawn(on, d, got)
        names = self.called(d)[0]
        grounds = self.catchments(on, d)
        for _k, ground in grounds:
            out.lines.append(shapes.on_ground(
                on, ground.exterior.coords[:-1], 0.05, 3.0, True))
        leaves = sum(p["Q"] or 0 for (_i, j), p in zip(
            d["links"], got["pipes"]) if j in outlets(d))
        out.facts = [(tr("Ground it drains"), square(sum(
            g.area for _k, g in grounds)), "info"),
            (tr("Water that leaves"), litres(leaves), "info"), *out.facts]
        out.tables.insert(1, Table(tr("Inlets"), [
            tr("Point"), tr("Ground (m²)"), tr("Water arriving (L/s)"),
            tr("Taken (L/s)"), tr("Goes by (L/s)"),
            tr("Water across the lane (m)"), tr("Depth at the curb (cm)")], [[
                names[k], number(g.area, 0), *(number(q[key] * 1000, 1)
                                               for key in ("arriving",
                                                           "captured",
                                                           "bypass")),
                number(q["T"]), number(q["d"] * 100, 1)]
                for k, g in grounds
                for q in [got["inlets"].get(f"s{k}")] if q]))
        self.over_time(d, got, names, out)
        return out

    def over_time(self, d, got, names, out) -> None:
        """The storm minute by minute, as it goes down the pipes."""
        storm = got["storm"]
        if not storm or not storm["outlets"]:
            return
        tones = (FILL, DESIGN, "#3a9a5c", "#d08a1e", "#7a4fb0")
        out.plots.append(Plot(tr("Water that leaves, over time"),
                              tr("Minutes"), tr("Flow (L/s)"), [
            (names[int(o["id"][1:])], o["line"],
             tones[n % len(tones)], "line")
            for n, o in enumerate(storm["outlets"])]))
        out.tables.append(Table(tr("The storm over time"), [
            tr("Point"), tr("Most water (L/s)"), tr("At (min)"),
            tr("Water in all (m³)")], [[
                names[int(o["id"][1:])], number(o["peak"] * 1000, 1),
                number(o["at"], 0), number(o["volume"], 1)]
                for o in storm["outlets"]]))
        late = [p for p in storm["pipes"].values() if p["over"]]
        out.facts.append((tr("Rain in that storm"), localized(
            f"{storm['rain']:.0f} mm/h, {storm['duration']:.0f} min"),
            "info"))
        if late:
            out.notes.append(tr("{n} pipes overflow in a storm of "
                                "{minutes} min", n=len(late),
                                minutes=number(storm["duration"], 0)))


@study
class Sewer(Gravity):
    key, name, icon = "sewer", "Sewer", "pipe"
    about = ("The sewer of the lots: people along it, their water, the pipe "
             "each stretch asks for and how deep it goes.")
    kind = "sewer"
    tone = ("Sewer", (0.55, 0.36, 0.20))
    fields = (
        Field("people", "People at each point", 20.0, "number"),
        Field("daily", "Sewage of each person a day (L)", 160.0, "number"),
        Field("land", "Land of each point (ha)", 0.1, "number"),
        Field("seep", "Ground water that seeps in (L/s per ha)", 0.2,
              "number"),
        Field("full", "Most a pipe is filled", 0.75, "percent", least=0.1,
              most=1.0),
        Field("least", "Smallest pipe (mm)", 150, "number", least=50),
        Field("cover", "Least earth over the pipes", 0.9),
        Field("slope", "Least fall of the pipes", 0.0045, "percent",
              least=0.001, most=0.3),
        Field("manhole", "Width of the manholes", 1.0, least=0.3),
        Field("set", "Set by hand (T3=200; PV2=50)", "", "text"))

    #: The pipes there are, by their inside in mm.
    sizes = (100, 150, 200, 250, 300, 350, 400, 450, 500, 600, 700, 800, 900,
             1000)

    def net(self, on, d, net):
        ends, own = set(outlets(d)), by_hand(d["set"])
        for k, s in enumerate(net["structures"]):
            if k not in ends:
                s["sew"] = {"pop": own.get(s["name"].upper(), d["people"]),
                            "area": d["land"]}
        net["sewer"] = {"perCap": d["daily"], "infil": d["seep"],
                        "peak": "harmon", "pfMin": 1.5, "pfMax": 4,
                        "n": 0.013, "vMin": 0.6, "vMax": 5,
                        "maxFull": d["full"]}
        return net

    def make(self, on, d):
        got = self.worked(on, d)
        if not got["ok"]:
            return Made(lines=[shapes.on_ground(on, [d["pts"][i],
                                                     d["pts"][j]])
                               for i, j in d["links"]],
                        notes=got["problems"])
        out = self.drawn(on, d, got)
        ends = outlets(d)
        own, names = by_hand(d["set"]), self.called(d)[0]
        out.facts = [
            (tr("People"), number(sum(
                own.get(names[k], d["people"]) for k in range(len(names))
                if k not in ends), 0), "info"),
            (tr("Water that leaves"), litres(sum(
                p["Q"] or 0 for (_i, j), p in zip(d["links"], got["pipes"])
                if j in ends)), "info"), *out.facts]
        return out


@study
class Mains(Study):
    key, name, icon = "mains", "Water Mains", "valve"
    about = ("The water under pressure from a tank to every point: pressures, "
             "speeds, the hours of a day and a fire hydrant.")
    pick = "net"
    fields = (
        Field("source", "Where it comes from", "tank", "choice", (
            ("reservoir", "The main in the street"), ("tank", "A tank"),
            ("pump", "A pump at a well")), when=own_values),
        Field("high", "Pressure or height at the start (m)", 20.0,
              when=own_values),
        Field("wide", "Width of the tank", 6.0, least=0.5,
              when=lambda d: d["source"] == "tank"),
        Field("deep", "Water in the tank when full", 4.0, least=0.2,
              when=lambda d: d["source"] == "tank"),
        Field("pump", "Flow of the pump (L/s)", 5.0, "number", least=0.1,
              when=lambda d: d["source"] == "pump"),
        Field("demand", "Water at each point (L/s)", 0.3, "number",
              when=own_values),
        Field("size", "Pipes (mm; 0: as each asks)", 0, "number",
              when=own_values),
        Field("rough", "Hazen-Williams C of the pipes", 140.0, "number",
              least=40, most=160, when=own_values),
        Field("speed", "Fastest water (m/s)", 1.5, "number", least=0.1,
              when=own_values),
        Field("low", "Least pressure (m)", 10.0, when=own_values),
        Field("most", "Greatest pressure (m)", 50.0, when=own_values),
        Field("fire", "Fire hydrant (L/s)", 0.0, "number"),
        Field("cover", "Earth over the pipes", 0.8, when=own_values),
        Field("set", "Set by hand (N2=1.5; A1=150)", "", "text",
              when=own_values))
    #: How much of the mean is used at each hour of a day.
    HOURS = (0.4, 0.4, 0.4, 0.4, 0.5, 0.8, 1.2, 1.5, 1.5, 1.4, 1.3, 1.4, 1.5,
             1.4, 1.2, 1.1, 1.1, 1.2, 1.4, 1.4, 1.2, 0.9, 0.6, 0.5)
    SIZES = (50, 75, 100, 125, 150, 200, 250, 300, 350, 400, 500, 600)

    def called(self, d) -> tuple:
        if d.get("given"):
            return ([n["name"] for n in d["given"]["nodes"]],
                    [p["name"] for p in d["given"]["pipes"]])
        first = {"tank": tr("Tank"), "pump": tr("Well")}.get(
            d["source"], tr("Street"))
        return ([first, *(f"N{k}" for k in range(1, len(d["pts"])))],
                [f"A{n + 1}" for n in range(len(d["links"]))])

    def water(self, on, d) -> dict:
        if d.get("given"):
            return d["given"]
        names, pipes = self.called(d)
        own = by_hand(d["set"])
        ground = on.heights(d["pts"])
        nodes = []
        for k, (p, z) in enumerate(zip(d["pts"], ground)):
            node = {"id": f"n{k}", "name": names[k], "x": p[0], "y": p[1],
                    "z": z - d["cover"],
                    "demand": own.get(names[k].upper(), d["demand"]),
                    "kind": "junction"}
            if not k:
                node["demand"] = 0
                if d["source"] == "tank":
                    node.update(kind="tank", z=z + d["high"] - d["deep"],
                                level=d["deep"], minLevel=0.0,
                                maxLevel=d["deep"], diameter=d["wide"])
                elif d["source"] == "pump":
                    node.update(kind="reservoir", head=z)
                else:
                    node.update(kind="reservoir", head=z + d["high"])
            nodes.append(node)
        links, pumped = [], False
        for n, (i, j) in enumerate(d["links"]):
            pipe = {"id": f"p{n}", "name": pipes[n], "a": f"n{i}",
                    "b": f"n{j}", "kind": "pipe",
                    "length": math.dist(d["pts"][i][:2], d["pts"][j][:2]),
                    "d": own.get(pipes[n]) or d["size"] or 50,
                    "set": pipes[n] in own, "c": d["rough"], "status": "open"}
            if d["source"] == "pump" and i == 0 and not pumped:
                pumped = True
                # The pump lifts to a point beside it, and the pipe goes on.
                nodes.append({**nodes[0], "id": "up", "name": tr("Pump"),
                              "kind": "junction", "head": None,
                              "z": ground[0], "demand": 0})
                links.append({"id": "pump", "name": tr("Pump"), "a": "n0",
                              "b": "up", "kind": "pump", "status": "open",
                              "curve": [[d["pump"], d["high"]]]})
                pipe["a"] = "up"
            links.append(pipe)
        return {"nodes": nodes, "pipes": links, "settings": {
            "minP": d["low"] * KPA, "maxP": d["most"] * KPA,
            "vMax": d["speed"] * 1.001, "c": d["rough"],
            "pattern": list(self.HOURS), "step": 3600, "duration": 24}}

    def solved(self, on, d) -> dict:
        net = self.water(on, d)
        far = max(self.used(net), key=lambda k: math.dist(
            d["pts"][0][:2], d["pts"][k][:2]))
        return civil.call("mains", water=net, hours=24,
                          sizes=None if d["size"] or d.get("given")
                          else list(self.SIZES),
                          vMax=d["speed"], hydrantFlow=d["fire"],
                          hydrant=f"n{far}" if d["fire"] else None)

    @staticmethod
    def used(net) -> list:
        """The points water is taken at, by number."""
        return [k for k, n in enumerate(net["nodes"])
                if n["kind"] == "junction" and n["id"] != "up"]

    def make(self, on, d):
        got, names = self.solved(on, d), self.called(d)
        out = Made(notes=list(got["problems"]))
        tone = shapes.paint("Water main", (0.10, 0.45, 0.80))
        on_top(on, d, out, names, tone)
        ground = on.heights(d["pts"])
        for n, (i, j) in enumerate(d["links"]):
            r = got["pipes"][f"p{n}"]["d"] / 2000
            out.solids.append((shapes.tube([
                (*d["pts"][k][:2], ground[k] - d["cover"] - r)
                for k in (i, j)], r, 10), tone))
        x, y, z = *d["pts"][0][:2], ground[0]
        if d["source"] == "tank" and not d.get("given"):
            r, low = d["wide"] / 2, z + d["high"] - d["deep"]
            out.solids += [
                (shapes.cylinder(x, y, max(low, z), z + d["high"] + 0.3, r,
                                 24), shapes.concrete()),
                *([(shapes.cylinder(x, y, z, low, max(r * 0.25, 0.3)),
                    shapes.concrete())] if low > z else [])]
        nodes = got["nodes"]
        net = self.water(on, d)
        worst = min((k for k in self.used(net)
                     if nodes[f"n{k}"]["pressure"] is not None),
                    key=lambda k: nodes[f"n{k}"]["pressure"], default=0)
        used = [n.get("demand") or 0 for n in net["nodes"]]
        out.facts = [
            (tr("Water used"), localized(f"{sum(used):.1f} L/s"), "info"),
            (tr("Least pressure"), (nodes[f"n{worst}"]["pressure"] or 0)
             / KPA, "length"), (tr("Where"), names[0][worst], "info"),
            (tr("Fastest water"), localized("{:.2f} m/s".format(max(
                got["pipes"][f"p{n}"]["v"] for n in range(
                    len(d["links"]))))), "info")]
        fire = got["fire"]
        if fire and fire["atFlow"]:
            out.facts += [
                (tr("Least pressure with the hydrant"), max(
                    fire["atFlow"]["minPressure"], 0) / KPA, "length"),
                (tr("The hydrant may give"), localized(
                    f"{fire['available'] or 0:.1f} L/s"), "info")]
        out.tables = [
            Table(tr("Points"), [
                tr("Point"), tr("Ground (m)"), tr("Water used (L/s)"),
                tr("Pressure (m)"), tr("Head (m)")], [[
                    names[0][k], number(ground[k]),
                    number(used[k]),
                    number((nodes[f"n{k}"]["pressure"] or 0) / KPA, 1),
                    number(nodes[f"n{k}"]["head"])]
                    for k in range(len(d["pts"]))]),
            Table(tr("Pipes"), [
                tr("Pipe"), tr("From"), tr("To"), tr("Length (m)"),
                tr("Diameter (mm)"), tr("Flow (L/s)"), tr("Speed (m/s)"),
                tr("Loss (m)")], [[
                    names[1][n], names[0][i], names[0][j], number(math.dist(
                        d["pts"][i][:2], d["pts"][j][:2])),
                    str(p["d"]), number(p["q"]), number(p["v"]),
                    number(abs(p["hl"] or 0), 3)]
                    for n, (i, j) in enumerate(d["links"])
                    for p in [got["pipes"][f"p{n}"]]])]
        day = got["day"]
        series = [(tr("Least pressure (m)"), [
            [s["t"], None if s["low"] is None else s["low"] / KPA]
            for s in day], DESIGN, "line")]
        if day[0]["tanks"]:
            first = next(iter(day[0]["tanks"]))
            series.append((tr("Water in the tank (m)"), [
                [s["t"], s["tanks"][first]["level"]] for s in day], FILL,
                "area"))
        out.plots = [Plot(tr("A day of the network"), tr("Hour"),
                          tr("Metres"), series)]
        return out

    def epanet(self, terrain, group) -> str:
        from core.site_studies import data
        return self.solved(Ground(terrain), data(group))["inp"]

    files = (("Write for EPANET…", "inp", "epanet"),)


@study
class Basin(Study):
    key, name, icon = "basin", "Retention Basin", "pad"
    about = ("A basin dug in the ground that holds a storm and lets it go "
             "slowly: how much it takes and whether it overflows.")
    pick = "area"
    fields = (
        Field("level", "Level of the rim", 0.0, least=None),
        Field("deep", "Depth", 2.0, least=0.2),
        Field("side", "Slope of its sides", 0.5, "percent", least=0.05,
              most=4.0),
        Field("land", "Land it takes the rain of (ha)", 2.0, "number",
              least=0.001),
        Field("method", "How the rain is turned into water", "rational",
              "choice", (("rational", "By the share that runs off"),
                         ("scs", "By the curve number (CN)"))),
        Field("C", "Share of the rain that runs off", 0.6, "percent",
              most=1.0, when=lambda d: d["method"] == "rational"),
        Field("cn", "Curve number (CN)", 80.0, "number", least=30, most=100,
              when=lambda d: d["method"] == "scs"),
        Field("rain", "Rain (mm/h)", 80.0, "number", least=1.0),
        Field("lasts", "Minutes it rains", 60.0, "number", least=5.0),
        Field("tc", "Minutes for the water to arrive", 15.0, "number",
              least=1.0),
        Field("target", "Most that may leave (L/s; 0: any)", 0.0, "number"),
        Field("pipe", "Pipe at the bottom (diameter)", 0.3, least=0.02,
              when=lambda d: d["target"] <= 0),
        Field("spill", "Length of the spillway", 2.0),
        Field("free", "From the spillway to the rim", 0.4))

    def sizes(self, high: float, d: dict):
        """``(rim, bottom outline, bottom level, rim level)``."""
        rim = shapely.make_valid(shapely.Polygon([p[:2] for p in d["pts"]]))
        rim = max(shapely.get_parts(rim), key=lambda p: p.area)
        low = high - d["deep"]
        floor = rim.buffer(-d["deep"] / d["side"], join_style="mitre")
        if floor.is_empty:
            return None
        return rim, max(shapely.get_parts(floor), key=lambda p: p.area), \
            low, high

    def start(self, on, d):
        ring = shapes.dense(d["pts"], 2.0, True)
        return {**d, "level": round(min(on.heights(ring)), 3)}

    def dig(self, key, d):
        got = self.sizes(d["level"], d)
        if got is None:
            return None
        rim, floor, low, _high = got
        lines = [[(x, y, low) for x, y in shapely.segmentize(
            floor.exterior, 3.0).coords]]
        # Two sides meet in a line, from a corner of the rim to the floor.
        corners = [c[:2] for c in rim.exterior.coords[:-1]]
        high = civil.call("heights", key=key, at=corners)
        for (x, y), z in zip(corners, high):
            end = min(floor.exterior.coords, key=lambda p: math.dist(
                p[:2], (x, y)))
            edge = shapely.LineString([(x, y), end[:2]])
            if z is not None and rim.covers(edge) and not edge.crosses(
                    floor):
                lines.append([(x, y, z), (*end[:2], low)])
        return [(rim, [], lines, shapes.grass())]

    def make(self, on, d):
        got = self.sizes(d["level"], d)
        if got is None:
            return Made(lines=[shapes.on_ground(on, d["pts"], closed=True)],
                        notes=[tr("There is no room for a bottom: make it "
                                  "less deep, steeper or larger")])
        rim, floor, low, high = got
        crest = high - d["free"]
        # (its real areas by level, from the two outlines)
        rows = []
        for k in range(21):
            h = d["deep"] * k / 20
            rows.append({"z": low + h, "area": floor.buffer(
                h / d["side"], join_style="mitre").intersection(rim).area})
        c = civil.call(
            "basin", storage={"kind": "table", "rows": rows}, top=high,
            inflow={"method": "scs", "area": d["land"] * 1e4, "cn": d["cn"],
                    "tc": d["tc"], "rain": d["rain"],
                    "duration": d["lasts"], "dt": 2}
            if d["method"] == "scs" else {
                "method": "rational", "c": d["C"], "area": d["land"] * 1e4,
                "intensity": d["rain"], "tc": d["tc"],
                "duration": d["lasts"], "dt": 2},
            devices=[{"kind": "orifice", "invert": low,
                      "diameter": d["pipe"]},
                     *([{"kind": "spillway", "crest": crest,
                         "length": d["spill"]}] if d["spill"] > 0 else [])],
            target=d["target"] / 1000 or None, size=d["target"] > 0)
        level = min(c["zMax"], high)
        pool = floor.buffer((level - low) / d["side"],
                            join_style="mitre").intersection(rim)
        out = Made(notes=c["checks"], solids=[
            (shapes.flat(pool, level), shapes.water())])
        out.labels = [(self.held(c["sMax"]), (*floor.centroid.coords[0],
                                              level))]
        out.facts = [
            (tr("It holds"), cubic(c["rows"][-1]["storage"]), "info"),
            (tr("Water of the storm"), cubic(c["volume"]), "info"),
            (tr("Most that arrives"), litres(c["peakIn"]), "info"),
            (tr("Most that leaves"), litres(c["peakOut"]), "info"),
            (tr("Highest water"), c["zMax"], "length"),
            (tr("Water held at most"), cubic(c["sMax"]), "info"),
            *([(tr("Pipe at the bottom"), c["sized"]["diameter"], "length")]
              if c["sized"] else []),
            (tr("Hours to empty"), "" if c["drawdown"] is None else number(
                c["drawdown"] / 60, 1), "info")]
        thousand = [[t, q * 1000] for t, q in c["out"]]
        out.plots = [
            Plot(tr("The storm through the basin"), tr("Minutes"),
                 tr("Flow (L/s)"), [
                (tr("Flow in"), [[t, q * 1000] for t, q in c["inflow"]],
                 FILL, "area"), (tr("Flow out"), thousand, DESIGN, "line")]),
            Plot(tr("Level of the water"), tr("Minutes"), tr("Level (m)"), [
                (tr("Water"), c["z"], FILL, "line"),
                (tr("Rim"), [[0, high], [c["z"][-1][0], high]], CUT,
                 "dash")])]
        out.tables = [Table(tr("What it holds by level"), [
            tr("Level (m)"), tr("Area (m²)"), tr("Held (m³)")], [[
                number(r["z"], 3), number(r["area"], 1),
                number(r["storage"], 1)] for r in c["rows"]])]
        return out

    @staticmethod
    def held(volume) -> str:
        return localized(f"{volume:.0f} m³")


@study
class Rain(Study):
    key, name, icon = "rain", "Make It Rain", "plumbing-plan"
    about = ("Rain on the terrain as it is built: where the water runs, "
             "where it stands and what leaves.")
    pick = "none"
    fields = (
        Field("rain", "Rain (mm/h)", 80.0, "number", least=1.0),
        Field("lasts", "Minutes it rains", 30.0, "number", least=1.0,
              most=1440),
        Field("after", "Minutes seen after it stops", 15.0, "number"),
        Field("loss", "Taken by the ground (mm/h)", 5.0, "number"),
        Field("rough", "Manning n of the ground", 0.035, "number",
              least=0.005, most=0.5),
        Field("fine", "Squares along the longer side", 60, "number",
              least=20, most=140),
        Field("least", "Water shown from", 0.03, least=0.001))

    def make(self, on, d):
        from core import roads
        from core.site_studies import flow
        tris, _owner = roads.built(on.terrain)
        size = np.ptp(tris.reshape(-1, 3)[:, :2], axis=0).max()
        got = civil.call("grid", key=on.key, cell=size / d["fine"])
        if not got["ok"]:
            return Made(notes=[tr("There is no ground there")])
        shape, c = (got["ny"], got["nx"]), got["cell"]
        high, full = (np.array([np.nan if z is None else z for z in got[k]],
                               float).reshape(shape) for k in ("z", "filled"))
        ran = flow.run(high, c, d["rain"] / 3.6e6, d["lasts"] * 60,
                       (d["lasts"] + d["after"]) * 60, d["loss"] / 3.6e6,
                       d["rough"])
        deep, x0, y0 = ran["depth"], got["x0"], got["y0"]
        out, steps = Made(), (d["least"], 0.10, 0.25, 0.5)
        level = np.digitize(deep, sorted(steps))
        for k, tone in enumerate((0.35, 0.5, 0.65, 0.8), 1):
            cells = [shapely.box(x0 + i * c, y0 + j * c, x0 + (i + 1) * c,
                                 y0 + (j + 1) * c)
                     for j, i in zip(*np.nonzero(level == k))]
            if cells:
                out.flat.append((shapes.draped(
                    on, shapely.union_all(cells), 0.04), shapes.water(tone)))
        label = np.array(got["label"]).reshape(shape)
        ponds = []
        for n, p in enumerate(got["ponds"]):
            mine = label == n
            held = float(np.minimum(deep, full - high)[mine].sum()) * c * c
            if held > 0.05:
                ponds.append((p, held, bool(np.any(
                    (deep + high)[mine] > p["sill"] + 1e-3))))
        ponds.sort(key=lambda p: -p[1])
        v = ran["volumes"]
        out.facts = [
            (tr("Rain that fell"), cubic(v["rain"]), "info"),
            (tr("Taken by the ground"), cubic(v["loss"]), "info"),
            (tr("Left at the edges"), cubic(v["out"]), "info"),
            (tr("Still standing"), cubic(v["stored"]), "info"),
            (tr("Most that leaves"), litres(ran["peak"]["q"]), "info"),
            (tr("Deepest water"), float(deep.max()), "length")]
        out.labels = [(localized(f"{held:.1f} m³"), (p["x"], p["y"],
                                                     p["sill"]))
                      for p, held, _over in ponds[:20]]
        out.plots = [Plot(tr("Water that leaves"), tr("Minutes"),
                          tr("Flow (L/s)"), [
            (tr("Flow out"), [[t / 60, q * 1000] for t, q in
                            ran["hydrograph"]], DESIGN, "area")])]
        out.tables = [Table(tr("Where the water stands"), [
            "X", "Y", tr("Area (m²)"), tr("Deepest (m)"),
            tr("Holds (m³)"), tr("Held (m³)"), tr("Runs over")], [[
                number(p["x"]), number(p["y"]), number(p["area"], 1),
                number(p["maxDepth"]), number(p["volume"], 1),
                number(held, 1), tr("Yes") if over else tr("No")]
                for p, held, over in ponds])]
        return out


@study
class River(Study):
    key, name, icon = "river", "River and Flood", "draw-spline"
    about = ("How high a river runs at a flow, section by section, and the "
             "ground it floods; with a culvert or a bridge in the way.")
    pick = "line"
    fields = (
        Field("flow", "Flow (m³/s)", 20.0, "number", least=0.001),
        Field("slope", "Slope of the river below the last point", 0.005,
              "percent", least=0.00001, most=0.5),
        Field("regime", "The water runs", "sub", "choice", (
            ("sub", "Calm (subcritical)"), ("super",
                                            "Fast (supercritical)"),
            ("mixed", "Both"))),
        Field("spacing", "One section every", 20.0, least=1.0),
        Field("left", "Section to the left", 40.0, least=1.0),
        Field("right", "Section to the right", 40.0, least=1.0),
        Field("bank", "From the middle to each bank", 5.0, least=0.2),
        Field("n", "Manning n of the bed", 0.035, "number", least=0.005,
              most=0.5),
        Field("over", "Manning n beyond the banks", 0.08, "number",
              least=0.005, most=0.5),
        Field("cross", "In the way", "none", "choice", (
            ("none", "Nothing"), ("culvert", "A culvert"),
            ("bridge", "A bridge"))),
        Field("at", "Where, from the start of the line", 50.0,
              when=lambda d: d["cross"] != "none"),
        Field("wide", "Width of the opening", 3.0, least=0.1,
              when=lambda d: d["cross"] != "none"),
        Field("high", "Height of the opening", 2.0, least=0.1,
              when=lambda d: d["cross"] != "none"),
        Field("cells", "Openings side by side", 1, "number", least=1,
              when=lambda d: d["cross"] == "culvert"),
        Field("deck", "Road over the opening", 0.6,
              when=lambda d: d["cross"] != "none"),
        Field("wave", "As a flood that comes and goes", False, "check"),
        Field("rise", "Hours it takes to rise", 2.0, "number", least=0.1,
              when=lambda d: d["wave"]))

    def make(self, on, d):
        road = on.road(d["road"]) if d.get("road") else None
        line = (d.get("pts") or
                [p[:2] for p in civil.call(
                    "alignment", road=road[1], seg=5)["line"]] if road
                else d.get("pts") or [])
        if len(line) < 2:
            return Made(notes=[tr("The line of the river is gone")])
        long = shapely.LineString([p[:2] for p in line])
        structures = []
        if d["cross"] != "none":
            sta = min(max(d["at"], 0.1), long.length - 0.1)
            spot = long.interpolate(sta)
            bed = on.heights([(spot.x, spot.y)])[0]
            rs = long.length - sta
            both = {"id": "st1", "name": "", "rs": rs, "kind": d["cross"]}
            structures = [{**both, "shape": "box", "rise": d["high"],
                           "span": d["wide"], "barrels": int(d["cells"]),
                           "length": 10.0, "invUp": bed + 0.02,
                           "invDown": bed, "n": 0.013, "roadCrest":
                           bed + d["high"] + d["deck"], "roadLength":
                           d["left"] + d["right"]} if d["cross"] == "culvert"
                          else {**both, "abutL": -d["wide"] / 2,
                                "abutR": d["wide"] / 2,
                                "lowChord": bed + d["high"],
                                "deckTop": bed + d["high"] + d["deck"],
                                "deckWidth": 8.0}]
        flood = None
        if d["wave"]:
            up = d["rise"] * 3600
            flood = {"inflow": [{"t": 0, "q": d["flow"] * 0.1},
                                {"t": up, "q": d["flow"]},
                                {"t": 3 * up, "q": d["flow"] * 0.1},
                                {"t": 4 * up, "q": d["flow"] * 0.1}],
                     "duration": 4 * up, "dt": up / 20}
        got = civil.call(
            "river", key=on.key, line=[list(p[:2]) for p in line],
            q=d["flow"], slope=d["slope"], regime=d["regime"], opts={
                k: d[w] for k, w in (("spacing", "spacing"), (
                    "left", "left"), ("right", "right"), ("bank", "bank"), (
                        "n", "n"), ("nOver", "over"))},
            structures=structures, flood=flood)
        course = shapes.on_ground(on, line)
        if not got["ok"]:
            return Made(lines=[course], notes=got["problems"])
        return self.told(on, d, got, course)

    def told(self, on, d, got, course) -> Made:
        rows = got["rows"]
        out = Made(lines=[course], notes=[n for n in got["notes"] if n])
        wet = [shapely.Polygon(w) for w in got["wet"] if len(w) > 2]
        if wet:
            stations = [r["rs"] for r in rows]
            line = shapely.LineString([p[:2] for p in course])
            ws = [r["wse"] for r in rows]
            whole = shapely.union_all(wet, grid_size=1e-4)
            out.solids.append((shapes.flat(
                shapely.segmentize(whole, d["spacing"] / 2),
                lambda x, y: float(np.interp(
                    line.length - line.project(shapely.Point(x, y)),
                    stations, ws))), shapes.water()))
        for s in got["sections"]:
            if len(s["line"]) > 1:
                out.lines.append(shapes.on_ground(on, s["line"], 0.05, 3.0))
        out.facts = [
            (tr("Ground flooded"), square(got["area"]), "info"),
            (tr("Deepest water"), got["maxDepth"], "length"),
            (tr("Fastest water"), localized(
                f"{max(r['v'] for r in rows):.2f} m/s"), "info")]
        for s in got["structures"]:
            out.facts += [(tr("Water before the opening"), s["hw"],
                           "length"), (tr("Water after the opening"),
                                       s["tw"], "length"),
                          (tr("Runs over the road"), localized(
                              f"{s['over']:.2f} m³/s"), "info")]
            out.notes += s["notes"]
        total = max(r["rs"] for r in rows)

        def along(key):
            return [[total - r["rs"], r[key]] for r in rows[::-1]]
        out.plots = [Plot(tr("Along the river"), tr("Distance (m)"),
                          tr("Level (m)"), [
            (tr("River bed"), along("minZ"), GROUND, "line"),
            (tr("Water"), along("wse"), FILL, "line"),
            (tr("Critical depth"), along("crit"), CUT, "dash"),
            (tr("Energy"), along("egl"), DESIGN, "dash")])]
        middle = len(rows) // 2
        for k in sorted({0, middle, len(rows) - 1}, reverse=True):
            pts = got["sections"][k]["pts"]
            w = rows[k]["wse"]
            out.plots.append(Plot(
                tr("Section at {n} m", n=localized(
                    f"{total - rows[k]['rs']:.0f}")), tr("Distance (m)"),
                tr("Level (m)"), [
                    (tr("Ground"), pts, GROUND, "line"),
                    (tr("Water"), [[o, w if z < w else None]
                                   for o, z in pts], FILL, "line")]))
        out.tables = [Table(tr("Sections of the river"), [
            tr("Distance (m)"), tr("Bed (m)"), tr("Water (m)"),
            tr("Depth (m)"), tr("Width (m)"), tr("Area (m²)"),
            tr("Speed (m/s)"), tr("Froude")], [[
                number(total - r["rs"], 1), number(r["minZ"]),
                number(r["wse"]), number(r["wse"] - r["minZ"]),
                number(r["top"], 1), number(r["area"], 1), number(r["v"]),
                number(r["froude"])] for r in rows[::-1]])]
        wave = got["wave"]
        if wave and wave["frames"]:
            out.plots.insert(1, Plot(
                tr("The flood that comes and goes"), tr("Hour"),
                tr("Flow (m³/s)"), [
                    (tr("At the start"), [[t / 3600, a] for t, a, _b in
                                          wave["frames"]], FILL, "line"),
                    (tr("At the end"), [[t / 3600, b] for t, _a, b in
                                        wave["frames"]], DESIGN, "line")]))
            out.tables.append(Table(tr("Highest water of the flood"), [
                tr("Distance (m)"), tr("Water (m)"), tr("Flow (m³/s)"),
                tr("Hour")], [[
                    number(total - p["rs"], 1), number(p["wse"]),
                    number(p["q"]), number(p["tWse"] / 3600, 1)]
                    for p in wave["peaks"]]))
        if wave:
            out.notes += wave["problems"]
        return out

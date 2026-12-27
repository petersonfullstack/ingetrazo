# SPDX-License-Identifier: GPL-3.0-or-later
"""The weather on the site: the wind and the heat of the year, how it feels
between the buildings, the sun their roofs and walls take, and what the years
to come may bring."""
from __future__ import annotations

import math

import numpy as np
import shapely

from core import site_weather
from core.i18n import tr
from core.site_studies import (Field, Made, Plot, Study, Table, north_of,
                               shapes, study)
from core.site_studies.road import CUT, DESIGN, FILL, number
from core.units import localized

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep",
          "Oct", "Nov", "Dec")
WAYS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW",
        "WSW", "W", "WNW", "NW", "NNW")


def no_weather() -> Made:
    return Made(notes=[tr("Load the weather file (EPW) of the town first: "
                          "Topography, Climate, Weather File")])


def buildings(on) -> list:
    """The buildings of the site, as what hides the sky."""
    from core.site_studies.urban import SunHours
    return [{**b, "top": b["z0"] + b["floors"] * b["floorHeight"]}
            for b in SunHours.buildings(on)]


def summary(ta, days) -> dict:
    """What is asked of a year of temperatures."""
    good = ~np.isnan(ta)
    ta, days = ta[good], days[good]
    ranked = np.sort(ta)
    mean = np.bincount(days, ta) / np.maximum(np.bincount(days), 1)
    mean = mean[np.bincount(days) > 0]
    return {"mean": ta.mean(), "most": ranked[-1], "least": ranked[0],
            "cooling": ranked[round(0.996 * (len(ta) - 1))],
            "heating": ranked[round(0.004 * (len(ta) - 1))],
            "over30": int((ta >= 30).sum()), "over35": int((ta >= 35).sum()),
            "cdd": float(np.clip(mean - 18, 0, None).sum()),
            "hdd": float(np.clip(18 - mean, 0, None).sum())}


def heat_rows(*years) -> list:
    """One row for each thing asked, a column for each year."""
    names = (("mean", tr("Mean temperature (°C)"), 1),
             ("most", tr("Hottest hour (°C)"), 1),
             ("least", tr("Coldest hour (°C)"), 1),
             ("cooling", tr("To size the cooling, 0.4 % (°C)"), 1),
             ("heating", tr("To size the heating, 99.6 % (°C)"), 1),
             ("over30", tr("Hours at 30 °C or more"), 0),
             ("over35", tr("Hours at 35 °C or more"), 0),
             ("cdd", tr("Degree-days to cool (18 °C)"), 0),
             ("hdd", tr("Degree-days to heat (18 °C)"), 0))
    return [[name, *(number(float(y[key]), places) for y in years)]
            for key, name, places in names]


@study
class Weather(Study):
    sees = north = True
    key, name, icon = "weather", "Weather of the Place", "sun"
    about = ("The rose of the winds, the heat and the sun of a typical year "
             "of the town, from its weather file.")
    pick = "points"
    fields = (
        Field("size", "Size of the rose", 30.0, least=2.0),
        Field("hours", "Hours counted", "all", "choice", (
            ("all", "All day"), ("day", "By day"), ("night", "At night"))),
        Field("season", "Months counted", "all", "choice", (
            ("all", "The whole year"), ("hot", "Dec, Jan, Feb"),
            ("mild", "Mar, Apr, May"), ("cold", "Jun, Jul, Aug"),
            ("warm", "Sep, Oct, Nov"))))

    def make(self, on, d):
        year = site_weather.of(on.terrain)
        if year is None:
            return no_weather()
        kept = on.terrain.ext[site_weather.KEY]
        month, north = year["month"], north_of(on.terrain)
        some = np.ones(len(month), bool)
        if d["hours"] != "all":
            some &= (year["altitude"] > 0) == (d["hours"] == "day")
        if d["season"] != "all":
            some &= np.isin(month, {"hot": (12, 1, 2), "mild": (3, 4, 5),
                                    "cold": (6, 7, 8),
                                    "warm": (9, 10, 11)}[d["season"]])
        wind, way = year["ws"][some], year["wd"][some]
        blows = ~np.isnan(wind) & ~np.isnan(way) & (wind >= 0.5)
        of = np.round((way[blows] % 360) / 22.5).astype(int) % 16
        speed = wind[blows]
        total = max(int(some.sum()), 1)
        steps = ((0.5, 2), (2, 4), (4, 6), (6, 8), (8, 99))
        share = np.array([np.bincount(of[(speed >= a) & (speed < b)],
                                      minlength=16) for a, b in steps
                          ]) / total
        most = max(share.sum(0).max(), 1e-9)
        x, y = d["pts"][0][:2]
        tones = ((0.70, 0.85, 0.95), (0.40, 0.68, 0.88), (0.25, 0.70, 0.45),
                 (0.95, 0.75, 0.25), (0.85, 0.30, 0.20))
        out, inner = Made(), np.zeros(16)
        for (a, b), mine, tone in zip(steps, share, tones):
            petals = []
            for n in range(16):
                r0 = inner[n] / most * d["size"]
                r1 = (inner[n] + mine[n]) / most * d["size"]
                if r1 - r0 < 1e-6:
                    continue
                turn = np.radians(n * 22.5 + north
                                  + np.linspace(-9, 9, 5))
                ring = [(x + r1 * math.sin(t), y + r1 * math.cos(t))
                        for t in turn] + [
                    (x + r0 * math.sin(t), y + r0 * math.cos(t))
                    for t in turn[::-1]]
                petals.append(shapely.Polygon(ring).buffer(0))
            inner += mine
            if petals:
                name = (localized(f"{a:g} – {b:g} m/s") if b < 99 else
                        tr("Over {n} m/s", n=8))
                out.flat.append((shapes.draped(on, shapely.union_all(
                    petals, grid_size=1e-4), 0.08), shapes.paint(
                        tr("Wind") + " " + name, tone)))
        for part in (0.5, 1.0):
            out.lines.append(shapes.on_ground(on, [
                (x + d["size"] * part * math.sin(t),
                 y + d["size"] * part * math.cos(t))
                for t in np.linspace(0, math.tau, 48, endpoint=False)],
                0.08, 1.5, True))
        for n, name in ((0, tr("North")), (4, tr("East")), (8, tr("South")),
                        (12, tr("West"))):
            t = math.radians(n * 22.5 + north)
            p = (x + d["size"] * 1.1 * math.sin(t),
                 y + d["size"] * 1.1 * math.cos(t))
            out.labels.append((name, (*p, on.heights([p])[0] + 0.5)))
        p = x, y + d["size"]
        out.labels.append((localized(f"{most:.0%}"), (*p, on.heights([p])[0]
                                                      + 0.5)))
        first = int(share.sum(0).argmax())
        now = summary(year["ta"], (month * 100 + year["day"]).astype(int))
        out.facts = [
            (tr("Town"), kept["name"], "info"),
            (tr("The wind comes most from"), localized(
                f"{WAYS[first]} ({most:.0%})"), "info"),
            (tr("Mean wind"), localized(f"{np.nanmean(wind):.1f} m/s"),
             "info"),
            (tr("Still air"), localized(f"{1 - blows.sum() / total:.0%}"),
             "info"),
            (tr("Mean temperature"), localized(f"{now['mean']:.1f} °C"),
             "info")]
        rows, lines = [], ([], [], [])
        for m, name in enumerate(MONTHS, 1):
            at = month == m
            if not at.any():
                continue
            ta = year["ta"][at]
            days = year["day"][at].astype(int)
            by_day = [ta[days == k] for k in np.unique(days)]
            high = float(np.mean([np.nanmax(v) for v in by_day]))
            low = float(np.mean([np.nanmin(v) for v in by_day]))
            mean = float(np.nanmean(ta))
            for line, v in zip(lines, (high, mean, low)):
                line.append([m, v])
            rows.append([tr(name), number(mean, 1), number(high, 1),
                         number(low, 1), number(float(np.nanmean(
                             year["rh"][at])), 0),
                         number(float(np.nanmean(year["ws"][at])), 1),
                         number(year["ghi"][at].sum() / 1000 / len(by_day),
                                2)])
        out.tables = [
            Table(tr("Month by month"), [
                tr("Month"), tr("Mean (°C)"), tr("Afternoons (°C)"),
                tr("Nights (°C)"), tr("Humidity (%)"), tr("Wind (m/s)"),
                tr("Sun (kWh/m² a day)")], rows),
            Table(tr("Heat of the year"), ["", tr("Value")],
                  heat_rows(now)),
            Table(tr("Rose of the winds"), [tr("From"), *(
                localized(f"{a:g} – {b:g} m/s") if b < 99 else tr(
                    "Over {n} m/s", n=8) for a, b in steps), tr("All (%)")],
                [[WAYS[n], *(number(v * 100, 1) for v in share[:, n]),
                  number(share[:, n].sum() * 100, 1)] for n in range(16)])]
        out.plots = [Plot(tr("Temperature of the months"), tr("Month"), "°C",
                          [(tr("Afternoons"), lines[0], CUT, "line"),
                           (tr("Mean"), lines[1], DESIGN, "line"),
                           (tr("Nights"), lines[2], FILL, "line")])]
        return out


@study
class Comfort(Study):
    sees = north = True
    key, name, icon = "comfort", "Comfort Outdoors", "sun"
    about = ("How a person feels on the ground between the buildings — sun, "
             "shade, sky, humidity and wind — over the hours of the year.")
    pick = "none"
    fields = (
        Field("ask", "What is shown", "hot", "choice", (
            ("hot", "Share of the hours too hot"),
            ("fine", "Share of the hours comfortable"),
            ("cold", "Share of the hours too cold"),
            ("mean", "Mean temperature it feels like"))),
        Field("season", "Months counted", "all", "choice",
              Weather.fields[2].choices),
        Field("first", "From the hour", 8, "number", most=23),
        Field("last", "To the hour", 18, "number", least=1, most=24),
        Field("fine", "Squares of", 3.0, least=0.5),
        Field("wide", "Round the buildings, as far as", 40.0, least=1.0))

    def hours(self, year, d) -> np.ndarray:
        some = (year["hour"] > d["first"]) & (year["hour"] <= d["last"])
        if d["season"] != "all":
            some &= np.isin(year["month"], {
                "hot": (12, 1, 2), "mild": (3, 4, 5), "cold": (6, 7, 8),
                "warm": (9, 10, 11)}[d["season"]])
        return some

    def make(self, on, d):
        year = site_weather.of(on.terrain)
        if year is None:
            return no_weather()
        there = buildings(on)
        some = self.hours(year, d)
        if not some.any():
            return Made(notes=[tr("There is no hour between those")])
        now = {k: v[some] for k, v in year.items()}
        walls = [shapely.Polygon(b["pts"]).buffer(0) for b in there]
        zone = shapely.intersection(on.outline, shapely.union_all(
            walls).buffer(d["wide"])) if walls else on.outline
        if walls:
            zone = shapely.difference(zone, shapely.union_all(walls))
        out = Made()
        if zone.is_empty:
            return Made(notes=[tr("There is no ground there")])
        x0, y0, x1, y1 = zone.bounds
        cell = max(d["fine"], math.sqrt((x1 - x0) * (y1 - y0) / 6000))
        if cell > d["fine"] * 1.01:
            out.notes.append(tr("The squares are {size} m: smaller ones "
                                "would be too many", size=number(cell, 1)))
        cx, cy = np.meshgrid(np.arange(x0 + cell / 2, x1, cell),
                             np.arange(y0 + cell / 2, y1, cell))
        at = shapely.contains_xy(zone, cx.ravel(), cy.ravel())
        spots = np.column_stack([cx.ravel()[at], cy.ravel()[at]])
        if not len(spots):
            return Made(notes=[tr("There is no ground there")])
        eyes = np.column_stack([spots, np.array(on.heights(spots)) + 1.1])
        high = site_weather.horizon(eyes, there)
        sky = site_weather.open_sky(high)
        # (what it feels like changes little with the sky seen: from a few)
        few = np.linspace(0, 1, 6)
        table = np.array([[site_weather.feels(
            now["ta"], site_weather.radiant(now, sun, s), now["ws"],
            now["rh"]) for s in few] for sun in (0.0, 1.0)])
        if np.isnan(table).all(2).any():
            return Made(notes=[tr("The weather file has no temperature or "
                                  "humidity for those hours")])
        low = np.minimum((sky * 5).astype(int), 4)
        part = (sky * 5 - low)[:, None]
        value = np.zeros(len(spots))
        for k in range(0, len(spots), 400):
            these = slice(k, k + 400)
            sun = site_weather.lit(high[these], now).astype(int)
            t = np.arange(sun.shape[1])
            felt = (table[sun, low[these, None], t] * (1 - part[these])
                    + table[sun, low[these, None] + 1, t] * part[these])
            value[these] = (np.nanmean(felt, 1) if d["ask"] == "mean" else (
                (felt > 32) if d["ask"] == "hot" else (felt < 9)
                if d["ask"] == "cold" else (felt >= 9) & (felt <= 26)
            ).sum(1) / np.maximum((~np.isnan(felt)).sum(1), 1))
        open_ = table[1, 5]
        lowest, highest = float(value.min()), float(value.max())
        span = max(highest - lowest, 1e-9)
        tones = ((0.20, 0.40, 0.75), (0.35, 0.70, 0.75), (0.60, 0.80, 0.45),
                 (0.96, 0.75, 0.25), (0.85, 0.30, 0.20))
        if d["ask"] == "fine":
            tones = tones[::-1]

        def said(v):
            return (localized(f"{v:.1f} °C") if d["ask"] == "mean"
                    else localized(f"{v:.0%}" if span > 0.05
                                   else f"{v:.1%}"))
        of = np.minimum(((value - lowest) / span * 5).astype(int), 4)
        rows = []
        for k, tone in enumerate(tones):
            mine = spots[of == k]
            name = (f"{said(lowest + span * k / 5)} – "
                    f"{said(lowest + span * (k + 1) / 5)}")
            rows.append([name, number(len(mine) * cell * cell, 0)])
            if len(mine):
                out.flat.append((shapes.draped(on, shapely.intersection(
                    zone, shapely.union_all(shapely.box(
                        mine[:, 0] - cell / 2, mine[:, 1] - cell / 2,
                        mine[:, 0] + cell / 2, mine[:, 1] + cell / 2),
                        grid_size=1e-4)), 0.05), shapes.paint(
                            name, tone, opacity=0.65)))
        best, worst = spots[value.argmin()], spots[value.argmax()]
        for p, v in ((best, lowest), (worst, highest)):
            out.labels.append((said(v), (*p, on.heights([p])[0] + 1.0)))
        names = (tr("Extreme cold"), tr("Very strong cold"),
                 tr("Strong cold"), tr("Moderate cold"), tr("Slight cold"),
                 tr("Comfortable"), tr("Moderate heat"), tr("Strong heat"),
                 tr("Very strong heat"), tr("Extreme heat"))
        edges = (-40, -27, -13, 0, 9, 26, 32, 38, 46)

        def counted(felt):
            felt = felt[~np.isnan(felt)]
            return np.bincount(np.searchsorted(edges, felt),
                               minlength=10) / max(len(felt), 1) * 100
        sun, shade = counted(open_), counted(table[0, 3])
        out.facts = [
            (tr("Least"), said(lowest), "info"),
            (tr("Most"), said(highest), "info"),
            (tr("Mean"), said(float(value.mean())), "info"),
            (tr("Hours counted"), str(int(some.sum())), "info")]
        out.tables = [
            Table(tr("How it feels (%)"), [
                tr("Feels"), tr("In the open sun"), tr("In the shade")],
                [[n, number(a, 1), number(b, 1)] for n, a, b in zip(
                    names, sun, shade) if a or b]),
            Table(tr("On the ground"), [tr("Value"), tr("Area (m²)")],
                  rows)]
        if not there:
            out.notes.append(tr("There is no building on the site: it is the "
                                "same everywhere"))
        return out


@study
class SunEnergy(Study):
    sees = north = True
    key, name, icon = "sunenergy", "Sun on Roofs and Walls", "array"
    about = ("How much energy panels on the roof and on each wall of the "
             "buildings would give in a year, shade included.")
    pick = "none"
    fields = (
        Field("eff", "Share of the sun a panel turns into energy", 0.20,
              "percent", least=0.01, most=0.5),
        Field("roof", "Share of the roofs with panels", 0.6, "percent",
              most=1.0),
        Field("wall", "Share of the walls with panels", 0.0, "percent",
              most=1.0))

    def make(self, on, d):
        year = site_weather.of(on.terrain)
        if year is None:
            return no_weather()
        there = buildings(on)
        if not there:
            return Made(notes=[tr("Put a building on the site first")])
        found = []
        for b in there:
            ring = shapely.normalize(shapely.Polygon(b["pts"]).buffer(0))
            ring = shapely.set_precision(ring, 1e-6)
            xy = np.array(ring.exterior.coords[:-1])
            if shapely.is_ccw(ring.exterior):
                xy = xy[::-1]              # clockwise: the outside at the left
            x0, y0, x1, y1 = ring.bounds
            gx, gy = np.meshgrid(x0 + (np.arange(5) + 0.5) / 5 * (x1 - x0),
                                 y0 + (np.arange(5) + 0.5) / 5 * (y1 - y0))
            on_it = shapely.contains_xy(ring, gx.ravel(), gy.ravel())
            spots = np.column_stack([gx.ravel()[on_it], gy.ravel()[on_it]])
            if not len(spots):
                spots = np.array(ring.representative_point().coords)
            faces = [(tr("Roof"), 0.0, 180.0, ring.area, np.column_stack([
                spots, np.full(len(spots), b["top"] + 1e-3)]),
                shapes.flat(ring, b["top"] + 0.06))]
            north = north_of(on.terrain)
            ways = (tr("North"), tr("Northeast"), tr("East"),
                    tr("Southeast"), tr("South"), tr("Southwest"),
                    tr("West"), tr("Northwest"))
            high = b["top"] - b["z0"]
            for p, q in zip(xy, np.roll(xy, -1, 0)):
                long = math.dist(p, q)
                if long < 0.3:
                    continue
                along = (q - p) / long
                away = np.array((-along[1], along[0]))
                azimuth = math.degrees(math.atan2(*away)) % 360
                points = [(*(p + along * long * t + away * 0.02),
                           b["z0"] + high * up)
                          for t in (1 / 6, 1 / 2, 5 / 6) for up in (0.25,
                                                                    0.75)]
                a, c = p + away * 0.04, q + away * 0.04
                quad = np.array([
                    [(*a, b["z0"]), (*c, b["z0"]), (*c, b["top"])],
                    [(*a, b["z0"]), (*c, b["top"]), (*a, b["top"])]])
                faces.append((ways[round((azimuth - north) / 45) % 8], 90.0, azimuth,
                              long * high, np.array(points), quad))
            for name, tilt, azimuth, area, points, drawn in faces:
                top = site_weather.horizon(points, there)
                sky = float(site_weather.open_sky(
                    top, azimuth if tilt else None).mean())
                sun = site_weather.lit(top, year).mean(0)
                gives = site_weather.energy(year, tilt, azimuth, sun, sky)
                free = site_weather.energy(year, tilt, azimuth)["total"]
                found.append((b["name"], name, tilt, area, gives["total"]
                              * d["eff"], 1 - gives["total"] / max(free,
                                                                   1e-9),
                              gives["months"], drawn))
        most = max((f[4] for f in found), default=0.0)
        if most < 1e-6:
            return Made(notes=[tr("The weather file has no sun in it")])
        out, rows, months = Made(), [], np.zeros(12)
        tones = ((0.25, 0.30, 0.60), (0.35, 0.55, 0.75), (0.65, 0.78, 0.50),
                 (0.97, 0.80, 0.30), (0.93, 0.45, 0.15))
        whole = {0.0: 0.0, 90.0: 0.0}
        for b, name, tilt, area, each, lost, by, drawn in found:
            k = min(int(each / most * 5), 4)
            out.flat.append((drawn, shapes.paint(localized(
                f"{most * k / 5:.0f} – {most * (k + 1) / 5:.0f} kWh/m²"),
                tones[k])))
            share = area * (d["wall"] if tilt else d["roof"])
            whole[tilt] += each * share
            months += np.array(by) * d["eff"] * share
            rows.append([b, name, number(area, 1), number(each, 0),
                         number(lost * 100, 1), number(each * share, 0)])
        out.facts = [
            (tr("Energy of the roofs a year"), localized(
                f"{whole[0.0] / 1000:.1f} MWh"), "info"),
            (tr("Energy of the walls a year"), localized(
                f"{whole[90.0] / 1000:.1f} MWh"), "info")]
        out.tables = [
            Table(tr("Sun on Roofs and Walls"), [
                tr("Building"), tr("Faces"), tr("Area (m²)"),
                tr("Each m² of panel gives (kWh a year)"),
                tr("Lost to shade (%)"), tr("Energy a year (kWh)")], rows)]
        out.plots = [Plot(tr("Energy month by month"), tr("Month"), "kWh", [
            (tr("Energy"), [[m, v] for m, v in enumerate(months.tolist(),
                                                         1)], DESIGN,
             "bars")])]
        return out


#: What burns, and how much of the most.
FUELS = {"none": 0.0, "urban": 0.25, "grass": 0.5, "shrub": 0.8,
         "woodland": 0.9, "forest": 1.0}


@study
class Risks(Study):
    sees = True
    key, name, icon = "risks", "Heat, Flood and Fire to Come", "sun"
    about = ("The site today and with the climate you type: click the house, "
             "then the nearest vegetation. A first look, not a report.")
    pick = "two"
    fields = (
        Field("days", "Afternoons hotter by (°C)", 2.5, "number", least=-10,
              most=15),
        Field("nights", "Nights hotter by (°C)", 2.0, "number", least=-10,
              most=15),
        Field("source", "The water comes from", "river", "choice", (
            ("river", "River or rain"), ("coastal", "Sea"),
            ("both", "Both"))),
        Field("flood", "Flood level today", 0.0, least=None),
        Field("deep", "Depth of the flood today", 1.0),
        Field("rain", "The strongest rain grows", 0.20, "percent",
              least=-0.9, most=5.0),
        Field("sea", "The sea rises", 0.5, least=-2.0, most=10.0,
              when=lambda d: d["source"] != "river"),
        Field("spare", "Height to spare over the water", 0.5),
        Field("fuel", "Vegetation", "grass", "choice", (
            ("none", "None"), ("urban", "Gardens"), ("grass", "Grassland"),
            ("shrub", "Shrubs"), ("woodland", "Open wood"),
            ("forest", "Forest"))),
        Field("weather", "Fire weather gets worse by", 0.2, "percent",
              least=-1.0, most=5.0))

    def start(self, on, d):
        if d["flood"]:
            return d
        tris = on.heights(shapely.get_coordinates(on.outline))
        return {**d, "flood": round(min(tris) + 1.0, 2)}

    def make(self, on, d):
        house, wood = (p[:2] for p in d["pts"][:2])
        zh, zw = on.heights([house, wood])
        out = Made()
        # ---- water
        rise = 0.0
        if d["source"] != "river":
            rise += d["sea"]
        if d["source"] != "coastal":        # Q as the rain, h as Q^0.6
            rise += d["deep"] * ((1 + d["rain"]) ** 0.6 - 1)
        later = d["flood"] + rise
        for level, tone, name in (
                (later, (0.35, 0.60, 0.90), tr("Water to come")),
                (d["flood"], (0.15, 0.35, 0.70), tr("Water today"))):
            wet = under(on, level)
            if len(wet):
                out.flat.append((wet, shapes.paint(name, tone, opacity=0.5)))
        safe = later + d["spare"]
        # ---- fire
        far = math.dist(house, wood)
        up = math.degrees(math.atan2(zh - zw, max(far, 0.1)))
        index = (10 * FUELS[d["fuel"]] * 2 ** (max(0, min(20, up)) / 10)
                 * min(1, 10 / max(far, 0.1)))
        bands = ((0.5, tr("Very low")), (1.5, tr("Low")),
                 (3, tr("Moderate")), (6, tr("High")), (10, tr("Very high")),
                 (math.inf, tr("Extreme")))

        def band(v):
            return next(name for most, name in bands if v < most)
        worse = index * max(0, 1 + d["weather"])
        out.lines += [shapes.on_ground(on, [house, wood]),
                      [(*house, zh), (*house, safe)]]
        out.labels = [(tr("House"), (*house, max(zh, safe))),
                      (tr("Vegetation"), (*wood, zw + 1))]
        out.facts = [
            (tr("Flood level to come"), later, "length"),
            (tr("Floor of the house no lower than"), safe, "length"),
            (tr("Ground at the house"), zh, "length"),
            (tr("Fire today"), f"{band(index)} ({number(index, 1)})",
             "info"),
            (tr("Fire to come"), f"{band(worse)} ({number(worse, 1)})",
             "info")]
        if zh < d["flood"]:
            out.notes.append(tr("The house is under the flood of today"))
        elif zh < later:
            out.notes.append(tr("The house will be under the flood to come"))
        out.tables = [Table(tr("Flood and fire"), [
            "", tr("Today"), tr("To come")], [
            [tr("Flood level"), number(d["flood"]), number(later)],
            [tr("Water at the house (m)"), number(max(0, d["flood"] - zh)),
             number(max(0, later - zh))],
            [tr("Fire"), band(index), band(worse)],
            [tr("House to vegetation (m)"), number(far, 1),
             number(far, 1)],
            [tr("Climb of the fire (degrees)"), number(max(0, up), 1),
             number(max(0, up), 1)]])]
        # ---- heat
        year = site_weather.of(on.terrain)
        if year is None:
            out.notes.append(tr("With the weather file (EPW) of the town the "
                                "heat is told too"))
            return out
        ta, month = year["ta"], year["month"].astype(int)
        day = month * 100 + year["day"].astype(int)
        hotter = ta.copy()
        mean = (d["days"] + d["nights"]) / 2
        for m in range(1, 13):          # moved and stretched (Belcher 2005)
            at = month == m
            if not at.any():
                continue
            by = [ta[at & (day == k)] for k in np.unique(day[at])]
            span = np.mean([np.nanmax(v) - np.nanmin(v) for v in by])
            grow = (d["days"] - d["nights"]) / span if span > 0.5 else 0.0
            hotter[at] += mean + grow * (ta[at] - np.nanmean(ta[at]))
        now, then = summary(ta, day), summary(hotter, day)
        out.tables.append(Table(tr("Heat of the year"), [
            "", tr("Today"), tr("To come")], heat_rows(now, then)))
        out.facts.append((tr("Hours at 30 °C or more"),
                          f"{now['over30']} → {then['over30']}", "info"))
        return out


def under(on, level: float) -> np.ndarray:
    """The surface of still water at ``level`` over the terrain."""
    from core import roads
    tris, _owner = roads.built(on.terrain)
    below = tris[:, :, 2] < level
    count = below.sum(1)
    whole = tris[count == 3].copy()
    rows = [whole]
    for alone, sign in ((1, True), (2, False)):
        some = tris[count == alone]
        if not len(some):
            continue
        # the corner that is by itself comes first
        first = (below[count == alone] == sign).argmax(1)
        turn = (first[:, None] + np.arange(3)) % 3
        a, b, c = np.moveaxis(some[np.arange(len(some))[:, None], turn], 1,
                              0)
        ab = a + (b - a) * ((level - a[:, 2]) / (b[:, 2] - a[:, 2]))[:, None]
        ac = a + (c - a) * ((level - a[:, 2]) / (c[:, 2] - a[:, 2]))[:, None]
        rows += ([np.stack([a, ab, ac], 1)] if sign else
                 [np.stack([ab, b, c], 1), np.stack([ab, c, ac], 1)])
    out = np.concatenate(rows)
    out[:, :, 2] = level
    return out

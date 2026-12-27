# SPDX-License-Identifier: GPL-3.0-or-later
"""The weather of the place of a terrain: a typical year, hour by hour, from an
EnergyPlus file (EPW), kept in the terrain; and what is told from it — where
the sun is, what panels give, how a person outdoors feels it. The formulas are
CivilCraft's (Apache-2.0), over whole years at a time."""
from __future__ import annotations

import base64
import re
import zlib

import numpy as np

from core.history import Command

KEY = "weather"
#: What is kept of each hour, and how fine.
KEPT = (("month", 1), ("day", 1), ("hour", 1), ("ta", 10), ("td", 10),
        ("rh", 1), ("ghi", 1), ("dni", 1), ("dhi", 1), ("ir", 1), ("wd", 1),
        ("ws", 10))
MISSING = -32768


class WeatherError(ValueError):
    """The file is not a year of weather."""


def read(text: str) -> dict:
    """What is kept of an EPW file."""
    lines = text.replace("\r", "").split("\n")
    place = next((x.split(",") for x in lines
                  if x.upper().startswith("LOCATION,")), None)
    first = next((k for k, x in enumerate(lines)
                  if x.upper().startswith("DATA PERIODS")), None)
    try:
        lat, lon, zone = (float(place[k]) for k in (6, 7, 8))
    except (TypeError, IndexError, ValueError):
        raise WeatherError("place") from None
    if first is None or abs(lat) > 90 or abs(lon) > 180 or abs(zone) > 14:
        raise WeatherError("place")

    def value(cells, at, most):
        try:
            v = float(cells[at])
        except ValueError:
            return np.nan
        return v if abs(v) < most else np.nan
    rows = []
    for line in lines[first + 1:]:
        c = line.split(",")
        if len(c) < 22:
            continue
        try:
            when = [int(float(c[k])) for k in (1, 2, 3)]
        except ValueError:
            raise WeatherError("hours") from None
        if not (1 <= when[0] <= 12 and 1 <= when[1] <= 31
                and 1 <= when[2] <= 24):
            raise WeatherError("hours")
        rows.append([*when,
                     value(c, 6, 90), value(c, 7, 90), value(c, 8, 999),
                     *(np.nan_to_num(value(c, k, 9999))
                       for k in (13, 14, 15)), value(c, 12, 9999),
                     value(c, 20, 999), value(c, 21, 99)])
    if len(rows) < 24 * 28:
        raise WeatherError("short")
    table = np.array(rows) * [fine for _k, fine in KEPT]
    kept = np.where(np.isnan(table), MISSING, np.round(table)).astype("<i2")
    return {"name": " ".join(x.strip() for x in (place[1], place[3])
                             if x.strip() and x.strip() != "-"),
            "lat": lat, "lon": lon, "zone": zone,
            "year": base64.b64encode(zlib.compress(
                kept.T.tobytes(), 9)).decode()}


_YEARS: dict = {}


def of(terrain):
    """The hours of the weather of ``terrain`` — ``{column: values}``, with
    ``azimuth`` and ``altitude`` of the sun — or None."""
    kept = (terrain.ext or {}).get(KEY) if getattr(
        terrain, "ext", None) else None
    if not kept:
        return None
    from core.site_studies import north_of
    north = round(north_of(terrain), 6)
    name = kept["year"], kept["lat"], kept["lon"], kept["zone"], north
    if name not in _YEARS:
        _YEARS.clear()
        table = np.frombuffer(zlib.decompress(base64.b64decode(
            kept["year"])), "<i2").reshape(len(KEPT), -1).astype(float)
        table[table == MISSING] = np.nan
        year = {k: row / fine for (k, fine), row in zip(KEPT, table)}
        year["azimuth"], year["altitude"] = sun(
            year["month"], year["day"], year["hour"] - 0.5 - kept["zone"],
            kept["lat"], kept["lon"])
        # (as the model is laid: its green axis may not point to the north)
        year["azimuth"] = (year["azimuth"] + north) % 360
        _YEARS[name] = year
    return _YEARS[name]


class WeatherCommand(Command):
    """Another weather for a terrain; what looks at it is made again."""

    keeps_paint = True

    def __init__(self, terrain, weather) -> None:
        self.terrain, self.weather = terrain, weather
        self._before = self._others = None

    def do(self, scene) -> None:
        from core import terrain_platform as tp
        from core.site_studies.commands import _Others
        if self._others is None:
            self._before = self.terrain.ext
            self._others = _Others(self.terrain, None)
        self.terrain.ext = {**(self._before or {}), KEY: self.weather}
        try:
            self._others.now()
        except Exception:
            self.terrain.ext = self._before
            self._others.back()
            raise
        tp._dirty(scene)

    def undo(self, scene) -> None:
        from core import terrain_platform as tp
        self.terrain.ext = self._before
        self._others.back()
        tp._dirty(scene)


def sun(month, day, hour, lat, lon) -> tuple:
    """``(azimuth, altitude)`` in degrees at those hours (UTC, of 2020)."""
    start = np.array([0, 31, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335])
    days = start[np.asarray(month, int) - 1] + np.asarray(day) - 1
    t = (2458849.5 + days + hour / 24 - 2451545) / 36525
    rad = np.pi / 180
    mean = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360
    m = (357.52911 + t * (35999.05029 - 0.0001537 * t)) * rad
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    c = (np.sin(m) * (1.914602 - t * (0.004817 + 0.000014 * t))
         + np.sin(2 * m) * (0.019993 - 0.000101 * t)
         + np.sin(3 * m) * 0.000289)
    omega = (125.04 - 1934.136 * t) * rad
    lam = (mean + c - 0.00569 - 0.00478 * np.sin(omega)) * rad
    eps = (23 + (26 + (21.448 - t * (46.815 + t * (
        0.00059 - t * 0.001813))) / 60) / 60 + 0.00256 * np.cos(omega)) * rad
    decl = np.arcsin(np.sin(eps) * np.sin(lam))
    y = np.tan(eps / 2) ** 2
    two = 2 * mean * rad
    eot = 4 / rad * (y * np.sin(two) - 2 * e * np.sin(m)
                     + 4 * e * y * np.sin(m) * np.cos(two)
                     - 0.5 * y * y * np.sin(2 * two)
                     - 1.25 * e * e * np.sin(2 * m))
    ha = ((((hour % 24) * 60 + eot + 4 * lon) % 1440) / 4 - 180) * rad
    phi = lat * rad
    zen = np.arccos(np.clip(np.sin(phi) * np.sin(decl) + np.cos(phi)
                            * np.cos(decl) * np.cos(ha), -1, 1))
    side = np.arccos(np.clip(
        (np.sin(phi) * np.cos(zen) - np.sin(decl))
        / np.maximum(np.cos(phi) * np.sin(zen), 1e-12), -1, 1)) / rad
    azimuth = np.where(ha > 0, (side + 180) % 360, (540 - side) % 360)
    high = 90 - zen / rad
    tan = np.tan(np.where(np.abs(high) < 1e-6, 1e-6, high) * rad)
    bent = np.where(high > 85, 0.0, np.where(
        high > 5, 58.1 / tan - 0.07 / tan ** 3 + 0.000086 / tan ** 5,
        np.where(high > -0.575, 1735 + high * (-518.2 + high * (
            103.4 + high * (-12.79 + high * 0.711))), -20.774 / tan)))
    return azimuth, high + bent / 3600


# ---- What stands in the way of the sky ---------------------------------------

#: The sky is looked at in so many directions round.
AROUND = 120


def horizon(spots, buildings) -> np.ndarray:
    """How high the buildings stand round each of ``spots`` (N, 3), in
    degrees for each direction, clockwise from the north: ``(N, AROUND)``."""
    spots = np.asarray(spots, float)
    way = np.radians((np.arange(AROUND) + 0.5) * 360 / AROUND)
    dx, dy = np.sin(way), np.cos(way)
    out = np.zeros((len(spots), AROUND))
    for b in buildings:
        ring = np.asarray(b["pts"], float)
        for a, c in zip(ring, np.roll(ring, -1, 0)):
            ex, ey = c - a
            ax, ay = a[0] - spots[:, 0:1], a[1] - spots[:, 1:2]
            det = dx * ey - dy * ex
            det = np.where(np.abs(det) < 1e-12, 1e-12, det)
            far = (ax * ey - ay * ex) / det
            u = (ax * dy - ay * dx) / det
            hit = (far > 1e-6) & (u >= 0) & (u <= 1)
            up = np.degrees(np.arctan2(b["top"] - spots[:, 2:3],
                                       np.maximum(far, 1e-6)))
            out = np.where(hit & (up > out), up, out)
    return out


def open_sky(high, facing=None) -> np.ndarray:
    """The share of the sky each place sees; ``facing`` (degrees) for one on
    a wall."""
    seen = np.cos(np.radians(high)) ** 2
    if facing is None:
        return seen.mean(-1)
    way = (np.arange(AROUND) + 0.5) * 360 / AROUND
    front = np.cos(np.radians(way - facing)) > 0
    return seen[..., front].mean(-1)


def lit(high, year) -> np.ndarray:
    """Whether the sun reaches each place at each hour: ``(N, hours)``."""
    at = (year["azimuth"] / 360 * AROUND).astype(int) % AROUND
    return year["altitude"] > np.maximum(high[:, at], 0)


# ---- Energy --------------------------------------------------------------------

def energy(year, tilt: float, azimuth: float, reached=1.0, sky=1.0) -> dict:
    """What 1 kWp gives in the year, tilted so (0 flat, 90 a wall): ``total``
    (kWh) and by ``months``."""
    b, z = np.radians(tilt), np.radians(90 - year["altitude"])
    cos = np.clip(np.cos(z) * np.cos(b) + np.sin(z) * np.sin(b) * np.cos(
        np.radians(year["azimuth"] - azimuth)), 0, None)
    cos = np.where(year["altitude"] > 0, cos, 0)
    enters = np.where(cos > 0, np.clip(
        1 - 0.05 * (1 / np.maximum(cos, 1e-9) - 1), 0, None), 0)
    poa = (year["dni"] * cos * enters * reached
           + year["dhi"] * (1 + np.cos(b)) / 2 * sky
           + year["ghi"] * 0.2 * (1 - np.cos(b)) / 2)
    warm = np.nan_to_num(year["ta"], nan=20.0) + 25 / 800 * poa
    gives = np.clip(poa / 1000 * (1 - 0.004 * (warm - 25)), 0, None) \
        * 0.86 * 0.96
    return {"total": float(gives.sum()), "months": [
        float(gives[year["month"] == m].sum()) for m in range(1, 13)]}


# ---- How it feels ----------------------------------------------------------------

_TERMS = None


def _terms():
    """The published terms of the index (UTCI): ``(factors, powers)``."""
    global _TERMS
    if _TERMS is None:
        from core.paths import app_root
        rows = np.array([[float(v) for v in line.split()] for line in (
            app_root() / "vendor" / "civilcraft" / "utci.txt").read_text()
            .splitlines() if line and line[0] != "#"])
        _TERMS = rows[:, 0], rows[:, 1:].astype(int)
    return _TERMS


def feels(ta, radiant, wind, rh) -> np.ndarray:
    """The temperature it feels like outdoors (UTCI, °C); NaN out of what
    the index covers."""
    ta, radiant, wind, rh = np.broadcast_arrays(ta, radiant, wind, rh)
    wind = np.clip(np.nan_to_num(wind, nan=0.5), 0.5, 17)
    k = ta + 273.15
    g = (-2836.5744, -6028.076559, 19.54263612, -0.02737830188,
         0.000016261698, 7.0229056e-10, -1.8680009e-13)
    e = 2.7150305 * np.log(k)
    for n, f in enumerate(g):
        e = e + f * k ** (n - 2.0)
    pa = np.exp(e) * 0.01 * np.clip(rh, 0, 100) / 100 / 10
    more = radiant - ta
    powers = [[np.ones_like(ta)] for _k in range(4)]
    for mine, v in zip(powers, (ta, wind, more, pa)):
        for _n in range(6):
            mine.append(mine[-1] * v)
    out = np.zeros_like(ta)
    for f, (a, b, c, d) in zip(*_terms()):
        out += f * powers[0][a] * powers[1][b] * powers[2][c] * powers[3][d]
    good = ((ta >= -50) & (ta <= 50) & (more >= -30) & (more <= 70)
            & (pa <= 5))
    return np.where(good, out, np.nan)


def radiant(year, reached, sky, ground: float = 0.2) -> np.ndarray:
    """The mean temperature of what a person standing sees round (°C)."""
    ta, high = year["ta"], np.clip(year["altitude"], 0, None)
    black = 5.670374419e-8 * (ta + 273.15) ** 4
    body = np.where(year["altitude"] > 0, 0.308 * np.cos(np.radians(
        high * (0.998 - high * high / 50000))), 0)
    dew = np.where(np.isnan(year["td"]), ta - (100 - year["rh"]) / 5,
                   year["td"])
    down = np.where(np.isnan(year["ir"]), (
        0.711 + 0.0056 * dew + 7.3e-5 * dew * dew) * black, year["ir"])
    short = 0.7 * (0.5 * sky * year["dhi"] + 0.5 * ground * year["ghi"]
                   + body * year["dni"] * reached)
    long = 0.97 * (0.5 * sky * down + 0.5 * (1 - sky) * black + 0.5 * black)
    return ((short + long) / (0.97 * 5.670374419e-8)) ** 0.25 - 273.15

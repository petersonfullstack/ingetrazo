# SPDX-License-Identifier: GPL-3.0-or-later
"""What is on a map — points, lines and areas, each with its row of columns —
from files (shapefile, GeoPackage, GeoJSON, KML) and from OpenStreetMap around
a site."""
from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import shapely

#: ``{"kind": "points" | "lines" | "areas", "spots": [(lat, lon)], "row"}``,
#: and ``"holes"``, lists of spots, of an area that has them
KINDS = {0: "points", 1: "lines", 3: "areas"}


class MapError(ValueError):
    """The file cannot be placed: its text says why."""


def _parts(shape, row, spot) -> list:
    out = []
    for part in shapely.get_parts(shape, return_index=False):
        if part.geom_type in ("GeometryCollection", "MultiPolygon",
                              "MultiLineString", "MultiPoint"):
            out += _parts(part, row, spot)
            continue
        kind = KINDS.get(shapely.get_type_id(part))
        if kind is None:
            continue
        line = part.exterior if kind == "areas" else part
        spots = [spot(p) for p in line.coords]
        out.append({"kind": kind, "row": dict(row), "spots": (
            spots[:-1] if kind == "areas" else spots)})
        if kind == "areas" and part.interiors:
            out[-1]["holes"] = [[spot(p) for p in ring.coords[:-1]]
                                for ring in part.interiors]
    return out


def _with_holes(rings, row) -> list:
    """The areas of loose rings: one inside another is a hole of it, and
    one inside a hole is an area again."""
    rings = [r[:-1] if r[0] == r[-1] else r for r in rings if len(r) > 2]
    shapes = [shapely.make_valid(shapely.Polygon(r)) for r in rings
              if len(r) > 2]
    rings = [r for r in rings if len(r) > 2]
    order = sorted(range(len(rings)), key=lambda k: -shapes[k].area)
    out: dict = {}
    depth: dict = {}
    for n, k in enumerate(order):
        at = shapes[k].representative_point()
        round_ = [j for j in order[:n] if shapes[j].contains(at)]
        depth[k] = len(round_)
        if len(round_) % 2:
            owner = max((j for j in round_ if not depth[j] % 2),
                        key=lambda j: depth[j])
            out[owner].setdefault("holes", []).append(rings[k])
        else:
            out[k] = {"kind": "areas", "row": dict(row), "spots": rings[k]}
    return list(out.values())


def _whole(features) -> list:
    """Those with as many good points as their kind takes."""
    least = {"points": 1, "lines": 2, "areas": 3}
    return [f for f in features if len(f["spots"]) >= least[f["kind"]]
            and all(math.isfinite(a) and math.isfinite(b)
                    and abs(a) <= 90 and abs(b) <= 360
                    for a, b in f["spots"])]


def _to_degrees(where):
    from georef.datum import utm_inverse
    if where == "degrees":
        return lambda p: (p[1], p[0])
    if where is None:
        raise MapError("projection")
    return lambda p: utm_inverse(p[0], p[1], where[1], where[2])


def load(path) -> list:
    """``[(name, features)]`` of a file."""
    return [(name, _whole(found)) for name, found in _load(path)]


def _load(path) -> list:
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".gpkg":
        from formats import geopackage
        return [(name, [f for shape, row in rows
                        for f in _parts(shape, row, _to_degrees(where))])
                for name, where, rows in geopackage.read(path)]
    if ext == ".shp":
        from formats import shapefile
        spot = _to_degrees(shapefile.projection(path))
        kinds = {shapefile.POINT: "points", shapefile.LINE: "lines",
                 shapefile.AREA: "areas"}
        out = []
        for s in shapefile.read(path):
            parts = [[spot(p) for p in part] for part in s.parts if part]
            out += (_with_holes(parts, s.row) if kinds[s.kind] == "areas"
                    else [{"kind": kinds[s.kind], "spots": part,
                           "row": dict(s.row)} for part in parts])
        return [(path.stem, out)]
    if ext in (".kml", ".kmz"):
        return [(path.stem, _kml(path))]
    if ext == ".gpx":
        return [(path.stem, _gpx(path))]
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = data.get("features") if isinstance(data, dict) else None
    if rows is None:
        rows = [data]
    out = []
    for f in rows:
        geometry = f.get("geometry", f)
        if geometry:
            out += _parts(shapely.from_geojson(json.dumps(geometry)), {
                k: v if isinstance(v, (int, float, str)) or v is None
                else json.dumps(v, ensure_ascii=False)
                for k, v in (f.get("properties") or {}).items()},
                lambda p: (p[1], p[0]))
    return [(path.stem, out)]


def _gpx(path) -> list:
    """The marks and the ways a person walked with a GPS."""
    root = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", path.read_text(
        encoding="utf-8", errors="replace")))
    out = []

    def named(e, tag):
        return next((c.text or "" for c in e if c.tag.split("}")[-1] == tag),
                    "").strip()

    def spots(e, tag):
        return [(float(p.get("lat")), float(p.get("lon"))) for p in e.iter()
                if p.tag.split("}")[-1] == tag]
    for e in root.iter():
        tag = e.tag.split("}")[-1]
        if tag == "wpt":
            out.append({"kind": "points", "row": {
                "name": named(e, "name"), "height": named(e, "ele")},
                "spots": [(float(e.get("lat")), float(e.get("lon")))]})
        elif tag == "rte" and len(spots(e, "rtept")) > 1:
            out.append({"kind": "lines", "row": {"name": named(e, "name")},
                        "spots": spots(e, "rtept")})
        elif tag == "trk":
            for part in e:
                way = spots(part, "trkpt")
                if len(way) > 1:
                    out.append({"kind": "lines", "row": {
                        "name": named(e, "name")}, "spots": way})
    return out


def _kml(path) -> list:
    if path.suffix.lower() == ".kmz":
        import zipfile

        from core import zip_limits
        with zipfile.ZipFile(path) as zf:
            name = next(n for n in zf.namelist() if n.lower().endswith(
                ".kml"))
            text = zip_limits.read(zf, name).decode("utf-8", "replace")
    else:
        text = path.read_text(encoding="utf-8", errors="replace")
    root = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", text))
    out = []
    for mark in root.iter():
        if mark.tag.split("}")[-1] != "Placemark":
            continue
        row = {}
        for e in mark.iter():
            tag = e.tag.split("}")[-1]
            if tag == "name" and "name" not in row:
                row["name"] = (e.text or "").strip()
            elif tag in ("Data", "SimpleData"):
                value = e.text if tag == "SimpleData" else next(
                    (v.text for v in e if v.tag.endswith("value")), "")
                row[e.get("name") or "?"] = (value or "").strip()
        for e in mark.iter():
            tag = e.tag.split("}")[-1]
            if tag not in ("Point", "LineString", "Polygon"):
                continue
            rings = [[(float(c[1]), float(c[0])) for c in (
                t.split(",") for t in (where.text or "").split())
                if len(c) > 1] for where in e.iter()
                if where.tag.endswith("coordinates")]
            if tag == "Polygon":
                out += _with_holes([r for r in rings if r], row)
                continue
            spots = rings[0] if rings else []
            if spots:
                out.append({"kind": {"Point": "points", "LineString":
                                     "lines"}[tag],
                            "spots": spots, "row": row})
    return out


# ---- OpenStreetMap ---------------------------------------------------------------

OVERPASS = "https://overpass-api.de/api/interpreter"
CREDIT = "© OpenStreetMap contributors (ODbL)"


def question(south: float, west: float, north: float, east: float) -> str:
    """What is asked of OpenStreetMap: what is in a box."""
    box = f"({south:.6f},{west:.6f},{north:.6f},{east:.6f})"
    return ("[out:json][timeout:40];(" + "".join(f"way{what}{box};" for what
                                                 in (
        '["building"]', '["highway"]', '["waterway"]', '["natural"="water"]',
        '["natural"="wood"]', '["railway"]',
        '["landuse"~"^(grass|forest|meadow|village_green)$"]',
        '["leisure"~"^(park|garden|pitch)$"]'))
        + f'relation["building"]{box};);out geom;')


def _number(text):
    found = re.match(r"\s*(-?\d+(?:[.,]\d+)?)", str(text or ""))
    return float(found[1].replace(",", ".")) if found else None


#: How wide a street is, where the map does not say.
WIDTHS = {"motorway": 10.5, "trunk": 10.5, "primary": 10.0,
          "secondary": 9.0, "tertiary": 8.0, "residential": 7.0,
          "unclassified": 7.0, "living_street": 6.0, "service": 5.0}


def answer(data) -> dict:
    """``{"buildings" | "streets" | "water" | "green" | "rails": features}``
    of an answer of the service."""
    got, out = json.loads(data), {}
    if not got.get("elements") and "error" in str(got.get("remark")).lower():
        raise ValueError(got["remark"])
    for e in got.get("elements", []):
        tags = e.get("tags") or {}
        parts = [m for m in e.get("members", ()) if m.get("geometry")]
        rings = ([m["geometry"] for m in parts if m.get("role") == "outer"]
                 if e.get("type") == "relation" else [e.get("geometry")])
        holes = [[(p["lat"], p["lon"]) for p in m["geometry"] if p]
                 for m in parts if m.get("role") == "inner"]
        for ring in rings:
            spots = [(p["lat"], p["lon"]) for p in ring or () if p]
            if len(spots) < 2:
                continue
            closed = len(spots) > 3 and spots[0] == spots[-1]
            row = {"name": tags.get("name", "")}
            if "building" in tags and closed:
                floors = _number(tags.get("building:levels"))
                high = _number(tags.get("height")) or (
                    floors * 3.0 if floors else 6.0)
                what, kind = "buildings", "areas"
                row |= {"use": tags["building"], "height": high,
                        "floors": floors}
            elif "highway" in tags and not (closed
                                            and tags.get("area") == "yes"):
                lanes = _number(tags.get("lanes"))
                what, kind = "streets", "lines"
                row |= {"class": tags["highway"], "width": _number(
                    tags.get("width")) or (lanes * 3.5 if lanes else
                                           WIDTHS.get(tags["highway"], 2.0)),
                        "surface": tags.get("surface", "")}
            elif "railway" in tags and not closed:
                what, kind = "rails", "lines"
                row["class"] = tags["railway"]
            elif "waterway" in tags or tags.get("natural") == "water":
                what = "water"
                kind = "areas" if closed else "lines"
                row["class"] = tags.get("waterway", "water")
            elif closed:
                what, kind = "green", "areas"
                row["class"] = (tags.get("landuse") or tags.get("leisure")
                                or tags.get("natural"))
            else:
                continue
            if kind == "areas":
                out.setdefault(what, []).extend(_with_holes(
                    [spots, *(h for h in holes if shapely.Polygon(
                        spots).contains(shapely.Point(h[0])))], row))
            else:
                out.setdefault(what, []).append({
                    "kind": kind, "row": row, "spots": spots})
    return {what: _whole(found) for what, found in out.items()}


def ask(owner, box, done, failed) -> None:
    """Ask OpenStreetMap what is in ``box`` (south, west, north, east):
    ``done(answer)`` or ``failed(why)`` later. Only the box is sent."""
    from urllib.parse import quote

    from PySide6.QtCore import QUrl
    from PySide6.QtNetwork import (QNetworkAccessManager, QNetworkReply,
                                   QNetworkRequest)

    from georef.geocode import _USER_AGENT
    net = QNetworkAccessManager(owner)
    asked = QNetworkRequest(QUrl(OVERPASS))
    asked.setRawHeader(b"User-Agent", _USER_AGENT)
    asked.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader,
                    "application/x-www-form-urlencoded")
    asked.setTransferTimeout(60000)
    reply = net.post(asked, ("data=" + quote(question(*box))).encode())

    def come():
        try:
            if reply.error() != QNetworkReply.NetworkError.NoError:
                failed(reply.errorString())
            else:
                done(answer(bytes(reply.readAll())))
        except ValueError as exc:
            failed(str(exc))
        finally:
            reply.deleteLater()
            net.deleteLater()
    reply.finished.connect(come)


def in_terrain(scene, terrain, features) -> list:
    """The features in the coordinates of the terrain, those that touch
    it."""
    from core.site_studies import Ground
    datum = scene.georef
    back = terrain.xform.inverted()[0] if terrain.xform is not None else None
    site, out = Ground(terrain).outline, []
    shapely.prepare(site)
    def place(spots) -> list:
        pts = []
        for lat, lon in spots:
            p = datum.geodetic_to_local(lat, lon, datum.alt)
            p = back.map(p) if back is not None else p
            pts.append([round(p.x(), 3), round(p.y(), 3)])
        return pts
    for f in features:
        pts = place(f["spots"])
        holes = [place(h) for h in f.get("holes") or ()]
        shape = (shapely.Point(pts[0]) if f["kind"] == "points" else
                 shapely.LineString(pts) if f["kind"] == "lines"
                 else shapely.make_valid(shapely.Polygon(pts, holes))
                 if len(pts) > 2 else None)
        if shape is not None and shapely.intersects(site, shape):
            out.append({"kind": f["kind"], "pts": pts, "row": f["row"],
                        **({"holes": holes} if holes else {})})
    return out


def box_of(scene, terrain) -> tuple:
    """``(south, west, north, east)`` of the terrain."""
    from core.site_studies import Ground
    from tools.road import world
    x0, y0, x1, y1 = Ground(terrain).outline.bounds
    spots = [scene.georef.local_to_geodetic(world(terrain, x, y, 0.0))
             for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    lats, lons = [s[0] for s in spots], [s[1] for s in spots]
    return min(lats), min(lons), max(lats), max(lons)

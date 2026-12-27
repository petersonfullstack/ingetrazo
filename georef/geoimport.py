# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Marco Sumari Tellez and IngeTrazo contributors.
"""Import georeferenced alignments (Track G) — KML/KMZ and GeoJSON.

The realistic road/GIS flow: you trace the alignment in Google Earth or QGIS
(with your own SHP layers as reference there), export it, and bring it into
IngeTrazo **correctly located** to profile / measure it. This module parses the
geometry to plain ``(lat, lon)`` features; the caller projects them through the
scene datum into local :class:`~georef.geopath.GeoPath` traces.

Pure parsing (stdlib only: ``xml.etree``, ``json``, ``zipfile``) — no GIS deps.
KML and GeoJSON are WGS84 lon/lat by definition; a shapefile
(``formats/shapefile.py``) is in degrees or in UTM, as its ``.prj`` says.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class GeoFeature:
    """A parsed feature: ordered ``(lat, lon)`` points + open/closed + name."""
    points: list[tuple[float, float]] = field(default_factory=list)
    closed: bool = False
    name: str = ""


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _drop_closing_dup(points, closed):
    """A closed ring repeats its first vertex last — drop it (GeoPath closes it)."""
    if closed and len(points) > 1:
        a, b = points[0], points[-1]
        if abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9:
            return points[:-1]
    return points


def _parse_coords(text: str) -> list[tuple[float, float]]:
    """KML ``coordinates`` text: whitespace-separated ``lon,lat[,alt]`` → (lat, lon)."""
    out = []
    for tok in text.split():
        parts = tok.split(",")
        if len(parts) >= 2:
            try:
                out.append((float(parts[1]), float(parts[0])))
            except ValueError:
                continue
    return out


def _first_coords(elem) -> list[tuple[float, float]]:
    for d in elem.iter():
        if _local(d.tag) == "coordinates" and d.text:
            return _parse_coords(d.text)
    return []


def parse_kml(text: str) -> list[GeoFeature]:
    """Parse KML text into features (LineString → open, Polygon → closed)."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    feats = []
    for pm in root.iter():
        if _local(pm.tag) != "Placemark":
            continue
        name = ""
        for ch in pm:
            if _local(ch.tag) == "name" and ch.text:
                name = ch.text.strip()
        for geom in pm.iter():
            lt = _local(geom.tag)
            if lt == "LineString":
                pts = _first_coords(geom)
                if len(pts) >= 2:
                    feats.append(GeoFeature(pts, False, name))
            elif lt == "Polygon":
                pts = _drop_closing_dup(_first_coords(geom), True)
                if len(pts) >= 3:
                    feats.append(GeoFeature(pts, True, name))
    return feats


def parse_kmz(path: Path) -> list[GeoFeature]:
    """Parse a KMZ (zipped KML): the archive's first ``.kml`` entry."""
    from core import zip_limits
    with zipfile.ZipFile(path) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".kml")]
        if not names:
            return []
        name = "doc.kml" if "doc.kml" in names else names[0]
        return parse_kml(zip_limits.read(zf, name).decode("utf-8", "replace"))


def parse_geojson(text: str) -> list[GeoFeature]:
    """Parse GeoJSON text into features (LineString/Polygon + Multi* variants)."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return []
    feats: list[GeoFeature] = []

    def add_line(coords, name):
        pts = [(c[1], c[0]) for c in coords if len(c) >= 2]
        if len(pts) >= 2:
            feats.append(GeoFeature(pts, False, name))

    def add_ring(coords, name):
        pts = _drop_closing_dup([(c[1], c[0]) for c in coords if len(c) >= 2], True)
        if len(pts) >= 3:
            feats.append(GeoFeature(pts, True, name))

    def geom(g, name):
        if not isinstance(g, dict):
            return
        t, c = g.get("type"), g.get("coordinates")
        if t == "LineString":
            add_line(c or [], name)
        elif t == "MultiLineString":
            for line in c or []:
                add_line(line, name)
        elif t == "Polygon":
            if c:
                add_ring(c[0], name)
        elif t == "MultiPolygon":
            for poly in c or []:
                if poly:
                    add_ring(poly[0], name)
        elif t == "GeometryCollection":
            for sub in g.get("geometries", []):
                geom(sub, name)

    def obj(o):
        if not isinstance(o, dict):
            return
        t = o.get("type")
        if t == "FeatureCollection":
            for f in o.get("features", []):
                obj(f)
        elif t == "Feature":
            name = (o.get("properties") or {}).get("name") or ""
            geom(o.get("geometry"), str(name))
        else:
            geom(o, "")

    obj(data)
    return feats


def parse_shapefile(path) -> list[GeoFeature]:
    """The lines and the areas of a shapefile, by what its ``.prj`` says: in
    degrees or in UTM."""
    from formats import shapefile
    from georef.datum import utm_inverse
    where = shapefile.projection(path)
    if where is None:
        raise ValueError("the .prj of the shapefile is missing or is of a "
                         "projection other than UTM")

    def spot(p):
        if where == "degrees":
            return p[1], p[0]
        return utm_inverse(p[0], p[1], where[1], where[2])
    out = []
    for shape in shapefile.read(path):
        name = next((str(v) for k, v in shape.row.items()
                     if "NAM" in k.upper() or "NOM" in k.upper()), "")
        closed = shape.kind == shapefile.AREA
        for part in shape.parts if shape.kind != shapefile.POINT else ():
            pts = _drop_closing_dup([spot(p) for p in part], closed)
            if len(pts) >= (3 if closed else 2):
                out.append(GeoFeature(pts, closed, name))
    return out


def load_features(path) -> list[GeoFeature]:
    """Parse a KML / KMZ / GeoJSON / shapefile at ``path`` into features."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".gpkg":
        from georef import maplayer
        return [GeoFeature(f["spots"], f["kind"] == "areas",
                           str(f["row"].get("name") or ""))
                for _name, found in maplayer.load(path) for f in found
                if f["kind"] != "points"]
    if ext == ".shp":
        return parse_shapefile(path)
    if ext == ".kmz":
        return parse_kmz(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    if ext == ".kml":
        return parse_kml(text)
    if ext in (".geojson", ".json"):
        return parse_geojson(text)
    # Unknown extension — sniff the content.
    stripped = text.lstrip()
    if stripped.startswith("<"):
        return parse_kml(text)
    return parse_geojson(text)

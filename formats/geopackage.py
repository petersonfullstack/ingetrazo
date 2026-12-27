# SPDX-License-Identifier: GPL-3.0-or-later
"""Maps in GeoPackage (OGC, a SQLite file): tables of points, lines and areas
with their columns, read and written."""
from __future__ import annotations

import sqlite3
import struct
from contextlib import closing
from pathlib import Path

import shapely

#: EPSG codes of what is known: degrees, or UTM ``(zone, north)``.
DEGREES = {4326, 4674, 4979, 4269, 4258, 4170}


def system(code):
    """``"degrees"``, ``("utm", zone, north)`` or None for an EPSG code."""
    code = int(code or 0)
    if code in DEGREES:
        return "degrees"
    for first, last, zone, north in (
            (32601, 32660, 1, True), (32701, 32760, 1, False),
            (31965, 31976, 11, True), (31977, 31985, 17, False),
            (25828, 25838, 28, True), (26901, 26923, 1, True)):
        if first <= code <= last:
            return "utm", zone + code - first, north
    return None


def _quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def read(path) -> list:
    """``[(table, system, [(geometry, {column: value})])]``; the system as
    :func:`system` gives it."""
    out = []
    # (read as it is, never written to)
    with closing(sqlite3.connect(
            f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)) as base:
        tables = base.execute(
            "SELECT c.table_name, g.column_name, s.organization, "
            "s.organization_coordsys_id FROM gpkg_contents c JOIN "
            "gpkg_geometry_columns g ON g.table_name = c.table_name LEFT JOIN "
            "gpkg_spatial_ref_sys s ON s.srs_id = g.srs_id WHERE c.data_type "
            "= 'features'").fetchall()
        for table, column, org, code in tables:
            cursor = base.execute(f"SELECT * FROM {_quoted(table)}")
            names = [c[0] for c in cursor.description]
            at, rows = names.index(column), []
            for row in cursor:
                shape = _shape(row[at])
                if shape is not None and not shape.is_empty:
                    rows.append((shape, {
                        n: v for n, v in zip(names, row)
                        if n != column and not isinstance(v, bytes)}))
            out.append((table, system(code) if (org or "").upper() == "EPSG"
                        else None, rows))
    return out


def _shape(blob):
    if not blob or blob[:2] != b"GP":
        return None
    boxes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}.get(blob[3] >> 1 & 7)
    if boxes is None:
        return None
    try:
        return shapely.from_wkb(blob[8 + boxes:])
    except shapely.errors.GEOSException:
        return None


def write(path, tables, srs=None) -> None:
    """``tables`` is ``[(name, "POINT" | "LINESTRING" | "POLYGON",
    [(geometry, row)])]``; ``srs`` is ``(EPSG code, name, WKT)`` or None."""
    path = Path(path)
    path.unlink(missing_ok=True)
    code = srs[0] if srs else -1
    with closing(sqlite3.connect(path)) as base:
        base.executescript(
            "PRAGMA application_id = 1196444487; PRAGMA user_version = 10300;"
            "CREATE TABLE gpkg_spatial_ref_sys (srs_name TEXT NOT NULL, "
            "srs_id INTEGER NOT NULL PRIMARY KEY, organization TEXT NOT NULL,"
            " organization_coordsys_id INTEGER NOT NULL, definition TEXT NOT "
            "NULL, description TEXT);"
            "CREATE TABLE gpkg_contents (table_name TEXT NOT NULL PRIMARY "
            "KEY, data_type TEXT NOT NULL, identifier TEXT UNIQUE, "
            "description TEXT DEFAULT '', last_change DATETIME NOT NULL "
            "DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), min_x DOUBLE, "
            "min_y DOUBLE, max_x DOUBLE, max_y DOUBLE, srs_id INTEGER, "
            "CONSTRAINT fk_gc_r_srs_id FOREIGN KEY (srs_id) REFERENCES "
            "gpkg_spatial_ref_sys(srs_id));"
            "CREATE TABLE gpkg_geometry_columns (table_name TEXT NOT NULL, "
            "column_name TEXT NOT NULL, geometry_type_name TEXT NOT NULL, "
            "srs_id INTEGER NOT NULL, z TINYINT NOT NULL, m TINYINT NOT NULL,"
            " CONSTRAINT pk_geom_cols PRIMARY KEY (table_name, column_name));")
        base.executemany(
            "INSERT INTO gpkg_spatial_ref_sys VALUES (?,?,?,?,?,NULL)", [
                ("Undefined cartesian", -1, "NONE", -1, "undefined"),
                ("Undefined geographic", 0, "NONE", 0, "undefined"),
                ("WGS 84 geodetic", 4326, "EPSG", 4326,
                 'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,'
                 '298.257223563]],PRIMEM["Greenwich",0],UNIT["degree",'
                 '0.0174532925199433]]')] + ([(srs[1], code, "EPSG", code,
                                              srs[2])] if srs else []))
        for name, kind, rows in tables:
            columns = list(dict.fromkeys(k for _g, r in rows for k in r))
            numbers = {k for k in columns if all(
                isinstance(r.get(k), (int, float, type(None)))
                for _g, r in rows)}
            base.execute(
                f"CREATE TABLE {_quoted(name)} (fid INTEGER PRIMARY KEY "
                "AUTOINCREMENT NOT NULL, geom BLOB" + "".join(
                    f", {_quoted(k)} {'REAL' if k in numbers else 'TEXT'}"
                    for k in columns) + ")")
            base.executemany(
                f"INSERT INTO {_quoted(name)} VALUES (NULL, ?"
                + ", ?" * len(columns) + ")", [
                    [_blob(g, code), *(r.get(k) for k in columns)]
                    for g, r in rows])
            box = shapely.total_bounds([g for g, _r in rows])
            base.execute(
                "INSERT INTO gpkg_contents (table_name, data_type, "
                "identifier, min_x, min_y, max_x, max_y, srs_id) VALUES "
                "(?, 'features', ?, ?, ?, ?, ?, ?)", [
                    name, name, *map(float, box), code])
            base.execute(
                "INSERT INTO gpkg_geometry_columns VALUES (?, 'geom', ?, ?, "
                "1, 0)", [name, kind, code])
        base.commit()


def _blob(shape, code: int) -> bytes:
    x0, y0, x1, y1 = shape.bounds
    return (b"GP\0\x03" + struct.pack("<i4d", code, x0, x1, y0, y1)
            + shapely.to_wkb(shape, byte_order=1, flavor="iso"))

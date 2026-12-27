# SPDX-License-Identifier: GPL-3.0-or-later
"""Shapefiles, as the ESRI white paper of 1998 has them: points, lines and
areas with their table, read and written in plan. Coordinates are those of the
file; :func:`projection` says what its ``.prj`` holds."""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

POINT, LINE, AREA = 1, 3, 5
#: The kinds with heights and measures, as the plain ones.
PLAIN = {1: 1, 11: 1, 21: 1, 3: 3, 13: 3, 23: 3, 5: 5, 15: 5, 25: 5, 8: 8,
         18: 8, 28: 8}


class ShapeError(RuntimeError):
    pass


@dataclass
class Shape:
    kind: int                                  # POINT, LINE or AREA
    parts: list                                # [[(x, y), ...], ...]
    row: dict = field(default_factory=dict)


def read(path) -> list:
    """The shapes of a ``.shp`` with the rows of the ``.dbf`` beside it."""
    path = Path(path)
    raw = path.read_bytes()
    if len(raw) < 100 or struct.unpack(">i", raw[:4])[0] != 9994:
        raise ShapeError("not a shapefile")
    rows = _table(path.with_suffix(".dbf"))
    out, at, number = [], 100, 0
    while at + 12 <= len(raw):
        size = struct.unpack(">i", raw[at + 4:at + 8])[0] * 2
        body = raw[at + 8:at + 8 + size]
        at += 8 + size
        row = rows[number] if number < len(rows) else {}
        number += 1
        if len(body) < 4:
            continue
        kind = PLAIN.get(struct.unpack("<i", body[:4])[0])
        if kind == POINT:
            out.append(Shape(POINT, [[struct.unpack("<2d", body[4:20])]],
                             row))
        elif kind == 8:                        # many points in one
            count = struct.unpack("<i", body[36:40])[0]
            out += [Shape(POINT, [[struct.unpack(
                "<2d", body[40 + 16 * k:56 + 16 * k])]], row)
                for k in range(count) if 56 + 16 * k <= len(body)]
        elif kind in (LINE, AREA):
            parts, count = struct.unpack("<2i", body[36:44])
            if parts < 1 or 44 + 4 * parts + 16 * count > len(body):
                raise ShapeError(f"record {number} is broken")
            starts = [*struct.unpack(f"<{parts}i", body[44:44 + 4 * parts]),
                      count]
            flat = struct.unpack(f"<{2 * count}d", body[
                44 + 4 * parts:44 + 4 * parts + 16 * count])
            points = list(zip(flat[::2], flat[1::2]))
            out.append(Shape(kind, [points[a:b] for a, b in zip(
                starts, starts[1:]) if b - a > 1], row))
    return out


def _table(path: Path) -> list:
    if not path.exists():
        return []
    raw = path.read_bytes()
    if len(raw) < 32:
        return []
    count, head, long = struct.unpack("<IHH", raw[4:12])
    page = path.with_suffix(".cpg")
    code = page.read_text(errors="replace").strip() if page.exists() \
        else "cp1252"
    try:
        "".encode(code)
    except LookupError:
        code = "utf-8" if "8" in code else "cp1252"
    fields, at = [], 32
    while at + 32 <= head and raw[at] != 0x0D:
        name = raw[at:at + 11].split(b"\0")[0].decode("ascii", "replace")
        fields.append((name, chr(raw[at + 11]), raw[at + 16]))
        at += 32
    out = []
    for n in range(count):
        record = raw[head + n * long:head + (n + 1) * long]
        row, k = {}, 1
        for name, kind, wide in fields:
            text = record[k:k + wide].decode(code, "replace").strip()
            k += wide
            if kind in "NF":
                try:
                    row[name] = float(text) if text else None
                except ValueError:
                    row[name] = None
            else:
                row[name] = text.strip("\0")
        out.append(row)
    return out


def projection(path):
    """What the ``.prj`` beside a shapefile says: ``"degrees"``, ``("utm",
    zone, north)``, or None where it says nothing that is known."""
    path = Path(path).with_suffix(".prj")
    if not path.exists():
        return None
    text = path.read_text(errors="replace")
    if text.lstrip().upper().startswith("GEOGCS"):
        return "degrees"
    found = re.search(r"UTM[ _]*(?:zone|fuso)?[ _]*(\d{1,2})[ _]*([NS])?",
                      text, re.IGNORECASE)
    if not found:
        return None
    south = (found[2] or "").upper() == "S" or bool(re.search(
        r"False_Northing\"?\s*,\s*10000000", text, re.IGNORECASE))
    return "utm", int(found[1]), not south


def utm_prj(zone: int, north: bool) -> str:
    """The ``.prj`` of UTM on WGS 84."""
    return (
        f'PROJCS["WGS_1984_UTM_Zone_{zone}{"N" if north else "S"}",'
        'GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",'
        '6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",'
        '0.0174532925199433]],PROJECTION["Transverse_Mercator"],'
        'PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",'
        f'{0.0 if north else 10000000.0}],PARAMETER["Central_Meridian",'
        f'{zone * 6 - 183}.0],PARAMETER["Scale_Factor",0.9996],'
        'PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]')


def _signed(ring) -> float:
    return sum(a[0] * b[1] - b[0] * a[1]
               for a, b in zip(ring, ring[1:] + ring[:1])) / 2


def write(path, shapes, prj: str = "") -> None:
    """``shapes`` of one kind as a ``.shp`` with its ``.shx``, ``.dbf`` and
    ``.cpg`` (and the ``.prj``)."""
    path = Path(path)
    kind = shapes[0].kind
    bodies, every = [], []
    for s in shapes:
        parts = [list(map(tuple, p)) for p in s.parts]
        if kind == AREA:                       # the outline clockwise, closed
            parts = [p[::-1] if (_signed(p) > 0) == (not k) else p
                     for k, p in enumerate(parts)]
            parts = [p if p[0] == p[-1] else [*p, p[0]] for p in parts]
        points = [q for p in parts for q in p]
        every += points
        if kind == POINT:
            bodies.append(struct.pack("<i2d", POINT, *points[0]))
            continue
        starts, n = [], 0
        for p in parts:
            starts.append(n)
            n += len(p)
        bodies.append(struct.pack("<i4d2i", kind, *_box(points), len(parts),
                                  n) + struct.pack(f"<{len(parts)}i", *starts)
                      + b"".join(struct.pack("<2d", *q) for q in points))
    places, at = [], 50
    for body in bodies:
        places.append((at, len(body) // 2))
        at += 4 + len(body) // 2

    def head(words):
        return struct.pack(">i5ii", 9994, 0, 0, 0, 0, 0, words) \
            + struct.pack("<2i8d", 1000, kind, *_box(every), 0, 0, 0, 0)
    path.write_bytes(head(at) + b"".join(
        struct.pack(">2i", k + 1, len(b) // 2) + b
        for k, b in enumerate(bodies)))
    path.with_suffix(".shx").write_bytes(head(50 + 4 * len(bodies)) + b"".join(
        struct.pack(">2i", *p) for p in places))
    _write_table(path.with_suffix(".dbf"), [s.row for s in shapes])
    path.with_suffix(".cpg").write_text("UTF-8")
    if prj:
        path.with_suffix(".prj").write_text(prj)


def _box(points) -> tuple:
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def _write_table(path: Path, rows) -> None:
    names = list(dict.fromkeys(k for r in rows for k in r)) or ["ID"]
    number = {n: all(isinstance(r.get(n), (int, float, type(None)))
                     for r in rows) for n in names}
    text = [[(f"{r[n]:.3f}" if number[n] else str(r[n])).encode("utf-8")[:120]
             if r.get(n) is not None else b"" for n in names] for r in rows]
    wide = [max([len(t[k]) for t in text] + [1]) for k in range(len(names))]
    out = [struct.pack("<4BIHH20x", 3, 126, 1, 1, len(rows),
                       33 + 32 * len(names), 1 + sum(wide))]
    for k, n in enumerate(names):
        out.append(struct.pack("<11sc4xBB14x", n[:10].encode("ascii", "replace"),
                               b"N" if number[n] else b"C", wide[k],
                               3 if number[n] else 0))
    out.append(b"\x0d")
    for t in text:
        out.append(b" " + b"".join(
            c.rjust(w) if number[n] else c.ljust(w)
            for c, w, n in zip(t, wide, names)))
    path.write_bytes(b"".join(out) + b"\x1a")

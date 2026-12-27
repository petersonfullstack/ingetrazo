# SPDX-License-Identifier: GPL-3.0-or-later
"""Grids of heights (elevation models): GeoTIFF, ESRI ASCII and the old USGS
DEM read into a terrain, and a terrain written as GeoTIFF or ASCII."""
from __future__ import annotations

import math
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from core.history import Command
from formats.geopackage import system
from georef import geotiff


class GridError(ValueError):
    """The file is no grid of heights that can be read."""


@dataclass
class Grid:
    """``z[row, column]``, the first row the northernmost; ``x0``, ``y0`` the
    middle of its first cell."""

    z: np.ndarray
    x0: float
    y0: float
    dx: float
    dy: float
    #: ``"degrees"``, ``("utm", zone, north)`` or None.
    where: object = None


def read(path) -> Grid:
    path = Path(path)
    ext = path.suffix.lower()
    if ext in (".tif", ".tiff"):
        return _tiff(path)
    text = path.read_text(errors="replace")
    return _usgs(text) if ext == ".dem" else _ascii(text, path)


def _ascii(text: str, path) -> Grid:
    head, at = {}, 0
    for found in re.finditer(r"\s*([A-Za-z_]+)\s+(\S+)", text):
        if found.start() != at:
            break
        head[found[1].lower()], at = found[2], found.end()
    try:
        nx, ny = int(head["ncols"]), int(head["nrows"])
        dx = float(head.get("cellsize") or head["dx"])
        dy = float(head.get("cellsize") or head["dy"])
        z = np.array(text[at:].split(), float)[:nx * ny].reshape(ny, nx)
    except (KeyError, ValueError) as exc:
        raise GridError(str(exc)) from None
    z[z == float(head.get("nodata_value", -9999))] = np.nan
    half = 0.0 if "xllcenter" in head else 0.5
    x0 = float(head.get("xllcenter") or head.get("xllcorner", 0)) + half * dx
    low = float(head.get("yllcenter") or head.get("yllcorner", 0)) + half * dy
    where = None
    if path.with_suffix(".prj").exists():
        from formats import shapefile
        where = shapefile.projection(path)
    return Grid(z, x0, low + (ny - 1) * dy, dx, dy, where)


def _usgs(text: str) -> Grid:
    def real(a, b):
        return float(text[a:b].replace("D", "E").replace("d", "e"))
    try:
        kind, zone = int(text[156:162]), int(text[162:168])
        feet = int(text[534:540]) == 1
        dx, dy, dz = (real(a, a + 12) for a in (816, 828, 840))
    except ValueError as exc:
        raise GridError(str(exc)) from None
    end = text.find("\n", 800, 1000)
    words = re.findall(r"[-+]?(?:\d+\.\d*|\.\d+)(?:[DdEe][-+]?\d+)?|[-+]?\d+",
                       text[end + 1 if end > 0 else 1024:])
    at, columns = 0, []
    while at + 9 <= len(words):
        many = words[at:at + 4]
        if any("." in w for w in many) or many[3] != "1":
            break
        rows = int(many[2])
        x, y, base = (float(w.upper().replace("D", "E"))
                      for w in words[at + 4:at + 7])
        values = np.array(words[at + 9:at + 9 + rows], float)
        values[values <= -32767] = np.nan
        columns.append((x, y, base + values * (dz or 1)))
        at += 9 + rows
    if not columns:
        raise GridError("dem")
    low = min(y for _x, y, _v in columns)
    high = max(y + (len(v) - 1) * dy for _x, y, v in columns)
    z = np.full((round((high - low) / dy) + 1, len(columns)), np.nan)
    for k, (_x, y, v) in enumerate(columns):
        first = round((y - low) / dy)
        z[len(z) - first - len(v):len(z) - first, k] = v[::-1]
    size = 1 / 3600 if kind == 0 else 1.0
    return Grid(z * (0.3048 if feet else 1), columns[0][0] * size,
                high * size, dx * size, dy * size, "degrees" if kind == 0
                else ("utm", zone, True) if kind == 1 else None)


def _tiff(path) -> Grid:
    try:
        return _raster(path, geotiff.read_info(path))
    except (zlib.error, struct.error, IndexError) as exc:
        raise GridError(str(exc)) from None


def _raster(path, info) -> Grid:
    kind = (info.sample_format or (1,))[0]
    code = {1: "u", 2: "i", 3: "f"}.get(kind)
    size = info.bits[0] // 8
    if (code is None or info.bits[0] not in (8, 16, 32, 64)
            or info.compression not in (1, 5, 8, 32773, 32946)):
        raise GridError(f"{info.bits[0]}-bit, {info.compression}")
    type_ = np.dtype(f"{info.byte_order}{code}{size}")
    across = -(-info.width // info.tile_w)
    down = -(-info.height // info.tile_h)
    many = 1 if info.planar == 2 else info.samples
    z = np.full((down * info.tile_h, across * info.tile_w), np.nan)
    with open(path, "rb") as source:
        for k in range(across * down):
            if not info.bytecounts[k]:
                continue
            source.seek(info.offsets[k])
            data = source.read(info.bytecounts[k])
            if info.compression in (8, 32946):
                data = zlib.decompress(data)
            elif info.compression == 5:
                data = geotiff._lzw_decode(data)
            elif info.compression == 32773:
                data = geotiff._unpackbits(data)
            row, column = divmod(k, across)
            wide = info.tile_w * many
            tall = len(data) // (wide * size)
            if info.predictor == 3:       # the bytes of a row apart, summed
                raw = np.frombuffer(data[:tall * wide * size], "u1").reshape(
                    tall, size, wide)
                raw = np.cumsum(raw.reshape(tall, -1, many), 1,
                                dtype="u1").reshape(tall, size, wide)
                block = np.moveaxis(raw, 1, 2).copy().reshape(tall, -1).view(
                    f">{code}{size}")
            else:
                block = np.frombuffer(data[:tall * wide * size],
                                      type_).reshape(tall, wide)
                if info.predictor == 2:
                    block = np.cumsum(block.reshape(
                        tall, info.tile_w, many), 1,
                        dtype=type_.newbyteorder("="))
            block = block.reshape(tall, info.tile_w, many)[:, :, 0]
            y = row * info.tile_h
            x = column * info.tile_w
            z[y:y + tall, x:x + info.tile_w] = block[:len(z) - y]
    z = z[:info.height, :info.width]
    try:
        z[np.isclose(z, float(info.nodata))] = np.nan
    except (TypeError, ValueError):
        pass
    z[(z < -12000) | (z > 9500)] = np.nan
    if info.transform is None:
        return Grid(z, 0.5, info.height - 0.5, 1.0, 1.0)
    a, b, c, d, e, f = info.transform
    if abs(b) + abs(d) > 1e-9 * (abs(a) + abs(e)):
        raise GridError("rotated")
    where = ("degrees" if info.geographic else ("utm", info.zone, bool(
        info.northern)) if info.zone else system(info.epsg))
    if where is None and info.epsg:
        raise GridError(f"EPSG:{info.epsg}")
    if e > 0:
        z, f, e = z[::-1], f + e * info.height, -e
    return Grid(z, c + a / 2, f + e / 2, a, -e, where)


class PlaceCommand(Command):
    """The place of the scene on the Earth, where it had none."""

    keeps_paint = keeps_groups = True

    def __init__(self, datum) -> None:
        self.datum = datum

    def do(self, scene) -> None:
        scene.georef = self.datum
        scene.version += 1

    def undo(self, scene) -> None:
        scene.georef = None
        scene.version += 1


#: As many points as a terrain takes and stays light.
MOST = 40000


def terrain_command(scene, grid: Grid, name: str):
    """The command that lays the grid as a terrain, in its place on the
    Earth where the file says it."""
    from PySide6.QtGui import QVector3D

    from core.history import CompoundCommand, InsertGroupCommand
    from core.terrain_mesh import terrain_group
    from georef.datum import SceneDatum, utm_inverse
    z = grid.z
    step = max(1, math.ceil(math.sqrt(z.size / MOST)))
    # (the mean of each square of cells, not one of them)
    if step > 1:
        ny, nx = (n // step for n in z.shape)
        if min(nx, ny) < 2:
            raise GridError("narrow")
        blocks = z[:ny * step, :nx * step].reshape(ny, step, nx, step)
        known = ~np.isnan(blocks)
        total = known.sum((1, 3))
        z = np.where(total, np.nansum(blocks, (1, 3))
                     / np.maximum(total, 1), np.nan)
    ny, nx = z.shape
    good = ~np.isnan(z)
    if good.sum() < 3 or min(nx, ny) < 2:
        raise GridError("empty")
    x = grid.x0 + (np.arange(nx) * step + (step - 1) / 2) * grid.dx
    y = grid.y0 - (np.arange(ny) * step + (step - 1) / 2) * grid.dy
    low = float(z[good].min())
    datum, first = getattr(scene, "georef", None), []
    if grid.where is None:
        if max(abs(x).max(), abs(y).max()) <= 360 and grid.dx < 0.05:
            raise GridError("degrees")
        ox, oy = math.floor(x[0]), math.floor(y[-1])

        def place(px, py, pz):
            return QVector3D(px - ox, py - oy, pz - (0 if low > -1e3
                                                     and low < 50 else
                                                     math.floor(low)))
    else:
        if datum is None:
            spot = (y.mean(), x.mean())
            if grid.where != "degrees":
                spot = utm_inverse(spot[1], spot[0], grid.where[1],
                                   grid.where[2])
            datum = SceneDatum(*spot, math.floor(low))
            first = [PlaceCommand(datum)]
        same = grid.where[1:] == (datum.zone, datum.northern)

        def place(px, py, pz):
            if same:
                return datum.utm_to_local(px, py, pz)
            if grid.where == "degrees":
                return datum.geodetic_to_local(py, px, pz)
            return datum.geodetic_to_local(*utm_inverse(
                px, py, grid.where[1], grid.where[2]), pz)
    number = np.cumsum(good.ravel()).reshape(z.shape) - 1
    points = [place(float(x[i]), float(y[j]), float(z[j, i]))
              for j, i in zip(*np.nonzero(good))]
    a, b = number[:-1, :-1], number[:-1, 1:]
    c, d = number[1:, 1:], number[1:, :-1]
    ga, gb, gc, gd = good[:-1, :-1], good[:-1, 1:], good[1:, 1:], good[1:,
                                                                       :-1]
    tris = np.concatenate([
        np.column_stack([a[s], d[s], c[s]]) for s in [ga & gd & gc]] + [
        np.column_stack([a[s], c[s], b[s]]) for s in [ga & gb & gc]] + [
        np.column_stack([a[s], d[s], b[s]]) for s in [ga & gb & gd & ~gc]] + [
        np.column_stack([b[s], d[s], c[s]]) for s in [gb & gc & gd & ~ga]])
    lay = InsertGroupCommand(terrain_group(
        points, [tuple(t) for t in tris.tolist()], name))
    return CompoundCommand([*first, lay]) if first else lay


def of_terrain(scene, terrain, cell: float) -> Grid:
    """The terrain with its works as a grid, in UTM where the site has a
    place."""
    from PySide6.QtGui import QVector3D

    from core import civil
    from core.site_studies import Ground
    from tools.road import world
    on, datum = Ground(terrain), getattr(scene, "georef", None)
    corners = [world(terrain, x, y, 0.0) for x, y in
               on.outline.exterior.coords] if (
        on.outline.geom_type == "Polygon") else [
        world(terrain, x, y, 0.0) for x, y in on.outline.envelope.exterior
        .coords]
    plan = np.array([datum.local_to_utm(p)[:2] if datum else (p.x(), p.y())
                     for p in corners])
    (x0, y0), (x1, y1) = plan.min(0), plan.max(0)
    nx, ny = (max(2, math.floor((b - a) / cell)) for a, b in ((x0, x1),
                                                             (y0, y1)))
    if nx * ny > 4_000_000:
        raise GridError("fine")
    x = x0 + cell / 2 + np.arange(nx) * cell
    y = y1 - cell / 2 - np.arange(ny) * cell
    back = terrain.xform.inverted()[0] if terrain.xform is not None else None

    def local(px, py):
        p = datum.utm_to_local(px, py) if datum else QVector3D(px, py, 0)
        return back.map(p) if back is not None else p
    # (a turn and a move: three corners say where every other point falls)
    o, u, v = (np.array(local(*p).toTuple()[:2]) for p in (
        (x[0], y[0]), (x[-1], y[0]), (x[0], y[-1])))
    fx, fy = (np.arange(n) / (n - 1) for n in (nx, ny))
    spots = (o + fx[None, :, None] * (u - o) + fy[:, None, None] * (v - o))
    got = []
    flat = spots.reshape(-1, 2)
    for k in range(0, len(flat), 50000):
        got += civil.call("heights", key=on.key, at=flat[k:k + 50000].round(
            4).tolist())
    z = np.array([np.nan if h is None else h for h in got]).reshape(ny, nx)
    lift = world(terrain, 0, 0, 0).z() + (datum.alt if datum else 0.0)
    return Grid(z + lift, x[0], y[0], cell, cell, datum and (
        "utm", datum.zone, datum.northern))


def write(path, grid: Grid) -> None:
    path = Path(path)
    z = np.where(np.isnan(grid.z), -9999, grid.z)
    ny, nx = z.shape
    if path.suffix.lower() == ".asc":
        head = (f"ncols {nx}\nnrows {ny}\nxllcorner {grid.x0 - grid.dx / 2}\n"
                f"yllcorner {grid.y0 - (ny - 0.5) * grid.dy}\n"
                f"cellsize {grid.dx}\nNODATA_value -9999\n")
        path.write_text(head + "\n".join(
            " ".join(f"{v:.3f}" for v in row) for row in z) + "\n")
        if grid.where:
            from formats import shapefile
            path.with_suffix(".prj").write_text(shapefile.utm_prj(
                *grid.where[1:]))
        return
    rows = z.astype("<f4").tobytes()
    keys = [1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1,
            (32600 if grid.where[2] else 32700) + grid.where[1]] \
        if grid.where else [1, 1, 0, 1, 1025, 0, 1, 1]
    tags = [(256, "I", [nx]), (257, "I", [ny]), (258, "H", [32]),
            (259, "H", [1]), (262, "H", [1]), (273, "I", [8]),
            (277, "H", [1]), (278, "I", [ny]), (279, "I", [len(rows)]),
            (339, "H", [3]), (33550, "d", [grid.dx, grid.dy, 0.0]),
            (33922, "d", [0, 0, 0, grid.x0 - grid.dx / 2,
                          grid.y0 + grid.dy / 2, 0]),
            (34735, "H", keys), (42113, "s", b"-9999\0")]
    after = 8 + len(rows)
    more, entries = b"", b""
    far = after + 2 + 12 * len(tags) + 4
    for tag, kind, values in tags:
        data = values if kind == "s" else struct.pack(
            f"<{len(values)}{kind}", *values)
        if len(data) > 4:
            at = struct.pack("<I", far + len(more))
            more += data + b"\0" * (len(data) % 2)
        else:
            at = data.ljust(4, b"\0")
        entries += struct.pack("<HHI", tag, {"H": 3, "I": 4, "d": 12,
                                             "s": 2}[kind], len(values)) + at
    path.write_bytes(b"II*\0" + struct.pack("<I", after) + rows
                     + struct.pack("<H", len(tags)) + entries + b"\0" * 4
                     + more)

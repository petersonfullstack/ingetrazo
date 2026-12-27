# SPDX-License-Identifier: GPL-3.0-or-later
"""The icons of the ribbon, the navigator and the properties: ConstructCraft's
drawings (resources/icons/bim, GPL-3.0-or-later), white on a 24 x 24 grid,
painted in the program's ink with their soft fills in the accent."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from core.paths import app_root
from views.theme import accent_color

_SOFT = 'fill="#fff" fill-opacity=".2"'


FOLDER = app_root() / "resources" / "icons" / "bim"


@lru_cache(maxsize=None)
def _source(name: str) -> str:
    return (FOLDER / f"{name}.svg").read_text(encoding="utf-8")


@lru_cache(maxsize=2048)
def _pixmap(name: str, ink: str, fill: str, side: int) -> QPixmap:
    source = _source(name).replace(
        _SOFT, f'fill="{fill}" fill-opacity=".28"').replace("#fff", ink)
    pm = QPixmap(side, side)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(source.encode())).render(
        p, QRectF(0, 0, side, side))
    p.end()
    return pm


def pixmap(name: str, size: int, color: QColor, ratio: float = 1.0) -> QPixmap:
    pm = QPixmap(_pixmap(name, color.name(), accent_color().name(),
                         round(size * ratio)))
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, size: int = 24) -> QIcon:
    """The icon at ``size``, sharp on every screen, and pale when what it
    does cannot be done."""
    palette = QApplication.palette()
    live = palette.color(QPalette.WindowText)
    off = QColor(live)
    ground = palette.color(QPalette.Window)
    off = QColor(*((a + 2 * b) // 3 for a, b in zip(
        off.getRgb()[:3], ground.getRgb()[:3])))
    fill = accent_color().name()
    out = QIcon()
    for ratio in (1, 2, 3):
        out.addPixmap(_pixmap(name, live.name(), fill, size * ratio))
        out.addPixmap(_pixmap(name, off.name(), off.name(), size * ratio),
                      QIcon.Disabled)
    return out


def plain(name: str, size: int, color: QColor, ratio: float = 1.0) -> QPixmap:
    """The icon in one ink, its soft fills paler, as the lists have it."""
    pm = QPixmap(_pixmap(name, color.name(), color.name(),
                         round(size * ratio)))
    pm.setDevicePixelRatio(ratio)
    return pm

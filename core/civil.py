# SPDX-License-Identifier: GPL-3.0-or-later
"""CivilCraft's calculations (vendor/civilcraft) inside IngeTrazo: roads,
profiles, pads, volumes, parcels and LandXML, run by Qt's own JavaScript
engine. :func:`call` asks for one of the things ``host.js`` answers; the ground
is sent once (:func:`ground`) and named in what follows."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np


class CivilError(RuntimeError):
    """The calculation could not be made: its text says why."""


_engine = None
_call = None
_speaks = None


def _start():
    global _engine, _call
    from PySide6.QtQml import QJSEngine

    from core.paths import app_root
    engine = QJSEngine()
    source: Path = app_root() / "vendor" / "civilcraft" / "civil.js"
    loaded = engine.evaluate(source.read_text(encoding="utf-8"), "civil.js")
    if loaded.isError():
        raise CivilError(loaded.toString())
    _engine = engine
    _call = engine.globalObject().property("civil").property("call")


def _speak() -> None:
    """Its messages in the language of the program."""
    global _speaks
    from core.i18n import current_language
    from core.paths import app_root
    now = current_language()
    if now == _speaks:
        return
    _speaks = now
    words = json.loads((app_root() / "vendor" / "civilcraft" / "words.json")
                       .read_text(encoding="utf-8"))
    mine = now if now in words else now.split("-")[0]
    _ask("words", {"locale": mine if mine in words else "en",
                   "strings": {**words["en"], **words.get(mine, {})}})


def _ask(name: str, args: dict):
    out = _call.call([name, json.dumps(args)])
    if out.isError():
        raise CivilError(out.toString())
    return json.loads(out.toString())


def call(name: str, /, **args):
    if _call is None:
        _start()
    _speak()
    return _ask(name, args)


def ground(points, tris, key: str) -> str:
    """Send the triangles ``tris`` over ``points`` as the ground ``key``."""
    points, tris = np.asarray(points, float), np.asarray(tris, int)
    call("ground", key=key, pts=points.round(6).tolist(), tris=tris.tolist())
    return key

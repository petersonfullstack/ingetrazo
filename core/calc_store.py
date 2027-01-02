# SPDX-License-Identifier: GPL-3.0-or-later
"""What the structural design keeps in a document.

Two things, kept apart. What the user decides (criteria, uses, extra loads,
restraints, soil, bars of the work, locks, prices) is document data under
:data:`KEY`, in named sections, undone like any change. What the analysis
answered is :class:`Results`, in files of its own inside the document: large,
and only good for the structure it was worked out for, whose :func:`mark` it
carries. Nothing is recomputed or thrown away here: a result of another
structure is out of date, and says so."""
from __future__ import annotations

import hashlib
import io
import json
import logging
import zipfile
import zlib
from dataclasses import dataclass, field

import numpy as np

from core.history import Command, SetPluginDataCommand

log = logging.getLogger(__name__)

KEY = "calc"
#: Of the sections below; a document from a later version is read, not
#: written over.
VERSION = 1
SUMMARY = "calc/results.json"
NUMBERS = "calc/results.npz"

SECTIONS = ("criteria", "uses", "loads", "restraints", "soil", "bars",
            "locks", "prices", "typical", "wind", "sway", "armed", "sheets",
            "reviewed", "together", "designed", "notes",
            "quake")


class LaterVersion(RuntimeError):
    """The document's structural data are of a later version."""


def section(scene, name: str, default=None):
    """What the document keeps under ``name``, for reading."""
    if name not in SECTIONS:
        raise KeyError(name)
    return scene.plugin_data.get(KEY, {}).get(name, default)


def set_sections(scene, **sections) -> SetPluginDataCommand:
    """The step that keeps ``sections`` (None takes one away), the others
    staying as they are."""
    if unknown := set(sections) - set(SECTIONS):
        raise KeyError(*unknown)
    kept = dict(scene.plugin_data.get(KEY, {}))
    if kept.get("version", VERSION) > VERSION:
        raise LaterVersion(kept["version"])
    kept.update(sections)
    kept = {k: v for k, v in kept.items() if v is not None and k != "version"}
    return SetPluginDataCommand(
        KEY, {"version": VERSION, **kept} if kept else None)


# ---- results -----------------------------------------------------------------

@dataclass(frozen=True)
class Results:
    #: The :func:`mark` of the structure they are of.
    mark: str
    #: What fits a JSON text: each piece's checks, the sums, the time.
    summary: dict
    #: ``{name: array}``: forces along the bars, moments of the slabs.
    numbers: dict = field(default_factory=dict)


def mark(model: dict, version: str) -> str:
    """A name for the structure as it is given to the analysis, and for the
    analysis (its ``version``): the same for the same two, whatever order
    the dicts were filled in. What an earlier one worked out is out of date."""
    text = json.dumps([version, model], sort_keys=True,
                      separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def state(scene, of: str | None) -> str:
    """``none``, ``current`` or ``stale`` for the structure marked ``of``."""
    if scene.calc_results is None:
        return "none"
    return "current" if scene.calc_results.mark == of else "stale"


class SetResultsCommand(Command):
    """The results of the document changed for others (None: for none)."""

    def __init__(self, results: Results | None) -> None:
        self._other = results

    def do(self, scene) -> None:
        self._other, scene.calc_results = scene.calc_results, self._other
        scene.version += 1

    undo = do


def files(scene) -> dict[str, bytes]:
    """The results as the document writes them."""
    kept = scene.calc_results
    if kept is None:
        return {}
    numbers = io.BytesIO()
    np.savez_compressed(numbers, **kept.numbers)
    text = {"version": VERSION, "mark": kept.mark, "summary": kept.summary}
    return {SUMMARY: json.dumps(text, allow_nan=False).encode("utf-8"),
            NUMBERS: numbers.getvalue()}


def adopt(scene, found: dict[str, bytes]) -> None:
    """Take a loaded document's results; none when a file is missing or
    damaged, or they are of a later version: they are asked for again, and
    never keep a document from opening."""
    scene.calc_results = None
    if SUMMARY not in found or NUMBERS not in found:
        return
    try:
        text = json.loads(found[SUMMARY])
        if text["version"] > VERSION:
            return
        with np.load(io.BytesIO(found[NUMBERS]),
                     allow_pickle=False) as numbers:
            scene.calc_results = Results(
                text["mark"], text["summary"],
                {k: numbers[k] for k in numbers.files})
    except (ValueError, KeyError, TypeError, OSError, EOFError,
            zlib.error, zipfile.BadZipFile) as exc:
        log.warning("the results of the analysis could not be read: %s", exc)

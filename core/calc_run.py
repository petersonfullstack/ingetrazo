# SPDX-License-Identifier: GPL-3.0-or-later
"""The structure worked out, beside the program and piece by piece.

:class:`Run` is a thread that has the analysis solve every case, adds up what
went in and what came out, and tells each piece as it is done; what it leaves
is a :class:`core.calc_store.Results`, read by :mod:`core.calc_answer`. It
touches nothing of the document: whoever started it keeps the results, or
throws them away. The structure they are of is marked on them, so that one
changed since then is known to be out of date, with the pieces that changed."""
from __future__ import annotations

import hashlib
import json
import math
import queue
import threading
import time
from collections import defaultdict

import numpy as np

from core import calc_answer, calc_engine, calc_model, calc_store
from core.bim_engine import EngineError
from core.calc_answer import MY, MZ, N, Answer
from core.calc_engine import CalcRefused
from core.calc_model import TABLE, Structure
from core.i18n import tr
from core.units import localized

#: What it goes through, in this order; the first three are of the structure
#: itself (:func:`core.calc_model.now`).
STEPS = {"read": "Reading the model", "check": "Checking the structure",
         "loads": "Loads", "solve": "Solving the structure",
         "beams": "Beams", "columns": "Structural columns",
         "slabs": "Slabs", "supports": "Supports and sums"}
#: How a piece stands: the forces of it are known and nothing is verified yet;
#: or they are of the structure as it was.
READY, STALE = "ready", "stale"
#: At how many places the forces along a bar are kept.
PLACES = 12


def mark(s: Structure) -> str:
    """The name of the structure as it is now, for the analysis installed."""
    return calc_store.mark(s.model, calc_engine.version())


def mark_of(s: Structure) -> str:
    """:func:`mark`, worked out once."""
    if getattr(s, "_mark", None) is None:
        s._mark = mark(s)
    return s._mark


def state(scene, s: Structure | None) -> str:
    """``none``, ``current`` or ``stale``: of the results the document has."""
    if scene.calc_results is None or s is None:
        return "none"
    return calc_store.state(scene, mark_of(s))


def signs(s: Structure) -> dict:
    """What each piece is and carries, in short: another one when it, what
    holds it or what is on it changed."""
    parts = defaultdict(list)
    piece = {b.id: b.piece for b in s.bars.values()}
    piece.update({p.id: p.piece for p in s.panels})
    held = {r["node"]: r["fix"] for r in s.model["supports"]}
    for row in (*s.model["members"], *s.model["slabs"]):
        if row["id"] not in piece:
            continue
        own = {k: v for k, v in row.items() if k not in ("id", "i", "j")}
        ends = [(s.nodes[row[k]], held.get(row[k])) for k in ("i", "j")
                if k in row]
        parts[piece[row["id"]]].append([own, ends])
    for case in s.model["cases"]:
        for load in case["loads"]:
            for i in load.get("slabs") or (load.get("member")
                                           or load.get("slab"),):
                if i in piece:
                    parts[piece[i]].append([case["id"], {
                        k: v for k, v in load.items()
                        if k not in ("member", "slab", "slabs")}])
    return {n: hashlib.sha1("".join(sorted(json.dumps(
        x, sort_keys=True) for x in of)).encode()).hexdigest()[:10]
        for n, of in parts.items()}


def changed(s: Structure, results) -> set:
    """The pieces that are not as they were when it was worked out, or were
    not there."""
    was = results.summary["signs"]
    return {n for n, sign in signs(s).items() if was.get(str(n)) != sign}


def factors(s: Structure) -> str:
    """What the combinations are made from: the cases, with their factors.
    Changing them asks for no new analysis, but the greatest of the forces
    are others."""
    return json.dumps([[c.id, c.nature, c.sort, c.action, c.way, c.side,
                        c.less, c.gamma, c.psi] for c in s.cases])


def rows(s: Structure, results, answer: Answer) -> list[dict]:
    """The rows of :func:`pieces` with the factors of now: ``s`` is the
    structure the results are of."""
    now = factors(s)
    if results.summary["factors"] == now:
        return results.summary["pieces"]
    kept = getattr(s, "_rows", (None, None, None))
    if kept[:2] != (now, results.mark):
        kept = s._rows = (now, results.mark, list(pieces(s, answer)))
    return kept[2]


def put_on(s: Structure) -> dict:
    """What the model given to the analysis has on each storey, kN down: to
    be held against :attr:`Structure.table`."""
    out = defaultdict(float)
    where = {b.id: b.storey for b in s.bars.values()}
    where.update({p.id: p.storey for p in s.panels})
    area = {}
    for row in s.model["slabs"]:
        a = np.array(row["outline"])
        area[row["id"]] = _area(a) - sum(_area(np.array(h))
                                         for h in row["holes"])
    for case in s.model["cases"]:
        for x in case["loads"]:
            kind = x["type"]
            if kind == "weight":
                for m in s.model["members"]:
                    if m.get("weight"):
                        out[where[m["id"]]] += x["factor"] * m["weight"] * m[
                            "a"] * math.dist(s.nodes[m["i"]], s.nodes[m["j"]])
                for row in s.model["slabs"]:
                    out[where[row["id"]]] += x["factor"] * row[
                        "weight"] * row["t"] * area[row["id"]]
            elif kind == "line":
                out[where[x["member"]]] -= sum(x["q"]) / 2 * (
                    x["to"] - x["from"]) * x["dir"][2]
            elif kind == "point":
                out[where[x["member"]]] -= x["f"][2]
            elif kind == "area":
                out[where[x["slab"]]] -= x["q"][2] * area[x["slab"]]
            elif kind == "strip":
                out[where[x["slabs"][0]]] -= sum(
                    f[2] for f in x["f"]) / 2 * math.dist(x["from"], x["to"])
            elif kind == "patch":
                ring = np.array([(*p, 0.0) for p in x["outline"]])
                out[where[x["slabs"][0]]] -= x["q"][2] * _area(ring)
            elif kind == "spot":
                out[where[x["slabs"][0]]] -= x["f"][2]
    return out


def _area(ring) -> float:
    """Of a flat ring in space."""
    a = ring - ring[0]
    return float(np.linalg.norm(np.cross(a[:-1], a[1:]).sum(0)) / 2)


def astray(s: Structure) -> list[tuple]:
    """The storeys whose loads are not all on the structure: ``(storey, by
    the table, on it)``, kN."""
    on, out = put_on(s), []
    for r in s.table:
        want = sum(r[k] for k in TABLE)
        got = on.get(r["storey"], 0.0)
        if abs(want - got) > .001 * abs(want) + .05:
            out.append((r["name"], want, got))
    return out


class Run(threading.Thread):
    """``events`` hears, in turn: ``("step", key, part)``; ``("answer",
    Results)`` once they can be read; ``("piece", row)``, of :func:`pieces`,
    for each; and one last of ``("done", Results)``,
    ``("wrong", text, pieces)`` or ``("stopped",)``."""

    def __init__(self, s: Structure, make=calc_engine.Calc) -> None:
        super().__init__(daemon=True, name="calculation")
        self.s, self._make = s, make
        self.events: queue.Queue = queue.Queue()
        self.began = time.monotonic()
        self._calc = None
        self._off = threading.Event()
        self._lock = threading.Lock()

    def stop(self) -> None:
        """End it; what was there before stays."""
        self._off.set()
        with self._lock:
            if self._calc is not None:
                self._calc.close()

    def run(self) -> None:
        try:
            last = self._work()
        except CalcRefused as why:
            last = ("wrong", *calc_model.refused(self.s, why))
        except EngineError as why:
            last = ("wrong", str(why), [])
        except _Stopped:
            last = ("stopped",)
        except Exception as why:          # said, and not lost with the thread
            import logging
            logging.getLogger(__name__).exception("the calculation failed")
            last = ("wrong", f"{type(why).__name__}: {why}", [])
        with self._lock:
            if self._calc is not None:
                self._calc.close()
        self.events.put(("stopped",) if self._off.is_set() else last)

    def _tell(self, *event) -> None:
        if self._off.is_set():
            raise _Stopped
        self.events.put(event)

    def _work(self) -> tuple:
        lost = astray(self.s)
        if lost:
            name, want, got = lost[0]
            return "wrong", tr(
                "{storey}: {want} kN of loads and {got} kN on the structure",
                storey=name, want=localized(f"{want:.1f}"),
                got=localized(f"{got:.1f}")), []
        self._tell("step", "solve", 0.0)
        calc = self._make()
        with self._lock:
            self._calc = calc
        notes = []

        def told(answer) -> None:
            self._tell("step", "solve", .05 + .85 * answer.get(
                "done", 0) / max(answer.get("all", 1), 1))
        model = self.s.model
        try:
            got = calc.analyse(model, told)
        except CalcRefused as why:
            if why.code != "staged-loose":
                raise
            # It hangs from what is over it, or only stands once that is
            # there.
            names, _n = calc_model.meant(
                self.s, why.about.partition(" ")[2])
            notes.append(tr("Before what comes after it is built it does not "
                            "stand ({names}): taken as built all at once.",
                            names=names))
            got = calc.analyse(calc_model.at_once(model), told)
        rows = calc.bars("cases", count=PLACES)
        self._tell("step", "solve", 1.0)
        results = self._kept(got, rows, notes)
        answer = Answer(self.s, results)
        self._tell("answer", results)
        done = results.summary["pieces"] = []
        kind = None
        counts = {"beams": len(self.s.lines), "columns": len(self.s.stacks),
                  "slabs": len(self.s.panels)}
        k = 0
        for row in pieces(self.s, answer):
            if row["kind"] != kind:
                kind, k = row["kind"], 0
            k += 1
            done.append(row)
            self._tell("step", kind, k / counts[kind])
            self._tell("piece", row)
        self._tell("step", "supports", 1.0)
        results.summary["seconds"] = round(time.monotonic() - self.began, 1)
        return "done", results

    def _kept(self, got: dict, rows: dict, notes: list):
        """The answer of the analysis as the document keeps it."""
        sets = got["analyses"][0]["sets"]
        order = [r["id"] for r in sets]
        bars = [m["id"] for m in self.s.model["members"]
                if m["kind"] != "stub"]
        one = [np.stack([rows[b][c] for c in order]) for b in bars]
        ends = np.cumsum([0] + [a.shape[1] for a in one])
        all_ = np.concatenate(one, 1) if one else np.zeros((len(order), 0, 10))
        n = len(got["points"]) // 3
        slabs = [r["slabs"] for r in sets]
        flat = slabs[0] is None
        summary = {
            "version": got["version"], "cases": order, "bars": bars,
            "names": {c.id: c.name for c in self.s.cases},
            "sums": {r["id"]: (round(-r["applied"][2], 4) + 0.0, round(
                r["reacted"][2], 4) + 0.0) for r in sets},
            "factors": factors(self.s),
            "when": time.strftime("%Y-%m-%d %H:%M"), "notes": notes,
            "signs": {str(k): v for k, v in signs(self.s).items()}}
        small = np.float32
        numbers = {
            "bar_ends": ends.astype(np.int32),
            "bar_x": all_[0, :, 0].astype(small),
            "bar_f": all_[:, :, 1:].astype(small),
            "supports": np.stack([r["reactions"].reshape(-1, 6)
                                  for r in sets]).astype(small),
            "points": got["points"].reshape(-1, 3).astype(small),
            "down": np.stack([r["moved"].reshape(n, 6)[:, 2]
                              for r in sets]).astype(small),
            "triangles": got["triangles"].reshape(-1, 3).astype(np.int32),
            "slab_of": np.zeros((0, 2), np.int32) if flat else np.stack([
                slabs[0]["slab"], slabs[0]["point"]], 1).astype(np.int32),
            "slab_m": np.zeros((len(order), 0, 8), small) if flat
            else np.stack([x["m"].reshape(-1, 8) for x in slabs]
                          ).astype(small)}
        return calc_store.Results(calc_store.mark(
            self.s.model, got["version"]), summary, numbers)


class _Stopped(Exception):
    pass


def pieces(s: Structure, a: Answer):
    """A row for each line of beams, stack of columns and panel, as it is
    worked out: its numbers, its name, its storey and the greatest of its
    forces, kN and kNm."""
    for line in s.lines:
        of = a.line(line)
        low, high = a.peaks(of, MY)
        shear = max(a.peaks(of, calc_answer.VZ), key=lambda p: abs(p.value))
        yield {"kind": "beams", "name": line.name, "storey": line.storey,
               "pieces": list(line.pieces), "worst": {
                   "bottom": _said(high), "top": _said(low),
                   "shear": _said(shear, True)}}
    for stack in s.stacks:
        lifts = a.lifts(stack)
        if not lifts:
            yield {"kind": "columns", "name": stack.name, "storey": "",
                   "pieces": list(stack.pieces), "worst": {}}
            continue
        of = a.stack(stack)
        worst = {"axial": min(a.peaks(of, N), key=lambda p: p.value)}
        for name, what in (("my", MY), ("mz", MZ)):
            worst[name] = max(a.peaks(of, what), key=lambda p: abs(p.value))
        yield {"kind": "columns", "name": stack.name,
               "storey": lifts[0].storey, "pieces": list(stack.pieces),
               "worst": {k: _said(p, k != "axial") for k, p in worst.items()}}
    for p in s.panels:
        got = a.panel(p)
        if p.angle is None:
            sides = {side: max((got[side, w][0] for w in "xy"),
                               key=lambda q: abs(q.value))
                     for side in ("bottom", "top")}
            worst = {**{k: _said(v) for k, v in sides.items()},
                     "shear": _said(got["shear"])}
        else:
            worst = {k: [round(v / (1 if k != "top" else -1), 3),
                         q.combination] for k, (q, v, _bar) in got.items()}
        yield {"kind": "slabs", "name": p.name, "storey": p.storey,
               "pieces": [p.piece], "worst": worst}


def _said(p, plain: bool = False) -> list:
    return [round(abs(p.value) if plain else p.value, 3), p.combination]

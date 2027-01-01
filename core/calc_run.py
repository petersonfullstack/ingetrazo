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
import queue
import threading
import time
from collections import defaultdict

import numpy as np

from core import (calc_answer, calc_engine, calc_model, calc_store, calc_sway,
                  calc_wind)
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
         "sway": "Stability and second order",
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


def answer_of(scene) -> tuple:
    """What the document's results can be read with: the structure they are
    of, the :class:`Answer`, and whether they are out of date; None twice when
    there are none, or their structure is no longer known."""
    link = scene.bim
    going = link and link.working
    results = going[0] if going else scene.calc_results
    if results is None or link is None:
        return None, None, False
    now = calc_model.now(scene)
    late = now is None or mark_of(now) != results.mark
    if not late and not going:
        link.worked = (results.mark, now)
    mark, s = (results.mark, going[1]) if going else link.worked
    if mark != results.mark or s is None:
        return None, None, late
    if getattr(s, "_answer", (None,))[0] is not results:
        s._answer = (results, Answer(s, results))
    return s, s._answer[1], late


def signs(s: Structure) -> dict:
    """What each piece is and carries, in short: another one when it, what
    holds it or what is on it changed."""
    parts = defaultdict(list)
    piece = {b.id: b.piece for b in s.bars.values()}
    piece.update({p.id: p.piece for p in (*s.panels, *s.shells)})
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
                        c.less, c.gamma, c.psi] for c in s.cases]
                      + [s.factors] * bool(s.factors))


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
    where.update({p.id: p.storey for p in (*s.panels, *s.shells)})
    down = {c.id for c in s.cases if c.nature not in (
        *calc_wind.SIDEWAYS, *calc_wind.IMPOSED)}
    for _case, on, kn, _at in calc_wind.downwards(
            s.nodes, s.model["members"], s.model["slabs"],
            [c for c in s.model["cases"] if c["id"] in down]):
        out[where[on]] += kn
    return out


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


class _Rows:
    """What an analysis answered, set by set: its bars, its movements, its
    slabs and its supports; one set may take the place of another."""

    def __init__(self, calc, answer: dict) -> None:
        self.sets = [dict(r) for r in answer["sets"]]
        self.order = [r["id"] for r in self.sets]
        self.bars = {b: dict(of) for b, of in calc.bars(
            answer["id"], count=PLACES).items()} if self.sets else {}

    def take(self, name: str, other: _Rows, of: str, factor: float,
             less: _Rows | None = None, but: str = "") -> None:
        """The set ``name`` becomes ``factor`` times the set ``of`` of
        another, less the set ``but``."""
        def mixed(a, b=None):
            return (a if b is None else a - b) * factor
        k = self.order.index(name)
        new = other.sets[other.order.index(of)]
        old = less.sets[less.order.index(but)] if less else None
        row = self.sets[k]
        for key in ("reactions", "moved"):
            row[key] = mixed(new[key], old[key] if old else None)
        for key in ("applied", "reacted"):
            row[key] = [mixed(v, old[key][n] if old else None)
                        for n, v in enumerate(new[key])]
        if new["slabs"] is not None:
            row["slabs"] = {**new["slabs"], "m": mixed(
                new["slabs"]["m"], old["slabs"]["m"] if old else None)}
        for b, sets in self.bars.items():
            rows = np.array(other.bars[b][of])
            if less:
                rows[:, 1:] -= less.bars[b][but][:, 1:]
            rows[:, 1:] *= factor
            sets[name] = rows

    def keep(self, name: str, as_: str) -> None:
        """A set twice, before another takes its place."""
        if as_ not in self.order:
            self.sets.append({**self.sets[self.order.index(name)],
                              "id": as_})
            self.order.append(as_)
            for sets in self.bars.values():
                sets[as_] = sets[name]

    def add(self, other: _Rows) -> None:
        self.sets += other.sets
        self.order += other.order
        for b, sets in other.bars.items():
            self.bars[b].update(sets)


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
        except (EngineError, _Wrong) as why:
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
        parts = {a["id"]: a for a in got["analyses"]}
        cases = _Rows(calc, parts["cases"])
        self._tell("step", "solve", 1.0)
        self._tell("step", "sway", 0.0)
        sway = self._sideways(calc, parts, cases)
        self._imposed(calc, cases)
        self._tell("step", "sway", 1.0)
        results = self._kept(got, cases, notes)
        results.summary["sway"] = sway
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

    def _sideways(self, calc, parts: dict, cases: _Rows) -> dict | None:
        """The stability of the whole; the cases that push it sideways become
        those of a structure that cracked, with what the second order adds to
        them. As they were, they stay for the service."""
        s = self.s
        ways = calc_sway.sideways(s)
        for case in ways:
            cases.keep(case.id, calc_wind.PLAIN + case.id)
        soft = _Rows(calc, parts["sway"]) if ways else None
        whole = calc_sway.Moved(s, cases.sets, cases.order)
        out = calc_sway.look(
            s, s.sway, calc_sway.Moved(s, soft.sets, soft.order)
            if ways else whole, whole, parts["cases"]["periods"],
            parts["turns"]["sets"] if "turns" in parts else [])
        for case in ways:
            if out["cases"][case.id]["how"] not in ("first", "pdelta",
                                                    "steel"):
                cases.take(case.id, soft, case.id,
                           out["factors"][case.id])
        late = [c for c in ways if out["factors"][c.id] is None]
        if late:
            few = {b for c in late for b in out["cases"][c.id].get(
                "few", ())}
            if few:
                out["light"] = calc_sway.light(s, cases.bars, late[0], few)
            self._second(calc, late, soft, cases, out)
        steel = [c for c in ways if out["cases"][c.id]["how"] == "steel"]
        if steel:
            out["steel"] = self._steel(calc, steel, cases, out)
        return out

    def _steel(self, calc, ways, cases, out) -> dict:
        """P-Δ of a structure of steel (NBR 8800, 4.10.7): how much more it
        goes sideways tells its class; past the first of them its stiffness
        is 80 % of its own, and in the last one what it is out of plumb goes
        along with the wind too."""
        leans, model, beside = {c.id for c in ways}, self.s.model, {}
        got = self._pdelta(calc, ways, out, "steel", model)
        ratio = calc_sway.grown(self.s, ways, got, cases)
        kind = calc_sway.moves(ratio)
        if kind != "small":
            model = {**model, "members": [{
                **m, **{k: m[k] * calc_sway.SOFTER for k in ("e", "g")}}
                if m["kind"] == "steel" else m for m in model["members"]]}
            if kind == "large":
                beside = {c.id: tilt for c in ways if c.nature == "wind"
                          for tilt in (f"tilt|{c.way[0]}",) if tilt in leans}
            got = self._pdelta(calc, ways, out, "steel", model, beside)
        both, first, of = got
        for c in ways:
            cases.take(c.id, both, c.id, 1 / 1.4, first, of[c.id])
        return {"ratio": ratio, "class": kind, "leans": bool(beside),
                "stiff": 1.0 if kind == "small" else calc_sway.SOFTER}

    def _pdelta(self, calc, late, out, code: str = "concrete", model=None,
                beside: dict | None = None) -> tuple:
        """Each case with the weight that goes with it in the second order,
        the weight alone in both, and which weight goes with each."""
        model, sets, lone, of = model or self.s.model, [], {}, {}
        beside = {**self.s.wind.beside, **(beside or {})}
        for c in late:
            down, _n = calc_sway.heaviest(self.s, c, code)
            sets.append({"id": c.id, "factors": {**down, **dict.fromkeys(
                filter(None, (c.id, beside.get(c.id))), 1.4)}})
            of[c.id] = lone.setdefault(tuple(sorted(down.items())), {
                "id": f"0{len(lone)}", "factors": down})["id"]
        lone = list(lone.values())
        way = next(a for a in model["analyses"] if a["id"] == "sway")
        try:
            got = calc.analyse({**model, "analyses": [
                {**way, "id": "second", "second": "global",
                 "sets": sets + lone}, {**way, "id": "first", "sets": lone}]})
        except CalcRefused as why:
            if why.code != "unstable":
                raise
            c = next((c for c in late if c.id in why.about.replace(
                ",", " ").split()), late[0])
            gz = out["cases"][c.id]["gz"]
            raise _Wrong(tr(
                "{case}: it does not stand once the second order counts (γz "
                "{gz}). It is too slender sideways: larger columns or beams, "
                "or walls.", case=c.name, gz="∞" if gz is None
                else localized(f"{gz:.2f}"))) from why
        return *(_Rows(calc, a) for a in got["analyses"]), of

    def _second(self, calc, late, soft, cases, out) -> None:
        """P-Δ: each case with the weight that goes with it, less the weight
        alone in the first order; what is left over the factor of the case is
        the case, its second order in it."""
        both, first, of = self._pdelta(calc, late, out)
        for c in late:
            cases.take(c.id, both, c.id, 1 / 1.4, first, of[c.id])
            row = out["cases"][c.id]
            row["turns"] = next(r["turns"] for r in both.sets
                                if r["id"] == c.id)
            # What the weight alone makes of a structure that leans under it
            # is in the case, and is no measure of what the case grew.
            alone = self._turned(c, soft, c.id)
            row["more"] = (self._turned(c, both, c.id) - self._turned(
                c, both, of[c.id])) / 1.4 / alone if abs(alone) > 1e-6 else 1.0

    def _turned(self, case, rows: _Rows, name: str) -> float:
        """What the feet hold against being turned over the way of a case, in
        a set, kNm."""
        nodes, feet = self.s.nodes, self.s.model["supports"]
        r = np.asarray(rows.sets[rows.order.index(name)]["reactions"]
                       ).reshape(-1, 6)
        at = np.array([nodes[p["node"]] for p in feet])
        at -= [*at[:, :2].mean(0), at[:, 2].min()]
        way = calc_sway.way_of(self.s, case)
        return float(-(r[:, 2] * (at[:, :2] @ way)).sum() + (
            r[:, 4] * way[0] - r[:, 3] * way[1]).sum() - (
                (r[:, :2] @ way) * at[:, 2]).sum())

    def _imposed(self, calc, cases) -> None:
        """What swells or shrinks, with the floors free to do it."""
        swell = [c.id for c in self.s.cases if c.id.startswith("heat|")
                 or c.id == "set|shrink"]
        if not swell:
            return
        model = self.s.model
        first = model["analyses"][0]
        got = calc.analyse({**model, "floors": [], "analyses": [{
            "id": "swell", "torsion": first["torsion"], "sets": [
                {"id": i, "factors": {i: 1.0}} for i in swell]}],
            # The others stay, for the places along the bars are of them all.
            "cases": [{**c, "loads": [x for x in c["loads"]
                                      if x["type"] != "floor"]}
                      for c in model["cases"]]})
        cases.add(_Rows(calc, got["analyses"][0]))

    def _kept(self, got: dict, rows: _Rows, notes: list):
        """The answer of the analysis as the document keeps it."""
        sets, order = rows.sets, rows.order
        bars = [m["id"] for m in self.s.model["members"]
                if m["kind"] != "stub"]
        one = [np.stack([rows.bars[b][c] for c in order]) for b in bars]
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


class _Wrong(Exception):
    """What keeps it from being worked out, said to the user."""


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

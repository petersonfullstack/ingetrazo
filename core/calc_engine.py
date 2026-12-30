# SPDX-License-Identifier: GPL-3.0-or-later
"""The structural analysis, run beside the program (rust/ingetrazo_calc).

It knows bars, slabs, floors, loads and nothing of the drawing: what it is
given and what it answers are in that crate's ``model.rs`` and ``main.rs``,
in kN, m and kN/m², global Z up. The drawing is turned into it elsewhere."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from core.bim_engine import EngineError, Served, find_program
from core.i18n import tr

ENV = "INGETRAZO_CALC_ENGINE"
NAME = "ingetrazo-calc.exe" if sys.platform == "win32" else "ingetrazo-calc"

#: The columns of :meth:`Calc.bars`.
STATION = ("x", "N", "Vy", "Vz", "T", "My", "Mz", "ux", "uy", "uz")


#: The version of a program, by its path and when it was made.
_versions: dict = {}


def version() -> str:
    """The version of the analysis installed, as its answers carry it; "" when
    there is none."""
    program = find_calc()
    if program is None:
        return ""
    key = (str(program), program.stat().st_mtime_ns)
    if key not in _versions:
        calc = Calc(program)
        try:
            _versions[key] = calc.ask("version")
        finally:
            calc.close()
    return _versions[key]


class CalcRefused(RuntimeError):
    """What was given cannot be analysed: ``code`` says why (``loose``,
    ``unstable``, ``unbalanced``, ``slab-over``…) and ``about`` names the
    piece."""

    def __init__(self, code: str, about: str) -> None:
        super().__init__(f"{code}: {about}")
        self.code = code
        self.about = about


def find_calc() -> Path | None:
    return find_program(NAME, ENV, "ingetrazo_calc")


class Calc(Served):
    """One analysis at a time. It may take long: call it off the window's
    thread, and :meth:`close` it from another to stop."""

    def __init__(self, program: Path | None = None) -> None:
        program = program or find_calc()
        if program is None:
            raise EngineError(tr("The analysis engine is not installed"))
        super().__init__(program)

    def ask(self, what: str, told=None, **given):
        """The answer; ``told`` hears what it is doing meanwhile."""
        try:
            self._send({"do": what, **given})
            while "doing" in (answer := self._read()):
                if told is not None:
                    told(answer)
        except (OSError, ValueError, EngineError) as exc:
            self.close()
            raise EngineError(tr("the engine stopped")) from exc
        except BaseException:
            # Whoever listened gave up: the answer still to come would be
            # taken for the next one's.
            self.close()
            raise
        if "error" in answer:
            raise CalcRefused(**answer["error"])
        return answer["ok"]

    def analyse(self, model: dict, told=None) -> dict:
        """The answer has, beside each analysis, the ``warnings`` to be shown
        (a bar that ends just short of a slab) and the ``version`` of what
        worked it out, for :func:`core.calc_store.mark`."""
        return self.ask("analyse", told, model=model)

    def bars(self, analysis: str, set: str | None = None,
             members: list[str] | None = None, count: int = 20) -> dict:
        """``{bar: {set: rows}}``, a row at each place along the bar with
        the columns of :data:`STATION`."""
        got = self.ask("bar", analysis=analysis, set=set, members=members,
                       count=count)
        return {bar: {name: np.reshape(rows, (-1, len(STATION)))
                      for name, rows in sets.items()}
                for bar, sets in got.items()}

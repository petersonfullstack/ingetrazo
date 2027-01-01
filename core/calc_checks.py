# SPDX-License-Identifier: GPL-3.0-or-later
"""One verification of a piece of the structure, in the one form that the
Check Reinforcement window, the design and its report all use: what was
looked at, the value, the limit, the clause and how it ended."""
from __future__ import annotations

from dataclasses import dataclass, field

from core.i18n import tr
from core.units import localized

#: How a verification may end, the worst first: against the code; hanging on
#: the forces, not worked out yet; not looked at; right.
FAIL, FORCE, UNVERIFIED, PASS = "fail", "force", "unverified", "pass"
RESULTS = {FAIL: "Does not pass", FORCE: "Needs the forces",
           UNVERIFIED: "Not verified", PASS: "It passes"}
#: The units values are shown in: the factor from metres and the places.
UNITS = {"cm": (100.0, 1), "mm": (1000.0, 1), "cm²": (1e4, 2),
         "cm²/m": (1e4, 2), "%": (100.0, 3), "": (1.0, 2), "n": (1.0, 0),
         "MPa": (1e-3, 2), "Hz": (1.0, 1), "kN": (1.0, 1),
         "kN/m": (1.0, 1), "m/s²": (1.0, 3), "kN/m²": (1.0, 0), "kNm": (1.0, 1),
         "min": (1.0, 0), "°C": (1.0, 0)}


@dataclass(frozen=True)
class Check:
    #: What is verified, in English; shown through :func:`core.i18n.tr`.
    name: str
    #: The clause of NBR 6118 it is of ("" for a criterion of the program).
    clause: str
    result: str
    value: float | None = None
    limit: float | None = None
    #: Whether ``limit`` is the least (``≥``) or the most (``≤``).
    least: bool = True
    unit: str = "cm"
    #: What else there is to say, in the user's language.
    note: str = ""
    #: What puts it right by itself (a key of :mod:`core.rebar_code`), when
    #: there is a single way to.
    fix: str = ""
    #: How much of the piece it uses, 1.0 being all of it: of those that hang
    #: on the forces.
    used: float | None = None
    #: The limit there would be with the bars pulled for all they take, of
    #: those that wait for the forces.
    wants: float = 0.0
    #: The same with them pressed for all they take, where less may do.
    full: float = 0.0
    #: The formula with its numbers, for the report.
    how: str = ""

    def shown(self, value: float | None) -> str:
        if value is None:
            return "—"
        k, places = UNITS[self.unit]
        text = f"{value * k:.{places}f}"
        if places:
            text = text.rstrip("0").rstrip(".")
        unit = "" if self.unit == "n" else self.unit
        return localized(text) + (f" {unit}" if unit else "")

    def limit_text(self) -> str:
        return "—" if self.limit is None else (
            ("≥ " if self.least else "≤ ") + self.shown(self.limit))

    def title(self) -> str:
        return tr(self.name)


def code_of(checks) -> str:
    """The head of the column of clauses: a clause that names no code is of
    NBR 6118."""
    said = [c.clause for c in checks if c.clause]
    return tr("Clause") if said and all("NBR" in s for s in said) \
        else "NBR 6118" if not any("NBR" in s for s in said) \
        else tr("Clause (of NBR 6118 when it names none)")


#: Lengths this near one another are the same.
SAME = 5e-4


def compared(name: str, clause: str, value: float, limit: float,
             least: bool = True, unit: str = "cm", *, slack: float = SAME,
             otherwise: str = FAIL, **more) -> Check:
    """``value`` against ``limit``; ``otherwise`` is how it ends when it is
    out of it."""
    right = value >= limit - slack if least else value <= limit + slack
    return Check(name, clause, PASS if right else otherwise, value, limit,
                 least, unit, **more)


class Judged:
    """What a piece with its bars was found to be: its ``rows`` of checks."""

    rows: list

    @property
    def checks(self) -> list:
        return self.rows

    @property
    def fails(self) -> list:
        return [c for c in self.checks if c.result == FAIL]

    @property
    def worst(self) -> Check | None:
        """The one that is used the most."""
        return max((c for c in self.checks if c.used is not None),
                   key=lambda c: c.used, default=None)


@dataclass(frozen=True)
class Report:
    """What was verified of a piece."""

    #: The engine's number of the piece, its kind and its name.
    piece: int
    kind: str
    name: str
    checks: tuple = field(default_factory=tuple)

    @property
    def result(self) -> str:
        """The worst of them."""
        found = {c.result for c in self.checks}
        return next((r for r in RESULTS if r in found), UNVERIFIED)

    def count(self, result: str) -> int:
        return sum(c.result == result for c in self.checks)

    def ordered(self) -> list[Check]:
        """The worst first, each kind in the order it was looked at."""
        order = list(RESULTS)
        return sorted(self.checks, key=lambda c: order.index(c.result))

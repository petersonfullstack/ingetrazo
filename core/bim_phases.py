# SPDX-License-Identifier: GPL-3.0-or-later
"""The phases of the work in the BIM project: which each element is built and
demolished in, and which of them the model shows. The plans and the tables
follow the phase and the filter of their own view, in the engine; the model
follows :attr:`BimLink.phase`, and puts away the elements it leaves out."""
from __future__ import annotations

from core.bim_link import NOTHING, BimCommand, BimLink, element_id, number

STATUSES = ("existing", "demolished", "new", "temporary")
DISPLAYS = ("by_category", "overridden", "not_displayed")
#: Without a filter chosen the model shows what stands when the phase ends.
STANDING = {"existing": True, "demolished": False, "new": True,
            "temporary": False}


def phases(link: BimLink) -> list[dict]:
    """The earliest first: ``id``, ``name``, ``description``, ``created``,
    ``demolished``, ``views``."""
    return link.query("phases_list")


def filters(link: BimLink) -> list[dict]:
    return link.query("phase_filters_list")


def named(link: BimLink, key: str, **given) -> str:
    """One of the engine's texts with its blanks filled."""
    text = link.word(key)
    for name, value in given.items():
        text = text.replace(f"{{ ${name} }}", str(value))
    return text


def status(row: dict, phase: int) -> str | None:
    """What an element is in the phase of that index: one of
    :data:`STATUSES`, ``None`` when it is not there. ``row``: what the
    project says of it."""
    built, razed = row["built"], row["razed"]
    if built > phase or (razed is not None and razed < phase):
        return None
    if built == phase:
        return "new" if razed != phase else "temporary"
    return "existing" if razed != phase else "demolished"


def left_out(link: BimLink) -> set:
    """The elements shown in the model that its phase and filter leave out."""
    rows = link.project["elements"]
    phase, chosen, _option = link.phase
    if phase is None and chosen is None and all(
            row.get("razed") is None for row in rows.values()):
        return set()
    order = {p["id"]: k for k, p in enumerate(phases(link))}
    at = order.get(phase, len(order) - 1)
    kept = next(({s: f[s] != "not_displayed" for s in STATUSES}
                 for f in filters(link) if f["id"] == chosen), STANDING)
    out = set()
    for i in link.shown:
        row = rows.get(str(number(i)))
        if row and row.get("built") is not None and not kept.get(
                status(row, at), False):
            out.add(i)
    return out


def follow(link: BimLink, scene, step: BimCommand) -> None:
    """After a change: the elements the phase shown leaves out put away, and
    those it has again brought back."""
    out = left_out(link)
    for i in out ^ link.put_away:
        shown = link.shown.get(i)
        if shown is not None:
            step._hidden.append((shown.group, shown.group.hidden, i in out))
            shown.group.hidden = i in out
            if i in out:
                scene.selection.discard(shown.group)
    step._away = (link.put_away, out)
    link.put_away = out


def show(phase=None, chosen=None, option=None) -> BimCommand:
    """The model as it is in ``phase`` (None: the last one) by the filter
    ``chosen`` (None: what stands at its end), with the design ``option``
    worked on (None: the main model)."""
    command = BimCommand(lambda link, _scene: link.run(
        "option_active_set", option=option))
    command._phase = (phase, chosen, option)
    return command


def _ids(groups) -> list:
    return [number(element_id(g)) for g in groups]


def demolish(groups, phase=None) -> BimCommand:
    """The elements ``groups`` demolished in ``phase``: the one the model
    shows unless said."""
    def work(link, _scene):
        at = phase or link.phase[0] or phases(link)[-1]["id"]
        return link.run("elements_demolish", ids=_ids(groups), phase=at)
    return BimCommand(work)


def set_phase(ids, **what) -> BimCommand:
    """``created`` and ``demolished`` (None: it stays) of the engine's
    elements ``ids``."""
    return BimCommand(lambda link, _scene: link.run(
        "elements_phase_set", ids=ids, **{
            k: NOTHING if v is None else v for k, v in what.items()}))


def run(command: str, **args) -> BimCommand:
    """A change of the phases themselves or of their filters."""
    return BimCommand(lambda link, _scene: link.run(command, **args))

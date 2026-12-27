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


def there(link: BimLink, chosen: tuple) -> tuple:
    """``(phase, filter, option)`` without those that are no more."""
    phase, filtered, option = chosen
    if phase is not None and phase not in {p["id"] for p in phases(link)}:
        phase = None
    if filtered is not None and filtered not in {
            f["id"] for f in filters(link)}:
        filtered = None
    if option is not None and option not in _options(link):
        option = None
    return phase, filtered, option


def _options(link: BimLink) -> dict:
    """``{option: its set}``."""
    return {o["id"]: s for s in link.query("options_list")["sets"]
            for o in s["options"]}


def _other_options(link: BimLink) -> set:
    """The elements of the design options not shown: of each set the one
    worked on is, or else its primary one."""
    rows, sets = link.project["elements"], None
    out = set()
    for i in link.shown:
        row = rows.get(str(number(i)))
        if row is None:
            continue
        host = rows.get(str(row["host"])) if row["host"] else None
        option = row["option"] if row["option"] is not None else (
            host or {}).get("option")
        if option is None:
            continue
        sets = sets or _options(link)
        of, worked = sets[option], link.phase[2]
        ids = {o["id"] for o in of["options"]}
        if option != (worked if worked in ids else of["primary"]):
            out.add(i)
    return out


def left_out(link: BimLink) -> set:
    """The elements shown in the model that its phase and filter leave out."""
    rows = link.project["elements"]
    phase, chosen, _option = link.phase
    if phase is None and chosen is None and all(
            row.get("razed") is None for row in rows.values()):
        return _other_options(link)
    order = {p["id"]: k for k, p in enumerate(phases(link))}
    at = order.get(phase, len(order) - 1)
    kept = next(({s: f[s] != "not_displayed" for s in STATUSES}
                 for f in filters(link) if f["id"] == chosen), STANDING)
    out = _other_options(link)
    for i in link.shown:
        row = rows.get(str(number(i)))
        if row and row.get("built") is not None and not kept.get(
                status(row, at), False):
            out.add(i)
    return out


def follow(link: BimLink, scene, step: BimCommand) -> None:
    """After a change: the elements the phase and the option shown leave out
    put away, and those they have again brought back, save the ones the user
    had hidden."""
    out = left_out(link)
    was = (link.put_away, link.hidden_by_hand)
    by_hand = {i for i in link.hidden_by_hand if i in out}
    for i in out ^ link.put_away:
        shown = link.shown.get(i)
        if shown is None:
            continue
        before = shown.group.hidden
        if i in out and before:
            by_hand.add(i)
        after = i in out or i in link.hidden_by_hand
        step._hidden.append((shown.group, before, after))
        shown.group.hidden = after
        if after:
            scene.selection.discard(shown.group)
    link.put_away, link.hidden_by_hand = out, by_hand
    step._away = (was, (out, by_hand))


def out_of_phase(scene) -> set:
    """The groups hidden by the phase alone, by their uid: a scene does not
    remember them as hidden."""
    link = scene.bim
    return {link.shown[i].group.uid for i in link.put_away
            - link.hidden_by_hand if i in link.shown} if link else set()


def hold(scene) -> None:
    """What the phase leaves out stays so after "Unhide" or a scene that
    showed everything: it was only not hidden by hand any more."""
    link = scene.bim
    for i in link.put_away if link is not None else ():
        shown = link.shown.get(i)
        if shown is not None and not shown.group.hidden:
            shown.group.hidden = True
            link.hidden_by_hand.discard(i)
            scene.selection.discard(shown.group)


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

# SPDX-License-Identifier: GPL-3.0-or-later
"""The BIM engine: ConstructCraft's (GPL-3.0-or-later), run beside the
program and spoken to over its standard input and output (rust/ingetrazo_bim).

Nothing here knows the model: :class:`Engine` starts the process, asks it for
things one at a time and turns its answers into dicts and arrays. The scene's
side of it is :mod:`core.bim_link`."""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np

from core.i18n import tr

#: Where the engine's program is, when it is not beside this one.
ENV = "INGETRAZO_BIM_ENGINE"
NAME = "ingetrazo-bim.exe" if sys.platform == "win32" else "ingetrazo-bim"
#: The longest any one thing may take (seconds) before the engine is given
#: up for lost.
CALL_SECONDS = 120.0

_KINDS = {"f64": np.float64, "i32": np.int32, "u8": np.uint8}


class EngineError(RuntimeError):
    """The engine is not there, or stopped answering."""


class EngineRefused(RuntimeError):
    """The engine is well and will not do what it was asked."""


def find_engine() -> Path | None:
    """The engine's program: the one :data:`ENV` names, the one shipped with
    the program, or the one built or installed for this user."""
    return find_program(NAME, ENV, "ingetrazo_bim")


def find_program(name: str, env: str, crate: str) -> Path | None:
    """One of our own programs, from the folder ``crate`` of rust/."""
    from core.paths import app_root, user_log_dir
    places = [app_root() / "bim-engine", app_root(),
              user_log_dir() / "bim-engine",
              app_root() / "rust" / crate / "target" / "release"]
    named = os.environ.get(env)
    if named:
        places.insert(0, Path(named))
    for place in places:
        for path in (place, place / name):
            if path.is_file():
                return path
    return None


def _decode(text: bytes, numbers: bytes):
    def read(v):
        if isinstance(v, dict):
            if "$buf" in v:
                return np.frombuffer(numbers, _KINDS[v["t"]], v["n"],
                                     v["$buf"])
            return {k: read(x) for k, x in v.items()}
        return [read(x) for x in v] if isinstance(v, list) else v
    out = json.loads(text)
    return read(out) if numbers else out


class Served:
    """A program of ours run beside this one: asked in lines of JSON, it
    answers with a text and the numbers after it."""

    def __init__(self, program: Path) -> None:
        try:
            self._process = subprocess.Popen(
                [str(program)], stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as exc:
            raise EngineError(str(exc)) from exc

    @property
    def alive(self) -> bool:
        return self._process.poll() is None

    def _send(self, given: dict) -> None:
        line = json.dumps(given, ensure_ascii=False, default=_plain)
        self._process.stdin.write(line.encode("utf-8") + b"\n")
        self._process.stdin.flush()

    def _read(self) -> dict:
        size, extra = struct.unpack("<II", self._exactly(8))
        text = self._exactly(size)
        return _decode(text, self._exactly(extra))

    def _exactly(self, n: int) -> bytes:
        data = self._process.stdout.read(n) if n else b""
        if len(data) < n:
            raise EngineError("closed")
        return data

    def close(self) -> None:
        if self._process.poll() is None:
            self._process.kill()
        self._process.wait(5)
        for pipe in (self._process.stdin, self._process.stdout):
            try:
                pipe.close()
            except OSError:
                pass

    def __del__(self) -> None:
        if getattr(self, "_process", None) is not None:
            self.close()


class Engine(Served):
    """One engine, with one project open: a document's."""

    def __init__(self, program: Path) -> None:
        super().__init__(program)
        #: ``{key: words}`` of the engine's own texts, in the user's language.
        self.words: dict = self.ask("language", code=_language())

    def ask(self, what: str, **given):
        """The answer to one request; :class:`EngineRefused` with the
        engine's reason when it will not."""
        if not self.alive:
            raise EngineError(tr("the engine stopped"))
        # One that hangs is stopped, which ends the reading below.
        watch = threading.Timer(CALL_SECONDS, self._process.kill)
        watch.daemon = True
        watch.start()
        try:
            self._send({"do": what, **given})
            answer = self._read()
        except (OSError, EngineError) as exc:
            self.close()
            raise EngineError(tr("the engine stopped")) from exc
        finally:
            watch.cancel()
        if "error" in answer:
            raise EngineRefused(answer["error"])
        return answer["ok"]


def _plain(value):
    """What numpy puts in a request, as JSON has it."""
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"{type(value).__name__} in a request")


def _language() -> str:
    from core import i18n
    return i18n.current_language()

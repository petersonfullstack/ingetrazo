# SPDX-License-Identifier: GPL-3.0-or-later
"""The BIM engine: Lapin's (MIT), run beside IngeTrazo and spoken to over a
local WebSocket. This module only starts it and carries calls; what they
mean for the model is :mod:`core.bim_link`.

The client is a plain blocking socket, not Qt's: a call made inside a
command must not run the event loop, or a second click would land in the
middle of the first one's change."""
from __future__ import annotations

import base64
import json
import os
import queue
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

#: Where the engine is, when not in one of the usual places.
ENV = "INGETRAZO_BIM_ENGINE"
START_SECONDS = 40.0
CALL_SECONDS = 90.0
_READY = re.compile(r"LAPIN_HOST_READY (\{.*\})")
_DTYPES = {"f32": np.float32, "i32": np.int32, "u8": np.uint8}


class EngineError(RuntimeError):
    """The engine is not there, did not start, or stopped answering."""


class EngineRefused(RuntimeError):
    """The engine is fine and said no: its reason is the message."""


def find_engine() -> Path | None:
    """The folder with ``host/``, ``modules/`` and ``product.json``."""
    from core.paths import app_root, user_log_dir
    named = os.environ.get(ENV)
    places = ([Path(named)] if named else
              [app_root() / "bim-engine", user_log_dir() / "bim-engine"])
    return next((p for p in places if (p / "product.json").is_file()), None)


def _decode(raw: bytes) -> dict:
    """A binary frame: a JSON head and the arrays its ``$buf`` point at."""
    size = struct.unpack_from("<I", raw, 4)[0]
    base = 8 + size

    def read(v):
        if isinstance(v, dict):
            if "$buf" in v:
                return np.frombuffer(raw, _DTYPES[v["t"]], v["n"],
                                     base + v["$buf"])
            return {k: read(x) for k, x in v.items()}
        return [read(x) for x in v] if isinstance(v, list) else v
    return read(json.loads(raw[8:base]))


class _Socket:
    """The client half of a WebSocket (RFC 6455), as much as a local engine
    needs: whole text messages out, whole messages of any size in."""

    def __init__(self, port: int) -> None:
        self._s = socket.create_connection(("127.0.0.1", port), 10)
        self._s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        key = base64.b64encode(os.urandom(16)).decode()
        self._s.sendall((f"GET /ws HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                         "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                         f"Sec-WebSocket-Key: {key}\r\n"
                         "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        self._in = self._s.makefile("rb", 1 << 20)
        if b" 101 " not in self._in.readline():
            raise EngineError("the engine refused the connection")
        while self._in.readline() not in (b"\r\n", b""):
            pass

    def _write(self, opcode: int, data: bytes) -> None:
        n = len(data)
        size = (struct.pack("!B", 0x80 | n) if n < 126 else
                struct.pack("!BH", 0xFE, n) if n < 1 << 16 else
                struct.pack("!BQ", 0xFF, n))
        mask = os.urandom(4)
        body = np.frombuffer(data, np.uint8) ^ np.resize(
            np.frombuffer(mask, np.uint8), n)
        self._s.sendall(bytes([0x80 | opcode]) + size + mask + body.tobytes())

    def send(self, text: str) -> None:
        self._write(1, text.encode("utf-8"))

    def _exactly(self, n: int) -> bytes:
        data = self._in.read(n)
        if len(data) < n:
            raise EngineError("the engine closed the connection")
        return data

    def receive(self, seconds: float):
        """The next message: ``str`` or ``bytes``."""
        self._s.settimeout(seconds)
        parts, kind = [], None
        while True:
            head, size = self._exactly(2)
            opcode, n = head & 15, size & 127
            if n > 125:
                n = int.from_bytes(self._exactly(2 if n == 126 else 8), "big")
            data = self._exactly(n)
            if opcode == 8:
                raise EngineError("the engine closed the connection")
            if opcode == 9:
                self._write(10, data)
            if opcode > 2:
                continue
            kind = opcode or kind
            parts.append(data)
            if head & 0x80:
                whole = b"".join(parts)
                return whole.decode("utf-8") if kind == 1 else whole

    def close(self) -> None:
        self._s.close()


class Engine:
    """One engine, with one project open: a document's."""

    def __init__(self, folder: Path) -> None:
        from core.paths import user_log_dir
        host = folder / "host"
        exe = host / ("Lapin.Host.exe" if sys.platform == "win32"
                      else "Lapin.Host")
        self._last = 0
        #: What changed since :meth:`take_diffs`, as the engine sent it.
        self.diffs: list[dict] = []
        self._socket = None
        try:
            self._process = subprocess.Popen(
                [str(exe), "--product", str(folder / "product.json"),
                 "--modules-dir", str(folder / "modules"),
                 "--user-dir", str(user_log_dir() / "bim-engine-data"),
                 "--port", "auto", "--parent-pid", str(os.getpid())],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as exc:
            raise EngineError(str(exc)) from exc
        ports: queue.Queue = queue.Queue()
        threading.Thread(target=self._listen, args=(ports,),
                         daemon=True).start()
        try:
            port = ports.get(timeout=START_SECONDS)
            if port is None:
                raise EngineError("the engine did not start")
            self._socket = _Socket(port)
        except (queue.Empty, OSError, EngineError) as exc:
            self.close()
            raise EngineError(str(exc) or "the engine did not start") from exc

    def _listen(self, ports) -> None:
        """Its port, then everything else it prints, thrown away: a full
        pipe would stop it."""
        for line in self._process.stdout:
            found = _READY.search(line.decode("utf-8", "replace"))
            if found:
                ports.put(json.loads(found.group(1))["port"])
        ports.put(None)

    @property
    def alive(self) -> bool:
        return self._socket is not None and self._process.poll() is None

    def call(self, method: str, **params):
        if not self.alive:
            raise EngineError("the engine stopped")
        self._last += 1
        until = time.monotonic() + CALL_SECONDS
        try:
            self._socket.send(json.dumps(
                {"id": self._last, "method": method, "params": params}))
            while True:
                left = until - time.monotonic()
                if left <= 0:
                    raise EngineError("the engine stopped answering")
                raw = self._socket.receive(left)
                message = (json.loads(raw) if isinstance(raw, str)
                           else _decode(raw))
                if message.get("event") == "diff":
                    self.diffs.append(message["data"])
                elif message.get("id") == self._last:
                    break
        except (OSError, EngineError) as exc:
            self.close()
            raise EngineError(str(exc)) from exc
        error = message.get("error")
        if error:
            raise EngineRefused(str(error.get("message", error)
                                    if isinstance(error, dict) else error))
        return message.get("result")

    def take_diffs(self) -> list[dict]:
        out, self.diffs = self.diffs, []
        return out

    def close(self) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None
        if self._process.poll() is None:
            self._process.kill()
        self._process.wait(5)
        self._process.stdout.close()

    def __del__(self) -> None:
        if getattr(self, "_process", None) is not None:
            self.close()

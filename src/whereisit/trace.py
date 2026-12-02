"""Operation trace: one JSON line per question in logs/trace.jsonl (final-evaluation guide, LLMOps lecture).

Each line holds the request id, time, the question, the result of every step (scope check, route,
parsed query, rule answer, question fallback), the answer, the commit, the model, the prompt version,
the latency and whether an error happened.

Which rooms: `trace_rooms` (WIIA_TRACE_ROOMS, comma-separated room names such as room_b1d22d).
Empty = every room. On the shared server it lists only the team's rooms, so other people's questions
are never written. The server log prints each camera's room name at start-up and when a camera is set up.

What is NEVER written (AGENTS.md prohibition 5, SPEC §5.4):
  room keys, camera tokens, PINs, invite codes, the admin key, API keys, photos and audio.
The room is written as a pseudonym (`room`), not as its camera ID.

Steps are collected with a context variable, so the search code only calls `step(...)`;
outside a traced request `step` does nothing (tests, evals, Talk mode).
"""
from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import os
import subprocess
import threading
import uuid
from datetime import datetime
from pathlib import Path

log = logging.getLogger("whereisit.trace")

_steps: contextvars.ContextVar[list | None] = contextvars.ContextVar("trace_steps", default=None)


def step(name: str, **data) -> None:
    """Record one step of the current request (no-op when no request is being traced)."""
    steps = _steps.get()
    if steps is not None:
        steps.append({"step": name, **data})


def mark(key: str, value) -> None:
    """Remember a value for the whole request (e.g. the model actually called)."""
    steps = _steps.get()
    if steps is not None:
        steps.append({"_mark": key, "value": value})


def short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:7]


def current_commit(root: Path) -> str:
    """WIIA_COMMIT (set when the Docker image is started), else `git rev-parse`, else 'unknown'."""
    env = os.environ.get("WIIA_COMMIT", "").strip()
    if env:
        return env
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True,
                             text=True, timeout=5, check=False)
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


class Tracer:
    def __init__(self, path: str | Path, enabled: bool = True, commit: str = "unknown", salt: str = "",
                 rooms: tuple[str, ...] | list[str] = ()):
        self.path = Path(path)
        self.enabled = enabled
        self.commit = commit
        self.salt = salt                       # secret (the admin key), so the pseudonym can't be reversed
        self.rooms = {r.strip() for r in rooms if r.strip()}   # empty = every room is recorded
        self._lock = threading.Lock()

    def room(self, device_id: str) -> str:
        return "room_" + short_hash(f"{self.salt}:{device_id}")[:6]

    def records(self, device_id: str) -> bool:
        """True when this room's questions are written (trace on, and the room is on the list if there is one)."""
        return self.enabled and (not self.rooms or self.room(device_id) in self.rooms)

    def start(self) -> contextvars.Token:
        return _steps.set([])

    def finish(self, token: contextvars.Token, *, device_id: str, question: str, ts: datetime,
               latency_ms: float, output: dict | None, error: str | None, by_voice: bool = False,
               follow_up: bool = False) -> str:
        steps = _steps.get() or []
        _steps.reset(token)
        request_id = "q-" + uuid.uuid4().hex[:10]
        if not self.records(device_id):        # trace off, or a room that is not on WIIA_TRACE_ROOMS
            return request_id
        marks = {s["_mark"]: s["value"] for s in steps if "_mark" in s}
        out = dict(output) if output else None
        if out:
            out.pop("spoken", None)            # same facts as message, said differently
            out.pop("pending", None)           # page state for the next reply
        line = {
            "request_id": request_id,
            "ts": ts.isoformat(timespec="seconds"),
            "room": self.room(device_id),
            "input": question,
            "follow_up": follow_up,
            "by_voice": by_voice,
            "steps": [s for s in steps if "_mark" not in s],
            "output": out,
            "commit": self.commit,
            "model": marks.get("model"),                     # null = answered by the rules, no model call
            "prompt_version": marks.get("prompt_version"),
            "latency_ms": round(latency_ms, 1),
            "error": error,
        }
        try:
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
        except OSError as e:                   # tracing must never break an answer
            log.warning("Could not write trace (%s)", e)
        return request_id

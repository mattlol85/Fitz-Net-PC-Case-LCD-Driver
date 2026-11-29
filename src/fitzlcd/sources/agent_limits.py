"""Subscription limit windows for the other coding agents: Codex and Antigravity.

Same shape as :mod:`fitzlcd.sources.claude_limits`, from two local places:

* **Codex** writes the server's ``rate_limits`` into every session rollout under
  ``~/.codex/sessions``. Reading it is offline, but only as fresh as the last
  Codex turn on this machine.
* **Antigravity** runs a local "hub" language server that answers
  ``RetrieveUserQuotaSummary``. It is asked on ``127.0.0.1`` only, with the CSRF
  token the hub drops in ``~/.gemini/antigravity/daemon``, so it needs
  Antigravity to be running.

Both formats are **undocumented**: every access is defensive. Percentages are the
share *used*. A window whose reset time has passed is omitted, not guessed.

    codex.limits.session.pct  .resets_in  .resets_text     (and .week)
    antigravity.limits.gemini.session.pct ...              (and .week)
    antigravity.limits.other.session.pct ...               (Claude and GPT models)
    <prefix>.limits.ok  .status_text
    codex.active  antigravity.active      (a session file was just written)
"""

from __future__ import annotations

import json
import logging
import math
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from fitzlcd.sources.claude_limits import _humanise, _parse_iso
from fitzlcd.sources.stats import MetricProvider

log = logging.getLogger(__name__)

#: A window up to a day long is the "session" one; anything longer is "week".
_SESSION_MAX_MINUTES = 1440
_CODEX_POLL_SECONDS = 20.0
_CODEX_DAYS = 7
_CODEX_FILES = 8
_TAIL_BYTES = 512 * 1024
_ACTIVE_SECONDS = 30.0
_ACTIVE_POLL_SECONDS = 5.0
_AGY_POLL_SECONDS = 60.0
_AGY_TIMEOUT = 2.0
_AGY_MAX_BYTES = 256 * 1024
_AGY_PATH = "/exa.language_server_pb.LanguageServerService/RetrieveUserQuotaSummary"

#: ``window name -> (percent used, reset time as a POSIX timestamp or None)``
Windows = dict[str, "tuple[float, float | None]"]
Fetch = Callable[[int, str], str]


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) else None


def _publish(prefix: str, windows: Windows, now: float, empty: str) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for name, (pct, resets_at) in windows.items():
        if resets_at is not None and resets_at <= now:
            continue
        key = f"{prefix}.limits.{name}"
        values[f"{key}.pct"] = min(100.0, max(0.0, pct))
        if resets_at is not None:
            values[f"{key}.resets_in"] = resets_at - now
            values[f"{key}.resets_text"] = _humanise(resets_at - now)
    ok = bool(values)
    values[f"{prefix}.limits.ok"] = ok
    values[f"{prefix}.limits.status_text"] = "" if ok else empty
    return values


class _Activity:
    """Was any of these files written just now? Re-checked every few seconds."""

    def __init__(self, files: Callable[[], Iterable[Path]], clock: Callable[[], float]) -> None:
        self._files = files
        self._clock = clock
        self._active = False
        self._next = 0.0

    def __call__(self) -> bool:
        if time.monotonic() >= self._next:
            self._next = time.monotonic() + _ACTIVE_POLL_SECONDS
            since = self._clock() - _ACTIVE_SECONDS
            self._active = False
            try:
                for path in self._files():
                    if path.stat().st_mtime >= since:
                        self._active = True
                        break
            except OSError as exc:
                log.debug("activity check failed: %s", exc)
        return self._active


# --- Codex --------------------------------------------------------------------


def _codex_dir() -> Path:
    override = os.environ.get("CODEX_HOME")
    return Path(override) if override else Path.home() / ".codex"


def _newest_rollouts(sessions: Path) -> list[Path]:
    """The most recently written rollouts from the last few dated folders."""
    days = sorted(sessions.glob("*/*/*"), reverse=True)[:_CODEX_DAYS]
    found: list[tuple[float, Path]] = []
    for day in days:
        for path in day.glob("*.jsonl"):
            try:
                found.append((path.stat().st_mtime, path))
            except OSError:
                continue
    found.sort(reverse=True)
    return [path for _, path in found[:_CODEX_FILES]]


def _tail_lines(path: Path) -> list[str]:
    with path.open("rb") as handle:
        size = handle.seek(0, os.SEEK_END)
        handle.seek(max(0, size - _TAIL_BYTES))
        return handle.read().decode("utf-8", errors="replace").splitlines()


def _codex_record(line: str) -> tuple[float, Windows] | None:
    try:
        record = json.loads(line)
    except (ValueError, RecursionError):
        return None
    payload = record.get("payload") if isinstance(record, dict) else None
    limits = payload.get("rate_limits") if isinstance(payload, dict) else None
    if not isinstance(limits, dict) or limits.get("limit_id") not in (None, "codex"):
        return None
    stamp = _parse_iso(record.get("timestamp"))
    windows: Windows = {}
    for slot in ("primary", "secondary"):
        block = limits.get(slot)
        if not isinstance(block, dict):
            continue
        pct = _number(block.get("used_percent"))
        minutes = _number(block.get("window_minutes"))
        if pct is None or minutes is None:
            continue
        name = "session" if minutes <= _SESSION_MAX_MINUTES else "week"
        windows[name] = (pct, _number(block.get("resets_at")))
    if stamp is None or not windows:
        return None
    return stamp, windows


class CodexLimitsProvider(MetricProvider):
    """The newest ``rate_limits`` blob Codex has written on this machine."""

    name = "codex limits"

    def __init__(self, root: Path | None = None, clock: Callable[[], float] = time.time) -> None:
        self._root = root or _codex_dir()
        self._clock = clock
        self._windows: Windows = {}
        self._next = 0.0
        self._active = _Activity(lambda: _newest_rollouts(self._root / "sessions"), clock)

    def _scan(self) -> None:
        best: tuple[float, Windows] | None = None
        for path in _newest_rollouts(self._root / "sessions"):
            try:
                lines = _tail_lines(path)
            except OSError as exc:
                log.debug("cannot read %s: %s", path, exc)
                continue
            for line in reversed(lines):
                if '"rate_limits"' not in line:
                    continue
                record = _codex_record(line)
                if record is None:
                    continue
                if best is None or record[0] > best[0]:
                    best = record
                break
        if best is not None:
            self._windows = best[1]

    def read(self) -> dict[str, Any]:
        if time.monotonic() >= self._next:
            self._next = time.monotonic() + _CODEX_POLL_SECONDS
            try:
                self._scan()
            except OSError as exc:
                log.warning("codex sessions unreadable: %s", exc)
        values = _publish("codex", self._windows, self._clock(), "NO RECENT CODEX DATA")
        values["codex.active"] = self._active()
        return values


# --- Antigravity --------------------------------------------------------------


def _local_post(port: int, token: str) -> str:
    request = urllib.request.Request(  # noqa: S310 - fixed loopback URL
        f"http://127.0.0.1:{port}{_AGY_PATH}",
        data=b"{}",
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "X-Codeium-Csrf-Token": token,
        },
    )
    # No proxy: the token must never leave this machine.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=_AGY_TIMEOUT) as response:
        return response.read(_AGY_MAX_BYTES).decode("utf-8")


def _hubs(daemon: Path) -> Iterator[tuple[int, str]]:
    for path in daemon.glob("hub_*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as exc:
            log.debug("cannot read %s: %s", path.name, exc)
            continue
        if not isinstance(data, dict):
            continue
        port, token = data.get("httpPort"), data.get("csrfToken")
        if (
            type(port) is int
            and 0 < port < 65536
            and isinstance(token, str)
            and token.isascii()
            and token.isprintable()
        ):
            yield port, token


def _quota_windows(body: str) -> Windows:
    payload = json.loads(body)
    response = payload.get("response") if isinstance(payload, dict) else None
    groups = response.get("groups") if isinstance(response, dict) else None
    windows: Windows = {}
    for group in groups if isinstance(groups, list) else []:
        buckets = group.get("buckets") if isinstance(group, dict) else None
        for bucket in buckets if isinstance(buckets, list) else []:
            if not isinstance(bucket, dict):
                continue
            ident = bucket.get("bucketId")
            remaining = _number(bucket.get("remainingFraction"))
            if not isinstance(ident, str) or remaining is None:
                continue
            family = "gemini" if ident.startswith("gemini-") else "other"
            span = {"5h": "session", "weekly": "week"}.get(str(bucket.get("window")))
            if span:
                used = (1.0 - remaining) * 100.0
                windows[f"{family}.{span}"] = (used, _parse_iso(bucket.get("resetTime")))
    return windows


class AntigravityLimitsProvider(MetricProvider):
    """Quota from whichever local Antigravity hubs answer."""

    name = "antigravity limits"

    def __init__(
        self,
        root: Path | None = None,
        fetch: Fetch = _local_post,
        clock: Callable[[], float] = time.time,
    ) -> None:
        root = root or Path.home() / ".gemini" / "antigravity"
        self._daemon = root / "daemon"
        self._active = _Activity(lambda: (root / "conversations").glob("*"), clock)
        self._fetch = fetch
        self._clock = clock
        self._windows: Windows = {}
        self._next = 0.0

    def _poll(self) -> None:
        merged: Windows = {}
        for port, token in _hubs(self._daemon):
            try:
                windows = _quota_windows(self._fetch(port, token))
            except Exception as exc:  # noqa: BLE001 - stale hub files are normal
                log.debug("antigravity hub on port %s: %s", port, exc)
                continue
            # Hubs cache separately. The later window wins, then the higher use.
            for name, (pct, resets_at) in windows.items():
                old = merged.get(name)
                if old is None or (resets_at or 0, pct) > (old[1] or 0, old[0]):
                    merged[name] = (pct, resets_at)
        if merged:
            self._windows = merged

    def read(self) -> dict[str, Any]:
        if time.monotonic() >= self._next:
            self._next = time.monotonic() + _AGY_POLL_SECONDS
            try:
                self._poll()
            except OSError as exc:
                log.warning("antigravity daemon folder unreadable: %s", exc)
        values = _publish("antigravity", self._windows, self._clock(), "ANTIGRAVITY NOT RUNNING")
        values["antigravity.active"] = self._active()
        return values

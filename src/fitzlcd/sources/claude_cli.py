"""Ask Claude Code to renew its own sign-in.

:mod:`fitzlcd.sources.claude_limits` borrows the access token Claude Code keeps in
``.credentials.json``. That token lasts hours and is only renewed when the Claude
Code CLI runs; the desktop app signs in separately and never touches the file. So
someone who works in the desktop app would see the limits freeze.

``claude -p /usage`` is answered inside the CLI: no model call and no tokens
billed, and it renews an expired token on the way. The rotation of the refresh
token stays entirely with Claude Code - this module never reads or writes it.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

log = logging.getLogger(__name__)

_EXE = "claude.exe" if os.name == "nt" else "claude"
_TIMEOUT_SECONDS = 60.0
_ARGS = (
    "-p",
    "/usage",
    # No hooks, plugins or MCP servers, and no transcript that would count as activity.
    "--safe-mode",
    "--strict-mcp-config",
    "--no-session-persistence",
)


def _version_key(name: str) -> tuple[int, ...]:
    return tuple(int(part) if part.isdigit() else 0 for part in name.split("."))


def _desktop_data_dirs() -> Iterator[Path]:
    """Where the Claude desktop app keeps its data, across its install flavours."""
    local = os.environ.get("LOCALAPPDATA")
    roaming = os.environ.get("APPDATA")
    if local:
        yield from Path(local, "Claude-Data").glob("*")
        yield from Path(local, "Packages").glob("Claude_*/LocalCache/Roaming/Claude")
    if roaming:
        yield Path(roaming, "Claude")


def _bundled_clis() -> list[Path]:
    """CLIs shipped inside the desktop app, newest version first."""
    found: list[tuple[tuple[int, ...], Path]] = []
    for data in _desktop_data_dirs():
        root = data / "claude-code"
        for pattern in (f"*/{_EXE}", f"*/*/{_EXE}"):
            for path in root.glob(pattern):
                found.append((_version_key(path.relative_to(root).parts[0]), path))
    return [path for _, path in sorted(found, reverse=True)]


def find_cli() -> Path | None:
    """The installed CLI, else the one inside the desktop app, else ``None``."""
    try:
        native = Path.home() / ".local" / "bin" / _EXE
        if native.is_file():
            return native
        on_path = shutil.which("claude")
        if on_path:
            return Path(on_path)
        bundled = _bundled_clis()
    except (OSError, RuntimeError) as exc:  # RuntimeError: no home directory
        log.debug("claude cli: lookup failed (%s)", exc)
        return None
    return bundled[0] if bundled else None


def _clean_env() -> dict[str, str]:
    """Our environment minus anything that would point the CLI at another login.

    Started from inside a Claude session we inherit its endpoint and session
    variables; ``CLAUDE_CONFIG_DIR`` stays, as it says where the login lives.
    """
    env = {
        key: value
        for key, value in os.environ.items()
        if key.upper() == "CLAUDE_CONFIG_DIR"
        or not key.upper().startswith(("CLAUDE", "ANTHROPIC_"))
    }
    env["DISABLE_AUTOUPDATER"] = "1"
    return env


def renew_sign_in() -> None:
    """Run the CLI once so it can renew its token. Failures are logged, not raised.

    Success is judged by the caller re-reading the credentials, not by the output.
    """
    cli = find_cli()
    if cli is None:
        log.warning("claude cli: not found, cannot renew the sign-in")
        return
    try:
        result = subprocess.run(  # noqa: S603 - fixed arguments, discovered executable
            [str(cli), *_ARGS],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=_clean_env(),
            cwd=str(cli.parent),
            timeout=_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("claude cli: could not run %s (%s)", cli, exc)
        return
    if result.returncode != 0:
        log.warning("claude cli: %s exited with %s", cli, result.returncode)

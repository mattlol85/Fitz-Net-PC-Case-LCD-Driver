from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from fitzlcd.sources import claude_cli


@pytest.fixture(autouse=True)
def _no_real_machine(tmp_path: Path, monkeypatch):
    """Nothing installed on the dev machine may be found or launched."""
    monkeypatch.setattr(claude_cli.Path, "home", lambda: tmp_path / "home")
    monkeypatch.setattr(claude_cli.shutil, "which", lambda _: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))


def install(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    return path


def test_nothing_installed_finds_nothing():
    assert claude_cli.find_cli() is None


def test_installed_cli_wins_over_the_desktop_copy(tmp_path: Path):
    native = install(tmp_path / "home" / ".local" / "bin" / claude_cli._EXE)
    install(tmp_path / "roaming" / "Claude" / "claude-code" / "9.0.0" / claude_cli._EXE)
    assert claude_cli.find_cli() == native


def test_newest_desktop_copy_is_used_without_an_installed_cli(tmp_path: Path):
    data = tmp_path / "local" / "Claude-Data" / "claude_abc" / "claude-code"
    install(data / "2.1.9" / "hash" / claude_cli._EXE)
    newest = install(data / "2.1.10" / "hash" / claude_cli._EXE)
    assert claude_cli.find_cli() == newest


def test_env_drops_the_host_sessions_variables(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://elsewhere")
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "claude-desktop")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "somewhere")
    env = claude_cli._clean_env()
    assert "ANTHROPIC_BASE_URL" not in env
    assert "CLAUDE_CODE_ENTRYPOINT" not in env
    assert env["CLAUDE_CONFIG_DIR"] == "somewhere"


@pytest.mark.parametrize("failure", [OSError("missing"), subprocess.TimeoutExpired("claude", 60)])
def test_a_cli_that_will_not_run_is_not_fatal(tmp_path: Path, monkeypatch, failure):
    install(tmp_path / "home" / ".local" / "bin" / claude_cli._EXE)

    def run(*args, **kwargs):
        raise failure

    monkeypatch.setattr(claude_cli.subprocess, "run", run)
    claude_cli.renew_sign_in()

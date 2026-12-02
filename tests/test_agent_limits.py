"""Codex and Antigravity limit providers, with no real network or home folder."""

import json

import pytest

from fitzlcd.render.scene import Scene
from fitzlcd.scenes_builtin import DEFAULT_SCENES
from fitzlcd.sources.agent_limits import AntigravityLimitsProvider, CodexLimitsProvider
from fitzlcd.sources.catalog import KNOWN

NOW = 1_800_000_000.0


def _rollout(root, *lines):
    day = root / "sessions" / "2026" / "11" / "29"
    day.mkdir(parents=True, exist_ok=True)
    (day / "rollout-a.jsonl").write_text("\n".join(lines), encoding="utf-8")


def _record(session=46.0, week=7.0, limit_id="codex", resets=NOW + 3600):
    limits = {
        "limit_id": limit_id,
        "primary": {"used_percent": session, "window_minutes": 300, "resets_at": resets},
        "secondary": {"used_percent": week, "window_minutes": 10080, "resets_at": NOW + 90000},
    }
    return json.dumps({"timestamp": "2026-11-29T20:00:00Z", "payload": {"rate_limits": limits}})


def _codex(root):
    return CodexLimitsProvider(root=root, clock=lambda: NOW).read()


class TestCodex:
    def test_reads_both_windows(self, tmp_path):
        _rollout(tmp_path, _record())
        values = _codex(tmp_path)
        assert values["codex.limits.session.pct"] == 46.0
        assert values["codex.limits.week.pct"] == 7.0
        assert values["codex.limits.session.resets_text"] == "1h 00m"
        assert values["codex.limits.ok"] is True

    def test_expired_window_is_omitted(self, tmp_path):
        _rollout(tmp_path, _record(resets=NOW - 1))
        values = _codex(tmp_path)
        assert "codex.limits.session.pct" not in values
        assert "codex.limits.week.pct" in values

    def test_bad_lines_and_other_limits_are_skipped(self, tmp_path):
        _rollout(
            tmp_path,
            _record(session=12.0),
            _record(session=99.0, limit_id="other"),
            '{"rate_limits": ',
            '["rate_limits"]',
            '{"payload": {"rate_limits": {"primary": {"used_percent": "x"}}}}',
        )
        assert _codex(tmp_path)["codex.limits.session.pct"] == 12.0

    def test_no_sessions_publishes_no_numbers(self, tmp_path):
        values = _codex(tmp_path)
        assert values == {
            "codex.limits.ok": False,
            "codex.limits.status_text": "NO RECENT CODEX DATA",
            "codex.active": False,
        }

    def test_active_only_while_a_rollout_is_fresh(self, tmp_path):
        _rollout(tmp_path, _record())
        written = next(tmp_path.rglob("*.jsonl")).stat().st_mtime
        for later, expected in ((5, True), (300, False)):
            provider = CodexLimitsProvider(root=tmp_path, clock=lambda now=written + later: now)
            assert provider.read()["codex.active"] is expected


def _hub(root, name, content):
    daemon = root / "daemon"
    daemon.mkdir(exist_ok=True)
    (daemon / f"hub_{name}.json").write_text(content, encoding="utf-8")


def _body(remaining, ident="gemini-5h", window="5h"):
    bucket = {
        "bucketId": ident,
        "window": window,
        "remainingFraction": remaining,
        "resetTime": "2030-01-01T00:00:00Z",
    }
    return json.dumps({"response": {"groups": [{"buckets": [bucket, None]}, 3]}})


def _agy(root, fetch):
    return AntigravityLimitsProvider(root=root, fetch=fetch, clock=lambda: NOW).read()


class TestAntigravity:
    def test_highest_use_across_hubs_wins(self, tmp_path):
        for port in (1, 2, 3):
            _hub(tmp_path, port, json.dumps({"httpPort": port, "csrfToken": "t"}))

        def fetch(port, token):
            if port == 3:
                raise OSError("refused")
            return _body({1: 0.9, 2: 0.75}[port])

        values = _agy(tmp_path, fetch)
        assert values["antigravity.limits.gemini.session.pct"] == pytest.approx(25.0)
        assert values["antigravity.limits.ok"] is True

    def test_third_party_bucket_is_other(self, tmp_path):
        _hub(tmp_path, 1, json.dumps({"httpPort": 1, "csrfToken": "t"}))
        values = _agy(tmp_path, lambda *_: _body(0.5, "3p-weekly", "weekly"))
        assert values["antigravity.limits.other.week.pct"] == pytest.approx(50.0)

    @pytest.mark.parametrize(
        "content",
        ["[]", "nope", '{"httpPort": "1", "csrfToken": "t"}', '{"httpPort": 1}'],
    )
    def test_bad_hub_file_is_never_called(self, tmp_path, content):
        _hub(tmp_path, 1, content)

        def fetch(*_):
            raise AssertionError("should not be called")

        assert _agy(tmp_path, fetch)["antigravity.limits.ok"] is False

    @pytest.mark.parametrize("body", ["null", "{", '{"response": {"groups": 1}}'])
    def test_bad_response_publishes_no_numbers(self, tmp_path, body):
        _hub(tmp_path, 1, json.dumps({"httpPort": 1, "csrfToken": "t"}))
        values = _agy(tmp_path, lambda *_: body)
        assert not any(key.endswith(".pct") for key in values)


class TestAgentUsageScene:
    def test_parses_and_every_ring_reads_a_known_metric(self):
        raw = DEFAULT_SCENES["agent-usage"]
        Scene.from_dict(raw)
        donuts = [layer for layer in raw["layers"] if layer["type"] == "donut"]
        wheels = [d for d in donuts if d["name"] == "claude/gpt wheel"]
        rings = [d for d in donuts if d["name"] != "claude/gpt wheel"]
        assert len(rings) == 12  # three agents, two windows, two orientations
        assert len(wheels) == 2  # the Claude/GPT quota wheel, one per orientation
        assert {d["metric"] for d in donuts} <= set(KNOWN)
        assert {w["metric"] for w in wheels} == {"antigravity.limits.other.session.pct"}

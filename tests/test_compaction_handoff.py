"""Tests for starter/home/.claude/hooks/compaction-handoff.py, run as Claude Code runs it.

Run with:  uv run --with pytest pytest tests/
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent / "starter/home/.claude"
SCRIPT = HOME / "hooks/compaction-handoff.py"


class Session:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp

    def run(self, data: dict, *args: str) -> str:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *args], input=json.dumps({"session_id": "s1", **data}),
            capture_output=True, text=True, check=True, env={**os.environ, "TMPDIR": str(self.tmp)},
        )
        return result.stdout.strip()

    def usage(self, used: int | None, pct: float | None) -> str:
        return self.run({"context_window": {"total_input_tokens": used, "used_percentage": pct}},
                        "save-usage")

    def hook(self, event: str, **data: object) -> dict:
        out = self.run({"hook_event_name": event, "transcript_path": "/t.jsonl", **data})
        return json.loads(out) if out else {}

    def wrote(self, name: str) -> Path:
        path = self.tmp / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("x")
        assert self.hook("PostToolUse", tool_input={"file_path": str(path)}) == {}
        return path

    def compact(self) -> str:
        return self.hook("SessionStart", source="compact")["hookSpecificOutput"]["additionalContext"]


@pytest.fixture
def session(tmp_path: Path) -> Session:
    return Session(tmp_path)


def test_no_request_without_usage(session: Session) -> None:
    assert session.hook("Stop") == {}
    assert session.usage(None, None) == "0% context"
    assert session.hook("Stop") == {}


def test_requests_once_within_headroom(session: Session) -> None:
    session.usage(308_000, 77)  # 92K left: 59K before compaction
    assert session.hook("Stop") == {}
    session.usage(340_000, 85)  # 60K left: 27K before compaction
    context = session.hook("PostToolUse")["hookSpecificOutput"]["additionalContext"]
    assert "about 27K tokens" in context
    assert session.hook("PostToolUse") == {}
    assert session.hook("Stop") == {}


def test_parallel_tool_calls_get_one_request(session: Session) -> None:
    session.usage(340_000, 85)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: session.hook("PostToolUse"), range(8)))
    assert sum(bool(r) for r in results) == 1


def test_subagents_are_ignored(session: Session) -> None:
    session.usage(340_000, 85)
    assert session.hook("PostToolUse", agent_id="a") == {}


def test_reread_names_existing_handoffs_latest_first(session: Session) -> None:
    first = session.wrote("a-handoff.md")
    gone = session.wrote("gone-handoff.md")
    last = session.wrote("b-handoff.md")
    yaml = session.wrote("handoffs/topic.yaml")
    others = [session.wrote("notes.md"), session.wrote("handoffs/_template.md")]
    gone.unlink()
    context = session.compact()
    assert f"- {yaml}\n- {last}\n- {first}\n" in context
    assert not any(str(path) in context for path in [gone, *others])


def test_compaction_without_a_handoff_still_checks_context(session: Session) -> None:
    context = session.compact()
    assert "Check the compaction summary" in context
    assert "/t.jsonl" in context
    assert "wrote these handoffs" not in context


def test_next_cycle_requests_again_only_after_fresh_usage(session: Session) -> None:
    session.usage(340_000, 85)
    assert session.hook("Stop")
    session.compact()
    assert session.hook("Stop") == {}
    session.usage(360_000, 90)
    out = session.hook("Stop")
    assert out["decision"] == "block"
    assert "handoff" in out["reason"]


def test_settings_wire_every_event() -> None:
    settings = json.loads((HOME / "settings.compaction-handoff.json").read_text())
    assert set(settings["hooks"]) == {"PostToolUse", "Stop", "SessionStart"}
    assert settings["hooks"]["SessionStart"][0]["matcher"] == "compact"
    assert settings["statusLine"]["command"].endswith("compaction-handoff.py save-usage")


def test_messages_carry_the_prefix_the_rule_names(session: Session) -> None:
    prefix = "[compaction-handoff hook"
    assert prefix in (HOME / "rules/compaction-handoff.md").read_text()
    assert session.compact().startswith(prefix)

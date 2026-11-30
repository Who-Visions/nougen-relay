"""MCP tools must pass agent free text through to the CLI intact.

A value such as "--force" or "-x", sent as its own argv token, is read by
argparse as an option and the CLI exits 2 before doing anything. Each tool's
argv is captured here and fed to the real parser.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

pytest.importorskip("mcp")

from nougen_relay import mcp_server  # noqa: E402
from nougen_relay.core import build_parser  # noqa: E402

DASHY = ["--force", "-x", "-g", "--", "-1", "- bullet point", "plain"]


@pytest.fixture
def argv(monkeypatch, tmp_path):
    seen: list[list[str]] = []

    def fake_run(cmd, **kw):
        seen.append(cmd[3:])  # drop python -m nougen_relay.cli
        return subprocess.CompletedProcess(cmd, 0, "ok", "")

    monkeypatch.setattr(mcp_server.subprocess, "run", fake_run)
    monkeypatch.chdir(tmp_path)
    return seen


def _parse(args):
    try:
        return build_parser().parse_args(args)
    except SystemExit as exc:  # argparse error -> fail with the argv shown
        pytest.fail(f"CLI rejected {args!r} (exit {exc.code})")


@pytest.mark.parametrize("value", DASHY)
def test_claim_take_and_release(argv, value):
    mcp_server.relay_claim_take(scope=value, goal=value)
    mcp_server.relay_claim_release(scope=value)
    take, release = (_parse(a) for a in argv)
    assert (take.action, take.scope, take.goal) == ("take", value, value)
    assert (release.action, release.scope) == ("release", value)


@pytest.mark.parametrize("value", DASHY)
def test_create_with_parent(argv, value):
    mcp_server.relay_create(goal=value, message=value, parent_leg_id=value)
    ns = _parse(argv[0])
    assert (ns.goal, ns.message, ns.parent) == (value, value, value)


@pytest.mark.parametrize("value", DASHY)
def test_summarize(argv, value):
    mcp_server.relay_summarize(parent_leg_id=value, summary=value, goal=value)
    ns = _parse(argv[0])
    assert (ns.id, ns.message, ns.goal) == (value, value, value)


@pytest.mark.parametrize("value", DASHY)
def test_ack(argv, value):
    mcp_server.relay_ack(leg_id=value, message=value)
    ns = _parse(argv[0])
    assert (ns.action, ns.id, ns.message) == ("ack", value, value)


def test_multiline_message_survives(argv):
    body = "-done\n- next: tests"
    mcp_server.relay_create(goal="g", message=body)
    assert _parse(argv[0]).message == body

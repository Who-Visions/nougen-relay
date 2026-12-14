"""A rules file that exists but does not parse must not be overwritten.

load_rules() treats an unreadable file as "no rules" so react degrades to a
no-op. The mutators used to read through it too, so `relay rules add` on a
file with one stray comma saved back only the new rule and wiped every
hand-written one. They now refuse and leave the file byte-for-byte alone.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = str(Path(__file__).resolve().parents[1] / "src")
sys.path.insert(0, SRC)

from nougen_relay import rules  # noqa: E402

BROKEN = b'{"version": 1, "rules": [{"id": "keep-me", "run": "echo hi",},]}\n'


def _broken(root: Path) -> Path:
    path = rules.rules_path(root)
    path.write_bytes(BROKEN)
    return path


@pytest.mark.parametrize(
    "mutate",
    [
        lambda root: rules.add_rule(root, "new", "echo new"),
        lambda root: rules.remove_rule(root, "keep-me"),
        lambda root: rules.set_enabled(root, "keep-me", False),
    ],
    ids=["add", "rm", "disable"],
)
def test_mutators_refuse_an_unparseable_rules_file(tmp_path, mutate):
    path = _broken(tmp_path)
    with pytest.raises(ValueError, match="fix or move it"):
        mutate(tmp_path)
    assert path.read_bytes() == BROKEN


def test_wrong_shape_is_refused_too(tmp_path):
    path = rules.rules_path(tmp_path)
    path.write_text('{"rules": "echo not-a-list"}', encoding="utf-8")
    with pytest.raises(ValueError, match="no rules list"):
        rules.add_rule(tmp_path, "new", "echo new")
    assert path.read_text(encoding="utf-8") == '{"rules": "echo not-a-list"}'


def test_missing_and_empty_files_still_start_fresh(tmp_path):
    rules.add_rule(tmp_path, "first", "echo 1")
    assert [r["id"] for r in rules.load_rules(tmp_path)] == ["first"]

    rules.rules_path(tmp_path).write_text("{}", encoding="utf-8")
    rules.add_rule(tmp_path, "second", "echo 2")
    assert [r["id"] for r in rules.load_rules(tmp_path)] == ["second"]


def test_cli_rm_reports_the_broken_file_and_fails(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    path = _broken(tmp_path)
    env = {**os.environ, "PYTHONPATH": SRC, "PYTHONIOENCODING": "utf-8",
           "NOUGEN_MACHINE": "box-a"}
    out = subprocess.run(
        [sys.executable, "-m", "nougen_relay.cli", "rules", "rm", "--id", "keep-me"],
        cwd=tmp_path, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    assert out.returncode != 0
    assert "fix or move it" in out.stdout
    assert path.read_bytes() == BROKEN

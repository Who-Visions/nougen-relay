"""A hand-edited rules file with a UTF-8 BOM must still be read.

Notepad and PowerShell 5.1 (`Set-Content -Encoding utf8`) write a BOM, and
json.loads rejects one. Read as plain utf-8, such a rules file looked empty:
`react` silently ran nothing, and `rules add` saved only the new rule over the
operator's existing ones.
"""

import codecs
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nougen_relay import rules  # noqa: E402


def _write_bom(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(codecs.BOM_UTF8 + json.dumps(data).encode("utf-8"))


def _hand_rule(rule_id: str) -> dict:
    return {"id": rule_id, "enabled": True, "on": ["arrival"],
            "match": {}, "run": "echo hi"}


def test_bom_rules_file_is_loaded(tmp_path, monkeypatch):
    path = tmp_path / "rules.json"
    _write_bom(path, {"version": 1, "rules": [_hand_rule("build-mac")]})
    monkeypatch.setattr(rules, "rules_path", lambda root: path)

    assert [r["id"] for r in rules.load_rules(tmp_path)] == ["build-mac"]


def test_add_rule_keeps_existing_rules_from_a_bom_file(tmp_path, monkeypatch):
    path = tmp_path / "rules.json"
    _write_bom(path, {"version": 1,
                      "rules": [_hand_rule("build-mac"), _hand_rule("notify")]})
    monkeypatch.setattr(rules, "rules_path", lambda root: path)

    rules.add_rule(tmp_path, "new-one", "echo new")

    ids = [r["id"] for r in rules.load_rules(tmp_path)]
    assert ids == ["build-mac", "notify", "new-one"]


def test_plain_utf8_rules_file_still_loads(tmp_path, monkeypatch):
    path = tmp_path / "rules.json"
    path.write_text(json.dumps({"rules": [_hand_rule("plain")]}), encoding="utf-8")
    monkeypatch.setattr(rules, "rules_path", lambda root: path)

    assert [r["id"] for r in rules.load_rules(tmp_path)] == ["plain"]

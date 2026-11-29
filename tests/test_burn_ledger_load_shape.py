"""load_ledger_from_file must skip bad rows one at a time, not drop the ledger."""
from __future__ import annotations

import json

import pytest

from nougen_relay import quota_governor as qg


def _row(**over):
    row = {
        "leg_id": "leg-1",
        "claim_id": "c-1",
        "provider": "gemini",
        "tokens_in": 1000,
        "tokens_out": 500,
        "cache_reads": 0,
        "cost_usd": 0.25,
        "artifacts_verified": 1,
        "duration_seconds": 3600.0,
        "timestamp": "2026-11-29T00:00:00+00:00",
    }
    row.update(over)
    return row


def _write(tmp_path, payload):
    path = tmp_path / "burn_ledger.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_good_rows_load(tmp_path):
    path = _write(tmp_path, {"records": [_row(), _row(leg_id="leg-2")]})
    ledger = qg.load_ledger_from_file(path)
    assert [r.leg_id for r in ledger.records] == ["leg-1", "leg-2"]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        7,
        "row",
        ["leg-x"],
        {"leg_id": "only"},
        _row(tokens_in="1000"),
        _row(cost_usd=None),
        _row(tokens_out=True),
        _row(timestamp=12345),
    ],
    ids=lambda b: type(b).__name__ if not isinstance(b, dict) else "dict",
)
def test_one_bad_row_keeps_the_rest(tmp_path, bad):
    path = _write(tmp_path, {"records": [_row(), bad, _row(leg_id="leg-2")]})
    ledger = qg.load_ledger_from_file(path)
    assert [r.leg_id for r in ledger.records] == ["leg-1", "leg-2"]
    # velocity must not crash on what was loaded
    assert ledger.velocity()["tokens_per_hour"] > 0


def test_unknown_newer_field_is_ignored(tmp_path):
    path = _write(tmp_path, {"records": [_row(model="flash-3"), _row(leg_id="leg-2")]})
    ledger = qg.load_ledger_from_file(path)
    assert [r.leg_id for r in ledger.records] == ["leg-1", "leg-2"]


@pytest.mark.parametrize("payload", [[], "x", 3, {"records": {"a": 1}}, {"records": None}])
def test_wrong_shape_file_gives_empty_ledger(tmp_path, payload):
    path = _write(tmp_path, payload)
    assert qg.load_ledger_from_file(path).records == []


def test_round_trip_with_save(tmp_path):
    ledger = qg.BurnLedger()
    ledger.record(qg.BurnRecord(**_row()))
    path = tmp_path / "burn_ledger.json"
    qg.save_ledger_to_file(ledger, path)
    assert qg.load_ledger_from_file(path).records == ledger.records

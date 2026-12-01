"""BurnLedger's 24 h window reads offset-less and "Z" stamps as UTC."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nougen_relay import quota_governor as qg  # noqa: E402


def _rec(stamp: str) -> qg.BurnRecord:
    return qg.BurnRecord(
        leg_id="leg", claim_id="c", provider="claude", tokens_in=1, tokens_out=1,
        cache_reads=0, cost_usd=0.0, artifacts_verified=0, duration_seconds=1.0,
        timestamp=stamp,
    )


def _utc(hours_ago: float) -> datetime:
    return datetime.now(timezone.utc) - timedelta(hours=hours_ago)


@pytest.mark.parametrize("fmt", ["aware", "naive", "z"], ids=str)
def test_stamp_epoch_matches_aware_utc(fmt):
    moment = _utc(3).replace(microsecond=0)
    stamp = {
        "aware": moment.isoformat(),
        "naive": moment.replace(tzinfo=None).isoformat(),
        "z": moment.replace(tzinfo=None).isoformat() + "Z",
    }[fmt]
    assert qg._stamp_epoch(stamp) == moment.timestamp()


@pytest.mark.parametrize("fmt", ["naive", "z"], ids=str)
def test_old_utc_record_leaves_window(fmt):
    # 30 h old: outside the 24 h window whatever the host's zone or Python version.
    stamp = _utc(30).replace(tzinfo=None).isoformat() + ("Z" if fmt == "z" else "")
    ledger = qg.BurnLedger(records=[_rec(stamp)])
    assert ledger._windowed() == []


@pytest.mark.parametrize("fmt", ["naive", "z"], ids=str)
def test_recent_utc_record_stays_in_window(fmt):
    stamp = _utc(1).replace(tzinfo=None).isoformat() + ("Z" if fmt == "z" else "")
    ledger = qg.BurnLedger(records=[_rec(stamp)])
    assert len(ledger._windowed()) == 1


def test_naive_stamp_not_shifted_by_local_zone(monkeypatch):
    # Pin the host zone off UTC without touching the OS: a naive stamp 22 h old
    # read as local UTC-5 time would look 27 h old and drop out of the window.
    real = datetime

    class EasternNaive(real):
        def timestamp(self):  # naive -> treat as UTC-5, like a host in New York
            if self.tzinfo is None:
                return self.replace(tzinfo=timezone(timedelta(hours=-5))).timestamp()
            return real.timestamp(self)

    stamp = _utc(22).replace(tzinfo=None, microsecond=0).isoformat()
    monkeypatch.setattr(qg, "datetime", EasternNaive)
    try:
        windowed = qg.BurnLedger(records=[_rec(stamp)])._windowed()
    finally:
        monkeypatch.undo()
    assert len(windowed) == 1


def test_garbage_stamp_kept_as_before():
    ledger = qg.BurnLedger(records=[_rec("not-a-time")])
    assert len(ledger._windowed()) == 1

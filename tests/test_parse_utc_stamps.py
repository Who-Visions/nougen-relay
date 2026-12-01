"""Stored stamps from every writer must age the same way in Python and gorelay.

gorelay writes RFC3339Nano (`...Z`, 1-9 fractional digits) and reads an
offset-less stamp as UTC (Go time.Parse: "In the absence of a time zone
indicator, Parse returns a time in UTC"). Python's fromisoformat returns a
naive datetime there, and `_now() - naive` raises, so the age helpers returned
None and claim/lease checks treated the record as active forever.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from nougen_relay import claim_engine, core

NOW = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
OLD = NOW - timedelta(hours=5)


@pytest.mark.parametrize(
    "stamp",
    [
        "2026-12-01T07:00:00+00:00",
        "2026-12-01T07:00:00Z",
        "2026-12-01T07:00:00.5Z",
        "2026-12-01T07:00:00.123456789Z",
        "2026-12-01T07:00:00",
        "2026-12-01T02:00:00-05:00",
    ],
    ids=["py-offset", "go-z", "go-short-fraction", "go-nano", "naive", "eastern-offset"],
)
def test_parse_utc_reads_every_writer_as_utc(stamp):
    got = core._parse_utc(stamp)
    assert got is not None
    assert got.tzinfo is not None
    assert got.replace(microsecond=0) == OLD


@pytest.mark.parametrize("bad", ["", "   ", "not a date", None, 5, ["x"]])
def test_parse_utc_rejects_garbage(bad):
    assert core._parse_utc(bad) is None


def _freeze(monkeypatch):
    monkeypatch.setattr(core, "_now", lambda: NOW)


def test_stale_naive_lease_expires(monkeypatch):
    _freeze(monkeypatch)
    lease = {"status": "active", "heartbeat_utc": "2026-12-01T07:00:00", "ttl_minutes": 30}
    assert core._lease_age_minutes(lease) == pytest.approx(300.0)
    assert core.lease_is_active(lease) is False


def test_stale_naive_claim_expires(monkeypatch):
    _freeze(monkeypatch)
    claim = {"status": "active", "created_utc": "2026-12-01T07:00:00", "ttl_hours": 1}
    assert core._claim_age_hours(claim) == pytest.approx(5.0)
    assert core.claim_is_active(claim) is False


def test_naive_next_retry_still_backs_off(monkeypatch):
    _freeze(monkeypatch)
    lease = {"status": "retry_pending", "retry_count": 1, "max_retries": 3,"next_retry_utc": "2026-12-01T13:00:00"}
    assert core.is_leg_retryable(lease, NOW) is False


def test_lifecycle_metrics_mixed_naive_and_aware_stamps():
    lifecycle = {
        "leg_seen_at": "2026-12-01T07:00:00",
        "claim_at": "2026-12-01T07:00:30Z",
        "first_action_at": "2026-12-01T07:01:00+00:00",
    }
    out = claim_engine.calculate_token_efficiency_metrics(lifecycle)
    assert out["TTA_seconds"] == pytest.approx(60.0)
    assert out["CTA_seconds"] == pytest.approx(30.0)

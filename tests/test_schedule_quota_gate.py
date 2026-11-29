"""schedule_best_leg must gate every candidate on its own (fail closed per leg).

Before: one leg that made QuotaGovernor.gate_claim raise (e.g. a non-string
``provider`` under LOCAL_ONLY) was swallowed by a broad except around the whole
loop, so *every* candidate - including cloud legs the HARD gate should block -
came back ungated.
"""
from datetime import datetime, timezone
from pathlib import Path

import pytest

from nougen_relay import claim_engine, quota_governor as qg


def _score(score):
    return {"score": score, "compatible": True}


@pytest.fixture
def patched(monkeypatch, tmp_path):
    def install(candidates, decision=qg.RoutingDecision.LOCAL_ONLY):
        monkeypatch.setattr(claim_engine.core, "_open_legs", lambda root: [])
        monkeypatch.setattr(claim_engine.core, "_read_claims_from", lambda root, x: [])
        monkeypatch.setattr(
            claim_engine.core, "foreign_claims", lambda root, active_only=True: {}
        )
        monkeypatch.setattr(
            claim_engine, "actionable_unclaimed_compatible", lambda legs, claims, caps: candidates
        )
        monkeypatch.setattr(qg.QuotaGovernor, "evaluate", lambda self, snap: decision)
        return Path(tmp_path)

    return install


def _snap():
    return qg.QuotaSnapshot(
        provider="google", timestamp=datetime.now(timezone.utc).isoformat()
    )


def test_bad_leg_does_not_ungate_cloud_legs(patched):
    cloud = ({"id": "cloud", "provider": "google"}, _score(9.0))
    bad = ({"id": "bad", "provider": 123}, _score(5.0))
    local = ({"id": "local", "provider": "ollama"}, _score(1.0))
    root = patched([cloud, bad, local])

    best = claim_engine.schedule_best_leg(root, capabilities={}, quota_snapshot=_snap())

    assert best is not None
    assert best[0]["id"] == "local"


def test_bad_leg_is_excluded_and_annotated(patched):
    bad_score = _score(5.0)
    root = patched([({"id": "bad", "provider": ["x"]}, bad_score)])

    best = claim_engine.schedule_best_leg(root, capabilities={}, quota_snapshot=_snap())

    assert best is None
    assert bad_score["quota_decision"] == "gate_error"
    assert "AttributeError" in bad_score["quota_reason"]


def test_hard_gate_blocks_cloud_when_all_legs_valid(patched):
    root = patched(
        [
            ({"id": "cloud", "requires_cloud": True}, _score(9.0)),
            ({"id": "local", "provider": "ollama"}, _score(1.0)),
        ]
    )
    best = claim_engine.schedule_best_leg(root, capabilities={}, quota_snapshot=_snap())
    assert best[0]["id"] == "local"


def test_governor_unavailable_still_degrades_open(patched, monkeypatch):
    root = patched([({"id": "cloud", "provider": "google"}, _score(9.0))])

    def boom():
        raise RuntimeError("no thresholds")

    monkeypatch.setattr(qg, "load_thresholds_from_env", boom)
    best = claim_engine.schedule_best_leg(root, capabilities={}, quota_snapshot=_snap())
    assert best[0]["id"] == "cloud"


def test_no_snapshot_skips_gate(patched):
    root = patched([({"id": "cloud", "provider": 123}, _score(9.0))])
    best = claim_engine.schedule_best_leg(root, capabilities={}, quota_snapshot=None)
    assert best[0]["id"] == "cloud"

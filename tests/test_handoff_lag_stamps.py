"""Handoff lag must read offset-less stamps as UTC.

relay_daemon.calculate_lag subtracted a naive datetime from an aware "now",
which raised TypeError; the broad except then reported 0.0 lag, so a stale
handoff with a plain timestamp never reached the lag threshold.
"""

import datetime
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

_DAEMON_PATH = Path(__file__).resolve().parent.parent / "tools" / "relay_daemon.py"
_spec = importlib.util.spec_from_file_location("relay_daemon", _DAEMON_PATH)
relay_daemon = importlib.util.module_from_spec(_spec)
sys.modules.setdefault("relay_daemon", relay_daemon)
_spec.loader.exec_module(relay_daemon)

calculate_lag = relay_daemon.RelayDaemon.calculate_lag
THRESHOLD = 300


def _stamp(seconds_ago, *, aware, z=False):
    when = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=seconds_ago)
    if not aware:
        return when.replace(tzinfo=None).isoformat()
    if z:
        return when.replace(tzinfo=None).isoformat() + "Z"
    return when.isoformat()


def _lag(stamp):
    daemon = SimpleNamespace(lag_threshold_sec=THRESHOLD)
    return calculate_lag(daemon, {"created_utc": stamp})


def test_naive_stamp_is_read_as_utc():
    lag, lagging = _lag(_stamp(900, aware=False))
    assert 880 <= lag <= 1000
    assert lagging is True


def test_naive_fresh_stamp_is_not_lagging():
    lag, lagging = _lag(_stamp(5, aware=False))
    assert 0 <= lag < THRESHOLD
    assert lagging is False


def test_aware_and_z_stamps_still_work():
    for stamp in (_stamp(900, aware=True), _stamp(900, aware=True, z=True)):
        lag, lagging = _lag(stamp)
        assert 880 <= lag <= 1000
        assert lagging is True


def test_garbage_stamp_still_reports_zero():
    assert _lag("not-a-date") == (0.0, False)
    assert _lag("") == (0.0, False)

"""_touch_record must replace a leg in one step, never truncate it in place.

ack / checkpoint / complete / summarize all read-modify-write the leg through
_touch_record. An in-place write truncates the file first, so a full disk or a
Ctrl-C mid-write left half a JSON document behind, and every reader then skips
that leg as corrupt: the baton silently disappears from the relay.
"""

import builtins
import io
import json

import pytest

from nougen_relay import core

LEG = "20261213T000000Z__boxa__lane1"


class _HalfWriter:
    """A file that writes half of what it is given, then reports a full disk."""

    def __init__(self, handle):
        self._handle = handle

    def write(self, text):
        self._handle.write(text[: len(text) // 2])
        self._handle.close()
        raise OSError(28, "No space left on device")

    def close(self):
        self._handle.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._handle.close()
        return False


@pytest.fixture()
def leg(tmp_path, monkeypatch):
    monkeypatch.delenv("NOUGEN_GIT_HANDOFF_DIR", raising=False)
    directory = core.handoff_dir(tmp_path)
    directory.mkdir(parents=True)
    path = directory / f"{LEG}.json"
    path.write_text(json.dumps({"goal": "keep me", "status": "open"}, indent=2) + "\n",
                    encoding="utf-8")
    return tmp_path, path


def _fail_writes_under(directory, monkeypatch):
    real_open = io.open

    def fake_open(file, mode="r", *args, **kwargs):
        handle = real_open(file, mode, *args, **kwargs)
        if "w" in mode and str(directory) in str(file):
            return _HalfWriter(handle)
        return handle

    monkeypatch.setattr(io, "open", fake_open)
    monkeypatch.setattr(builtins, "open", fake_open)


def test_a_failed_write_keeps_the_original_leg(leg, monkeypatch):
    root, path = leg
    before = path.read_bytes()
    _fail_writes_under(path.parent, monkeypatch)

    def ack(rec):
        rec["status"] = "acked"

    with pytest.raises(OSError):
        core._touch_record(root, LEG, ack)

    monkeypatch.undo()
    assert path.read_bytes() == before
    assert json.loads(path.read_text(encoding="utf-8"))["goal"] == "keep me"
    assert sorted(p.name for p in path.parent.iterdir()) == [path.name]


def test_a_normal_touch_writes_the_change_and_leaves_no_temp(leg):
    root, path = leg

    def ack(rec):
        rec["status"] = "acked"

    rec = core._touch_record(root, LEG, ack)
    assert rec["status"] == "acked"
    assert json.loads(path.read_text(encoding="utf-8"))["status"] == "acked"
    assert sorted(p.name for p in path.parent.iterdir()) == [path.name]

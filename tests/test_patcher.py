from __future__ import annotations

import errno
from pathlib import Path

import pytest

from agproxy import patcher

BODY = b"alpha ineligible beta ineligibleTiers gamma HTTP_PROXYhttps_proxy delta"


def make_binary(tmp_path, body: bytes = BODY, magic: bytes = b"\x7fELF") -> Path:
    path = tmp_path / "agy"
    path.write_bytes(magic + b"\x00" * 32 + body + b"\x00" * 32)
    return path


def test_scan_counts_markers(tmp_path):
    counts = patcher.scan(make_binary(tmp_path))

    assert counts.gate == 2
    assert counts.gate_patched == 0
    assert counts.env_proxy_var == 1
    assert not counts.patched


def test_patch_keeps_size_and_leaves_proxy_variable_alone(tmp_path):
    path = make_binary(tmp_path)
    before = path.read_bytes()

    report = patcher.apply(path)

    after = path.read_bytes()
    assert report.changed
    assert len(after) == len(before)
    assert after.count(b"ineligible") == 0
    assert after.count(b"inexigible") == 2
    assert b"inexigibleTiers" in after
    assert after.count(b"https_proxy") == 1
    assert after.count(b"AG_LS_PROXY") == 0
    assert patcher.scan(path).patched


def test_patch_is_idempotent(tmp_path):
    path = make_binary(tmp_path)
    patcher.apply(path)

    second = patcher.apply(path)

    assert not second.changed
    assert second.counts.patched


def test_revert_restores_original_bytes(tmp_path):
    path = make_binary(tmp_path)
    before = path.read_bytes()
    patcher.apply(path)

    patcher.revert(path)

    assert path.read_bytes() == before


def test_revert_also_undoes_a_foreign_proxy_rename(tmp_path):
    path = make_binary(tmp_path, body=b"inexigible AG_LS_PROXY")

    patcher.revert(path)

    assert path.read_bytes().endswith(b"ineligible https_proxy" + b"\x00" * 32)


def test_patch_swaps_in_a_copy_when_the_binary_is_running(tmp_path, monkeypatch):
    path = make_binary(tmp_path)
    real = patcher._rewrite_in_place

    def busy(target, edits):
        if target == path:
            raise OSError(errno.ETXTBSY, "Text file busy")
        return real(target, edits)

    monkeypatch.setattr(patcher, "_rewrite_in_place", busy)

    report = patcher.apply(path)

    assert report.changed
    assert patcher.scan(path).patched
    assert not list(tmp_path.glob(".*agproxy"))


def test_patch_rejects_unknown_build(tmp_path):
    path = make_binary(tmp_path, body=b"nothing to see here", magic=b"\x7fELF")

    with pytest.raises(patcher.PatchError, match="not supported"):
        patcher.apply(path)


def test_patch_rejects_non_binary(tmp_path):
    path = make_binary(tmp_path, magic=b"#!/b")

    with pytest.raises(patcher.PatchError, match="native binary"):
        patcher.apply(path)


def test_resolve_binary_accepts_explicit_path(tmp_path):
    path = make_binary(tmp_path)

    assert patcher.resolve_binary(str(path)) == path.resolve()

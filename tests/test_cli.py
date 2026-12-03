from __future__ import annotations

import os

import pytest

from agproxy import cli, patcher

BODY = b"ineligible"


def make_binary(tmp_path):
    path = tmp_path / "agy"
    path.write_bytes(b"\x7fELF" + b"\x00" * 16 + BODY + b"\x00" * 16)
    return path


def capture_exec(monkeypatch):
    captured = {}

    def fake_exec(file, args, environment):
        captured["file"] = file
        captured["args"] = args
        captured["env"] = environment
        raise SystemExit(0)

    monkeypatch.setattr(os, "execvpe", fake_exec)
    return captured


def test_run_patches_and_forwards_arguments(tmp_path, monkeypatch):
    binary = make_binary(tmp_path)
    captured = capture_exec(monkeypatch)

    with pytest.raises(SystemExit):
        cli.main(["run", "--binary", str(binary), "--", "-p", "hi"])

    assert patcher.scan(binary).patched
    assert captured["args"] == [str(binary), "-p", "hi"]
    assert "AG_LS_PROXY" not in captured["env"]


def test_run_keeps_the_environment_untouched(tmp_path, monkeypatch):
    binary = make_binary(tmp_path)
    monkeypatch.setenv("HTTPS_PROXY", "http://user:pass@1.2.3.4:8080")
    captured = capture_exec(monkeypatch)

    with pytest.raises(SystemExit):
        cli.main(["run", "--binary", str(binary)])

    assert captured["env"]["HTTPS_PROXY"] == "http://user:pass@1.2.3.4:8080"
    assert "AG_LS_PROXY" not in captured["env"]


def test_patch_reports_state(tmp_path, capsys):
    binary = make_binary(tmp_path)

    code = cli.main(["patch", "--binary", str(binary)])

    assert code == 0
    output = capsys.readouterr().out
    assert "ineligible -> inexigible" in output
    assert "state:  patched" in output


def test_patch_dry_run_changes_nothing(tmp_path, capsys):
    binary = make_binary(tmp_path)
    before = binary.read_bytes()

    code = cli.main(["patch", "--binary", str(binary), "--dry-run"])

    assert code == 0
    assert binary.read_bytes() == before
    assert "edits:  ineligible x1" in capsys.readouterr().out


def test_status_reports_patch_state(tmp_path, capsys):
    binary = make_binary(tmp_path)
    patcher.apply(binary)

    code = cli.main(["status", "--binary", str(binary)])

    assert code == 0
    output = capsys.readouterr().out
    assert "patch:   applied" in output
    assert "inexigible=1" in output


def test_revert_restores_binary(tmp_path, capsys):
    binary = make_binary(tmp_path)
    before = binary.read_bytes()
    patcher.apply(binary)

    code = cli.main(["revert", "--binary", str(binary)])

    assert code == 0
    assert binary.read_bytes() == before
    assert "reverted" in capsys.readouterr().out

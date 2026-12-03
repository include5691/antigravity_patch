from __future__ import annotations

import os

import pytest

from agproxy import cli, patcher

BODY = b"ineligible https_proxy"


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


def test_run_patches_and_passes_private_variable(tmp_path, monkeypatch):
    binary = make_binary(tmp_path)
    captured = capture_exec(monkeypatch)

    with pytest.raises(SystemExit):
        cli.main(
            ["run", "--binary", str(binary), "--proxy", "http://u:p@1.2.3.4:8080", "--", "-p", "hi"]
        )

    assert patcher.scan(binary).patched
    assert captured["env"]["AG_LS_PROXY"] == "http://u:p@1.2.3.4:8080"
    assert captured["args"] == [str(binary), "-p", "hi"]


def test_run_uses_saved_proxy(tmp_path, monkeypatch):
    binary = make_binary(tmp_path)
    config = tmp_path / "config.json"
    monkeypatch.setattr(cli, "CONFIG", config)
    cli.save_proxy("http://1.2.3.4:3128")
    captured = capture_exec(monkeypatch)

    with pytest.raises(SystemExit):
        cli.main(["run", "--binary", str(binary), "--", "-p", "hi"])

    assert captured["env"]["AG_LS_PROXY"] == "http://1.2.3.4:3128"
    assert config.stat().st_mode & 0o777 == 0o600


def test_run_without_proxy_runs_direct(tmp_path, monkeypatch):
    binary = make_binary(tmp_path)
    monkeypatch.setattr(cli, "CONFIG", tmp_path / "missing.json")
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    monkeypatch.delenv("https_proxy", raising=False)
    captured = capture_exec(monkeypatch)

    with pytest.raises(SystemExit):
        cli.main(["run", "--binary", str(binary), "--", "-p", "hi"])

    assert "AG_LS_PROXY" not in captured["env"]
    assert captured["args"] == [str(binary), "-p", "hi"]


def test_run_reuses_environment_proxy(tmp_path, monkeypatch):
    binary = make_binary(tmp_path)
    monkeypatch.setattr(cli, "CONFIG", tmp_path / "missing.json")
    monkeypatch.setenv("HTTPS_PROXY", "http://1.2.3.4:3128")
    captured = capture_exec(monkeypatch)

    with pytest.raises(SystemExit):
        cli.main(["run", "--binary", str(binary)])

    assert captured["env"]["AG_LS_PROXY"] == "http://1.2.3.4:3128"


def test_run_ignores_non_http_environment_proxy(tmp_path, monkeypatch):
    binary = make_binary(tmp_path)
    monkeypatch.setattr(cli, "CONFIG", tmp_path / "missing.json")
    monkeypatch.setenv("HTTPS_PROXY", "socks5://1.2.3.4:1080")
    captured = capture_exec(monkeypatch)

    with pytest.raises(SystemExit):
        cli.main(["run", "--binary", str(binary)])

    assert "AG_LS_PROXY" not in captured["env"]


def test_patch_saves_proxy(tmp_path, monkeypatch, capsys):
    binary = make_binary(tmp_path)
    config = tmp_path / "config.json"
    monkeypatch.setattr(cli, "CONFIG", config)

    code = cli.main(["patch", "--binary", str(binary), "--proxy", "http://1.2.3.4:3128"])

    assert code == 0
    assert cli.load_proxy() == "http://1.2.3.4:3128"
    assert "inexigible" in capsys.readouterr().out


def test_status_reports_patch_state(tmp_path, monkeypatch, capsys):
    binary = make_binary(tmp_path)
    monkeypatch.setattr(cli, "CONFIG", tmp_path / "missing.json")
    patcher.apply(binary)

    code = cli.main(["status", "--binary", str(binary)])

    assert code == 0
    output = capsys.readouterr().out
    assert "patch:      applied" in output
    assert "runs direct" in output


def test_revert_restores_binary(tmp_path, capsys):
    binary = make_binary(tmp_path)
    before = binary.read_bytes()
    patcher.apply(binary)

    code = cli.main(["revert", "--binary", str(binary)])

    assert code == 0
    assert binary.read_bytes() == before
    assert "reverted" in capsys.readouterr().out

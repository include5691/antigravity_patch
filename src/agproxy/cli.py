from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import patcher
from . import proxy as proxy_module

CONFIG = (
    Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "agproxy" / "config.json"
)


def load_proxy() -> str | None:
    if not CONFIG.is_file():
        return None
    try:
        data = json.loads(CONFIG.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    value = data.get("proxy")
    return value if isinstance(value, str) and value.strip() else None


def save_proxy(url: str) -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps({"proxy": url}, indent=2) + "\n")
    CONFIG.chmod(0o600)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agproxy", description="Antigravity region fix over an HTTP proxy"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    patch = sub.add_parser("patch", help="remove the eligibility gate from the client binary")
    patch.add_argument("--binary")
    patch.add_argument("--proxy")
    patch.add_argument("--dry-run", action="store_true")

    revert = sub.add_parser("revert", help="restore the original binary")
    revert.add_argument("--binary")

    status = sub.add_parser("status", help="show patch and proxy state")
    status.add_argument("--binary")

    check = sub.add_parser("check", help="ask the proxy for a CONNECT tunnel to Google")
    check.add_argument("--proxy")

    run = sub.add_parser(
        "run", help="patch if needed and run Antigravity, optionally via the proxy"
    )
    run.add_argument("--binary")
    run.add_argument("--proxy")
    run.add_argument("args", nargs=argparse.REMAINDER)

    return parser


def report_patch(report: patcher.Report) -> None:
    print(f"binary: {report.binary}")
    print(f"size:   {report.size}")
    for old, new, count in report.edits:
        print(f"edit:   {old.decode()} -> {new.decode()}  x{count}")
    print("state:  patched" if report.counts.patched else "state:  not patched")


def command_patch(args: argparse.Namespace) -> int:
    path = patcher.resolve_binary(args.binary)
    counts = patcher.scan(path)
    if counts.patched:
        print(f"already patched: {path}")
        if args.proxy:
            url = proxy_module.parse(args.proxy).url
            save_proxy(url)
            print(f"proxy saved: {proxy_module.parse(url).display}")
        return 0

    if args.dry_run:
        print(f"binary: {path}")
        print(f"size:   {path.stat().st_size}")
        print(f"edits:  ineligible x{counts.eligible}, https_proxy x{counts.proxy_old}")
        return 0

    report = patcher.apply(path)
    report_patch(report)
    if args.proxy:
        url = proxy_module.parse(args.proxy).url
        save_proxy(url)
        print(f"proxy saved: {proxy_module.parse(url).display}")
    return 0


def command_revert(args: argparse.Namespace) -> int:
    path = patcher.resolve_binary(args.binary)
    report = patcher.revert(path)
    if not report.changed:
        print(f"already original: {path}")
        return 0
    print(f"reverted: {path} ({report.size} bytes)")
    return 0


def command_status(args: argparse.Namespace) -> int:
    path = patcher.resolve_binary(args.binary)
    counts = patcher.scan(path)
    print(f"binary:     {path}")
    print(f"size:       {path.stat().st_size}")
    print(f"patch:      {'applied' if counts.patched else 'not applied'}")
    print(
        f"markers:    ineligible={counts.eligible} inexigible={counts.uneligible} "
        f"https_proxy={counts.proxy_old} AG_LS_PROXY={counts.proxy_new}"
    )

    raw = load_proxy()
    if raw is None:
        print("proxy:      not set (runs direct)")
        return 0
    parsed = proxy_module.parse(raw)
    print(f"proxy:      {parsed.display}")
    try:
        status = proxy_module.check(parsed)
    except proxy_module.ProxyError as error:
        print(f"reachable:  no ({error})")
        return 1
    print(f"reachable:  yes (HTTP {status})")
    return 0 if status == 200 else 1


def command_check(args: argparse.Namespace) -> int:
    raw = args.proxy or load_proxy()
    if raw is None:
        raise proxy_module.ProxyError("pass --proxy or run patch --proxy first")
    parsed = proxy_module.parse(raw)
    status = proxy_module.check(parsed)
    print(f"CONNECT {proxy_module.GATE_HOSTS[1]}:443 via {parsed.display}: HTTP {status}")
    return 0 if status == 200 else 1


def resolve_proxy(explicit: str | None) -> proxy_module.Proxy | None:
    saved = load_proxy()
    if explicit or saved:
        return proxy_module.parse(explicit or saved)

    inherited = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if not inherited:
        return None
    try:
        return proxy_module.parse(inherited)
    except proxy_module.ProxyError:
        return None


def command_run(args: argparse.Namespace) -> int:
    path = patcher.resolve_binary(args.binary)
    counts = patcher.scan(path)
    if not counts.patched:
        counts = patcher.apply(path).counts
        print(f"patched: {path}", file=sys.stderr)

    parsed = resolve_proxy(args.proxy)

    extra = args.args
    if extra and extra[0] == "--":
        extra = extra[1:]

    environment = os.environ.copy()
    if parsed is not None:
        environment.update(proxy_module.env(parsed))
        if counts.proxy_new == 0:
            environment["HTTPS_PROXY"] = parsed.url
            environment["https_proxy"] = parsed.url

    os.execvpe(str(path), [str(path), *extra], environment)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        match args.command:
            case "patch":
                return command_patch(args)
            case "revert":
                return command_revert(args)
            case "status":
                return command_status(args)
            case "check":
                return command_check(args)
            case "run":
                return command_run(args)
    except (patcher.PatchError, proxy_module.ProxyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 2

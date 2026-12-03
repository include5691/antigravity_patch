from __future__ import annotations

import argparse
import os
import sys

from . import patcher


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agproxy", description="Remove the Antigravity eligibility gate"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    patch = sub.add_parser("patch", help="remove the eligibility gate from the client binary")
    patch.add_argument("--binary")
    patch.add_argument("--dry-run", action="store_true")

    revert = sub.add_parser("revert", help="restore the original binary")
    revert.add_argument("--binary")

    status = sub.add_parser("status", help="show patch state")
    status.add_argument("--binary")

    run = sub.add_parser("run", help="patch if needed and run Antigravity")
    run.add_argument("--binary")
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
        return 0

    if args.dry_run:
        print(f"binary: {path}")
        print(f"size:   {path.stat().st_size}")
        print(f"edits:  ineligible x{counts.gate}")
        return 0

    report_patch(patcher.apply(path))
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
    print(f"binary:  {path}")
    print(f"size:    {path.stat().st_size}")
    print(f"patch:   {'applied' if counts.patched else 'not applied'}")
    print(
        f"markers: ineligible={counts.gate} inexigible={counts.gate_patched} "
        f"AG_LS_PROXY={counts.legacy_proxy_var} https_proxy={counts.env_proxy_var}"
    )
    return 0


def command_run(args: argparse.Namespace) -> int:
    path = patcher.resolve_binary(args.binary)
    if not patcher.scan(path).patched:
        patcher.apply(path)
        print(f"patched: {path}", file=sys.stderr)

    extra = args.args
    if extra and extra[0] == "--":
        extra = extra[1:]

    os.execvpe(str(path), [str(path), *extra], os.environ.copy())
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
            case "run":
                return command_run(args)
    except patcher.PatchError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 2

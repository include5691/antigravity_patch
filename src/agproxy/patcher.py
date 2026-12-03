from __future__ import annotations

import mmap
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

ELIGIBILITY = (b"ineligible", b"inexigible")
PROXY_VAR = (b"https_proxy", b"AG_LS_PROXY")

MAGICS = (b"\x7fELF", b"MZ", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")


class PatchError(Exception):
    pass


@dataclass
class Counts:
    eligible: int = 0
    uneligible: int = 0
    proxy_old: int = 0
    proxy_new: int = 0

    @property
    def patched(self) -> bool:
        return self.eligible == 0 and self.uneligible > 0


@dataclass
class Report:
    binary: Path
    size: int
    counts: Counts
    changed: bool
    edits: list[tuple[bytes, bytes, int]] = field(default_factory=list)


def candidates() -> list[Path]:
    names = ["agy", "agy.exe", "language_server", "language_server.exe"]
    found: list[Path] = []

    which = shutil.which("agy")
    if which:
        found.append(Path(which).resolve())

    roots = [
        Path.home() / ".local" / "bin",
        Path.home() / ".local" / "share" / "antigravity",
        Path("/usr/local/bin"),
        Path("/usr/bin"),
        Path("/opt/antigravity"),
        Path("/usr/share/antigravity"),
    ]
    for root in roots:
        found.extend(root / name for name in names if (root / name).is_file())
        found.extend(sorted(root.glob("resources/bin/language_server*")))

    return list(dict.fromkeys(path.resolve() for path in found))


def resolve_binary(explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.is_file():
            raise PatchError(f"binary not found: {path}")
        return path

    found = candidates()
    if not found:
        raise PatchError("no Antigravity binary found; pass --binary")
    if len(found) > 1:
        listed = "\n".join(f"  {p}" for p in found)
        raise PatchError(f"several candidates found; pass --binary\n{listed}")
    return found[0]


def scan(path: Path) -> Counts:
    data = path.read_bytes()
    return Counts(
        eligible=data.count(ELIGIBILITY[0]),
        uneligible=data.count(ELIGIBILITY[1]),
        proxy_old=data.count(PROXY_VAR[0]),
        proxy_new=data.count(PROXY_VAR[1]),
    )


def _replace(buf: mmap.mmap, old: bytes, new: bytes) -> int:
    if len(old) != len(new):
        raise PatchError("replacement must keep the length")
    count = 0
    start = 0
    while True:
        index = buf.find(old, start)
        if index < 0:
            return count
        buf[index : index + len(old)] = new
        start = index + len(old)
        count += 1


def _check_magic(data: bytes, path: Path) -> None:
    if not any(data.startswith(magic) for magic in MAGICS):
        raise PatchError(f"not a native binary: {path}")


def apply(path: Path) -> Report:
    counts = scan(path)
    if counts.patched:
        return Report(binary=path, size=path.stat().st_size, counts=counts, changed=False)
    if counts.eligible == 0:
        raise PatchError(
            "eligibility marker not found; this build is not supported (the client may have changed)"
        )

    with open(path, "r+b") as handle:
        size = os.fstat(handle.fileno()).st_size
        with mmap.mmap(handle.fileno(), 0) as buf:
            _check_magic(buf[:4], path)
            eligibility = _replace(buf, *ELIGIBILITY)
            proxy = _replace(buf, *PROXY_VAR)
            buf.flush()
        if os.fstat(handle.fileno()).st_size != size:
            raise PatchError("file size changed; restore the binary before running Antigravity")
        handle.flush()
        os.fsync(handle.fileno())

    after = scan(path)
    if after.eligible != 0 or after.uneligible < eligibility:
        raise PatchError("verification failed; restore the binary before running Antigravity")

    return Report(
        binary=path,
        size=size,
        counts=after,
        changed=True,
        edits=[(ELIGIBILITY[0], ELIGIBILITY[1], eligibility), (PROXY_VAR[0], PROXY_VAR[1], proxy)],
    )


def revert(path: Path) -> Report:
    counts = scan(path)
    if counts.uneligible == 0:
        return Report(binary=path, size=path.stat().st_size, counts=counts, changed=False)

    with open(path, "r+b") as handle:
        size = os.fstat(handle.fileno()).st_size
        with mmap.mmap(handle.fileno(), 0) as buf:
            _check_magic(buf[:4], path)
            eligibility = _replace(buf, ELIGIBILITY[1], ELIGIBILITY[0])
            proxy = _replace(buf, PROXY_VAR[1], PROXY_VAR[0])
            buf.flush()
        if os.fstat(handle.fileno()).st_size != size:
            raise PatchError("file size changed while reverting")
        handle.flush()
        os.fsync(handle.fileno())

    after = scan(path)
    if after.uneligible != 0:
        raise PatchError("verification failed after revert")

    return Report(
        binary=path,
        size=size,
        counts=after,
        changed=True,
        edits=[(ELIGIBILITY[1], ELIGIBILITY[0], eligibility), (PROXY_VAR[1], PROXY_VAR[0], proxy)],
    )

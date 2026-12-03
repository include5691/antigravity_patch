from __future__ import annotations

import errno
import mmap
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

GATE = (b"ineligible", b"inexigible")
LEGACY_PROXY_VAR = (b"AG_LS_PROXY", b"https_proxy")

MAGICS = (b"\x7fELF", b"MZ", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")


class PatchError(Exception):
    pass


@dataclass
class Counts:
    gate: int = 0
    gate_patched: int = 0
    legacy_proxy_var: int = 0
    env_proxy_var: int = 0

    @property
    def patched(self) -> bool:
        return self.gate == 0 and self.gate_patched > 0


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
        gate=data.count(GATE[0]),
        gate_patched=data.count(GATE[1]),
        legacy_proxy_var=data.count(LEGACY_PROXY_VAR[0]),
        env_proxy_var=data.count(LEGACY_PROXY_VAR[1]),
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
        start = index + len(new)
        count += 1


def _check_magic(data: bytes, path: Path) -> None:
    if not any(data.startswith(magic) for magic in MAGICS):
        raise PatchError(f"not a native binary: {path}")


def _rewrite(
    path: Path, edits: list[tuple[bytes, bytes]]
) -> tuple[int, list[tuple[bytes, bytes, int]]]:
    try:
        return _rewrite_in_place(path, edits)
    except OSError as error:
        if error.errno != errno.ETXTBSY:
            raise
    return _rewrite_via_copy(path, edits)


def _rewrite_in_place(
    path: Path, edits: list[tuple[bytes, bytes]]
) -> tuple[int, list[tuple[bytes, bytes, int]]]:
    applied: list[tuple[bytes, bytes, int]] = []
    with open(path, "r+b") as handle:
        size = os.fstat(handle.fileno()).st_size
        with mmap.mmap(handle.fileno(), 0) as buf:
            _check_magic(buf[:4], path)
            for old, new in edits:
                count = _replace(buf, old, new)
                applied.append((old, new, count))
            buf.flush()
        if os.fstat(handle.fileno()).st_size != size:
            raise PatchError("file size changed; restore the binary before running Antigravity")
        handle.flush()
        os.fsync(handle.fileno())
    return size, applied


def _rewrite_via_copy(
    path: Path, edits: list[tuple[bytes, bytes]]
) -> tuple[int, list[tuple[bytes, bytes, int]]]:
    staged = path.with_name(f".{path.name}.agproxy")
    shutil.copy2(path, staged)
    try:
        size, applied = _rewrite_in_place(staged, edits)
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)
    return size, applied


def apply(path: Path) -> Report:
    counts = scan(path)
    if counts.patched:
        return Report(binary=path, size=path.stat().st_size, counts=counts, changed=False)
    if counts.gate == 0:
        raise PatchError(
            "eligibility marker not found; this build is not supported (the client may have changed)"
        )

    size, edits = _rewrite(path, [GATE])

    after = scan(path)
    if after.gate != 0 or after.gate_patched < edits[0][2]:
        raise PatchError("verification failed; restore the binary before running Antigravity")

    return Report(binary=path, size=size, counts=after, changed=True, edits=edits)


def revert(path: Path) -> Report:
    counts = scan(path)
    if not counts.patched:
        return Report(binary=path, size=path.stat().st_size, counts=counts, changed=False)

    edits = [(GATE[1], GATE[0])]
    if counts.legacy_proxy_var:
        edits.append(LEGACY_PROXY_VAR)

    size, applied = _rewrite(path, edits)

    after = scan(path)
    if after.gate_patched != 0:
        raise PatchError("verification failed after revert")

    return Report(binary=path, size=size, counts=after, changed=True, edits=applied)

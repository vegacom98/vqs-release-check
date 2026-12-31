"""VQS Release Check. Compare a staged directory or ZIP with its SHA-256 manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
import stat
import sys
import zipfile
import zlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import BinaryIO

VERSION = "0.3.0"
DEFAULT = "SOURCE-MANIFEST-SHA256.txt"
MAX_MANIFEST = 8 * 1024 * 1024
MAX_ENTRIES = 50_000
MAX_ZIP_BYTES = 8 * 1024**3
CHUNK = 1024 * 1024
LINE = re.compile(r"([0-9a-fA-F]{64})[ \t][ *]?(.+)")
OpenFile = Callable[[], BinaryIO]


class InputError(ValueError):
    """The input cannot be compared unambiguously."""


def clean_name(name: str) -> str:
    """Map manifest separators to POSIX form without resolving a filesystem path."""
    name = name.replace("\\", "/").removeprefix("./")
    if any(part in {"", ".", ".."} for part in name.split("/")) or ":" in name:
        raise InputError(f"invalid relative path {name!r}")
    if any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise InputError(f"control character in path {name!r}")
    return name


def parse_manifest(data: bytes) -> dict[str, str]:
    if len(data) > MAX_MANIFEST:
        raise InputError("manifest exceeds 8 MiB")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InputError("expected a UTF-8 manifest") from exc
    entries = {}
    for number, line in enumerate(text.split("\n"), 1):
        line = line.removesuffix("\r")
        if not line.strip():
            continue
        match = LINE.fullmatch(line)
        if not match:
            raise InputError(f"invalid manifest line {number}")
        digest, raw = match.groups()
        name = clean_name(raw)
        if name in entries:
            raise InputError(f"duplicate entry at line {number}: {name!r}")
        entries[name] = digest.lower()
        if len(entries) >= MAX_ENTRIES:
            raise InputError("too many manifest entries")
    if not entries:
        raise InputError("empty manifest")
    return entries


def sha256_file(stream: BinaryIO) -> str:
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(CHUNK), b""):
        digest.update(chunk)
    return digest.hexdigest()


def line_ending_hint(opener: OpenFile, expected: str) -> str | None:
    """Diagnostic only. Always keep the byte mismatch in the report."""
    with opener() as stream:
        data = stream.read(8 * CHUNK + 1)
    if len(data) > 8 * CHUNK or b"\0" in data or b"\n" not in data:
        return None
    lf = data.replace(b"\r\n", b"\n")
    for label, variant in (("LF", lf), ("CRLF", lf.replace(b"\n", b"\r\n"))):
        if variant != data and hashlib.sha256(variant).hexdigest() == expected:
            return label
    return None


def directory_files(root: Path) -> dict[str, OpenFile]:
    files = {}
    todo = [root]
    while todo:
        current = todo.pop()
        for path in current.iterdir():
            info = path.lstat()
            name = path.relative_to(root).as_posix()
            if clean_name(name) != name:
                raise InputError(f"ambiguous file name {name!r}")
            if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise InputError(f"reparse point {name!r}")
            if stat.S_ISDIR(info.st_mode):
                todo.append(path)
            elif stat.S_ISREG(info.st_mode):
                files[name] = lambda p=path: p.open("rb")
                if len(files) > MAX_ENTRIES:
                    raise InputError("too many files")
            else:
                raise InputError(f"link or special file {name!r}")
    return files


def zip_files(archive: zipfile.ZipFile) -> dict[str, OpenFile]:
    if len(archive.infolist()) > MAX_ENTRIES:
        raise InputError("too many ZIP entries")
    files = {}
    folders = set()
    total = 0
    for member in archive.infolist():
        if member.orig_filename != member.filename:
            raise InputError("ambiguous ZIP member name")
        name = clean_name(member.filename.removesuffix("/"))
        kind = stat.S_IFMT(member.external_attr >> 16)
        if member.flag_bits & 1:
            raise InputError(f"encrypted ZIP member {name!r}")
        if member.is_dir() and kind in (0, stat.S_IFDIR) and not member.file_size:
            folders.add(name)
            continue
        if member.is_dir() or kind not in (0, stat.S_IFREG):
            raise InputError(f"link or special ZIP member {name!r}")
        if name in files:
            raise InputError(f"duplicate ZIP member {name!r}")
        total += member.file_size
        if total > MAX_ZIP_BYTES:
            raise InputError("ZIP exceeds 8 GiB uncompressed")
        files[name] = lambda item=member: archive.open(item)
    for path in files.keys() | folders:
        parent = path.rpartition("/")[0]
        while parent:
            if parent in files:
                raise InputError(f"file in place of a directory {parent!r}")
            parent = parent.rpartition("/")[0]
    if folders & files.keys():
        raise InputError("ZIP file and directory names overlap")
    return files


@contextmanager
def inventory(target: Path, manifest: str) -> Iterator[dict[str, OpenFile]]:
    check_root(target)
    if target.is_dir():
        yield directory_files(target)
        return
    if not target.is_file():
        raise InputError("expected a directory or a ZIP file")
    with zipfile.ZipFile(target) as archive:
        files = zip_files(archive)
        # Strip just one common wrapper. A sibling file must never disappear.
        if manifest not in files and files:
            first, _, _ = next(iter(files)).partition("/")
            prefix = first + "/"
            if prefix + manifest in files and all(n.startswith(prefix) for n in files):
                files = {n[len(prefix):]: f for n, f in files.items()}
        yield files


@dataclass
class Report:
    expected: int
    checked: int
    missing: list[str]
    extra: list[str]
    changed: list[str] = field(default_factory=list)
    matches_after_eol: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not (self.missing or self.extra or self.changed)


def _inspect(target: Path, manifest: str) -> tuple[Report, dict[str, str]]:
    """Return the expected digests with verification results."""
    manifest = clean_name(manifest)
    with inventory(target, manifest) as files:
        if manifest not in files:
            raise InputError(f"missing manifest {manifest!r}")
        with files.pop(manifest)() as stream:
            expected = parse_manifest(stream.read(MAX_MANIFEST + 1))
        if manifest in expected:
            raise InputError("manifest lists itself")
        common = files.keys() & expected.keys()
        report = Report(len(expected), len(common), sorted(expected.keys() - files.keys()),
                        sorted(files.keys() - expected.keys()))
        for name in sorted(common):
            with files[name]() as stream:
                actual = sha256_file(stream)
            if actual != expected[name]:
                report.changed.append(name)
                hint = line_ending_hint(files[name], expected[name])
                if hint:
                    report.matches_after_eol[name] = hint
        return report, expected


def verify(target: Path, manifest: str = DEFAULT) -> Report:
    return _inspect(target, manifest)[0]


@dataclass
class Difference:
    added: list[str]
    removed: list[str]
    changed: list[str]
    unchanged: int

    @property
    def identical(self) -> bool:
        return not (self.added or self.removed or self.changed)


def diff(before: Path, after: Path, manifest: str = DEFAULT) -> Difference:
    """Compare payloads only after checking both sets of files against their manifests."""
    def checked(source: Path, side: str) -> dict[str, str]:
        report, digests = _inspect(source, manifest)
        if not report.ok:
            raise InputError(f"{side} input failed verification. Run check on that input first.")
        return digests

    left = checked(before, "first")
    right = checked(after, "second")
    shared = left.keys() & right.keys()
    changed = sorted(name for name in shared if left[name] != right[name])
    return Difference(sorted(right.keys() - left.keys()), sorted(left.keys() - right.keys()),
                      changed, len(shared) - len(changed))


def show_diff(result: Difference) -> None:
    print(f"DIFF  added={len(result.added)}  removed={len(result.removed)}  "
          f"changed={len(result.changed)}  unchanged={result.unchanged}")
    for kind in ("added", "removed", "changed"):
        for name in getattr(result, kind):
            print(f"  {kind:7} {name!r}")


def check_root(root: Path) -> None:
    info = root.lstat()
    if (stat.S_ISLNK(info.st_mode) or
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise InputError("target must not be a link or a reparse point")


def staged_files(root: Path, manifest: str) -> dict[str, OpenFile]:
    check_root(root)
    name = clean_name(manifest)
    if "/" in name or name != manifest or name.casefold() == ".git":
        raise InputError("expected a plain manifest filename")
    if not root.is_dir():
        raise InputError("expected a staging directory")
    output = root / name
    if output.exists():
        raise InputError("manifest already exists; refusing to overwrite it")
    if (root / ".git").exists():
        raise InputError("use a staging folder without Git metadata")
    files = directory_files(root)
    if not files or len(files) >= MAX_ENTRIES:
        raise InputError("expected between 1 and 49999 files")
    if any(".git" in p.casefold().split("/") for p in files):
        raise InputError("use a staging folder without Git metadata")
    return files


def create(root: Path, manifest: str = DEFAULT) -> int:
    files = staged_files(root, manifest)
    output = root / manifest
    lines = []
    for path in sorted(files):
        with files[path]() as stream:
            lines.append(f"{sha256_file(stream)}  {path}\n")
    payload = "".join(lines).encode("utf-8")
    parse_manifest(payload)
    with output.open("xb") as stream:
        stream.write(payload)
    return len(files)


def pack(root: Path, target: Path, manifest: str = DEFAULT) -> Report:
    """Write an exclusive, deterministic ZIP and re-open it for verification."""
    files = staged_files(root, manifest)
    if target.resolve().is_relative_to(root.resolve()):
        raise InputError("place the ZIP outside the staging folder")
    if target.suffix.lower() != ".zip":
        raise InputError("output must end in .zip")

    def member(name: str) -> zipfile.ZipInfo:
        info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
        info.create_system = 3
        info.external_attr = (stat.S_IFREG | 0o644) << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        return info

    # Open outside the cleanup block so an existing release is never removed.
    output = target.open("xb")
    try:
        with output, zipfile.ZipFile(output, "w") as archive:
            lines = bytearray()
            total = 0
            for name in sorted(files):
                digest = hashlib.sha256()
                with files[name]() as source, archive.open(member(name), "w", force_zip64=True) as sink:
                    for chunk in iter(lambda: source.read(CHUNK), b""):
                        total += len(chunk)
                        if total > MAX_ZIP_BYTES:
                            raise InputError("ZIP exceeds 8 GiB uncompressed")
                        digest.update(chunk)
                        sink.write(chunk)
                lines.extend(f"{digest.hexdigest()}  {name}\n".encode())
                if len(lines) > MAX_MANIFEST:
                    raise InputError("manifest exceeds 8 MiB")
            parse_manifest(bytes(lines))
            archive.writestr(member(manifest), bytes(lines))
        report = verify(target, manifest)
        if not report.ok:
            raise InputError("archive failed post-write verification")
        return report
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def show(report: Report) -> None:
    status = "PASS" if report.ok else "FAIL"
    print(f"{status}  checked={report.checked}/{report.expected}  "
          f"changed={len(report.changed)}  missing={len(report.missing)}  "
          f"extra={len(report.extra)}")
    for kind in ("missing", "extra", "changed"):
        for name in getattr(report, kind):
            label = report.matches_after_eol.get(name)
            note = f"  (matches after conversion to {label})" if label else ""
            print(f"  {kind:7} {name!r}{note}")


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--version", action="version", version=VERSION)
    commands = cli.add_subparsers(dest="action", required=True)
    for action, help_text in (("create", "write a new manifest in a staging folder"),
                              ("pack", "write and verify a new ZIP outside a staging folder"),
                              ("check", "check a directory or ZIP without extraction"),
                              ("diff", "compare the payloads of two verified releases")):
        parser = commands.add_parser(action, help=help_text)
        parser.add_argument("target", type=Path)
        parser.add_argument("--manifest", default=DEFAULT, help=f"embedded filename (default: {DEFAULT})")
        if action == "pack":
            parser.add_argument("output", type=Path)
        if action == "diff":
            parser.add_argument("after", type=Path, help="newer folder or ZIP with its own manifest")
        if action != "create":
            parser.add_argument("--json", action="store_true", help="print a JSON report")
    args = cli.parse_args(argv)
    try:
        if args.action == "diff":
            result = diff(args.target, args.after, args.manifest)
            if args.json:
                print(json.dumps({"ok": True, "identical": result.identical, **asdict(result)}, sort_keys=True))
            else:
                show_diff(result)
            return 0 if result.identical else 1
        if args.action == "create":
            count = create(args.target, args.manifest)
            print(f"Created {args.manifest} for {count} files")
            return 0
        report = (pack(args.target, args.output, args.manifest) if args.action == "pack"
                  else verify(args.target, args.manifest))
    except (OSError, ValueError, zipfile.BadZipFile, EOFError, RuntimeError,
            zlib.error, lzma.LZMAError) as exc:
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "error": str(exc)}))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"ok": report.ok, **asdict(report)}, sort_keys=True))
    else:
        show(report)
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())

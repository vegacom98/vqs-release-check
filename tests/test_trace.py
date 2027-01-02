"""Trace byte changes in isolated Git repositories and synthetic ZIPs."""

import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import vqs_release as vqs


LF = b"one\ntwo\n"
CRLF = LF.replace(b"\n", b"\r\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


class TraceTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base = Path(work.name)
        self.repo = self.base / "working tree"
        self.repo.mkdir()
        self.snapshot = self.base / "checkout.json"
        self.archive = self.base / "release.zip"
        self.stage = self.base / "stage"
        self.stage.mkdir()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args],
                                       stderr=subprocess.PIPE)

    def checkout(self, policy="lf", path="notes.txt"):
        if not shutil.which("git"):
            self.skipTest("Git required for snapshot tests")
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.git("config", "core.safecrlf", "false")
        (self.repo / ".gitattributes").write_bytes(
            f"*.txt text eol={policy}\n*.bin -text\n".encode())
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(LF)
        self.git("add", ".gitattributes", path)
        file.unlink()
        self.git("checkout-index", "--", path)
        self.assertEqual(self.git("show", ":" + path), LF)
        self.assertEqual(file.read_bytes(), CRLF if policy == "crlf" else LF)
        return file

    def cli(self, status, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            actual = vqs.main(list(map(str, argv)))
        self.assertEqual(actual, status, out.getvalue())
        return out.getvalue()

    def test_same_zip_mismatch_at_two_different_steps(self):
        # Both packages fail the exact same manifest check. Only the snapshot
        # can distinguish conversion by Git from a later rewrite.
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr(vqs.DEFAULT, f"{sha(LF)}  notes.txt\n")
            archive.writestr("notes.txt", CRLF)
        self.assertEqual(self.cli(1, "check", self.archive).count("conversion to LF"), 1)
        for policy, stage, status in (("crlf", "checkout", 0), ("lf", "after_checkout", 1)):
            with self.subTest(policy=policy):
                file = self.checkout(policy)
                snap = self.base / (policy + ".json")
                self.cli(0, "snapshot", "--repo", self.repo, snap, "notes.txt")
                # A later edit must not change the recorded checkout.
                file.write_bytes(b"later build output\n")
                report = json.loads(self.cli(status, "trace", snap, self.archive, "--json"))
                self.assertEqual(report["matches_checkout"], status == 0)
                row, = report["files"]
                self.assertEqual(row["stage"], stage)
                self.assertEqual(row["index_sha256"], sha(LF))
                self.assertEqual(row["checkout_sha256"], sha(CRLF if policy == "crlf" else LF))
                self.assertEqual(row["artifact_sha256"], sha(CRLF))
                self.assertIn(f"w/{policy}", row["git_eol"])
                self.assertIn("eol=" + policy, row["git_eol"])
                self.assertFalse(vqs.verify(self.archive).ok)

    def test_two_changes_that_cancel_out(self):
        self.checkout("crlf")
        vqs.snapshot(self.repo, self.snapshot, ["notes.txt"])
        (self.stage / "notes.txt").write_bytes(LF)
        self.assertTrue(vqs.pack(self.stage, self.archive).ok)
        self.assertIn("both 'notes.txt'", self.cli(1, "trace", self.snapshot, self.archive))
        self.assertEqual(vqs.trace(self.snapshot, self.stage)[0]["stage"], "both")

    def test_zip_entry_without_manifest_and_without_git(self):
        file = self.checkout()
        vqs.snapshot(self.repo, self.snapshot, ["notes.txt"])
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.write(file, "notes.txt")
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected Git call")):
            row, = vqs.trace(self.snapshot, self.archive)
        self.assertEqual(row["stage"], "same")
        self.assertEqual(row["artifact_sha256"], sha(LF))
        self.cli(2, "check", self.archive)

    def test_missing_and_untracked_files(self):
        self.checkout()
        (self.repo / "generated").write_bytes(LF)
        vqs.snapshot(self.repo, self.snapshot, ["notes.txt"])
        (self.stage / "renamed.txt").write_bytes(LF)
        report = json.loads(self.cli(1, "trace", self.snapshot, self.stage, "--json"))
        row, = report["files"]
        self.assertEqual((row["path"], row["stage"], row["artifact_sha256"]),
                         ("notes.txt", "missing", None))
        with self.assertRaises(vqs.InputError):
            vqs.snapshot(self.repo, self.base / "other.json", ["generated"])

    def test_batch_handles_binary_empty_and_unicode(self):
        path = "пример/a file.txt"
        self.checkout(path=path)
        blob = (b"\x00\r\n\xff" * (vqs.CHUNK // 4)) + b"last"
        (self.repo / "binary.bin").write_bytes(blob)
        (self.repo / "empty.bin").touch()
        (self.repo / "untracked.log").write_bytes(b"private")
        self.git("add", "empty.bin", "binary.bin")
        self.cli(0, "snapshot", self.snapshot, "--all", "--repo", self.repo)
        raw = self.snapshot.read_text(encoding="utf-8")
        self.assertNotIn(str(self.repo), raw)
        self.assertNotIn("untracked.log", raw)
        self.assertNotIn("one\\ntwo", raw)
        self.git("checkout-index", "--all", "--prefix=" + self.stage.as_posix() + "/")
        vqs.pack(self.stage, self.archive)
        rows = {r["path"]: r for r in vqs.trace(self.snapshot, self.archive)}
        self.assertEqual(set(rows), {".gitattributes", "empty.bin", "binary.bin", path})
        self.assertEqual(rows["binary.bin"]["index_sha256"], sha(blob))
        self.assertEqual(rows["empty.bin"]["index_sha256"], sha(b""))
        self.assertEqual(rows[path]["index_sha256"], sha(LF))
        self.assertEqual({r["stage"] for r in rows.values()}, {"same"})

    def test_explicit_scope_and_exclusive_output(self):
        self.checkout()
        for paths in ([], ["../notes.txt"], ["*.txt"], [".git/config"]):
            with self.subTest(paths=paths), self.assertRaises(vqs.InputError):
                vqs.snapshot(self.repo, self.snapshot, paths)
        self.assertFalse(self.snapshot.exists())
        self.snapshot.write_bytes(b"preserve")
        self.cli(2, "snapshot", "--repo", self.repo, self.snapshot, "notes.txt")
        self.assertEqual(self.snapshot.read_bytes(), b"preserve")

    def test_symlink_is_rejected(self):
        file = self.checkout()
        file.unlink()
        try:
            file.symlink_to(self.repo / ".gitattributes")
        except OSError:
            self.skipTest("cannot create symlinks on this host")
        self.cli(2, "snapshot", "--repo", self.repo, self.snapshot, "notes.txt")
        self.assertFalse(self.snapshot.exists())

    def test_bad_snapshot_never_means_a_match(self):
        valid = dict(path="notes.txt", index_sha256=sha(LF), checkout_sha256=sha(LF),
                     git_eol="i/lf w/lf attr/text eol=lf")
        for rows in ([], [valid, valid], [dict(valid, path="../file")], [dict(valid, path=".git/config")],
                     [dict(valid, index_sha256="bad")], [None]):
            self.snapshot.write_text(json.dumps({"format": vqs.SNAPSHOT_FORMAT, "files": rows}))
            report = json.loads(self.cli(2, "trace", self.snapshot, self.stage, "--json"))
            self.assertFalse(report["ok"])

    def test_conflicting_json_keys_are_rejected(self):
        self.checkout()
        vqs.snapshot(self.repo, self.snapshot, ["notes.txt"])
        original = self.snapshot.read_text(encoding="utf-8")
        ambiguous = original.replace('"path":', '"path": "other.txt", "path":')
        self.snapshot.write_text(ambiguous, encoding="utf-8")
        self.assertIn("duplicate key", self.cli(2, "trace", self.snapshot, self.stage))

    def test_unavailable_git_and_broken_batch(self):
        with patch("subprocess.run", side_effect=FileNotFoundError("missing git")):
            (self.repo / ".git").mkdir()
            self.assertIn("missing git", self.cli(2, "snapshot", self.snapshot,
                                                  "--all", "--repo", self.repo))
        for payload in (b"abc missing\n", b"abc blob 3\na", b"abc blob 3\nabc"):
            with self.assertRaises(vqs.InputError):
                vqs._blob_sha256(io.BytesIO(payload), io.BytesIO(), b"abc")

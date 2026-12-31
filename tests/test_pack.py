"""Check both sides of the archive boundary, including failed writes."""

import contextlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import vqs_release as vqs


class PackTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.stage = Path(work.name) / "stage"
        self.stage.mkdir()
        (self.stage / "data.bin").write_bytes(b"\x00\x01" * 2048)
        self.out = self.stage.parent / "release.zip"

    def test_roundtrip_leaves_stage_unchanged(self):
        (self.stage / "экран").mkdir()
        (self.stage / "экран" / "empty").touch()
        self.assertEqual(vqs.pack(self.stage, self.out).checked, 2)
        self.assertTrue(vqs.verify(self.out).ok)
        self.assertFalse((self.stage / vqs.DEFAULT).exists())
        with zipfile.ZipFile(self.out) as archive:
            self.assertEqual(archive.read("data.bin"), b"\x00\x01" * 2048)

    def test_stable_bytes_despite_input_mtime(self):
        other = self.out.with_name("second.zip")
        vqs.pack(self.stage, self.out)
        (self.stage / "data.bin").touch()
        vqs.pack(self.stage, other)
        self.assertEqual(other.read_bytes(), self.out.read_bytes())

    def test_must_not_overwrite(self):
        self.out.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            vqs.pack(self.stage, self.out)
        self.assertEqual(self.out.read_bytes(), b"keep")

    def test_reject_unsafe_destinations(self):
        for path in (self.stage / "data.zip", self.out.with_suffix(".txt")):
            with self.assertRaises(vqs.InputError):
                vqs.pack(self.stage, path)
            self.assertFalse(path.exists())

    def test_refuse_to_replace_manifest(self):
        vqs.create(self.stage)
        with self.assertRaises(vqs.InputError):
            vqs.pack(self.stage, self.out)
        self.assertFalse(self.out.exists())

    def test_exception_removes_incomplete_archive(self):
        with patch.object(vqs, "MAX_ZIP_BYTES", 10), self.assertRaises(vqs.InputError):
            vqs.pack(self.stage, self.out)
        self.assertFalse(self.out.exists())

    def test_verify_failure_removes_archive(self):
        with patch.object(vqs, "verify", side_effect=vqs.InputError("fail")):
            with self.assertRaises(vqs.InputError):
                vqs.pack(self.stage, self.out)
        self.assertFalse(self.out.exists())

    def test_json_and_custom_manifest(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            status = vqs.main(["pack", str(self.stage), str(self.out),
                               "--manifest", "HASHES", "--json"])
        self.assertEqual(status, 0)
        self.assertTrue(json.loads(buf.getvalue())["ok"])
        self.assertTrue(vqs.verify(self.out, "HASHES").ok)

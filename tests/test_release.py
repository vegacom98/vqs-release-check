"""Public regression cases, generated locally without network access."""

import contextlib
import hashlib
import io
import json
import os
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import vqs_release as vqs


def line(path, data):
    return f"{hashlib.sha256(data).hexdigest()}  {path}\n".encode()


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "bundle"
        self.root.mkdir()
        self.manifest = self.root / vqs.DEFAULT
        self.archive = self.root.parent / "release.zip"
        self.file = self.root / "app.txt"
        self.file.write_bytes(b"one\ntwo\n")

    def pack(self, prefix=""):
        with zipfile.ZipFile(self.archive, "w", zipfile.ZIP_DEFLATED) as z:
            for path in self.root.rglob("*"):
                z.write(path, prefix + path.relative_to(self.root).as_posix())
        return self.archive

    def run_cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = vqs.main(list(map(str, args)))
        return code, stdout.getvalue(), stderr.getvalue()

    def test_dotfiles_and_spaces_are_included(self):
        (self.root / ".editorconfig").write_bytes(b"root=true\n")
        (self.root / "a b.txt").write_bytes(b"")
        self.assertEqual(3, vqs.create(self.root))
        self.assertTrue(vqs.verify(self.root).ok)
        self.assertTrue(self.manifest.read_bytes().startswith(line(".editorconfig", b"root=true\n")))

    def test_create_refuses_existing_manifest(self):
        self.manifest.write_bytes(b"prior")
        with self.assertRaises(vqs.InputError):
            vqs.create(self.root)
        self.assertEqual(self.manifest.read_bytes(), b"prior")

    def test_create_rejects_empty_staging(self):
        self.file.unlink()
        with self.assertRaises(vqs.InputError):
            vqs.create(self.root)
        self.assertFalse(self.manifest.exists())

    def test_create_rejects_git_metadata(self):
        (self.root / ".git").mkdir()
        (self.root / ".git" / "HEAD").write_bytes(b"something")
        with self.assertRaises(vqs.InputError):
            vqs.create(self.root)

    def test_create_writes_only_in_root(self):
        for name in ("../outside", "./here", "dir/nested", r"dir\nested"):
            with self.subTest(name=name), self.assertRaises(vqs.InputError):
                vqs.create(self.root, name)
        self.assertEqual([self.file], list(self.root.iterdir()))

    def test_unicode_binary_and_zero_bytes(self):
        (self.root / "тест").mkdir()
        (self.root / "тест" / "данные.bin").write_bytes(bytes(range(256)) * 5000)
        (self.root / "empty").touch()
        vqs.create(self.root)
        self.assertTrue(vqs.verify(self.pack("archive/")).ok)

    def test_windows_manifest_and_sha256sum_binary(self):
        (self.root / "dir").mkdir()
        self.file.rename(self.root / "dir" / "app.txt")
        digest = hashlib.sha256(b"one\ntwo\n").hexdigest().upper()
        self.manifest.write_bytes(b"\xef\xbb\xbf" + digest.encode() + b" *dir\\app.txt\r\n")
        self.assertTrue(vqs.verify(self.root).ok)

    def test_all_differences_in_one_run(self):
        (self.root / "gone").write_bytes(b"")
        vqs.create(self.root)
        self.file.write_bytes(b"actual edits\n")
        (self.root / "gone").unlink()
        (self.root / ".untracked").touch()
        report = vqs.verify(self.root)
        self.assertFalse(report.ok)
        self.assertEqual(report.missing, ["gone"])
        self.assertEqual(report.extra, [".untracked"])
        self.assertEqual(report.changed, ["app.txt"])
        self.assertEqual(report.matches_after_eol, {})
        self.assertEqual(report.checked, 1)
        self.assertEqual(report.expected, 2)

    def test_line_endings_do_not_hide_byte_mismatch(self):
        for expected, actual, label in [(b"a\nb\n", b"a\r\nb\r\n", "LF"),
                                        (b"a\r\nb\r\n", b"a\nb\n", "CRLF")]:
            with self.subTest(label=label):
                self.manifest.write_bytes(line("app.txt", expected))
                self.file.write_bytes(actual)
                report = vqs.verify(self.pack())
                self.assertFalse(report.ok)
                self.assertEqual(report.changed, ["app.txt"])
                self.assertEqual(report.matches_after_eol, {"app.txt": label})
                self.assertEqual(self.file.read_bytes(), actual)

    def test_nul_byte_suppresses_eol_hint(self):
        self.manifest.write_bytes(line("app.txt", b"a\0\n"))
        self.file.write_bytes(b"a\0\r\n")
        report = vqs.verify(self.root)
        self.assertEqual(report.changed, ["app.txt"])
        self.assertFalse(report.matches_after_eol)

    def test_duplicates_after_separator_normalization(self):
        for name in ("./dir/app", r"dir\app", "dir/app"):
            with self.subTest(name=name), self.assertRaisesRegex(vqs.InputError, "duplicate"):
                vqs.parse_manifest(line("dir/app", b"a") + line(name, b"b"))

    def test_malformed_manifest(self):
        for data in (b"", b"\n\n", b"z" * 64 + b"  app.txt", b"\xff", b"not a checksum\n"):
            with self.subTest(data=data), self.assertRaises(vqs.InputError):
                vqs.parse_manifest(data)

    def test_no_path_traversal(self):
        for name in ("../a", "/a", r"C:\tmp\a", "a//b", r"\\server\share", "a/../b", "x\0y"):
            with self.subTest(name=name), self.assertRaises(vqs.InputError):
                vqs.parse_manifest(line(name, b""))

    def test_self_reference(self):
        self.manifest.write_bytes(line(vqs.DEFAULT, b""))
        with self.assertRaisesRegex(vqs.InputError, "itself"):
            vqs.verify(self.root)

    def test_custom_manifest(self):
        self.assertEqual(1, vqs.create(self.root, "SHA256SUMS"))
        self.assertTrue(vqs.verify(self.pack("dist/"), "SHA256SUMS").ok)

    def test_zip_folder_wrapper_and_empty_directory(self):
        (self.root / "empty").mkdir()
        vqs.create(self.root)
        self.assertTrue(vqs.verify(self.pack("bundle/")).ok)
        self.assertTrue(vqs.verify(self.pack()).ok)

    def test_zip_cannot_hide_a_sibling(self):
        vqs.create(self.root)
        with zipfile.ZipFile(self.pack("release/"), "a") as z:
            z.writestr("other", b"")
        with self.assertRaises(vqs.InputError):
            vqs.verify(self.archive)

    def test_duplicate_zip_member(self):
        vqs.create(self.root)
        with zipfile.ZipFile(self.pack(), "a") as z:
            z.writestr("./app.txt", b"another file")
        with self.assertRaisesRegex(vqs.InputError, "duplicate ZIP"):
            vqs.verify(self.archive)

    def test_file_also_used_as_directory(self):
        vqs.create(self.root)
        with zipfile.ZipFile(self.pack(), "a") as z:
            z.writestr("app.txt/another", b"text")
        with self.assertRaisesRegex(vqs.InputError, "in place of a directory"):
            vqs.verify(self.archive)

    def test_crc_failure_in_a_listed_member(self):
        vqs.create(self.root)
        with zipfile.ZipFile(self.archive, "w", zipfile.ZIP_STORED) as z:
            z.write(self.file, self.file.name)
            z.write(self.manifest, vqs.DEFAULT)
        data = self.archive.read_bytes()
        self.archive.write_bytes(data.replace(b"one\ntwo", b"one\nTWO", 1))
        code, out, err = self.run_cli("check", self.archive, "--json")
        self.assertEqual((code, err), (2, ""))
        self.assertIn("CRC", json.loads(out)["error"])

    def test_zip_traversal_members_are_rejected(self):
        vqs.create(self.root)
        with zipfile.ZipFile(self.pack(), "a") as z:
            z.writestr("../outside", b"")
        with self.assertRaises(vqs.InputError):
            vqs.verify(self.archive)
        self.assertFalse((self.root.parent / "outside").exists())

    def test_zip_links_are_rejected(self):
        vqs.create(self.root)
        link = zipfile.ZipInfo("link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(self.pack(), "a") as z:
            z.writestr(link, "app.txt")
        with self.assertRaisesRegex(vqs.InputError, "special ZIP"):
            vqs.verify(self.archive)

    def test_directory_links_are_rejected(self):
        try:
            os.symlink(self.file, self.root / "link")
        except OSError:
            self.skipTest("local symlinks are unavailable")
        with self.assertRaises(vqs.InputError):
            vqs.create(self.root)

    def test_declared_size_limit(self):
        vqs.create(self.root)
        with patch.object(vqs, "MAX_ZIP_BYTES", 5), self.assertRaises(vqs.InputError):
            vqs.verify(self.pack())

    def test_manifest_size_limit(self):
        vqs.create(self.root)
        with patch.object(vqs, "MAX_MANIFEST", 8), self.assertRaises(vqs.InputError):
            vqs.verify(self.root)

    def test_bad_zip_and_missing_target_have_json_errors(self):
        self.archive.write_bytes(b"broken")
        for path in (self.archive, self.root / "missing"):
            code, out, err = self.run_cli("check", path, "--json")
            self.assertEqual(code, 2)
            self.assertTrue(json.loads(out)["error"])
            self.assertFalse(err)

    def test_cli_changing_file_and_exit_codes(self):
        self.assertEqual(self.run_cli("create", self.root)[0], 0)
        self.assertEqual(self.run_cli("create", self.root)[0], 2)
        code, out, err = self.run_cli("check", self.root)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("PASS", out)
        self.file.write_bytes(b"one\r\ntwo\r\n")
        code, out, err = self.run_cli("check", self.pack(), "--json")
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(json.loads(out)["matches_after_eol"], {"app.txt": "LF"})
        self.assertIn("conversion to LF", self.run_cli("check", self.root)[1])

    def test_example_as_shipped(self):
        root = Path(__file__).resolve().parents[1] / "examples" / "bundle"
        report = vqs.verify(root)
        self.assertTrue(report.ok)
        self.assertEqual(2, report.checked)


if __name__ == "__main__":
    unittest.main()

"""Exercise the public API and CLI, including invalid release inputs."""
import contextlib
import io
import json
import os
import random
import tempfile
import unittest
from pathlib import Path

from vqs_release import InputError, create, diff, main, pack


class DiffTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.a, self.b = self.root / "prior", self.root / "next"
        for folder in (self.a, self.b):
            folder.mkdir()
            (folder / "about.txt").write_bytes(b"same")
        (self.a / "remove").write_bytes(b"one")
        (self.b / "new").write_bytes(b"one")
        (self.a / "changes.txt").write_bytes(b"first\\n")
        (self.b / "changes.txt").write_bytes(b"next\\n")
        self.before = self.root / "before.zip"
        pack(self.a, self.before)
        create(self.b)

    def cli(self, before, after, code):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["diff", str(before), str(after), "--json"]), code)
        return json.loads(out.getvalue())

    def test_zip_to_folder(self):
        self.assertEqual(self.cli(self.before, self.b, 1),
                         dict(ok=True, identical=False, removed=["remove"], added=["new"],
                              changed=["changes.txt"], unchanged=1))

    def test_same_payload_in_different_containers(self):
        create(self.a)
        self.assertTrue(self.cli(self.before, self.a, 0)["identical"])

    def test_corrupt_second_release(self):
        (self.b / "about.txt").write_bytes(b"invalid")
        result = self.cli(self.before, self.b, 2)
        self.assertFalse(result["ok"])
        self.assertIn("second", result["error"])

    def test_unlisted_file_in_first_release(self):
        (self.b / "unlisted").touch()
        with self.assertRaisesRegex(InputError, "first"):
            diff(self.b, self.before)

    def test_custom_manifest(self):
        create(self.a, "payload.txt")
        self.assertTrue(diff(self.a, self.a, "payload.txt").identical)

    def test_generated_releases(self):
        seed = int(os.environ.get("VEGA_SEED", "101"))
        rng = random.Random(seed)
        for iteration in range(10):
            with self.subTest(seed=seed, iteration=iteration):
                paths, models = [], []
                for side in range(2):
                    folder = self.root / f"{iteration} {side}"
                    folder.mkdir()
                    model = {f"{i} view.bin": rng.randbytes(13) for i in range(16) if rng.getrandbits(1)}
                    model["note.txt"] = b"stable"
                    for name, data in model.items():
                        (folder / name).write_bytes(data)
                    archive = folder.with_suffix(".zip")
                    pack(folder, archive)
                    paths.append(archive)
                    models.append(model)
                x, y = models
                result = diff(*paths)
                self.assertEqual(set(result.added), y.keys() - x.keys())
                self.assertEqual(set(result.removed), x.keys() - y.keys())
                self.assertEqual(set(result.changed), {n for n in x if n in y and y[n] != x[n]})
                self.assertEqual(result.unchanged + len(result.changed), len(x.keys() & y.keys()))

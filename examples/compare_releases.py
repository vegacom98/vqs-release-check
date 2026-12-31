"""Reproduce the README session with synthetic files and the actual CLI."""
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    cli = Path(__file__).resolve().parents[1] / "vqs_release.py"
    with tempfile.TemporaryDirectory() as tmp:
        def command(*args, expected=0):
            print("$ python vqs_release.py", *args, flush=True)
            result = subprocess.run([sys.executable, str(cli), *args], cwd=tmp)
            if result.returncode != expected:
                raise RuntimeError(f"Expected exit {expected}, got {result.returncode}")

        for name, changes in (("old", {"legacy.ini": "on", "app.ini": "v1"}),
                              ("new", {"help.txt": "ok", "app.ini": "v2"})):
            stage = Path(tmp) / name
            stage.mkdir()
            for filename, contents in {**changes, "COPYING": "example"}.items():
                (stage / filename).write_bytes(contents.encode("utf-8"))
            command("pack", name, name + ".zip")
        command("diff", "old.zip", "new.zip", expected=1)


if __name__ == "__main__":
    main()

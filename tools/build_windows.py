"""Build a portable x64 release from a clean GitHub Actions checkout."""

import hashlib
import importlib.metadata
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKER = ROOT / "vqs_release.py"
EXE = "vqs-release.exe"
DEMO = "check examples/bundle".split()


def run(*args, cwd=ROOT):
    subprocess.run(args, cwd=cwd, check=True)


def build(stage, work):
    run(sys.executable, "-m", "PyInstaller", "--onefile", "--noupx", "--clean",
        "--name", Path(EXE).stem, "--distpath", stage, "--workpath", work / "build",
        "--specpath", work, ROOT / "vqs_release.py")
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", stage / "LICENSE-Python.txt")
    dist = importlib.metadata.distribution("pyinstaller")
    for item in dist.files or []:
        if item.name in ("COPYING.txt", "LICENSE.txt") and "dist-info" in str(item):
            shutil.copyfile(dist.locate_file(item), stage / "LICENSE-PyInstaller.txt")
            break


def main():
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise SystemExit("Use 64-bit Windows")
    run("git", "diff", "--exit-code", "HEAD", "--")
    version = (ROOT / "VERSION").read_text(encoding="ascii").strip()
    out = ROOT / "dist" / "release"
    out.mkdir(parents=True, exist_ok=False)
    name = "vqs-release-check-" + version
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        stage, source = work / "portable", work / "source"
        stage.mkdir()
        source.mkdir()
        baseline = work / "checkout.json"
        run(sys.executable, "-B", PACKER, "snapshot", baseline, "--all")
        run("git", "checkout-index", "--all", "--prefix=" + source.as_posix() + "/")
        build(stage, work)
        for doc in ("LICENSE", "README.md", "README.ru.md", "VERSION"):
            shutil.copyfile(ROOT / doc, stage / doc)
        shutil.copytree(ROOT / "examples", stage / "examples")
        shutil.copytree(ROOT / "windows", stage, dirs_exist_ok=True)
        shutil.copytree(ROOT / "docs", stage / "docs")
        (stage / "examples" / "compare_releases.py").unlink()
        for folder, kind in ((source, "source"), (stage, "windows-x64")):
            archive = out / (name + "-" + kind + ".zip")
            run(sys.executable, "-B", PACKER, "pack", folder, archive)
            if kind == "source":
                run(sys.executable, "-B", PACKER, "trace", baseline, archive)
            run(sys.executable, "-B", PACKER, "check", archive)
        # Test the EXE from our freshly created archive, outside the checkout.
        extracted = work / "test folder"
        with zipfile.ZipFile(out / (name + "-windows-x64.zip")) as package:
            package.extractall(extracted)
        run(sys.executable, "-B", PACKER, "check", extracted)
        executable = extracted / EXE
        if executable.read_bytes()[:2] != b"MZ":
            raise RuntimeError("Missing Windows executable")
        env = dict(os.environ, PYTHONPATH="", NODE_PATH="")
        result = subprocess.run([executable, *DEMO], cwd=extracted, env=env,
                                check=True, stdout=subprocess.PIPE, timeout=90)
        if b"PASS  checked=2/2" not in result.stdout:
            raise RuntimeError("Unexpected output from packaged example")
        run(executable, "check", out / (name + "-source.zip"), cwd=extracted)
        run(executable, "check", out / (name + "-windows-x64.zip"), cwd=extracted)
        # Exercise the portable commands outside the repository as well.
        sample = work / "portable-checkout.json"
        run(executable, "snapshot", "--repo", ROOT, sample, "windows/Run demo.cmd", cwd=extracted)
        run(executable, "trace", sample, out / (name + "-source.zip"), cwd=extracted)
        print("PASS: extracted Windows CLI and example")
    sums = "".join(hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name + "\n"
                   for p in sorted(out.glob("*.zip")))
    (out / "SHA256SUMS").write_bytes(sums.encode("ascii"))
    (out / "VERSION").write_bytes((version + "\n").encode("ascii"))
    shutil.copyfile(ROOT / "RELEASE.md", out / "RELEASE.md")


if __name__ == "__main__":
    main()

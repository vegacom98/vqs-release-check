"""Windows x64 consumer test. Run only on an isolated runner with the listed releases."""

import csv
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

PACKAGES = {
    "vqs-release-check-0.3.0-windows-x64.zip":
        "de7f6d9bedc74a866e3e60e745988eeec55297fbe8696b2f1c7ebb2e93deac38",
    "vega-client-inventory-0.3.0-windows-x64.zip":
        "e9e1927c100498c799070612449b6931c8cf1ddfd256ce3d97444295d370eaa2",
    "vega-server-inventory-0.3.0-windows-x64.zip":
        "7359070ef28037acbf5b8a20f042574d12d41d734717cd242771bb0147c89bd5",
    "autopilotvpn-selector-0.3.0-windows-x64.zip":
        "e6bd3ac19fa19bf7fbb5cb8823e74fdd7f252873a2594151e249ade2467d388f",
    "vega-network-monitor-0.3.0-windows-x64.zip":
        "75a2c6fecd4305809820c770fe87120eb95778235c98854b8de17288cf0c44a3",
}


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def run(directory, binary, *args, expected=0):
    program = directory / binary
    result = subprocess.run([program, *args], cwd=directory, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=60)
    if result.returncode != expected:
        raise RuntimeError(f"{binary} exited {result.returncode} with {result.stderr[:250]!r}")
    return result.stdout.decode("utf-8-sig")


def exercise(source, work):
    # Check every download against a pinned publisher digest before extracting anything.
    for name, digest in PACKAGES.items():
        actual = hashlib.sha256((source / name).read_bytes()).hexdigest()
        require(actual == digest, f"Unexpected download digest for {name}")
        print(f"PASS download: {name}")
    locations = {}
    for name in PACKAGES:
        project = name.removesuffix("-0.3.0-windows-x64.zip")
        locations[project] = work / project
        with ZipFile(source / name) as package:
            package.extractall(locations[project])
    vqs = locations["vqs-release-check"]
    client = locations["vega-client-inventory"]
    server = locations["vega-server-inventory"]
    monitor = locations["vega-network-monitor"]
    selector = locations["autopilotvpn-selector"]
    for name in PACKAGES:
        report = json.loads(run(vqs, "vqs-release.exe", "check", source / name, "--json"))
        require(report["ok"] and report["checked"] > 0, name)
        print(f"PASS manifest: {name} ({report['checked']} files)")

    scans = work / "input snapshots"
    scans.mkdir()
    run(client, "vega-inventory.exe", "--demo", "--output", scans / "desk-a.json")
    report = json.loads(run(server, "vega-report.exe", "--folder", scans, "--format", "json"))
    require(report["counts"]["installed"] == 1 and report["counts"]["missing"] == 1,
            "Client snapshot was misinterpreted")
    run(server, "vega-report.exe", "--folder", scans, "--format", "csv",
        "--output", work / "inventory.csv")
    with (work / "inventory.csv").open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    require([r["State"] for r in rows] == ["installed", "missing"], "CSV cell mismatch")
    html = run(server, "vega-report.exe", "--folder", scans, "--format", "html")
    require("desk-a" in html and "402" in html and "<script" not in html, "HTML mismatch")
    tasks = run(server, "vega-report.exe", "--folder", scans, "--format", "tasks")
    require("check_installation" in tasks and "202" in tasks, "Expected installation task missing")
    roster = run(client, "vega-inventory.exe", scans, "--station", "fixture", "--app-list",
                 "examples/apps.txt")
    require(set(json.loads(roster)["games"]) == {"101", "202"}, "App list mismatch")
    print("PASS inventory: client demo to JSON, CSV, offline HTML and tasks, shared app list")

    summary = json.loads(run(selector, "autopilot-select.exe", "--summary",
                             "examples/session.json"))["summary"]
    require(summary["automaticFailovers"] == summary["manualSwitches"] == 1, "Bad switch totals")
    ports = json.loads(run(monitor, "vega-monitor.exe", "--series", "examples/series.json", "--json"))
    require(ports["ports"][0]["peakPercent"] == 96 and
            ports["ports"][1]["skippedIntervals"] == 1, "Counter reset handling")
    require(summary["longestUnselectedSeconds"] == 0, "Unexpected gap")
    require(ports["ports"][0]["peakDirection"] == "rx" and
            ports["ports"][1]["skippedSeconds"] == 10, "Coverage mismatch")
    print("PASS selection gaps and interface coverage")

    # A text conversion should explain a byte mismatch without accepting it.
    note = scans / "notes.txt"
    note.write_bytes(b"one\ntwo\n")
    before, after = work / "before.zip", work / "after.zip"
    run(vqs, "vqs-release.exe", "pack", scans, before)
    run(vqs, "vqs-release.exe", "create", scans)
    note.write_bytes(b"one\r\ntwo\r\n")
    changed = json.loads(run(vqs, "vqs-release.exe", "check", scans, "--json", expected=1))
    require(changed["changed"] == ["notes.txt"] and
            changed["matches_after_eol"] == {"notes.txt": "LF"}, "Missing line-ending diagnostic")
    print("PASS CRLF drift: diagnostic plus exit code 1")
    (scans / "SOURCE-MANIFEST-SHA256.txt").unlink()
    run(vqs, "vqs-release.exe", "pack", scans, after)
    delta = json.loads(run(vqs, "vqs-release.exe", "diff", before, after, "--json", expected=1))
    require(delta["changed"] == ["notes.txt"] and delta["unchanged"] == 1, "Release delta")
    print("PASS verified release delta after independent repacking")


if __name__ == "__main__":
    if sys.platform != "win32" or len(sys.argv) != 2:
        raise SystemExit("Use python tools/test_published.py DOWNLOAD_FOLDER on Windows")
    with tempfile.TemporaryDirectory(prefix="VQS integration ") as tmp:
        exercise(Path(sys.argv[1]).resolve(), Path(tmp))

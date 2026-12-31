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
    "vqs-release-check-0.2.0-windows-x64.zip":
        "5e75ce9b5c04f209af76c03459e2acc0710f06934a76b306b669bf173e24c09c",
    "vega-client-inventory-0.2.0-windows-x64.zip":
        "7df3a82ededa95e09b17863d7563ff07b2efafb33bc936c684cb33de70e58dc3",
    "vega-server-inventory-0.2.0-windows-x64.zip":
        "f06a7d6013f0dcb3546392f89ab2825a490cac60a9b3cba7c3c343e269f519a3",
    "autopilotvpn-selector-0.2.0-windows-x64.zip":
        "cd59a1a314972b940812ec2026321632e7bf6c861f278a63e36c364397b285ce",
    "vega-network-monitor-0.2.0-windows-x64.zip":
        "ebf02cd211b6a813d4662f43ded76f2fb6469c3cc9c425ec376a98e241b0322b",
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
        project = name.removesuffix("-0.2.0-windows-x64.zip")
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
    print("PASS inventory: real client snapshot to JSON, CSV and offline HTML")

    summary = json.loads(run(selector, "autopilot-select.exe", "--summary",
                             "examples/session.json"))["summary"]
    require(summary["automaticFailovers"] == summary["manualSwitches"] == 1, "Bad switch totals")
    ports = json.loads(run(monitor, "vega-monitor.exe", "--series", "examples/series.json", "--json"))
    require(ports["ports"][0]["peakPercent"] == 96 and
            ports["ports"][1]["skippedIntervals"] == 1, "Counter reset handling")
    print("PASS selection and interface counters")

    # A text conversion should explain a byte mismatch without accepting it.
    note = scans / "notes.txt"
    note.write_bytes(b"one\ntwo\n")
    run(vqs, "vqs-release.exe", "create", scans)
    note.write_bytes(b"one\r\ntwo\r\n")
    changed = json.loads(run(vqs, "vqs-release.exe", "check", scans, "--json", expected=1))
    require(changed["changed"] == ["notes.txt"] and
            changed["matches_after_eol"] == {"notes.txt": "LF"}, "Missing line-ending diagnostic")
    print("PASS CRLF drift: diagnostic plus exit code 1")


if __name__ == "__main__":
    if sys.platform != "win32" or len(sys.argv) != 2:
        raise SystemExit("Use python tools/test_published.py DOWNLOAD_FOLDER on Windows")
    with tempfile.TemporaryDirectory(prefix="VQS integration ") as tmp:
        exercise(Path(sys.argv[1]).resolve(), Path(tmp))

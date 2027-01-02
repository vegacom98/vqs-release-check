# VQS Release Check

[![CI](https://github.com/vegacom98/vqs-release-check/actions/workflows/ci.yml/badge.svg)](https://github.com/vegacom98/vqs-release-check/actions/workflows/ci.yml) · [Windows x64](https://github.com/vegacom98/vqs-release-check/releases/latest) · [Report a bug](https://github.com/vegacom98/vqs-release-check/issues/new?template=bug.md)

[По-русски](README.ru.md) · [Interactive demo](https://vega-open-tools.hazyfirefly16384.chatgpt.site/?lang=en#vqs) · [Sample release](examples/bundle) · [Regression tests](tests/test_release.py) · [MIT](LICENSE)

Check a staged folder or a ZIP against its SHA-256 file list. Find missing files, unlisted extras and byte changes in one run. If switching between LF and CRLF would explain a difference, the report tells you which line endings the manifest expects.

This standalone tool grew out of the manifest and release checks in Vega Quality System (VQS). It addresses a packaging problem we encountered when moving source releases between systems. A file can look unchanged in an editor and still have a different checksum.

## Where did the bytes change?

The same ZIP can fail a checksum because Git converted line endings on checkout or because a later step rewrote a file. Following [Yu Lin's suggestion](https://github.com/orgs/community/discussions/217081#discussioncomment-21002447), VQS compares each selected file at three points. It hashes the indexed blob, the working file and the uncompressed ZIP entry or staged file.

Run `snapshot` immediately after a clean checkout of a trusted repository, before the build. Try this from the root of a fresh VQS clone with Git and Python 3.10+.

```sh
python3 vqs_release.py snapshot checkout.json --all
git checkout-index --all --prefix=stage/
python3 vqs_release.py pack stage release.zip
python3 vqs_release.py trace checkout.json release.zip
python3 vqs_release.py check release.zip
```

The two Windows scripts should show `checkout` because Git writes them with CRLF. To track just one file, use `snapshot checkout.json "windows/Run demo.cmd"` instead of `--all`. To inspect a staging directory, run `trace checkout.json stage --json`. Only `snapshot` needs Git. The JSON snapshot contains relative paths, SHA-256 values and Git's line-ending metadata. Keep it outside the package. It contains no file contents.

| Index → checkout → ZIP | Stage | Exit |
| --- | --- | --- |
| LF → LF → LF | `same` | 0 |
| LF → CRLF → CRLF | `checkout` | 0 |
| LF → LF → CRLF | `after_checkout` | 1 |
| LF → CRLF → LF | `both` | 1 |
| File absent from ZIP | `missing` | 1 |

These examples use line endings. Any byte change counts. `trace` returns 1 if any selected file is missing or differs from the checkout, and 2 for invalid input. Use `--json` for all three full digests. The snapshot can only narrow down the interval between observations. Local edits before capture count as checkout differences. Files must keep their relative paths. Use `check` separately to verify the complete manifest, including extra files.

## Compare two verified releases

Use `diff` to list files added, removed or changed between two ZIPs or directories. Both payloads must match their own manifests. A comparison returns 0 for identical payloads, 1 for differences and 2 for invalid inputs.

```sh
python3 vqs_release.py diff old.zip new.zip --json
```

![VQS terminal output for two sample revisions](docs/release-diff.png)

### Reproduce this example

Run `python3 examples/compare_releases.py` from the source checkout. This creates two disposable staging folders and calls the real CLI three times. No sample files are written to the checkout. The first release contains `app.ini`, `legacy.ini` and `COPYING`. In the second release, the configuration changes from v1 to v2, the obsolete file disappears and a short help file appears. The licence fixture stays the same. The script considers exit code 1 from the final comparison the expected result and exits successfully.

Both `pack` commands print PASS because each ZIP agrees with its own inventory. The second release still contains a meaningful change. This distinction matters when a packaging script forgets a file before it builds a new manifest. A self-check can faithfully describe an incomplete release. A separate comparison with a known good previous version gives reviewers a list of changes to check against the intended release notes.

### Reading a comparison in automation

Use `diff BEFORE AFTER` in chronological order. Each argument can point to a ZIP or directory. Include a manifest with the same name in each input. A custom shared name can be supplied with `--manifest`. No extraction, network service, or configuration file is needed. You can compare an unpacked staging directory from one machine with a ZIP produced on another. Work from stable copies while the comparison runs.

The JSON result has two separate decisions. The `ok` field indicates that both inputs were verified and the comparison completed. The `identical` field records whether the verified payloads match. With a deliberate release update, expect `ok` to be true and `identical` to be false. The three arrays contain sorted relative paths. The `unchanged` field is a count so reports remain compact even for large releases. If verification fails, the command returns an error object and exit code 2. Run `check` on each input separately to locate the damaged or incomplete payload. Do not treat that result as a normal release delta.

For example, the following Python fragment can run inside an existing build job after both ZIPs have been prepared. It allows additions and edits but stops the job on removals so that a reviewer can check packaging rules. Adapt this policy for projects where removals are routine.

```python
import json
import subprocess
import sys

run = subprocess.run(
    [sys.executable, "vqs_release.py", "diff", "old.zip", "new.zip", "--json"],
    capture_output=True, text=True,
)
if run.returncode not in (0, 1):
    raise SystemExit(run.stdout or run.stderr or "Comparison failed")
data = json.loads(run.stdout)
if data["removed"]:
    raise SystemExit(f"Review removed files: {data['removed']}")
print(data["added"], data["changed"])
```

This comparison uses file paths and content digests. A rename appears as one removal and one addition. Timestamps, ZIP compression levels, permissions and comments are outside the comparison. Two archives can have different outer checksums while containing identical files. Keep the separately published archive checksum if you need to verify a download. Keep a trusted reference to the old release as well. A manifest stored next to its payload cannot prove who published it.

## Create and verify a release ZIP in one pass

Run `vqs-release.exe pack stage output.zip` against a reviewed folder with no existing manifest. The tool writes hashes for the exact bytes it copies, then checks the finished archive without extracting it. Source files stay untouched. It refuses to overwrite a ZIP or put it inside the input directory. File order and ZIP timestamps are fixed. Byte-for-byte reproducibility requires the same compression library.

```sh
python3 vqs_release.py pack stage output.zip
python3 vqs_release.py check output.zip --json
```

### Windows x64

Extract the `-windows-x64.zip` package from [Releases](https://github.com/vegacom98/vqs-release-check/releases/latest) and double-click `Run demo.cmd`. Drop a ZIP or folder onto `Check release.cmd`. Use `vqs-release.exe --help` for all options. The unsigned portable build needs neither admin rights nor an installed runtime.

## Try it in 30 seconds

Use Python 3.10 or later. The script runs directly with the standard library. On Windows, use `py -3` in place of `python3` if needed.

```sh
python3 vqs_release.py check examples/bundle
```

```text
PASS  checked=2/2  changed=0  missing=0  extra=0
```

For a local command, run `python3 -m pip install .` in a virtual environment. Then use `vqs-release check examples/bundle`.

## Check what you ship

1. Copy only the files you intend to ship into a fresh staging directory, here called `stage`.
2. Run `create` once after reviewing its contents. It includes hidden files and refuses to overwrite an existing manifest.
3. Package that folder with the manifest inside. Check the finished archive before distributing it.

```sh
python3 vqs_release.py create stage
python3 vqs_release.py check stage
python3 -m zipfile -c release.zip stage
python3 vqs_release.py check release.zip --json
```

A ZIP can contain the files directly or wrap them in a single directory. The checker streams file data without extracting entries to disk. Empty directories are ignored. File names are case-sensitive. Verification leaves the input unchanged.

### Interpreting a failure

If a packaging step converted LF to CRLF and added a log, the result might look like this.

```text
FAIL  checked=2/2  changed=1  missing=0  extra=1
  extra   'build.log'
  changed 'app.toml'  (matches after conversion to LF)
```

Inspect the staging and packaging steps before regenerating a manifest. The hint indicates that changing only the line endings reproduced the expected digest. The file still fails the exact comparison. Hints cover files up to 8 MiB without NUL bytes.

### Troubleshooting a failed build

**The file looks identical in the editor.** First compare the actual files from the packaging stage with the original input. For a small text file the checker can report a match after converting to LF or CRLF in memory. Capture that result before touching the files. If Git produced the directory, run `git ls-files --eol -- path/to/file` to see the index and working-tree settings side by side. A text editor may hide a carriage return or render both variants identically. Check the export step as well. A script that reads and writes in text mode can change the bytes even when checkout settings are consistent. Choose one line-ending policy for each kind of file and run the manifest step after the final conversion. Preserve any Windows scripts that deliberately use CRLF. Make a fresh staging directory and repeat the check.

**The file appears under both missing and extra.** Compare the paths first. An uppercase extension on one platform and a lowercase extension on another are different manifest paths. Moving a file into a new subdirectory has the same effect. A common outer folder around a ZIP is supported if it encloses every file and the manifest. A sibling outside that folder changes what the archive contains. Check for stray build logs, test reports and operating system metadata. Do not ignore a whole directory just to make a check green. Decide which files belong in the download and stage that exact set.

**The command reports a missing manifest.** Look for the release asset with a name ending in `-source.zip` or `-windows-x64.zip` when testing a project in the table below. If you have your own package, locate the inventory inside the ZIP and check the supplied manifest name. An outer checksum list containing a hash of the whole ZIP has a different purpose. A newly generated manifest written after downloading an unverified archive cannot tell you whether the original download was intact.

**A known good comparison fails in CI.** Verify that the inputs are finished before the check begins. Keep output reports in a sibling folder and wait for any copying or signing step to finish. Use the same command against the local staging directory and the final ZIP. If the folder passes and the ZIP fails, inspect the archive creation step. If both fail, inspect steps that ran between generating the manifest and collecting the files. Preserve the command, exit code and a small synthetic example when reporting a bug. Replace internal paths and file contents before sharing logs.

### Automation

| Exit code | Meaning |
| --- | --- |
| 0 | All listed files match and there are no extras, or creation succeeded |
| 1 | At least one missing, extra or changed file |
| 2 | Invalid input, usage error or read/write failure |

`check --json` returns the fields `ok`, `expected`, `checked`, `missing`, `extra`, `changed` and `matches_after_eol`. The latter maps changed paths to `LF` or `CRLF`. Input errors produce `ok: false` and `error`. In CI, propagate the exit code even if the report is uploaded separately.

## Format and scope

- The default file is `SOURCE-MANIFEST-SHA256.txt`. Add `--manifest SHA256SUMS` to both commands to use a different name.
- Each UTF-8 line contains a 64-digit SHA-256 hex digest, two spaces and a relative path. A BOM, a leading `./`, Windows path separators and the ` *` binary marker are accepted. The checker does not implement GNU escaped file names.
- Use regular files. Duplicate entries, traversal components, symbolic links, encrypted ZIP entries and self-referencing or empty manifests are rejected.
- The manifest can be up to 8 MiB and contain up to 49,999 paths. ZIP input is limited to 50,000 entries and 8 GiB of declared uncompressed data. Run only on stable directories and build artifacts you control.
- An embedded manifest checks consistency. A party that replaces both the files and their manifest can still produce a matching bundle. Verify the publisher or signature separately when provenance matters.

## Validation on two source archives

On Linux, VQS checked two existing source ZIPs against the manifests they already contained. The first matched all 835 files. In the second, 534 of 986 files matched byte for byte. All 452 remaining files matched after an in-memory conversion to LF. The archive still failed the check.

Both archives are private. The [test suite](tests/test_release.py) recreates the line-ending case using generated files and also tests missing and extra files, duplicate paths and ZIP corruption.

## Verify a public release

These four projects from the same maintainer use VQS to package their releases. The counts cover the source files in version 0.3.0. Choose the `-source.zip` asset, which includes `SOURCE-MANIFEST-SHA256.txt`. GitHub also generates separate *Source code* archives that omit this manifest.

| Project | Source package | Files checked | Windows x64 |
| --- | --- | ---: | --- |
| [VegaClient Inventory](https://github.com/vegacom98/vega-client-inventory) | [vega-client-inventory-0.3.0-source.zip](https://github.com/vegacom98/vega-client-inventory/releases/download/v0.3.0/vega-client-inventory-0.3.0-source.zip) | 19/19 | [ZIP](https://github.com/vegacom98/vega-client-inventory/releases/download/v0.3.0/vega-client-inventory-0.3.0-windows-x64.zip) |
| [VegaServer Inventory](https://github.com/vegacom98/vega-server-inventory) | [vega-server-inventory-0.3.0-source.zip](https://github.com/vegacom98/vega-server-inventory/releases/download/v0.3.0/vega-server-inventory-0.3.0-source.zip) | 17/17 | [ZIP](https://github.com/vegacom98/vega-server-inventory/releases/download/v0.3.0/vega-server-inventory-0.3.0-windows-x64.zip) |
| [AutoPilotVPN Selector](https://github.com/vegacom98/autopilotvpn-selector) | [autopilotvpn-selector-0.3.0-source.zip](https://github.com/vegacom98/autopilotvpn-selector/releases/download/v0.3.0/autopilotvpn-selector-0.3.0-source.zip) | 16/16 | [ZIP](https://github.com/vegacom98/autopilotvpn-selector/releases/download/v0.3.0/autopilotvpn-selector-0.3.0-windows-x64.zip) |
| [Vega Network Monitor](https://github.com/vegacom98/vega-network-monitor) | [vega-network-monitor-0.3.0-source.zip](https://github.com/vegacom98/vega-network-monitor/releases/download/v0.3.0/vega-network-monitor-0.3.0-source.zip) | 17/17 | [ZIP](https://github.com/vegacom98/vega-network-monitor/releases/download/v0.3.0/vega-network-monitor-0.3.0-windows-x64.zip) |

```sh
python3 vqs_release.py check vega-client-inventory-0.3.0-source.zip
```

```text
PASS  checked=19/19  changed=0  missing=0  extra=0
```

The [Windows integration test](https://github.com/vegacom98/vqs-release-check/actions/workflows/windows-integration.yml) downloads all five Windows ZIPs including VQS and verifies their SHA-256 digests before extraction. It checks each manifest, passes a VegaClient demo snapshot to VegaServer, validates JSON, CSV and HTML reports, and runs both remaining tools on their examples. It also converts an LF file to CRLF and expects exit code 1 with a line-ending hint.

### Add a check to GitHub Actions

Insert these two steps into a job with Python 3.10 or later after building `dist/release.zip` with its manifest. The VQS revision is pinned to the 0.3.0 release commit.

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
  with:
    repository: vegacom98/vqs-release-check
    ref: 18d5534ddc6271397a12d580deb3204e064e3a9b
    path: .vqs-tool
    persist-credentials: false
- run: python .vqs-tool/vqs_release.py check dist/release.zip --json
```

## Development

```sh
python3 -m unittest discover -s tests -v
```

For a bug report, include the Python version, OS, expected result and a minimal synthetic example. Keep private releases, personal paths and credentials out of public issues. Contributions should include a small regression test that runs offline.

## Replaying CI checks

GitHub Actions runs the regression suite and generated scenarios on Linux and Windows on pull requests, pushes to main and daily at 00:07 UTC. Set `VEGA_SEED` to the run ID in the job summary to reproduce a generated case with the same runtime. Failed test logs are retained for 14 days. The scheduled job has read-only access and never publishes a release.

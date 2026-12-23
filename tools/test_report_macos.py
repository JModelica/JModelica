"""Tests for tools/report_macos.py, with jobs as the API of GitHub describes them."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("report_macos.py")

PASSED = {"name": "macOS / Compiler (Java)", "labels": ["macos-15-intel"], "conclusion": "success",
          "runner_id": 1000003143, "steps": [{"name": "Build"}]}
FAILED = {**PASSED, "conclusion": "failure"}
# From run 51456932839, in which GitHub had no Intel Mac.
NO_RUNNER = {"name": "macOS / Bundle — x86_64", "labels": ["macos-15-intel"],
             "conclusion": "cancelled", "runner_id": 0, "runner_name": "", "steps": []}
STOPPED = {**PASSED, "conclusion": "cancelled"}
SKIPPED = {**NO_RUNNER, "conclusion": "skipped"}
LINUX = {"name": "Summary", "labels": ["ubuntu-latest"], "conclusion": "failure",
         "runner_id": 5, "steps": [{"name": "Report"}]}


def report(tmp_path: Path, *jobs: dict) -> tuple[int, str]:
    path = tmp_path / "jobs.jsonl"
    path.write_text("".join(json.dumps(job) + "\n" for job in jobs), encoding="utf-8")
    result = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPT), str(path)],
                            capture_output=True, encoding="utf-8", check=False)
    return result.returncode, result.stdout


def test_pass(tmp_path):
    code, output = report(tmp_path, PASSED, LINUX)
    assert code == 0
    assert "Compiler (Java) | passed" in output
    assert "Summary" not in output


def test_missing_mac_is_no_failure_and_no_pass(tmp_path):
    code, output = report(tmp_path, PASSED, NO_RUNNER)
    assert code == 0
    assert "x86_64 | not run on a Mac" in output
    assert "::warning::macOS / Bundle — x86_64: not run on a Mac" in output


@pytest.mark.parametrize("job", [FAILED, STOPPED, {**PASSED, "conclusion": None}])
def test_failure_counts(tmp_path, job):
    code, output = report(tmp_path, job, NO_RUNNER)
    assert code == 1
    assert "::error::macOS / Compiler (Java)" in output


def test_skipped(tmp_path):
    code, output = report(tmp_path, SKIPPED)
    assert code == 0
    assert "| skipped |" in output


def test_no_mac_jobs(tmp_path):
    assert report(tmp_path, LINUX)[0] == 1

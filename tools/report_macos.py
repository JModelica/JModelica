#!/usr/bin/env python3
"""Say which of the jobs of a workflow run that need a Mac passed, failed, or never got one.

GitHub cancels a job for which it finds no Mac within 15 minutes. That is neither a pass nor
a failure of what the job checks, and this reports it as "not run on a Mac", with a warning.
A job that ran and failed is an error, and so is a run in which no job needs a Mac.

Usage:
    gh api --paginate --jq '.jobs[]' repos/OWNER/REPO/actions/runs/ID/jobs > jobs.jsonl
    python tools/report_macos.py jobs.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PASSED = "passed"
FAILED = "FAILED"
NOT_RUN = "not run on a Mac"
SKIPPED = "skipped"


def needs_mac(job: dict) -> bool:
    return any(label.startswith("macos") for label in job["labels"])


def result_of(job: dict) -> str:
    if job["conclusion"] == "success":
        return PASSED
    if job["conclusion"] == "skipped":
        return SKIPPED
    if job["conclusion"] in ("cancelled", "failure") and not job["runner_id"] and not job["steps"]:
        return NOT_RUN
    # Also a job that was cancelled while it ran, or is not complete.
    return FAILED


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("jobs", type=Path, help="the jobs as the API gives them, one per line")
    args = parser.parse_args()

    lines = args.jobs.read_text(encoding="utf-8").splitlines()
    jobs = [job for job in map(json.loads, lines) if needs_mac(job)]
    results = {job["name"]: result_of(job) for job in jobs}

    table = ["## On a Mac", "", "| Job | Result |", "|---|---|"]
    table += [f"| {name} | {result} |" for name, result in results.items()]
    print("\n".join(table))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write("\n".join(table) + "\n")

    for name, result in results.items():
        if result == NOT_RUN:
            print(f"::warning::{name}: {NOT_RUN}. GitHub had none to give. This is not a pass.")
        elif result == FAILED:
            print(f"::error::{name} failed on a Mac")
    if not results:
        print("::error::No job of this run needs a Mac, so this report has nothing to go by")
    return 1 if FAILED in results.values() or not results else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Deliver a source publication event and require an acknowledgement from Pages."""
from __future__ import annotations
import json
import os
import subprocess
import time
from pathlib import Path
from contract import REPO, SHA, registry, require
from discovery import ancestor, normalize_lock, public_main, read_live, read_release, validate_entry, verify_asset

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = "deploy-pages.yml"

def validate_notice(projects, slug, commit):
    require(isinstance(slug, str) and slug in projects, "unapproved notification source")
    require(isinstance(commit, str) and SHA.fullmatch(commit), "invalid notification commit")
    return projects[slug]["repository"]

def confirmed(projects, slug, commit):
    repo = validate_notice(projects, slug, commit)
    current = normalize_lock(read_live("snapshots.json"), projects).get(slug)
    return bool(current and current["storage"] == "source" and ancestor(repo, commit, current["commit"]))

def deliver(send, acknowledged, *, attempts=3, polls=12, interval=10, sleep=time.sleep):
    # Each event is a full reconciliation request, not a destructive directory write.
    # An overwritten pending run is harmless once any later run acknowledges this SHA.
    for attempt in range(attempts):
        if acknowledged():
            return
        send()
        for _ in range(polls):
            if acknowledged():
                return
            sleep(interval)
    if not acknowledged():
        raise RuntimeError("central publication not acknowledged; rerun failed notification job")

def dispatch(slug, commit, token, *, sequence=None):
    payload = {"ref": "main", "inputs": {"source": slug, "source_commit": commit}}
    if sequence is not None:payload["inputs"]["source_sequence"]=str(sequence)
    env = {**os.environ, "GH_TOKEN": token}
    # Do not use the dispatch credential for source checkout, building, or content writes.
    try:
        r = subprocess.run(
            ["gh", "api", "--method", "POST", f"repos/{REPO}/actions/workflows/{WORKFLOW}/dispatches", "--input", "-"],
            input=json.dumps(payload), text=True, capture_output=True, env=env, timeout=45,
        )
    except (OSError, subprocess.TimeoutExpired):
        print("Dispatch transport failed; retrying after receipt checks.", flush=True)
        return
    if r.returncode:
        # The API request may have reached GitHub even if its response was lost.
        print("Dispatch request was not confirmed; retrying after receipt checks.", flush=True)
    else:
        print(f"Central event submitted for {slug}@{commit[:12]}", flush=True)

def main():
    require(os.environ.get("GITHUB_REF") == "refs/heads/main", "notify requires main")
    projects = registry(ROOT / "manifests/projects.json")
    repo = os.environ["GITHUB_REPOSITORY"]
    slug = repo.rsplit("/", 1)[-1]
    commit = os.environ["GITHUB_SHA"]
    require(validate_notice(projects, slug, commit) == repo, "unapproved producer")
    release, pointer = read_release(repo)
    require(release is not None and pointer is not None, "missing published source pointer")
    entry = validate_entry(pointer, slug, projects)
    require(ancestor(repo, commit, entry["commit"]) and ancestor(repo, entry["commit"], public_main(repo)), "source pointer not on approved history")
    verify_asset(repo, release, entry)
    target = entry["commit"]
    token = os.environ.get("DOCS_EVENT_TOKEN", "")
    require(bool(token), "dispatch credential missing")
    def ack():
        try:
            return confirmed(projects, slug, target)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
            print(f"Receipt not yet readable ({type(e).__name__}); retry.", flush=True)
            return False
    deliver(lambda: dispatch(slug, target, token), ack)
    print(f"Live publication acknowledged: {slug}@{target[:12]}")

if __name__ == "__main__":
    main()

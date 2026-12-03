#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Bind the portal and validation receipt to one approved snapshot selection."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess

from contract import SHA, load_json, lockfile, registry, require, sha256

ROOT = Path(__file__).resolve().parents[1]


def central_revision():
    revision = os.environ.get("GITHUB_SHA") or subprocess.check_output(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    require(bool(SHA.fullmatch(revision)), "invalid central revision")
    return revision


def snapshot_identity(entry):
    result = {
        "slug": entry["slug"],
        "sourceCommit": entry["commit"],
        "snapshotSha256": entry["sha256"],
        "adapterSha256": entry["adapter_sha256"],
        "archiveBytes": entry["bytes"],
        "storage": entry["storage"],
    }
    if "sequence" in entry:
        result["sequence"] = entry["sequence"]
    return result


def catalog_selection(snapshots, revision):
    require(bool(SHA.fullmatch(revision)), "invalid central revision")
    return {
        "schema": 1,
        "centralRevision": revision,
        "projects": [snapshot_identity(snapshots[slug]) for slug in sorted(snapshots)],
    }


def verify_catalog_selection(path, snapshots, revision):
    require(path.is_file() and not path.is_symlink(), "missing portal snapshot selection")
    require(load_json(path) == catalog_selection(snapshots, revision),
            "portal and assembled snapshot selections differ; rebuild the portal")


def write_validation_receipt(site, snapshots, revision):
    manifest = site / "snapshots-v2.json"
    require(load_json(manifest) == {"schema": 1, "snapshots": list(snapshots.values())},
            "published manifest differs from validated selection")
    receipt = {
        **catalog_selection(snapshots, revision),
        "verifiedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "snapshotManifestSha256": sha256(manifest),
    }
    (site / "validation-receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, default=ROOT / "manifests/snapshots.json")
    args = parser.parse_args()
    projects = registry(ROOT / "manifests/projects.json")
    snapshots = lockfile(args.selection, projects)
    require(set(snapshots) == set(projects), "missing approved project snapshot")
    print(json.dumps(catalog_selection(snapshots, central_revision()), ensure_ascii=False))


if __name__ == "__main__":
    main()

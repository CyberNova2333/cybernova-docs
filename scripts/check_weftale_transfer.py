#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read-only cutover gate for moving Weftale's existing public Pages artifact channel."""
from pathlib import Path
import tempfile
from contract import registry, pages_base, WEFTALE_DEFAULT_TRANSFER, require, extract_snapshot
from discovery import live_snapshots, read_pages_pointer, fetch_pages_archive
from assemble import check_links

ROOT = Path(__file__).resolve().parents[1]

def candidate_project(project):
    require(project.get("slug") == "weftale" and project.get("transport") == "pages", "invalid source")
    target = dict(project)
    target.pop("transfer_origin", None)
    target["transfer_base"] = WEFTALE_DEFAULT_TRANSFER
    require(pages_base(target) == WEFTALE_DEFAULT_TRANSFER, "invalid candidate")
    return target

def verify_cutover(projects):
    previous = live_snapshots(projects)["weftale"]
    require(previous["storage"] == "pages", "live source is not a Pages snapshot")
    project = candidate_project(projects["weftale"])
    candidate = read_pages_pointer(project, projects)
    # Moving a transport must never itself change the accepted content or version.
    require(candidate == previous, "candidate must reproduce the exact live publication")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        archive = root / candidate["asset"]
        fetch_pages_archive(project, candidate, archive)
        extract_snapshot(archive, candidate, root / "weftale")
        require((root / "weftale/en/index.html").is_file(), "missing English entry")
        check_links(root, "weftale")
    return candidate

if __name__ == "__main__":
    entry = verify_cutover(registry(ROOT / "manifests/projects.json"))
    print("Independent Pages transfer verified:", entry["commit"], "sequence", entry["sequence"])

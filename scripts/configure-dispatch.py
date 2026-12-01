#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""One-time local credential provisioning. Never print or commit secrets."""
from __future__ import annotations
from getpass import getpass
from pathlib import Path
import argparse
import os
import subprocess
import sys
from contract import REPO, registry, require

ROOT = Path(__file__).resolve().parents[1]

def secret(repo, name, value):
    # Use the already-authenticated local GitHub CLI for encrypted Actions secret setup.
    # The secret itself is sent via stdin; never as argv or a file in the repository.
    r = subprocess.run(["gh", "secret", "set", name, "--repo", repo], input=value, text=True, capture_output=True, timeout=60)
    if r.returncode:
        raise RuntimeError(f"secret configuration failed: {repo}/{name}")
    print(f"Configured {repo}/{name}")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["app", "token"], default="app")
    parser.add_argument("--private-key-file", type=Path)
    args = parser.parse_args()
    projects = registry(ROOT / "manifests/projects.json")
    repos = [p["repository"] for p in projects.values()]
    if args.mode == "app":
        client_id = input("Dedicated GitHub App client ID: ").strip()
        require(bool(client_id) and args.private_key_file is not None, "app ID and key file required")
        private_key = args.private_key_file.read_text(encoding="utf-8")
        require("PRIVATE KEY-----" in private_key, "invalid PEM key")
        values = {"DOCS_DISPATCH_APP_CLIENT_ID": client_id, "DOCS_DISPATCH_APP_PRIVATE_KEY": private_key}
        print("Confirm the app is installed ONLY on", REPO, "with Actions: write and no contents write.")
    else:
        token = getpass("Fine-grained token (hidden): ").strip()
        require(token.startswith("github_pat_"), "use a dedicated fine-grained token, never a classic or CLI token")
        values = {"DOCS_DISPATCH_TOKEN": token}
        print("Confirm this token is restricted to", REPO, "with Actions: write and no contents write.")
    require(input("Type INSTALL to configure the approved source repositories: ").strip() == "INSTALL", "cancelled")
    for repo in repos:
        for name, value in values.items():
            secret(repo, name, value)
    print("Provisioned", len(repos), "sources. Re-run their docs workflows to deliver the first authenticated events.")

if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as e:
        sys.exit(str(e))

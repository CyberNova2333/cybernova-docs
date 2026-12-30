#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Publish verified static bytes using only the calling repository's token."""
from pathlib import Path
import argparse, json, os, subprocess, tempfile, zipfile
from contract import *
from discovery import *
from assemble import check_links

ROOT=Path(__file__).resolve().parents[1]

def gh(*args):
    subprocess.run(["gh",*args],check=True,timeout=180)

def verify_archive(folder,repo,commit):
    projects=registry(ROOT/"manifests/projects.json")
    slug=repo.rsplit("/",1)[-1]
    require(slug in projects and projects[slug]["repository"]==repo and SHA.fullmatch(commit),"unapproved producer")
    files=list(folder.iterdir());require(len(files)==1 and files[0].is_file() and not files[0].is_symlink(),"expected exactly one ZIP")
    path=files[0];size=path.stat().st_size
    require(0<size<=MAX_ARCHIVE,"snapshot exceeds archive budget")
    digest=sha256(path);require(path.name==asset_name(slug,commit,digest),"snapshot name mismatch")
    with zipfile.ZipFile(path) as z:
        info=z.getinfo("publication.json")
        require(info.file_size<=8192,"metadata too large")
        metadata=json.loads(z.read(info))
    entry={"slug":slug,"repository":repo,"commit":commit,"sha256":digest,"bytes":size,"asset":path.name,"adapter_sha256":metadata["adapter_sha256"],"storage":"source"}
    validate_entry(entry,slug,projects)
    with tempfile.TemporaryDirectory() as td:
        site=Path(td);extract_snapshot(path,entry,site/slug)
        require((site/slug/"en/index.html").is_file(),"missing English entry")
        check_links(site,slug)
    return path,entry

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--folder",type=Path,required=True);ap.add_argument("--verify-only",action="store_true");args=ap.parse_args()
    repo=os.environ["GITHUB_REPOSITORY"];commit=os.environ["GITHUB_SHA"]
    path,entry=verify_archive(args.folder,repo,commit)
    if args.verify_only:print("Snapshot verified");return
    require(os.environ["GITHUB_REF"]=="refs/heads/main" and os.environ["GITHUB_EVENT_NAME"] in {"push","workflow_dispatch"},"publish requires main push/manual invocation")
    head=public_main(repo);require(ancestor(repo,commit,head),"snapshot source no longer on main")
    release,old=read_release(repo)
    if old is not None:
        projects=registry(ROOT/"manifests/projects.json")
        try:
            old=validate_entry(old,entry["slug"],projects)
        except ValueError:
            migrated=migrate_legacy_snapshot(old,projects)
            if migrated is None or migrated["slug"]!=entry["slug"] or migrated["storage"]!="source":
                raise
            old=migrated
        status=compare_with_reanchor(repo,entry["slug"],old["commit"],commit)
        if status=="behind":print("Stale producer run; keep newer snapshot");return
        if status=="identical":
            verify_asset(repo,release,old)
            print("Commit already has an immutable snapshot");return
        require(status=="ahead","producer would diverge from existing pointer")
    if release is None:
        # No code execution or credentials from the source build job cross into this job.
        gh("release","create",SOURCE_RELEASE,"--repo",repo,"--target",commit,"--prerelease","--latest=false","--title","Documentation snapshots","--notes",json.dumps({"schema":1,"snapshot":None}))
        release,_=read_release(repo)
    # Never overwrite an existing asset. A retry may reuse the identical verified asset.
    try:
        verify_asset(repo,release,entry)
    except ValueError as e:
        if str(e)!="missing or ambiguous source asset":raise
        gh("release","upload",SOURCE_RELEASE,str(path),"--repo",repo)
        verify_asset(repo,release,entry)
    # Do not expose a pointer until the entire archive has been uploaded and verified.
    gh("release","edit",SOURCE_RELEASE,"--repo",repo,"--notes",json.dumps({"schema":1,"snapshot":entry},ensure_ascii=False))
    _,current=read_release(repo);require(current==entry,"pointer publication mismatch")
    print("Published",entry["asset"])
if __name__=="__main__":main()

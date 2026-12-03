#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Transfer only the approved compiled Weftale documentation through its public Pages origin."""
from __future__ import annotations
import argparse, json, os, shutil, tempfile, time, zipfile
from pathlib import Path
from contract import *
from discovery import *
from assemble import check_links
from notify_central import deliver, dispatch

ROOT=Path(__file__).resolve().parents[1]

def source_identity():
    projects=registry(ROOT/"manifests/projects.json")
    project=projects["weftale"]
    require(os.environ.get("GITHUB_REPOSITORY")==project["repository"],"unapproved transfer producer")
    require(os.environ.get("GITHUB_REF")=="refs/heads/main","Pages transfer requires main")
    commit=os.environ["GITHUB_SHA"]
    require(SHA.fullmatch(commit),"invalid producer commit")
    raw=os.environ["GITHUB_RUN_NUMBER"]
    require(raw.isdecimal() and 0<int(raw)<2**53,"invalid producer sequence")
    return projects,project,commit,int(raw)

def check_advance(repo, seed, prior, commit, sequence, *, private):
    require(ancestor(repo,seed,commit),"source precedes initial approved snapshot")
    require(ancestor(repo,commit,source_main(repo,private=private)),"source no longer on approved main")
    if prior is not None:
        require(sequence>prior["sequence"],"stale or repeated transfer run; start a new workflow run")
        require(ancestor(repo,prior["commit"],commit),"Pages source history diverged or went backwards")

def guard():
    projects,project,commit,sequence=source_identity()
    seed=lockfile(ROOT/"manifests/snapshots.json",projects)["weftale"]["commit"]
    prior=read_pages_pointer(project,projects,missing=True)
    check_advance(project["repository"],seed,prior,commit,sequence,private=repository_is_private(project))
    print("Pages source ancestry and transfer generation verified")

def verify_transfer(folder):
    projects,project,commit,sequence=source_identity()
    files=list(folder.iterdir())
    require(len(files)==1 and files[0].is_file() and not files[0].is_symlink(),"expected one compiled ZIP")
    path=files[0]
    require(0<path.stat().st_size<=MAX_ARCHIVE,"invalid snapshot size")
    digest=sha256(path)
    require(path.name==asset_name("weftale",commit,digest),"archive identity mismatch")
    with zipfile.ZipFile(path) as z:
        info=z.getinfo("publication.json")
        require(info.file_size<=8192,"oversized snapshot metadata")
        metadata=json.loads(z.read(info))
    entry={"slug":"weftale","repository":project["repository"],"commit":commit,"sha256":digest,"bytes":path.stat().st_size,"asset":path.name,"adapter_sha256":metadata["adapter_sha256"],"storage":"pages","sequence":sequence}
    validate_snapshot(entry,projects,source=True)
    with tempfile.TemporaryDirectory() as td:
        dest=Path(td)
        extract_snapshot(path,entry,dest/"weftale")
        require((dest/"weftale/en/index.html").is_file(),"missing English entry")
        check_links(dest,"weftale")
    return path,entry

def stage(folder, site, *, transfer_only=False):
    path,entry=verify_transfer(folder)
    if transfer_only:
        # A fresh output directory contains only a minimal entry and the verified archive.
        # Never reuse a prior site or copy arbitrary files into the public transfer channel.
        require(not site.exists() and not site.is_symlink(),"transfer-only site must be a new directory")
        site.mkdir(parents=True,exist_ok=False)
        (site/"index.html").write_text(
            '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
            '<title>Weftale 文档产物移交 / Documentation transfer</title>'
            '<h1>Weftale 文档产物移交 / Documentation transfer</h1>'
            '<p>正式文档 / Documentation: <a href="https://docs.cbnv.me/weftale/">Weftale</a></p></html>\n',
            encoding="utf-8")
        (site/".nojekyll").touch(exist_ok=False)
    else:
        require((site/"index.html").is_file() and not site.is_symlink(),"missing independently built public Pages site")
    transfer=site/"central-docs-transfer"/"v1"
    require(not transfer.parent.exists(),"reserved transfer path collision")
    transfer.mkdir(parents=True)
    shutil.copyfile(path,transfer/path.name)
    (transfer/"manifest.json").write_text(json.dumps({"schema":1,"snapshot":entry},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Staged verified documentation-only archive",entry["asset"])

def notify():
    projects,project,commit,sequence=source_identity()
    token=os.environ.get("DOCS_EVENT_TOKEN","")
    require(bool(token),"central dispatcher App credential missing")
    # A successful Pages API deployment can precede CDN propagation.
    pointer=None
    for _ in range(18):
        try:
            candidate=read_pages_pointer(project,projects,missing=True)
            if candidate is not None and candidate["sequence"]>=sequence and ancestor(project["repository"],commit,candidate["commit"]):
                pointer=candidate
                break
        except (ValueError,OSError,RuntimeError):
            pass
        time.sleep(5)
    require(pointer is not None,"published transfer not observable at approved Pages origin")
    # Check the exact archive before notifying, not just the JSON pointer.
    with tempfile.TemporaryDirectory() as td:
        fetch_pages_archive(project,pointer,Path(td)/pointer["asset"])
    def ack():
        try:
            current=live_snapshots(projects).get("weftale")
            return bool(current and current["storage"]=="pages" and current["sequence"]>=pointer["sequence"] and ancestor(project["repository"],pointer["commit"],current["commit"]))
        except (OSError,ValueError,RuntimeError):
            return False
    deliver(lambda: dispatch("weftale",pointer["commit"],token,sequence=pointer["sequence"]),ack)
    print("Central Pages acknowledged",pointer["commit"][:12],pointer["sequence"])

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    sub=ap.add_subparsers(dest="command",required=True)
    stage_parser=sub.add_parser("stage")
    stage_parser.add_argument("--folder",type=Path,required=True)
    stage_parser.add_argument("--site",type=Path,required=True)
    stage_parser.add_argument("--transfer-only",action="store_true")
    verify_parser=sub.add_parser("verify")
    verify_parser.add_argument("--folder",type=Path,required=True)
    sub.add_parser("guard");sub.add_parser("notify")
    a=ap.parse_args()
    if a.command=="stage":stage(a.folder,a.site,transfer_only=a.transfer_only)
    elif a.command=="verify":
        _,entry=verify_transfer(a.folder);print("Private documentation snapshot verified",entry["commit"])
    elif a.command=="guard":guard()
    else:notify()

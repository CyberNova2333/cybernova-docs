#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Export the approved source commit into an isolated docs-only build directory."""
import argparse, subprocess, tarfile, tempfile, json
from pathlib import Path
from contract import *
from discovery import source_main, ancestor
ROOT=Path(__file__).resolve().parents[1]

def main():
    a=argparse.ArgumentParser();a.add_argument("--checkout",type=Path,required=True);a.add_argument("--output",type=Path,required=True);a.add_argument("--repository",required=True);a.add_argument("--commit",required=True);x=a.parse_args()
    slug=x.repository.rsplit("/",1)[-1]
    projects=registry(ROOT/"manifests/projects.json")
    require(slug in projects and projects[slug]["repository"]==x.repository and SHA.fullmatch(x.commit),"unapproved producer")
    main_head = source_main(x.repository, private=repository_is_private(projects[slug]))
    require(ancestor(x.repository, x.commit, main_head), "producer is not on approved main")
    def git(*args):return subprocess.check_output(["git","-C",str(x.checkout),*args],text=True,timeout=60).strip()
    require(git("rev-parse","HEAD")==x.commit,"checkout does not match source SHA")
    require(not x.output.exists(),"output directory already exists")
    names=git("ls-tree","--name-only",x.commit).splitlines()
    paths=[n for n in names if n in {"docs-site","docs","repo-docs","schemas","LICENSES","licenses","ASSETS_LICENSES.md","README.md","README.en.md","meta.json","THIRD_PARTY_NOTICES.md","THIRD-PARTY-NOTICES.md"} or n.startswith("LICENSE")]
    if projects[slug].get("transport")=="pages":
        paths=[n for n in paths if n in {"docs-site","repo-docs","ASSETS_LICENSES.md","LICENSES","licenses"} or n.startswith("LICENSE")]
    require("docs-site" in paths and "ASSETS_LICENSES.md" in paths,"incomplete source")
    x.output.mkdir(parents=True)
    with tempfile.TemporaryFile() as f:
        subprocess.run(["git","-C",str(x.checkout),"archive",x.commit,"--",*paths],stdout=f,check=True,timeout=120)
        f.seek(0)
        with tarfile.open(fileobj=f) as t:
            members=t.getmembers()
            require(all(m.isfile() or m.isdir() for m in members),"unexpected special file or symlink")
            require(len(members)<=20000 and sum(m.size for m in members)<=300*1024*1024,"source export budget")
            t.extractall(x.output,filter="data")
    print(slug,x.commit)
if __name__=="__main__":main()

# SPDX-License-Identifier: MIT
"""Read only the latest published pointer in each approved public source repository."""
from __future__ import annotations
import json, os, subprocess, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from contract import *

SOURCE_RELEASE = "docs-snapshots"
LIVE = "https://docs.cbnv.me"
MAX_MANIFEST = 1024 * 1024

def api(path, *, missing=False):
    result = subprocess.run(["gh","api",path],capture_output=True,text=True,timeout=45)
    if result.returncode:
        if missing and "(HTTP 404)" in result.stderr:
            return None
        raise RuntimeError("GitHub API request failed: "+path+" ("+result.stderr[-250:]+")")
    require(len(result.stdout.encode())<=8*1024*1024,"API response too large")
    return json.loads(result.stdout)

def public_main(repo):
    info=api("repos/"+repo)
    require(info.get("full_name","").casefold()==repo.casefold() and info.get("private") is False and info.get("visibility")=="public","source not public: "+repo)
    require(info.get("default_branch")=="main","unexpected default branch")
    head=api("repos/"+repo+"/branches/main")["commit"]["sha"]
    require(SHA.fullmatch(head),"invalid main SHA")
    return head

def relation(repo,base,head):
    if base==head:return "identical"
    require(SHA.fullmatch(base) and SHA.fullmatch(head),"invalid comparison SHA")
    status=api(f"repos/{repo}/compare/{base}...{head}?per_page=1")["status"]
    require(status in {"ahead","behind","diverged","identical"},"invalid comparison status")
    return status

def ancestor(repo,base,head):
    return relation(repo,base,head) in {"identical","ahead"}

def read_release(repo):
    release=api(f"repos/{repo}/releases/tags/{SOURCE_RELEASE}",missing=True)
    if release is None:return None,None
    require(release.get("tag_name")==SOURCE_RELEASE and release.get("draft") is False and release.get("prerelease") is True,"unexpected source release")
    pointer=json.loads(release["body"])
    require(isinstance(pointer,dict) and set(pointer)=={"schema","snapshot"} and pointer["schema"]==1,"invalid source pointer")
    return release,pointer["snapshot"]

def validate_entry(entry,slug,projects):
    return validate_snapshot(entry,projects,expected_slug=slug,source=True)

def verify_asset(repo,release,entry):
    # Release responses may not contain every asset. Page explicitly, bounded by GitHub's release limit.
    found=[]
    for page in range(1,12):
        items=api(f"repos/{repo}/releases/{release['id']}/assets?per_page=100&page={page}")
        require(isinstance(items,list) and len(items)<=100,"invalid assets response")
        found.extend(a for a in items if a.get("name")==entry["asset"])
        if len(items)<100:break
    else:raise ValueError("source release asset limit exceeded")
    require(len(found)==1,"missing or ambiguous source asset")
    a=found[0]
    require(a.get("state")=="uploaded" and a.get("size")==entry["bytes"] and a.get("digest")=="sha256:"+entry["sha256"],"source asset metadata mismatch")
    require(a.get("uploader",{}).get("login")=="github-actions[bot]","source snapshot not uploaded by GitHub Actions")
    return a

def read_live(name,*,missing=False):
    # Fixed HTTPS origin; no authentication or redirect to a different host.
    req=Request(LIVE+"/"+name+"?run="+os.environ.get("GITHUB_RUN_ID","local")+"-"+str(time.time_ns()),headers={"Cache-Control":"no-cache","User-Agent":"CyberNova-Docs-Reconcile/1"})
    try:
        with urlopen(req,timeout=30) as r:
            require(r.status==200 and r.url.startswith(LIVE+"/"+name+"?"),"unexpected live manifest URL")
            raw=r.read(MAX_MANIFEST+1)
            require(len(raw)<=MAX_MANIFEST,"live manifest too large")
            return json.loads(raw)
    except HTTPError as e:
        if missing and e.code==404:return None
        raise

def normalize_lock(data,projects):
    require(isinstance(data,dict) and set(data)=={"schema","snapshots"} and data["schema"]==1,"invalid publication manifest")
    entries={}
    for entry in data["snapshots"]:
        item=validate_snapshot(entry,projects)
        require(item["slug"] not in entries,"duplicate snapshot")
        entries[item["slug"]]=item
    return entries

def select(previous, candidate, compare):
    """Select only an advancing source pointer; a stale pointer never replaces published bytes."""
    if candidate is None:
        require(previous["storage"]=="central","published source pointer disappeared")
        return previous
    if candidate["commit"]==previous["commit"]:
        if previous["storage"]=="source":
            require(candidate==previous,"snapshot changed for an already published commit")
            return previous
        # Bootstrap may have used a different adapter or environment; retain bootstrap until an advancing source commit.
        return previous
    rel=compare(previous["commit"],candidate["commit"])
    if rel=="ahead":return candidate
    if rel=="behind":return previous
    raise ValueError("source pointer diverges from published snapshot")

def reconcile(projects, seeds, previous):
    # Initial seed is the previously reviewed immutable bootstrap, never a fallback after newer publication.
    require(set(previous)==set(projects),"live project set differs from approved registry; explicit migration required")
    def resolve(item):
        slug,p=item
        repo=p["repository"]; head=public_main(repo)
        prior=previous[slug]
        require(ancestor(repo,prior["commit"],head),"published snapshot no longer on main: "+slug)
        release,pointer=read_release(repo)
        candidate=None
        if pointer is not None:
            candidate=validate_entry(pointer,slug,projects)
            require(ancestor(repo,candidate["commit"],head),"source snapshot not on main: "+slug)
        selected=select(prior,candidate,lambda a,b:relation(repo,a,b))
        if selected["storage"]=="source":
            require(release is not None,"source release vanished")
            verify_asset(repo,release,selected)
        else:
            require(selected==seeds[slug],"unrecognized bootstrap snapshot")
        return slug,selected
    with ThreadPoolExecutor(max_workers=4) as pool:
        out=dict(pool.map(resolve,projects.items()))
    for slug,selected in out.items():
        print(f"{slug}: {previous[slug]['commit'][:12]} -> {selected['commit'][:12]} ({selected['storage']})",flush=True)
    return out

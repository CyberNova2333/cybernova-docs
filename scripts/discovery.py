# SPDX-License-Identifier: MIT
"""Read only the latest published pointer in each approved public source repository."""
from __future__ import annotations
import json, os, subprocess, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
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

def source_main(repo, *, private=False):
    info=api("repos/"+repo)
    require(info.get("full_name","").casefold()==repo.casefold() and info.get("private") is private and info.get("visibility")==("private" if private else "public"),"unexpected source visibility: "+repo)
    require(info.get("default_branch")=="main","unexpected default branch")
    head=api("repos/"+repo+"/branches/main")["commit"]["sha"]
    require(SHA.fullmatch(head),"invalid main SHA")
    return head

def public_main(repo):
    return source_main(repo)

def relation(repo,base,head):
    if base==head:return "identical"
    require(SHA.fullmatch(base) and SHA.fullmatch(head),"invalid comparison SHA")
    status=api(f"repos/{repo}/compare/{base}...{head}?per_page=1")["status"]
    require(status in {"ahead","behind","diverged","identical"},"invalid comparison status")
    return status

def ancestor(repo,base,head):
    return relation(repo,base,head) in {"identical","ahead"}

def try_ancestor(repo,base,head):
    require(isinstance(base,str) and isinstance(head,str) and SHA.fullmatch(base) and SHA.fullmatch(head),"invalid comparison SHA")
    if base==head:return True
    res=api(f"repos/{repo}/compare/{base}...{head}?per_page=1",missing=True)
    if res is None:return False
    require(isinstance(res,dict),"invalid comparison response")
    status=res.get("status")
    require(status in {"ahead","behind","diverged","identical"},"invalid comparison status")
    return status in {"identical","ahead"}

def reanchored_ahead(repo,slug,old_commit,target_commit):
    base=HISTORY_REANCHORS.get((slug,old_commit))
    return bool(base and try_ancestor(repo,base,target_commit))

def advances_or_reanchors(repo,slug,base,head):
    if base==head:return True
    if reanchored_ahead(repo,slug,base,head):return True
    return ancestor(repo,base,head)

def compare_with_reanchor(repo,slug,old_commit,new_commit):
    if old_commit==new_commit:return "identical"
    if reanchored_ahead(repo,slug,old_commit,new_commit):return "ahead"
    return relation(repo,old_commit,new_commit)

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

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("unexpected HTTP redirect")

def read_json_url(url, *, missing=False):
    req=Request(url+"?run="+os.environ.get("GITHUB_RUN_ID","local")+"-"+str(time.time_ns()),headers={"Cache-Control":"no-cache","User-Agent":"CyberNova-Docs-Reconcile/1"})
    try:
        with build_opener(NoRedirect()).open(req,timeout=30) as r:
            require(r.status==200 and r.url==req.full_url,"unexpected manifest URL")
            raw=r.read(MAX_MANIFEST+1)
            require(len(raw)<=MAX_MANIFEST,"manifest too large")
            return json.loads(raw)
    except HTTPError as e:
        if missing and e.code==404:return None
        raise

def read_live(name,*,missing=False):
    return read_json_url(LIVE+"/"+name,missing=missing)

def live_snapshots(projects):
    data=read_live("snapshots-v2.json",missing=True)
    if data is None:data=read_live("snapshots.json")
    return normalize_lock(data,projects)

def transfer_url(project, name):
    base=pages_base(project)
    require(name=="manifest.json" or (isinstance(name,str) and name.endswith(".zip") and len(safe_path(name))==1 and re.fullmatch(r"[a-z0-9-]+\.zip",name)),"invalid transfer name")
    return base+"/"+name

def read_pages_pointer(project,projects,*,missing=False):
    data=read_json_url(transfer_url(project,"manifest.json"),missing=missing)
    if data is None:return None
    require(isinstance(data,dict) and set(data)=={"schema","snapshot"} and data["schema"]==1,"invalid Pages pointer")
    return validate_snapshot(data["snapshot"],projects,expected_slug=project["slug"],source=True)

def fetch_pages_archive(project,entry,destination):
    url=transfer_url(project,entry["asset"])
    req=Request(url,headers={"Cache-Control":"no-cache","User-Agent":"CyberNova-Docs-Reconcile/1"})
    with build_opener(NoRedirect()).open(req,timeout=60) as source,destination.open("xb") as out:
        require(source.status==200 and source.url==url,"unexpected archive response")
        remaining=entry["bytes"]
        while remaining:
            block=source.read(min(remaining,65536))
            require(bool(block),"truncated Pages snapshot")
            out.write(block);remaining-=len(block)
        require(not source.read(1),"Pages archive exceeds declared size")
    require(sha256(destination)==entry["sha256"],"Pages archive digest mismatch")

def select_pages(previous,candidate):
    if candidate is None:
        require(previous["storage"]=="central","Pages publication pointer disappeared")
        return previous
    if previous["storage"]=="central":return candidate
    require(previous["storage"]=="pages","unexpected prior storage")
    require(candidate["sequence"]>=previous["sequence"],"stale Pages publication sequence")
    if candidate["sequence"]==previous["sequence"]:
        require(candidate==previous,"Pages publication changed at same sequence")
        return previous
    return candidate

def normalize_lock(data,projects):
    require(isinstance(data,dict) and set(data)=={"schema","snapshots"} and data["schema"]==1,"invalid publication manifest")
    entries={}
    for entry in data["snapshots"]:
        try:
            item=validate_snapshot(entry,projects)
        except ValueError:
            item=migrate_legacy_snapshot(entry,projects)
            if item is None:
                raise
        require(item["slug"] not in entries,"duplicate snapshot")
        entries[item["slug"]]=item
    return entries

def select(previous, candidate, compare):
    """Select only an advancing source pointer; a stale pointer never replaces published bytes."""
    if candidate is None:
        require(previous["storage"] in {"central","pages"},"published source pointer disappeared")
        return previous
    if candidate["commit"]==previous["commit"]:
        if previous["storage"]=="source":
            require(candidate==previous,"snapshot changed for an already published commit")
            return previous
        if previous["storage"]=="pages":
            return candidate
        # Bootstrap may have used a different adapter or environment; retain bootstrap until an advancing source commit.
        return previous
    rel=compare(previous["commit"],candidate["commit"])
    if rel=="ahead":return candidate
    if rel=="behind":return previous
    raise ValueError("source pointer diverges from published snapshot")

def reconcile(projects, seeds, previous):
    # Initial seed is the previously reviewed immutable bootstrap, never a fallback after newer publication.
    missing=set(projects)-set(previous)
    require(set(previous)<=set(projects) and all((projects[s].get("transport")=="pages" and s in seeds) or (projects[s].get("public") is True and projects[s].get("transport")!="pages") for s in missing),"live project set differs from approved registry; explicit migration required")
    def resolve(item):
        slug,p=item
        repo=p["repository"]
        prior=previous.get(slug,seeds.get(slug))
        if p.get("transport")=="pages":
            candidate=read_pages_pointer(p,projects,missing=prior["storage"]=="central")
            return slug,select_pages(prior,candidate)
        head=public_main(repo)
        if prior is None:
            release,pointer=read_release(repo)
            require(release is not None and pointer is not None,"missing initial published snapshot for new public project: "+slug)
            candidate=validate_entry(pointer,slug,projects)
            require(ancestor(repo,candidate["commit"],head),"source snapshot not on main: "+slug)
            verify_asset(repo,release,candidate)
            return slug,candidate
        require(advances_or_reanchors(repo,slug,prior["commit"],head),"published snapshot no longer on main: "+slug)
        release,pointer=read_release(repo)
        candidate=None
        if pointer is not None:
            candidate=validate_entry(pointer,slug,projects)
            require(candidate["commit"]==prior["commit"] or ancestor(repo,candidate["commit"],head),"source snapshot not on main: "+slug)
        selected=select(prior,candidate,lambda a,b:compare_with_reanchor(repo,slug,a,b))
        if selected["storage"]=="source":
            require(release is not None,"source release vanished")
            verify_asset(repo,release,selected)
        elif selected["storage"]=="pages":
            require(slug=="weftale" and selected==prior,"unexpected legacy pages snapshot")
        else:
            require(selected==seeds[slug],"unrecognized bootstrap snapshot")
        return slug,selected
    with ThreadPoolExecutor(max_workers=4) as pool:
        out=dict(pool.map(resolve,projects.items()))
    for slug,selected in out.items():
        prior_entry=previous.get(slug) or seeds.get(slug)
        prev_commit=prior_entry["commit"][:12] if prior_entry else "new"
        print(f"{slug}: {prev_commit} -> {selected['commit'][:12]} ({selected['storage']})",flush=True)
    return out

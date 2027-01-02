# SPDX-License-Identifier: MIT
"""Versioned, bounded static documentation snapshot contract."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import unicodedata
import zipfile

REPO = "CyberNova2333/cybernova-docs"
RELEASE_TAG = "docs-snapshots"
MAX_ARCHIVE = 100 * 1024 * 1024
MAX_PROJECT_BYTES = 128 * 1024 * 1024
MAX_SITE_BYTES = 750 * 1024 * 1024
MAX_PROJECT_FILES = 6000
MAX_SITE_FILES = 40000
MAX_FILE = 25 * 1024 * 1024
SLUG = re.compile(r"[a-z0-9_]+(?:-[a-z0-9_]+)*\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
# Approved one-time repository slug migrations (old -> current). Only used to
# recognize snapshots published before a rename while the source re-publishes
# under its current slug; never approves a new upload under the old slug.
SLUG_MIGRATIONS = {"astrbot-resource-monitor": "astrbot_plugin_resource_watch"}
# Approved one-time repository history re-anchors ((slug, old_commit) -> new_root_commit).
# Only permits transitioning a published snapshot from an exact legacy commit onto an
# approved rewritten lineage rooted at new_root_commit (e.g., splitting an initial single
# commit into atomic commits). Inert once publication advances past old_commit.
HISTORY_REANCHORS = {
    ("starweave", "320c67288b1ca2d4510a8165eb5f84a3265b9ef2"): "a19dbca98377a5462bb112c2f41b6935c9b9bcb3",
    ("starweave", "795a7fef7e07acf98fecdd59429c29f0df16edd3"): "26e8c10b6dfca85524bd89a1d97b2ea4ea221c65",
    ("embedded-anti-claude-script", "65ab44bb60ea1329c300587cdc19eb4ad737e1f3"): "b09d0b0f7b6f76c3bcb4cdd0146a1fe480d1d3bd",
}
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
RESERVED = {"en", "assets", "licenses", "api", "index", "404"}
STATIC = {".html",".css",".js",".mjs",".json",".svg",".png",".jpg",".jpeg",".webp",".avif",".gif",".ico",".woff",".woff2",".ttf",".otf",".txt",".xml",".webmanifest",".wasm",".pdf"}
BLOCK = {"cname",".nojekyll","_headers","_redirects","service-worker.js","serviceworker.js","sw.js"}

def require(ok, message):
    if not ok: raise ValueError(message)

def load_json(path):
    def unique(pairs):
        result = {}
        for k,v in pairs:
            require(k not in result, f"duplicate JSON key: {k}")
            result[k] = v
        return result
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)

def sha256(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def asset_name(slug, commit, digest):
    return f"{slug}-{commit}-{digest}.zip"

def check_slug(s):
    require(isinstance(s,str) and SLUG.fullmatch(s) and s not in RESERVED,"invalid/reserved project slug")
    return s

def safe_path(name):
    require(isinstance(name,str) and 0 < len(name) <= 512 and "\\" not in name and ":" not in name and not name.startswith("/"), "invalid archive path")
    require(unicodedata.normalize("NFC",name)==name and not any(ord(c)<32 or ord(c)==127 for c in name),"unsafe path encoding")
    parts = name.split("/")
    require(all(p and p not in (".","..") and not p.startswith(".") and not p.endswith((" ",".")) for p in parts),"unsafe path component")
    require(not any(re.fullmatch(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", p, re.I) for p in parts),"reserved path")
    return parts

def static_path(name):
    parts=safe_path(name)
    require(all(p.casefold() not in BLOCK for p in parts),"forbidden site-control or service-worker file")
    require(PurePosixPath(name).suffix.lower() in STATIC,"non-static or source file")
    return parts

# This is an explicit alternate transport, not a generic URL allowlist.
WEFTALE_LEGACY_TRANSFER = "https://weftale.cbnv.me/central-docs-transfer/v1"
WEFTALE_DEFAULT_TRANSFER = "https://cybernova2333.github.io/weftale/central-docs-transfer/v1"

def pages_base(project):
    require(project.get("transport")=="pages","unexpected Pages transport")
    if "transfer_base" in project:
        require("transfer_origin" not in project and project["transfer_base"]==WEFTALE_DEFAULT_TRANSFER,"unapproved Pages transfer base")
        return WEFTALE_DEFAULT_TRANSFER
    require(project.get("transfer_origin")=="https://weftale.cbnv.me","unapproved Pages origin")
    return WEFTALE_LEGACY_TRANSFER

def repository_is_private(project):
    """Expected GitHub API visibility, independent of the approved archive format."""
    if "repository_visibility" not in project:
        return not project["public"]
    require(project["slug"] == "weftale" and project["public"] is False and project.get("transport") == "pages",
            "repository_visibility is reserved for the approved Weftale Pages transfer")
    visibility = project["repository_visibility"]
    require(visibility in ("private", "public"), "invalid repository_visibility")
    return visibility == "private"

def registry(path):
    data=load_json(path)
    require(set(data)=={"schema","projects"} and data["schema"]==1 and isinstance(data["projects"],list),"invalid registry")
    result={}
    for p in data["projects"]:
        fields={"slug","repository","name","summary","category","public"}
        presentation={"demoUrl","demoMode","demoLabel"}
        source_fields=set(p)-presentation-{"repository_visibility"}
        require(source_fields in (fields,fields|{"transport","transfer_origin"},fields|{"transport","transfer_base"}),"invalid project fields")
        s=check_slug(p["slug"]);require(s not in result,"duplicate slug")
        require(p["repository"]==f"CyberNova2333/{s}","repository mismatch")
        if set(p)&presentation:
            require(p.get("demoMode") in {"native","playground","sandbox"} and p.get("demoUrl")==f"https://{s}.cbnv.me/","invalid experience entry")
            if "demoLabel" in p:
                label=p["demoLabel"]
                require(isinstance(label,dict) and set(label)=={"zh","en"} and all(isinstance(v,str) and 0<len(v)<=100 for v in label.values()),"invalid experience label")
        if p["public"] is True:
            require(source_fields==fields,"public source transport mismatch")
        else:
            require(p["public"] is False and s=="weftale" and p.get("transport")=="pages","unapproved restricted source transport")
            pages_base(p)
        repository_is_private(p)
        for k in ("name","summary"):
            require(set(p[k])=={"zh","en"} and all(isinstance(v,str) and 0<len(v)<=400 for v in p[k].values()),"invalid translation")
        require(p["category"] in {"development","media","infrastructure","systems"},"invalid category")
        result[s]=p
    return result

def validate_snapshot(entry, projects, *, expected_slug=None, source=False):
    require(isinstance(entry,dict),"invalid snapshot object")
    p=dict(entry)
    fields={"slug","repository","commit","sha256","asset","bytes","adapter_sha256"}
    require(set(p) in (fields,fields|{"storage"},fields|{"storage","sequence"}),"invalid snapshot fields")
    p.setdefault("storage","central")
    s=check_slug(p["slug"])
    require(s in projects and (expected_slug is None or s==expected_slug),"unapproved snapshot")
    require(p["repository"]==projects[s]["repository"],"repository mismatch")
    private=projects[s].get("transport")=="pages"
    allowed={"central","pages"} if private else ({"central","source","pages"} if s=="weftale" else {"central","source"})
    require(p["storage"] in allowed and (not source or p["storage"]==("pages" if private else "source")),"invalid storage")
    if p["storage"]=="pages":
        require(type(p.get("sequence")) is int and 0<p["sequence"]<2**53,"invalid Pages sequence")
    else:
        require("sequence" not in p,"unexpected sequence")
    require(isinstance(p["commit"],str) and SHA.fullmatch(p["commit"]),"invalid commit")
    require(isinstance(p["sha256"],str) and DIGEST.fullmatch(p["sha256"]),"invalid digest")
    require(isinstance(p["adapter_sha256"],str) and DIGEST.fullmatch(p["adapter_sha256"]),"invalid build adapter digest")
    require(p["asset"]==asset_name(s,p["commit"],p["sha256"]),"asset name not content-addressed")
    require(type(p["bytes"]) is int and 0<p["bytes"]<=MAX_ARCHIVE,"invalid archive size")
    return p

def migrate_legacy_snapshot(entry, projects):
    """Validate a snapshot published under an approved legacy slug and return
    the equivalent entry under the current slug (same commit/digest/storage)."""
    if not isinstance(entry, dict):
        return None
    old = entry.get("slug")
    new = SLUG_MIGRATIONS.get(old)
    if new is None or new not in projects:
        return None
    target = projects[new]
    legacy_project = {**target, "slug": old, "repository": "CyberNova2333/" + old}
    raw = validate_snapshot(entry, {old: legacy_project})
    converted = {
        **raw,
        "slug": new,
        "repository": target["repository"],
        "asset": asset_name(new, raw["commit"], raw["sha256"]),
    }
    validate_snapshot(converted, projects)
    return converted


def lockfile(path, projects):
    data=load_json(path)
    require(set(data)=={"schema","snapshots"} and data["schema"]==1 and isinstance(data["snapshots"],list),"invalid lock")
    out={}
    for raw in data["snapshots"]:
        p=validate_snapshot(raw,projects);s=p["slug"]
        require(s not in out,"duplicate snapshot")
        out[s]=p
    return out

def extract_snapshot(archive, entry, destination):
    require(archive.is_file() and not archive.is_symlink(),"missing or unsafe snapshot")
    require(archive.stat().st_size==entry["bytes"] and sha256(archive)==entry["sha256"],"snapshot digest/size mismatch")
    destination.mkdir(parents=True,exist_ok=False)
    seen=set();total=0;count=0
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist()
        require(0<len(infos)<=MAX_PROJECT_FILES+1,"archive file count exceeded")
        for info in infos:
            name=info.filename
            parts=safe_path(name)
            key=name.casefold()
            require(key not in seen,"duplicate archive path")
            seen.add(key)
            mode=(info.external_attr>>16)&0xffff
            require(not info.is_dir() and stat.S_IFMT(mode) in (0,stat.S_IFREG) and not (info.flag_bits&1),"not a regular unencrypted file")
            require(info.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED),"unsupported compression")
            require(0<=info.file_size<=MAX_FILE,"individual file budget exceeded")
            total+=info.file_size; require(total<=MAX_PROJECT_BYTES,"expanded archive exceeds budget")
            if name=="publication.json":
                require(info.file_size<=8192,"oversized publication metadata")
                continue
            require(parts[0]=="site" and len(parts)>1,"unexpected archive member")
            static_path("/".join(parts[1:]))
        require("publication.json" in seen,"missing publication metadata")
        metadata=json.loads(z.read("publication.json"))
        expected={"schema":1,"slug":entry["slug"],"repository":entry["repository"],"commit":entry["commit"],"base":f"/{entry['slug']}/","documentation_license":"CC-BY-SA-4.0","software_and_assets":"retain-original-licenses","adapter_sha256":entry["adapter_sha256"]}
        require(metadata==expected,"snapshot provenance or license mismatch")
        for info in infos:
            if info.filename=="publication.json":continue
            rel=info.filename[len("site/"):]
            target=destination.joinpath(*static_path(rel))
            target.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as source, target.open("xb") as out:
                remaining=info.file_size
                while remaining:
                    b=source.read(min(remaining,65536))
                    require(bool(b),"truncated member")
                    out.write(b);remaining-=len(b)
                require(not source.read(1),"member exceeds declared size")
            count+=1
    for f in ("index.html","licenses/index.html","licenses/CC-BY-SA-4.0.txt","licenses/ASSETS_LICENSES.txt","licenses/build-adaptation.json"):
        require((destination/f).is_file(),f"required file missing: {f}")
    adaptation=load_json(destination/"licenses/build-adaptation.json")
    require(adaptation.get("adapter_sha256")==entry["adapter_sha256"] and adaptation.get("slug")==entry["slug"] and adaptation.get("commit")==entry["commit"],"build adaptation record mismatch")
    return count,total

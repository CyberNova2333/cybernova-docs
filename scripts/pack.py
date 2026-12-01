#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Package a maintainer-approved, independently built public documentation snapshot."""
from pathlib import Path
import argparse,html,json,os,re,shutil,stat,tempfile,zipfile
from contract import *

ROOT=Path(__file__).resolve().parents[1]
NOTICE_PATTERN=re.compile(r"^(?:licen[cs]e|copying|notice|copyright)(?:[._-].*)?$",re.I)
def copy_notice(source,target):
    require(source.is_file() and not source.is_symlink(),"unsafe license notice")
    require(source.stat().st_size<=2*1024*1024,"notice too large")
    target.parent.mkdir(parents=True,exist_ok=True)
    require(not target.exists(),"duplicate notice destination")
    shutil.copyfile(source,target)

def dependency_notices(docs_root,dest):
    # Preserve license notices of installed build dependencies, including potentially bundled runtime modules.
    # This is a conservative inventory, not an assertion that every dependency is distributed.
    node=docs_root/"node_modules/.pnpm"
    require(node.is_dir(),"pnpm dependency inventory missing")
    seen=set();packages=[]
    for container in sorted(node.iterdir()):
        modules=container/"node_modules"
        if not modules.is_dir():continue
        for p in sorted(modules.iterdir()):
            candidates=sorted(p.iterdir()) if p.name.startswith("@") and p.is_dir() and not p.is_symlink() else [p]
            for package in candidates:
                if package.is_symlink() or not package.is_dir() or not (package/"package.json").is_file():continue
                data=load_json(package/"package.json");name=data.get("name");version=data.get("version")
                if not isinstance(name,str) or not isinstance(version,str):continue
                ident=name+"@"+version
                if ident in seen:continue
                seen.add(ident)
                folder=re.sub(r"[^A-Za-z0-9._-]","_",ident)
                notices=[]
                for f in sorted(package.iterdir()):
                    if f.is_file() and not f.is_symlink() and NOTICE_PATTERN.fullmatch(f.name):
                        target=dest/"dependencies"/folder/(f.name+".txt")
                        copy_notice(f,target);notices.append(target.relative_to(dest).as_posix())
                packages.append({"package":name,"version":version,"declared_license":data.get("license"),"notices":notices})
    (dest/"dependencies.json").write_text(json.dumps(packages,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def build_notices(source,site,entry):
    dest=site/"licenses"
    require(not dest.exists(),"licenses/ reserved for publication notices")
    dest.mkdir()
    copy_notice(ROOT/"LICENSES/CC-BY-SA-4.0.txt",dest/"CC-BY-SA-4.0.txt")
    # For private sources publish the documentation-scoped notice only, never the full internal inventory.
    if registry(ROOT/"manifests/projects.json")[entry["slug"]].get("transport")=="pages":
        inventory=(source/"ASSETS_LICENSES.md").read_text(encoding="utf-8")
        start=inventory.index("### 文档独立许可记录 / Documentation licensing record")
        section=inventory[start:].split("\n---",1)[0]
        require("CC BY-SA 4.0" in section and len(section)<6000,"missing documentation grant")
        notice="Weftale · 织叙 — documentation publication notices / 文档发布许可清单\n\nCopyright © CyberNova and respective rights holders.\n\n"+section+"\n\nOnly the public documentation build is included. Original project/theme software and marks retain their applicable AGPLv3 license and additional terms; fonts, Anime.js and installed build dependencies retain their original licenses. See the site's project/license page, the accompanying license texts and dependency notices. The private application repository and non-documentation source are not included.\n"
        (dest/"ASSETS_LICENSES.txt").write_text(notice,encoding="utf-8")
    else:
        copy_notice(source/"ASSETS_LICENSES.md",dest/"ASSETS_LICENSES.txt")
    copy_notice(source/".central-docs-build.json",dest/"build-adaptation.json")
    for p in sorted(source.iterdir()):
        if p.is_file() and (NOTICE_PATTERN.fullmatch(p.name) or p.name.startswith("LICENSE-ADDITIONAL_TERMS") or p.name in {"THIRD_PARTY_NOTICES.md","THIRD-PARTY-NOTICES.md"}):
            copy_notice(p,dest/"source"/(p.name+".txt"))
    for directory in (source/"LICENSES",source/"licenses",source/"docs-site/.vitepress/theme"):
        if not directory.is_dir():continue
        for p in sorted(directory.rglob("*")):
            if p.is_file() and NOTICE_PATTERN.fullmatch(p.name):
                rel=p.relative_to(source)
                # Preserve notice identity while avoiding hidden source-tree path components.
                rel=Path(*(part.removeprefix(".") if part.startswith(".") else part for part in rel.parts))
                copy_notice(p,dest/"source"/Path(str(rel)+".txt"))
    dependency_notices(source/"docs-site",dest)
    files="".join(f'<li><a href="{html.escape(p.relative_to(dest).as_posix(),quote=True)}">{html.escape(p.relative_to(dest).as_posix())}</a></li>' for p in sorted(dest.rglob("*.txt")))
    url=f"https://github.com/{entry['repository']}/tree/{entry['commit']}"
    (dest/"index.html").write_text(f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>许可与来源 / Licensing</title><style>body{{font:16px/1.6 system-ui;max-width:900px;margin:40px auto;padding:0 20px}}a{{overflow-wrap:anywhere}}</style><h1>许可与来源 / Licensing &amp; provenance</h1><p>Copyright © CyberNova and the respective rights holders.</p><p>经权利人另行授权的原创文档表达 / Authorized original documentation: <a href="CC-BY-SA-4.0.txt">CC BY-SA 4.0</a>。原有授权保持有效。Software, code examples, fonts, logos and third-party materials retain their original licenses. No existing grants are revoked.</p><p>来源提交 / Source: <a href="{url}">{entry["commit"]}</a>。文档源码及对应软件源码在来源仓库维护。Compiled documentation; source remains in the source repository. Build-time path adaptations: <a href="build-adaptation.json">record</a>; adapter implementation: <a href="https://github.com/CyberNova2333/cybernova-docs/blob/main/scripts/prepare.py">source</a>.</p><p><a href="ASSETS_LICENSES.txt">来源许可清单 / Source license inventory</a> · <a href="dependencies.json">构建依赖许可记录 / Build dependency notices</a></p><p>下列通知含已安装的构建依赖，不表示每一项均被打包。This conservative notice collection includes installed build dependencies; not all are necessarily distributed.</p><ul>{files}</ul><p><a href="/{entry["slug"]}/">返回文档 / Back to docs</a></p></html>',encoding="utf-8")
    # Outside VitePress hydration root; retained on client-side navigation. No project source edits.
    link=f'<link rel="license" href="/{entry["slug"]}/licenses/CC-BY-SA-4.0.txt"><link rel="stylesheet" href="/{entry["slug"]}/licenses/publication.css">'
    footer=f'<footer class="central-docs-license" lang="en"><a href="/{entry["slug"]}/licenses/">许可与来源 / Licensing &amp; source</a> · <a href="/">CyberNova Docs</a></footer>'
    (dest/"publication.css").write_text(".central-docs-license{position:relative;text-align:center;font:12px/1.6 system-ui;padding:12px;color:inherit;border-top:1px solid var(--vp-c-divider,#ddd)}.central-docs-license a{color:inherit;text-decoration:underline}\n",encoding="utf-8")
    for p in site.rglob("*.html"):
        if p.is_relative_to(dest):continue
        s=p.read_text(encoding="utf-8")
        if 'id="app"' in s and "</head>" in s and "</body>" in s:
            p.write_text(s.replace("</head>",link+"</head>",1).replace("</body>",footer+"</body>",1),encoding="utf-8")
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--slug",required=True);ap.add_argument("--commit",required=True);ap.add_argument("--source",type=Path,required=True);ap.add_argument("--out",type=Path,required=True);a=ap.parse_args()
    approved=registry(ROOT/"manifests/projects.json");s=check_slug(a.slug);require(s in approved and SHA.fullmatch(a.commit),"source not approved or commit invalid")
    src=a.source.resolve();dist=src/"docs-site/.vitepress/dist";require(dist.is_dir() and not dist.is_symlink(),"missing compiled site")
    adaptation=load_json(src/".central-docs-build.json")
    require(adaptation["slug"]==s and adaptation["commit"]==a.commit and adaptation["adapter_sha256"]==sha256(ROOT/"scripts/prepare.py"),"build preparation record mismatch")
    allowed_changes={"docs-site/.vitepress/theme/components/ApiExplorer.vue","docs-site/.vitepress/config.mts","docs-site/.vitepress/theme/i18n.ts"}
    final_changes={}
    require(isinstance(adaptation["changes"],list) and len(adaptation["changes"])<=8,"invalid build changes")
    for change in adaptation["changes"]:
        require(isinstance(change,dict) and set(change)=={"path","before","after","reason"},"invalid build change")
        require(change["path"] in allowed_changes and DIGEST.fullmatch(change["before"]) and DIGEST.fullmatch(change["after"]),"unapproved build change")
        if change["path"] in final_changes:
            require(change["before"]==final_changes[change["path"]],"noncontiguous build change record")
        final_changes[change["path"]]=change["after"]
    for path,digest in final_changes.items():
        file=src/path
        require(file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(src) and sha256(file)==digest,"prepared file changed")
    entry={"schema":1,"slug":s,"repository":approved[s]["repository"],"commit":a.commit,"base":f"/{s}/","documentation_license":"CC-BY-SA-4.0","software_and_assets":"retain-original-licenses","adapter_sha256":adaptation["adapter_sha256"]}
    a.out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pack-",dir=a.out) as td:
        td=Path(td);site=td/"site";site.mkdir()
        for p in sorted(dist.rglob("*")):
            require(not p.is_symlink(),"symlink in build")
            if p.is_dir():continue
            rel=p.relative_to(dist).as_posix()
            if rel in ("CNAME",".nojekyll"):continue
            parts=static_path(rel)
            require(p.is_file() and p.stat().st_size<=MAX_FILE,"invalid static file")
            target=site.joinpath(*parts);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
        require((site/"index.html").is_file(),"missing index")
        build_notices(src,site,entry)
        temp=td/"snapshot.zip"
        with zipfile.ZipFile(temp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            def write(name,data):
                info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.create_system=3;info.external_attr=(stat.S_IFREG|0o644)<<16
                z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
            write("publication.json",(json.dumps(entry,sort_keys=True)+"\n").encode())
            for p in sorted(site.rglob("*")):
                if p.is_file():write("site/"+p.relative_to(site).as_posix(),p.read_bytes())
        digest=sha256(temp);name=asset_name(s,a.commit,digest)
        lock={"slug":s,"repository":entry["repository"],"commit":a.commit,"sha256":digest,"asset":name,"bytes":temp.stat().st_size,"adapter_sha256":entry["adapter_sha256"]}
        require(lock["bytes"]<=MAX_ARCHIVE,"compressed budget exceeded")
        extract_snapshot(temp,lock,td/"verified")
        final=a.out/name
        if final.exists():require(sha256(final)==digest,"immutable snapshot name collision")
        else:os.replace(temp,final)
        print(json.dumps(lock,ensure_ascii=False))
if __name__=="__main__":
    try:main()
    except (ValueError,OSError,zipfile.BadZipFile) as e:raise SystemExit(f"Packaging blocked: {e}")

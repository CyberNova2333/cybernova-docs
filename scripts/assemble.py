#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
from pathlib import Path
import argparse, html, json, os, shutil, subprocess, sys, tempfile
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote
from contract import *
from anti_claude import install_site_guard
from publication import verify_catalog_selection, write_validation_receipt

ROOT=Path(__file__).resolve().parents[1]
def escape(value): return html.escape(str(value),quote=True)

def get_asset(entry,cache,offline):
    cache.mkdir(parents=True,exist_ok=True)
    final=cache/entry["asset"]
    if final.is_file() and not final.is_symlink() and final.stat().st_size==entry["bytes"] and sha256(final)==entry["sha256"]:return final
    require(not offline,"snapshot missing or corrupt in offline cache: "+entry["slug"])
    require(not final.exists() and not final.is_symlink(),"refuse replacing invalid existing asset")
    # Exact content-addressed name, fixed repository, read-only credential. No project code runs.
    with tempfile.TemporaryDirectory(dir=cache) as td:
        f=Path(td)/entry["asset"]
        if entry.get("storage")=="pages":
            from discovery import fetch_pages_archive
            project=registry(ROOT/"manifests/projects.json")[entry["slug"]]
            if project.get("transport")!="pages":
                require(entry["slug"]=="weftale","unexpected legacy pages archive")
                project={**project,"transport":"pages","transfer_origin":"https://weftale.cbnv.me"}
            fetch_pages_archive(project,entry,f)
        else:
            subprocess.run(["gh","release","download",RELEASE_TAG,"--repo",entry["repository"] if entry.get("storage")=="source" else REPO,"--pattern",entry["asset"],"--dir",td],check=True,timeout=120)
        require(f.is_file() and not f.is_symlink() and f.stat().st_size==entry["bytes"] and sha256(f)==entry["sha256"],"download integrity failure")
        os.replace(f,final)
    return final

class Refs(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.refs=[]
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if v and (k in ("href","src") and tag in ("a","link","script","img","iframe","source","video","audio")):self.refs.append((tag,k,v))

def check_links(root,slug):
    # Check absolute same-origin paths: cross-project/root paths are never valid project assets.
    # Extensionless VitePress links may resolve to .html or index.html.
    errors=[]
    for page in (root/slug).rglob("*.html"):
        parser=Refs();parser.feed(page.read_text(encoding="utf-8"))
        for tag,key,raw in parser.refs:
            u=urlsplit(raw)
            if u.scheme or u.netloc or not u.path.startswith("/"):continue
            path=unquote(u.path)
            if not path.startswith("/"+slug+"/"):
                if tag=="a" and path=="/": continue
                errors.append((str(page.relative_to(root)),raw,"outside project prefix"));continue
            dest=root/path.lstrip("/")
            if not dest.resolve().is_relative_to((root/slug).resolve()):
                errors.append((str(page.relative_to(root)),raw,"unsafe path"));continue
            if not (dest.is_file() or (dest/"index.html").is_file() or Path(str(dest)+".html").is_file()):
                errors.append((str(page.relative_to(root)),raw,"missing static target"))
    require(not errors,f"invalid root-relative paths: {errors[:8]}")

def main():
    a=argparse.ArgumentParser();a.add_argument("--offline",action="store_true");a.add_argument("--validate-only",action="store_true");a.add_argument("--cache",type=Path,default=ROOT/".build/cache");a.add_argument("--reconcile",action="store_true");a.add_argument("--force",action="store_true");a.add_argument("--plan-only",action="store_true");a.add_argument("--selection",type=Path);args=a.parse_args()
    projects=registry(ROOT/"manifests/projects.json")
    seeds=lockfile(ROOT/"manifests/snapshots.json",projects)
    snapshots=lockfile(args.selection,projects) if args.selection else seeds
    require(not args.plan_only or args.reconcile,"plan requires reconciliation")
    require(not args.selection or not args.reconcile,"selection and reconciliation are mutually exclusive")
    revision=os.environ.get("GITHUB_SHA") or subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()
    if args.reconcile:
        require(not args.offline and not args.validate_only,"reconcile requires network")
        from discovery import live_snapshots, read_live, reconcile, public_main
        if os.environ.get("GITHUB_ACTIONS")=="true" and public_main(REPO)!=revision:
            if os.environ.get("GITHUB_OUTPUT"):
                with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("changed=false\n")
            print("Superseded central revision; skip")
            return
        previous=live_snapshots(projects)
        snapshots=reconcile(projects,seeds,previous)
        event_slug=os.environ.get("DOCS_EVENT_SOURCE","")
        event_commit=os.environ.get("DOCS_EVENT_COMMIT","")
        event_sequence=os.environ.get("DOCS_EVENT_SEQUENCE","")
        if event_slug or event_commit or event_sequence:
            from notify_central import validate_notice
            from discovery import ancestor
            repo=validate_notice(projects,event_slug,event_commit)
            chosen=snapshots[event_slug]
            if projects[event_slug].get("transport")=="pages":
                require(event_sequence.isdecimal() and len(event_sequence)<=16,"missing or invalid Pages event sequence")
                seq=int(event_sequence)
                require(chosen["storage"]=="pages" and chosen["sequence"]>=seq and (chosen["sequence"]!=seq or chosen["commit"]==event_commit),"publication plan has not observed the notified Pages snapshot")
            else:
                require(not event_sequence and chosen["storage"]=="source" and ancestor(repo,event_commit,chosen["commit"]),
                        "publication plan has not observed the notified source commit")
        live=read_live("publication-info.json",missing=True)
        changed=args.force or snapshots!=previous or not live or live.get("revision")!=revision
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("changed="+str(changed).lower()+"\n")
        if not changed:
            print("No publication changes")
            return
        if args.plan_only:
            plan=ROOT/".build/selection.json"
            plan.parent.mkdir(parents=True,exist_ok=True)
            plan.write_text(json.dumps({"schema":1,"snapshots":list(snapshots.values())},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            print("Publication plan prepared")
            return
    if args.validate_only:
        print(f"Registry: {len(projects)} projects, {len(snapshots)} locked snapshots");return
    require(snapshots,"refuse empty publication")
    require(set(snapshots)==set(projects),"missing approved project snapshot")
    build=ROOT/".build";build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="assemble-",dir=build) as td:
        site=Path(td)/"site"
        portal=ROOT/"portal/.vitepress/dist"
        require((portal/"index.html").is_file() and (portal/"en/index.html").is_file(),"build the shared-theme portal first")
        verify_catalog_selection(portal/"catalog-selection.json", snapshots, revision)
        for p in portal.rglob("*"):
            require(not p.is_symlink(),"symlink in portal output")
        shutil.copytree(portal,site)
        require(not any((site/slug).exists() for slug in projects),"portal/project directory collision")
        count=0;size=0
        for slug,e in snapshots.items():
            n,b=extract_snapshot(get_asset(e,args.cache,args.offline),e,site/slug);count+=n;size+=b
            require(count<=MAX_SITE_FILES and size<=MAX_SITE_BYTES,"aggregate site exceeds budget")
            require((site/slug/"en/index.html").is_file(),"missing English entry")
            check_links(site,slug)
            print(f"{slug}: {n} files, {b} bytes",flush=True)
        (site/"licenses").mkdir(exist_ok=False)
        # Original theme is not relicensed MIT. Preserve its source license and bundled notices.
        theme_notices=site/"licenses/shared-theme";theme_notices.mkdir()
        for file in sorted((ROOT/"LICENSES/shared-theme").iterdir()):
            shutil.copyfile(file,theme_notices/(file.name+".txt"))
        for file in sorted((ROOT/"portal/.vitepress/theme/fonts").glob("*LICENSE*.txt")):
            shutil.copyfile(file,theme_notices/file.name)
        from pack import dependency_notices
        dependency_notices(ROOT/"portal",theme_notices)
        anime=ROOT/"portal/.vitepress/theme/vendor/animejs/LICENSE.md"
        shutil.copyfile(anime,theme_notices/"AnimeJS-LICENSE.txt")
        for f in ("CC-BY-SA-4.0.txt","MIT.txt"):shutil.copyfile(ROOT/"LICENSES"/f,site/"licenses"/f)
        listing="".join(f'<li><a href="/{s}/licenses/">{escape(projects[s]["name"]["zh"])}</a> — <a href="https://github.com/{escape(e["repository"])}/tree/{e["commit"]}"><code>{e["commit"][:12]}</code></a></li>' for s,e in snapshots.items())
        (site/"licenses/index.html").write_text(f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>许可与来源 / Licensing</title><style>body{{font:16px/1.7 system-ui;max-width:900px;margin:40px auto;padding:0 20px}}</style><main><p><a href="/">CyberNova Docs</a></p><h1>许可与来源 / Licensing &amp; provenance</h1><p>原创文档内容 / Original documentation: <a href="CC-BY-SA-4.0.txt">CC BY-SA 4.0</a>. 中央原创软件 / Original infrastructure: <a href="MIT.txt">MIT</a>.</p><p>各来源项目软件、第三方资产与标识保留原许可。 Project software, assets and identifiers retain their original licenses.</p><p>Shared VitePress theme: <a href="shared-theme/SOURCE.md.txt">source and licensing</a> · <a href="shared-theme/LICENSE.txt">AGPLv3</a> · <a href="shared-theme/dependencies.json">dependency notices</a> · <a href="https://github.com/CyberNova2333/cybernova-docs">corresponding source</a>.</p><ul>{listing}</ul></main></html>',encoding="utf-8")
        (site/"CNAME").write_text("docs.cbnv.me\n",encoding="ascii")
        (site/".nojekyll").touch()
        (site/"robots.txt").write_text(
            "User-agent: ClaudeBot\nDisallow: /\n\n"
            "User-agent: Claude-SearchBot\nDisallow: /\n\n"
            "User-agent: Claude-User\nDisallow: /\n\n"
            "User-agent: Claude-Web\nDisallow: /\n\n"
            "User-agent: anthropic-ai\nDisallow: /\n\n"
            "User-agent: *\nAllow: /\n",
            encoding="ascii",
        )
        install_site_guard(site, ROOT / "scripts/assets/anti-claude.min.js")
        # Legacy v1 clients pinned to the original ten public sources must remain compatible.
        (site/"snapshots.json").write_text(json.dumps({"schema":1,"snapshots":[e for slug,e in snapshots.items() if projects[slug]["public"]]},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        (site/"snapshots-v2.json").write_text(json.dumps({"schema":1,"snapshots":list(snapshots.values())},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        (site/"publication-info.json").write_text(json.dumps({"schema":1,"revision":revision})+"\n",encoding="utf-8")
        # All selected archives, provenance and links passed before this UTC receipt is created.
        write_validation_receipt(site, snapshots, revision)
        output=build/"site"
        old=build/"previous-site"
        require(not output.is_symlink() and not old.is_symlink(),"unsafe output path")
        if old.exists():shutil.rmtree(old)
        if output.exists():os.replace(output,old)
        try:os.replace(site,output)
        except Exception:
            if old.exists():os.replace(old,output)
            raise
        if old.exists():shutil.rmtree(old)
        print(f"Published assembly ready: {len(snapshots)} projects, {count} files, {size} bytes")
if __name__=="__main__":
    try:main()
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError,zipfile.BadZipFile) as e:raise SystemExit(f"Publication blocked: {e}")

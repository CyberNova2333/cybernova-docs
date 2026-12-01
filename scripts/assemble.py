#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
from pathlib import Path
import argparse, html, json, os, shutil, subprocess, sys, tempfile
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote
from contract import *

ROOT=Path(__file__).resolve().parents[1]
CATEGORIES={"development":("开发工具与 Agent","Development & agents"),"media":("媒体、阅读与运行时","Media & runtimes"),"infrastructure":("云与网络基础设施","Cloud & network"),"systems":("系统与工具","Systems & tools")}

def escape(value): return html.escape(str(value),quote=True)

def render(projects, snapshots, lang):
    en=lang=="en"; t=lambda a,b:b if en else a
    groups=[]
    for cat,names in CATEGORIES.items():
        entries=[]
        for slug,p in projects.items():
            if p["category"]!=cat or slug not in snapshots:continue
            link=f"/{slug}/"+("en/" if en else "")
            entries.append(f'<article class="entry"><div><h3><a href="{link}">{escape(p["name"][lang])}</a></h3><span class="slug">{escape(slug)}</span></div><p>{escape(p["summary"][lang])}</p><div class="links"><a class="primary" href="{link}">{t("阅读文档","Read docs")}</a><a href="https://github.com/{escape(p["repository"])}">{t("源码","Source")}</a></div></article>')
        if entries:groups.append(f'<section><h2>{escape(names[en])}</h2>{"".join(entries)}</section>')
    lang_switch="/" if en else "/en/"
    intro=t("在这里查阅各项目的使用指南、接口参考与架构说明。文档由所属项目独立维护，本站集中发布经过核验的构建版本。","Find guides, API references and architecture notes. Each project maintains its own documentation; this site publishes verified builds.")
    return f'''<!doctype html>
<html lang="{t("zh-CN","en")}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CyberNova Docs</title><meta name="description" content="{escape(intro)}"><link rel="stylesheet" href="/assets/portal.css"><link rel="license" href="/licenses/CC-BY-SA-4.0.txt"><link rel="canonical" href="https://docs.cbnv.me/{'en/' if en else ''}"><script defer src="/assets/search.js"></script></head>
<body><a class="skip" href="#main">{t("跳转到内容","Skip to content")}</a><header><div class="top"><a class="wordmark" href="{"/en/" if en else "/"}">CyberNova / Docs</a><nav aria-label="{t("导航","Navigation")}"><a href="https://cbnv.me/">{t("项目门户","Project portal")}</a><a href="https://github.com/CyberNova2333/cybernova-docs">GitHub</a><a href="{lang_switch}" hreflang="{t("en","zh-CN")}">{t("English","简体中文")}</a></nav></div></header><main id="main"><div class="intro"><h1>{t("项目文档中心","Project documentation")}</h1><p>{escape(intro)}</p></div>
<div class="search"><label for="query">{t("查找项目","Find a project")}</label><input type="search" id="query" placeholder="{t("项目名称或关键词","Project name or keyword")}" autocomplete="off"></div><div class="catalog">{"".join(groups)}</div><p id="no-results" hidden>{t("没有匹配的项目。","No matching projects.")}</p></main>
<footer><p>© 2026 CyberNova · <a href="/licenses/index.html">{t("许可与来源","Licensing & provenance")}</a> · <a href="https://github.com/CyberNova2333/cybernova-docs">{t("发布基础设施","Publishing infrastructure")}</a></p><p>{t("原创文档内容 CC BY-SA 4.0，软件与第三方资产遵循各自许可。","Original documentation: CC BY-SA 4.0. Software and third-party materials retain their licenses.")}</p></footer></body></html>'''

def get_asset(entry,cache,offline):
    cache.mkdir(parents=True,exist_ok=True)
    final=cache/entry["asset"]
    if final.is_file() and not final.is_symlink() and final.stat().st_size==entry["bytes"] and sha256(final)==entry["sha256"]:return final
    require(not offline,"snapshot missing or corrupt in offline cache: "+entry["slug"])
    require(not final.exists() and not final.is_symlink(),"refuse replacing invalid existing asset")
    # Exact content-addressed name, fixed repository, read-only credential. No project code runs.
    with tempfile.TemporaryDirectory(dir=cache) as td:
        subprocess.run(["gh","release","download",RELEASE_TAG,"--repo",REPO,"--pattern",entry["asset"],"--dir",td],check=True,timeout=120)
        f=Path(td)/entry["asset"]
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
            if not dest.resolve().is_relative_to(root.resolve()):
                errors.append((str(page.relative_to(root)),raw,"unsafe path"));continue
            if not (dest.is_file() or (dest/"index.html").is_file() or Path(str(dest)+".html").is_file()):
                errors.append((str(page.relative_to(root)),raw,"missing static target"))
    require(not errors,f"invalid root-relative paths: {errors[:8]}")

def main():
    a=argparse.ArgumentParser();a.add_argument("--offline",action="store_true");a.add_argument("--validate-only",action="store_true");a.add_argument("--cache",type=Path,default=ROOT/".build/cache");args=a.parse_args()
    projects=registry(ROOT/"manifests/projects.json")
    snapshots=lockfile(ROOT/"manifests/snapshots.json",projects)
    if args.validate_only:
        print(f"Registry: {len(projects)} projects, {len(snapshots)} locked snapshots");return
    require(snapshots,"refuse empty publication")
    require(set(snapshots)==set(projects),"missing approved project snapshot")
    build=ROOT/".build";build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="assemble-",dir=build) as td:
        site=Path(td)/"site";site.mkdir()
        count=0;size=0
        for slug,e in snapshots.items():
            n,b=extract_snapshot(get_asset(e,args.cache,args.offline),e,site/slug);count+=n;size+=b
            require(count<=MAX_SITE_FILES and size<=MAX_SITE_BYTES,"aggregate site exceeds budget")
            check_links(site,slug)
            print(f"{slug}: {n} files, {b} bytes",flush=True)
        (site/"assets").mkdir();shutil.copyfile(ROOT/"portal/style.css",site/"assets/portal.css");shutil.copyfile(ROOT/"portal/search.js",site/"assets/search.js")
        (site/"en").mkdir()
        (site/"index.html").write_text(render(projects,snapshots,"zh"),encoding="utf-8")
        (site/"en/index.html").write_text(render(projects,snapshots,"en"),encoding="utf-8")
        (site/"404.html").write_text('<!doctype html><meta charset="utf-8"><title>404 — CyberNova Docs</title><h1>404</h1><p>页面不存在 / Page not found.</p><p><a href="/">CyberNova Docs</a></p>',encoding="utf-8")
        (site/"licenses").mkdir()
        for f in ("CC-BY-SA-4.0.txt","MIT.txt"):shutil.copyfile(ROOT/"LICENSES"/f,site/"licenses"/f)
        listing="".join(f'<li><a href="/{s}/licenses/">{escape(projects[s]["name"]["zh"])}</a> — <a href="https://github.com/{escape(e["repository"])}/tree/{e["commit"]}"><code>{e["commit"][:12]}</code></a></li>' for s,e in snapshots.items())
        (site/"licenses/index.html").write_text(f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>许可与来源 / Licensing</title><link rel="stylesheet" href="/assets/portal.css"><main><p><a href="/">CyberNova Docs</a></p><h1>许可与来源 / Licensing &amp; provenance</h1><p>原创文档内容 / Original documentation: <a href="CC-BY-SA-4.0.txt">CC BY-SA 4.0</a>. 中央原创软件 / Original infrastructure: <a href="MIT.txt">MIT</a>.</p><p>各来源项目软件、第三方资产与标识保留原许可。 Project software, assets and identifiers retain their original licenses.</p><ul>{listing}</ul></main></html>',encoding="utf-8")
        (site/"CNAME").write_text("docs.cbnv.me\n",encoding="ascii")
        (site/".nojekyll").touch()
        (site/"snapshots.json").write_text(json.dumps({"schema":1,"snapshots":list(snapshots.values())},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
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
    except (ValueError,OSError,subprocess.SubprocessError,zipfile.BadZipFile) as e:raise SystemExit(f"Publication blocked: {e}")

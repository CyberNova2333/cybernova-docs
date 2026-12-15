#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Apply bounded base-path compatibility fixes to an isolated source export.

This does not change the source repository or store copies of project documentation.
The publication record lists each changed file and its before/after digest.
"""
import argparse
import json
from pathlib import Path
from contract import SHA, check_slug, registry, require, sha256

ROOT = Path(__file__).resolve().parents[1]

def prepare(source, slug, commit):
    source = source.resolve()
    require(not (source / ".git").exists(), "run only in an isolated source export")
    require(slug in registry(ROOT / "manifests/projects.json") and SHA.fullmatch(commit), "unapproved source")
    record = source / ".central-docs-build.json"
    require(not record.exists(), "export was already prepared; use a fresh export")
    changes = []
    def edit(relative, transform, reason):
        path = source / relative
        require(path.is_file() and not path.is_symlink(), "expected source file missing")
        before = sha256(path)
        original = path.read_text(encoding="utf-8")
        updated = transform(original)
        if updated == original:
            return
        path.write_text(updated, encoding="utf-8")
        changes.append({"path": relative, "before": before, "after": sha256(path), "reason": reason})

    def api(text):
        old = ':href="activeItem.relatedLink"'
        if old not in text:
            return text
        require(text.count(old) == 1 and text.count('<script setup lang="ts">') == 1, "unexpected API explorer template")
        if "import { withBase } from 'vitepress'" not in text:
            text = text.replace('<script setup lang="ts">', '<script setup lang="ts">\nimport { withBase } from \'vitepress\';', 1)
        return text.replace(old, ':href="withBase(activeItem.relatedLink)"', 1)
    if (source / "docs-site/.vitepress/theme/components/ApiExplorer.vue").is_file():
        edit("docs-site/.vitepress/theme/components/ApiExplorer.vue", api, "Resolve API-related links using the VitePress base path.")
    def icons(text):
        for old in ("href: '/favicon.svg'", "href: '/brand/loomward-icon.svg'", "href: '/brand/icon-32.png'", "href: '/brand/icon-256.png'"):
            text = text.replace(old, old.replace("href: '/", "href: '/" + slug + "/"))
        return text
    edit("docs-site/.vitepress/config.mts", icons, "Scope explicit favicon URLs to the project base.")
    if slug == "ppsspw":
        missing = [name for name in ("code-map", "walkthrough") if not (source / "docs-site/en/docs" / (name + ".md")).is_file()]
        if missing:
            def locale_config(text):
                old = "  themeConfig: {\n    search: { provider: 'local' },"
                require(text.count(old) == 1, "unexpected locale config")
                return text.replace(old, "  themeConfig: {\n    i18nRouting: false,\n    search: { provider: 'local' },", 1)
            edit("docs-site/.vitepress/config.mts", locale_config, "Locale selector uses existing locale home pages instead of missing translations.")
            def locale_redirect(text):
                marker = "  const basePrefix = normalizedBase.slice(0, -1);"
                require(text.count(marker) == 1, "unexpected language redirect implementation")
                paths = json.dumps(["/en/docs/" + name for name in missing])
                extra = "  if (" + paths + ".includes(targetRelPath.replace(/\\.html$/, '').replace(/\\/$/, ''))) {\n    targetRelPath = '/en/';\n  }\n"
                return text.replace(marker, extra + marker, 1)
            edit("docs-site/.vitepress/theme/i18n.ts", locale_redirect, "Automatic language selection falls back to English home when translation is absent.")
    if slug == "weftale" and not (source / "docs-site/en/repo-guide/index.md").is_file():
        def locale_config(text):
            old = "  themeConfig: {\n    logo: '/brand/icon.png',"
            require(text.count(old) == 1, "unexpected Weftale locale config")
            return text.replace(old, "  themeConfig: {\n    i18nRouting: false,\n    logo: '/brand/icon.png',", 1)
        edit("docs-site/.vitepress/config.mts", locale_config, "Locale selector avoids absent English engineering-guide pages.")
        def locale_redirect(text):
            marker = "  const basePrefix = normalizedBase.slice(0, -1);"
            require(text.count(marker) == 1, "unexpected Weftale locale redirect")
            return text.replace(marker, "  if (targetRelPath === '/en/repo-guide' || targetRelPath.startsWith('/en/repo-guide/')) {\n    targetRelPath = '/en/';\n  }\n" + marker, 1)
        edit("docs-site/.vitepress/theme/i18n.ts", locale_redirect, "Missing English engineering-guide translations fall back to the English entry.")
    data = {"schema": 1, "slug": slug, "commit": commit, "adapter_sha256": sha256(Path(__file__)), "changes": changes, "build_command": ["pnpm","--dir","docs-site","run","docs:build","--base",f"/{slug}/"]}
    record.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(slug, len(changes), "adaptations")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    prepare(args.source, check_slug(args.slug), args.commit)

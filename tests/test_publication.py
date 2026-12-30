# SPDX-License-Identifier: MIT
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import assemble
import test_contract
from contract import load_json, sha256

ROOT = Path(__file__).resolve().parents[1]
REVISION = "d" * 40


class PublicationTests(unittest.TestCase):
    def test_failed_assembly_never_replaces_previous_site(self):
        for corrupt in (True, False):
            with self.subTest(corrupt=corrupt), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                archive, entry = test_contract.ContractTests().fixture(root)
                entry["storage"] = "central"
                manifests = root / "manifests"
                manifests.mkdir()
                project = {
                    "slug": entry["slug"], "repository": entry["repository"],
                    "name": {"zh": "测试", "en": "Test"}, "summary": {"zh": "测试", "en": "Test"},
                    "category": "development", "public": True,
                }
                (manifests / "projects.json").write_text(json.dumps({"schema": 1, "projects": [project]}))
                (manifests / "snapshots.json").write_text(json.dumps({"schema": 1, "snapshots": [entry]}))
                portal = root / "portal/.vitepress/dist"
                (portal / "en").mkdir(parents=True)
                (portal / "index.html").write_text("portal")
                (portal / "en/index.html").write_text("portal en")
                cache = root / "cache"
                cache.mkdir()
                shutil.copyfile(archive, cache / entry["asset"])
                if corrupt:
                    (cache / entry["asset"]).write_bytes(b"corrupt")
                old = root / ".build/site"
                old.mkdir(parents=True)
                (old / "index.html").write_bytes(b"previous valid site")
                expected = "snapshot missing or corrupt" if corrupt else "missing English entry"
                with patch.object(assemble, "ROOT", root), patch.dict(os.environ, {"GITHUB_SHA": REVISION}), \
                     patch.object(sys, "argv", ["assemble.py", "--offline", "--cache", str(cache)]), \
                     contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(ValueError, expected):
                        assemble.main()
                self.assertEqual((old / "index.html").read_bytes(), b"previous valid site")

    def test_successful_assembly_installs_anti_claude_guard_across_portal_projects_and_licenses(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _, entry = test_contract.ContractTests().fixture(root)
            clean_archive = root / "clean.zip"
            meta = {
                "schema": 1, "slug": entry["slug"], "repository": entry["repository"],
                "commit": entry["commit"], "base": f"/{entry['slug']}/",
                "documentation_license": "CC-BY-SA-4.0",
                "software_and_assets": "retain-original-licenses",
                "adapter_sha256": entry["adapter_sha256"],
            }
            with zipfile.ZipFile(clean_archive, "w") as z:
                z.writestr("publication.json", json.dumps(meta))
                z.writestr("site/index.html", '<!doctype html><html><head><meta charset="utf-8"></head><body>zh</body></html>')
                z.writestr("site/en/index.html", '<!doctype html><html><head><meta charset="utf-8"></head><body>en</body></html>')
                z.writestr("site/licenses/index.html", '<!doctype html><html><head><meta charset="utf-8"></head><body>lic</body></html>')
                z.writestr("site/licenses/CC-BY-SA-4.0.txt", "cc")
                z.writestr("site/licenses/ASSETS_LICENSES.txt", "assets")
                z.writestr("site/licenses/build-adaptation.json", json.dumps({
                    "adapter_sha256": entry["adapter_sha256"], "slug": entry["slug"], "commit": entry["commit"],
                }))
            digest = sha256(clean_archive)
            entry = {
                **entry,
                "sha256": digest,
                "asset": f"{entry['slug']}-{entry['commit']}-{digest}.zip",
                "bytes": clean_archive.stat().st_size,
                "storage": "central",
            }
            manifests = root / "manifests"
            manifests.mkdir()
            project = {
                "slug": entry["slug"], "repository": entry["repository"],
                "name": {"zh": "测试", "en": "Test"}, "summary": {"zh": "测试", "en": "Test"},
                "category": "development", "public": True,
            }
            (manifests / "projects.json").write_text(json.dumps({"schema": 1, "projects": [project]}), encoding="utf-8")
            (manifests / "snapshots.json").write_text(json.dumps({"schema": 1, "snapshots": [entry]}), encoding="utf-8")
            portal = root / "portal/.vitepress/dist"
            (portal / "en").mkdir(parents=True)
            (portal / "index.html").write_text('<!doctype html><html><head><meta charset="utf-8"></head><body>portal</body></html>', encoding="utf-8")
            (portal / "en/index.html").write_text('<!doctype html><html><head><meta charset="utf-8"></head><body>portal en</body></html>', encoding="utf-8")
            shutil.copytree(ROOT / "LICENSES", root / "LICENSES")
            (root / "portal/.vitepress/theme/fonts").mkdir(parents=True)
            (root / "portal/.vitepress/theme/vendor/animejs").mkdir(parents=True)
            shutil.copyfile(ROOT / "portal/.vitepress/theme/vendor/animejs/LICENSE.md", root / "portal/.vitepress/theme/vendor/animejs/LICENSE.md")
            shutil.copyfile(ROOT / "portal/package.json", root / "portal/package.json")
            shutil.copyfile(ROOT / "portal/pnpm-lock.yaml", root / "portal/pnpm-lock.yaml")
            (root / "scripts/assets").mkdir(parents=True)
            shutil.copyfile(ROOT / "scripts/assets/anti-claude.min.js", root / "scripts/assets/anti-claude.min.js")
            cache = root / "cache"
            cache.mkdir()
            shutil.copyfile(clean_archive, cache / entry["asset"])

            import pack
            with patch.object(assemble, "ROOT", root), patch.dict(os.environ, {"GITHUB_SHA": REVISION}), \
                 patch.object(pack, "dependency_notices", lambda _src, dst: (dst / "dependencies.json").write_text("[]\n", encoding="utf-8")), \
                 patch.object(sys, "argv", ["assemble.py", "--offline", "--cache", str(cache)]), \
                 contextlib.redirect_stdout(io.StringIO()):
                assemble.main()

            out = root / ".build/site"
            self.assertEqual((out / "anti-claude.js").read_bytes(), (ROOT / "scripts/assets/anti-claude.min.js").read_bytes())
            self.assertEqual(load_json(out / "publication-info.json"), {"schema": 1, "revision": REVISION})
            self.assertEqual(load_json(out / "snapshots-v2.json"), {"schema": 1, "snapshots": [entry]})
            self.assertFalse((out / "validation-receipt.json").exists())
            for rel in ("index.html", "en/index.html", f"{entry['slug']}/index.html", f"{entry['slug']}/en/index.html", "licenses/index.html"):
                text = (out / rel).read_text(encoding="utf-8")
                self.assertIn('src="/anti-claude.js"', text, rel)
                self.assertIn('data-ip-endpoint="https://anti-claude-probe.cbnv.top/check"', text, rel)
            self.assertNotIn("</head>", (out / "licenses/index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

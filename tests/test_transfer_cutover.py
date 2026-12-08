# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from contract import registry, pages_base, WEFTALE_DEFAULT_TRANSFER
from discovery import transfer_url
from check_weftale_transfer import candidate_project, verify_cutover

ROOT = Path(__file__).resolve().parents[1]

class CutoverTests(unittest.TestCase):
    def setUp(self):
        base_projects = registry(ROOT / "manifests/projects.json")
        self.project = {**base_projects["weftale"], "public": False, "repository_visibility": "public", "transport": "pages", "transfer_origin": "https://weftale.cbnv.me"}
        self.projects = {**base_projects, "weftale": self.project}
        self.current = {"storage":"pages","commit":"a"*40,"sequence":75,"asset":"archive.zip","sha256":"b"*64}

    def test_exact_alternate_base(self):
        candidate = candidate_project(self.project)
        self.assertEqual(transfer_url(candidate,"manifest.json"), WEFTALE_DEFAULT_TRANSFER+"/manifest.json")
        legacy=dict(self.project); legacy.pop("transfer_base",None); legacy["transfer_origin"]="https://weftale.cbnv.me"
        self.assertEqual(pages_base(legacy),"https://weftale.cbnv.me/central-docs-transfer/v1")
        for bad in ("https://cybernova2333.github.io/other/central-docs-transfer/v1",
                    WEFTALE_DEFAULT_TRANSFER+"/", WEFTALE_DEFAULT_TRANSFER+"?x=1",
                    "https://cybernova2333.github.io.evil.test/weftale/central-docs-transfer/v1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                transfer_url(dict(candidate,transfer_base=bad),"manifest.json")
        with self.assertRaises(ValueError):
            pages_base(dict(candidate,transfer_origin="https://weftale.cbnv.me"))

    def test_registry_accepts_only_explicit_private_transfer(self):
        data=json.loads((ROOT/"manifests/projects.json").read_text())
        data["projects"]=[candidate_project(self.project) if p["slug"]=="weftale" else p for p in data["projects"]]
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"projects.json"
            path.write_text(json.dumps(data))
            self.assertEqual(pages_base(registry(path)["weftale"]),WEFTALE_DEFAULT_TRANSFER)
            data["projects"][0]["transport"]="pages"
            data["projects"][0]["transfer_base"]=WEFTALE_DEFAULT_TRANSFER
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):registry(path)

    def test_gate_rejects_changed_or_stale_pointer_before_fetch(self):
        for candidate in (None, dict(self.current,sequence=74),dict(self.current,sha256="c"*64),dict(self.current,sequence=76)):
            with self.subTest(candidate=candidate),patch("check_weftale_transfer.live_snapshots",return_value={"weftale":self.current}),patch("check_weftale_transfer.read_pages_pointer",return_value=candidate),patch("check_weftale_transfer.fetch_pages_archive") as fetch:
                with self.assertRaises(ValueError):verify_cutover(self.projects)
                fetch.assert_not_called()

if __name__=="__main__":unittest.main()

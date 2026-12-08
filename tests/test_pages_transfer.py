# SPDX-License-Identifier: MIT
import json, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from discovery import select_pages, transfer_url
from pages_transfer import check_advance, stage, verify_transfer
from contract import asset_name, registry, sha256, validate_snapshot

class TransferTests(unittest.TestCase):
    def test_sequence(self):
        seed={"storage":"central","commit":"a"}
        a={"storage":"pages","commit":"b","sequence":10,"sha256":"a"}
        b={"storage":"pages","commit":"c","sequence":11,"sha256":"b"}
        self.assertEqual(select_pages(seed,None),seed)
        self.assertEqual(select_pages(seed,a),a)
        self.assertEqual(select_pages(a,a),a)
        self.assertEqual(select_pages(a,b),b)
        for invalid in (None,dict(a,sha256="changed"),dict(b,sequence=9)):
            with self.assertRaises(ValueError):select_pages(a,invalid)
    def test_origin_and_path(self):
        project={"transport":"pages","transfer_origin":"https://weftale.cbnv.me"}
        self.assertEqual(transfer_url(project,"manifest.json"),"https://weftale.cbnv.me/central-docs-transfer/v1/manifest.json")
        for name in ("../x.zip","https://example.test/x.zip","foo/bar.zip","x.json"):
            with self.assertRaises(ValueError):transfer_url(project,name)
        with self.assertRaises(ValueError):transfer_url(dict(project,transfer_origin="https://example.test"),"manifest.json")
    def test_pages_ancestry_gate(self):
        with patch("pages_transfer.source_main",return_value="head") as source_main,patch("pages_transfer.ancestor",side_effect=lambda repo,a,b: (a,b) in {("seed","next"),("next","head"),("prior","next")}):
            check_advance("repo","seed",{"sequence":9,"commit":"prior"},"next",10,private=True)
            source_main.assert_called_once_with("repo", private=True)
            with self.assertRaises(ValueError):check_advance("repo","unknown-seed",None,"next",10,private=True)
            with self.assertRaises(ValueError):check_advance("repo","seed",{"sequence":10,"commit":"prior"},"next",10,private=True)
            with self.assertRaises(ValueError):check_advance("repo","seed",{"sequence":9,"commit":"diverged"},"next",10,private=True)
    def test_transfer_only_staging(self):
        root=Path(__file__).resolve().parents[1]
        projects=dict(registry(root/"manifests/projects.json"))
        project={**projects["weftale"],"public":False,"repository_visibility":"public","transport":"pages","transfer_origin":"https://weftale.cbnv.me"}
        projects["weftale"]=project
        commit="a"*40; adapter="b"*64
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)/"snapshot"; folder.mkdir(); archive=folder/"raw.zip"
            meta={"schema":1,"slug":"weftale","repository":project["repository"],"commit":commit,"base":"/weftale/","documentation_license":"CC-BY-SA-4.0","software_and_assets":"retain-original-licenses","adapter_sha256":adapter}
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr("publication.json",json.dumps(meta))
                for f in ("index.html","en/index.html","licenses/index.html","licenses/CC-BY-SA-4.0.txt","licenses/ASSETS_LICENSES.txt"):
                    z.writestr("site/"+f,"ok")
                z.writestr("site/licenses/build-adaptation.json",json.dumps({"adapter_sha256":adapter,"slug":"weftale","commit":commit}))
            digest=sha256(archive); renamed=folder/asset_name("weftale",commit,digest); archive.rename(renamed)
            site=Path(td)/"transfer"; existing=Path(td)/"existing"; existing.mkdir(); (existing/"CNAME").write_text("example.test")
            with patch("pages_transfer.source_identity",return_value=(projects,project,commit,42)):
                checked_path,checked=verify_transfer(folder)
                self.assertEqual(checked_path,renamed)
                self.assertEqual(checked["sha256"],digest)
                self.assertEqual(checked["sequence"],42)
                self.assertFalse(site.exists())
                with self.assertRaises(ValueError):stage(folder,existing,transfer_only=True)
                self.assertEqual([p.name for p in existing.iterdir()],["CNAME"])
                stage(folder,site,transfer_only=True)
                with self.assertRaises(ValueError):stage(folder,site,transfer_only=True)
                legacy=Path(td)/"legacy"; legacy.mkdir(); (legacy/"index.html").write_text("legacy")
                stage(folder,legacy)
            transfer=site/"central-docs-transfer"/"v1"
            pointer=json.loads((transfer/"manifest.json").read_text())["snapshot"]
            self.assertEqual(pointer["sha256"],digest); self.assertEqual(pointer["sequence"],42)
            self.assertEqual((transfer/renamed.name).read_bytes(),renamed.read_bytes())
            self.assertEqual({p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()},
                {"index.html",".nojekyll","central-docs-transfer/v1/manifest.json","central-docs-transfer/v1/"+renamed.name})
            self.assertEqual((legacy/"index.html").read_text(),"legacy")
    def test_private_storage_not_public_release(self):
        root=Path(__file__).resolve().parents[1]
        public_projects=registry(root/"manifests/projects.json")
        restricted_projects={**public_projects,"weftale":{**public_projects["weftale"],"public":False,"repository_visibility":"public","transport":"pages","transfer_origin":"https://weftale.cbnv.me"}}
        from contract import asset_name
        c="a"*40;d="b"*64
        e={"slug":"weftale","repository":"CyberNova2333/weftale","commit":c,"sha256":d,"asset":asset_name("weftale",c,d),"bytes":10,"adapter_sha256":"c"*64,"storage":"pages","sequence":1}
        self.assertEqual(validate_snapshot(e,restricted_projects,source=True),e)
        with self.assertRaises(ValueError):validate_snapshot(dict(e,storage="source"),restricted_projects)
        with self.assertRaises(ValueError):validate_snapshot(dict(e,sequence=True),restricted_projects)
        self.assertEqual(validate_snapshot(e,public_projects,source=False),e)
        with self.assertRaises(ValueError):validate_snapshot(e,public_projects,source=True)

if __name__=="__main__":unittest.main()

# SPDX-License-Identifier: MIT
import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from discovery import select_pages, transfer_url
from pages_transfer import check_advance
from contract import registry, validate_snapshot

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
    def test_private_ancestry_gate(self):
        with patch("pages_transfer.source_main",return_value="head"),patch("pages_transfer.ancestor",side_effect=lambda repo,a,b: (a,b) in {("seed","next"),("next","head"),("prior","next")}):
            check_advance("repo","seed",{"sequence":9,"commit":"prior"},"next",10)
            with self.assertRaises(ValueError):check_advance("repo","seed",{"sequence":10,"commit":"prior"},"next",10)
            with self.assertRaises(ValueError):check_advance("repo","seed",{"sequence":9,"commit":"diverged"},"next",10)
    def test_private_storage_not_public_release(self):
        root=Path(__file__).resolve().parents[1]
        projects=registry(root/"manifests/projects.json")
        from contract import asset_name
        c="a"*40;d="b"*64
        e={"slug":"weftale","repository":"CyberNova2333/weftale","commit":c,"sha256":d,"asset":asset_name("weftale",c,d),"bytes":10,"adapter_sha256":"c"*64,"storage":"pages","sequence":1}
        self.assertEqual(validate_snapshot(e,projects,source=True),e)
        with self.assertRaises(ValueError):validate_snapshot(dict(e,storage="source"),projects)
        with self.assertRaises(ValueError):validate_snapshot(dict(e,sequence=True),projects)

if __name__=="__main__":unittest.main()

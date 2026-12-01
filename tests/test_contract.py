# SPDX-License-Identifier: MIT
import sys,json,stat,tempfile,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from contract import *

class ContractTests(unittest.TestCase):
    def test_paths(self):
        self.assertEqual(static_path("assets/a.js"),["assets","a.js"])
        for p in ("../x.js","/x.js","a/../../b.js","a\\b.js","a/.env","a/CNAME","a/.nojekyll","a/x.map","a/x.md","a/sw.js","a/CON.txt","a/x.js ","a//b.js"):
            with self.subTest(p=p),self.assertRaises(ValueError):static_path(p)
    def fixture(self,folder,extra=(),bad_metadata=False):
        p=folder/"a.zip";commit="a"*40;slug="test-project";repo="CyberNova2333/"+slug
        meta={"schema":1,"slug":slug,"repository":repo,"commit":commit,"base":"/test-project/","documentation_license":"CC-BY-SA-4.0","software_and_assets":"retain-original-licenses","adapter_sha256":"b"*64}
        if bad_metadata:meta["base"]="/"
        with zipfile.ZipFile(p,"w") as z:
            z.writestr("publication.json",json.dumps(meta))
            for f in ("index.html","licenses/index.html","licenses/CC-BY-SA-4.0.txt","licenses/ASSETS_LICENSES.txt"):
                z.writestr("site/"+f,"ok")
            z.writestr("site/licenses/build-adaptation.json",json.dumps({"adapter_sha256":"b"*64,"slug":slug,"commit":commit}))
            for f,data in extra:z.writestr(f,data)
        digest=sha256(p)
        return p,{"slug":slug,"repository":repo,"commit":commit,"sha256":digest,"asset":asset_name(slug,commit,digest),"bytes":p.stat().st_size,"adapter_sha256":"b"*64}
    def test_valid(self):
        with tempfile.TemporaryDirectory() as td:
            td=Path(td);p,e=self.fixture(td)
            n,b=extract_snapshot(p,e,td/"out");self.assertEqual(n,5)
            self.assertTrue((td/"out/index.html").is_file())
    def test_digest(self):
        with tempfile.TemporaryDirectory() as td:
            td=Path(td);p,e=self.fixture(td);e["sha256"]="0"*64
            with self.assertRaises(ValueError):extract_snapshot(p,e,td/"out")
    def test_unsafe_archive(self):
        for filename in ("site/../evil.js","site/CNAME","site/assets/a.js.map","site/INDEX.html","outside.txt"):
            with self.subTest(filename=filename),tempfile.TemporaryDirectory() as td:
                td=Path(td);p,e=self.fixture(td,[(filename,"evil")])
                with self.assertRaises(ValueError):extract_snapshot(p,e,td/"out")
    def test_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            td=Path(td);p,e=self.fixture(td,bad_metadata=True)
            with self.assertRaises(ValueError):extract_snapshot(p,e,td/"out")
    def test_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            td=Path(td);info=zipfile.ZipInfo("site/assets/link.js");info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16
            p,e=self.fixture(td,[(info,"../index.html")])
            with self.assertRaises(ValueError):extract_snapshot(p,e,td/"out")
    def test_registry_lock(self):
        root=Path(__file__).resolve().parents[1];p=registry(root/"manifests/projects.json");l=lockfile(root/"manifests/snapshots.json",p)
        self.assertGreater(len(p),0);self.assertLessEqual(len(l),len(p))
if __name__=="__main__":unittest.main()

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
    def test_slug_allows_underscores_and_explicit_legacy_migration(self):
        self.assertEqual(check_slug("astrbot_plugin_resource_watch"), "astrbot_plugin_resource_watch")
        projects = self.read_registry_fixture([{
            "slug": "astrbot_plugin_resource_watch", "repository": "CyberNova2333/astrbot_plugin_resource_watch",
            "name": {"zh": "测试", "en": "Test"}, "summary": {"zh": "测试", "en": "Test"},
            "category": "infrastructure", "public": True,
        }])
        commit = "a" * 40; digest = "b" * 64
        legacy = {
            "slug": "astrbot-resource-monitor", "repository": "CyberNova2333/astrbot-resource-monitor",
            "commit": commit, "sha256": digest, "asset": asset_name("astrbot-resource-monitor", commit, digest),
            "bytes": 123, "adapter_sha256": digest, "storage": "source",
        }
        migrated = migrate_legacy_snapshot(legacy, projects)
        self.assertEqual(migrated["slug"], "astrbot_plugin_resource_watch")
        self.assertEqual(migrated["repository"], "CyberNova2333/astrbot_plugin_resource_watch")
        self.assertEqual(migrated["asset"], asset_name("astrbot_plugin_resource_watch", commit, digest))
        self.assertEqual(migrated["storage"], "source")
        self.assertEqual(validate_snapshot(migrated, projects), migrated)
        self.assertIsNone(migrate_legacy_snapshot({**legacy, "slug": "unknown"}, projects))
        with self.assertRaises(ValueError):
            migrate_legacy_snapshot({**legacy, "repository": "Other/astrbot-resource-monitor"}, projects)

    def read_registry_fixture(self, projects):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"projects.json"
            path.write_text(json.dumps({"schema":1,"projects":projects}),encoding="utf-8")
            return registry(path)
    def test_experience_catalog_preserves_document_sources(self):
        root=Path(__file__).resolve().parents[1]
        projects=registry(root/"manifests/projects.json")
        expected={"pagehaven":"native","weftale":"native","ppsspw":"native","pvsspw":"native","frameflow":"playground","loomward":"playground","starweave":"native"}
        self.assertEqual({slug:p["demoMode"] for slug,p in projects.items() if "demoUrl" in p},expected)
        for slug,mode in expected.items():
            self.assertEqual(projects[slug]["demoUrl"],f"https://{slug}.cbnv.me/")
        self.assertTrue(projects["weftale"]["public"])
        self.assertEqual(projects["weftale"]["demoLabel"],{"zh":"网页预览：编辑器与运行时","en":"Web preview: editor and runtime"})
        self.assertEqual(projects["loomward"]["demoLabel"],{"zh":"公开只读控制台演示","en":"Read-only console demo"})
        self.assertNotIn("trust-weftale",projects)
        for slug in ("weftale-spec","cloudforge","modelbridge","astrbot_plugin_resource_watch","embedded-anti-claude-script","anabranch-core","mumu-resukisu"):
            self.assertNotIn("demoUrl",projects[slug])
    def test_experience_fields_are_optional_for_existing_sources(self):
        projects=load_json(Path(__file__).resolve().parents[1]/"manifests/projects.json")["projects"]
        original=[{k:v for k,v in p.items() if k not in {"demoUrl","demoMode","demoLabel"}} for p in projects]
        self.assertEqual(len(self.read_registry_fixture(original)),14)
    def test_experience_url_and_mode_are_a_strict_pair(self):
        source={"slug":"pagehaven","repository":"CyberNova2333/pagehaven","name":{"zh":"页间","en":"PageHaven"},"summary":{"zh":"静态阅读器","en":"Static reader"},"category":"media","public":True}
        for mode in ("native","playground","sandbox"):
            value={**source,"demoMode":mode,"demoUrl":"https://pagehaven.cbnv.me/"}
            self.assertEqual(self.read_registry_fixture([value])["pagehaven"]["demoMode"],mode)
        invalid=[
            {"demoUrl":"https://pagehaven.cbnv.me/"},
            {"demoMode":"native"},
            {"demoMode":"none","demoUrl":"https://pagehaven.cbnv.me/"},
            {"demoMode":"unknown","demoUrl":"https://pagehaven.cbnv.me/"},
            {"demoMode":"native","demoUrl":"http://pagehaven.cbnv.me/"},
            {"demoMode":"native","demoUrl":"https://other.cbnv.me/"},
            {"demoMode":"native","demoUrl":"https://pagehaven.cbnv.me/admin"},
            {"demoMode":"native","demoUrl":"https://pagehaven.cbnv.me/?token=x"},
            {"demoMode":"native","demoUrl":"https://pagehaven.cbnv.me/#admin"},
            {"demoMode":"native","demoUrl":"https://pagehaven.cbnv.me:443/"},
            {"demoMode":"native","demoUrl":"https://user@pagehaven.cbnv.me/"},
            {"demoMode":"native","demoUrl":"https://pagehaven.cbnv.me.evil.test/"},
            {"demoLabel":{"zh":"体验","en":"Try"}},
        ]
        for fields in invalid:
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                self.read_registry_fixture([{**source,**fields}])
    def test_experience_labels_require_both_languages(self):
        source={"slug":"pagehaven","repository":"CyberNova2333/pagehaven","name":{"zh":"页间","en":"PageHaven"},"summary":{"zh":"静态阅读器","en":"Static reader"},"category":"media","public":True,"demoUrl":"https://pagehaven.cbnv.me/","demoMode":"native"}
        for label in (None,"Try",{},{"zh":"体验"},{"zh":"","en":"Try"},{"zh":"体验","en":"x"*101},{"zh":"体验","en":"Try","extra":"hidden"}):
            with self.subTest(label=label),self.assertRaises(ValueError):
                self.read_registry_fixture([{**source,"demoLabel":label}])
        self.assertIn("demoLabel",self.read_registry_fixture([{**source,"demoLabel":{"zh":"在线体验","en":"Try online"}}])["pagehaven"])
    def test_prepare_allows_missing_api_explorer_for_spec_sites(self):
        import prepare
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/"export"
            vp=src/"docs-site/.vitepress"
            vp.mkdir(parents=True)
            cfg=vp/"config.mts"
            cfg.write_text("export default { head: [['link', { rel: 'icon', href: '/favicon.svg' }]] }\n",encoding="utf-8")
            commit="a"*40
            prepare.prepare(src,"weftale-spec",commit)
            self.assertIn("/weftale-spec/favicon.svg",cfg.read_text(encoding="utf-8"))
            record=load_json(src/".central-docs-build.json")
            self.assertEqual([c["path"] for c in record["changes"]],["docs-site/.vitepress/config.mts"])
    def test_history_reanchors_registry_entries_are_well_formed(self):
        root=Path(__file__).resolve().parents[1]
        projects=registry(root/"manifests/projects.json")
        for (slug,old_sha),new_root in HISTORY_REANCHORS.items():
            self.assertIn(slug,projects)
            self.assertTrue(SHA.fullmatch(old_sha))
            self.assertTrue(SHA.fullmatch(new_root))
            self.assertNotEqual(old_sha,new_root)
if __name__=="__main__":unittest.main()

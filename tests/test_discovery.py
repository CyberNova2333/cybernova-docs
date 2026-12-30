# SPDX-License-Identifier: MIT
import contextlib,io,unittest,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import discovery
from discovery import reconcile,select
class SelectionTests(unittest.TestCase):
    def test_select_advancing_and_stale(self):
        seed={"storage":"central","commit":"a"}
        candidate={"storage":"source","commit":"b"}
        self.assertEqual(select(seed,None,None),seed)
        self.assertEqual(select(seed,candidate,lambda a,b:"ahead"),candidate)
        self.assertEqual(select(candidate,{"storage":"source","commit":"a"},lambda a,b:"behind"),candidate)
        with self.assertRaises(ValueError):select(candidate,None,None)
        with self.assertRaises(ValueError):select(seed,candidate,lambda a,b:"diverged")
    def test_immutable_commit(self):
        old={"storage":"source","commit":"a","sha256":"old"}
        self.assertEqual(select(old,dict(old),None),old)
        with self.assertRaises(ValueError):select(old,{**old,"sha256":"new"},None)
    def test_bootstrap_same_commit(self):
        seed={"storage":"central","commit":"a"}
        self.assertEqual(select(seed,{"storage":"source","commit":"a"},None),seed)
    def test_pages_to_source_transition(self):
        pages={"storage":"pages","commit":"a","sequence":125}
        source={"storage":"source","commit":"a"}
        newer={"storage":"source","commit":"b"}
        self.assertEqual(select(pages,None,None),pages)
        self.assertEqual(select(pages,source,None),source)
        self.assertEqual(select(pages,newer,lambda a,b:"ahead"),newer)
    def test_reconcile_onboards_new_public_project_or_fails_closed(self):
        c1="a"*40
        c2="b"*40
        d1="1"*64
        d2="2"*64
        existing={"slug":"pagehaven","repository":"CyberNova2333/pagehaven","name":{"zh":"页间","en":"PageHaven"},"summary":{"zh":"读者","en":"Reader"},"category":"media","public":True}
        new_proj={"slug":"weftale-spec","repository":"CyberNova2333/weftale-spec","name":{"zh":"规范","en":"Spec"},"summary":{"zh":"规范","en":"Spec"},"category":"media","public":True}
        projects={"pagehaven":existing,"weftale-spec":new_proj}
        prev_entry={"slug":"pagehaven","repository":existing["repository"],"commit":c1,"sha256":d1,"asset":f"pagehaven-{c1}-{d1}.zip","bytes":100,"adapter_sha256":d1,"storage":"source"}
        new_pointer={"slug":"weftale-spec","repository":new_proj["repository"],"commit":c2,"sha256":d2,"asset":f"weftale-spec-{c2}-{d2}.zip","bytes":200,"adapter_sha256":d2,"storage":"source"}
        with (patch.object(discovery,"public_main",side_effect=lambda r:c1 if r.endswith("pagehaven") else c2),
              patch.object(discovery,"ancestor",return_value=True),
              patch.object(discovery,"read_release",side_effect=lambda r:({"id":1},prev_entry) if r.endswith("pagehaven") else ({"id":2},new_pointer)),
              patch.object(discovery,"verify_asset",return_value={"state":"uploaded"}) as verify_mock,
              contextlib.redirect_stdout(io.StringIO())):
            selected=reconcile(projects,{"pagehaven":prev_entry},{"pagehaven":prev_entry})
        self.assertEqual(selected["weftale-spec"]["commit"],c2)
        self.assertEqual(verify_mock.call_count,2)

        with (patch.object(discovery,"public_main",side_effect=lambda r:c1 if r.endswith("pagehaven") else c2),
              patch.object(discovery,"ancestor",return_value=True),
              patch.object(discovery,"read_release",side_effect=lambda r:({"id":1},prev_entry) if r.endswith("pagehaven") else (None,None)),
              patch.object(discovery,"verify_asset",return_value={"state":"uploaded"}),
              contextlib.redirect_stdout(io.StringIO()),
              self.assertRaisesRegex(ValueError,"missing initial published snapshot")):
            reconcile(projects,{"pagehaven":prev_entry},{"pagehaven":prev_entry})

        with self.assertRaisesRegex(ValueError,"explicit migration required"):
            reconcile({"pagehaven":existing},{"pagehaven":prev_entry},{"pagehaven":prev_entry,"weftale-spec":new_pointer})

    def test_reconcile_approved_history_reanchor_and_fail_closed(self):
        old_sha="6"*40
        new_root="b"*40
        new_head="c"*40
        evil_head="e"*40
        d1="1"*64
        d2="2"*64
        proj={"slug":"embedded-anti-claude-script","repository":"CyberNova2333/embedded-anti-claude-script","name":{"zh":"防 Claude 脚本","en":"Anti-Claude"},"summary":{"zh":"脚本","en":"Script"},"category":"infrastructure","public":True}
        projects={"embedded-anti-claude-script":proj}
        prior={"slug":"embedded-anti-claude-script","repository":proj["repository"],"commit":old_sha,"sha256":d1,"asset":f"embedded-anti-claude-script-{old_sha}-{d1}.zip","bytes":100,"adapter_sha256":d1,"storage":"source"}
        new_ptr={"slug":"embedded-anti-claude-script","repository":proj["repository"],"commit":new_head,"sha256":d2,"asset":f"embedded-anti-claude-script-{new_head}-{d2}.zip","bytes":200,"adapter_sha256":d2,"storage":"source"}

        def fake_api(path, *, missing=False):
            if f"/compare/{new_root}...{new_head}" in path:
                return {"status":"ahead"}
            if missing:
                return None
            raise RuntimeError("404 no common ancestor")

        with (patch.dict(discovery.HISTORY_REANCHORS,{("embedded-anti-claude-script",old_sha):new_root},clear=True),
              patch.object(discovery,"api",side_effect=fake_api),
              patch.object(discovery,"public_main",return_value=new_head),
              patch.object(discovery,"read_release",return_value=({"id":1},new_ptr)),
              patch.object(discovery,"verify_asset",return_value={"state":"uploaded"}),
              contextlib.redirect_stdout(io.StringIO())):
            selected=reconcile(projects,{},{"embedded-anti-claude-script":prior})
        self.assertEqual(selected["embedded-anti-claude-script"]["commit"],new_head)

        # Phase 3 race window: main already force-pushed to new_head, release pointer still on old_sha -> retain verified prior.
        with (patch.dict(discovery.HISTORY_REANCHORS,{("embedded-anti-claude-script",old_sha):new_root},clear=True),
              patch.object(discovery,"api",side_effect=fake_api),
              patch.object(discovery,"public_main",return_value=new_head),
              patch.object(discovery,"read_release",return_value=({"id":1},dict(prior))),
              patch.object(discovery,"verify_asset",return_value={"state":"uploaded"}),
              contextlib.redirect_stdout(io.StringIO())):
            retained=reconcile(projects,{},{"embedded-anti-claude-script":prior})
        self.assertEqual(retained["embedded-anti-claude-script"]["commit"],old_sha)

        # Unapproved rewritten head (not descending from new_root) must fail closed.
        with (patch.dict(discovery.HISTORY_REANCHORS,{("embedded-anti-claude-script",old_sha):new_root},clear=True),
              patch.object(discovery,"api",side_effect=fake_api),
              patch.object(discovery,"public_main",return_value=evil_head),
              patch.object(discovery,"read_release",return_value=({"id":1},new_ptr)),
              patch.object(discovery,"verify_asset",return_value={"state":"uploaded"}),
              contextlib.redirect_stdout(io.StringIO()),
              self.assertRaises(RuntimeError)):
            reconcile(projects,{},{"embedded-anti-claude-script":prior})

        # Different slug sharing old_sha must NOT match HISTORY_REANCHORS.
        with (patch.dict(discovery.HISTORY_REANCHORS,{("embedded-anti-claude-script",old_sha):new_root},clear=True),
              patch.object(discovery,"api",side_effect=fake_api),
              self.assertRaises(RuntimeError)):
            discovery.compare_with_reanchor(proj["repository"],"other-project",old_sha,new_head)

        # Once advanced past old_sha, re-anchor no longer matches and normal ancestry applies.
        with (patch.dict(discovery.HISTORY_REANCHORS,{("embedded-anti-claude-script",old_sha):new_root},clear=True),
              patch.object(discovery,"api",side_effect=fake_api),
              self.assertRaises(RuntimeError)):
            discovery.compare_with_reanchor(proj["repository"],"embedded-anti-claude-script",new_head,evil_head)

    def test_try_ancestor_validates_inputs_payload_and_propagates_non_404(self):
        c1="a"*40
        c2="b"*40
        for bad in ("main","",None,123,"z"*40):
            with self.assertRaises(ValueError):
                discovery.try_ancestor("CyberNova2333/demo",bad,bad)
        for payload in ([], "ahead", {}, {"status":"unknown"}):
            with (patch.object(discovery,"api",return_value=payload),
                  self.assertRaises(ValueError)):
                discovery.try_ancestor("CyberNova2333/demo",c1,c2)
        with patch.object(discovery,"api",return_value=None):
            self.assertFalse(discovery.try_ancestor("CyberNova2333/demo",c1,c2))
        with (patch.object(discovery,"api",side_effect=RuntimeError("HTTP 500")),
              self.assertRaisesRegex(RuntimeError,"HTTP 500")):
            discovery.try_ancestor("CyberNova2333/demo",c1,c2)
if __name__=="__main__":unittest.main()

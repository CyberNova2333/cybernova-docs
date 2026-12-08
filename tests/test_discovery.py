# SPDX-License-Identifier: MIT
import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from discovery import select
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
if __name__=="__main__":unittest.main()

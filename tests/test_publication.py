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
from datetime import datetime, timezone
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import assemble
import test_contract
from contract import load_json, lockfile, registry, sha256
from publication import catalog_selection, verify_catalog_selection, write_validation_receipt

ROOT = Path(__file__).resolve().parents[1]
REVISION = "d" * 40


class PublicationTests(unittest.TestCase):
    def snapshots(self):
        return lockfile(ROOT / "manifests/snapshots.json", registry(ROOT / "manifests/projects.json"))

    def test_real_selection_receipt_contains_actual_utc_time_and_raw_digest(self):
        snapshots = self.snapshots()
        page = catalog_selection(snapshots, REVISION)
        self.assertEqual(len(page["projects"]), len(snapshots))
        with tempfile.TemporaryDirectory() as td:
            site = Path(td)
            manifest = site / "snapshots-v2.json"
            manifest.write_text(json.dumps({"schema": 1, "snapshots": list(snapshots.values())}) + "\n")
            before = datetime.now(timezone.utc).replace(microsecond=0)
            receipt = write_validation_receipt(site, snapshots, REVISION)
            after = datetime.now(timezone.utc).replace(microsecond=0)
            instant = datetime.strptime(receipt["verifiedAt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            self.assertLessEqual(before, instant)
            self.assertLessEqual(instant, after)
            self.assertEqual(receipt["snapshotManifestSha256"], sha256(manifest))
            self.assertEqual(receipt["projects"], page["projects"])
            self.assertEqual(receipt["centralRevision"], REVISION)
            self.assertEqual(load_json(site / "validation-receipt.json"), receipt)

    def test_catalog_selection_is_bound_exactly_and_missing_marker_is_rejected(self):
        snapshots = self.snapshots()
        page = catalog_selection(snapshots, REVISION)
        with tempfile.TemporaryDirectory() as td:
            marker = Path(td) / "catalog-selection.json"
            with self.assertRaisesRegex(ValueError, "missing portal"):
                verify_catalog_selection(marker, snapshots, REVISION)
            marker.write_text(json.dumps(page))
            verify_catalog_selection(marker, snapshots, REVISION)
            mutations = [
                lambda p: p.update(centralRevision="f" * 40),
                lambda p: p["projects"].pop(),
                lambda p: p["projects"][0].update(extra="unexpected"),
            ]
            for field, value in {
                "sourceCommit": "f" * 40, "snapshotSha256": "f" * 64,
                "adapterSha256": "f" * 64, "archiveBytes": 1, "storage": "source",
                "slug": "another-project", "sequence": 10,
            }.items():
                mutations.append(lambda p, field=field, value=value: p["projects"][0].update({field: value}))
            for mutate in mutations:
                altered = json.loads(json.dumps(page))
                mutate(altered)
                marker.write_text(json.dumps(altered))
                with self.assertRaisesRegex(ValueError, "selections differ"):
                    verify_catalog_selection(marker, snapshots, REVISION)

    def test_receipt_cannot_be_written_for_a_different_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            site = Path(td)
            (site / "snapshots-v2.json").write_text('{"schema":1,"snapshots":[]}')
            with self.assertRaisesRegex(ValueError, "manifest differs"):
                write_validation_receipt(site, self.snapshots(), REVISION)
            self.assertFalse((site / "validation-receipt.json").exists())

    def test_failed_assembly_never_writes_a_receipt_or_replaces_previous_site(self):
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
                (portal / "catalog-selection.json").write_text(json.dumps(catalog_selection({entry["slug"]: entry}, REVISION)))
                cache = root / "cache"
                cache.mkdir()
                shutil.copyfile(archive, cache / entry["asset"])
                if corrupt:
                    (cache / entry["asset"]).write_bytes(b"corrupt")
                old = root / ".build/site"
                old.mkdir(parents=True)
                (old / "index.html").write_bytes(b"previous valid site")
                (old / "validation-receipt.json").write_bytes(b"previous valid receipt")
                expected = "snapshot missing or corrupt" if corrupt else "missing English entry"
                with patch.object(assemble, "ROOT", root), patch.dict(os.environ, {"GITHUB_SHA": REVISION}), \
                     patch.object(sys, "argv", ["assemble.py", "--offline", "--cache", str(cache)]), \
                     patch.object(assemble, "write_validation_receipt", wraps=write_validation_receipt) as writer, \
                     contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(ValueError, expected):
                        assemble.main()
                    writer.assert_not_called()
                self.assertEqual((old / "index.html").read_bytes(), b"previous valid site")
                self.assertEqual((old / "validation-receipt.json").read_bytes(), b"previous valid receipt")


if __name__ == "__main__":
    unittest.main()

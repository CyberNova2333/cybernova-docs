# SPDX-License-Identifier: MIT
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import discovery
import export_source
import pages_transfer
from contract import registry, repository_is_private

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = registry(ROOT / "manifests/projects.json")
RESTRICTED_WEFTALE = {
    **PROJECTS["weftale"],
    "public": False,
    "repository_visibility": "public",
    "transport": "pages",
    "transfer_origin": "https://weftale.cbnv.me",
}
WEFTALE = RESTRICTED_WEFTALE
PUBLIC = PROJECTS["pagehaven"]
COMMIT = "a" * 40
HEAD = "b" * 40


def read_project(project):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "projects.json"
        path.write_text(json.dumps({"schema": 1, "projects": [project]}))
        return registry(path)[project["slug"]]


class SourceVisibilityTests(unittest.TestCase):
    def test_registry_visibility_is_separate_from_archive_category(self):
        live_weftale = PROJECTS["weftale"]
        self.assertIs(live_weftale["public"], True)
        self.assertNotIn("repository_visibility", live_weftale)
        self.assertNotIn("transport", live_weftale)
        self.assertIs(WEFTALE["public"], False)
        self.assertEqual(WEFTALE["repository_visibility"], "public")
        legacy = dict(WEFTALE)
        del legacy["repository_visibility"]
        for project, private in [(WEFTALE, False), (legacy, True),
                                 (dict(WEFTALE, repository_visibility="private"), True), (PUBLIC, False)]:
            with self.subTest(project=project):
                self.assertIs(repository_is_private(read_project(project)), private)

    def test_visibility_requires_approved_combination_and_exact_value(self):
        invalid = [dict(WEFTALE, repository_visibility=v) for v in ("internal", "", None, False, [], {})]
        invalid += [dict(PUBLIC, repository_visibility=v) for v in ("public", "private")]
        invalid += [dict(WEFTALE, public=True), dict(WEFTALE, transport="source"),
                    dict(WEFTALE, slug=PUBLIC["slug"], repository=PUBLIC["repository"])]
        for project in invalid:
            with self.subTest(project=project), self.assertRaises(ValueError):
                read_project(project)

    def test_export_passes_registered_visibility_and_checks_main_before_writing(self):
        legacy = dict(WEFTALE)
        del legacy["repository_visibility"]
        for project, private in [(WEFTALE, False), (legacy, True), (PUBLIC, False)]:
            repo = project["repository"]
            with self.subTest(repo=repo, private=private), tempfile.TemporaryDirectory() as folder:
                out = Path(folder) / "export"
                argv = ["export_source.py", "--checkout", folder, "--output", str(out),
                        "--repository", repo, "--commit", COMMIT]
                with (patch.object(sys, "argv", argv),
                      patch.object(export_source, "registry", return_value={project["slug"]: read_project(project)}),
                      patch.object(export_source, "source_main", return_value=HEAD) as lookup,
                      patch.object(export_source, "ancestor", return_value=False) as ancestor,
                      self.assertRaisesRegex(ValueError, "not on approved main")):
                    export_source.main()
                lookup.assert_called_once_with(repo, private=private)
                ancestor.assert_called_once_with(repo, COMMIT, HEAD)
                self.assertFalse(out.exists())

    def test_guard_passes_registered_visibility_and_rejects_commit_outside_main(self):
        legacy = dict(WEFTALE)
        del legacy["repository_visibility"]
        repo = WEFTALE["repository"]
        env = {"GITHUB_REPOSITORY": repo, "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": COMMIT,
               "GITHUB_RUN_NUMBER": "123"}
        for project, private in [(WEFTALE, False), (legacy, True)]:
            projects = {**PROJECTS, "weftale": read_project(project)}
            with (self.subTest(private=private), patch.dict(os.environ, env),
                  patch.object(pages_transfer, "registry", return_value=projects),
                  patch.object(pages_transfer, "read_pages_pointer", return_value=None),
                  patch.object(pages_transfer, "source_main", return_value=HEAD) as lookup,
                  patch.object(pages_transfer, "ancestor", side_effect=[True, False]) as ancestor,
                  self.assertRaisesRegex(ValueError, "no longer on approved main")):
                pages_transfer.guard()
            lookup.assert_called_once_with(repo, private=private)
            self.assertEqual(ancestor.call_args.args, (repo, COMMIT, HEAD))

    def test_source_main_requires_matching_github_metadata(self):
        repo = WEFTALE["repository"]
        for private in [True, False]:
            info = {"full_name": repo, "private": private, "visibility": "private" if private else "public",
                    "default_branch": "main"}
            with patch.object(discovery, "api", side_effect=[info, {"commit": {"sha": HEAD}}]):
                self.assertEqual(discovery.source_main(repo, private=private), HEAD)
            for wrong in [dict(full_name="other/weftale"), dict(private=not private),
                          dict(private=int(private)), dict(visibility="internal"), dict(default_branch="develop")]:
                with (self.subTest(private=private, wrong=wrong),
                      patch.object(discovery, "api", return_value={**info, **wrong}) as api,
                      self.assertRaises(ValueError)):
                    discovery.source_main(repo, private=private)
                api.assert_called_once_with("repos/" + repo)

    def test_deploy_requires_main_ref_before_transfer(self):
        with (patch.dict(os.environ, {"GITHUB_REPOSITORY": WEFTALE["repository"], "GITHUB_REF": "refs/heads/other"}),
              patch.object(pages_transfer, "read_pages_pointer") as read,
              self.assertRaisesRegex(ValueError, "requires main")):
            pages_transfer.guard()
        read.assert_not_called()

# SPDX-License-Identifier: MIT
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from notify_central import deliver, validate_notice

class DeliveryTests(unittest.TestCase):
    def test_acknowledged_is_noop(self):
        calls = []
        deliver(lambda: calls.append("dispatch"), lambda: True, sleep=lambda _: None)
        self.assertEqual(calls, [])

    def test_coalesced_event_acknowledged_after_retry(self):
        calls = []
        deliver(lambda: calls.append("dispatch"), lambda: len(calls) >= 2, attempts=3, polls=2, sleep=lambda _: None)
        self.assertEqual(calls, ["dispatch", "dispatch"])

    def test_missing_receipt_is_failure(self):
        calls = []
        with self.assertRaises(RuntimeError):
            deliver(lambda: calls.append("dispatch"), lambda: False, attempts=2, polls=1, sleep=lambda _: None)
        self.assertEqual(len(calls), 2)

    def test_notice_bound_to_approved_repo_and_sha(self):
        projects = {"demo": {"repository": "CyberNova2333/demo"}}
        self.assertEqual(validate_notice(projects, "demo", "a"*40), "CyberNova2333/demo")
        for slug, sha in (("private", "a"*40), ("demo", "main"), ("demo", "../x")):
            with self.assertRaises(ValueError):
                validate_notice(projects, slug, sha)

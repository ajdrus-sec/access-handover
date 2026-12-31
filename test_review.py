import copy
import json
from pathlib import Path
import random
import subprocess
import sys
import unittest

from review import markdown, review, trace, unique_keys

ROOT = Path(__file__).parent


class Transfer(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "transfer.json").read_text())

    def test_two_paths(self):
        paths = review(self.case)["before"]["access"]["elin"]["labels.edit"]
        self.assertEqual(paths, [["elin", "packing", "line-team", "label-editors"],
                                 ["elin", "relief", "label-editors"]])

    def test_shared_change_affects_two_colleagues(self):
        result = review(self.case)["proposals"]["shared"]
        self.assertFalse(result["matches"])
        self.assertEqual([x["user"] for x in result["findings"]], ["kim", "omar"])

    def test_transfer_preserves_required_access(self):
        result = review(self.case)["proposals"]["transfer"]
        self.assertTrue(result["matches"])
        self.assertEqual(result["changes"], [{"user": "elin", "right": "labels.edit", "change": "lost"}])
        self.assertEqual(set(result["access"]["elin"]), {"handover.read", "samples.record"})

    def test_removing_only_packing_leaves_relief(self):
        self.case["proposals"]["transfer"]["remove"].pop()
        result = review(self.case)["proposals"]["transfer"]
        self.assertFalse(result["matches"])
        self.assertEqual(result["changes"], [])
        self.assertEqual(result["access"]["elin"]["labels.edit"], [["elin", "relief", "label-editors"]])

    def test_add_and_remove(self):
        self.case["users"]["elin"].remove("quality")
        self.case["proposals"]["transfer"]["add"].append(["elin", "quality"])
        self.assertTrue(review(self.case)["proposals"]["transfer"]["matches"])

    def test_cycle_terminates(self):
        self.case["groups"]["line-team"].append("packing")
        self.assertEqual(len(review(self.case)["before"]["findings"]), 1)

    def test_reject_unknown_group(self):
        self.case["groups"]["packing"].append("missing")
        with self.assertRaisesRegex(ValueError, "Unknown parent"):
            review(self.case)

    def test_require_complete_approval(self):
        del self.case["approved"]["kim"]
        with self.assertRaisesRegex(ValueError, "approved"):
            review(self.case)

    def test_proposals_are_isolated(self):
        original = copy.deepcopy(self.case)
        review(self.case)
        self.assertEqual(self.case, original)

    def test_conflicting_edits(self):
        self.case["proposals"]["transfer"]["add"].append(["elin", "relief"])
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            review(self.case)

    def test_reject_repeated_field(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            json.loads('{"kim": [], "kim": []}', object_pairs_hook=unique_keys)

    def test_no_implicit_access(self):
        self.case["users"]["liv"] = []
        self.assertEqual(review(self.case)["before"]["access"]["liv"], {})

    def test_report_is_current(self):
        saved = (ROOT / "REVIEW.md").read_text(encoding="utf-8").strip()
        self.assertEqual(saved, markdown(review(self.case)))

    def test_exit_status(self):
        for proposal, status in [("transfer", 0), ("shared", 1), ("unknown", 2)]:
            proc = subprocess.run([sys.executable, "review.py", "transfer.json", "--check", proposal],
                                  cwd=ROOT, capture_output=True)
            self.assertEqual(proc.returncode, status)

    def test_random_graphs_against_fixed_point(self):
        rng = random.Random(14)
        groups = [f"g{i}" for i in range(10)]
        for trial in range(250):
            edges = {k: {g for g in groups if rng.random() < 0.18} for k in groups + ["u"]}
            grants = {k: [f"r{i % 4}"] for i, k in enumerate(groups)}
            reachable = set(edges["u"])
            while True:
                more = reachable.union(*(edges[k] for k in reachable))
                if more == reachable:
                    break
                reachable = more
            expected = {r for g in reachable for r in grants[g]}
            result = trace("u", edges, grants)
            self.assertEqual(set(result), expected, trial)
            for right, paths in result.items():
                for path in paths:
                    self.assertIn(right, grants[path[-1]])
                    self.assertEqual(len(path), len(set(path)))
                    self.assertTrue(all(b in edges[a] for a, b in zip(path, path[1:])))

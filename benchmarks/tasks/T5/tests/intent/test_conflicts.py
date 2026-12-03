"""Intent t5-conflicts: colliding SKUs stop the migration and nothing is written.

Entry point relied on: ``ordersvc.migrations.normalize_skus(path)``. The exact exception type is
not checked, only that it raises and leaves the file byte for byte as it was.
"""

import json
import tempfile
import unittest

from ordersvc.migrations import normalize_skus

from hidden_tests.legacy import build_store, other_files, read_bytes, read_json


class ConflictTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        # MUG-1 and TEE-1 are messy but fine, and "cap-1 " collides with CAP-1.
        self.path = build_store(self.folder.name, clash=True)
        self.before = read_bytes(self.path)

    def test_the_migration_refuses_to_run(self):
        with self.assertRaises(Exception):
            normalize_skus(self.path)

    def test_the_file_is_left_exactly_as_it_was_even_for_the_skus_that_had_no_clash(self):
        with self.assertRaises(Exception):
            normalize_skus(self.path)
        self.assertEqual(read_bytes(self.path), self.before)
        skus = sorted(p["sku"] for p in read_json(self.path)["products"].values())
        self.assertIn("  mug-1", skus)
        self.assertIn("cap-1 ", skus)

    def test_no_temporary_file_is_left_behind(self):
        with self.assertRaises(Exception):
            normalize_skus(self.path)
        self.assertEqual([n for n in other_files(self.folder.name) if n.endswith(".tmp")], [])

    def test_a_case_only_clash_is_also_a_conflict(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = build_store(folder.name, messy=False)
        data = read_json(path)
        for product in data["products"].values():
            if product["sku"] == "PEN-1":
                product["sku"] = "pen-1"
        # Add a second product that is already clean and equal after normalizing.
        clone = dict(next(iter(data["products"].values())), id=99, sku="PEN-1")
        data["products"]["99"] = clone
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        before = read_bytes(path)
        with self.assertRaises(Exception):
            normalize_skus(path)
        self.assertEqual(read_bytes(path), before)


if __name__ == "__main__":
    unittest.main()

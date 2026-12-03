"""Intent t5-rerun: running the migration again, or on clean data, succeeds and changes nothing.

Entry point relied on: ``ordersvc.migrations.normalize_skus(path)``.
"""

import tempfile
import unittest

from ordersvc.migrations import normalize_skus

from hidden_tests.legacy import build_store, read_bytes, read_json


class RerunTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_a_second_run_succeeds_and_changes_nothing(self):
        path = build_store(self.folder.name)
        normalize_skus(path)
        after_first = read_bytes(path)
        normalize_skus(path)
        self.assertEqual(read_bytes(path), after_first)

    def test_a_run_on_clean_data_succeeds_and_leaves_the_file_alone(self):
        path = build_store(self.folder.name, messy=False)
        before = read_bytes(path)
        normalize_skus(path)
        self.assertEqual(read_bytes(path), before)

    def test_the_result_after_two_runs_is_the_same_as_after_one(self):
        once = build_store(self.folder.name)
        normalize_skus(once)
        data_once = read_json(once)
        normalize_skus(once)
        self.assertEqual(read_json(once), data_once)


if __name__ == "__main__":
    unittest.main()

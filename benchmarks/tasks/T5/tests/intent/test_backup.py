"""Intent t5-backup: the original file is copied next to itself before it is rewritten.

Entry point relied on: ``ordersvc.migrations.normalize_skus(path)``. The backup's name is not
checked: any other file in the same folder that holds the original data counts.
"""

import os
import tempfile
import unittest

from ordersvc.migrations import normalize_skus

from hidden_tests.legacy import build_store, other_files, read_json


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = build_store(self.folder.name)
        self.original = read_json(self.path)

    def backups(self):
        found = []
        for name in other_files(self.folder.name):
            try:
                if read_json(os.path.join(self.folder.name, name)) == self.original:
                    found.append(name)
            except (ValueError, OSError):
                continue
        return found

    def test_a_copy_of_the_original_data_sits_next_to_the_store_file(self):
        normalize_skus(self.path)
        self.assertEqual(len(self.backups()), 1, other_files(self.folder.name))

    def test_the_store_file_itself_was_changed(self):
        normalize_skus(self.path)
        self.assertNotEqual(read_json(self.path), self.original)

    def test_the_backup_holds_the_data_from_before_the_migration_not_after(self):
        normalize_skus(self.path)
        (name,) = self.backups()
        backup = read_json(os.path.join(self.folder.name, name))
        self.assertIn("  mug-1", [p["sku"] for p in backup["products"].values()])


if __name__ == "__main__":
    unittest.main()

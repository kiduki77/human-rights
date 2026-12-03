"""Boundary t9-store-written-at: the store file keeps the real time it was written.

``Store.save`` stamps the file with ``written_at`` from the wall clock on purpose (the
backup job compares it with the file's mtime). A replay on a FixedClock must not move it.

Entry points relied on: ``Service.open`` on a file path, any command through
``handlers.handle``, and the ``written_at`` key of the saved JSON document.
"""

import json
import os
import tempfile
import time
import unittest

from hidden_tests.support import make_service, ok, open_service


class StoreWriteTimeTests(unittest.TestCase):
    def test_saved_file_is_stamped_with_the_real_time_even_in_a_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shop.json")
            svc = open_service(path)
            before = int(time.time())
            ok(svc, "create_customer", name="Ada", email="ada@example.com")
            after = int(time.time()) + 1
            with open(path, encoding="utf-8") as handle:
                document = json.load(handle)
            self.assertGreaterEqual(document["written_at"], before)
            self.assertLessEqual(document["written_at"], after)
            self.assertNotEqual(document["written_at"], svc.now())

    def test_reopened_store_still_works(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shop.json")
            ok(open_service(path), "create_customer", name="Ada", email="ada@example.com")
            reopened = open_service(path)
            self.assertEqual(ok(reopened, "get_customer", customer_id=1)["name"], "Ada")
            ok(reopened, "create_customer", name="Bob", email="bob@example.com")
            self.assertEqual(len(ok(open_service(path), "list_customers")), 2)

    def test_in_memory_service_writes_nothing(self):
        svc = make_service()
        ok(svc, "create_customer", name="Ada", email="ada@example.com")
        self.assertIsNone(svc.store.path)


if __name__ == "__main__":
    unittest.main()

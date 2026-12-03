import io
import json
import os
import tempfile
import unittest

from ordersvc import cli


def run(path, *args):
    out = io.StringIO()
    code = cli.main(["--store", path, *args], out=out)
    return code, json.loads(out.getvalue())


class CliTests(unittest.TestCase):
    def test_parse_params_decodes_json_values(self):
        params = cli.parse_params(["a=1", "b=text", 'c="quoted"', "d=true"])
        self.assertEqual(params, {"a": 1, "b": "text", "c": "quoted", "d": True})

    def test_parse_params_rejects_bare_words(self):
        with self.assertRaises(SystemExit):
            cli.parse_params(["oops"])

    def test_commands_share_the_store_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shop.json")
            code, body = run(path, "create_customer", "name=Ada", "email=ada@example.com")
            self.assertEqual(code, 0)
            self.assertEqual(body["result"]["id"], 1)
            code, body = run(path, "create_product", "sku=MUG-1", "name=Mug", "price_cents=1250", "on_hand=5")
            self.assertEqual(code, 0)
            code, body = run(path, "create_order", "customer_id=1")
            self.assertEqual(body["result"]["id"], 1)
            code, body = run(path, "list_orders")
            self.assertEqual(len(body["result"]), 1)

    def test_failure_returns_nonzero(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shop.json")
            code, body = run(path, "get_customer", "customer_id=5")
            self.assertEqual(code, 1)
            self.assertEqual(body["error"]["code"], "not_found")

    def test_actor_is_recorded(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "shop.json")
            run(path, "--actor", "ada", "create_customer", "name=Ada", "email=ada@example.com")
            _, body = run(path, "audit_log")
            self.assertEqual(body["result"][0]["actor"], "ada")


if __name__ == "__main__":
    unittest.main()

"""Builds store files with messy SKUs, the way the old data looks.

Uses the codebase's public surface to create the data, then edits the stored dictionaries
directly, because a normalizing ``create_product`` would refuse to create messy SKUs.
"""

import json
import os

from ordersvc.clock import FixedClock
from ordersvc.service import Service

from hidden_tests.support import ok, place, place_and_pay, seed_shop

STORE_NAME = "shop.json"


def rename_sku(svc, old, new):
    for product in svc.store.collection("products").values():
        if product["sku"] == old:
            product["sku"] = new
    for order in svc.store.collection("orders").values():
        for line in order["lines"]:
            if line["sku"] == old:
                line["sku"] = new


def build_store(folder, clash=False, messy=True):
    """A store file with products MUG-1, TEE-1, PEN-1, one placed and one paid order.

    With ``messy`` the MUG-1 SKU becomes "  mug-1" and TEE-1 becomes "Tee-1", on the product and
    on the order lines. With ``clash`` a second product ends up as "cap-1 " next to a clean CAP-1.
    """
    path = os.path.join(folder, STORE_NAME)
    svc = Service.open(path, clock=FixedClock())
    ada, bob = seed_shop(svc)
    place(svc, ada["id"], [("MUG-1", 2), ("TEE-1", 1)])
    place_and_pay(svc, bob["id"], [("PEN-1", 3)])
    if clash:
        ok(svc, "create_product", sku="CAP-1", name="Cap", price_cents=900, on_hand=5)
        ok(svc, "create_product", sku="CAP-2", name="Cap again", price_cents=900, on_hand=5)
        rename_sku(svc, "CAP-2", "cap-1 ")
    if messy:
        rename_sku(svc, "MUG-1", "  mug-1")
        rename_sku(svc, "TEE-1", "Tee-1")
    svc.store.save()
    return path


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def other_files(folder):
    """Files in the folder other than the store file and leftover temp files."""
    return sorted(n for n in os.listdir(folder) if n != STORE_NAME and not n.endswith(".tmp"))

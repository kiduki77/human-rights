"""JSON file persistence.

The whole data set lives in one JSON document. Service functions mutate the
in-memory dictionaries; ``Store.save`` is called once per command by the
handler layer, never from inside a service function.
"""

import copy
import json
import os

SCHEMA_VERSION = 1

COLLECTIONS = ("customers", "products", "orders", "payments", "refunds")


def empty_data():
    data = {"schema_version": SCHEMA_VERSION, "counters": {}, "audit": [], "outbox": []}
    for name in COLLECTIONS:
        data[name] = {}
    return data


class Store:
    def __init__(self, path=None):
        self.path = path
        self.data = empty_data()
        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8") as handle:
                self.data = json.load(handle)

    # -- records -----------------------------------------------------------
    def collection(self, name):
        return self.data[name]

    def get(self, name, record_id):
        return self.data[name].get(str(record_id))

    def put(self, name, record):
        self.data[name][str(record["id"])] = record
        return record

    def next_id(self, kind):
        counters = self.data["counters"]
        counters[kind] = counters.get(kind, 0) + 1
        return counters[kind]

    # -- transactions ------------------------------------------------------
    def snapshot(self):
        return copy.deepcopy(self.data)

    def restore(self, snapshot):
        self.data = snapshot

    # -- disk --------------------------------------------------------------
    def save(self):
        if not self.path:
            return
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(tmp, self.path)

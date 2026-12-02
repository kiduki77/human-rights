"""Settings taken from the environment."""

import os

STORE_ENV = "ORDERSVC_STORE"
ACTOR_ENV = "ORDERSVC_ACTOR"


def default_store_path():
    return os.environ.get(STORE_ENV, "shop.json")


def default_actor():
    return os.environ.get(ACTOR_ENV, "cli")

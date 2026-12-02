"""The service context passed as the first argument to every service function."""

from .clock import SystemClock
from .payments import FakeGateway
from .store import Store


class Service:
    def __init__(self, store, clock=None, gateway=None, actor="system"):
        self.store = store
        self.clock = clock or SystemClock()
        self.gateway = gateway or FakeGateway()
        self.actor = actor

    @classmethod
    def open(cls, path, **kwargs):
        return cls(Store(path), **kwargs)

    @classmethod
    def in_memory(cls, **kwargs):
        return cls(Store(None), **kwargs)

    def now(self):
        return self.clock.now()

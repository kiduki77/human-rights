"""Error types raised by the service layer.

Every error carries a short machine readable ``code`` and a human readable
message. Handlers turn these into the error envelope; anything else that
escapes a service function is a bug and is reported as ``internal``.
"""


class ServiceError(Exception):
    code = "service_error"

    def __init__(self, message, **details):
        super().__init__(message)
        self.message = message
        self.details = details

    def to_dict(self):
        body = {"code": self.code, "message": self.message}
        if self.details:
            body["details"] = dict(self.details)
        return body


class ValidationError(ServiceError):
    code = "invalid"


class NotFoundError(ServiceError):
    code = "not_found"


class ConflictError(ServiceError):
    code = "conflict"


class StateError(ServiceError):
    code = "bad_state"


class StockError(ServiceError):
    code = "out_of_stock"


class PaymentError(ServiceError):
    code = "payment_failed"

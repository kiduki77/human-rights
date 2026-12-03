"""Customer records."""

import logging

from . import audit
from .errors import ConflictError, NotFoundError, ValidationError

log = logging.getLogger("ordersvc.customers")

TIERS = ("standard", "silver", "gold")


def _clean_email(email):
    if not isinstance(email, str) or "@" not in email or email.startswith("@") or email.endswith("@"):
        raise ValidationError("email is not valid")
    return email.strip().lower()


def _email_taken(svc, email, except_id=None):
    for customer in svc.store.collection("customers").values():
        if customer["email"] == email and customer["id"] != except_id:
            return True
    return False


def create_customer(svc, name, email, tier="standard"):
    if not isinstance(name, str) or not name.strip():
        raise ValidationError("name must not be empty")
    if tier not in TIERS:
        raise ValidationError(f"tier {tier} is not known")
    email = _clean_email(email)
    if _email_taken(svc, email):
        raise ConflictError(f"email {email} is already registered")
    customer = {
        "id": svc.store.next_id("customer"),
        "name": name.strip(),
        "email": email,
        "tier": tier,
        "created_at": svc.now(),
    }
    svc.store.put("customers", customer)
    audit.record(svc, "customer.created", "customer", customer["id"], tier=tier)
    log.info("customer_created customer=%s tier=%s", customer["id"], tier)
    return customer


def get_customer(svc, customer_id):
    customer = svc.store.get("customers", customer_id)
    if customer is None:
        raise NotFoundError(f"customer {customer_id} not found")
    return customer


def list_customers(svc, tier=None):
    found = []
    for customer in svc.store.collection("customers").values():
        if tier is not None and customer["tier"] != tier:
            continue
        found.append(customer)
    return sorted(found, key=lambda c: c["id"])


def set_tier(svc, customer_id, tier):
    customer = get_customer(svc, customer_id)
    if tier not in TIERS:
        raise ValidationError(f"tier {tier} is not known")
    previous = customer["tier"]
    customer["tier"] = tier
    audit.record(svc, "customer.tier_changed", "customer", customer["id"], previous=previous, tier=tier)
    log.info("customer_tier_changed customer=%s from=%s to=%s", customer["id"], previous, tier)
    return customer


def update_email(svc, customer_id, email):
    customer = get_customer(svc, customer_id)
    email = _clean_email(email)
    if _email_taken(svc, email, except_id=customer["id"]):
        raise ConflictError(f"email {email} is already registered")
    previous = customer["email"]
    customer["email"] = email
    audit.record(svc, "customer.email_changed", "customer", customer["id"], previous=previous)
    log.info("customer_email_changed customer=%s", customer["id"])
    return customer

import unittest

from ordersvc import audit, customers
from ordersvc.errors import ConflictError, NotFoundError, ValidationError

from tests.support import make_service


class CustomerTests(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()

    def test_create_normalizes_and_records(self):
        customer = customers.create_customer(self.svc, " Ada ", "Ada@Example.COM")
        self.assertEqual(customer["name"], "Ada")
        self.assertEqual(customer["email"], "ada@example.com")
        self.assertEqual(customer["tier"], "standard")
        self.assertEqual(customer["created_at"], self.svc.now())
        self.assertEqual(len(audit.events(self.svc, "customer", customer["id"])), 1)

    def test_validation(self):
        with self.assertRaises(ValidationError):
            customers.create_customer(self.svc, "", "a@example.com")
        with self.assertRaises(ValidationError):
            customers.create_customer(self.svc, "Ada", "not-an-email")
        with self.assertRaises(ValidationError):
            customers.create_customer(self.svc, "Ada", "a@example.com", tier="platinum")

    def test_duplicate_email_conflicts_case_insensitively(self):
        customers.create_customer(self.svc, "Ada", "ada@example.com")
        with self.assertRaises(ConflictError):
            customers.create_customer(self.svc, "Other", "ADA@example.com")

    def test_get_missing(self):
        with self.assertRaises(NotFoundError) as caught:
            customers.get_customer(self.svc, 99)
        self.assertEqual(caught.exception.message, "customer 99 not found")

    def test_set_tier_audits_previous_value(self):
        customer = customers.create_customer(self.svc, "Ada", "ada@example.com")
        customers.set_tier(self.svc, customer["id"], "gold")
        event = audit.events(self.svc, "customer", customer["id"])[-1]
        self.assertEqual(event["action"], "customer.tier_changed")
        self.assertEqual(event["details"]["previous"], "standard")

    def test_update_email(self):
        first = customers.create_customer(self.svc, "Ada", "ada@example.com")
        customers.create_customer(self.svc, "Bob", "bob@example.com")
        customers.update_email(self.svc, first["id"], "ada@new.example.com")
        self.assertEqual(customers.get_customer(self.svc, first["id"])["email"], "ada@new.example.com")
        with self.assertRaises(ConflictError):
            customers.update_email(self.svc, first["id"], "bob@example.com")
        customers.update_email(self.svc, first["id"], "ada@new.example.com")  # own address is fine

    def test_list_filters_by_tier(self):
        customers.create_customer(self.svc, "Ada", "ada@example.com")
        customers.create_customer(self.svc, "Bob", "bob@example.com", tier="gold")
        self.assertEqual([c["name"] for c in customers.list_customers(self.svc)], ["Ada", "Bob"])
        self.assertEqual([c["name"] for c in customers.list_customers(self.svc, "gold")], ["Bob"])


if __name__ == "__main__":
    unittest.main()

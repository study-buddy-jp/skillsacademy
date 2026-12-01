import json
import unittest
from unittest.mock import patch

import main


class PaymentFulfillmentRetryTests(unittest.TestCase):
    def test_only_idempotent_fulfilments_are_retried(self):
        row = {"skill": "cv_service:basic", "email": "member@example.com"}
        with patch.object(main, "apply_payment_fulfillment") as apply:
            main.retry_safe_payment_fulfillment(row, "checkout-1")
            apply.assert_called_once_with(row, "checkout-1")

        for skill in ("coin_topup:20", "chatbot_starter:my-business", "community_premium"):
            with self.subTest(skill=skill), patch.object(main, "apply_payment_fulfillment") as apply:
                main.retry_safe_payment_fulfillment({"skill": skill}, "checkout-2")
                apply.assert_not_called()

    def test_list_fee_uses_stable_product_id_on_callback_retry(self):
        row = {
            "email": "owner@example.com",
            "skill": "list_fee:" + json.dumps({
                "email": "owner@example.com", "title": "Template", "desc": "A template",
                "price": 100, "link": "https://example.com",
            }),
        }
        with patch.object(main, "db_select", side_effect=[[], [{"id": "existing"}]]) as select, \
             patch.object(main, "db_insert") as insert:
            main.apply_payment_fulfillment(row, "checkout-list-1")
            first_id = insert.call_args.args[1]["id"]
            main.apply_payment_fulfillment(row, "checkout-list-1")

        self.assertEqual(select.call_count, 2)
        self.assertEqual(insert.call_count, 1)
        self.assertEqual(len(first_id), 32)

    def test_sponsored_job_uses_stable_id_on_callback_retry(self):
        row = {
            "email": "owner@example.com",
            "skill": "sponsor_job:" + json.dumps({
                "tier": "featured", "title": "Designer", "company": "Example",
                "desc": "Remote role", "link": "https://example.com/apply",
                "email": "owner@example.com",
            }),
        }
        with patch.object(main, "db_select", side_effect=[[], [{"id": "existing"}]]) as select, \
             patch.object(main, "db_insert") as insert:
            main.apply_payment_fulfillment(row, "checkout-job-1")
            first_id = insert.call_args.args[1]["id"]
            main.apply_payment_fulfillment(row, "checkout-job-1")

        self.assertEqual(select.call_count, 2)
        self.assertEqual(insert.call_count, 1)
        self.assertEqual(len(first_id), 32)


if __name__ == "__main__":
    unittest.main()

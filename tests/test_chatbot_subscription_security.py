import unittest
from unittest.mock import patch

import main


class ChatbotSubscriptionSecurityTests(unittest.TestCase):
    def test_client_cannot_activate_a_subscription_without_payment_callback(self):
        client = main.app.test_client()
        with patch.object(main, "APP_TOKEN", "test-app-token"), \
             patch.object(main, "user_email", return_value="owner@example.com"), \
             patch.object(main, "db_update") as update:
            response = client.post(
                "/chatbot/activate",
                json={"token": "session-token", "slug": "my-business", "plan": "pro"},
                headers={"X-App-Token": "test-app-token"},
            )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.get_json()["code"], "verified_payment_required")
        update.assert_not_called()


if __name__ == "__main__":
    unittest.main()

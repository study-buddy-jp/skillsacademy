import unittest
from unittest.mock import patch

import main


class PublicChatRateLimitTests(unittest.TestCase):
    def test_chatbot_returns_429_when_bot_ip_limit_is_reached(self):
        client = main.app.test_client()
        bot = {
            "slug": "shop-bot",
            "email": "owner@example.com",
            "business_name": "Shop",
            "active": True,
            "plan_expires": "9999-12-31",
            "contact": "+254700000000",
            "language": "English",
            "description": "A shop",
            "products": "Tea - KSh 50",
        }
        with patch.object(main, "db_select", return_value=[bot]), \
             patch.object(main, "count_attempts", return_value=30), \
             patch.object(main, "log_attempt") as log_attempt:
            response = client.post("/chatbot/chat", json={
                "slug": "shop-bot",
                "message": "Hello",
                "history": [],
            })

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.get_json()["error"], "chat_rate_limited")
        log_attempt.assert_not_called()


if __name__ == "__main__":
    unittest.main()

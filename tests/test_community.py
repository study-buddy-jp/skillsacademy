import time
import unittest
from unittest.mock import patch

import main


class CommunityApiTests(unittest.TestCase):
    def setUp(self):
        self.client = main.app.test_client()
        self.headers = {"X-App-Token": "test-app-token"}

    def test_post_requires_signed_in_user_and_persists_post(self):
        def select(table, params=None):
            if table == "sessions":
                return [{"email": "member@example.com", "created_ts": int(time.time())}]
            if table == "users":
                return [{"email": "member@example.com", "name": "Test Member"}]
            return []

        with patch.object(main, "APP_TOKEN", "test-app-token"), \
             patch.object(main, "db_select", side_effect=select), \
             patch.object(main, "db_insert") as insert:
            response = self.client.post(
                "/community/post",
                json={"token": "session-token", "text": "I offer graphic design services",
                      "post_type": "offer", "skill": "Graphic design"},
                headers=self.headers,
            )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])
        saved = insert.call_args.args[1]
        self.assertEqual(saved["email"], "member@example.com")
        self.assertEqual(saved["post_type"], "offer")
        self.assertEqual(saved["text"], "I offer graphic design services")

    def test_post_rejects_invalid_type(self):
        def select(table, params=None):
            if table == "sessions":
                return [{"email": "member@example.com", "created_ts": int(time.time())}]
            return []

        with patch.object(main, "APP_TOKEN", "test-app-token"), \
             patch.object(main, "db_select", side_effect=select), \
             patch.object(main, "db_insert") as insert:
            response = self.client.post(
                "/community/post",
                json={"token": "session-token", "text": "A valid length post", "post_type": "spam"},
                headers=self.headers,
            )

        self.assertEqual(response.status_code, 400)
        insert.assert_not_called()

    def test_list_returns_posts_with_like_counts(self):
        post = {"id": "post-1", "email": "member@example.com", "name": "Test Member",
                "post_type": "general", "text": "Hello community", "price": "", "skill": "",
                "show_wa": False, "whatsapp": "", "created_ts": 123}
        with patch.object(main, "APP_TOKEN", "test-app-token"), \
             patch.object(main, "db_select", return_value=[post]), \
             patch.object(main, "db_all", return_value=[{"post_id": "post-1"}, {"post_id": "post-1"}]):
            response = self.client.post("/community/list", json={}, headers=self.headers)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["posts"][0]["likes"], 2)


if __name__ == "__main__":
    unittest.main()

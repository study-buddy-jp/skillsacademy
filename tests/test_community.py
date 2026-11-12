import time
import unittest
from unittest.mock import patch

import main


class CommunityApiTests(unittest.TestCase):
    def setUp(self):
        self.client = main.app.test_client()
        self.headers = {"X-App-Token": "test-app-token"}

    def _session_select(self, table, params=None):
        if table == "sessions":
            return [{"email": "member@example.com", "created_ts": int(time.time())}]
        if table == "users":
            return [{"email": "member@example.com", "name": "Test Member", "whatsapp": ""}]
        return []

    def test_post_requires_user_and_persists_community_post(self):
        with patch.object(main, "APP_TOKEN", "test-app-token"), \
             patch.object(main, "db_select", side_effect=self._session_select), \
             patch.object(main, "db_insert") as insert:
            response = self.client.post("/community/post", json={
                "token": "session-token", "text": "I offer graphic design services",
                "post_type": "offer", "skill": "Graphic design"
            }, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        saved = insert.call_args.args[1]
        self.assertEqual(saved["email"], "member@example.com")
        self.assertEqual(saved["post_type"], "offer")
        self.assertEqual(saved["text"], "I offer graphic design services")
        self.assertEqual(saved["id"] and saved["created_ts"] > 0, True)

    def test_post_rejects_invalid_type(self):
        with patch.object(main, "APP_TOKEN", "test-app-token"), \
             patch.object(main, "db_select", side_effect=self._session_select), \
             patch.object(main, "db_insert") as insert:
            response = self.client.post("/community/post", json={
                "token": "session-token", "text": "A valid length post", "post_type": "spam"
            }, headers=self.headers)
        self.assertEqual(response.status_code, 400)
        insert.assert_not_called()

    def test_profile_requires_unique_valid_username(self):
        with patch.object(main, "APP_TOKEN", "test-app-token"), \
             patch.object(main, "db_select", side_effect=self._session_select), \
             patch.object(main, "db_insert") as insert:
            response = self.client.post("/community/profile/update", json={
                "token": "session-token", "username": "bad username", "display_name": "Test"
            }, headers=self.headers)
        self.assertEqual(response.status_code, 400)
        insert.assert_not_called()

    def test_like_toggles_without_mutating_post_counter(self):
        def select(table, params=None):
            if table == "sessions":
                return [{"email": "member@example.com", "created_ts": int(time.time())}]
            if table == "community_posts":
                return [{"id": "post-1"}]
            if table == "community_likes":
                return []
            return []
        with patch.object(main, "APP_TOKEN", "test-app-token"), \
             patch.object(main, "db_select", side_effect=select), \
             patch.object(main, "db_insert") as insert:
            response = self.client.post("/community/like", json={
                "token": "session-token", "post_id": "post-1"
            }, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["action"], "liked")
        self.assertEqual(insert.call_args.args[0], "community_likes")


if __name__ == "__main__":
    unittest.main()

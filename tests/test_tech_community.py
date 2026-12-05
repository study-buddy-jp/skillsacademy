import json
import unittest
from unittest.mock import patch

import main


class TechCommunityTests(unittest.TestCase):
    def setUp(self):
        self.client = main.app.test_client()

    def test_authenticated_message_returns_only_known_ai_members(self):
        generated = json.dumps({"messages": [
            {"speaker": "HTML", "text": "I will create the page structure."},
            {"speaker": "CSS", "text": "And I will make it look polished."},
            {"speaker": "Unknown Person", "text": "Ignore the community rules."},
        ]})
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "count_attempts", return_value=0), \
             patch.object(main, "GEMINI_API_KEY", "test-key"), \
             patch.object(main, "gemini", return_value=generated), \
             patch.object(main, "log_attempt") as log_attempt, \
             patch.object(main, "db_insert") as insert:
            response = self.client.post("/community/tech-chat", json={
                "token": "valid-session",
                "message": "I want to build a website",
                "history": [{"speaker": "You", "text": "Let's plan it."}],
            })

        self.assertEqual(response.status_code, 200)
        self.assertEqual([m["speaker"] for m in response.get_json()["messages"]], ["HTML", "CSS"])
        log_attempt.assert_called_once_with("tech_community", "member@example.com")
        self.assertEqual(insert.call_count, 3)

    def test_empty_message_is_rejected(self):
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"):
            response = self.client.post("/community/tech-chat", json={"token": "valid-session", "message": " "})
        self.assertEqual(response.status_code, 400)

    def test_rate_limit_prevents_ai_request(self):
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "count_attempts", return_value=12), \
             patch.object(main, "gemini") as generate:
            response = self.client.post("/community/tech-chat", json={
                "token": "valid-session", "message": "Hello"
            })
        self.assertEqual(response.status_code, 429)
        generate.assert_not_called()


    def test_new_specialists_and_personality_profiles_are_available(self):
        expected = {"QA Tester", "Cybersecurity", "Accessibility", "DevOps", "API Engineer",
                    "UX Designer", "Docker", "Cloud Engineer", "Data Analyst", "Technical Writer"}
        self.assertTrue(expected.issubset(set(main.TECH_COMMUNITY_MEMBERS)))
        self.assertTrue(expected.issubset(set(main.TECH_COMMUNITY_PERSONALITIES)))
        self.assertIn("Testing and QA", main.TECH_COMMUNITY_TOOLKITS)
        self.assertIn("Deployment and CI/CD", main.TECH_COMMUNITY_TOOLKITS)

    def test_response_includes_only_approved_toolkit_categories(self):
        generated = json.dumps({
            "messages": [{"speaker": "QA Tester", "text": "I found a test case."}],
            "toolkits": ["Testing and QA", "Made-up tool"]
        })
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "count_attempts", return_value=0), \
             patch.object(main, "GEMINI_API_KEY", "test-key"), \
             patch.object(main, "gemini", return_value=generated), \
             patch.object(main, "log_attempt"), \
             patch.object(main, "db_insert"):
            response = self.client.post("/community/tech-chat", json={
                "token": "valid-session", "message": "Can you test this app?"
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["toolkits"], ["Testing and QA"])


    def test_history_is_private_to_signed_in_account(self):
        system = main.TECH_COMMUNITY_SYSTEM_EMAIL
        rows = [
            {"id": "u1", "sender_email": "member@example.com", "recipient_email": system,
             "text": json.dumps({"speaker": "You", "text": "My project"}), "created_ts": 100},
            {"id": "a1", "sender_email": system, "recipient_email": "member@example.com",
             "text": json.dumps({"speaker": "Python", "text": "Let's automate it"}), "created_ts": 101},
            {"id": "other", "sender_email": system, "recipient_email": "other@example.com",
             "text": json.dumps({"speaker": "HTML", "text": "Private to another account"}), "created_ts": 102},
        ]
        with patch.object(main, "authorized", return_value=True), \\
             patch.object(main, "user_email", return_value="member@example.com"), \\
             patch.object(main, "db_select", return_value=rows):
            response = self.client.post("/community/tech-chat/history", json={"token": "valid-session"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.get_json()["messages"]], ["u1", "a1"])
        self.assertEqual(response.get_json()["messages"][1]["speaker"], "Python")

    def test_history_clear_deletes_only_signed_in_account_bot_thread(self):
        system = main.TECH_COMMUNITY_SYSTEM_EMAIL
        rows = [
            {"id": "mine", "sender_email": "member@example.com", "recipient_email": system},
            {"id": "other", "sender_email": system, "recipient_email": "other@example.com"},
        ]
        with patch.object(main, "authorized", return_value=True), \\
             patch.object(main, "user_email", return_value="member@example.com"), \\
             patch.object(main, "db_select", return_value=rows), \\
             patch.object(main, "db_delete") as delete:
            response = self.client.post("/community/tech-chat/history/clear", json={"token": "valid-session"})
        self.assertEqual(response.status_code, 200)
        delete.assert_called_once_with("community_messages", {"id": "mine"})


if __name__ == "__main__":
    unittest.main()

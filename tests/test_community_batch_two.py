import unittest
from unittest.mock import patch

import main


class CommunityBatchTwoSecurityTests(unittest.TestCase):
    def setUp(self):
        self.client = main.app.test_client()

    def _auth(self):
        return (
            patch.object(main, "authorized", return_value=True),
            patch.object(main, "user_email", return_value="member@example.com"),
        )

    def test_private_profile_requires_follow_relationship(self):
        with patch.object(main, "db_select", return_value=[]):
            self.assertFalse(main._dgs_can_contact_private_profile(
                "member@example.com",
                {"email": "private@example.com", "is_private": True},
            ))
        with patch.object(main, "db_select", return_value=[{"follower_email": "member@example.com"}]):
            self.assertTrue(main._dgs_can_contact_private_profile(
                "member@example.com",
                {"email": "private@example.com", "is_private": True},
            ))

    def test_private_dm_history_is_denied_without_follow(self):
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "db_select", side_effect=[
                 [{"email": "private@example.com", "is_private": True}],
                 [],
             ]):
            response = self.client.post("/community/messages/list", json={
                "token": "session-token", "peer_username": "private"
            })
        self.assertEqual(response.status_code, 403)

    def test_moderator_cannot_appoint_another_moderator(self):
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="moderator@example.com"), \
             patch.object(main, "_dgs_group_rows", return_value=[]), \
             patch.object(main, "_dgs_group_map", return_value={
                 "group-1": {"status": "active", "owner_email": "owner@example.com"}
             }), \
             patch.object(main, "_dgs_group_member", return_value={"role": "moderator"}), \
             patch.object(main, "_dgs_group_write") as write:
            response = self.client.post("/community/chat/groups/manage", json={
                "token": "session-token", "group_id": "group-1",
                "action": "promote", "username": "member2"
            })
        self.assertEqual(response.status_code, 403)
        write.assert_not_called()

    def test_member_report_requires_a_real_target(self):
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "db_select", return_value=[]), \
             patch.object(main, "_dgs_group_write") as write:
            response = self.client.post("/community/chat/report", json={
                "token": "session-token", "report_type": "member",
                "username": "does-not-exist", "reason": "Please review this member."
            })
        self.assertEqual(response.status_code, 400)
        write.assert_not_called()

    def test_group_typing_poll_does_not_clear_the_current_users_typing_state(self):
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "_dgs_group_rows", return_value=[]), \
             patch.object(main, "_dgs_group_map", return_value={
                 "group-1": {"status": "active"}
             }), \
             patch.object(main, "_dgs_group_member", return_value={"role": "member"}), \
             patch.object(main, "db_insert") as insert, \
             patch.object(main, "db_update") as update:
            response = self.client.post("/community/chat/typing", json={
                "token": "session-token", "group_id": "group-1"
            })
        self.assertEqual(response.status_code, 200)
        insert.assert_not_called()
        update.assert_not_called()

    def test_specialist_history_is_account_and_specialist_scoped(self):
        rows = [{
            "id": "python-1",
            "sender_email": "member@example.com",
            "recipient_email": "specialist-python@dgs.internal",
            "text": '{"specialist":"Python","speaker":"You","text":"Help me automate a task."}',
            "created_ts": 100,
        }, {
            "id": "other-specialist",
            "sender_email": "member@example.com",
            "recipient_email": "specialist-python@dgs.internal",
            "text": '{"specialist":"CSS","speaker":"You","text":"Do not show this in Python chat."}',
            "created_ts": 101,
        }]
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "db_select", return_value=rows) as select:
            response = self.client.post("/community/tech-chat/specialist/history", json={
                "token": "session-token", "specialist": "Python"
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual([m["id"] for m in response.get_json()["messages"]], ["python-1"])
        query = select.call_args.args[1]["or"]
        self.assertIn("member@example.com", query)
        self.assertIn("specialist-python@dgs.internal", query)


if __name__ == "__main__":
    unittest.main()

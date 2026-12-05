import unittest
from unittest.mock import patch

import main


class CommunityBatchFourIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.client = main.app.test_client()

    def test_marking_notifications_read_is_scoped_to_authenticated_recipient(self):
        owned = [{"id": "mine-1"}, {"id": "mine-2"}]
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "db_select", return_value=owned) as select, \
             patch.object(main, "db_update") as update:
            response = self.client.post("/community/notifications/read", json={
                "token": "session-token", "ids": ["mine-1", "someone-elses-id"],
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(select.call_args.args[1]["recipient_email"], "eq.member@example.com")
        self.assertEqual(update.call_count, 2)
        self.assertEqual(
            {call.args[1]["id"] for call in update.call_args_list},
            {"mine-1", "mine-2"},
        )
        for call in update.call_args_list:
            self.assertEqual(call.args[0], "community_notifications")
            self.assertEqual(call.args[1]["recipient_email"], "member@example.com")
            self.assertIn("read_ts", call.args[2])

    def test_report_queue_remains_admin_only(self):
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "is_admin", return_value=False), \
             patch.object(main, "_dgs_group_rows") as group_rows:
            response = self.client.post("/community/chat/reports", json={
                "token": "session-token",
            })
        self.assertEqual(response.status_code, 403)
        group_rows.assert_not_called()

    def test_non_member_cannot_read_private_group_attachments(self):
        rows = [({"id": "group-1"}, {"kind": "group", "group_id": "group-1", "status": "active"})]
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="outsider@example.com"), \
             patch.object(main, "_dgs_group_rows", return_value=rows), \
             patch.object(main, "_dgs_group_map", return_value={"group-1": {"status": "active"}}), \
             patch.object(main, "_dgs_group_member", return_value=None), \
             patch.object(main, "_dgs_signed_media_url") as sign:
            response = self.client.post("/community/chat/groups/messages", json={
                "token": "session-token", "group_id": "group-1",
            })
        self.assertEqual(response.status_code, 403)
        sign.assert_not_called()

    def test_group_members_receive_signed_links_for_private_attachments(self):
        rows = [
            ({"id": "group-row-1", "created_ts": 123}, {
                "kind": "group_message", "group_id": "group-1",
                "sender_email": "owner@example.com", "text": "See the file",
                "media_path": "owner_at_example.com/report.pdf", "media_type": "file",
                "file_name": "report.pdf", "created_ts": 123,
            }),
        ]
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "_dgs_group_rows", return_value=rows), \
             patch.object(main, "_dgs_group_map", return_value={"group-1": {"status": "active"}}), \
             patch.object(main, "_dgs_group_member", return_value={"role": "member"}), \
             patch.object(main, "_dgs_group_profile", return_value={"display_name": "Owner", "username": "owner"}), \
             patch.object(main, "_dgs_signed_media_url", return_value="https://signed.example/report") as sign:
            response = self.client.post("/community/chat/groups/messages", json={
                "token": "session-token", "group_id": "group-1",
            })
        self.assertEqual(response.status_code, 200)
        message = response.get_json()["messages"][0]
        self.assertEqual(message["media_url"], "https://signed.example/report")
        self.assertEqual(message["file_name"], "report.pdf")
        sign.assert_called_once_with("owner_at_example.com/report.pdf")


if __name__ == "__main__":
    unittest.main()

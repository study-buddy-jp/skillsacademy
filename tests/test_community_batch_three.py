import base64
import json
import unittest
from unittest.mock import Mock, patch

import main


class CommunityBatchThreeTests(unittest.TestCase):
    def setUp(self):
        self.client = main.app.test_client()

    def test_notifications_support_paging_and_only_return_current_account_rows(self):
        notifications = [{
            "id": "notification-1", "actor_email": "actor@example.com",
            "kind": "message", "message": "New message", "created_ts": 10,
            "read_ts": None,
        }]
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "db_select", side_effect=[notifications, [{"id": "notification-1"}, {"id": "notification-2"}], [{
                 "email": "actor@example.com", "username": "actor",
                 "display_name": "Actor", "avatar_url": "",
             }]] ) as select:
            response = self.client.post("/community/notifications/list", json={
                "token": "session-token", "limit": 20, "offset": 40,
            })
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["unread_count"], 2)
        self.assertNotIn("actor_email", data["notifications"][0])
        self.assertEqual(data["notifications"][0]["actor"]["username"], "actor")
        self.assertEqual(select.call_args_list[0].args[1]["limit"], "20")
        self.assertEqual(select.call_args_list[0].args[1]["offset"], "40")
        self.assertEqual(select.call_args_list[1].args[1]["recipient_email"], "eq.member@example.com")

    def test_document_upload_is_private_and_returns_sanitized_filename(self):
        response_obj = Mock()
        response_obj.raise_for_status.return_value = None
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "SUPABASE_URL", "https://supabase.example"), \
             patch.object(main, "_dgs_ensure_private_media_bucket"), \
             patch.object(main, "_dgs_signed_media_url", return_value="https://signed.example/file"), \
             patch.object(main.requests, "post", return_value=response_obj) as upload:
            response = self.client.post("/community/media/upload", json={
                "token": "session-token",
                "file_b64": base64.b64encode(b"%PDF-1.4 test").decode("ascii"),
                "mime_type": "application/pdf",
                "file_name": "../../private report.pdf",
            })
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["media_type"], "file")
        self.assertEqual(data["file_name"], "private report.pdf")
        self.assertTrue(data["media_path"].startswith("member_at_example.com/"))
        self.assertIn("/object/community-private-media/", upload.call_args.args[0])

    def test_dm_rejects_private_attachment_path_owned_by_another_account(self):
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="sender@example.com"), \
             patch.object(main, "db_select", return_value=[{
                 "email": "recipient@example.com", "is_private": False,
             }]), \
             patch.object(main, "_dgs_can_contact_private_profile", return_value=True), \
             patch.object(main, "_dgs_chat_is_blocked", return_value=False), \
             patch.object(main, "db_insert") as insert:
            response = self.client.post("/community/messages/send", json={
                "token": "session-token", "peer_username": "recipient",
                "media_path": "other_at_example.com/report.pdf",
                "media_type": "file", "mime_type": "application/pdf",
                "file_name": "report.pdf",
            })
        self.assertEqual(response.status_code, 400)
        insert.assert_not_called()

    def test_group_message_report_does_not_require_a_direct_message_username(self):
        rows = [({"id": "message-1"}, {
            "kind": "group_message", "group_id": "group-1",
        })]
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "_dgs_group_rows", return_value=rows), \
             patch.object(main, "_dgs_group_map", return_value={
                 "group-1": {"status": "active"},
             }), \
             patch.object(main, "_dgs_group_member", return_value={"role": "member"}), \
             patch.object(main, "_dgs_group_write") as write:
            response = self.client.post("/community/chat/report", json={
                "token": "session-token", "report_type": "message",
                "group_id": "group-1", "message_id": "message-1",
                "reason": "Please review this message.",
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(write.call_args.args[1]["message_id"], "message-1")

    def test_member_cannot_report_their_own_account(self):
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="member@example.com"), \
             patch.object(main, "db_select", return_value=[{
                 "email": "member@example.com",
             }]), \
             patch.object(main, "_dgs_group_write") as write:
            response = self.client.post("/community/chat/report", json={
                "token": "session-token", "report_type": "member",
                "username": "self", "reason": "Self report.",
            })
        self.assertEqual(response.status_code, 400)
        write.assert_not_called()


if __name__ == "__main__":
    unittest.main()

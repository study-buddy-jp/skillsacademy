import unittest
from unittest.mock import patch

import main


class CommunityPrivateMediaTests(unittest.TestCase):
    def setUp(self):
        self.client = main.app.test_client()

    def test_dm_cannot_attach_another_accounts_private_media_path(self):
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="sender@example.com"), \
             patch.object(main, "db_select", return_value=[{
                 "email": "recipient@example.com", "is_private": False
             }]), \
             patch.object(main, "_dgs_can_contact_private_profile", return_value=True), \
             patch.object(main, "_dgs_chat_is_blocked", return_value=False), \
             patch.object(main, "db_insert") as insert:
            response = self.client.post("/community/messages/send", json={
                "token": "session-token",
                "peer_username": "recipient",
                "media_path": "another_at_example.com/voice.webm",
                "media_type": "audio",
            })
        self.assertEqual(response.status_code, 400)
        insert.assert_not_called()

    def test_group_cannot_attach_another_accounts_private_media_path(self):
        with patch.object(main, "authorized", return_value=True), \
             patch.object(main, "user_email", return_value="sender@example.com"), \
             patch.object(main, "_dgs_group_rows") as group_rows:
            response = self.client.post("/community/chat/groups/send", json={
                "token": "session-token",
                "group_id": "group-1",
                "media_path": "another_at_example.com/photo.png",
                "media_type": "image",
            })
        self.assertEqual(response.status_code, 400)
        group_rows.assert_not_called()


if __name__ == "__main__":
    unittest.main()

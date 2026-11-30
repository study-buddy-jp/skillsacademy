import unittest
from unittest.mock import Mock, patch

import main


class BrevoDeliveryTests(unittest.TestCase):
    def test_brevo_rejection_is_logged_and_reported_as_failure(self):
        response = Mock(status_code=401)
        response.json.return_value = {
            "code": "unauthorized",
            "message": "Invalid API key",
        }

        with (
            patch.object(main, "email_enabled", return_value=True),
            patch.object(main, "BREVO_API_KEY", "test-api-key"),
            patch.object(main, "MAIL_FROM", "verified@example.com"),
            patch.object(main, "PUBLIC_URL", ""),
            patch("main.requests.post", return_value=response),
            self.assertLogs(main.app.logger, level="ERROR") as captured,
        ):
            sent = main.send_email(
                "learner@example.com",
                "Study reminder",
                "<p>Continue learning</p>",
            )

        self.assertFalse(sent)
        self.assertTrue(any("HTTP 401" in line for line in captured.output))
        self.assertTrue(any("Invalid API key" in line for line in captured.output))

    def test_successful_brevo_response_is_reported_as_sent(self):
        response = Mock(status_code=201)

        with (
            patch.object(main, "email_enabled", return_value=True),
            patch.object(main, "BREVO_API_KEY", "test-api-key"),
            patch.object(main, "MAIL_FROM", "verified@example.com"),
            patch("main.requests.post", return_value=response),
        ):
            sent = main.send_email(
                "learner@example.com",
                "Study reminder",
                "<p>Continue learning</p>",
            )

        self.assertTrue(sent)

    def test_reminder_run_counts_failed_delivery_without_marking_user_reminded(self):
        due = [{
            "email": "learner@example.com",
            "name": "Learner",
            "skill": "Python",
            "lesson": "Lesson 1",
        }]
        with (
            patch.object(main, "due_reminders", return_value=due),
            patch.object(main, "email_enabled", return_value=True),
            patch.object(main, "send_email", return_value=False),
            patch.object(main, "db_update") as update,
            patch.object(main.time, "sleep"),
        ):
            result = main.run_reminders(send=True)

        self.assertEqual(result["due"], 1)
        self.assertEqual(result["attempted"], 1)
        self.assertEqual(result["sent"], 0)
        self.assertEqual(result["failed"], 1)
        update.assert_not_called()


if __name__ == "__main__":
    unittest.main()

import unittest

from main import job_digest_html, safe_http_url


class JobEmailTests(unittest.TestCase):
    def test_only_http_and_https_links_are_allowed(self):
        self.assertEqual(safe_http_url("https://example.com/job?id=4"), "https://example.com/job?id=4")
        self.assertEqual(safe_http_url("javascript:alert(1)"), "")
        self.assertEqual(safe_http_url("data:text/html,hello"), "")
        self.assertEqual(safe_http_url("https://user:pass@example.com/job"), "")

    def test_digest_contains_direct_link_and_known_pay(self):
        html = job_digest_html([{
            "title": "Remote analyst",
            "platform": "Example Careers",
            "pay": "$20/hour",
            "link": "https://example.com/jobs/123",
            "posted_ts": 1760000000,
        }], "https://skillsacademy.streamlit.app")
        self.assertIn("View original listing / application", html)
        self.assertIn("https://example.com/jobs/123", html)
        self.assertIn("$20/hour", html)
        self.assertIn("country is eligible", html)

    def test_missing_pay_is_not_invented_and_bad_link_is_not_linked(self):
        html = job_digest_html([{
            "title": "<script>alert(1)</script>",
            "platform": "Remote board",
            "link": "javascript:alert(1)",
        }])
        self.assertNotIn("<script>", html)
        self.assertNotIn("Pay:", html)
        self.assertNotIn('href="javascript:', html)
        self.assertIn("Application link is available in the Jobs tab.", html)

    def test_digest_caps_entries_at_twenty_and_reports_remainder(self):
        jobs = [{"title": f"Role {i}", "link": f"https://example.com/{i}"} for i in range(25)]
        html = job_digest_html(jobs)
        self.assertIn("5 additional listing(s)", html)
        self.assertIn("Role 19", html)
        self.assertNotIn("Role 20", html)


if __name__ == "__main__":
    unittest.main()

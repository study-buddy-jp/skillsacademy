import unittest
from unittest.mock import Mock, patch

from jobs_automation import canonical, clean, remote, api_items, recheck_existing_jobs


class JobDiscoveryTests(unittest.TestCase):
    def test_canonical_removes_tracking_but_preserves_job_id(self):
        self.assertEqual(
            canonical("http://EXAMPLE.com/jobs/?job_id=482&utm_source=newsletter"),
            "https://example.com/jobs?job_id=482",
        )

    def test_rejects_non_web_url(self):
        self.assertEqual(canonical("javascript:alert(1)"), "")

    def test_remote_only(self):
        self.assertTrue(remote("Remote Python developer", "Distributed team"))
        self.assertFalse(remote("Office assistant", "On-site role"))

    def test_api_filters_non_remote_and_invalid_links(self):
        jobs = api_items("Remotive", {"jobs": [
            {"title": "Remote QA", "description": "Distributed", "url": "https://example.com/a"},
            {"title": "Office clerk", "description": "On-site", "url": "https://example.com/b"},
            {"title": "Remote writer", "description": "Anywhere", "url": "javascript:bad"},
        ]})
        self.assertEqual(len(jobs), 1)

    def test_clean_html(self):
        self.assertEqual(clean("<p>Hello world</p>"), "Hello world")

    @patch("jobs_automation.requests.get")
    def test_recheck_updates_status_without_deleting_records(self, get):
        response = Mock(status_code=404)
        response.close = Mock()
        get.return_value = response
        rows = [{"id": "job-1", "link": "https://example.com/job/1",
                 "tags": "Remote", "posted_ts": 100}]
        db_all = Mock(return_value=rows)
        db_update = Mock()
        logger = Mock()

        checked = recheck_existing_jobs(db_all, db_update, logger, now_fn=lambda: 0)

        self.assertEqual(checked, 1)
        db_update.assert_called_once()
        self.assertIn("Status: Link returned 404 - review closure", db_update.call_args.args[2]["tags"])
        self.assertEqual(db_all.return_value, rows)


if __name__ == "__main__":
    unittest.main()

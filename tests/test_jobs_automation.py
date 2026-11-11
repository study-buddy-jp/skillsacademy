import unittest
from unittest.mock import Mock, patch

from jobs_automation import canonical, clean, remote, api_items, rss_items, devremotely_items, curated_opportunities, recheck_existing_jobs, category_tags, workafro_items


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

    def test_ai_work_rss_feed_is_imported_with_age_check(self):
        xml = b"""<rss><channel><item>
          <title>Remote AI Trainer</title>
          <description>Review AI responses from home</description>
          <link>https://example.com/role/1</link>
        </item></channel></rss>"""
        jobs = rss_items(xml, "Outlier", "AI Jobs, Age eligibility: Check original listing")
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["platform"], "Outlier")
        self.assertIn("Age eligibility: Check original listing", jobs[0]["tags"])

    def test_specialist_remote_feeds_import_ai_writing_and_marketing_with_source_credit(self):
        xml = b"""<rss><channel><item>
          <title>AI Language Evaluator</title>
          <description>Evaluate language quality for AI products</description>
          <link>https://example.com/ai-role</link>
        </item></channel></rss>"""
        cases = (
            ("RemoteFirstJobs AI", "Remote, AI Jobs, Source: RemoteFirstJobs, Age eligibility: Check original listing", "AI Jobs"),
            ("RemoteFirstJobs Writing", "Remote, Writing, Source: RemoteFirstJobs, Age eligibility: Check original listing", "Writing"),
            ("RemoteFirstJobs Marketing", "Remote, Marketing, Source: RemoteFirstJobs, Age eligibility: Check original listing", "Marketing"),
        )
        for source, tags, expected_category in cases:
            with self.subTest(source=source):
                jobs = rss_items(xml, source, tags)
                self.assertEqual(len(jobs), 1)
                self.assertEqual(jobs[0]["platform"], source)
                self.assertIn("Source: RemoteFirstJobs", jobs[0]["tags"])
                self.assertIn("Age eligibility: Check original listing", jobs[0]["tags"])
                self.assertIn(expected_category, jobs[0]["tags"])

    def test_devremotely_worldwide_feed_preserves_location_and_age_check(self):
        jobs = devremotely_items({"items": [{
            "title": "Remote Python Developer",
            "url": "https://devremotely.com/jobs/example",
            "summary": "Build APIs",
            "_job": {
                "company": "Example Co",
                "location": "Worldwide",
                "remote": True,
                "type": "full_time",
                "salary": "$50-$70/hr",
            },
        }]})
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["platform"], "Dev Remotely")
        self.assertIn("Location eligibility: Worldwide", jobs[0]["description"])
        self.assertIn("Age eligibility: Check original listing", jobs[0]["tags"])
        self.assertEqual(jobs[0]["pay"], "$50-$70/hr")

    def test_devremotely_rejects_non_remote_or_invalid_links(self):
        jobs = devremotely_items({"items": [
            {"title": "Office Engineer", "url": "https://example.com/office",
             "_job": {"location": "London office", "remote": False}},
            {"title": "Remote Engineer", "url": "javascript:bad",
             "_job": {"location": "Worldwide", "remote": True}},
        ]})
        self.assertEqual(jobs, [])

    def test_curated_adult_platform_has_explicit_age_and_country_limits(self):
        jobs = curated_opportunities()
        loggy = next(job for job in jobs if job["platform"] == "Loggy3 (official platform listing)")
        self.assertIn("18+ ONLY", loggy["tags"])
        self.assertIn("Kenya; Philippines; India; Pakistan", loggy["tags"])
        self.assertIn("not guaranteed", loggy["description"])

    def test_cosmo_hacks_is_listed_as_free_student_competition_not_employment(self):
        jobs = curated_opportunities()
        cosmo = next(job for job in jobs if job["platform"] == "Cosmo Hacks (official Devpost event)")
        self.assertEqual(cosmo["link"], "https://cosmohacks.devpost.com/")
        self.assertIn("AI-Eligible Hackathon", cosmo["tags"])
        self.assertIn("Students 13+", cosmo["tags"])
        self.assertIn("Not employment", cosmo["tags"])
        self.assertIn("18 January 2027", cosmo["description"])
        self.assertIn("public GitHub repository", cosmo["description"])
        self.assertIn("2–3 minute demo video", cosmo["description"])

    def test_categories_are_inferred_from_listing_titles(self):
        self.assertIn("Marketing", category_tags("Digital Marketing Manager"))
        self.assertIn("Design", category_tags("UX/UI Designer"))
        self.assertIn("Tech", category_tags("Senior Backend Engineer"))
        self.assertIn("AI Jobs", category_tags("AI Security Engineer"))

    def test_workafro_imports_kenya_roles_with_clear_eligibility(self):
        html = b'<a href="/jobs/digital-marketing-manager/">Digital Marketing Manager</a><a href="/jobs/ux-designer/">UX Designer</a>'
        jobs = workafro_items(html)
        self.assertEqual(len(jobs), 2)
        self.assertIn("Kenya", jobs[0]["tags"])
        self.assertIn("Marketing", jobs[0]["tags"])
        self.assertIn("Age eligibility: Check original listing", jobs[0]["tags"])
        self.assertTrue(jobs[0]["link"].startswith("https://workafro.com/jobs/"))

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

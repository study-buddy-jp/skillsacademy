import unittest
from jobs_automation import canonical, clean, remote, api_items

class JobDiscoveryTests(unittest.TestCase):
    def test_canonical_url_drops_tracking(self):
        self.assertEqual(canonical("http://EXAMPLE.com/jobs/1/?utm=x"),"https://example.com/jobs/1")
    def test_rejects_non_web_url(self):
        self.assertEqual(canonical("javascript:alert(1)"),"")
    def test_remote_only(self):
        self.assertTrue(remote("Remote Python developer","Distributed team"))
        self.assertFalse(remote("Office assistant","On-site role"))
    def test_api_filters_non_remote_and_invalid_links(self):
        jobs=api_items("Remotive",{"jobs":[
            {"title":"Remote QA","description":"Distributed","url":"https://example.com/a"},
            {"title":"Office clerk","description":"On-site","url":"https://example.com/b"},
            {"title":"Remote writer","description":"Anywhere","url":"javascript:bad"}]})
        self.assertEqual(len(jobs),1)
    def test_clean_html(self):
        self.assertEqual(clean("<p>Hello world</p>"),"Hello world")

if __name__=="__main__":unittest.main()

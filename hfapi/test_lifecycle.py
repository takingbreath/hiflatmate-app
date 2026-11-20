"""Static/API lifecycle regression checks, no real data or network."""
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import test_customer as fixtures
api=fixtures.api

class LifecycleTests(unittest.TestCase):
    def check(self, path, live=None, gone=None):
        def lookup(name):
            return (live or {}) if name.endswith('/places_live.json') else (gone or {})
        with patch.object(api, '_json_cached', side_effect=lookup):
            return TestClient(api.app).get(path, follow_redirects=False)

    def test_missing_live_canonical_never_redirects_to_itself(self):
        path='/bangalore/whitefield/r/abc123-room/'
        response=self.check(path, {'abc123':path})
        self.assertEqual(response.status_code,503)
        self.assertNotIn('location',response.headers)
        self.assertEqual(response.headers['retry-after'],'60')
        self.assertEqual(response.headers['cache-control'],'no-store')
        self.assertIn('See current places',response.text)

    def test_live_alias_redirects_to_a_different_canonical(self):
        target='/bangalore/whitefield/r/abc123-room/'
        response=self.check('/bangalore/old-area/r/abc123-old/', {'abc123':target})
        self.assertEqual(response.status_code,301)
        self.assertEqual(response.headers['location'],target)

    def test_expired_canonical_is_410_with_alternatives(self):
        path='/bangalore/whitefield/r/abc123-room/'
        response=self.check(path,gone={'abc123':{'url':path,'title':'Fixture room','area':'whitefield','areaName':'Whitefield','similar':[]}})
        self.assertEqual(response.status_code,410)
        self.assertNotIn('location',response.headers)
        self.assertIn('/bangalore/whitefield/',response.text)
        self.assertIn('confirm availability with the poster',response.text)
        self.assertNotIn('free now',response.text)

    def test_repost_redirects_but_a_bad_self_mapping_is_temporary(self):
        path='/bangalore/whitefield/r/abc123-room/'
        moved='/bangalore/whitefield/r/def456-room/'
        self.assertEqual(self.check(path,gone={'abc123':{'moved':moved}}).headers['location'],moved)
        response=self.check(path,gone={'abc123':{'moved':path}})
        self.assertEqual(response.status_code,503)
        self.assertNotIn('location',response.headers)

    def test_unknown_url_stays_404(self):
        self.assertEqual(self.check('/bangalore/whitefield/r/abc123-room/').status_code,404)

if __name__=='__main__':unittest.main()

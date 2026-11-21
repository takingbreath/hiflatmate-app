"""Measurement helper contracts. Isolated identities, fake HTTP/threading; never live analytics."""
import unittest
from unittest.mock import patch
import test_customer as fixtures
api=fixtures.api
PH=api.ph
VERSION='acquisition-2026-11-20-v1'

class InlineThread:
    def __init__(self,target,daemon):self.target=target
    def start(self):self.target()

class MeasurementTests(unittest.TestCase):
    def capture(self,uid,props=None,site='https://hiflatmate.com'):
        sent=[]
        with patch.object(api,'PH_KEY','fixture-key'),patch.object(api,'SITE',site),patch.object(api.httpx,'post',side_effect=lambda *a,**kw:sent.append(kw['json'])),patch('threading.Thread',InlineThread):
            PH('order_created',uid,props)
        return sent[0]
    def test_server_owner_and_release_fields_cannot_be_overridden(self):
        p=self.capture(1,{'measurement_version':'wrong','is_internal_traffic':False,'event_source':'browser','plan':'month'})['properties']
        self.assertEqual(p['measurement_version'],VERSION);self.assertTrue(p['is_internal_traffic']);self.assertEqual(p['event_source'],'server')
        self.assertEqual(p['environment'],'production');self.assertEqual(p['site_host'],'hiflatmate.com');self.assertTrue(p['$set']['is_internal_user'])
        self.assertFalse({'email','phone','name'}&set(p))
    def test_nonowner_and_anonymous_are_not_falsely_known_internal(self):
        p=self.capture(987654)['properties'];self.assertFalse(p['is_internal_traffic']);self.assertEqual(p['identity_class'],'authenticated');self.assertFalse(p['$set']['is_internal_user'])
        a=self.capture('anonymous-fixture')['properties'];self.assertEqual(a['identity_class'],'anonymous_unclassified');self.assertNotIn('$set',a)

    def test_server_environment_comes_from_configured_site(self):
        p=self.capture(987654,site='https://staging.example.invalid')['properties'];self.assertEqual(p['environment'],'nonproduction');self.assertEqual(p['site_host'],'staging.example.invalid')

if __name__=='__main__':unittest.main()

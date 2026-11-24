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


class MeasurementHealthTests(unittest.TestCase):
    def setUp(self):fixtures.JourneyTests.setUp(self)
    def user(self,*a,**kw):fixtures.JourneyTests.user(self,*a,**kw)
    def report(self,stage='sdk_script_error',body=None,headers=None):
        return self.client.post('/api/measurement/health/'+stage+'?p='+'a'*32,json=body or {'page_type':'app','pending':7,'diagnostic_test':False},headers={'Origin':api.SITE,**(headers or {})})
    def test_authenticated_failure_is_a_separate_server_health_event(self):
        self.user(42);sent=[]
        with patch.object(api,'ph',side_effect=lambda *args,**kw:sent.append(args)):
            self.assertEqual(self.report().status_code,204)
        self.assertEqual(sent[0][0],'browser_measurement_health');self.assertEqual(sent[0][1],42)
        self.assertEqual(sent[0][2]['stage'],'sdk_script_error');self.assertNotIn('email',sent[0][2]);self.assertNotIn('phone',sent[0][2]);self.assertNotIn('purchase',self.events)
    def test_anonymous_health_does_not_create_posthog_people(self):
        self.assertEqual(self.report().status_code,204);self.assertEqual(self.events,[])
    def test_foreign_origin_private_payload_and_invalid_stage_are_rejected(self):
        self.user(42)
        self.assertEqual(self.report(headers={'Origin':'https://outside.invalid'}).status_code,403)
        self.assertEqual(self.report(body={'page_type':'app','pending':7,'diagnostic_test':False,'phone':'private'}).status_code,400)
        self.assertEqual(self.report(stage='purchase').status_code,400);self.assertEqual(self.events,[])
    def test_privacy_choices_do_not_emit_identified_health(self):
        self.user(42)
        self.assertEqual(self.report(headers={'DNT':'1'}).status_code,204)
        self.assertEqual(self.report(headers={'Sec-GPC':'1'}).status_code,204);self.assertEqual(self.events,[])
    def test_rate_limit_and_payload_bounds(self):
        self.assertEqual(self.report(body={'page_type':'app','pending':1001,'diagnostic_test':False}).status_code,400)
        for _ in range(59):self.assertEqual(self.report().status_code,204)
        self.assertEqual(self.report().status_code,429)

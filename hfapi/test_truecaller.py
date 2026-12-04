"""Truecaller one-tap login checks (owner, 4 Dec 2026). Fake Truecaller only; no network, no real numbers."""
import time, unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
import test_customer as fixtures
import truecaller
api = fixtures.api
GOOD_ENDPOINT = 'https://profile4-noneu.truecaller.com/v1/default'


class FakeTruecaller:
    profile = {'phoneNumbers': ['919812345678'], 'name': {'first': 'Asha', 'last': 'Rao'}, 'onlineIdentities': {'email': 'x@example.invalid'}}
    status = 200
    calls = []
    def __init__(self, **kw): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): pass
    async def get(self, url, headers=None, **kw):
        self.calls.append((url, dict(headers or {})))
        return Reply(self.profile, self.status)
class Reply:
    def __init__(self, data, status): self.data, self.status_code = data, status
    def json(self): return self.data


class TruecallerTests(unittest.TestCase):
    setUp = fixtures.JourneyTests.setUp
    user = fixtures.JourneyTests.user
    sql = fixtures.JourneyTests.sql

    def ready(self):
        for p in (patch.dict(api.ENV, {'TRUECALLER_APP_KEY': 'fixture-app-key-123'}), patch.object(api.httpx, 'AsyncClient', FakeTruecaller)):
            p.start(); self.addCleanup(p.stop)
        FakeTruecaller.calls = []; FakeTruecaller.status = 200
        FakeTruecaller.profile = {'phoneNumbers': ['919812345678'], 'name': {'first': 'Asha', 'last': 'Rao'}, 'onlineIdentities': {'email': 'x@example.invalid'}}

    def start(self, **body):
        r = self.client.post('/api/auth/truecaller/start', json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()['nonce'], r

    def callback(self, **body): return self.client.post('/api/auth/truecaller/callback', json=body)
    def poll(self, nonce, **kw): return self.client.post('/api/auth/truecaller/poll', json={'nonce': nonce, **kw})

    def test_not_ready_without_key(self):
        api.ENV.pop('TRUECALLER_APP_KEY', None)
        self.assertEqual(self.client.post('/api/auth/truecaller/start', json={}).status_code, 503)
        self.assertFalse(self.client.get('/api/health').json()['truecaller_ready'])

    def test_deep_link_follows_the_documented_format(self):
        self.ready()
        nonce, r = self.start()
        self.assertRegex(nonce, r'^[A-Za-z0-9_-]{32}$')
        link = r.json()['url']
        self.assertTrue(link.startswith('truecallersdk://truesdk/web_verify?'))
        q = {k: v[0] for k, v in parse_qs(urlsplit(link).query).items()}
        self.assertEqual(q['requestNonce'], nonce)
        self.assertEqual(q['partnerKey'], 'fixture-app-key-123')
        self.assertEqual(q['type'], 'btmsheet')
        self.assertEqual(q['loginSuffix'], 'login')
        self.assertEqual(q['privacyUrl'], 'https://hiflatmate.com/privacy/')
        self.assertIn('ctaColor=%23232946', link)
        self.assertIn('privacyUrl=https%3A%2F%2Fhiflatmate.com%2Fprivacy%2F', link)
        self.assertIn('Path=/api/auth/truecaller', r.headers['set-cookie'])
        self.assertIn('HttpOnly', r.headers['set-cookie'])
        self.assertEqual(self.start(verify=True)[1].json()['url'].count('loginSuffix=verifymobile'), 1)
        self.assertTrue(self.client.get('/api/health').json()['truecaller_ready'])

    def test_other_sites_cannot_start_or_poll(self):
        self.ready()
        self.assertEqual(self.client.post('/api/auth/truecaller/start', json={}, headers={'origin': 'https://evil.example'}).status_code, 403)
        nonce, _ = self.start()
        self.assertEqual(self.client.post('/api/auth/truecaller/poll', json={'nonce': nonce}, headers={'origin': 'https://evil.example'}).status_code, 403)

    def test_full_login_creates_a_phone_verified_account_once(self):
        self.ready()
        nonce, _ = self.start()
        self.assertEqual(self.poll(nonce).json()['status'], 'waiting')
        self.assertEqual(self.callback(requestId=nonce, status='flow_invoked').status_code, 200)
        self.assertEqual(self.poll(nonce).json()['status'], 'opened')
        self.assertEqual(self.callback(requestId=nonce, accessToken='fixture-token-abc', endpoint=GOOD_ENDPOINT).status_code, 200)
        self.assertEqual(FakeTruecaller.calls[0][0], GOOD_ENDPOINT)
        self.assertEqual(FakeTruecaller.calls[0][1]['Authorization'], 'Bearer fixture-token-abc')
        r = self.poll(nonce)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()['status'], 'verified'); self.assertTrue(r.json()['new_user'])
        self.assertIsNotNone(self.client.cookies.get('hf_s'))
        u = self.sql('SELECT phone, phone_verified, name, email FROM users')
        self.assertEqual(u, [{'phone': '9812345678', 'phone_verified': 1, 'name': 'Asha Rao', 'email': None}])
        self.assertIn('user_signed_up', self.events); self.assertIn('user_logged_in', self.events)
        self.assertEqual(self.poll(nonce).json()['status'], 'used')
        self.assertEqual(self.sql('SELECT phone, name FROM truecaller_requests'), [{'phone': None, 'name': None}])
        me = self.client.get('/api/me').json()['user']
        self.assertTrue(me['phone_verified'])

    def test_existing_phone_account_logs_in_without_a_duplicate(self):
        self.ready()
        self.user(5, phone='9812345678'); self.client.cookies.clear()
        nonce, _ = self.start()
        self.callback(requestId=nonce, accessToken='fixture-token-abc', endpoint=GOOD_ENDPOINT)
        r = self.poll(nonce).json()
        self.assertEqual((r['status'], r['uid'], r['new_user']), ('verified', 5, False))
        self.assertEqual(len(self.sql('SELECT id FROM users')), 1)

    def test_google_account_links_the_truecaller_number(self):
        self.ready()
        self.user(); self.sql('UPDATE users SET phone=NULL,phone_verified=0 WHERE id=1')
        nonce, _ = self.start(verify=True)
        self.callback(requestId=nonce, accessToken='fixture-token-abc', endpoint=GOOD_ENDPOINT)
        r = self.poll(nonce, link=True).json()
        self.assertEqual((r['status'], r['uid'], r['new_user']), ('verified', 1, False))
        self.assertEqual(self.sql('SELECT phone, phone_verified FROM users WHERE id=1'), [{'phone': '9812345678', 'phone_verified': 1}])
        self.assertIn('identity_linked', self.events)

    def test_link_to_an_account_with_another_phone_is_refused(self):
        self.ready()
        self.user(phone='9000000001')
        nonce, _ = self.start(verify=True)
        self.callback(requestId=nonce, accessToken='fixture-token-abc', endpoint=GOOD_ENDPOINT)
        self.assertEqual(self.poll(nonce, link=True).status_code, 409)
        self.assertEqual(self.sql('SELECT phone FROM users WHERE id=1'), [{'phone': '9000000001'}])

    def test_another_browser_cannot_use_the_request(self):
        self.ready()
        nonce, _ = self.start()
        self.callback(requestId=nonce, accessToken='fixture-token-abc', endpoint=GOOD_ENDPOINT)
        stranger = fixtures.TestClient(api.app, base_url='https://testserver')
        self.assertEqual(stranger.post('/api/auth/truecaller/poll', json={'nonce': nonce}).status_code, 404)
        stranger.cookies.set('hf_tc', 'a' * 32)
        self.assertEqual(stranger.post('/api/auth/truecaller/poll', json={'nonce': nonce}).status_code, 404)
        self.assertEqual(self.sql('SELECT COUNT(*) n FROM users')[0]['n'], 0)

    def test_forged_endpoints_are_never_called(self):
        self.ready()
        for bad in ('https://evil.example/v1', 'http://profile4-noneu.truecaller.com/v1/default', 'https://truecaller.com.evil.example/x',
                    'https://user@profile4-noneu.truecaller.com/v1', 'https://profile4-noneu.truecaller.com:8443/v1', 'javascript:alert(1)'):
            nonce, _ = self.start()
            self.callback(requestId=nonce, accessToken='fixture-token-abc', endpoint=bad)
            self.assertEqual(self.poll(nonce).json()['status'], 'failed', bad)
        self.assertEqual(FakeTruecaller.calls, [])

    def test_rejected_failed_and_foreign_numbers(self):
        self.ready()
        nonce, _ = self.start()
        self.callback(requestId=nonce, status='user_rejected')
        self.assertEqual(self.poll(nonce).json()['status'], 'rejected')
        self.callback(requestId=nonce, accessToken='fixture-token-abc', endpoint=GOOD_ENDPOINT)   # too late: ignored
        self.assertEqual(self.poll(nonce).json()['status'], 'rejected')
        FakeTruecaller.profile = {'phoneNumbers': ['447700900123'], 'name': {'first': 'Sam'}}
        nonce, _ = self.start()
        self.callback(requestId=nonce, accessToken='fixture-token-abc', endpoint=GOOD_ENDPOINT)
        self.assertEqual(self.poll(nonce).json()['status'], 'failed')
        FakeTruecaller.status = 401
        nonce, _ = self.start()
        self.callback(requestId=nonce, accessToken='fixture-token-abc', endpoint=GOOD_ENDPOINT)
        self.assertEqual(self.poll(nonce).json()['status'], 'failed')
        self.assertEqual(self.sql('SELECT COUNT(*) n FROM users')[0]['n'], 0)

    def test_unknown_and_expired_requests(self):
        self.ready()
        self.assertEqual(self.callback(requestId='unknown-request-1234', accessToken='x' * 20).status_code, 200)
        self.assertEqual(self.callback().status_code, 200)
        self.assertEqual(self.client.post('/api/auth/truecaller/callback', content=b'not json').status_code, 200)
        nonce, _ = self.start()
        self.sql('UPDATE truecaller_requests SET created_at=?', (int(time.time()) - truecaller.REQUEST_LIFE - 5,))
        self.callback(requestId=nonce, accessToken='fixture-token-abc', endpoint=GOOD_ENDPOINT)
        self.assertEqual(FakeTruecaller.calls, [])
        self.assertEqual(self.poll(nonce).json()['status'], 'expired')
        self.assertEqual(self.poll('bad').status_code, 400)

    def test_profile_parsing(self):
        self.assertEqual(truecaller.read_profile({'phoneNumbers': [919812345678], 'name': {'first': ' Asha '}}), ('9812345678', 'Asha', None))
        self.assertEqual(truecaller.read_profile({'phoneNumbers': ['+91 98123 45678']})[0], '9812345678')
        self.assertEqual(truecaller.read_profile({'phoneNumbers': ['915812345678']})[2], 'not_indian_mobile')
        self.assertEqual(truecaller.read_profile([])[2], 'bad_profile')
        self.assertEqual(truecaller.safe_endpoint(None), truecaller.DEFAULT_ENDPOINT)


if __name__ == '__main__':
    unittest.main()

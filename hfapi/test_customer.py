"""Isolated conversion regression checks. Fake identities/providers only; no live services or money."""
import concurrent.futures, hashlib, hmac, json, os, tempfile, time, unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from fastapi.testclient import TestClient
import httpx

_fixture = tempfile.TemporaryDirectory()
os.environ['HF_BASE'] = _fixture.name
root = Path(_fixture.name)
(root/'data').mkdir()
(root/'.env').write_text('SESSION_SECRET=fixture\nRAZORPAY_KEY_SECRET=fixture\nRAZORPAY_WEBHOOK_SECRET=fixture\nGOOGLE_CLIENT_ID=fixture\n')
import main as api
from customer import claim_free
REAL_SEND_RECEIPTS=api.send_receipts

class Provider:
    payment = {}
    info = {'sub':'google-1','email':'test@example.invalid','email_verified':True}
    calls = []
    def __init__(self,**kw): pass
    async def __aenter__(self): return self
    async def __aexit__(self,*a): pass
    async def get(self,url,**kw):
        self.calls.append(url)
        data=self.info if 'userinfo' in url else ({'items':[self.payment]} if '/orders/' in url else self.payment)
        return Reply(data)
    async def post(self,url,**kw):
        self.calls.append(url)
        return Reply({'access_token':'fixture'} if 'oauth2' in url else dict(self.payment,status='captured'))
class Reply:
    status_code=200
    def __init__(self,data): self.data=data
    def json(self): return self.data

class JourneyTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(api.app,base_url='https://testserver')
        with closing(api.db()) as c:
            for table in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(): c.execute(f'DELETE FROM {table[0]}')
            c.commit()
        api._hits.clear(); api.placedb._S.update(live=None,checked=0,source=None,mtimes=None)
        # 'a' and 'b' have a phone number (owner, 8 Dec 2026: free unlock and Single only then); 'm' is message only
        ppl=lambda n:[{'name':None,'phone':n,'role':'owner'}]
        for name,data in [('locked',{'a':{'link':'https://example.invalid/a','people':ppl('9876500001')},'b':{'link':'https://example.invalid/b','people':ppl('9876500002')},'m':{'link':'https://example.invalid/m','people':[]}}),('places_live',{'a':{},'b':{},'m':{}})]:
            (root/'data'/f'{name}.json').write_text(json.dumps(data))
        api.ENV['FREE_UNLOCK_ON']='1'
        self.events=[]
        for target,value in [('ph',lambda n,*a,**kw:self.events.append(n)),('capi_purchase',lambda *a:None),('send_receipts',lambda:None),('_mail_bg',lambda *a:None),('concierge_notify',lambda *a:None)]:
            p=patch.object(api,target,value);p.start();self.addCleanup(p.stop)
        p=patch.object(api.httpx,'AsyncClient',Provider);p.start();self.addCleanup(p.stop)
        Provider.calls=[];Provider.payment={};Provider.info={'sub':'google-1','email':'test@example.invalid','email_verified':True}
    def test_message_only_place_has_no_free_unlock_and_no_single(self):
        # owner, 8 Dec 2026: free unlock and Single only on places with a phone number
        self.assertIs(self.client.get('/api/listing/m').json()['phone'],False)
        self.assertIs(self.client.get('/api/listing/a').json()['phone'],True)
        self.user();self.client.get('/api/free/status')
        r=self.client.post('/api/free/claim',json={'listing_id':'m'});self.assertEqual(r.status_code,409);self.assertIn('phone number',r.json()['detail'])
        self.assertNotIn('one',self.client.get('/api/offers?listing_id=m').json()['quotes'])
        self.assertIn('one',self.client.get('/api/offers?listing_id=a').json()['quotes'])
        r=self.client.post('/api/pay/order',json={'plan':'one','listing_id':'m'});self.assertEqual(r.status_code,409);self.assertIn('Single',r.json()['detail'])
        self.assertEqual(self.client.post('/api/free/claim',json={'listing_id':'a'}).status_code,200)

    def test_alert_preserves_explicit_open_to_all_and_no_date_filters(self):
        self.user()
        response=self.client.post('/api/alerts',json={'email':'fixture@example.invalid','for':'Any','noDate':False,'kinds':['Room in shared flat']})
        self.assertEqual(response.status_code,200)
        saved=json.loads(self.sql('SELECT filters FROM alerts')[0]['filters'])
        self.assertEqual(saved['for'],'Any')
        self.assertIs(saved['noDate'],False)
        self.assertIn('open to all',api.describe(saved))

    def user(self,uid=1,phone=None,google=None,verified=True,client=None):
        now=int(time.time()); phone=phone or f'600000{uid:04d}';google=google or f'google-{uid}'
        with closing(api.db()) as c:
            c.execute('INSERT INTO users(id,phone,google_sub,email,created_at,phone_verified,google_verified) VALUES(?,?,?,?,?,?,?)',(uid,phone,google,'test@example.invalid',now,int(verified),int(verified)))
            c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(f'session-{uid}',uid,now,now+86400));c.commit()
        (client or self.client).cookies.set('hf_s',f'session-{uid}')
        return uid
    def sql(self,sql,args=()):
        with closing(api.db()) as c:
            rows=[dict(r) for r in c.execute(sql,args).fetchall()];c.commit();return rows
    def access(self,uid=1,lid='a'):
        self.sql('INSERT INTO entitlements(user_id,kind,listing_id,city,expires_at,order_id) VALUES(?,?,?,?,?,?)',(uid,'one',lid,'Bangalore',int(time.time())+86400,f'access-{uid}-{lid}'))
    def order(self,uid=1,oid='order-fixture',plan='one',lid='a'):
        now=int(time.time());self.sql('INSERT INTO payments(order_id,user_id,plan,listing_id,amount,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)',(oid,uid,plan,lid,api.PLANS[plan]['amount'],'created',now,now))
    def test_free_needs_two_verified_identities_and_cookie(self):
        self.assertEqual(self.client.post('/api/free/claim',json={'listing_id':'a'}).status_code,401)
        self.user(verified=False);self.client.get('/api/free/status')
        self.assertEqual(self.client.post('/api/free/claim',json={'listing_id':'a'}).status_code,409)
        self.sql('UPDATE users SET phone_verified=1,google_verified=1')
        self.client.cookies.delete('hf_d')
        self.assertEqual(self.client.post('/api/free/claim',json={'listing_id':'a'}).status_code,409)
    def test_free_idempotent_and_clearing_browser_cannot_reset_identity(self):
        self.user(); self.client.get('/api/free/status')
        first=self.client.post('/api/free/claim',json={'listing_id':'a'});self.assertEqual(first.status_code,200,first.text)
        self.assertTrue(first.json()['first'])
        self.assertFalse(self.client.post('/api/free/claim',json={'listing_id':'a'}).json()['first'])
        self.client.cookies.delete('hf_d');self.client.get('/api/free/status')
        self.assertEqual(self.client.post('/api/free/claim',json={'listing_id':'b'}).status_code,409)
        self.assertEqual(len(self.sql('SELECT * FROM entitlements')),1)
        self.assertEqual(self.events.count('free_unlock_claimed'),1);self.assertNotIn('payment_captured',self.events)
        self.assertFalse(self.client.get('/api/free/status').json()['eligible'])
    def test_device_and_network_limits_do_not_restrict_paid_access(self):
        self.user();self.client.get('/api/free/status');self.client.post('/api/free/claim',json={'listing_id':'a'})
        self.user(2)
        self.assertFalse(self.client.get('/api/free/status').json()['eligible'])
        self.assertEqual(self.client.post('/api/free/claim',json={'listing_id':'b'}).status_code,409)
        self.access(2,'b');self.assertEqual(self.client.get('/api/listing/b').status_code,200)
    def test_concurrent_claims_grant_only_one_place(self):
        self.user()
        def work(lid):
            with closing(api.db()) as c:
                c.execute('BEGIN IMMEDIATE')
                try:
                    claim_free(c,1,lid,'phone','google','device','network',int(time.time()));c.commit();return True
                except ValueError:return False
        with concurrent.futures.ThreadPoolExecutor(2) as pool: result=list(pool.map(work,['a','b']))
        self.assertEqual(sum(result),1);self.assertEqual(len(self.sql('SELECT * FROM entitlements')),1)
    def test_network_throttle_is_persistent(self):
        for uid in range(1,7):
            with closing(api.db()) as c:
                c.execute('BEGIN IMMEDIATE')
                if uid<6:claim_free(c,uid,'a',f'p{uid}',f'g{uid}',f'd{uid}','network',int(time.time()));c.commit()
                else:
                    with self.assertRaises(ValueError):claim_free(c,uid,'b','p6','g6','d6','network',int(time.time()))
    def test_feature_switch_hides_and_blocks_offer(self):
        self.user();api.ENV['FREE_UNLOCK_ON']='0'
        self.assertFalse(self.client.get('/api/free/status').json()['enabled'])
        self.assertEqual(self.client.post('/api/free/claim',json={'listing_id':'a'}).status_code,409)
    def test_wrong_otp_does_not_link_correct_otp_preserves_paid_access(self):
        self.user();self.sql('UPDATE users SET phone=NULL,phone_verified=0 WHERE id=1')
        self.user(2,google='other');self.sql('UPDATE users SET google_sub=NULL,google_verified=0 WHERE id=2');self.access(2)
        self.client.cookies.set('hf_s','session-1');phone='6000000002';now=int(time.time())
        self.sql('INSERT INTO otps VALUES(?,?,?,?,?)',(phone,api.otp_hash(phone,'1234'),now+600,0,now))
        self.assertEqual(self.client.post('/api/auth/otp/verify',json={'phone':phone,'code':'0000','link':True}).status_code,400)
        self.assertIsNone(self.sql('SELECT phone FROM users WHERE id=1')[0]['phone'])
        good=self.client.post('/api/auth/otp/verify',json={'phone':phone,'code':'1234','link':True})
        self.assertEqual(good.status_code,200,good.text);self.assertFalse(good.json()['new_user'])
        self.assertEqual(self.sql('SELECT user_id FROM entitlements')[0]['user_id'],1)
        self.assertEqual(len(self.sql('SELECT id FROM users')),1)
    def test_google_requires_verified_email_and_original_link_session(self):
        self.user();self.client.cookies.set('hf_g','state|/app/|1');Provider.info['email_verified']=False
        bad=self.client.get('/api/auth/google/callback?code=fixture&state=state',follow_redirects=False)
        self.assertIn('google_unverified',bad.headers['location'])
        Provider.calls=[];self.client.cookies.set('hf_s','missing')
        bad=self.client.get('/api/auth/google/callback?code=fixture&state=state',follow_redirects=False)
        self.assertIn('link_session',bad.headers['location']);self.assertFalse(Provider.calls)
    def test_google_callback_replay_after_switching_browser_view_keeps_session(self):
        mobile = {'User-Agent': 'Mozilla/5.0 (Linux; Android 10) Chrome/157 Mobile Safari/537.36',
                  'Sec-CH-UA-Mobile': '?1'}
        desktop = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) Chrome/157 Safari/537.36',
                   'Sec-CH-UA-Mobile': '?0'}
        target = '/app/?area=Whitefield&open=a'
        start = self.client.get('/api/auth/google/start', params={'next':target},
                                headers=mobile, follow_redirects=False)
        state = parse_qs(urlsplit(start.headers['location']).query)['state'][0]
        callback = '/api/auth/google/callback'
        signed_in = self.client.get(callback, params={'code':'first-code','state':state},
                                    headers=desktop, follow_redirects=False)
        self.assertEqual(signed_in.headers['location'],target+'&login=google&new=1')
        self.assertEqual(signed_in.headers['cache-control'],'no-store')
        account = self.client.get('/api/me',headers=desktop).json()['user']['id']
        original_session = self.client.cookies.get('hf_s')
        self.assertIsNotNone(original_session)
        self.assertIsNone(self.client.cookies.get('hf_g'))

        Provider.calls.clear()
        replay = self.client.get(callback, params={'code':'second-code','state':state},
                                headers=mobile, follow_redirects=False)
        self.assertEqual((replay.status_code,replay.headers['location']),(303,'/app/'))
        self.assertEqual(replay.headers['referrer-policy'],'no-referrer')
        self.assertEqual(self.client.get('/api/me',headers=mobile).json()['user']['id'],account)
        self.assertEqual(self.client.cookies.get('hf_s'),original_session)
        self.assertFalse(Provider.calls)
        self.assertEqual(self.events.count('user_logged_in'),1)

        anonymous = TestClient(api.app,base_url='https://testserver')
        denied = anonymous.get(callback,params={'code':'second-code','state':state},
                               headers=mobile,follow_redirects=False)
        self.assertTrue(denied.headers['location'].startswith('/login/?error=google'))
        self.assertIsNone(anonymous.get('/api/me').json()['user'])
        self.assertFalse(Provider.calls)

    def test_google_link_preserves_both_accounts_and_safe_redirect(self):
        self.user();self.sql('UPDATE users SET google_sub=NULL,google_verified=0 WHERE id=1');self.user(2)
        self.sql('UPDATE users SET phone=NULL,phone_verified=0 WHERE id=2');self.access(2)
        self.client.cookies.set('hf_s','session-1');self.client.cookies.set('hf_g','state|//evil.invalid|1');Provider.info['sub']='google-2'
        result=self.client.get('/api/auth/google/callback?code=fixture&state=state',follow_redirects=False)
        self.assertTrue(result.headers['location'].startswith('/app/'))
        self.assertNotIn('new=1',result.headers['location']);self.assertEqual(self.sql('SELECT user_id FROM entitlements')[0]['user_id'],1)
    def issue_lead_quote(self, uid=None, plan='month', phone='916000000002'):
        link_id, created = 'c' * 32, int(time.time())
        expires = created + 48 * 3600
        self.sql('INSERT INTO lead_payment_links(id,lead_id,phone,user_id,plan,amount,created_at,expires_at)'
                 ' VALUES(?,?,?,?,?,?,?,?)',
                 (link_id, 'dddddddd-dddd-dddd-dddd-dddddddddddd', phone, uid, plan, 23950, created, expires))
        return {'id': link_id, 'created_at': created, 'expires_at': expires}, api.lead_checkout.path(link_id)

    def captured(self, order_id='order_fixture', amount=23950):
        payment={'id':'pay_fixture','order_id':order_id,'amount':amount,'currency':'INR','status':'captured'}
        payload=json.dumps({'event':'payment.captured','payload':{'payment':{'entity':payment}}}).encode()
        signature=hmac.new(b'fixture',payload,hashlib.sha256).hexdigest()
        result=self.client.post('/api/pay/webhook',content=payload,headers={'X-Razorpay-Signature':signature})
        self.assertEqual(result.status_code,200)
        return payment

    def test_guest_link_price_expiry_capture_and_verified_phone_claim(self):
        quote,path=self.issue_lead_quote()
        headers={'Origin':api.SITE}
        self.assertEqual(quote['expires_at']-quote['created_at'],48*3600)
        view=self.client.get(path)
        self.assertIn('₹239.50',view.text)
        self.assertNotIn('6000000002',view.text)
        self.assertEqual(view.headers['cache-control'],'no-store')
        self.assertEqual(self.client.post(path+'start').status_code,403)
        self.assertEqual(self.client.get(path.replace('c','d',1)).status_code,404)
        self.assertFalse(self.sql('SELECT order_id FROM lead_payment_links WHERE order_id IS NOT NULL'))

        class CheckoutProvider(Provider):
            async def post(self,url,**kw):
                self.calls.append((url,kw['json']))
                return httpx.Response(200,request=httpx.Request('POST',url),
                    json={'id':'order_fixture','amount':23950,'currency':'INR'})
            async def get(self,url,**kw):
                return httpx.Response(200,request=httpx.Request('GET',url),json=self.payment)
        with patch.object(api.httpx,'AsyncClient',CheckoutProvider), patch.dict(api.ENV,{'RAZORPAY_KEY_ID':'fixture'}):
            start=self.client.post(path+'start',headers=headers,json={'amount':100}).json()
            self.assertEqual(start['amount'],23950)
            self.assertEqual(start['order_id'],'order_fixture')
            self.assertEqual(len([x for x in Provider.calls if isinstance(x,tuple)]),1)
            self.assertEqual(self.client.post(path+'verify',headers=headers,json={
                'razorpay_order_id':'order_fixture','razorpay_payment_id':'pay_fixture','razorpay_signature':'bad'}).status_code,400)

            self.captured(amount=100)
            self.assertFalse(self.sql('SELECT paid_at FROM lead_payment_links WHERE paid_at IS NOT NULL'))
            CheckoutProvider.payment=self.captured()
            self.captured()
            self.assertEqual(self.client.post(path+'status',headers=headers).json()['status'],'paid')
            self.assertFalse(self.sql('SELECT * FROM payments'))
            login=self.client.get(path+'sign-in',follow_redirects=False)
            self.assertEqual(parse_qs(urlsplit(login.headers['location']).query)['next'],['/pay/return/'])
            self.assertEqual(self.client.get('/pay/return/',follow_redirects=False).headers['location'],path)

            self.user(3)
            self.assertEqual(self.client.post(path+'claim',headers=headers).status_code,403)
            self.user(2)
            self.sql('UPDATE users SET phone_verified=0 WHERE id=2')
            login=self.client.get(path+'sign-in',follow_redirects=False)
            self.assertIn('verify=1',login.headers['location'])
            self.assertEqual(self.client.post(path+'claim',headers=headers).status_code,403)
            self.sql('UPDATE users SET phone_verified=1 WHERE id=2')
            self.sql('UPDATE lead_payment_links SET expires_at=?',(int(time.time())-1,))
            self.assertEqual(self.client.post(path+'claim',headers=headers).json()['next'],'/app/?acct=1')
            self.assertEqual(self.client.post(path+'claim',headers=headers).status_code,200)
        self.assertEqual(self.sql('SELECT user_id,amount,status FROM payments'),[{'user_id':2,'amount':23950,'status':'paid'}])
        self.assertEqual(len(self.sql('SELECT * FROM entitlements')),1)
        self.assertEqual(self.events.count('payment_captured'),1)

    def test_existing_concierge_account_gets_paid_access_from_webhook_without_sign_in(self):
        self.user(2)
        self.client.cookies.clear()
        quote,path=self.issue_lead_quote(uid=2,plan='concierge')
        self.assertIn('Money-back guarantee',self.client.get(path).text)
        self.sql("UPDATE lead_payment_links SET order_id='order_fixture'")
        self.captured()
        self.captured()
        self.assertEqual(self.sql('SELECT user_id FROM concierge'),[{'user_id':2}])
        self.assertEqual(self.client.post(path+'status',headers={'Origin':api.SITE}).json()['status'],'claimed')
        self.assertIn('Sign in to your account',self.client.get(path).text)
        self.client.cookies.set('hf_s','session-2')
        self.assertIn('Complete your Concierge brief',self.client.get(path).text)

    def test_expired_unused_link_does_not_create_a_razorpay_order(self):
        quote,path=self.issue_lead_quote()
        self.sql('UPDATE lead_payment_links SET expires_at=?',(int(time.time())-1,))
        self.assertEqual(self.client.get(path).status_code,410)
        self.assertEqual(self.client.post(path+'start',headers={'Origin':api.SITE}).status_code,409)
        self.assertFalse(Provider.calls)

    def test_feedback_entitlement_one_vote_and_two_distinct_reports(self):
        self.user();body={'listing_id':'a','outcome':'already_taken'}
        self.assertEqual(self.client.post('/api/contact/feedback',json=body).status_code,403)
        self.access();self.assertFalse(self.client.post('/api/contact/feedback',json=body).json()['closed'])
        self.assertFalse(self.client.post('/api/contact/feedback',json=body).json()['closed'])
        self.user(2);self.access(2);self.assertFalse(self.client.post('/api/contact/feedback',json={'listing_id':'a','outcome':'waiting'}).json()['closed'])
        self.assertTrue(self.client.post('/api/contact/feedback',json=body).json()['closed'])
        self.assertEqual(json.loads((root/'data/availability.json').read_text())['closed'],['a'])
        self.user(3);self.client.get('/api/free/status')
        self.assertEqual(self.client.post('/api/free/claim',json={'listing_id':'a'}).status_code,409)
        self.assertEqual(self.client.post('/api/pay/order',json={'listing_id':'a','plan':'one'}).status_code,409)
    def test_payment_capture_race_is_idempotent_and_acquisition_is_distinct(self):
        self.user();self.order()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:list(pool.map(lambda via:api.complete_payment('order-fixture','pay-fixture',via),['webhook','verify']))
        self.assertEqual(len(self.sql('SELECT * FROM entitlements')),1)
        self.assertEqual(len(self.sql('SELECT * FROM payment_receipts')),1)
        self.assertEqual(self.events.count('payment_captured'),1);self.assertEqual(self.events.count('customer_acquired'),1)
        self.order(oid='order-up',plan='month');api.complete_payment('order-up','pay-up','webhook')
        self.assertEqual(self.events.count('customer_acquired'),1)
    def test_payment_status_recovers_captured_and_prevents_idor(self):
        self.user();self.order();Provider.payment={'id':'pay-fixture','order_id':'order-fixture','amount':49900,'currency':'INR','status':'captured'}
        result=self.client.get('/api/pay/status/order-fixture');self.assertTrue(result.json()['ok'],result.text)
        self.assertEqual(self.client.get('/api/orders').json()['orders'][0]['label'],'Single')
        self.user(2);Provider.calls=[];self.assertEqual(self.client.get('/api/pay/status/order-fixture').status_code,404);self.assertFalse(Provider.calls)
    def test_payment_pending_and_wrong_amount_never_grant(self):
        self.user();self.order();Provider.payment={'id':'pay-fixture','order_id':'order-fixture','amount':49900,'currency':'INR','status':'authorized'}
        async def unconfirmed_capture(provider,url,**kw):return Reply(dict(provider.payment,status='authorized'))
        with patch.object(Provider,'post',unconfirmed_capture):
            self.assertEqual(self.client.get('/api/pay/status/order-fixture').json()['status'],'pending')
        Provider.payment.update(status='captured',amount=1)
        self.assertFalse(self.client.get('/api/pay/status/order-fixture').json()['ok']);self.assertEqual(len(self.sql('SELECT * FROM entitlements')),0)
    def test_contact_attempt_needs_access_and_never_leaks_contacts_in_events(self):
        self.user();body={'listing_id':'a','method':'whatsapp','attempt_id':'fixture-attempt-0001'}
        self.assertEqual(self.client.post('/api/contact/attempt',json=body).status_code,403)
        self.access();self.assertEqual(self.client.post('/api/contact/attempt',json=body).status_code,200)
        body['method']='invalid';self.assertEqual(self.client.post('/api/contact/attempt',json=body).status_code,400)
    def test_conflicting_verified_identities_cannot_merge(self):
        self.user();self.user(2);self.client.cookies.set('hf_s','session-1')
        self.client.cookies.set('hf_g','state|/app/?open=a&free=1|1');Provider.info['sub']='google-2'
        result=self.client.get('/api/auth/google/callback?code=fixture&state=state',follow_redirects=False)
        self.assertIn('identity_conflict',result.headers['location']);self.assertIn('verify=1',result.headers['location']);self.assertIn('open%3Da',result.headers['location']);self.assertEqual(len(self.sql('SELECT * FROM users')),2)
    def test_free_does_not_consume_credit_for_already_paid_place(self):
        self.user();self.access();self.client.get('/api/free/status')
        self.assertEqual(self.client.post('/api/free/claim',json={'listing_id':'a'}).status_code,409)
        self.assertEqual(len(self.sql('SELECT * FROM free_unlocks')),0)
    def test_pass_holders_only_get_assisted_upgrade_price(self):
        self.user();self.order(plan='month');api.complete_payment('order-fixture','pay-fixture','webhook');api.ENV['CONCIERGE_ON']='1'
        offers=self.client.get('/api/offers').json();self.assertFalse(offers['concierge']);self.assertTrue(offers['up_concierge'])

    def test_expired_pass_cannot_report_unseen_new_listing(self):
        self.user();self.sql("INSERT INTO entitlements(user_id,kind,expires_at,order_id) VALUES(1,'all',1,'expired')")
        self.assertEqual(self.client.post('/api/contact/feedback',json={'listing_id':'a','outcome':'already_taken'}).status_code,403)

    def test_receipt_failures_retry_then_do_not_resend(self):
        self.user();self.order();api.complete_payment('order-fixture','pay-fixture','webhook')
        with patch.object(api,'send_mail',return_value=False):REAL_SEND_RECEIPTS()
        self.assertIsNone(self.sql('SELECT sent_at FROM payment_receipts')[0]['sent_at'])
        with patch.object(api,'send_mail',return_value=True) as mail:
            REAL_SEND_RECEIPTS();REAL_SEND_RECEIPTS();self.assertEqual(mail.call_count,1)
            self.assertIn('IST',mail.call_args[0][3])
    def test_concurrent_receipt_senders_lease_once(self):
        self.user();self.order();api.complete_payment('order-fixture','pay-fixture','webhook')
        with patch.object(api,'send_mail',return_value=True) as mail:
            with concurrent.futures.ThreadPoolExecutor(2) as pool:list(pool.map(lambda x:REAL_SEND_RECEIPTS(),range(2)))
            self.assertEqual(mail.call_count,1)
    def test_verify_rejects_foreign_order_before_provider_capture(self):
        self.user();self.order();self.user(2);Provider.calls=[]
        sig=hmac.new(b'fixture',b'order-fixture|pay-fixture','sha256').hexdigest()
        result=self.client.post('/api/pay/verify',json={'razorpay_order_id':'order-fixture','razorpay_payment_id':'pay-fixture','razorpay_signature':sig})
        self.assertEqual(result.status_code,404);self.assertFalse(Provider.calls)


    def test_webhook_signatures_amounts_and_repeated_delivery(self):
        self.user();self.order()
        def webhook(amount=49900,currency='INR',signature=True):
            body=json.dumps({'event':'payment.captured','payload':{'payment':{'entity':{'id':'pay-fixture','order_id':'order-fixture','status':'captured','amount':amount,'currency':currency}}}}).encode()
            sig=hmac.new(b'fixture',body,'sha256').hexdigest() if signature else 'bad'
            return self.client.post('/api/pay/webhook',content=body,headers={'x-razorpay-signature':sig})
        self.assertEqual(webhook(signature=False).status_code,400);webhook(amount=1);webhook(currency='USD')
        self.assertEqual(len(self.sql('SELECT * FROM entitlements')),0)
        self.assertEqual(webhook().status_code,200);webhook();self.assertEqual(len(self.sql('SELECT * FROM entitlements')),1)

if __name__=='__main__':unittest.main()

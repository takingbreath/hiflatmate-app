"""Founding pilot contracts with isolated users and a fake provider; no live money or messages."""
import concurrent.futures,time,unittest
from contextlib import closing
from unittest.mock import patch
import test_customer as f
import founders,retention
api=f.api

class OrderProvider(f.Provider):
    counter=0
    async def get(self,url,**kw):
        if "/orders/" in url:return f.Reply({"items":[self.payment] if self.payment else []})
        return await super().get(url,**kw)
    async def post(self,url,**kw):
        if url.endswith('/v1/orders'):
            type(self).counter+=1
            return f.Reply({'id':'founder-fixture-'+str(type(self).counter)})
        return await super().post(url,**kw)

class FounderTests(unittest.TestCase):
    user=f.JourneyTests.user
    sql=f.JourneyTests.sql
    def setUp(self):
        f.JourneyTests.setUp(self)
        self.sql('INSERT INTO founder_campaign VALUES(1,1,?,10)',(int(time.time()),))
        api.ENV['CONCIERGE_ON']='1';api.ENV['RAZORPAY_KEY_ID']='fixture'
        p=patch.object(api.httpx,'AsyncClient',OrderProvider);p.start();self.addCleanup(p.stop)
    def options(self):return self.client.get('/api/offers?listing_id=a').json()['quotes']
    def buy(self,tier):
        q=self.options()[tier]
        return self.client.post('/api/pay/order',json={'plan':q['plan'],'listing_id':'a','expected_amount':q['amount'],'pricing_version':q['pricing_version'],'offer_id':None})
    def test_two_prices_full_guarantee_and_exact_server_amount(self):
        self.user(101);qs=self.options();self.assertEqual(set(qs),{'month','concierge'})
        self.assertEqual(qs['month']['amount'],39900);self.assertEqual(qs['concierge']['amount'],59900)
        self.assertEqual(qs['concierge']['days'],90);self.assertEqual(qs['concierge']['guarantee'],retention.GUARANTEE)
        r=self.buy('concierge');self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['amount'],59900)
        api.complete_payment(r.json()['order_id'],'fixture-payment','fixture')
        self.assertEqual(self.sql('SELECT acquisition_cohort FROM payments')[0]['acquisition_cohort'],founders.COHORT)
        self.assertEqual(self.sql('SELECT member_number FROM founder_seats')[0]['member_number'],1)
        import analytics_identity
        self.assertEqual(analytics_identity.for_user_id(api.db,101,api.ANALYTICS_ROSTER)[1]['acquisition_cohort'],founders.COHORT)
        self.assertEqual(len(self.sql('SELECT * FROM concierge')),1)
        self.assertTrue(self.client.get('/api/pay/status/'+r.json()['order_id']).json()['policy']['assisted_guarantee'])
    def test_all_access_to_concierge_credits_the_actual_399(self):
        self.user(102);r=self.buy('month');api.complete_payment(r.json()['order_id'],'fixture-payment','fixture')
        q=self.options()['up_concierge'];self.assertEqual(q['amount'],20000);self.assertEqual(q['total'],59900);self.assertEqual(q['credit'],39900)
    def test_ten_distinct_customers_no_separate_concierge_cap(self):
        for uid in range(110,120):
            self.user(uid);r=self.buy('concierge');self.assertEqual(r.status_code,200,r.text)
            api.complete_payment(r.json()['order_id'],'fixture-payment-'+str(uid),'fixture')
        self.user(120);self.assertEqual(self.options()['month']['amount'],69900)
        self.assertEqual(len(self.sql('SELECT * FROM founder_seats WHERE paid_at IS NOT NULL')),10)
    def test_concurrent_reservations_cannot_overbook_ten_seats(self):
        for uid in range(130,142):self.user(uid)
        def reserve(uid):
            with closing(api.db()) as c:
                c.execute('BEGIN IMMEDIATE')
                try:founders.reserve(c,uid,int(time.time()));c.commit();return True
                except ValueError:return False
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:result=list(pool.map(reserve,range(130,142)))
        self.assertEqual(sum(result),10)
        self.assertEqual(len(self.sql('SELECT * FROM founder_seats WHERE is_internal=0')),10)
    def test_testers_do_not_consume_customer_quota(self):
        self.user(1);r=self.buy('month');api.complete_payment(r.json()['order_id'],'fixture-payment','fixture')
        self.assertEqual(self.sql('SELECT member_number,is_internal FROM founder_seats'),[{'member_number':None,'is_internal':1}])
    def test_later_confirmed_tester_is_removed_from_the_real_member_quota(self):
        self.user(205);r=self.buy('month');api.complete_payment(r.json()['order_id'],'fixture-payment','fixture')
        self.assertEqual(self.sql('SELECT member_number FROM founder_seats')[0]['member_number'],1)
        import json
        roster=f.root/'data/analytics_internal.json';roster.write_text(json.dumps({'user_ids':[205]}));self.addCleanup(roster.unlink,missing_ok=True)
        self.client.get('/api/offers')
        self.assertEqual(self.sql('SELECT member_number,is_internal FROM founder_seats'),[{'member_number':None,'is_internal':1}])
    def test_changed_or_forged_amount_cannot_charge(self):
        self.user(150);q=self.options()['month'];r=self.client.post('/api/pay/order',json={'plan':'month','listing_id':'a','expected_amount':100,'pricing_version':q['pricing_version']});self.assertEqual(r.status_code,409)
        self.assertEqual(self.sql('SELECT * FROM founder_seats'),[])
    def test_verified_phone_without_social_is_enough_and_claim_survives_logout(self):
        self.user(160);self.sql('UPDATE users SET google_sub=NULL,google_verified=0,email=NULL WHERE id=160')
        status=self.client.get('/api/free/status').json();self.assertFalse(status['needs_google']);self.assertFalse(status['needs_phone'])
        r=self.client.post('/api/free/claim',json={'listing_id':'a'});self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.client.post('/api/free/claim',json={'listing_id':'b'}).status_code,409)
    def test_social_login_requires_verified_phone_for_free(self):
        self.user(161);self.sql('UPDATE users SET phone=NULL,phone_verified=0 WHERE id=161')
        self.assertTrue(self.client.get('/api/free/status').json()['needs_phone'])
        self.assertEqual(self.client.post('/api/free/claim',json={'listing_id':'a'}).status_code,409)
    def test_stale_verified_unpaid_hold_releases_but_pending_payment_does_not(self):
        self.user(180);r=self.buy('month');oid=r.json()['order_id']
        self.sql('UPDATE founder_seats SET reserved_at=?',(int(time.time())-3700,))
        with patch.object(api,'_founder_hold_check',0):self.client.get('/api/offers')
        self.assertEqual(self.sql('SELECT * FROM founder_seats'),[])
        self.sql('INSERT INTO founder_seats(user_id,reserved_at) VALUES(?,?)',(180,int(time.time())-3700))
        OrderProvider.payment={'id':'fixture-pending','order_id':oid,'status':'created'}
        try:
            with patch.object(api,'_founder_hold_check',0):self.client.get('/api/offers')
            self.assertEqual(len(self.sql('SELECT * FROM founder_seats')),1)
        finally:OrderProvider.payment={}
    def test_late_previous_quote_is_honoured_without_an_eleventh_member(self):
        self.user(190);r=self.buy('month');old=r.json()['order_id']
        self.sql('DELETE FROM founder_seats WHERE user_id=190')
        for uid in range(191,201):
            self.user(uid);x=self.buy('month');api.complete_payment(x.json()['order_id'],'fixture-'+str(uid),'fixture')
        api.complete_payment(old,'fixture-late','fixture')
        self.assertEqual(self.sql('SELECT acquisition_cohort FROM payments WHERE order_id=?',(old,))[0]['acquisition_cohort'],founders.HONORED_COHORT)
        self.assertEqual(len(self.sql('SELECT * FROM founder_seats WHERE member_number IS NOT NULL')),10)
        self.assertEqual(len(self.sql('SELECT * FROM entitlements WHERE order_id=?',(old,))),1)
    def test_founder_call_is_optional_owned_paid_order_only_and_records_opt_in(self):
        self.user(170);r=self.buy('month');oid=r.json()['order_id']
        self.assertEqual(self.client.post('/api/founder-call',data={'order_id':oid},follow_redirects=False).status_code,404)
        api.complete_payment(oid,'fixture-payment','fixture')
        self.assertEqual(self.sql('SELECT * FROM founder_calls'),[])
        r=self.client.post('/api/founder-call',data={'order_id':oid},follow_redirects=False);self.assertEqual(r.status_code,303,r.text)
        self.assertIn('/api/support/whatsapp?intent=founder',r.headers['location'])
        self.assertEqual(self.sql('SELECT cohort FROM founder_calls'),[{'cohort':founders.COHORT}])
        self.assertEqual(self.client.post('/api/founder-call',data={'order_id':oid},headers={'Origin':'https://attacker.invalid'},follow_redirects=False).status_code,403)

if __name__=='__main__':unittest.main()

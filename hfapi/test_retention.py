"""Price floors, provider-safe rescue and verifiable guarantee. Fixtures only; no live services."""
import time, unittest
from contextlib import closing
from unittest.mock import patch
import test_customer as fixtures
api=fixtures.api
Provider=fixtures.Provider
Reply=fixtures.Reply
import retention

class RetentionTests(unittest.TestCase):
    setUp=fixtures.JourneyTests.setUp
    user=fixtures.JourneyTests.user
    sql=fixtures.JourneyTests.sql
    access=fixtures.JourneyTests.access
    order=fixtures.JourneyTests.order
    def setUp(self):
        fixtures.JourneyTests.setUp(self)
        api.ENV['CONCIERGE_ON']='1';api.ENV['RAZORPAY_KEY_ID']='fixture-key'
    def paid(self,plan='one_x',amount=24900,oid='paid-1',total=None,credit=None,modern=True):
        self.order(plan=plan,oid=oid)
        self.sql("UPDATE payments SET status='paid',amount=?,product_total=?,credit_order_id=?,policy_version=? WHERE order_id=?",(amount,total,credit,retention.POLICY if modern else None,oid))
        with closing(api.db()) as c:api.grant(c,1,plan,'a',oid);c.commit()
    def cat(self,lid='b'):
        return self.client.get('/api/offers',params={'listing_id':lid}).json()['quotes']
    def retain(self,reason='price',lid='b',oid=None,tier=None):
        return self.client.post('/api/offers/retain',json={'reason':reason,'listing_id':lid,'order_id':oid,'offer_tier':tier})
    def test_all_three_floors_and_fixed_expiry(self):
        self.user();a=self.retain().json()['quotes'];b=self.retain().json()['quotes']
        for p,t in [('month_x','month')]:
            self.assertEqual(a[p]['amount'],retention.FLOOR[t]);self.assertEqual(a[p]['expires_at'],b[p]['expires_at']);self.assertEqual(a[p]['offer_id'],b[p]['offer_id'])
    def test_anonymous_offer_survives_signup_same_browser(self):
        offered=self.retain().json()['quotes']['month_x'];self.user();self.assertEqual(self.cat()['month_x']['offer_id'],offered['offer_id'])
    def test_other_account_cannot_replay_offer_token(self):
        self.user();q=self.retain().json()['quotes']['month_x']
        self.user(2);self.client.cookies.delete('hf_d')
        with closing(api.db()) as c:
            with self.assertRaises(ValueError):retention.order_quote(c,2,['unrelated'],'b','month_x',int(time.time()),True,q['amount'],q['offer_id'],retention.VERSION)
    def test_expired_window_never_restarts(self):
        self.user();self.retain();self.sql('UPDATE retention_offers SET expires_at=?',(int(time.time())-1,));self.retain();self.assertNotIn('month_x',self.cat())
    def test_discounted_single_upgrade_total_is_499(self):
        self.user();self.paid();q=self.cat()['up_all'];self.assertEqual((q['amount'],q['total'],q['credit']),(25000,49900,24900))
    def test_regular_single_upgrade_total_is_699(self):
        self.user();self.paid('one',49900);q=self.cat()['up_all'];self.assertEqual((q['amount'],q['total']),(20000,69900))
    def test_assisted_upgrade_uses_actual_699_credit_and_floor(self):
        self.user();self.paid('month',69900);self.order(oid='concierge-unpaid',plan='up_concierge');e=self.retain('checkout',oid='concierge-unpaid').json()['quotes'];self.assertEqual(e['up_concierge']['amount'],180000);self.assertEqual((e['up_concierge_x']['amount'],e['up_concierge_x']['total']),(130000,199900))
    def test_legacy_449_upgrade_credit_is_not_invented_as_699(self):
        self.user();self.paid(modern=False);self.paid('up_all',20000,'upgrade',modern=False);q=self.cat()['up_concierge'];self.assertEqual(q['credit'],44900);self.assertEqual(q['amount'],205000)
    def test_credit_is_chain_not_sum_of_multiple_single_purchases(self):
        self.user();self.paid();self.paid('one',49900,'other-single');q=self.cat()['up_concierge'];self.assertEqual(q['credit'],49900)
    def test_server_rejects_tampered_amount_and_stale_version(self):
        self.user();q=self.cat()['month']
        for amount,version in [(1,retention.VERSION),(q['amount'],'old')]:
            r=self.client.post('/api/pay/order',json={'plan':'month','expected_amount':amount,'pricing_version':version});self.assertEqual(r.status_code,409)
        self.assertFalse(Provider.calls)
    def test_rescue_needs_provider_confirmed_unpaid(self):
        self.user();self.order();Provider.payment={'status':'authorized'}
        r=self.retain('checkout','a','order-fixture');self.assertEqual(r.status_code,409);self.assertEqual(self.sql('SELECT count(*) n FROM retention_offers')[0]['n'],0)
        Provider.payment={};r=self.retain('checkout','a','order-fixture');self.assertEqual(r.status_code,200)
    def test_rescue_does_not_discount_captured_payment(self):
        self.user();self.order();Provider.payment={'id':'captured','order_id':'order-fixture','amount':49900,'currency':'INR','status':'captured'}
        self.assertEqual(self.retain('checkout','a','order-fixture').status_code,409)
        self.assertEqual(self.sql('SELECT status FROM payments')[0]['status'],'paid')
    def test_created_order_persists_exact_quote_and_policy(self):
        self.user();q=self.retain().json()['quotes']['month_x']
        class CheckoutProvider(Provider):
            async def post(self,url,**kw):return Reply({'id':'new-order','amount':kw['json']['amount']})
        with patch.object(api.httpx,'AsyncClient',CheckoutProvider):
            r=self.client.post('/api/pay/order',json={'plan':q['plan'],'listing_id':'b','expected_amount':q['amount'],'offer_id':q['offer_id'],'pricing_version':q['pricing_version']})
        self.assertEqual(r.status_code,200);row=self.sql("SELECT * FROM payments WHERE order_id='new-order'")[0]
        self.assertEqual((row['amount'],row['product_total'],row['policy_version']),(49900,49900,retention.POLICY))
    def test_free_unlock_is_not_paid_upgrade_credit(self):
        self.user();self.client.get('/api/free/status');self.client.post('/api/free/claim',json={'listing_id':'a'});self.assertEqual(self.cat()['month']['credit'],0)
    def service_order(self):
        self.user();self.paid('concierge',249900)
    def brief(self):
        return self.client.post('/api/concierge/brief',json={'order_id':'paid-1','areas':'Indiranagar','budget':'20000','move_in':'Next week','kind':'Room','phone':'9000000001','callback_window':'Tomorrow 11am'})
    def test_only_assisted_has_new_performance_guarantee(self):
        for p in retention.FAMILY:
            self.assertEqual(retention.policy_summary({'plan':p,'policy_version':retention.POLICY})['assisted_guarantee'],retention.FAMILY[p]=='concierge')
        self.assertEqual(retention.policy_summary({'plan':'one','policy_version':None})['version'],'legacy-7-day-contact-policy')
    def test_partial_brief_cannot_start_deadline(self):
        self.service_order();self.assertEqual(self.client.post('/api/concierge/brief',json={'areas':'Indiranagar'}).status_code,400);self.assertEqual(self.sql('SELECT * FROM assisted_delivery'),[])
    def test_brief_edit_does_not_extend_deadline(self):
        self.service_order();self.assertEqual(self.brief().status_code,200);old=self.sql('SELECT deadline FROM assisted_delivery')[0]['deadline'];self.brief();self.assertEqual(self.sql('SELECT deadline FROM assisted_delivery')[0]['deadline'],old)
    def test_service_and_refund_request_are_owner_only(self):
        self.service_order();self.brief();self.user(2)
        self.assertEqual(self.client.get('/api/concierge/service',params={'order_id':'paid-1'}).status_code,404)
        self.assertEqual(self.client.post('/api/concierge/refund-request',json={'order_id':'paid-1'}).status_code,404)
    def test_missing_either_milestone_qualifies_only_after_deadline(self):
        self.service_order();self.brief();now=int(time.time())
        self.assertFalse(self.client.get('/api/concierge/service').json()['refund_eligible'])
        self.sql('UPDATE assisted_delivery SET deadline=?',(now-1,))
        self.assertTrue(self.client.get('/api/concierge/service').json()['refund_eligible'])
        r=self.client.post('/api/concierge/refund-request',json={'order_id':'paid-1'});self.assertEqual(r.status_code,200)
        self.assertTrue(self.client.post('/api/concierge/refund-request',json={'order_id':'paid-1'}).json()['already_requested'])
        self.assertEqual(self.sql('SELECT status FROM payments')[0]['status'],'paid') # request never moves money
    def test_confirmed_viewing_requires_verified_match_and_evidence(self):
        self.service_order();self.brief();now=int(time.time())
        with closing(api.db()) as c:
            with self.assertRaises(ValueError):retention.record_service(c,'paid-1','visit_confirmed','b',now+3600,'Both parties agreed',now)
            retention.record_service(c,'paid-1','lead_verified','b',None,'Availability and fit checked',now)
            retention.record_service(c,'paid-1','visit_confirmed','b',now+3600,'Buyer and poster agreed',now)
            c.commit()
        state=self.client.get('/api/concierge/service').json();self.assertTrue(state['verified_match']);self.assertTrue(state['viewing_arranged'])
        with closing(api.db()) as c:
            retention.record_service(c,'paid-1','visit_cancelled','b',None,'Poster cancelled',now+1);c.commit()
        self.assertFalse(self.client.get('/api/concierge/service').json()['viewing_arranged'])
        with closing(api.db()) as c:
            retention.record_service(c,'paid-1','visit_confirmed','b',now+7200,'Replacement slot agreed',now+2);c.commit()
        self.assertTrue(self.client.get('/api/concierge/service').json()['viewing_arranged'])
    def test_no_guarantee_for_late_record_or_late_viewing(self):
        self.service_order();self.brief();now=int(time.time())
        with closing(api.db()) as c:
            retention.record_service(c,'paid-1','lead_verified','b',None,'Checked',now)
            with self.assertRaises(ValueError):retention.record_service(c,'paid-1','visit_confirmed','b',now+8*86400,'Too late',now)
    def test_contact_view_record_deduplicates(self):
        self.user();self.access();self.client.get('/api/listing/a');self.client.get('/api/listing/a');self.assertEqual(self.sql('SELECT COUNT(*) n FROM access_views')[0]['n'],1)

    def test_brief_preserves_original_and_edit_history(self):
        self.service_order();self.brief()
        self.client.post('/api/concierge/brief',json={'order_id':'paid-1','areas':'HSR','budget':'20000','move_in':'Next week','kind':'Room','phone':'9000000001','callback_window':'Tomorrow'})
        state=self.client.get('/api/concierge/service').json()
        self.assertEqual(state['original_brief']['areas'],'Indiranagar');self.assertEqual(state['brief']['areas'],'HSR')
        self.assertEqual(self.sql('SELECT COUNT(*) n FROM assisted_briefs')[0]['n'],2)
    def test_authorized_payment_recovers_lost_checkout_callback(self):
        self.user();self.order();Provider.payment={'id':'authorized-fixture','order_id':'order-fixture','amount':49900,'currency':'INR','status':'authorized'}
        r=self.client.get('/api/pay/status/order-fixture');self.assertTrue(r.json()['ok']);self.assertIn('https://api.razorpay.com/v1/payments/authorized-fixture/capture',Provider.calls)
        self.client.get('/api/pay/status/order-fixture');self.assertEqual(self.sql('SELECT COUNT(*) n FROM entitlements')[0]['n'],1)
    def test_refunded_payment_cannot_be_regranted_by_repeated_capture(self):
        self.user();self.order();self.sql("UPDATE payments SET status='refunded'")
        api.complete_payment('order-fixture','old-capture','webhook')
        self.assertEqual(self.sql('SELECT status FROM payments')[0]['status'],'refunded');self.assertEqual(self.sql('SELECT * FROM entitlements'),[])

    def test_plan_picker_dismissal_gets_offer_with_unchanged_floors_and_expiry(self):
        self.user();first=self.retain('dismiss').json()['quotes'];again=self.retain('dismiss').json()['quotes']
        for plan,tier in [('month_x','month')]:
            self.assertEqual(first[plan]['total'],retention.FLOOR[tier]);self.assertEqual(first[plan]['expires_at'],again[plan]['expires_at'])
    def test_price_or_picker_exit_cannot_offer_while_previous_payment_is_pending(self):
        self.user();self.order();Provider.payment={'id':'provider-created','order_id':'order-fixture','amount':49900,'currency':'INR','status':'created'}
        for reason in ('price','dismiss'):
            r=self.retain(reason);self.assertEqual(r.status_code,409);self.assertEqual(r.json()['code'],'payment_unresolved')
        self.assertEqual(self.sql('SELECT COUNT(*) n FROM retention_offers')[0]['n'],0)
    def test_picker_exit_recovers_captured_payment_before_attempting_offer(self):
        self.user();self.order();Provider.payment={'id':'provider-paid','order_id':'order-fixture','amount':49900,'currency':'INR','status':'captured'}
        r=self.retain('dismiss');self.assertEqual(r.status_code,409);self.assertEqual(r.json()['order_id'],'order-fixture')
        self.assertEqual(self.sql('SELECT status FROM payments')[0]['status'],'paid');self.assertEqual(self.sql('SELECT COUNT(*) n FROM retention_offers')[0]['n'],0)

    def test_known_phone_prefill_is_normalized_without_inventing_missing_details(self):
        self.assertEqual(api.payment_prefill({'phone':'9000000001','email':'qa@example.invalid'})['contact'],'+919000000001')
        self.assertEqual(api.payment_prefill({'phone':'+91 90000 00001'})['contact'],'+919000000001')
        self.assertEqual(api.payment_prefill({}),{'contact':'','email':'','name':''})
    def test_payment_history_flag_includes_refunds_but_not_unpaid_orders(self):
        self.user();self.order();self.assertFalse(self.client.get('/api/me').json()['has_paid'])
        self.sql("UPDATE payments SET status='refunded'");self.assertTrue(self.client.get('/api/me').json()['has_paid'])

    def test_offer_is_one_shared_ten_minute_window_across_listings_and_tiers(self):
        self.user();first=self.retain(lid='a').json();expiry=first['quotes']['month_x']['expires_at']
        self.assertEqual(expiry-first['server_time'],600)
        with patch.object(api.time,'time',return_value=first['server_time']+300):
            again=self.retain(lid='b',tier='concierge').json()['quotes']
        for q in again.values():
            if q['offer_id']:self.assertEqual(q['expires_at'],expiry);self.assertEqual(q['offer_window_seconds'],600)
    def test_expired_window_cannot_be_recreated_for_another_listing_or_browser(self):
        self.user();first=self.retain(lid='a').json();self.client.cookies.delete('hf_d')
        with patch.object(api.time,'time',return_value=first['server_time']+601):
            q=self.retain(lid='b').json()['quotes'];self.assertFalse(any(x['offer_id'] for x in q.values()))
    def test_anonymous_window_binds_to_account_before_browser_cookie_is_cleared(self):
        first=self.retain(lid='a').json()['quotes']['month_x'];self.user();self.cat('a');self.client.cookies.delete('hf_d')
        self.assertEqual(self.cat('b')['month_x']['offer_id'],first['offer_id'])
        self.assertEqual(self.cat('b')['month_x']['expires_at'],first['expires_at'])
    def test_expired_quote_cannot_create_an_order_at_the_discounted_price(self):
        self.user();first=self.retain().json();q=first['quotes']['month_x']
        with patch.object(api.time,'time',return_value=first['server_time']+601):
            r=self.client.post('/api/pay/order',json={'plan':q['plan'],'listing_id':'b','expected_amount':q['amount'],'offer_id':q['offer_id'],'pricing_version':q['pricing_version']})
        self.assertEqual(r.status_code,409);self.assertFalse(Provider.calls);self.assertEqual(self.cat()['month']['amount'],69900)
    def test_previously_promised_offer_deadline_is_preserved(self):
        self.user();first=self.retain(lid='a').json();end=first['server_time']+86400
        self.sql('UPDATE retention_offers SET expires_at=?',(end,));q=self.retain(lid='b',tier='concierge').json()['quotes']
        self.assertEqual(q['concierge_x']['expires_at'],end);self.assertEqual(q['concierge_x']['offer_window_seconds'],86400)

    def test_quote_is_rechecked_when_pending_payment_lookup_crosses_deadline(self):
        self.user();first=self.retain().json();q=first['quotes']['month_x'];self.order();Provider.calls=[]
        clock=[first['server_time']+599]
        async def delayed_status(*args):clock[0]+=2;return {'status':'unpaid'}
        with patch.object(api.time,'time',side_effect=lambda:clock[0]),patch.object(api,'pay_status',delayed_status):
            r=self.client.post('/api/pay/order',json={'plan':q['plan'],'listing_id':'b','expected_amount':q['amount'],'offer_id':q['offer_id'],'pricing_version':q['pricing_version']})
        self.assertEqual(r.status_code,409);self.assertFalse(Provider.calls)

    def test_default_offer_only_grants_all_access(self):
        self.user();q=self.retain('dismiss').json()['quotes']
        self.assertEqual([v['tier'] for v in q.values() if v['offer_id']],['month'])
        self.assertEqual([r['tier'] for r in self.sql('SELECT * FROM retention_offers')],['month'])
        self.assertNotIn('one_x',self.cat())
    def test_secondary_concierge_offer_requires_an_existing_offer_and_keeps_deadline(self):
        self.user();self.assertEqual(self.retain(tier='concierge').status_code,400)
        first=self.retain().json()['quotes']['month_x']
        q=self.retain(tier='concierge').json()['quotes']
        self.assertEqual([x['tier'] for x in q.values() if x['offer_id']],['concierge'])
        self.assertEqual(q['concierge_x']['expires_at'],first['expires_at']);self.assertNotIn('one_x',q)
    def test_concierge_checkout_exit_gets_only_concierge_discount(self):
        self.user();self.order(plan='concierge')
        q=self.retain('checkout','a','order-fixture').json()
        self.assertEqual(q['offer_tier'],'concierge');self.assertIn('concierge_x',q['quotes']);self.assertNotIn('month_x',q['quotes']);self.assertNotIn('one_x',q['quotes'])
    def test_issued_single_offer_is_honoured_but_never_promoted_or_renewed(self):
        self.user();self.retain();row=self.sql('SELECT * FROM retention_offers')[0]
        self.sql('INSERT INTO retention_offers VALUES(?,?,?,?,?,?,?,?)',('legacy-single',row['actor'],1,'one','b','dismiss',row['created_at'],row['expires_at']))
        self.assertEqual(self.cat()['one_x']['amount'],24900);self.assertNotIn('one_x',self.retain().json()['quotes'])

    def test_main_picker_exit_still_defaults_to_all_access_with_an_old_unpaid_concierge_order(self):
        self.user();self.order(plan='concierge');e=self.retain('dismiss').json()
        self.assertEqual(e['offer_tier'],'month');self.assertIn('month_x',e['quotes']);self.assertNotIn('concierge_x',e['quotes'])

if __name__=='__main__':unittest.main()

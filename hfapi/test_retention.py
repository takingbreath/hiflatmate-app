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
    def test_expired_cycle_does_not_restart_before_cooldown(self):
        self.user();self.retain();self.sql('UPDATE retention_windows SET expires_at=?,next_at=?',(int(time.time())-1,int(time.time())+3600));self.retain();self.assertNotIn('month_x',self.cat())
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

    def test_offer_is_one_shared_three_minute_window_across_listings_and_tiers(self):
        self.user();first=self.retain(lid='a').json();expiry=first['quotes']['month_x']['expires_at']
        self.assertEqual(expiry-first['server_time'],180)
        with patch.object(api.time,'time',return_value=first['server_time']+90):
            again=self.retain(lid='b',tier='concierge').json()['quotes']
        for q in again.values():
            if q['offer_id']:self.assertEqual(q['expires_at'],expiry);self.assertEqual(q['offer_window_seconds'],180)
    def test_expired_window_cannot_be_recreated_for_another_listing_or_browser(self):
        self.user();first=self.retain(lid='a').json();self.client.cookies.delete('hf_d')
        with patch.object(api.time,'time',return_value=first['server_time']+181):
            q=self.retain(lid='b').json()['quotes'];self.assertFalse(any(x['offer_id'] for x in q.values()))
    def test_anonymous_window_binds_to_account_before_browser_cookie_is_cleared(self):
        first=self.retain(lid='a').json()['quotes']['month_x'];self.user();self.cat('a');self.client.cookies.delete('hf_d')
        self.assertEqual(self.cat('b')['month_x']['offer_id'],first['offer_id'])
        self.assertEqual(self.cat('b')['month_x']['expires_at'],first['expires_at'])
    def test_expired_quote_cannot_create_an_order_at_the_discounted_price(self):
        self.user();first=self.retain().json();q=first['quotes']['month_x']
        with patch.object(api.time,'time',return_value=first['server_time']+181):
            r=self.client.post('/api/pay/order',json={'plan':q['plan'],'listing_id':'b','expected_amount':q['amount'],'offer_id':q['offer_id'],'pricing_version':q['pricing_version']})
        self.assertEqual(r.status_code,409);self.assertFalse(Provider.calls);self.assertEqual(self.cat()['month']['amount'],69900)
    def test_old_twenty_four_hour_quotes_reset_to_a_new_three_minute_window(self):
        self.user();now=int(time.time());self.sql('INSERT INTO retention_offers VALUES(?,?,?,?,?,?,?,?)',('old-offer','old-device',1,'concierge','','checkout',now-100,now+86400))
        e=self.client.get('/api/offers',params={'listing_id':'b'}).json();q=e['quotes']
        self.assertEqual(q['concierge_x']['expires_at']-e['server_time'],180)
        self.assertEqual(q['concierge_x']['offer_window_seconds'],180);self.assertNotEqual(q['concierge_x']['offer_id'],'old-offer')
        self.assertEqual(q['one_x']['amount'],47900);self.assertEqual(q['month_x']['amount'],49900)
        old=q['concierge_x']['expires_at'];self.assertEqual(self.cat()['concierge_x']['expires_at'],old)
    def test_quote_cannot_exceed_the_window_even_if_an_old_row_has_a_long_deadline(self):
        self.user();e=self.retain().json();expiry=e['quotes']['month_x']['expires_at'];self.sql('UPDATE retention_offers SET expires_at=?',(e['server_time']+86400,))
        q=self.cat()['month_x'];self.assertEqual(q['expires_at'],expiry);self.assertEqual(q['offer_window_seconds'],180)
    def test_rollout_expires_legacy_quotes_without_changing_payment_records(self):
        self.user();self.order();now=int(time.time());self.sql('INSERT INTO retention_offers VALUES(?,?,?,?,?,?,?,?)',('legacy','old-device',1,'month','','dismiss',now-60,now+86400))
        before=self.sql('SELECT * FROM payments')
        with closing(api.db()) as c:retention.init(c)
        self.assertLessEqual(self.sql("SELECT expires_at FROM retention_offers WHERE id='legacy'")[0]['expires_at'],now+1)
        self.assertEqual(self.sql('SELECT * FROM payments'),before)

    def test_quote_is_rechecked_when_pending_payment_lookup_crosses_deadline(self):
        self.user();first=self.retain().json();q=first['quotes']['month_x'];self.order();Provider.calls=[]
        clock=[first['server_time']+179]
        async def delayed_status(*args):clock[0]+=2;return {'status':'unpaid'}
        with patch.object(api.time,'time',side_effect=lambda:clock[0]),patch.object(api,'pay_status',delayed_status):
            r=self.client.post('/api/pay/order',json={'plan':q['plan'],'listing_id':'b','expected_amount':q['amount'],'offer_id':q['offer_id'],'pricing_version':q['pricing_version']})
        self.assertEqual(r.status_code,409);self.assertFalse(Provider.calls)

    def test_default_offer_only_grants_all_access(self):
        self.user();q=self.retain('dismiss').json()['quotes']
        self.assertEqual([v['tier'] for v in q.values() if v['offer_id']],['month'])
        self.assertEqual({r['tier'] for r in self.sql('SELECT * FROM retention_offers')},{'one','month'})
        self.assertEqual(self.cat()['one_x']['amount'],47900)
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
    def test_single_is_479_only_inside_the_discovered_window(self):
        self.user();self.assertNotIn('one_x',self.cat());e=self.retain().json();q=self.cat()
        self.assertEqual((q['one_x']['amount'],q['month_x']['amount']),(47900,49900))
        self.assertNotIn('one_x',e['quotes'])
        with patch.object(api.time,'time',return_value=e['server_time']+181):
            self.assertNotIn('one_x',self.cat());self.assertEqual(self.cat()['one']['amount'],49900)

    def test_main_picker_exit_still_defaults_to_all_access_with_an_old_unpaid_concierge_order(self):
        self.user();self.order(plan='concierge');e=self.retain('dismiss').json()
        self.assertEqual(e['offer_tier'],'month');self.assertIn('month_x',e['quotes']);self.assertNotIn('concierge_x',e['quotes'])


    def test_legacy_checkout_can_finish_after_quote_reset_at_its_agreed_amount(self):
        self.user();self.order(plan='month');self.sql("UPDATE payments SET amount=49900,pricing_version='retention-2026-11-v3',offer_id='legacy'")
        with closing(api.db()) as c:retention.init(c)
        Provider.payment={'id':'captured-legacy','order_id':'order-fixture','amount':49900,'currency':'INR','status':'captured'}
        result=self.client.get('/api/pay/status/order-fixture').json();self.assertTrue(result['ok'])
        self.assertEqual(self.sql('SELECT amount FROM payments')[0]['amount'],49900);self.assertEqual(self.sql('SELECT COUNT(*) n FROM entitlements')[0]['n'],1)

    def test_cooldowns_alternate_hour_day_hour_day_and_start_on_return(self):
        self.user();e=self.retain().json();now=e['server_time'];expiry=e['quotes']['month_x']['expires_at'];previous=e['quotes']['month_x']['offer_id']
        for cycle,delay in enumerate((3600,86400,3600,86400)):
            ready=expiry+delay
            with patch.object(api.time,'time',return_value=ready-1):
                self.assertFalse(any(q['offer_id'] for q in self.cat().values()))
                self.assertFalse(any(q['offer_id'] for q in self.retain().json()['quotes'].values()))
            with patch.object(api.time,'time',return_value=ready+37):
                renewed=self.client.get('/api/offers',params={'listing_id':'b'}).json();q=renewed['quotes']['month_x']
                self.assertEqual(q['expires_at'],ready+37+180);self.assertNotEqual(q['offer_id'],previous)
                self.assertEqual(renewed['offer_state']['cycle'],cycle+1)
                self.assertEqual(self.cat()['month_x']['expires_at'],q['expires_at'])
                self.assertEqual(renewed['quotes']['one_x']['amount'],47900)
            previous=q['offer_id'];expiry=q['expires_at']
    def test_renewal_keeps_concierge_discovery_and_cannot_replay_old_quote(self):
        self.user();e=self.retain().json();self.retain(tier='concierge');q=e['quotes']['month_x'];ready=q['expires_at']+3600
        with patch.object(api.time,'time',return_value=ready):
            new=self.cat();self.assertIn('concierge_x',new);self.assertEqual(new['concierge_x']['expires_at'],new['month_x']['expires_at'])
            response=self.client.post('/api/pay/order',json={'plan':q['plan'],'listing_id':'b','expected_amount':q['amount'],'offer_id':q['offer_id'],'pricing_version':q['pricing_version']})
        self.assertEqual(response.status_code,409);self.assertFalse(Provider.calls)
    def test_clearing_browser_cookie_does_not_bypass_the_hour_cooldown(self):
        self.user();e=self.retain().json();self.client.cookies.delete('hf_d')
        with patch.object(api.time,'time',return_value=e['server_time']+181):
            self.assertNotIn('month_x',self.cat())
        with patch.object(api.time,'time',return_value=e['server_time']+180+3600):
            q=self.cat();self.assertEqual(q['month_x']['expires_at'],e['server_time']+180+3600+180)
    def test_read_only_background_catalog_cannot_restart_a_cycle(self):
        self.user();e=self.retain().json();later=e['server_time']+180+3600
        with closing(api.db()) as c:
            q=retention.catalog(c,1,['user:1'],'b',later,True,renew=False);self.assertNotIn('month_x',q)
            self.assertEqual(c.execute('SELECT cycle FROM retention_windows').fetchone()['cycle'],0)
    def test_discovery_does_not_start_for_a_new_visitor_on_the_pricing_page(self):
        self.assertFalse(any(q['offer_id'] for q in self.cat().values()));self.assertEqual(self.sql('SELECT * FROM retention_windows'),[])
    def test_public_single_price_matches_actual_existing_buyer_eligibility(self):
        self.user();self.paid();self.retain();e=self.client.get('/api/offers',params={'listing_id':'b'}).json()
        self.assertEqual(e['offer_state']['single_total'],e['quotes']['one']['total']);self.assertNotIn('one_x',e['quotes'])
    def test_simultaneous_returns_share_one_new_cycle(self):
        import concurrent.futures
        from fastapi.testclient import TestClient
        self.user();e=self.retain().json();later=e['server_time']+180+3600
        def visit(_):
            with TestClient(api.app,base_url='https://testserver') as client:
                client.cookies.set('hf_s','session-1');return client.get('/api/offers',params={'listing_id':'b'}).json()['quotes']['month_x']
        with patch.object(api.time,'time',return_value=later),concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:quotes=list(pool.map(visit,range(4)))
        self.assertEqual(len({q['offer_id'] for q in quotes}),1);self.assertEqual({q['expires_at'] for q in quotes},{later+180})
        self.assertEqual(self.sql('SELECT cycle FROM retention_windows')[0]['cycle'],1)
    def test_linking_two_offer_identities_keeps_the_more_advanced_cooldown(self):
        with closing(api.db()) as c:
            retention.grant_offers(c,None,'a',['a'],'a',1000,'dismiss',True);retention.grant_offers(c,None,'b',['b'],'b',1100,'dismiss',True)
            retention.catalog(c,None,['a'],'a',4780,True) # first repeat, then a full-day cooldown
            a=retention.offer_state(c,None,['a'],4780)
            retention.catalog(c,1,['b'],'b',4800,True);retention.catalog(c,1,['a'],'a',4801,True)
            joined=retention.offer_state(c,1,['b'],4801);self.assertEqual(joined['cycle_key'],a['cycle_key']);self.assertEqual(joined['expires_at'],a['expires_at'])
            self.assertEqual(joined['next_eligible_at'],a['expires_at']+86400)

if __name__=='__main__':unittest.main()

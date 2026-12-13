"""Broker product (1 Dec 2026): price ladder, GST, leads, credits, export, keys, API v1, and the tenant 25-place limit.
Fake identities and a fake payment provider only; no live services or money."""
import concurrent.futures, hmac, io, json, os, tempfile, time, unittest, zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import test_customer as fixture   # one shared fixture folder for every API test module (as test_founders.py)
api = fixture.api
root = fixture.root
FEED = root / 'data' / 'broker_feed.json'
os.environ['HF_BROKER_FEED'] = str(FEED)
import broker_plan as bp


def place(pid, phone=True, status='live', posted='2026-11-30T10:00', **kw):
    return {'place_id': pid, 'sid': 's' + pid, 'url': f'/bangalore/hsr-layout/{pid}/', 'status': status,
            'closed': {'reason': 'expired', 'at': '2026-11-29'} if status == 'closed' else None,
            'kind': kw.get('kind', 'Whole flat for rent'), 'area': kw.get('area', 'HSR Layout'), 'soc': None, 'bhk': kw.get('bhk', 2),
            'rent': kw.get('rent', 30000), 'deposit': 100000, 'furn': 'Furnished', 'for': None, 'avail': None,
            'title': f'Flat {pid}', 'summary': 'A flat', 'photo': None, 'posted': posted, 'first_posted': '2026-11-20T10:00',
            'days_on_market': 10, 'reposts': kw.get('reposts', 1), 'last_repost': None, 'rent_first': None, 'rent_change': None,
            'has_phone': phone, 'contact_kinds': ['phone'] if phone else ['post']}


class Provider:
    """Fake Razorpay: orders get ids; every payment is captured for the order and amount asked."""
    orders = {}
    n = 0
    def __init__(self, **kw): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): pass
    async def post(self, url, **kw):
        if url.endswith('/orders'):
            Provider.n += 1
            oid = f'order_fix{Provider.n}'
            Provider.orders[oid] = kw['json']['amount']
            return Reply({'id': oid, 'amount': kw['json']['amount']})
        return Reply({})
    async def get(self, url, **kw):
        if '/payments/' in url and '/orders/' not in url:
            pid = url.rsplit('/', 1)[1]
            oid = pid.replace('pay_', 'order_')
            return Reply({'id': pid, 'order_id': oid, 'amount': Provider.orders.get(oid), 'currency': 'INR', 'status': 'captured'})
        if '/orders/' in url:
            return Reply({'items': []})
        return Reply({})


class Reply:
    status_code = 200
    def __init__(self, data): self.data = data
    def json(self): return self.data


class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(api.app, base_url='https://testserver')
        with closing(api.db()) as c:
            for t in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(): c.execute(f'DELETE FROM {t[0]}')
            c.commit()
        api._hits.clear(); api.placedb._S.update(live=None, checked=0, source=None, mtimes=None)
        places = {p['place_id']: p for p in [place('p1'), place('p2', phone=False), place('p3'), place('p4', status='closed'),
                                             place('p5', area='Whitefield', reposts=3), place('p6', phone=False, kind='Room in shared flat', bhk=None)]}
        self.feed = {'version': 1, 'built': '2026-12-01T10:00', 'city': 'Bangalore', 'places': places,
                     'rent_stats': [{'area': 'HSR Layout', 'kind': 'Whole flat for rent', 'bhk': 2, 'days': 30, 'n': 9, 'p25': 1, 'median': 2, 'p75': 3}],
                     'proof': {'new_7d': 6}}
        FEED.write_text(json.dumps(self.feed)); api.broker._feed = (None, None)
        locked = {'s' + k: {'link': f'https://example.invalid/post/{k}', 'phones': ['9876543210'] if v['has_phone'] else [],
                            'people': [{'name': 'Asha', 'phone': '9876543210' if v['has_phone'] else None, 'role': 'owner'}],
                            'text': f'Full post {k}', 'maps': ['https://maps.example.invalid/x'], 'whatsapp': [], 'emails': [], 'links': []}
                  for k, v in places.items()}
        locked.update({'a': {'link': 'x'}, 'b': {'link': 'y'}})
        (root / 'data' / 'locked.json').write_text(json.dumps(locked))
        (root / 'data' / 'places_live.json').write_text(json.dumps({k: {} for k in list(locked)}))
        api.ENV['RAZORPAY_KEY_ID'] = 'rzp_test_fixture'
        self.events = []
        for target, value in [('ph', lambda n, *a, **kw: self.events.append((n, a[1] if len(a) > 1 else None))),
                              ('capi_purchase', lambda *a: self.events.append(('capi', None))), ('send_receipts', lambda: None),
                              ('_mail_bg', lambda *a: None), ('concierge_notify', lambda *a: None), ('send_mail', lambda *a: True)]:
            p = patch.object(api, target, value); p.start(); self.addCleanup(p.stop)
        p = patch.object(api.broker, 'send_mail', lambda *a: True); p.start(); self.addCleanup(p.stop)
        p = patch.object(api.broker, 'internal', lambda c, uid: False); p.start(); self.addCleanup(p.stop)   # fixture user 1 is on the tester roster
        p = patch.object(bp.httpx, 'AsyncClient', Provider); p.start(); self.addCleanup(p.stop)
        Provider.orders = {}

    # ---- helpers
    def user(self, uid=1, client=None):
        now = int(time.time())
        with closing(api.db()) as c:
            c.execute('INSERT OR IGNORE INTO users(id,phone,google_sub,email,created_at,phone_verified,google_verified) VALUES(?,?,?,?,?,?,?)',
                      (uid, f'98000{uid:05d}', f'g-{uid}', f'u{uid}@example.invalid', now, 1, 1))
            c.execute('INSERT INTO sessions VALUES(?,?,?,?)', (f'session-{uid}-{now}-{os.urandom(2).hex()}', uid, now, now + 86400)); c.commit()
            tok = c.execute('SELECT token FROM sessions WHERE user_id=? ORDER BY rowid DESC LIMIT 1', (uid,)).fetchone()[0]
        (client or self.client).cookies.set('hf_s', tok)
        return uid

    def sql(self, q, a=()):
        with closing(api.db()) as c:
            r = [dict(x) for x in c.execute(q, a).fetchall()]; c.commit(); return r

    def billing(self, state='29', gstin=''):
        r = self.client.post('/api/broker/billing', json={'company': 'Acme Realty', 'gstin': gstin, 'billing_state': state, 'invoice_email': 'acc@example.invalid'})
        self.assertEqual(r.status_code, 200, r.text)

    def pay(self, kind='annual', **kw):
        r = self.client.post('/api/broker/pay/order', json={'kind': kind, **kw})
        self.assertEqual(r.status_code, 200, r.text)
        o = r.json(); oid = o['order_id']; pid = oid.replace('order_', 'pay_')
        sig = hmac.new(b'fixture', f'{oid}|{pid}'.encode(), 'sha256').hexdigest()
        v = self.client.post('/api/broker/pay/verify', json={'razorpay_order_id': oid, 'razorpay_payment_id': pid, 'razorpay_signature': sig})
        self.assertEqual(v.status_code, 200, v.text)
        return o, v.json()

    def buyer(self, uid=1, kind='annual', **kw):
        self.client.cookies.clear(); self.user(uid); self.billing(); return self.pay(kind, **kw)

    # ---- price ladder and GST
    def test_ladder_rises_after_every_three_paid_purchases(self):
        prices = []
        for uid in range(1, 8):
            o, _ = self.buyer(uid)
            prices.append(o['breakdown']['taxable_paise'])
        self.assertEqual(prices, [4999900] * 3 + [5499900] * 3 + [5999900])
        self.assertEqual(o['breakdown']['gst_paise'], 1079982)
        p = self.client.get('/api/broker/price').json()
        self.assertEqual((p['price_paise'], p['sold_at_price'], p['left_at_price'], p['next_price_paise']), (5999900, 1, 2, 6499900))

    def test_gst_is_added_on_top(self):
        self.user(); self.billing()
        o = self.client.post('/api/broker/pay/order', json={'kind': 'annual'}).json()
        self.assertEqual((o['amount'], o['breakdown']['gst_paise']), (5899882, 899982))
        c = self.client.post('/api/broker/pay/order', json={'kind': 'credit', 'credit_paise': 1000000})
        self.assertEqual(c.status_code, 200, c.text)
        self.assertEqual(c.json()['amount'], 1180000)
        self.assertEqual(self.client.post('/api/broker/pay/order', json={'kind': 'credit', 'credit_paise': 400000}).status_code, 400)

    def test_checkout_sends_no_phone_number_to_razorpay(self):
        # Owner, 13 Dec 2026: the broker's phone number is not prefilled in Razorpay (fixture user 1: 9800000001).
        self.user(); self.billing()
        r = self.client.post('/api/broker/pay/order', json={'kind': 'credit', 'credit_paise': 500000})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()['prefill'], {'email': 'acc@example.invalid', 'name': 'Acme Realty'})
        self.assertNotIn('9800000001', r.text)
        self.assertNotIn('9800000001', json.dumps(Provider.orders))

    def test_live_hold_counts_and_reorder_keeps_one_slot(self):
        for uid in (1, 2):
            self.client.cookies.clear(); self.user(uid); self.billing()
            self.client.post('/api/broker/pay/order', json={'kind': 'annual'})
        self.client.post('/api/broker/pay/order', json={'kind': 'annual'})   # user 2 again: replaces the hold
        p = self.client.get('/api/broker/price').json()
        self.assertEqual(p['left_at_price'], 1)

    def test_internal_buyer_does_not_move_ladder(self):
        with patch.object(api.broker, 'internal', lambda c, uid: True):
            self.buyer(1)
        self.assertEqual(self.client.get('/api/broker/price').json()['left_at_price'], 3)

    def test_renewal_keeps_first_price_and_extends_year(self):
        self.buyer(1)
        for uid in (2, 3, 4): self.buyer(uid)
        self.client.cookies.clear(); self.user(1)
        o, v = self.pay('annual')
        self.assertEqual(o['breakdown']['taxable_paise'], 4999900)
        periods = self.sql('SELECT starts_at,ends_at FROM broker_periods p JOIN broker_accounts a ON a.id=p.account_id WHERE a.user_id=1 ORDER BY starts_at')
        self.assertEqual(len(periods), 2); self.assertEqual(periods[1]['starts_at'], periods[0]['ends_at'])

    def test_invoice_tax_split_and_numbers(self):
        self.buyer(1)                                   # Karnataka: IGST
        self.client.cookies.clear(); self.user(2); self.billing(state='01'); self.pay()   # Jammu and Kashmir: CGST + SGST
        inv = [json.loads(r['data']) for r in self.sql('SELECT data FROM broker_invoices ORDER BY seq')]
        self.assertEqual([i['number'][-4:] for i in inv], ['0001', '0002'])
        self.assertEqual((inv[0]['igst_paise'], inv[0]['cgst_paise']), (899982, 0))
        self.assertEqual(inv[1]['cgst_paise'] + inv[1]['sgst_paise'], 899982); self.assertEqual(inv[1]['igst_paise'], 0)
        page = self.client.get('/api/broker/invoice/' + inv[1]['number'].replace('/', '_'))
        self.assertEqual(page.status_code, 200); self.assertIn('01AANCP6432F1ZM', page.text)
        self.client.cookies.clear(); self.user(1)
        self.assertEqual(self.client.get('/api/broker/invoice/' + inv[1]['number'].replace('/', '_')).status_code, 404)

    def test_pay_first_then_invoice_details(self):
        """Owner, 1 Dec 2026: payment comes first; the tax invoice waits for the details, then uses them."""
        self.user()
        o, v = self.pay()                                  # no billing details at all
        self.assertEqual(v['account']['plan'], 'annual')
        self.assertTrue(v['account']['invoice_waiting']); self.assertFalse(v['account']['details'])
        self.assertEqual(self.sql('SELECT COUNT(*) n FROM broker_invoices')[0]['n'], 0)
        self.billing(state='01')                           # Jammu and Kashmir, the seller's state: CGST + SGST
        inv = [json.loads(r['data']) for r in self.sql('SELECT data FROM broker_invoices')]
        self.assertEqual(len(inv), 1)
        self.assertEqual(inv[0]['buyer']['name'], 'Acme Realty'); self.assertEqual(inv[0]['total_paise'], o['amount'])
        self.assertTrue(inv[0]['cgst_paise'] and inv[0]['sgst_paise'] and not inv[0]['igst_paise'])
        self.assertFalse(self.client.get('/api/broker/me').json()['account']['invoice_waiting'])
        self.billing(state='29')                           # a later change does not issue a second invoice
        self.assertEqual(self.sql('SELECT COUNT(*) n FROM broker_invoices')[0]['n'], 1)

    def test_waiting_invoice_issued_after_seven_days(self):
        self.user(); self.pay(kind='credit', credit_paise=500000)
        self.assertEqual(api.broker.issue_overdue(), 0)    # too early
        self.assertEqual(api.broker.issue_overdue(now=int(time.time()) + 8 * 86400), 1)
        d = json.loads(self.sql('SELECT data FROM broker_invoices')[0]['data'])
        self.assertEqual(d['buyer']['name'], 'Customer'); self.assertTrue(d['igst_paise'] == 0 and d['cgst_paise'])   # supplier's state
        self.assertEqual(api.broker.issue_overdue(now=int(time.time()) + 9 * 86400), 0)

    def test_gstin_check(self):
        self.assertTrue(bp.gstin_ok('01AANCP6432F1ZM'))
        self.assertFalse(bp.gstin_ok('01AANCP6432F1ZX'))
        self.user()
        r = self.client.post('/api/broker/billing', json={'company': 'X Co', 'gstin': '01AANCP6432F1ZM', 'billing_state': '29', 'invoice_email': 'a@b.co'})
        self.assertEqual(r.status_code, 400)

    # ---- leads
    def test_lead_counts_once_and_units_by_phone(self):
        self.buyer()
        a = self.client.post('/api/broker/open', json={'place_id': 'p1'}).json()
        self.assertEqual(a['units'], 2); self.assertEqual(a['lead']['contacts']['phones'], ['9876543210'])
        self.assertEqual(a['lead']['post_url'], 'https://example.invalid/post/p1')
        again = self.client.post('/api/broker/open', json={'place_id': 'p1'}).json()
        self.assertEqual((again['units'], again['new']), (0, False))
        b = self.client.post('/api/broker/open', json={'place_id': 'p2'}).json()
        self.assertEqual(b['units'], 1)
        self.assertEqual(b['account']['units_left'], 497); self.assertEqual(b['account']['leads_left'], 248.5)
        self.assertEqual(self.client.post('/api/broker/open', json={'place_id': 'p4'}).status_code, 409)

    def test_units_then_credit_then_402(self):
        self.buyer()
        self.sql('UPDATE broker_periods SET units_used=499')
        r = self.client.post('/api/broker/open', json={'place_id': 'p1'})   # needs 2 units, 1 left, no credit
        self.assertEqual(r.status_code, 402); self.assertEqual(r.json()['need'], 'leads')
        self.pay('credit', credit_paise=500000)
        r = self.client.post('/api/broker/open', json={'place_id': 'p1'}).json()
        self.assertEqual((r['paise'], r['account']['credit_paise']), (20000, 480000))
        r = self.client.post('/api/broker/open', json={'place_id': 'p2'}).json()   # 1 unit left covers a no-phone lead
        self.assertEqual((r['units'], r['paise']), (1, 0))

    def test_parallel_opens_charge_once(self):
        self.buyer(kind='credit', credit_paise=500000)
        def go(_): return self.client.post('/api/broker/open', json={'place_id': 'p3'}).status_code
        with concurrent.futures.ThreadPoolExecutor(8) as ex: codes = list(ex.map(go, range(8)))
        self.assertEqual(set(codes), {200})
        self.assertEqual(self.sql('SELECT COUNT(*) n, SUM(paise) s FROM broker_leads')[0], {'n': 1, 's': 20000})
        self.assertEqual(self.sql('SELECT paise_left FROM broker_credits')[0]['paise_left'], 480000)

    def test_oldest_credit_first_and_expired_credit_unused(self):
        self.buyer(kind='credit', credit_paise=500000)
        self.pay('credit', credit_paise=500000)
        ids = [r['id'] for r in self.sql('SELECT id FROM broker_credits ORDER BY id')]
        self.sql('UPDATE broker_credits SET expires_at=? WHERE id=?', (int(time.time()) + 100, ids[1]))   # second expires first
        self.client.post('/api/broker/open', json={'place_id': 'p1'})
        left = {r['id']: r['paise_left'] for r in self.sql('SELECT id,paise_left FROM broker_credits')}
        self.assertEqual(left[ids[1]], 480000)
        self.sql('UPDATE broker_credits SET expires_at=1')
        self.assertEqual(self.client.post('/api/broker/open', json={'place_id': 'p3'}).status_code, 402)

    # ---- export
    def test_export_preview_matches_charge_and_file(self):
        self.buyer()
        self.client.post('/api/broker/open', json={'place_id': 'p1'})
        body = {'filters': {'area': ['HSR Layout'], 'status': 'all'}, 'contacts': True}
        pv = self.client.post('/api/broker/export/preview', json=body).json()
        self.assertEqual((pv['rows'], pv['new_leads'], pv['with_phone'], pv['without_phone'], pv['units']), (5, 3, 1, 2, 4))
        r = self.client.post('/api/broker/export', json={**body, 'confirm': True})
        self.assertEqual(r.status_code, 200, r.text)
        z = zipfile.ZipFile(io.BytesIO(r.content)); sheet = z.read('xl/worksheets/sheet1.xml').decode()
        self.assertIn('9876543210', sheet); self.assertIn('Licensed to Acme Realty', sheet)
        self.assertEqual(self.sql('SELECT SUM(units) u FROM broker_leads')[0]['u'], 6)
        self.assertEqual(self.sql("SELECT new_leads FROM broker_exports")[0]['new_leads'], 3)

    def test_public_only_export_spends_nothing(self):
        self.buyer()
        r = self.client.post('/api/broker/export', json={'filters': {}, 'contacts': False, 'confirm': True})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.sql('SELECT COUNT(*) n FROM broker_leads')[0]['n'], 0)

    # ---- searches, list, keys, API v1
    def test_places_filters_and_opened_flag(self):
        self.buyer()
        self.client.post('/api/broker/open', json={'place_id': 'p5'})
        r = self.client.get('/api/broker/places?area=Whitefield').json()
        self.assertEqual([p['place_id'] for p in r['places']], ['p5']); self.assertTrue(r['places'][0]['opened'])
        r = self.client.get('/api/broker/places?has_phone=0').json()
        self.assertEqual(sorted(p['place_id'] for p in r['places']), ['p2', 'p6'])
        self.assertEqual(self.client.get('/api/broker/places?reposted=1').json()['total'], 1)
        self.assertNotIn('contacts', json.dumps(r))

    def test_places_need_login_not_plan(self):
        """Owner, 1 Dec 2026: any logged-in broker browses and filters; contacts, export and search emails need a plan."""
        self.assertEqual(self.client.get('/api/broker/places').status_code, 401)
        self.user()
        r = self.client.get('/api/broker/places?area=Whitefield')
        self.assertEqual(r.status_code, 200, r.text); self.assertEqual([p['place_id'] for p in r.json()['places']], ['p5'])
        self.assertEqual(self.client.post('/api/broker/searches', json={'name': 'W', 'filters': {'area': ['Whitefield']}}).status_code, 200)
        self.assertEqual(self.client.post('/api/broker/open', json={'place_id': 'p1'}).status_code, 402)
        self.assertEqual(self.client.get('/api/broker/lead/p1').status_code in (402, 404), True)
        self.assertEqual(self.client.post('/api/broker/export/preview', json={'contacts': False}).status_code, 402)
        self.assertEqual(api.broker.digest(send=lambda *a: True), 0)   # no plan, no 9 AM email

    def test_my_leads_and_payment_history(self):
        """Owner, 1 Dec 2026: the account shows its payments, and the contacts it opened stay listed."""
        self.buyer()
        self.client.post('/api/broker/open', json={'place_id': 'p1'})
        self.client.post('/api/broker/open', json={'place_id': 'p2'})
        r = self.client.get('/api/broker/leads').json()
        self.assertEqual((r['total'], r['next_cursor']), (2, None))
        self.assertEqual({x['place_id'] for x in r['leads']}, {'p1', 'p2'})
        self.assertTrue(all(x['opened'] and 'contacts' in x for x in r['leads']))
        me = self.client.get('/api/broker/me').json()
        self.assertEqual(me['leads_opened'], 2)
        self.assertEqual([(p['kind'], p['total_paise']) for p in me['payments']], [('annual', 4999900 + 899982)])
        self.assertTrue(me['payments'][0]['invoice'] and me['payments'][0]['invoice_url'].startswith('/api/broker/invoice/'))
        other = TestClient(api.app, base_url='https://testserver'); self.user(2, other)
        self.assertEqual(other.get('/api/broker/leads').json()['total'], 0)   # never another account's leads
        self.assertEqual(TestClient(api.app, base_url='https://testserver').get('/api/broker/leads').status_code, 401)

    def test_api_key_unlock_and_revoke(self):
        self.buyer(kind='credit', credit_paise=500000)
        k = self.client.post('/api/broker/keys').json()
        h = {'Authorization': 'Bearer ' + k['key']}
        anon = TestClient(api.app, base_url='https://testserver')
        self.assertEqual(anon.get('/api/v1/places', headers=h).json()['total'], 5)
        u = anon.post('/api/v1/places/p2/unlock', headers=h).json()
        self.assertEqual((u['charged_paise'], u['lead']['text']), (10000, 'Full post p2'))
        self.assertEqual(anon.post('/api/v1/places/p2/unlock', headers=h).json()['charged_paise'], 0)
        many = anon.post('/api/v1/unlock', headers=h, json={'place_ids': ['p1', 'p4', 'zz'], 'max_spend': 50000}).json()
        self.assertEqual([x.get('error') for x in many['results']], [None, 'closed', 'not_found'])
        self.assertEqual(anon.get('/api/v1/account', headers=h).json()['account']['credit_paise'], 470000)
        self.client.delete(f"/api/broker/keys/{k['id']}")
        self.assertEqual(anon.get('/api/v1/places', headers=h).status_code, 401)
        self.assertIn(('broker_api_call', 1), [(n, None if a is None else 1) for n, a in self.events] or [])

    def test_saved_search_and_daily_email(self):
        self.buyer()
        self.client.post('/api/broker/searches', json={'name': 'HSR flats', 'filters': {'area': ['HSR Layout']}, 'email_daily': True})
        sent = []
        now = int(time.mktime(time.strptime('2026-12-01 09:00', '%Y-%m-%d %H:%M')))
        with closing(api.db()) as c:   # the plan was paid "now" (real time); let it cover the fixed digest time
            c.execute('UPDATE broker_periods SET starts_at=?, ends_at=?', (now - 86400, now + 365 * 86400)); c.commit()
        n = api.broker.digest(now=now, send=lambda to, s, h, t: sent.append((to, s, t)) or True)
        self.assertEqual(n, 1); self.assertIn('4 new places', sent[0][1]); self.assertNotIn('9876543210', sent[0][2])
        self.assertEqual(api.broker.digest(now=now, send=lambda *a: sent.append(a) or True), 0)   # nothing new: no second mail

    def test_broker_orders_stay_out_of_tenant_flows(self):
        self.buyer()
        self.assertEqual(self.client.get('/api/orders').json()['orders'], [])
        self.assertNotIn('capi', [n for n, _ in self.events])
        self.assertIn('broker_paid', [n for n, _ in self.events])

    def test_webhook_completes_broker_order(self):
        self.user(); self.billing()
        o = self.client.post('/api/broker/pay/order', json={'kind': 'credit', 'credit_paise': 500000}).json()
        ev = json.dumps({'event': 'payment.captured', 'payload': {'payment': {'entity': {'id': 'pay_w', 'order_id': o['order_id'], 'amount': o['amount'], 'currency': 'INR', 'status': 'captured'}}}}).encode()
        sig = hmac.new(b'fixture', ev, 'sha256').hexdigest()
        self.assertEqual(self.client.post('/api/pay/webhook', content=ev, headers={'x-razorpay-signature': sig}).status_code, 200)
        self.assertEqual(self.sql('SELECT paise_left FROM broker_credits')[0]['paise_left'], 500000)

    def test_no_source_named_in_broker_text(self):
        text = Path(bp.__file__).read_text().lower()
        self.assertNotIn('facebook', text)

    # ---- tenant 25-place limit (owner, 1 Dec 2026)
    def tenant_pass(self, uid=9, limit=25):
        self.client.cookies.clear(); self.user(uid)
        self.sql('INSERT INTO entitlements(user_id,kind,city,expires_at,order_id,place_limit) VALUES(?,?,?,?,?,?)',
                 (uid, 'all', 'Bangalore', int(time.time()) + 86400, f'pass-{uid}', limit))

    def phone_lids(self, phone=True):
        locked = json.loads((root / 'data' / 'locked.json').read_text())
        return [k for k, v in locked.items() if any((p or {}).get('phone') for p in v.get('people') or []) == phone]

    def test_tenant_pass_stops_after_limit_and_reopen_is_free(self):
        lids = self.phone_lids()
        self.tenant_pass(limit=3)
        for lid in lids[:3]: self.assertEqual(self.client.get(f'/api/listing/{lid}').status_code, 200)
        r = self.client.get(f'/api/listing/{lids[3]}')
        self.assertEqual((r.status_code, r.json()['need']), (402, 'limit'))
        self.assertEqual(self.client.get(f'/api/listing/{lids[0]}').status_code, 200)

    def test_message_only_place_does_not_use_a_pass_place(self):
        # owner, 8 Dec 2026: opening a message-only place does not use one of the 25 places
        phone, message = self.phone_lids(), self.phone_lids(False)
        self.tenant_pass(limit=1)
        for lid in message: self.assertEqual(self.client.get(f'/api/listing/{lid}').status_code, 200)
        self.assertEqual(self.client.get(f'/api/listing/{phone[0]}').status_code, 200)
        r = self.client.get(f'/api/listing/{phone[1]}')
        self.assertEqual((r.status_code, r.json()['need'], r.json()['phone']), (402, 'limit', True))
        self.assertEqual(self.sql('SELECT COUNT(*) n FROM pass_opens')[0]['n'], 1)

    def test_full_pass_can_buy_a_new_pass_or_single(self):
        lids = self.phone_lids()
        self.tenant_pass(limit=2)
        q = self.client.get(f'/api/offers?listing_id={lids[0]}').json()['quotes']
        self.assertNotIn('month', q)                       # room left: no second pass offered
        for lid in lids[:2]: self.client.get(f'/api/listing/{lid}')
        q = self.client.get(f'/api/offers?listing_id={lids[2]}').json()['quotes']
        self.assertTrue({'month', 'one'} <= set(q), q)
        q = self.client.get(f'/api/offers?listing_id={lids[0]}').json()['quotes']
        self.assertNotIn('one', q)                         # already opened with the pass: no Single for it

    def test_older_pass_has_no_limit(self):
        lids = list(json.loads((root / 'data' / 'locked.json').read_text()))
        self.tenant_pass(limit=None)
        for lid in lids: self.assertEqual(self.client.get(f'/api/listing/{lid}').status_code, 200)

    def test_new_tenant_pass_gets_25(self):
        self.user(9)
        with closing(api.db()) as c: api.grant(c, 9, 'month', None, 'order-pass'); c.commit()
        self.assertEqual(self.sql("SELECT place_limit FROM entitlements WHERE order_id='order-pass'")[0]['place_limit'], 25)


if __name__ == '__main__':
    unittest.main()

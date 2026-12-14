"""Customer-side broker payment tests with issued-link fixtures and a fake payment provider."""
import hashlib, hmac, io, json, re, time, unittest, zipfile
from contextlib import closing
from unittest.mock import patch

from fastapi.testclient import TestClient

import test_broker_plan as fixture
api = fixture.api
import broker_offers as bo


class Pay:
    """Fake Razorpay for the links: orders get ids; a payment pay_X belongs to order_X and is captured unless told."""
    orders, payments, n = {}, {}, 0
    def __init__(self, **kw): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): pass
    async def post(self, url, **kw):
        if url.endswith('/orders'):
            Pay.n += 1
            oid = f'order_link{Pay.n}'
            Pay.orders[oid] = kw['json']['amount']
            return Answer({'id': oid, 'amount': kw['json']['amount'], 'currency': 'INR'})
        if url.endswith('/capture'):
            pid = url.split('/')[-2]
            return Answer(dict(Pay.payment(pid), status='captured'))
        return Answer({})
    async def get(self, url, **kw):
        if '/orders/' in url:
            oid = url.split('/')[-2]
            return Answer({'items': [Pay.payment(p) for p, o in Pay.payments.items() if o == oid]})
        return Answer(Pay.payment(url.rsplit('/', 1)[1]))
    @staticmethod
    def payment(pid, **kw):
        oid = pid.replace('pay_', 'order_')
        return {'id': pid, 'order_id': oid, 'amount': Pay.orders.get(oid), 'currency': 'INR', 'status': 'captured', **kw}


class Answer:
    status_code = 200
    is_success = True
    def __init__(self, data): self.data = data
    def json(self): return self.data
    def raise_for_status(self): pass


class OfferTests(unittest.TestCase):
    setUp_broker = fixture.BrokerTests.setUp
    user = fixture.BrokerTests.user
    sql = fixture.BrokerTests.sql
    billing = fixture.BrokerTests.billing
    pay = fixture.BrokerTests.pay
    buyer = fixture.BrokerTests.buyer


    def setUp(self):
        self.setUp_broker()
        self.ops = []
        patcher = patch.object(api.broker, '_send_bg', self.ops.extend)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.object(bo.httpx, 'AsyncClient', Pay)
        patcher.start()
        self.addCleanup(patcher.stop)
        Pay.orders, Pay.payments, Pay.n = {}, {}, 0
        api.ENV['RAZORPAY_KEY_SECRET'] = 'fixture'

    def offer(self, oid='a' * 32, credits=100, amount=1500000, *, account_id=None,
              name=None, phone=None, email=None, group_id=None, part=None):
        now = int(time.time())
        tax = bo.gst(amount)
        self.sql('INSERT INTO broker_offers (id,account_id,name,phone,email,credits,taxable_paise,gst_paise,amount,'
                 'created_at,expires_at,group_id,part,parts) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                 (oid, account_id, name, '91' + phone if phone else None, email.lower() if email else None,
                  credits, amount, tax, amount + tax, now, now + 86400, group_id, part, 2 if part else None))
        row = api.broker_links.get(oid)
        return dict(row, url=api.broker_links.url(oid), price_paise=bo.per_credit(row),
                    credit_paise=credits * bo.CREDIT_PAISE)

    def split_fixture(self, phone, account_id=None):
        group = 'a' * 32
        return [self.offer(oid, 3500, 40000000, phone=phone, account_id=account_id, group_id=group, part=part)
                for part, oid in enumerate((group, 'b' * 32), 1)]

    def withdraw_fixture(self, oid):
        self.sql('UPDATE broker_offers SET cancelled_at=? WHERE id=?', (int(time.time()), oid))

    def path(self, offer):
        return offer['url'].removeprefix(api.SITE)

    def guest(self):
        return TestClient(api.app, base_url='https://testserver')

    def checkout(self, offer, client=None, captured=True):
        """Start Razorpay on the page and confirm the payment as the page script does."""
        c = client or self.guest()
        start = c.post(self.path(offer) + 'start', headers={'Origin': api.SITE})
        self.assertEqual(start.status_code, 200, start.text)
        order = start.json()
        self.assertEqual(order['status'], 'open')
        pid = order['order_id'].replace('order_', 'pay_')
        Pay.payments[pid] = order['order_id']
        if not captured: return order, pid
        sig = hmac.new(b'fixture', f"{order['order_id']}|{pid}".encode(), hashlib.sha256).hexdigest()
        v = c.post(self.path(offer) + 'verify', headers={'Origin': api.SITE},
                   json={'razorpay_order_id': order['order_id'], 'razorpay_payment_id': pid, 'razorpay_signature': sig})
        self.assertEqual(v.status_code, 200, v.text)
        return order, v.json()['status']

    def account(self, uid=1):
        return self.sql('SELECT id FROM broker_accounts WHERE user_id=?', (uid,))[0]['id']

    def credit(self, aid):
        return sum(r['paise_left'] for r in self.sql('SELECT paise_left FROM broker_credits WHERE account_id=?', (aid,)))


    def test_each_part_is_paid_on_its_own_and_every_page_shows_all_parts(self):
        self.buyer(kind='credit', credit_paise=500000)
        aid = self.account()
        before = self.credit(aid)
        one, two = self.split_fixture('9800000001', aid)
        page = self.guest().get(self.path(one)).text
        for words in ('3,500 lead credits', 'For Acme Realty · Part 1 of 2', 'Your payment of ₹9,44,000 is in 2 links',
                      'at most ₹5,00,000', 'Part 1 of 2: 3,500 credits, ₹4,72,000 with GST · this page',
                      f'<a href="{self.path(two)}">open part 2</a>', 'Pay ₹4,72,000', '₹114.29'):
            self.assertIn(words, page)
        order, state = self.checkout(one)
        self.assertEqual(state, 'paid')
        self.assertEqual(self.credit(aid), before + 3500 * 20000)
        self.assertEqual([bo.Offers.status(api.broker_links.get(p['id'])) for p in (one, two)].count('open'), 1)
        page = self.guest().get(self.path(one)).text
        self.assertIn('3,500 lead credits were added', page)
        self.assertIn('this page, paid', page)
        self.assertIn(f'<a href="{self.path(two)}">open part 2</a>', page)   # the broker goes on to part 2
        self.assertIn('Part 1 of 2: 3,500 credits, ₹4,72,000 with GST · paid', self.guest().get(self.path(two)).text)
        self.checkout(two)
        self.assertEqual(self.credit(aid), before + 7000 * 20000)
        rows = self.sql("SELECT taxable_paise, gst_paise, amount, credits FROM broker_orders WHERE credits IS NOT NULL")
        self.assertEqual(rows, [{'taxable_paise': 40000000, 'gst_paise': 7200000, 'amount': 47200000, 'credits': 3500}] * 2)
        self.assertEqual(len(self.sql('SELECT i.* FROM broker_invoices i JOIN broker_orders o ON o.order_id=i.order_id WHERE o.credits IS NOT NULL')), 2)
        self.assertNotIn('open part', self.guest().get(self.path(two)).text)

    def test_every_paid_part_for_a_new_contact_is_added_at_the_login(self):
        one, two = self.split_fixture('9800000007')
        self.checkout(one); self.checkout(two)
        self.assertEqual(self.sql('SELECT * FROM broker_orders'), [])
        self.assertIn('part 1 of 2', self.ops[0][1])
        me = self.guest(); self.user(7, me)
        self.assertEqual(me.get('/api/broker/me').json()['account']['credit_paise'], 7000 * 20000)
        self.assertEqual([(p['part'], bo.Offers.status(api.broker_links.get(p['id']))) for p in (one, two)], [(1, 'added'), (2, 'added')])

    def test_an_older_link_above_the_limit_says_so_and_does_not_ask_razorpay(self):
        o = self.offer(credits=3500, amount=40000000, phone='9876543210')
        self.sql('UPDATE broker_offers SET credits=7000,taxable_paise=80000000,gst_paise=14400000,amount=94400000,'
                 'creating_at=? WHERE id=?', (int(time.time()), o['id']))   # made before the check, with a lease left
        page = self.guest().get(self.path(o)).text
        self.assertIn('above the limit for one Razorpay payment (₹5,00,000 with GST)', page)
        self.assertNotIn('id="pay"', page)
        r = self.guest().post(self.path(o) + 'start', headers={'Origin': api.SITE})
        self.assertEqual(r.status_code, 409)
        self.assertIn('new payment links for smaller parts', r.json()['detail'])
        self.assertEqual(Pay.n, 0)

    def test_a_razorpay_refusal_frees_the_link_and_says_why(self):
        o = self.offer(phone='9876543210')
        class Refuse(Pay):
            answer = (400, '{"error":{"code":"BAD_REQUEST_ERROR","description":"Amount exceeds maximum amount allowed."}}')
            async def post(self, url, **kw):
                Pay.n += 1
                return bo.httpx.Response(Refuse.answer[0], text=Refuse.answer[1], request=bo.httpx.Request('POST', url))
        c = self.guest()
        with patch.object(bo.httpx, 'AsyncClient', Refuse):
            r = c.post(self.path(o) + 'start', headers={'Origin': api.SITE})
            self.assertEqual(r.status_code, 409)
            self.assertIn('above the limit for one Razorpay payment', r.json()['detail'])
            Refuse.answer = (500, '{}')
            r = c.post(self.path(o) + 'start', headers={'Origin': api.SITE})   # at once: Razorpay is asked again
            self.assertEqual(r.status_code, 502)
            self.assertIn('Razorpay could not open', r.json()['detail'])
        self.assertEqual(Pay.n, 2)
        self.assertIsNone(self.sql('SELECT creating_at FROM broker_offers WHERE id=?', (o['id'],))[0]['creating_at'])
        self.checkout(o, c, captured=False)   # Razorpay works again: the link opens at once


    def test_page_shows_credits_price_per_credit_gst_and_total_without_tracking(self):
        o = self.offer(phone='9876543210', name='Ravi')
        r = self.guest().get(self.path(o))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers['x-robots-tag'], 'noindex, nofollow')
        self.assertEqual(r.headers['referrer-policy'], 'no-referrer')
        page = r.text
        for words in ('100 lead credits', 'For Ravi', '₹150', 'Standard price ₹200', '₹15,000', 'GST 18%', '₹2,700',
                      '₹17,700', 'Pay ₹17,700', 'in Excel downloads and through the API', 'half a credit',
                      '₹20,000 of credit', '+91 98•••••210'):
            self.assertIn(words, page)
        self.assertNotIn('9876543210', page)
        self.assertNotIn('facebook', page.lower())
        self.assertEqual(re.findall(r'<script[^>]*src="([^"]+)"', page), ['/pay/lead-checkout.js'])   # no analytics
        self.assertEqual(self.guest().get(self.path(o)[:-2] + 'x/').status_code, 404)   # a changed token
        self.assertNotIn('Standard price', self.guest().get(self.path(self.offer('e' * 32, amount=2000000, phone='9876543210'))).text)

    def test_cost_per_credit_is_the_amount_divided_by_the_credits(self):
        o = self.offer(credits=75, amount=1000000, phone='9876543210')
        self.assertEqual((o['taxable_paise'], o['gst_paise'], o['amount'], o['price_paise'], o['credit_paise']),
                         (1000000, 180000, 1180000, 13333, 1500000))
        page = self.guest().get(self.path(o)).text
        for words in ('75 lead credits', 'Cost per credit', '₹133.33', '₹10,000', '₹1,800', 'Pay ₹11,800', '₹15,000 of credit'):
            self.assertIn(words, page)
        order, state = self.checkout(o)
        self.assertEqual((order['amount'], state), (1180000, 'paid'))
        self.assertEqual(self.offer('b' * 32, credits=3, amount=100000, phone='9876543210')['price_paise'], 33333)   # ₹333.33

    def test_start_needs_the_original_page(self):
        o = self.offer(phone='9876543210')
        self.assertEqual(self.guest().post(self.path(o) + 'start').status_code, 403)
        self.assertEqual(self.guest().post(self.path(o) + 'start', headers={'Origin': 'https://evil.invalid'}).status_code, 403)

    def test_a_link_for_a_broker_account_adds_its_credits_at_payment(self):
        self.buyer(kind='credit', credit_paise=500000)   # an account with ₹5,000 of credit and invoice details
        aid = self.account()
        before = self.credit(aid)
        o = self.offer(account_id=aid, credits=100, amount=1500000, phone='9800000001')
        order, state = self.checkout(o)
        self.assertEqual((order['amount'], order['label']), (1770000, '100 lead credits'))
        self.assertEqual(state, 'paid')
        self.assertEqual(self.credit(aid), before + 100 * 20000)   # 100 credits at ₹200 each
        row = self.sql('SELECT * FROM broker_orders WHERE order_id=?', (order['order_id'],))[0]
        self.assertEqual((row['kind'], row['status'], row['taxable_paise'], row['gst_paise'], row['amount'], row['credits'],
                          row['credit_paise'], row['account_id']), ('credit', 'paid', 1500000, 270000, 1770000, 100, 2000000, aid))
        inv = json.loads(self.sql('SELECT data FROM broker_invoices WHERE order_id=?', (order['order_id'],))[0]['data'])
        self.assertEqual((inv['taxable_paise'], inv['total_paise']), (1500000, 1770000))
        self.assertIn('100 credits for ₹15,000', inv['item'])
        topup = [e for n, e in self.events if n == 'broker_credit_topup' and e.get('via') == 'payment_link']
        self.assertEqual([(e['credits'], e['value'], e['total']) for e in topup], [(100, 15000.0, 17700.0)])
        offer = api.broker_links.get(o['id'])
        self.assertEqual((bo.Offers.status(offer), offer['added_account_id']), ('added', aid))
        page = self.guest().get(self.path(o)).text
        self.assertIn('100 lead credits were added to the account of Acme Realty', page)
        # the same confirmation, a webhook and a status check never add the credits twice
        self.checkout_again(o, order)
        self.assertEqual(self.credit(aid), before + 100 * 20000)

    def checkout_again(self, o, order):
        pid = order['order_id'].replace('order_', 'pay_')
        sig = hmac.new(b'fixture', f"{order['order_id']}|{pid}".encode(), hashlib.sha256).hexdigest()
        self.assertEqual(self.guest().post(self.path(o) + 'verify', headers={'Origin': api.SITE}, json={
            'razorpay_order_id': order['order_id'], 'razorpay_payment_id': pid, 'razorpay_signature': sig}).json(), {'status': 'paid'})
        self.webhook(Pay.payment(pid))
        self.assertEqual(self.guest().post(self.path(o) + 'status', headers={'Origin': api.SITE}).json(), {'status': 'paid'})

    def webhook(self, payment):
        ev = json.dumps({'event': 'payment.captured', 'payload': {'payment': {'entity': payment}}}).encode()
        sig = hmac.new(b'fixture', ev, hashlib.sha256).hexdigest()
        self.assertEqual(self.client.post('/api/pay/webhook', content=ev, headers={'x-razorpay-signature': sig}).status_code, 200)

    def test_credits_for_a_new_contact_wait_for_the_login_with_that_phone(self):
        o = self.offer(phone='9800000007', credits=10, amount=180000)
        order, state = self.checkout(o)
        self.assertEqual(state, 'paid')
        self.assertEqual(self.sql('SELECT * FROM broker_orders'), [])   # no account yet: the money waits on the link
        self.assertEqual(len(self.ops), 1)
        self.assertIn('No account has this contact yet', self.ops[0][2])
        page = self.guest().get(self.path(o)).text
        self.assertIn('Log in to your broker dashboard with +91 98•••••007 to get your 10 lead credits', page)
        r = self.guest().get(self.path(o) + 'sign-in', follow_redirects=False)
        self.assertEqual((r.status_code, r.headers['location']), (303, '/login/?next=%2Fbrokers%2Fapp%2F'))
        # someone else logs in: nothing moves, and the page says to switch
        other = self.guest(); self.user(3, other)
        self.assertEqual(other.get('/api/broker/me').status_code, 200)
        self.assertEqual(self.sql('SELECT * FROM broker_orders'), [])
        self.assertIn('You are logged in with another account', other.get(self.path(o)).text)
        # the user with that verified phone opens the broker dashboard: the credits are there
        me = self.guest(); self.user(7, me)
        a = me.get('/api/broker/me').json()['account']
        self.assertEqual(a['credit_paise'], 10 * 20000)
        aid = self.account(7)
        self.assertEqual(self.sql('SELECT added_account_id FROM broker_offers')[0]['added_account_id'], aid)
        self.assertEqual(me.get('/api/broker/me').json()['account']['credit_paise'], 10 * 20000)   # once
        self.assertEqual(self.sql("SELECT reason, delta_paise FROM broker_ledger WHERE account_id=?", (aid,)),
                         [{'reason': 'topup', 'delta_paise': 200000}])
        # no details yet: the invoice waits for them, as for any top-up
        self.assertEqual(self.sql('SELECT * FROM broker_invoices'), [])
        self.assertTrue(me.get('/api/broker/me').json()['account']['invoice_waiting'])
        # the credits work for the dashboard, the Excel export and the API: 1 place with a phone = 1 credit
        lead, new, s = api.broker.open_place(7, 'p1', 'test')
        self.assertEqual((new, s['credit_paise']), (True, 9 * 20000))
        lead, new, s = api.broker.open_place(7, 'p2', 'test')   # no phone: half a credit
        self.assertEqual(s['credit_paise'], 8 * 20000 + 10000)

    def test_credits_go_at_once_to_a_user_who_has_that_google_email(self):
        self.user(5)   # fixture: u5@example.invalid, Google verified
        o = self.offer(email='U5@example.invalid', credits=3, amount=60000)
        self.checkout(o)
        aid = self.account(5)
        self.assertEqual(self.credit(aid), 3 * 20000)
        self.assertEqual(self.ops[0][1][:12], 'Broker sale:')   # the normal sale mail, not "waiting"

    def test_the_webhook_alone_pays_the_link(self):
        o = self.offer(phone='9800000001', credits=5, amount=50000)
        order, pid = self.checkout(o, captured=False)
        self.user(1)
        self.webhook(Pay.payment(pid, amount=order['amount'] - 1))   # a wrong amount is ignored
        self.assertIsNone(self.sql('SELECT paid_at FROM broker_offers')[0]['paid_at'])
        self.webhook(Pay.payment(pid))
        self.webhook(Pay.payment(pid))
        self.assertEqual(self.credit(self.account(1)), 5 * 20000)
        self.assertEqual(len(self.sql('SELECT * FROM broker_credits')), 1)


    def test_withdrawn_and_expired_links_cannot_be_paid(self):
        o = self.offer(phone='9876543210')
        self.withdraw_fixture(o['id'])
        r = self.guest().get(self.path(o))
        self.assertEqual(r.status_code, 410)
        self.assertIn('withdrawn', r.text)
        self.assertEqual(self.guest().post(self.path(o) + 'start', headers={'Origin': api.SITE}).json(), {'status': 'expired'})
        self.assertEqual(Pay.n, 0)
        old = self.offer('f' * 32, phone='9876543210')
        with closing(api.db()) as c:
            c.execute('UPDATE broker_offers SET expires_at=? WHERE id=?', (int(time.time()) - 1, old['id'])); c.commit()
        self.assertEqual(self.guest().get(self.path(old)).status_code, 410)
        self.assertEqual(self.guest().post(self.path(old) + 'start', headers={'Origin': api.SITE}).json(), {'status': 'expired'})
    def test_a_payment_that_started_before_the_withdrawal_is_honoured(self):
        o = self.offer(phone='9800000001', credits=2, amount=40000)
        order, pid = self.checkout(o, captured=False)
        self.withdraw_fixture(o['id'])
        page = self.guest().get(self.path(o))
        self.assertEqual(page.status_code, 200)
        self.assertIn('Check payment', page.text)
        self.user(1)
        self.assertEqual(self.guest().post(self.path(o) + 'status', headers={'Origin': api.SITE}).json(), {'status': 'paid'})
        self.assertEqual(self.credit(self.account(1)), 2 * 20000)


    def test_an_older_table_gets_the_part_columns_and_keeps_its_links(self):
        import sqlite3
        c = sqlite3.connect(':memory:'); c.row_factory = sqlite3.Row
        c.executescript(bo.SCHEMA.split(', group_id TEXT')[0] + ');')   # the table as it was on 13 Dec 2026
        c.execute("INSERT INTO broker_offers(id,credits,taxable_paise,gst_paise,amount,created_at,expires_at) VALUES('x',1,100,18,118,1,2)")
        api.broker_links.init(c)
        api.broker_links.init(c)   # twice is safe
        cols = {r[1] for r in c.execute('PRAGMA table_info(broker_offers)')}
        self.assertTrue({'group_id', 'part', 'parts'} <= cols)
        self.assertEqual(dict(c.execute('SELECT id, group_id, part FROM broker_offers').fetchone()), {'id': 'x', 'group_id': None, 'part': None})


class SheetTests(unittest.TestCase):
    setUp = fixture.BrokerTests.setUp
    user = fixture.BrokerTests.user
    sql = fixture.BrokerTests.sql
    billing = fixture.BrokerTests.billing
    pay = fixture.BrokerTests.pay
    buyer = fixture.BrokerTests.buyer

    def test_customer_download_is_private_and_untracked(self):
        self.buyer()
        aid = self.sql('SELECT id FROM broker_accounts WHERE user_id=1')[0]['id']
        ids = ['p1', 'p2']
        _, cost = api.broker.export_sheet(1, [api.broker.place(pid) for pid in ids], True, {})
        now, sid = int(time.time()), 'a' * 32
        self.sql('INSERT INTO broker_sends (id,account_id,channel,recipient,place_ids,rows,new_leads,units,paise,'
                 'created_at,expires_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                 (sid, aid, 'whatsapp', '919800000001', json.dumps(ids), cost['rows'], cost['new_leads'],
                  cost['units'], cost['paise'], now, now + 86400))
        client = TestClient(api.app, base_url='https://testserver')
        path = '/sheet/' + api.desk.token(sid) + '/'
        events_before = list(self.events)
        page = client.get(path)
        self.assertEqual(page.status_code, 200)
        self.assertIn('2 places from HiFlatmate', page.text)
        self.assertEqual(page.headers['referrer-policy'], 'no-referrer')
        self.assertNotIn('9876543210', page.text)
        self.assertNotIn('<script', page.text)
        download = client.get(path + 'file')
        self.assertEqual(download.status_code, 200)
        self.assertIn('attachment', download.headers['content-disposition'])
        with zipfile.ZipFile(io.BytesIO(download.content)) as xlsx:
            contents = xlsx.read('xl/worksheets/sheet1.xml').decode()
        self.assertIn('9876543210', contents)
        self.assertIn('Licensed to Acme Realty', contents)
        self.assertEqual(self.events, events_before)
        self.assertEqual(client.get(path.replace('aaaa', 'ffff', 1)).status_code, 404)
        self.sql('UPDATE broker_sends SET expires_at=?', (now - 1,))
        self.assertEqual(client.get(path).status_code, 410)
        self.assertEqual(client.get(path + 'file').status_code, 410)

    def test_old_download_counters_are_dropped_and_sends_kept(self):
        import sqlite3
        c = sqlite3.connect(':memory:'); c.row_factory = sqlite3.Row
        c.execute('CREATE TABLE broker_sends(id TEXT PRIMARY KEY, account_id INTEGER NOT NULL, channel TEXT NOT NULL, '
                  'recipient TEXT NOT NULL, place_ids TEXT NOT NULL, filters TEXT, rows INTEGER NOT NULL, '
                  'new_leads INTEGER NOT NULL, units INTEGER NOT NULL, paise INTEGER NOT NULL, created_at INTEGER NOT NULL, '
                  'expires_at INTEGER NOT NULL, emailed_at INTEGER, downloads INTEGER NOT NULL DEFAULT 0, last_download_at INTEGER)')
        c.execute("INSERT INTO broker_sends VALUES('a'||hex(randomblob(15)),3,'whatsapp','919000000001','[\"p1\"]',NULL,1,1,2,0,1,2,NULL,4,5)")
        api.desk.init(c); api.desk.init(c)   # twice: the second run changes nothing
        cols = [r['name'] for r in c.execute('PRAGMA table_info(broker_sends)')]
        self.assertNotIn('downloads', cols); self.assertNotIn('last_download_at', cols)
        self.assertEqual(c.execute('SELECT units FROM broker_sends').fetchone()['units'], 2)

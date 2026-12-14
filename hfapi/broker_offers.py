"""Customer checkout and account credit for issued broker payment links."""
import hashlib
import hmac
import re
import sqlite3
import time
from contextlib import closing
from html import escape

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

import broker_plan
from broker_plan import gst, rupees

CREDIT_PAISE = broker_plan.LEAD_PAISE[2]   # one credit = one place with a phone number (Rs 200)
# Razorpay refuses an order above this total (with GST) on the HiFlatmate account: measured 13 Dec 2026, an order of
# Rs 5,00,000.01 got "Amount exceeds maximum amount allowed" and one of Rs 4,72,000 was accepted. RAZORPAY_MAX_PAISE in
# the .env changes it when Razorpay raises the limit.
MAX_PAYMENT = 50000000
SENDER = 'support@hiflatmate.com'
PREFIX = '/pay/credits/'
PAYMENT = re.compile(r'pay_[A-Za-z0-9]+')
ORDER = re.compile(r'order_[A-Za-z0-9]+')
HEADERS = {'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex, nofollow', 'Referrer-Policy': 'no-referrer'}
RAZORPAY = 'https://api.razorpay.com/v1'
SRC = '{"l":{"utm_source":"sales","utm_medium":"broker_payment_link"}}'

SCHEMA = '''
CREATE TABLE IF NOT EXISTS broker_offers(id TEXT PRIMARY KEY, account_id INTEGER, name TEXT, phone TEXT, email TEXT,
 credits INTEGER NOT NULL, taxable_paise INTEGER NOT NULL, gst_paise INTEGER NOT NULL,
 amount INTEGER NOT NULL, created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, cancelled_at INTEGER,
 order_id TEXT UNIQUE, creating_at INTEGER, payment_id TEXT UNIQUE, paid_at INTEGER, added_at INTEGER,
 added_account_id INTEGER, whatsapp_at INTEGER, emailed_at INTEGER, emailed_to TEXT, group_id TEXT, part INTEGER,
 parts INTEGER);
CREATE INDEX IF NOT EXISTS broker_offers_account ON broker_offers(account_id, created_at);
CREATE INDEX IF NOT EXISTS broker_offers_waiting ON broker_offers(paid_at, added_at);
'''


def indian(phone):
    return bool(phone and len(phone) == 12 and phone.startswith('91') and phone[2] in '6789')


def masked_phone(p):
    return f'+91 {p[2:4]}•••••{p[-3:]}' if indian(p) else f'+{p[:2]}•••{p[-3:]}'


def when(ts):
    d = broker_plan.dt.datetime.fromtimestamp(ts, broker_plan.IST)
    return f"{d.day} {d:%b %Y}, {d.hour % 12 or 12}:{d:%M %p} IST"


def per_credit(r):
    """The cost of one credit before GST, to the paisa (shown only; the amount is what is charged)."""
    return (r['taxable_paise'] * 2 + r['credits']) // (2 * r['credits'])


def masked_email(e):
    name, _, domain = e.partition('@')
    return name[:2] + '•••@' + domain


class Offers:
    def __init__(self, db, E, site, broker, user):
        self.db, self.E, self.site, self.b, self.user = db, E, site, broker, user

    def init(self, c):
        c.executescript(SCHEMA)
        cols = {r[1] for r in c.execute('PRAGMA table_info(broker_offers)')}
        for col, kind in (('group_id', 'TEXT'), ('part', 'INTEGER'), ('parts', 'INTEGER')):   # 14 Dec 2026: split deals
            if col in cols: continue
            try: c.execute(f'ALTER TABLE broker_offers ADD COLUMN {col} {kind}')
            except sqlite3.OperationalError: pass   # another process that imports the API added it first
        c.execute('CREATE INDEX IF NOT EXISTS broker_offers_group ON broker_offers(group_id, part)')
        c.commit()

    def max_payment(self):
        try: return int(self.E('RAZORPAY_MAX_PAISE') or MAX_PAYMENT)
        except (TypeError, ValueError): return MAX_PAYMENT

    def too_big(self):
        return (f'This amount is above the limit for one Razorpay payment ({rupees(self.max_payment())} with GST). '
                f'HiFlatmate will send you new payment links for smaller parts. Questions? Write to {SENDER}.')

    # ---- recipient link tokens
    def mac(self, scope, value):
        key = self.E('SESSION_SECRET')
        if not key: raise HTTPException(503, 'Payment links are not available now.')
        return hmac.new(key.encode(), scope.encode() + b'\0' + value, hashlib.sha256).hexdigest()

    def token(self, oid):
        return oid + self.mac('broker-offer', oid.encode())[:32]

    def url(self, oid):
        return self.site + PREFIX + self.token(oid) + '/'

    def row(self, token):
        if not re.fullmatch(r'[0-9a-f]{64}', token or '') or not hmac.compare_digest(self.token(token[:32]), token):
            raise HTTPException(404, 'This payment link could not be found.', headers=HEADERS)
        r = self.get(token[:32])
        if not r: raise HTTPException(404, 'This payment link could not be found.', headers=HEADERS)
        return r

    def get(self, oid):
        with closing(self.db()) as c:
            return c.execute('SELECT * FROM broker_offers WHERE id=?', (oid,)).fetchone()

    def siblings(self, r):
        """All parts of r's deal, part 1 first ([r] for a link that is not split)."""
        if not r['group_id']: return [r]
        with closing(self.db()) as c:
            return c.execute('SELECT * FROM broker_offers WHERE group_id=? ORDER BY part', (r['group_id'],)).fetchall()


    @staticmethod
    def status(r, now=None):
        if r['added_at']: return 'added'
        if r['paid_at']: return 'paid'
        if r['cancelled_at']: return 'cancelled'
        return 'expired' if r['expires_at'] <= (now or time.time()) else 'open'


    # ---- adding the credits to an account
    def account_for(self, c, uid):
        """The user's broker account, made now when there is none (inside the caller's transaction)."""
        a = self.b.account_row(c, uid)
        if a: return a
        now = int(time.time())
        c.execute('INSERT OR IGNORE INTO broker_accounts(user_id,is_internal,created_at,updated_at) VALUES(?,?,?,?)',
                  (uid, int(bool(self.b.internal(c, uid))), now, now))
        return self.b.account_row(c, uid)

    @staticmethod
    def matching_user(c, r):
        """A link for a new contact: the user with this verified phone number, else with this Google email."""
        u = None
        if indian(r['phone']):
            u = c.execute('SELECT id FROM users WHERE phone_verified=1 AND phone=? ORDER BY id LIMIT 1', (r['phone'][2:],)).fetchone()
        if not u and r['email']:
            u = c.execute('SELECT id FROM users WHERE google_verified=1 AND lower(email)=? ORDER BY id LIMIT 1', (r['email'],)).fetchone()
        return u['id'] if u else None

    def target(self, c, r):
        if r['account_id']: return c.execute('SELECT * FROM broker_accounts WHERE id=?', (r['account_id'],)).fetchone()
        uid = self.matching_user(c, r)
        return self.account_for(c, uid) if uid else None

    def attach(self, c, r, a, now):
        """Inside the caller's transaction: a paid link becomes a settled credit order of account a."""
        c.execute('INSERT INTO broker_orders(order_id,user_id,account_id,kind,taxable_paise,gst_paise,amount,status,renewal,'
                  'src,created_at,credits,credit_paise) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (r['order_id'], a['user_id'], a['id'], 'credit', r['taxable_paise'], r['gst_paise'], r['amount'], 'created',
                   0, SRC, r['created_at'], r['credits'], r['credits'] * CREDIT_PAISE))
        done = self.b.settle(c, r['order_id'], r['payment_id'], now)
        c.execute('UPDATE broker_offers SET added_at=?,added_account_id=? WHERE id=?', (now, a['id'], r['id']))
        return done

    def claim_for(self, u):
        """Called by /api/broker/me: paid links for this user's verified phone number or Google email."""
        phone = '91' + u['phone'] if u.get('phone_verified') and u.get('phone') else None
        email = (u.get('email') or '').lower() if u.get('google_verified') else None
        if not phone and not email: return 0
        q = ('SELECT id FROM broker_offers WHERE paid_at IS NOT NULL AND added_at IS NULL AND account_id IS NULL '
             'AND (phone=? OR email=?)')
        with closing(self.db()) as c:
            if not c.execute(q + ' LIMIT 1', (phone or '-', email or '-')).fetchall(): return 0   # read closed before the lock
            c.execute('BEGIN IMMEDIATE')
            now, done = int(time.time()), []
            rows = c.execute(q.replace('SELECT id', 'SELECT *'), (phone or '-', email or '-')).fetchall()
            a = self.account_for(c, u['id'])
            for r in rows: done.append(self.attach(c, r, a, now))
            c.commit()
        for d in done: self.b.after_paid(*d, 'payment_link')
        return len(done)


    # ---- payment (the same steps as the tenant lead links, lead_payments.py)
    def auth(self):
        return self.E('RAZORPAY_KEY_ID'), self.E('RAZORPAY_KEY_SECRET')

    def origin(self, req):
        if req.headers.get('origin') != self.site:
            raise HTTPException(403, 'Open the original HiFlatmate payment link.', headers=HEADERS)

    @staticmethod
    def public(state):
        """The page script knows paid and expired (lead_checkout.js reloads the page on them)."""
        return {'added': 'paid', 'cancelled': 'expired'}.get(state, state)

    async def start(self, token, req):
        self.origin(req)
        row = self.row(token)
        if self.status(row) != 'open': return {'status': self.public(self.status(row))}
        if not all(self.E(k) for k in ('RAZORPAY_KEY_ID', 'RAZORPAY_KEY_SECRET')):
            raise HTTPException(503, 'Payments are not available now. Try again in a little while.')
        stamp = int(time.time())
        if not row['order_id'] and row['amount'] > self.max_payment(): raise HTTPException(409, self.too_big())
        if not row['order_id']:
            with closing(self.db()) as c:
                lease = c.execute('UPDATE broker_offers SET creating_at=? WHERE id=? AND order_id IS NULL AND cancelled_at IS NULL '
                                  'AND expires_at>? AND (creating_at IS NULL OR creating_at<?)', (stamp, row['id'], stamp, stamp - 25))
                c.commit()
                if not lease.rowcount: raise HTTPException(409, 'Checkout is getting ready. Try again in a moment.')
            # Only an order saved here is given to a buyer, also after a retry.
            try:
                async with httpx.AsyncClient(timeout=12) as h:
                    res = await h.post(RAZORPAY + '/orders', auth=self.auth(), json={
                        'amount': row['amount'], 'currency': 'INR', 'receipt': f"hfb-link-{row['id'][:16]}-{stamp}",
                        'partial_payment': False,
                        'notes': {'site': 'hiflatmate.com', 'product': 'broker', 'kind': 'credit_link',
                                  'credits': str(row['credits']), 'taxable_paise': str(row['taxable_paise']),
                                  'gst_paise': str(row['gst_paise'])}})
                res.raise_for_status()
                o = res.json()
                order_id = o.get('id', '')
                if not ORDER.fullmatch(order_id) or o.get('amount') != row['amount']: raise ValueError('unexpected order')
                with closing(self.db()) as c:
                    c.execute('UPDATE broker_offers SET order_id=?,creating_at=NULL WHERE id=? AND creating_at=?',
                              (order_id, row['id'], stamp)); c.commit()
            except (httpx.HTTPError, ValueError, TypeError, AttributeError) as e:
                # Give the lease back, so that the next try asks Razorpay again (an order made here but not saved is
                # never given to a buyer, so it cannot be paid).
                with closing(self.db()) as c:
                    c.execute('UPDATE broker_offers SET creating_at=NULL WHERE id=? AND creating_at=? AND order_id IS NULL',
                              (row['id'], stamp)); c.commit()
                answer = getattr(e, 'response', None)
                if answer is not None and answer.status_code == 400 and 'maximum amount' in (answer.text or '').lower():
                    raise HTTPException(409, self.too_big()) from None
                raise HTTPException(502, 'Razorpay could not open. Try again in a moment.') from None
        else:
            state = await self.reconcile(row)
            if state != 'open': return {'status': self.public(state)}
        row = self.row(token)
        if not row['order_id'] or self.status(row) != 'open': return {'status': self.public(self.status(row))}
        return {'status': 'open', 'key': self.auth()[0], 'order_id': row['order_id'], 'amount': row['amount'],
                'timeout': max(1, min(900, row['expires_at'] - int(time.time()))),
                'label': f"{row['credits']:,} lead credit{'s' if row['credits'] != 1 else ''}"
                         + (f", part {row['part']} of {row['parts']}" if row['parts'] else '')}

    @staticmethod
    def matches(row, p):
        pid = p.get('id')
        return (isinstance(pid, str) and bool(PAYMENT.fullmatch(pid)) and p.get('order_id') == row['order_id']
                and p.get('amount') == row['amount'] and p.get('currency') == 'INR' and not p.get('amount_refunded'))

    async def provider_state(self, row, payment_id=None):
        """('captured', payment) for a captured payment of this exact order (an authorized one is captured first),
        else ('pending', None) or ('open', None)."""
        try:
            async with httpx.AsyncClient(timeout=8) as h:
                endpoint = f'/payments/{payment_id}' if payment_id else f"/orders/{row['order_id']}/payments"
                answer = await h.get(RAZORPAY + endpoint, auth=self.auth())
                answer.raise_for_status()
                data = answer.json()
                items = [data] if payment_id else data.get('items', [])
                pending = False
                for item in items:
                    if not self.matches(row, item): continue
                    if item.get('status') == 'authorized':
                        pending = True
                        cp = await h.post(RAZORPAY + f"/payments/{item['id']}/capture", auth=self.auth(),
                                          json={'amount': row['amount'], 'currency': 'INR'})
                        item = cp.json() if cp.is_success else item
                    if self.matches(row, item) and item.get('status') == 'captured': return 'captured', item
                    pending |= item.get('status') in ('created', 'authorized')
                return ('pending' if pending or payment_id else 'open'), None
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            return 'pending', None

    async def reconcile(self, row, payment_id=None):
        state = self.status(row)
        if state in ('paid', 'added') or not row['order_id']: return state
        evidence, item = await self.provider_state(row, payment_id)
        if evidence == 'captured':
            self.webhook(item)
            return self.status(self.get(row['id']))
        return state if evidence == 'open' else evidence

    async def verify(self, token, req, body):
        self.origin(req)
        row = self.row(token)
        oid, pid, sig = (body.get('razorpay_' + k, '') for k in ('order_id', 'payment_id', 'signature'))
        good = hmac.new((self.auth()[1] or '').encode(), f'{oid}|{pid}'.encode(), hashlib.sha256).hexdigest()
        if (not isinstance(pid, str) or not PAYMENT.fullmatch(pid) or not isinstance(sig, str) or not oid
                or oid != row['order_id'] or not hmac.compare_digest(good, sig)):
            raise HTTPException(400, 'We could not confirm this payment. Check the link again in a moment.')
        return {'status': self.public(await self.reconcile(row, pid))}

    def webhook(self, p):
        """A captured payment for a link: mark it paid and add the credits when the account is known.
        True when the order belongs to a link (so the caller does not pass it on)."""
        if not p.get('order_id'): return False
        with closing(self.db()) as c:
            c.execute('BEGIN IMMEDIATE')
            r = c.execute('SELECT * FROM broker_offers WHERE order_id=?', (p.get('order_id'),)).fetchone()
            if not r: c.rollback(); return False
            if p.get('status') != 'captured' or not self.matches(r, p): c.rollback(); return True
            now, fresh, done = int(time.time()), not r['paid_at'], None
            if fresh:
                c.execute('UPDATE broker_offers SET payment_id=?,paid_at=? WHERE id=?', (p['id'], now, r['id']))
                r = c.execute('SELECT * FROM broker_offers WHERE id=?', (r['id'],)).fetchone()
            if not r['added_at']:
                a = self.target(c, r)
                if a: done = self.attach(c, r, a, now)
            c.commit()
        if done: self.b.after_paid(*done, 'payment_link')
        elif fresh:
            who = ', '.join(x for x in (r['phone'] and '+' + r['phone'], r['email']) if x) or f"account {r['account_id']}"
            part = f" (part {r['part']} of {r['parts']})" if r['parts'] else ''
            self.b._send_bg([(SENDER, f"Broker payment link paid{part}: {r['credits']:,} credits {rupees(r['amount'])}",
                              f"A payment link was paid: {r['credits']:,} credits for {rupees(r['taxable_paise'])} + GST, "
                              f"{rupees(r['amount'])} with GST. Order {r['order_id']}.\n\nNo account has this contact yet "
                              f"({who}). The credits go to the account that logs in to the broker dashboard with it. ")])
        return True

    # ---- the page the broker opens
    def label(self, r):
        aid = r['added_account_id'] or r['account_id']
        if not aid: return r['name']
        with closing(self.db()) as c:
            a = c.execute('SELECT a.company, u.name FROM broker_accounts a JOIN users u ON u.id=a.user_id WHERE a.id=?', (aid,)).fetchone()
        return (a and (a['company'] or a['name'])) or r['name']

    def contacts(self, r):
        parts = [masked_phone(r['phone'])] if indian(r['phone']) else []
        if r['email']: parts.append('the Google account ' + masked_email(r['email']))
        return ' or '.join(parts)

    def eligible(self, r, u):
        if not u: return False
        if r['account_id']:
            with closing(self.db()) as c:
                a = c.execute('SELECT user_id FROM broker_accounts WHERE id=?', (r['account_id'],)).fetchone()
            return bool(a and a['user_id'] == u['id'])
        return bool((u.get('phone_verified') and indian(r['phone']) and '91' + (u.get('phone') or '') == r['phone'])
                    or (u.get('google_verified') and r['email'] and (u.get('email') or '').lower() == r['email']))

    def parts_block(self, r):
        """For one part of a split deal: every part, with a link to each other part that can still be paid."""
        rows = self.siblings(r)
        if len(rows) < 2: return ''
        names = {'added': 'paid', 'paid': 'paid', 'cancelled': 'withdrawn', 'expired': 'expired'}
        items = []
        for s in rows:
            state = self.status(s)
            head = escape(f"Part {s['part']} of {s['parts']}: {s['credits']:,} credits, {rupees(s['amount'])} with GST")
            if s['id'] == r['id']: tail = 'this page' + (', paid' if state in ('paid', 'added') else '')
            elif state == 'open': tail = f'<a href="{PREFIX}{self.token(s["id"])}/">open part {s["part"]}</a>'
            else: tail = names[state]
            items.append(f'<li>{head} · {tail}</li>')
        total = sum(s['amount'] for s in rows)
        return (f'<p class="note parts-note">Your payment of {escape(rupees(total))} is in {len(rows)} links, because one online payment can '
                f'be at most {escape(rupees(self.max_payment()))}. Pay each link.</p><ul class="parts">{"".join(items)}</ul>')

    def page(self, token, req):
        try: r = self.row(token)
        except HTTPException:
            return offer_page('Link not found', 'Check that you opened the whole link, or ask HiFlatmate for a new one.', status=404)
        state, n, who = self.status(r), r['credits'], self.label(r)
        words = f"{n:,} lead credit{'s' if n != 1 else ''}"
        parts = self.parts_block(r) if state in ('open', 'paid', 'added') else ''
        if state == 'added':
            return offer_page('Payment received', f"{words} were added to {('the account of ' + who) if who else 'your account'}. "
                              'They stay valid for 365 days.',
                              '<a class="cta" href="/brokers/app/">Open your dashboard</a>'
                              '<small>Your GST invoice is in the dashboard. If the dashboard asks for your GST details, add them there.</small>'
                              + parts)
        if state == 'paid':
            login, u = self.contacts(r), self.user(req)
            if u and self.eligible(r, u):
                return offer_page('Payment received', f'Open your broker dashboard to get your {words}.',
                                  '<a class="cta" href="sign-in">Open your dashboard</a>' + parts)
            if u and login:
                return offer_page('Payment received', f'You are logged in with another account. Log out, then log in with {login} '
                                  f'to get your {words}.', '<button class="cta" id="switch">Log in with another account</button>' + parts,
                                  js=True)
            if not login:
                return offer_page('Payment received', f'HiFlatmate will add your {words} to your account shortly. '
                                  f'Questions? Write to {SENDER}.', parts)
            return offer_page('Payment received', f'Log in to your broker dashboard with {login} to get your {words}.',
                              '<a class="cta" href="sign-in">Log in to get your credits</a>' + parts)
        check = '<button class="secondary" id="check">Check payment</button>' if r['order_id'] else ''
        if state == 'cancelled':
            return offer_page('This link was withdrawn', 'Ask HiFlatmate for a new payment link.'
                              + (' If you paid already, check the payment below.' if r['order_id'] else ''), check,
                              js=bool(check), status=200 if check else 410)
        if state == 'expired' and not r['order_id']:
            return offer_page('This payment link has expired', 'Ask HiFlatmate for a new payment link.', status=410)
        price, total = per_credit(r), r['amount']
        rows = [('Credits', f'{n:,}'), ('Cost per credit', rupees(price) + (f'<small>Standard price {rupees(CREDIT_PAISE)}</small>'
                                                                           if price < CREDIT_PAISE else '')),
                ('Price before GST', rupees(r['taxable_paise'])), (f'GST {broker_plan.GST_RATE}%', rupees(r['gst_paise'])),
                ('Total', rupees(total))]
        table = '<table>' + ''.join(f'<tr{" class=total" if k == "Total" else ""}><td>{escape(k)}</td><td>{v if "<small>" in v else escape(v)}</td></tr>'
                                    for k, v in rows) + '</table>'
        how = ('<ul><li>One credit opens one place with a phone number. A place without a phone number uses half a credit.</li>'
               '<li>Use your credits in the broker dashboard, in Excel downloads and through the API. Opening a place again is free.</li>'
               f'<li>Valid for 365 days from payment. In your dashboard they show as {escape(rupees(n * CREDIT_PAISE))} of credit '
               f'({escape(rupees(CREDIT_PAISE))} a credit).</li></ul>')
        if not r['account_id'] and self.contacts(r):
            how += f'<p class="note">After you pay, log in to the broker dashboard with {escape(self.contacts(r))} to get the credits.</p>'
        until = when(r['expires_at'])
        if state == 'open' and not r['order_id'] and total > self.max_payment():
            action = f'<p>{escape(self.too_big())}</p>'
        elif state == 'open':
            action = (f'<button class="cta" id="pay">Pay {escape(rupees(total))}</button>'
                      f'<small>Secure payment by Razorpay. This link works until {escape(until)}. You get a GST invoice after payment.</small>')
        else:
            action = '<p>This payment link has expired. If you paid already, check the payment below.</p>'
        part = f"Part {r['part']} of {r['parts']}" if r['parts'] else ''
        note = ' · '.join(x for x in (f'For {who}' if who else '', part) if x) or 'Prepaid credits for HiFlatmate for Brokers'
        return offer_page(words, note, table + how + parts + action + check, js=True)

    def sign_in(self, token, req):
        r = self.row(token)
        if not r['paid_at']: return RedirectResponse(PREFIX + self.token(r['id']) + '/', 303, headers=HEADERS)
        # The broker dashboard adds the credits at login (/api/broker/me), and its login page has the broker look.
        return RedirectResponse('/brokers/app/' if self.user(req) else '/login/?next=%2Fbrokers%2Fapp%2F', 303, headers=HEADERS)


def offer_page(title, note, action='', js=False, status=200):
    script = '<script src="/pay/lead-checkout.js" defer></script>' if js else ''
    return HTMLResponse(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>{escape(title)} · HiFlatmate for Brokers</title><link rel="icon" href="/favicon.svg" type="image/svg+xml">{script}
<style>body{{margin:0;padding:24px;min-height:80vh;display:grid;place-items:center;background:#f8f7f2;color:#20223a;font:16px/1.5 system-ui,sans-serif}}
main{{width:min(100%,460px);border:1px solid #e6e5df;border-radius:24px;background:white;padding:24px;box-sizing:border-box}}
strong{{color:#65385a}}h1{{line-height:1.15;margin:18px 0 6px}}p{{overflow-wrap:anywhere;color:#575a70;margin:0 0 14px}}
table{{width:100%;border-collapse:collapse;margin:8px 0 14px}}td{{padding:8px 0;border-bottom:1px solid #ecebe5;vertical-align:top}}
td+td{{text-align:right;font-weight:650}}td small{{display:block;font-weight:400;color:#7a7d90;margin:0}}
tr.total td{{border-bottom:0;font-size:20px;font-weight:800;padding-top:12px}}
ul{{margin:0 0 14px;padding-left:20px;color:#575a70;font-size:14px}}li{{margin:4px 0}}.note{{font-size:14px;color:#20223a}}
.parts-note{{margin-top:16px}}ul.parts{{color:#20223a}}ul.parts a{{color:#65385a;font-weight:650}}
.cta,.secondary{{box-sizing:border-box;display:block;text-align:center;width:100%;border:1px solid #a35970;border-radius:12px;padding:12px;background:#ffa7bc;color:#20223a;font:700 16px system-ui;text-decoration:none;cursor:pointer}}
.secondary{{margin-top:12px;background:white;border-color:#d8d9e3}}small{{display:block;margin-top:10px;color:#575a70;font-size:13px}}
[disabled]{{opacity:.55}}[hidden]{{display:none!important}}#payment-status{{margin-top:12px}}
</style><main><strong>HiFlatmate for Brokers</strong><h1>{escape(title)}</h1><p>{escape(note)}</p>{action}
<p id="payment-status" role="status"></p><small>Questions? <a href="mailto:{SENDER}">{SENDER}</a></small></main></html>""",
                        status_code=status, headers=HEADERS)


def register(app, offers, limit, ip):

    @app.get(PREFIX + '{token}/')
    def offer_view(token: str, req: Request):
        return offers.page(token, req)

    @app.get(PREFIX + '{token}/sign-in')
    def offer_sign_in(token: str, req: Request):
        return offers.sign_in(token, req)

    @app.post(PREFIX + '{token}/start')
    async def offer_start(token: str, req: Request):
        limit('broker-offer-start:' + ip(req), 30, 600)
        return await offers.start(token, req)

    @app.post(PREFIX + '{token}/verify')
    async def offer_verify(token: str, req: Request, body: dict):
        limit('broker-offer-verify:' + ip(req), 30, 600)
        return await offers.verify(token, req, body)

    @app.post(PREFIX + '{token}/status')
    async def offer_status(token: str, req: Request):
        offers.origin(req)
        limit('broker-offer-status:' + ip(req), 60, 600)
        return {'status': offers.public(await offers.reconcile(offers.row(token)))}

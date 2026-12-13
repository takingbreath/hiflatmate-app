"""HiFlatmate for brokers (owner, 1 Dec 2026): annual plan, prepaid lead credits, leads, export, invoices and API v1.

Plan: docs/strategy/broker-plan-2026-12-01.md. Contracts: docs/strategy/broker-build-contracts.md.
- Annual plan: price ladder Rs 49,999 + Rs 5,000 after every 3 paid purchases, + 18% GST; 365 days; 250 leads
  (500 half-units: a lead with a phone number uses 2, without uses 1). Renewal keeps the first price.
- Credits: prepaid, + 18% GST at top-up, valid 365 days, oldest first. Lead price Rs 200 with phone, Rs 100 without.
- A lead is one PLACE per account: opening, exporting or fetching it again costs nothing.
- Money lives in the API SQLite database next to the tenant payments, in its own tables (broker_*), so tenant offers,
  founders, rescue mails, scoreboards and ad conversions never see broker orders.
  contacts and full text come from the private listing data (placedb.locked).
Amounts are integer paise. Never a word about where listings come from in any text here."""
import datetime as dt
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import zipfile
from contextlib import closing
from html import escape
from xml.sax.saxutils import escape as xesc
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

IST = ZoneInfo('Asia/Kolkata')
DAY = 86400
YEAR = 365 * DAY
BASE_PRICE = 4999900          # Rs 49,999
STEP = 500000                 # + Rs 5,000
PER_STEP = 3                  # after every 3 paid purchases
GST_RATE = 18
HOLD = 30 * 60                # an order holds its ladder price for 30 minutes
UNITS_ANNUAL = 500            # 250 leads in half-units
LEAD_PAISE = {2: 20000, 1: 10000}   # units -> credit price (Rs 200 with phone, Rs 100 without)
MIN_CREDIT = 500000           # Rs 5,000 of credit
MAX_CREDIT = 100000000        # Rs 10,00,000 of credit in one top-up
MAX_EXPORT = 2000
SESSIONS = 2                  # at most 2 signed-in devices for a broker account
VERSION = 'broker-2026-12-v1'
PRODUCT = {'product': 'broker'}

STATES = {'01': 'Jammu and Kashmir', '02': 'Himachal Pradesh', '03': 'Punjab', '04': 'Chandigarh', '05': 'Uttarakhand',
          '06': 'Haryana', '07': 'Delhi', '08': 'Rajasthan', '09': 'Uttar Pradesh', '10': 'Bihar', '11': 'Sikkim',
          '12': 'Arunachal Pradesh', '13': 'Nagaland', '14': 'Manipur', '15': 'Mizoram', '16': 'Tripura', '17': 'Meghalaya',
          '18': 'Assam', '19': 'West Bengal', '20': 'Jharkhand', '21': 'Odisha', '22': 'Chhattisgarh',
          '23': 'Madhya Pradesh', '24': 'Gujarat', '26': 'Dadra and Nagar Haveli and Daman and Diu', '27': 'Maharashtra',
          '29': 'Karnataka', '30': 'Goa', '31': 'Lakshadweep', '32': 'Kerala', '33': 'Tamil Nadu', '34': 'Puducherry',
          '35': 'Andaman and Nicobar Islands', '36': 'Telangana', '37': 'Andhra Pradesh', '38': 'Ladakh'}
GSTIN_RE = re.compile(r'^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$')
EMAIL_RE = re.compile(r'^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,}$')
FILTER_KEYS = ('area', 'kind', 'bhk', 'rent_min', 'rent_max', 'furn', 'has_phone', 'status', 'reposted', 'min_days',
               'max_days', 'q')

SCHEMA = '''
CREATE TABLE IF NOT EXISTS broker_accounts(id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE NOT NULL, company TEXT,
 gstin TEXT, billing_state TEXT, invoice_email TEXT, city TEXT DEFAULT 'Bangalore', first_price_paise INTEGER,
 is_internal INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL, updated_at INTEGER);
CREATE TABLE IF NOT EXISTS broker_orders(order_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, account_id INTEGER NOT NULL,
 kind TEXT NOT NULL, taxable_paise INTEGER NOT NULL, gst_paise INTEGER NOT NULL, amount INTEGER NOT NULL,
 status TEXT NOT NULL, payment_id TEXT, renewal INTEGER NOT NULL DEFAULT 0, src TEXT, created_at INTEGER NOT NULL,
 paid_at INTEGER, checked_at INTEGER);
CREATE TABLE IF NOT EXISTS broker_price_slots(order_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, price_paise INTEGER NOT NULL,
 is_internal INTEGER NOT NULL DEFAULT 0, reserved_at INTEGER NOT NULL, paid_at INTEGER, released_at INTEGER);
CREATE TABLE IF NOT EXISTS broker_periods(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, order_id TEXT UNIQUE,
 starts_at INTEGER NOT NULL, ends_at INTEGER NOT NULL, units_total INTEGER NOT NULL, units_used INTEGER NOT NULL DEFAULT 0,
 price_paise INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS broker_credits(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, order_id TEXT UNIQUE,
 paise_total INTEGER NOT NULL, paise_left INTEGER NOT NULL, expires_at INTEGER NOT NULL, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS broker_leads(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, place_id TEXT NOT NULL,
 sid TEXT, has_phone INTEGER NOT NULL, units INTEGER NOT NULL, paise INTEGER NOT NULL, via TEXT NOT NULL, at INTEGER NOT NULL,
 UNIQUE(account_id, place_id));
CREATE TABLE IF NOT EXISTS broker_ledger(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, delta_paise INTEGER NOT NULL,
 delta_units INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL, order_id TEXT, lead_id INTEGER, credit_id INTEGER,
 period_id INTEGER, at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS broker_invoices(id INTEGER PRIMARY KEY, number TEXT UNIQUE NOT NULL, fy TEXT NOT NULL,
 seq INTEGER NOT NULL, account_id INTEGER NOT NULL, order_id TEXT UNIQUE NOT NULL, data TEXT NOT NULL, at INTEGER NOT NULL,
 UNIQUE(fy, seq));
CREATE TABLE IF NOT EXISTS broker_keys(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, prefix TEXT NOT NULL,
 key_hash TEXT UNIQUE NOT NULL, created_at INTEGER NOT NULL, revoked_at INTEGER, last_used_at INTEGER);
CREATE TABLE IF NOT EXISTS broker_searches(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, name TEXT, filters TEXT NOT NULL,
 email_daily INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS broker_digest_sent(account_id INTEGER NOT NULL, place_id TEXT NOT NULL, at INTEGER NOT NULL,
 PRIMARY KEY(account_id, place_id));
CREATE TABLE IF NOT EXISTS broker_exports(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, filters TEXT, rows INTEGER,
 new_leads INTEGER, units INTEGER, paise INTEGER, contacts INTEGER, at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS broker_leads_account ON broker_leads(account_id, at);
CREATE INDEX IF NOT EXISTS broker_ledger_account ON broker_ledger(account_id, at);
'''


def gst(taxable):
    return (taxable * GST_RATE + 50) // 100


def rupees(paise):
    r, p = divmod(int(paise), 100)
    s = str(r)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r'(\d)(?=(\d\d)+$)', r'\1,', head)
        s = head + ',' + tail
    return '₹' + s + (f'.{p:02d}' if p else '')


def billed(a):
    """The buyer gave the details a tax invoice needs."""
    return bool(a and a['company'] and a['billing_state'] and a['invoice_email'])


def gstin_ok(g):
    """Format and check digit of an Indian GSTIN."""
    if not g or not GSTIN_RE.match(g) or g[:2] not in STATES: return False
    chars = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    total = 0
    for i, ch in enumerate(g[:14]):
        v = chars.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return chars[(36 - total % 36) % 36] == g[14]


def fy_of(ts):
    d = dt.datetime.fromtimestamp(ts, IST)
    y = d.year if d.month >= 4 else d.year - 1
    return f'{y}-{str(y + 1)[-2:]}'


def ist(ts, fmt='%d %b %Y'):
    return dt.datetime.fromtimestamp(ts, IST).strftime(fmt) if ts else ''


# ---------------------------------------------------------------- core (no web framework)
class Broker:
    def __init__(self, db, E, site, base, locked, ph, send_mail, internal=None, rz_auth=None):
        self.db, self.E, self.site, self.base = db, E, site, base
        self.locked, self.ph, self.send_mail = locked, ph, send_mail
        self.internal = internal or (lambda c, uid: False)
        self.rz_auth = rz_auth or (lambda: (E('RAZORPAY_KEY_ID'), E('RAZORPAY_KEY_SECRET')))
        self._feed = (None, None)
        self._released = 0
        self.claim = None   # payment links (hfapi/broker_offers.py): adds this user's paid credits at login

    def init(self, c):
        c.executescript(SCHEMA)
        # Payment links (owner, 13 Dec 2026; hfapi/broker_offers.py): a number of credits for an amount the owner sets.
        # credits = the credits sold; credit_paise = the credit the account gets (credits x Rs 200), which can differ
        # from the amount paid (taxable_paise). Both are NULL on ordinary top-ups.
        cols = {r[1] for r in c.execute('PRAGMA table_info(broker_orders)')}
        for col in ('credits', 'credit_paise'):
            if col in cols: continue
            try: c.execute(f'ALTER TABLE broker_orders ADD COLUMN {col} INTEGER')
            except sqlite3.OperationalError: pass   # another process that imports the API added it first
        c.commit()

    # ---- seller (GST) configuration; the GSTIN is printed on every invoice, so it is not a secret
    def seller(self):
        E = self.E
        return {'name': E('HF_GST_LEGAL_NAME', 'Peereve Technologies Private Limited'),
                'gstin': E('HF_GSTIN', '01AANCP6432F1ZM'),
                'state_code': E('HF_GST_STATE_CODE', '01'),
                'address': E('HF_GST_ADDRESS', 'F-176, Sainik Colony, Jammu, Jammu and Kashmir 180011, India'),
                'sac': E('HF_GST_SAC', '998439'),
                'email': 'support@hiflatmate.com'}

    # ---- feed
    def feed(self):
        path = os.environ.get('HF_BROKER_FEED') or f'{self.base}/data/broker_feed.json'
        try: m = os.path.getmtime(path)
        except OSError: return {'places': {}, 'rent_stats': [], 'proof': {}}
        if self._feed[0] != m:
            with open(path) as f: self._feed = (m, json.load(f))
        return self._feed[1]

    def place(self, pid):
        return (self.feed().get('places') or {}).get(pid)

    # ---- price ladder
    def _counted(self, c, now):
        """Ladder slots taken: paid purchases (not internal) and live holds."""
        return c.execute('SELECT COUNT(*) FROM broker_price_slots WHERE is_internal=0 AND released_at IS NULL AND '
                         '(paid_at IS NOT NULL OR reserved_at>?)', (now - HOLD,)).fetchone()[0]

    def _stale_holds_open(self, c, now):
        """Old unpaid holds whose order was never checked keep their slot until the provider check releases them."""
        return c.execute('SELECT COUNT(*) FROM broker_price_slots s JOIN broker_orders o ON o.order_id=s.order_id '
                         'WHERE s.is_internal=0 AND s.released_at IS NULL AND s.paid_at IS NULL AND s.reserved_at<=? '
                         "AND o.status='created'", (now - HOLD,)).fetchone()[0]

    def ladder(self, c, now=None):
        now = now or int(time.time())
        taken = self._counted(c, now) + self._stale_holds_open(c, now)
        step = taken // PER_STEP
        price = BASE_PRICE + STEP * step
        sold = taken % PER_STEP
        return {'price_paise': price, 'gst_paise': gst(price), 'total_paise': price + gst(price), 'gst_rate': GST_RATE,
                'slots_per_step': PER_STEP, 'sold_at_price': sold, 'left_at_price': PER_STEP - sold,
                'next_price_paise': price + STEP, 'version': VERSION}

    async def release_stale(self, force=False):
        """Release unpaid holds older than 30 minutes after a provider check (at most once a minute)."""
        now = int(time.time())
        if not force and now - self._released < 60: return
        self._released = now
        with closing(self.db()) as c:
            rows = c.execute('SELECT s.order_id FROM broker_price_slots s JOIN broker_orders o ON o.order_id=s.order_id '
                             'WHERE s.released_at IS NULL AND s.paid_at IS NULL AND s.reserved_at<=? AND '
                             "o.status='created' LIMIT 20", (now - HOLD,)).fetchall()
        for r in rows:
            state = await self.provider_state(r['order_id'])
            if state == 'unpaid':
                with closing(self.db()) as c:
                    c.execute("UPDATE broker_orders SET status='unpaid',checked_at=? WHERE order_id=? AND status='created'", (now, r['order_id']))
                    c.execute('UPDATE broker_price_slots SET released_at=? WHERE order_id=? AND paid_at IS NULL', (now, r['order_id']))
                    c.commit()

    async def provider_state(self, oid):
        """'paid' (and completes it), 'pending', 'unpaid' or 'unknown'."""
        try:
            async with httpx.AsyncClient(timeout=10) as h:
                r = await h.get(f'https://api.razorpay.com/v1/orders/{oid}/payments', auth=self.rz_auth())
            if r.status_code != 200: return 'unknown'
            with closing(self.db()) as c: row = c.execute('SELECT * FROM broker_orders WHERE order_id=?', (oid,)).fetchone()
            if not row: return 'unknown'
            items = r.json().get('items', [])
            for p in items:
                ok = p.get('order_id') == oid and p.get('amount') == row['amount'] and p.get('currency') == 'INR'
                if ok and p.get('status') == 'authorized':
                    async with httpx.AsyncClient(timeout=10) as h:
                        cp = await h.post(f"https://api.razorpay.com/v1/payments/{p['id']}/capture", auth=self.rz_auth(),
                                          json={'amount': row['amount'], 'currency': 'INR'})
                    q = cp.json() if cp.status_code == 200 else {}
                    if q.get('status') == 'captured' and q.get('order_id') == oid and q.get('amount') == row['amount']: p = q
                if ok and p.get('status') == 'captured':
                    self.complete(oid, p['id'], 'recovery'); return 'paid'
            return 'pending' if any(p.get('status') in ('authorized', 'created') for p in items) else 'unpaid'
        except Exception:
            return 'unknown'

    # ---- accounts
    def account_row(self, c, uid):
        return c.execute('SELECT * FROM broker_accounts WHERE user_id=?', (uid,)).fetchone()

    def period(self, c, aid, now=None):
        now = now or int(time.time())
        return c.execute('SELECT * FROM broker_periods WHERE account_id=? AND starts_at<=? AND ends_at>? ORDER BY starts_at LIMIT 1',
                         (aid, now, now)).fetchone()

    def credits(self, c, aid, now=None):
        now = now or int(time.time())
        return c.execute('SELECT * FROM broker_credits WHERE account_id=? AND expires_at>? AND paise_left>0 ORDER BY expires_at, id',
                         (aid, now)).fetchall()

    def summary(self, c, a, now=None):
        if not a: return None
        now = now or int(time.time())
        p = self.period(c, a['id'], now)
        later = c.execute('SELECT MAX(ends_at) e FROM broker_periods WHERE account_id=?', (a['id'],)).fetchone()['e']
        cr = self.credits(c, a['id'], now)
        units_total = p['units_total'] if p else 0
        units_used = p['units_used'] if p else 0
        left = max(0, units_total - units_used)
        return {'company': a['company'], 'gstin': a['gstin'], 'billing_state': a['billing_state'],
                'invoice_email': a['invoice_email'], 'plan': 'annual' if p else None,
                'starts_at': p['starts_at'] if p else None, 'ends_at': later if p else None,
                'period_ends_at': p['ends_at'] if p else None,
                'price_paise': a['first_price_paise'], 'renew_price_paise': a['first_price_paise'] or None,
                'units_total': units_total, 'units_used': units_used, 'units_left': left, 'leads_left': left / 2,
                'credit_paise': sum(r['paise_left'] for r in cr),
                'credits': [{'paise_left': r['paise_left'], 'expires_at': r['expires_at']} for r in cr],
                'active': bool(p) or bool(cr),
                'details': billed(a),
                'invoice_waiting': bool(self.waiting_orders(c, a['id']))}

    # ---- an account exists before any detail is known: payment comes first, invoice details after (owner, 1 Dec 2026)
    def ensure_account(self, c, uid):
        a = self.account_row(c, uid)
        if a: return a
        now = int(time.time())
        c.execute('INSERT OR IGNORE INTO broker_accounts(user_id,is_internal,created_at,updated_at) VALUES(?,?,?,?)',
                  (uid, int(bool(self.internal(c, uid))), now, now))
        c.commit()
        return self.account_row(c, uid)

    def waiting_orders(self, c, aid):
        """Paid orders whose tax invoice waits for the buyer's details."""
        return c.execute("SELECT o.* FROM broker_orders o LEFT JOIN broker_invoices i ON i.order_id=o.order_id "
                         "WHERE o.account_id=? AND o.status='paid' AND i.id IS NULL ORDER BY o.paid_at, o.order_id", (aid,)).fetchall()

    def issue_waiting(self, aid, fallback_name=None):
        """Issue the invoices that wait for details, with the details on record now. Returns the invoices issued."""
        now, out = int(time.time()), []
        with closing(self.db()) as c:
            c.execute('BEGIN IMMEDIATE')
            a = c.execute('SELECT * FROM broker_accounts WHERE id=?', (aid,)).fetchone()
            if a and (billed(a) or fallback_name):
                buyer = dict(a)
                if not buyer['company']: buyer['company'] = fallback_name
                for o in self.waiting_orders(c, aid):
                    out.append(self._invoice(c, buyer, o, now))
            c.commit()
        for inv in out: self._mail_invoice(a, inv)
        return out

    def issue_overdue(self, days=7, now=None):
        """Daily job: an invoice may not wait for ever. After `days`, issue it with the details on record
        (the buyer's name from login when no company was given)."""
        now = now or int(time.time())
        n = 0
        with closing(self.db()) as c:
            rows = c.execute("SELECT DISTINCT o.account_id, u.name FROM broker_orders o LEFT JOIN broker_invoices i ON i.order_id=o.order_id "
                             "JOIN broker_accounts a ON a.id=o.account_id LEFT JOIN users u ON u.id=a.user_id "
                             "WHERE o.status='paid' AND i.id IS NULL AND o.paid_at<?", (now - days * DAY,)).fetchall()
        for r in rows:
            n += len(self.issue_waiting(r['account_id'], fallback_name=r['name'] or 'Customer'))
        return n

    def save_billing(self, c, uid, b):
        company = str(b.get('company') or '').strip()[:120]
        gstin = re.sub(r'\s', '', str(b.get('gstin') or '')).upper()[:15]
        state = str(b.get('billing_state') or '').strip()
        email = str(b.get('invoice_email') or '').strip()[:200]
        if len(company) < 2: raise HTTPException(400, 'Please enter your company or trade name.')
        if gstin and not gstin_ok(gstin): raise HTTPException(400, 'This GSTIN does not look right. Please check it.')
        if state not in STATES: raise HTTPException(400, 'Please choose your billing state.')
        if gstin and gstin[:2] != state: raise HTTPException(400, f'Your GSTIN is registered in {STATES[gstin[:2]]}. Please choose that state.')
        if not EMAIL_RE.match(email): raise HTTPException(400, 'Please enter an email address for invoices.')
        now = int(time.time())
        a = self.account_row(c, uid)
        if a:
            c.execute('UPDATE broker_accounts SET company=?,gstin=?,billing_state=?,invoice_email=?,updated_at=? WHERE id=?',
                      (company, gstin or None, state, email, now, a['id']))
        else:
            c.execute('INSERT INTO broker_accounts(user_id,company,gstin,billing_state,invoice_email,is_internal,created_at,updated_at) '
                      'VALUES(?,?,?,?,?,?,?,?)', (uid, company, gstin or None, state, email, int(bool(self.internal(c, uid))), now, now))
        c.commit()
        a = self.account_row(c, uid)
        if self.waiting_orders(c, a['id']): self.issue_waiting(a['id'])
        return a

    # ---- orders
    def quote(self, c, a, kind, credit_paise=None, now=None):
        now = now or int(time.time())
        if kind == 'annual':
            last = c.execute('SELECT MAX(ends_at) e FROM broker_periods WHERE account_id=?', (a['id'],)).fetchone()['e']
            renewal = bool(a['first_price_paise'] and last and last > now)
            hold = c.execute('SELECT s.price_paise FROM broker_price_slots s JOIN broker_orders o ON o.order_id=s.order_id WHERE '
                             "s.user_id=? AND s.paid_at IS NULL AND s.released_at IS NULL AND s.reserved_at>? AND o.status='created' "
                             'ORDER BY s.reserved_at DESC LIMIT 1', (a['user_id'], now - HOLD)).fetchone()
            taxable = a['first_price_paise'] if renewal else (hold['price_paise'] if hold else self.ladder(c, now)['price_paise'])
            return {'kind': 'annual', 'taxable_paise': taxable, 'gst_paise': gst(taxable), 'total_paise': taxable + gst(taxable),
                    'renewal': renewal, 'held': bool(hold) and not renewal}
        if kind == 'credit':
            try: credit = int(credit_paise)
            except (TypeError, ValueError): raise HTTPException(400, 'Choose how much credit to add.')
            if credit < MIN_CREDIT: raise HTTPException(400, 'The smallest top-up is ₹5,000 of credit.')
            if credit > MAX_CREDIT: raise HTTPException(400, 'The largest top-up is ₹10,00,000 of credit. Please add the rest in a second payment.')
            if credit % 100: raise HTTPException(400, 'Please choose a whole rupee amount.')
            return {'kind': 'credit', 'taxable_paise': credit, 'gst_paise': gst(credit), 'total_paise': credit + gst(credit), 'renewal': False}
        raise HTTPException(400, 'Unknown plan.')

    def record_order(self, c, a, q, oid, src, now):
        c.execute('INSERT INTO broker_orders(order_id,user_id,account_id,kind,taxable_paise,gst_paise,amount,status,renewal,src,created_at) '
                  'VALUES(?,?,?,?,?,?,?,?,?,?,?)', (oid, a['user_id'], a['id'], q['kind'], q['taxable_paise'], q['gst_paise'],
                                                    q['total_paise'], 'created', int(q['renewal']), src, now))
        if q['kind'] == 'annual' and not q['renewal']:
            # a new order replaces this buyer's older live hold (one slot per buyer)
            c.execute('UPDATE broker_price_slots SET released_at=? WHERE user_id=? AND paid_at IS NULL AND released_at IS NULL', (now, a['user_id']))
            c.execute('INSERT INTO broker_price_slots(order_id,user_id,price_paise,is_internal,reserved_at) VALUES(?,?,?,?,?)',
                      (oid, a['user_id'], q['taxable_paise'], a['is_internal'], now))

    def webhook(self, p):
        """Razorpay webhook entity for an order that is not a tenant payment. True when it was a broker order."""
        oid = p.get('order_id')
        if not oid: return False
        with closing(self.db()) as c: row = c.execute('SELECT * FROM broker_orders WHERE order_id=?', (oid,)).fetchone()
        if not row: return False
        if p.get('status') == 'captured' and p.get('amount') == row['amount'] and p.get('currency') == 'INR':
            self.complete(oid, p.get('id'), 'webhook')
        return True

    def complete(self, oid, pid, via):
        """Idempotent: mark a captured broker order paid and grant its year or credit, with a tax invoice."""
        now = int(time.time())
        with closing(self.db()) as c:
            c.execute('BEGIN IMMEDIATE')
            done = self.settle(c, oid, pid, now)
            if not done:
                c.rollback(); return False
            c.commit()
        self.after_paid(*done, via)
        return True

    def settle(self, c, oid, pid, now):
        """Inside the caller's transaction: mark the order paid, grant its year or credit, issue the invoice when the
        buyer's details are on record. (account, order, invoice), or None when the order is unknown or already paid."""
        o = c.execute('SELECT * FROM broker_orders WHERE order_id=?', (oid,)).fetchone()
        if not o or o['status'] == 'paid': return None
        a = c.execute('SELECT * FROM broker_accounts WHERE id=?', (o['account_id'],)).fetchone()
        c.execute("UPDATE broker_orders SET status='paid',payment_id=?,paid_at=? WHERE order_id=?", (pid, now, oid))
        if o['kind'] == 'annual':
            last = c.execute('SELECT MAX(ends_at) e FROM broker_periods WHERE account_id=?', (a['id'],)).fetchone()['e']
            start = max(now, last or 0)
            c.execute('INSERT INTO broker_periods(account_id,order_id,starts_at,ends_at,units_total,price_paise) VALUES(?,?,?,?,?,?)',
                      (a['id'], oid, start, start + YEAR, UNITS_ANNUAL, o['taxable_paise']))
            c.execute('UPDATE broker_price_slots SET paid_at=?,released_at=NULL WHERE order_id=?', (now, oid))
            if not a['first_price_paise']:
                c.execute('UPDATE broker_accounts SET first_price_paise=? WHERE id=?', (o['taxable_paise'], a['id']))
            c.execute('INSERT INTO broker_ledger(account_id,delta_paise,delta_units,reason,order_id,at) VALUES(?,?,?,?,?,?)',
                      (a['id'], 0, UNITS_ANNUAL, 'annual', oid, now))
        else:
            grant = o['credit_paise'] or o['taxable_paise']   # a payment link grants its credits at Rs 200 each
            cur = c.execute('INSERT INTO broker_credits(account_id,order_id,paise_total,paise_left,expires_at,created_at) VALUES(?,?,?,?,?,?)',
                            (a['id'], oid, grant, grant, now + YEAR, now))
            c.execute('INSERT INTO broker_ledger(account_id,delta_paise,reason,order_id,credit_id,at) VALUES(?,?,?,?,?,?)',
                      (a['id'], grant, 'topup', oid, cur.lastrowid, now))
        inv = self._invoice(c, a, o, now) if billed(a) else None   # else it waits for the buyer's details
        return a, o, inv

    def after_paid(self, a, o, inv, via):
        """PostHog and the sale and invoice emails, after the commit."""
        oid = o['order_id']
        props = {**PRODUCT, 'order_id': oid, 'kind': o['kind'], 'value': o['taxable_paise'] / 100, 'gst': o['gst_paise'] / 100,
                 'total': o['amount'] / 100, 'currency': 'INR', 'via': via, 'renewal': bool(o['renewal']), 'invoice': inv['number'] if inv else None}
        if o['credits']: props.update(credits=o['credits'], credit_value=(o['credit_paise'] or 0) / 100)
        self.ph('broker_paid' if o['kind'] == 'annual' else 'broker_credit_topup', o['user_id'], props,
                {'broker': True, 'broker_company': a['company']})
        self._mail_paid(a, o, inv)

    def _invoice(self, c, a, o, now):
        fy = fy_of(now)
        seq = (c.execute('SELECT MAX(seq) FROM broker_invoices WHERE fy=?', (fy,)).fetchone()[0] or 0) + 1
        number = f'HFB/{fy}/{seq:04d}'
        s = self.seller()
        buyer_state = (a['gstin'] or '')[:2] or a['billing_state'] or s['state_code']   # no state given: the supplier's
        intra = buyer_state == s['state_code']
        tax = o['gst_paise']
        cg = tax // 2 if intra else 0
        data = {'number': number, 'date': ist(now), 'seller': s, 'order_id': o['order_id'],
                'buyer': {'name': a['company'], 'gstin': a['gstin'], 'state_code': buyer_state,
                          'state': STATES.get(buyer_state, ''), 'email': a['invoice_email']},
                'place_of_supply': f"{STATES.get(buyer_state, '')} ({buyer_state})",
                'item': ('HiFlatmate for Brokers: annual plan, 365 days, 250 leads' + (' (renewal)' if o['renewal'] else ''))
                        if o['kind'] == 'annual' else
                        (f"HiFlatmate for Brokers: prepaid lead credit, {o['credits']:,} credits for "
                         f"{rupees(o['taxable_paise'])}, valid 365 days") if o['credits'] else
                        'HiFlatmate for Brokers: prepaid lead credit, valid 365 days',
                'sac': s['sac'], 'taxable_paise': o['taxable_paise'],
                'cgst_paise': cg, 'sgst_paise': tax - cg if intra else 0, 'igst_paise': 0 if intra else tax,
                'total_paise': o['amount'], 'payment_id': o['payment_id']}
        c.execute('INSERT INTO broker_invoices(number,fy,seq,account_id,order_id,data,at) VALUES(?,?,?,?,?,?,?)',
                  (number, fy, seq, a['id'], o['order_id'], json.dumps(data), now))
        return data

    def invoice_html(self, d):
        s, b = d['seller'], d['buyer']
        rows = [('Taxable value', d['taxable_paise'])]
        if d['igst_paise']: rows.append((f'IGST {GST_RATE}%', d['igst_paise']))
        else: rows += [(f'CGST {GST_RATE // 2}%', d['cgst_paise']), (f'SGST {GST_RATE // 2}%', d['sgst_paise'])]
        rows.append(('Total', d['total_paise']))
        trs = ''.join(f'<tr><td>{escape(k)}</td><td class="r">{escape(rupees(v))}</td></tr>' for k, v in rows)
        return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Tax invoice {escape(d['number'])}</title>
<style>body{{font:15px/1.5 Figtree,Arial,sans-serif;color:#1d2340;max-width:760px;margin:24px auto;padding:0 16px}}
h1{{font-size:22px;margin:0 0 4px}}table{{width:100%;border-collapse:collapse;margin:12px 0}}td,th{{border:1px solid #d9dbe6;padding:8px;text-align:left;vertical-align:top}}
.r{{text-align:right}}.grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}.muted{{color:#5b6078;font-size:13px}}
@media(max-width:600px){{.grid{{grid-template-columns:1fr}}}}@media print{{.np{{display:none}}}}</style></head><body>
<h1>Tax invoice</h1><p class="muted">Invoice {escape(d['number'])} · {escape(d['date'])} · Order {escape(d['order_id'])}</p>
<div class="grid"><div><b>Seller</b><br>{escape(s['name'])}<br>{escape(s['address'])}<br>GSTIN {escape(s['gstin'])}<br>{escape(s['email'])}</div>
<div><b>Billed to</b><br>{escape(b['name'] or '')}<br>{('GSTIN ' + escape(b['gstin']) + '<br>') if b.get('gstin') else ''}State: {escape(b['state'])} ({escape(b['state_code'] or '')})<br>{escape(b['email'] or '')}</div></div>
<p>Place of supply: {escape(d['place_of_supply'])}</p>
<table><tr><th>Description</th><th>SAC</th><th class="r">Amount</th></tr>
<tr><td>{escape(d['item'])}</td><td>{escape(d['sac'])}</td><td class="r">{escape(rupees(d['taxable_paise']))}</td></tr></table>
<table>{trs}</table><p class="muted">Paid online{(' (payment ' + escape(d['payment_id']) + ')') if d.get('payment_id') else ''}. This is a computer-generated invoice.</p>
<p class="np"><button onclick="print()">Print or save as PDF</button></p></body></html>'''

    def _mail_paid(self, a, o, inv):
        what = 'annual plan' if o['kind'] == 'annual' else (f"{o['credits']:,} credits (payment link)" if o['credits'] else 'lead credit')
        name = a['company'] or f"account {a['id']}"
        note = f"Invoice {inv['number']}." if inv else 'Invoice waits for the buyer to add invoice details (issued automatically after 7 days).'
        self._send_bg([('support@hiflatmate.com', f"Broker sale: {what} {rupees(o['amount'])} ({name})",
                        f"{name} paid {rupees(o['amount'])} for the {what}. {note} Order {o['order_id']}.\n")])
        if inv: self._mail_invoice(a, inv, o)

    def _mail_invoice(self, a, inv, o=None):
        if not a['invoice_email']: return
        url = f"{self.site}/api/broker/invoice/{inv['number'].replace('/', '_')}"
        text = (f"Thank you for your payment to HiFlatmate for Brokers.\n\n"
                f"Amount paid: {rupees(inv['total_paise'])} ({rupees(inv['taxable_paise'])} + GST "
                f"{rupees(inv['total_paise'] - inv['taxable_paise'])}).\n"
                f"Tax invoice {inv['number']}: {url} (log in to open it).\n\nYour dashboard: {self.site}/brokers/app/\n\n"
                'Questions: reply to this email or write to support@hiflatmate.com.\n')
        self._send_bg([(a['invoice_email'], f"HiFlatmate for Brokers: tax invoice {inv['number']}", text)])

    def _send_bg(self, mails):
        def go():
            for to, subj, body in mails:
                try: self.send_mail(to, subj, '<pre style="font:14px/1.5 Arial,sans-serif;white-space:pre-wrap">' + escape(body) + '</pre>', body)
                except Exception as e: print('broker mail failed', type(e).__name__, e)
        threading.Thread(target=go, daemon=True).start()

    # ---- leads
    def can_use(self, c, a, now=None):
        s = self.summary(c, a, now)
        return bool(s and s['active'])

    def _public(self, p, opened=False):
        return {**p, 'opened': bool(opened)}

    def lead_data(self, p, lead_row):
        d = (self.locked() or {}).get(p.get('sid')) or {}
        people = [{k: v for k, v in (x or {}).items() if k in ('name', 'phone', 'role')} for x in (d.get('people') or [])]
        maps = d.get('maps') or []
        return {**p, 'opened': True,
                'contacts': {'people': people, 'phones': d.get('phones') or [], 'whatsapp': d.get('whatsapp') or [],
                             'emails': d.get('emails') or [], 'links': d.get('links') or [], 'forms': d.get('forms') or []},
                'text': d.get('text') or '', 'society': d.get('society') or p.get('soc'),
                'location': {'maps': maps[0]} if maps else None, 'post_url': d.get('link') or None,
                'opened_at': lead_row['at'], 'units': lead_row['units'], 'paise': lead_row['paise']}

    def spend(self, c, a, pid, via, now=None):
        """Charge one place once. Caller holds BEGIN IMMEDIATE. Returns (lead_row, new: bool) or raises HTTPException."""
        now = now or int(time.time())
        old = c.execute('SELECT * FROM broker_leads WHERE account_id=? AND place_id=?', (a['id'], pid)).fetchone()
        if old: return old, False
        p = self.place(pid)
        if not p: raise HTTPException(404, 'Unknown place.')
        if p.get('status') != 'live': raise HTTPException(409, 'This place is closed or under review, so it cannot be opened.')
        units = 2 if p.get('has_phone') else 1
        per = self.period(c, a['id'], now)
        paise, credit_rows = 0, []
        if per and per['units_total'] - per['units_used'] >= units:
            c.execute('UPDATE broker_periods SET units_used=units_used+? WHERE id=?', (units, per['id']))
            source = ('period', per['id'])
        else:
            paise = LEAD_PAISE[units]
            need = paise
            for cr in self.credits(c, a['id'], now):
                take = min(need, cr['paise_left'])
                credit_rows.append((cr['id'], take)); need -= take
                if not need: break
            if need:
                raise HTTPException(402, 'No leads or credit left. Add credit to open more places.')
            for cid, take in credit_rows:
                c.execute('UPDATE broker_credits SET paise_left=paise_left-? WHERE id=?', (take, cid))
            source = ('credit', None)
        cur = c.execute('INSERT INTO broker_leads(account_id,place_id,sid,has_phone,units,paise,via,at) VALUES(?,?,?,?,?,?,?,?)',
                        (a['id'], pid, p.get('sid'), int(bool(p.get('has_phone'))), units if source[0] == 'period' else 0, paise, via, now))
        lid = cur.lastrowid
        if source[0] == 'period':
            c.execute('INSERT INTO broker_ledger(account_id,delta_paise,delta_units,reason,lead_id,period_id,at) VALUES(?,?,?,?,?,?,?)',
                      (a['id'], 0, -units, 'lead', lid, source[1], now))
        for cid, take in credit_rows:
            c.execute('INSERT INTO broker_ledger(account_id,delta_paise,reason,lead_id,credit_id,at) VALUES(?,?,?,?,?,?)',
                      (a['id'], -take, 'lead', lid, cid, now))
        return c.execute('SELECT * FROM broker_leads WHERE id=?', (lid,)).fetchone(), True

    def open_place(self, uid, pid, via):
        with closing(self.db()) as c:
            c.execute('BEGIN IMMEDIATE')
            a = self.account_row(c, uid)
            if not a or not self.can_use(c, a):
                c.rollback(); raise HTTPException(402, 'Buy the annual plan or add credit to open places.')
            try:
                row, new = self.spend(c, a, pid, via)
            except HTTPException as e:
                c.rollback()
                if e.status_code == 402: self.ph('broker_leads_exhausted', uid, {**PRODUCT, 'place_id': pid, 'via': via})
                raise
            c.commit()
            s = self.summary(c, a)
        p = self.place(pid) or {}
        if new:
            self.ph('broker_lead_opened', uid, {**PRODUCT, 'place_id': pid, 'has_phone': bool(row['has_phone']), 'units': row['units'],
                                                'paise': row['paise'], 'via': via, 'kind': p.get('kind'), 'area': p.get('area')})
        return self.lead_data(p, row), new, s

    # ---- search
    def filters(self, raw):
        f = {}
        g = raw.get if hasattr(raw, 'get') else (lambda k, d=None: d)
        area = raw.getlist('area') if hasattr(raw, 'getlist') else raw.get('area')
        if isinstance(area, str): area = [area]
        if area: f['area'] = [str(x)[:80] for x in area if x][:30]
        for k in ('kind', 'furn', 'status', 'q'):
            v = g(k)
            if v not in (None, ''): f[k] = str(v)[:120]
        for k in ('bhk', 'rent_min', 'rent_max', 'min_days', 'max_days'):
            v = g(k)
            if v not in (None, ''):
                try: f[k] = int(float(v))
                except (TypeError, ValueError): raise HTTPException(400, f'Bad value for {k}.')
        for k in ('has_phone', 'reposted'):
            v = g(k)
            if v not in (None, ''): f[k] = str(v).lower() in ('1', 'true', 'yes')
        if f.get('status') not in (None, 'live', 'closed', 'all'): raise HTTPException(400, 'status must be live, closed or all.')
        return f

    def match(self, p, f):
        st = f.get('status', 'live')
        if st != 'all' and p.get('status') != st: return False
        if p.get('status') == 'held' and st != 'all': return False
        if f.get('area') and p.get('area') not in f['area']: return False
        if f.get('kind') and p.get('kind') != f['kind']: return False
        if f.get('furn') and p.get('furn') != f['furn']: return False
        if 'bhk' in f and p.get('bhk') != f['bhk']: return False
        rent = p.get('rent')
        if 'rent_min' in f and (rent is None or rent < f['rent_min']): return False
        if 'rent_max' in f and (rent is None or rent > f['rent_max']): return False
        days = p.get('days_on_market')
        if 'min_days' in f and (days is None or days < f['min_days']): return False
        if 'max_days' in f and (days is None or days > f['max_days']): return False
        if 'has_phone' in f and bool(p.get('has_phone')) != f['has_phone']: return False
        if f.get('reposted') and (p.get('reposts') or 1) < 2: return False
        if f.get('q'):
            hay = ' '.join(str(p.get(k) or '') for k in ('title', 'summary', 'soc', 'area', 'kind')).lower()
            if not all(w in hay for w in f['q'].lower().split()): return False
        return True

    def search(self, f):
        places = [p for p in (self.feed().get('places') or {}).values() if self.match(p, f)]
        places.sort(key=lambda p: (p.get('posted') or '', p.get('place_id') or ''), reverse=True)
        return places

    def opened_ids(self, c, aid):
        return {r[0] for r in c.execute('SELECT place_id FROM broker_leads WHERE account_id=?', (aid,))}

    # ---- export
    def export_plan(self, c, a, places, contacts):
        opened = self.opened_ids(c, a['id'])
        new = [p for p in places if contacts and p.get('place_id') not in opened and p.get('status') == 'live']
        withp = sum(1 for p in new if p.get('has_phone'))
        units = withp * 2 + (len(new) - withp)
        per = self.period(c, a['id'])
        units_left = (per['units_total'] - per['units_used']) if per else 0
        credit = sum(r['paise_left'] for r in self.credits(c, a['id']))
        # the same order as spend(): units while they last, then credit
        u_left, paise = units_left, 0
        for p in new:
            u = 2 if p.get('has_phone') else 1
            if u_left >= u: u_left -= u
            else: paise += LEAD_PAISE[u]
        return {'rows': len(places), 'new_leads': len(new), 'with_phone': withp, 'without_phone': len(new) - withp,
                'units': units, 'paise': paise, 'units_left_after': u_left, 'credit_left_after': credit - paise,
                'ok': paise <= credit, 'closed_rows': sum(1 for p in places if p.get('status') != 'live')}, new

    def xlsx(self, rows, footer):
        """A small .xlsx (inline strings) with no extra library."""
        def col(i):
            s = ''
            i += 1
            while i: i, r = divmod(i - 1, 26); s = chr(65 + r) + s
            return s
        def cell(r, i, v):
            ref = f'{col(i)}{r}'
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return f'<c r="{ref}"><v>{v}</v></c>'
            v = '' if v is None else str(v)
            v = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', ' ', v)[:32000]
            return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{xesc(v)}</t></is></c>'
        lines = []
        for r, row in enumerate(rows + [[], [footer]], start=1):
            lines.append(f'<row r="{r}">' + ''.join(cell(r, i, v) for i, v in enumerate(row)) + '</row>')
        sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                 '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
                 '<sheetData>' + ''.join(lines) + '</sheetData></worksheet>')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
            z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
            z.writestr('docProps/core.xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>HiFlatmate for Brokers export</dc:title><dc:description>' + xesc(footer) + '</dc:description><dc:creator>HiFlatmate</dc:creator></cp:coreProperties>')
            z.writestr('xl/workbook.xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Places" sheetId="1" r:id="rId1"/></sheets></workbook>')
            z.writestr('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
            z.writestr('xl/worksheets/sheet1.xml', sheet)
        return buf.getvalue()

    HEAD_PUBLIC = ['Place ID', 'Status', 'Closed', 'Kind', 'Area', 'Society', 'BHK', 'Rent', 'Deposit', 'Furnishing', 'For',
                   'Move-in', 'Posted', 'First posted', 'Days on market', 'Posts', 'Rent change', 'Phone', 'HiFlatmate page']
    HEAD_PRIVATE = ['Names', 'Phone numbers', 'WhatsApp', 'Email', 'Other contact', 'Post link', 'Map', 'Full post']

    def export_rows(self, places, leads, contacts):
        head = self.HEAD_PUBLIC + (self.HEAD_PRIVATE if contacts else [])
        rows = [head]
        for p in places:
            cl = p.get('closed') or {}
            r = [p.get('place_id'), p.get('status'), (cl.get('reason') or '') + (f" {cl.get('at')}" if cl.get('at') else ''),
                 p.get('kind'), p.get('area'), p.get('soc'), p.get('bhk'), p.get('rent'), p.get('deposit'), p.get('furn'),
                 p.get('for'), p.get('avail'), p.get('posted'), p.get('first_posted'), p.get('days_on_market'),
                 p.get('reposts'), p.get('rent_change'), 'yes' if p.get('has_phone') else 'no',
                 (self.site + p['url']) if p.get('url') else '']
            if contacts:
                d = leads.get(p.get('place_id'))
                if d:
                    ct = d['contacts']
                    r += [', '.join(x.get('name') or '' for x in ct['people'] if x.get('name')),
                          ', '.join(ct['phones'] or [x.get('phone') for x in ct['people'] if x.get('phone')]),
                          ', '.join(ct['whatsapp']), ', '.join(ct['emails']), ', '.join(ct['links'] + ct['forms']),
                          d.get('post_url') or '', (d.get('location') or {}).get('maps') or '', d.get('text') or '']
                else:
                    r += ['', '', '', '', '', '', '', '(closed: not opened)']
            rows.append(r)
        return rows

    def footer(self, a, ts):
        who = a['company'] or 'HiFlatmate for Brokers'
        return f"Licensed to {who} (account {a['id']}) on {ist(ts, '%d %b %Y %H:%M')} IST. For your own work only."

    def export(self, uid, places, contacts, filters):
        return self.export_sheet(uid, places, contacts, filters)[0]

    def export_sheet(self, uid, places, contacts, filters, via='export'):
        """Build the Excel and return its recorded charges."""
        now = int(time.time())
        with closing(self.db()) as c:
            c.execute('BEGIN IMMEDIATE')
            a = self.account_row(c, uid)
            if not a or not self.can_use(c, a):
                c.rollback(); raise HTTPException(402, 'Buy the annual plan or add credit to export places.')
            plan, new = self.export_plan(c, a, places, contacts)
            if contacts and not plan['ok']:
                c.rollback(); raise HTTPException(402, 'Not enough leads or credit for this export. Add credit or export fewer places.')
            charged = []
            if contacts:
                for p in new:
                    row, fresh = self.spend(c, a, p['place_id'], via, now)
                    if fresh: charged.append(row)
            c.execute('INSERT INTO broker_exports(account_id,filters,rows,new_leads,units,paise,contacts,at) VALUES(?,?,?,?,?,?,?,?)',
                      (a['id'], json.dumps(filters)[:2000], len(places), len(charged), sum(r['units'] for r in charged),
                       sum(r['paise'] for r in charged), int(contacts), now))
            c.commit()
            leads = {}
            if contacts:
                for r in c.execute('SELECT * FROM broker_leads WHERE account_id=?', (a['id'],)).fetchall():
                    if any(p.get('place_id') == r['place_id'] for p in places):
                        leads[r['place_id']] = self.lead_data(self.place(r['place_id']) or {}, r)
        data = self.xlsx(self.export_rows(places, leads, contacts), self.footer(a, now))
        cost = {'rows': len(places), 'new_leads': len(charged), 'units': sum(r['units'] for r in charged),
                'paise': sum(r['paise'] for r in charged)}
        self.ph('broker_export' if via == 'export' else 'broker_owner_send', uid, {**PRODUCT, **cost, 'contacts': contacts})
        return data, cost

    # ---- API keys
    def new_key(self, c, a):
        raw = 'hfk_' + secrets.token_hex(20)
        now = int(time.time())
        cur = c.execute('INSERT INTO broker_keys(account_id,prefix,key_hash,created_at) VALUES(?,?,?,?)',
                        (a['id'], raw[:12], hashlib.sha256(raw.encode()).hexdigest(), now))
        c.commit()
        return {'key': raw, 'id': cur.lastrowid, 'prefix': raw[:12]}

    def key_account(self, raw):
        if not raw or not raw.startswith('hfk_'): return None
        h = hashlib.sha256(raw.encode()).hexdigest()
        with closing(self.db()) as c:
            k = c.execute('SELECT * FROM broker_keys WHERE key_hash=? AND revoked_at IS NULL', (h,)).fetchone()
            if not k: return None
            a = c.execute('SELECT * FROM broker_accounts WHERE id=?', (k['account_id'],)).fetchone()
            c.execute('UPDATE broker_keys SET last_used_at=? WHERE id=?', (int(time.time()), k['id'])); c.commit()
        return (dict(k), dict(a)) if a else None

    # ---- daily email
    def digest(self, now=None, send=None, dry=False):
        """One email a day per account with new live places matching its 'Email me daily' searches. Public facts only."""
        now = now or int(time.time())
        send = send or self.send_mail
        places = [p for p in (self.feed().get('places') or {}).values() if p.get('status') == 'live']
        sent = 0
        with closing(self.db()) as c:
            accounts = c.execute('SELECT * FROM broker_accounts').fetchall()
            for a in accounts:
                if not self.can_use(c, a, now) or not a['invoice_email']: continue
                searches = c.execute('SELECT * FROM broker_searches WHERE account_id=? AND email_daily=1', (a['id'],)).fetchall()
                if not searches: continue
                seen = {r[0] for r in c.execute('SELECT place_id FROM broker_digest_sent WHERE account_id=?', (a['id'],))}
                since = (dt.datetime.fromtimestamp(now - 2 * DAY, IST)).strftime('%Y-%m-%dT%H:%M')
                hits = {}
                for s in searches:
                    f = json.loads(s['filters'] or '{}'); f['status'] = 'live'
                    for p in places:
                        if p['place_id'] in seen or (p.get('posted') or '') < since: continue
                        if self.match(p, f): hits.setdefault(p['place_id'], (p, s['name'] or 'Your search'))
                if not hits: continue
                items = sorted(hits.values(), key=lambda x: x[0].get('posted') or '', reverse=True)[:40]
                subject, html, text = self.digest_mail(a, items, len(hits))
                if dry: print(a['id'], subject); continue
                try:
                    if not send(a['invoice_email'], subject, html, text): continue
                except Exception as e:
                    print('digest failed', a['id'], type(e).__name__, e); continue
                c.executemany('INSERT OR IGNORE INTO broker_digest_sent VALUES(?,?,?)', [(a['id'], pid, now) for pid in hits])
                c.commit(); sent += 1
                self.ph('broker_digest_sent', a['user_id'], {**PRODUCT, 'places': len(hits)})
        return sent

    def digest_mail(self, a, items, total):
        app = f'{self.site}/brokers/app/'
        def line(p):
            bits = [p.get('kind'), p.get('area'), (f"{p['bhk']} BHK" if p.get('bhk') else None),
                    (rupees(p['rent'] * 100) + ' rent') if p.get('rent') else None,
                    ('Reposted ' + str(p['reposts']) + '×') if (p.get('reposts') or 1) > 1 else None,
                    'Phone: yes' if p.get('has_phone') else 'Phone: no']
            return ' · '.join(str(b) for b in bits if b)
        subject = f"{total} new place{'s' if total != 1 else ''} for your searches"
        text = f'New places that match your saved searches:\n\n' + '\n'.join(
            f"- {line(p)} ({name})\n  {app}#place={p['place_id']}" for p, name in items) + \
            f'\n\nOpen your dashboard: {app}\nStop these emails: turn off "Email me daily" on a saved search.\n'
        rows = ''.join(f'<tr><td style="padding:8px 0;border-bottom:1px solid #eee"><a href="{escape(app)}#place={escape(p["place_id"])}" '
                       f'style="color:#1d2340;font-weight:700">{escape(p.get("title") or line(p))}</a><br>'
                       f'<span style="color:#5b6078;font-size:13px">{escape(line(p))} · {escape(name)}</span></td></tr>' for p, name in items)
        html = (f'<div style="font:15px/1.5 Arial,sans-serif;color:#1d2340;max-width:600px">'
                f'<p>New places that match your saved searches ({total}):</p><table style="width:100%;border-collapse:collapse">{rows}</table>'
                f'<p><a href="{escape(app)}" style="display:inline-block;background:#1d2340;color:#fff;padding:10px 16px;border-radius:8px;'
                f'text-decoration:none;font-weight:700">Open your dashboard</a></p>'
                '<p style="color:#777;font-size:12px">Stop these emails: turn off "Email me daily" on a saved search.</p></div>')
        return subject, html, text


# ---------------------------------------------------------------- web routes
def register(app, b: Broker, user, limit, ip, src_of):
    H = {'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex, nofollow'}

    def J(data, status=200): return JSONResponse(data, status_code=status, headers=H)

    def me_or_401(req):
        u = user(req)
        if not u: raise HTTPException(401, 'Please log in first.')
        return u

    def trim_sessions(c, uid):
        rows = c.execute('SELECT token FROM sessions WHERE user_id=? AND expires_at>? ORDER BY created_at DESC', (uid, int(time.time()))).fetchall()
        for r in rows[SESSIONS:]: c.execute('DELETE FROM sessions WHERE token=?', (r['token'],))
        if len(rows) > SESSIONS: c.commit()

    def active_account(req, need_active=True):
        u = me_or_401(req)
        with closing(b.db()) as c:
            a = b.account_row(c, u['id'])
            if not a:
                if need_active: raise HTTPException(402, 'Buy the annual plan or add credit first.')
                a = b.ensure_account(c, u['id'])   # logged in is enough to browse and save searches (owner, 1 Dec 2026)
            if need_active and not b.can_use(c, a): raise HTTPException(402, 'Your plan and credit have ended. Renew or add credit.')
            if b.period(c, a['id']): trim_sessions(c, u['id'])
        return u, dict(a)

    @app.exception_handler(HTTPException)
    async def _broker_errors(req: Request, exc: HTTPException):
        # Keep the existing {"detail": ...} shape; broker and v1 paths also get a machine-readable "need".
        body = {'detail': exc.detail}
        if req.url.path.startswith(('/api/broker/', '/api/v1/')):
            body['need'] = {401: 'login', 402: 'leads', 404: 'not_found', 409: 'closed', 429: 'rate_limit'}.get(exc.status_code, 'error')
        return JSONResponse(body, status_code=exc.status_code, headers=getattr(exc, 'headers', None))

    @app.get('/api/broker/price')
    async def broker_price():
        await b.release_stale()
        with closing(b.db()) as c: d = b.ladder(c)
        return JSONResponse(d, headers={'Cache-Control': 'public, max-age=30'})

    @app.get('/api/broker/options')
    def broker_options():
        places = (b.feed().get('places') or {}).values()
        areas = sorted({p.get('area') for p in places if p.get('area')})
        kinds = sorted({p.get('kind') for p in places if p.get('kind')})
        furn = sorted({p.get('furn') for p in places if p.get('furn')})
        return J({'areas': areas, 'kinds': kinds, 'furn': furn, 'states': [{'code': k, 'name': v} for k, v in sorted(STATES.items(), key=lambda x: x[1])],
                  'proof': b.feed().get('proof') or {}, 'built': b.feed().get('built')})

    @app.get('/api/broker/me')
    def broker_me(req: Request):
        u = user(req)
        if not u: return J({'need': 'login'}, 401)
        if b.claim:
            try: b.claim(u)   # a paid payment link for this verified phone or email: its credits go to this account now
            except Exception as e: print('broker payment link claim failed', type(e).__name__, e)
        with closing(b.db()) as c:
            a = b.account_row(c, u['id'])
            inv = c.execute('SELECT number,at,data FROM broker_invoices WHERE account_id=? ORDER BY at DESC', (a['id'],)).fetchall() if a else []
            keys = c.execute('SELECT id,prefix,created_at,last_used_at,revoked_at FROM broker_keys WHERE account_id=? ORDER BY id DESC', (a['id'],)).fetchall() if a else []
            s = b.summary(c, a)
            if a and b.period(c, a['id']): trim_sessions(c, u['id'])
            paid = c.execute("SELECT o.order_id,o.kind,o.taxable_paise,o.gst_paise,o.amount,o.paid_at,i.number FROM broker_orders o "
                             "LEFT JOIN broker_invoices i ON i.order_id=o.order_id WHERE o.account_id=? AND o.status='paid' "
                             "ORDER BY o.paid_at DESC", (a['id'],)).fetchall() if a else []
            leads = c.execute('SELECT COUNT(*) FROM broker_leads WHERE account_id=?', (a['id'],)).fetchone()[0] if a else 0
        return J({'user': {'id': u['id'], 'phone': u.get('phone'), 'name': u.get('name'), 'email': u.get('email')},
                  'account': s, 'leads_opened': leads,
                  'payments': [{'kind': r['kind'], 'taxable_paise': r['taxable_paise'], 'gst_paise': r['gst_paise'],
                                'total_paise': r['amount'], 'paid_at': r['paid_at'], 'invoice': r['number'],
                                'invoice_url': '/api/broker/invoice/' + r['number'].replace('/', '_') if r['number'] else None}
                               for r in paid],
                  'invoices': [{'number': r['number'], 'at': r['at'], 'total_paise': json.loads(r['data'])['total_paise'],
                                'url': '/api/broker/invoice/' + r['number'].replace('/', '_')} for r in inv],
                  'keys': [dict(r) for r in keys]})

    @app.post('/api/broker/billing')
    async def broker_billing(req: Request):
        u = me_or_401(req); limit('broker-billing:' + str(u['id']), 20, 3600)
        body = await req.json()
        with closing(b.db()) as c:
            a = b.save_billing(c, u['id'], body)
            s = b.summary(c, a)
        b.ph('broker_billing_saved', u['id'], {**PRODUCT, 'has_gstin': bool(a['gstin']), 'state': a['billing_state']})
        return J({'account': s})

    @app.post('/api/broker/pay/order')
    async def broker_pay_order(req: Request):
        u = me_or_401(req); limit('broker-pay:' + str(u['id']), 20, 3600)
        body = await req.json()
        kind = body.get('kind')
        await b.release_stale()
        if not b.E('RAZORPAY_KEY_ID'): raise HTTPException(503, 'Payments open very soon. Please check back in a little while.')
        with closing(b.db()) as c:
            a = b.ensure_account(c, u['id'])   # payment first; invoice details are asked after it
            pending = c.execute("SELECT order_id FROM broker_orders WHERE user_id=? AND status='created' AND created_at>?",
                                (u['id'], int(time.time()) - HOLD)).fetchall()
        for p in pending:
            state = await b.provider_state(p['order_id'])
            if state in ('pending', 'unknown'): raise HTTPException(409, 'Your previous payment is still being checked. Please wait a minute and refresh.')
            if state == 'paid': raise HTTPException(409, 'Your previous payment went through. Please refresh the page.')
        now = int(time.time())
        with closing(b.db()) as c:
            c.execute('BEGIN IMMEDIATE')
            a = b.account_row(c, u['id'])
            q = b.quote(c, a, kind, body.get('credit_paise'), now)
            c.rollback()
        async with httpx.AsyncClient(timeout=15) as h:
            r = await h.post('https://api.razorpay.com/v1/orders', auth=b.rz_auth(), json={
                'amount': q['total_paise'], 'currency': 'INR', 'receipt': f"hfb-{u['id']}-{now}",
                'notes': {'site': 'hiflatmate.com', 'product': 'broker', 'kind': q['kind'], 'user_id': str(u['id']),
                          'taxable_paise': str(q['taxable_paise']), 'gst_paise': str(q['gst_paise'])}})
        if r.status_code != 200: raise HTTPException(502, 'Payment could not start. Please try again.')
        o = r.json()
        with closing(b.db()) as c:
            c.execute('BEGIN IMMEDIATE')
            a = b.account_row(c, u['id'])
            q2 = b.quote(c, a, kind, body.get('credit_paise'), now)
            if q2['total_paise'] != q['total_paise']:
                c.rollback(); raise HTTPException(409, 'The price changed a moment ago. Please refresh and try again.')
            b.record_order(c, a, q, o['id'], src_of(req), now)
            c.commit()
        label = ('Annual plan' + (' renewal' if q['renewal'] else '')) if q['kind'] == 'annual' else f"Lead credit {rupees(q['taxable_paise'])}"
        b.ph('broker_order_created', u['id'], {**PRODUCT, 'order_id': o['id'], 'kind': q['kind'], 'value': q['taxable_paise'] / 100,
                                               'total': q['total_paise'] / 100, 'renewal': q['renewal']})
        # Owner, 13 Dec 2026 ("stop it, if its not a required field"): the broker's phone number is not sent to Razorpay.
        # Prefill is optional; when a payment method needs a number, Razorpay's own form asks the broker for it.
        return J({'order_id': o['id'], 'key_id': b.E('RAZORPAY_KEY_ID'), 'amount': q['total_paise'], 'currency': 'INR',
                  'description': 'HiFlatmate for Brokers: ' + label,
                  'prefill': {'email': a['invoice_email'] or u.get('email') or '', 'name': a['company'] or u.get('name') or ''},
                  'breakdown': {'taxable_paise': q['taxable_paise'], 'gst_paise': q['gst_paise'], 'total_paise': q['total_paise']}})

    @app.post('/api/broker/pay/verify')
    async def broker_pay_verify(req: Request):
        u = me_or_401(req); body = await req.json()
        oid, pid, sig = body.get('razorpay_order_id', ''), body.get('razorpay_payment_id', ''), body.get('razorpay_signature', '')
        good = hmac.new(b.E('RAZORPAY_KEY_SECRET').encode(), f'{oid}|{pid}'.encode(), 'sha256').hexdigest()
        if not hmac.compare_digest(good, sig): raise HTTPException(400, 'We could not confirm this payment. If money left your account, write to us.')
        with closing(b.db()) as c: row = c.execute('SELECT * FROM broker_orders WHERE order_id=? AND user_id=?', (oid, u['id'])).fetchone()
        if not row: raise HTTPException(404, 'Order not found.')
        if row['status'] != 'paid':
            async with httpx.AsyncClient(timeout=15) as h:
                resp = await h.get(f'https://api.razorpay.com/v1/payments/{pid}', auth=b.rz_auth())
                p = resp.json() if resp.status_code == 200 else {}
                same = p.get('order_id') == oid and p.get('amount') == row['amount'] and p.get('currency') == 'INR'
                if same and p.get('status') == 'authorized':
                    cp = await h.post(f'https://api.razorpay.com/v1/payments/{pid}/capture', auth=b.rz_auth(), json={'amount': row['amount'], 'currency': 'INR'})
                    if cp.status_code == 200: p = cp.json()
            if p.get('order_id') != oid or p.get('amount') != row['amount'] or p.get('currency') != 'INR' or p.get('status') != 'captured':
                raise HTTPException(400, 'We could not confirm this payment. If money left your account, write to us.')
            b.complete(oid, pid, 'verify')
        with closing(b.db()) as c: s = b.summary(c, b.account_row(c, u['id']))
        return J({'ok': True, 'account': s})

    @app.get('/api/broker/pay/status/{oid}')
    async def broker_pay_status(oid: str, req: Request):
        u = me_or_401(req); limit('broker-status:' + str(u['id']), 60, 600)
        with closing(b.db()) as c: row = c.execute('SELECT status FROM broker_orders WHERE order_id=? AND user_id=?', (oid, u['id'])).fetchone()
        if not row: raise HTTPException(404, 'Order not found.')
        state = 'paid' if row['status'] == 'paid' else await b.provider_state(oid)
        with closing(b.db()) as c: s = b.summary(c, b.account_row(c, u['id']))
        return J({'status': state, 'account': s})

    @app.get('/api/broker/places')
    def broker_places(req: Request, cursor: int = 0):
        u, a = active_account(req, need_active=False)   # browsing and filters are free after login; contacts are paid
        limit('broker-list:' + str(u['id']), 240, 600)
        f = b.filters(req.query_params)
        try: n = max(1, min(100, int(req.query_params.get('limit') or 50)))
        except ValueError: n = 50
        rows = b.search(f)
        with closing(b.db()) as c: opened = b.opened_ids(c, a['id'])
        page = rows[cursor:cursor + n]
        return J({'places': [b._public(p, p['place_id'] in opened) for p in page],
                  'next_cursor': cursor + n if cursor + n < len(rows) else None, 'total': len(rows)})

    @app.post('/api/broker/open')
    async def broker_open(req: Request):
        u, a = active_account(req, need_active=False)
        limit('broker-open:' + str(u['id']), 120, 600)
        body = await req.json()
        lead, new, s = b.open_place(u['id'], str(body.get('place_id') or ''), 'dashboard')
        return J({'lead': lead, 'units': lead['units'] if new else 0, 'paise': lead['paise'] if new else 0, 'new': new, 'account': s})

    @app.get('/api/broker/lead/{pid}')
    def broker_lead(pid: str, req: Request):
        u, a = active_account(req, need_active=False)
        with closing(b.db()) as c: row = c.execute('SELECT * FROM broker_leads WHERE account_id=? AND place_id=?', (a['id'], pid)).fetchone()
        if not row: raise HTTPException(404, 'Not opened yet.')
        return J({'lead': b.lead_data(b.place(pid) or {'place_id': pid}, row)})

    @app.get('/api/broker/leads')
    def broker_leads(req: Request, cursor: int = 0):
        """Contacts this account opened, newest first. A logged-in account always sees its own leads (they stay free to reopen)."""
        u, a = active_account(req, need_active=False)
        limit('broker-leads:' + str(u['id']), 120, 600)
        cursor = max(0, cursor)
        with closing(b.db()) as c:
            total = c.execute('SELECT COUNT(*) FROM broker_leads WHERE account_id=?', (a['id'],)).fetchone()[0]
            rows = c.execute('SELECT * FROM broker_leads WHERE account_id=? ORDER BY at DESC, id DESC LIMIT 50 OFFSET ?',
                             (a['id'], cursor)).fetchall()
            ids = [r[0] for r in c.execute('SELECT place_id FROM broker_leads WHERE account_id=? ORDER BY at DESC, id DESC LIMIT ?',
                                           (a['id'], MAX_EXPORT)).fetchall()] if cursor == 0 else None
        return J({'leads': [b.lead_data(b.place(r['place_id']) or {'place_id': r['place_id']}, r) for r in rows],
                  'total': total, 'next_cursor': cursor + 50 if cursor + 50 < total else None, 'place_ids': ids})

    def export_places(body):
        f = b.filters(body.get('filters') or {})
        ids = [str(x) for x in (body.get('place_ids') or [])][:MAX_EXPORT]
        if ids:
            places = [b.place(x) for x in ids]
            places = [p for p in places if p]
        else:
            places = b.search(f)
        if len(places) > MAX_EXPORT: raise HTTPException(400, f'Please narrow your filters: one export holds up to {MAX_EXPORT} places.')
        return f, places

    @app.post('/api/broker/export/preview')
    async def broker_export_preview(req: Request):
        u, a = active_account(req)
        body = await req.json()
        f, places = export_places(body)
        with closing(b.db()) as c: plan, _ = b.export_plan(c, a, places, bool(body.get('contacts', True)))
        return J(plan)

    @app.post('/api/broker/export')
    async def broker_export(req: Request):
        u, a = active_account(req)
        limit('broker-export:' + str(u['id']), 30, 3600)
        body = await req.json()
        if not body.get('confirm'): raise HTTPException(400, 'Please confirm the export.')
        f, places = export_places(body)
        data = b.export(u['id'], places, bool(body.get('contacts', True)), f)
        name = 'hiflatmate-places-' + dt.datetime.now(IST).strftime('%Y-%m-%d-%H%M') + '.xlsx'
        return Response(data, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                        headers={**H, 'Content-Disposition': f'attachment; filename="{name}"'})

    @app.get('/api/broker/searches')
    def broker_searches(req: Request):
        u, a = active_account(req, need_active=False)
        with closing(b.db()) as c:
            rows = c.execute('SELECT * FROM broker_searches WHERE account_id=? ORDER BY id DESC', (a['id'],)).fetchall()
        return J({'searches': [{'id': r['id'], 'name': r['name'], 'filters': json.loads(r['filters']), 'email_daily': bool(r['email_daily']),
                                'created_at': r['created_at']} for r in rows]})

    @app.post('/api/broker/searches')
    async def broker_search_save(req: Request):
        u, a = active_account(req, need_active=False)
        body = await req.json()
        f = b.filters(body.get('filters') or {})
        f.pop('status', None)
        with closing(b.db()) as c:
            if body.get('id'):
                c.execute('UPDATE broker_searches SET name=?,filters=?,email_daily=? WHERE id=? AND account_id=?',
                          (str(body.get('name') or '')[:80], json.dumps(f), int(bool(body.get('email_daily', True))), int(body['id']), a['id']))
            else:
                if c.execute('SELECT COUNT(*) FROM broker_searches WHERE account_id=?', (a['id'],)).fetchone()[0] >= 10:
                    raise HTTPException(400, 'You can keep up to 10 saved searches. Delete one first.')
                c.execute('INSERT INTO broker_searches(account_id,name,filters,email_daily,created_at) VALUES(?,?,?,?,?)',
                          (a['id'], str(body.get('name') or '')[:80], json.dumps(f), int(bool(body.get('email_daily', True))), int(time.time())))
            c.commit()
        b.ph('broker_search_saved', u['id'], {**PRODUCT, 'email_daily': bool(body.get('email_daily', True)), 'filters': sorted(f)})
        return broker_searches(req)

    @app.delete('/api/broker/searches/{sid}')
    def broker_search_delete(sid: int, req: Request):
        u, a = active_account(req, need_active=False)
        with closing(b.db()) as c:
            c.execute('DELETE FROM broker_searches WHERE id=? AND account_id=?', (sid, a['id'])); c.commit()
        return broker_searches(req)

    def rent_rows(q):
        rows = b.feed().get('rent_stats') or []
        out = []
        for r in rows:
            if q.get('area') and r.get('area') != q['area']: continue
            if q.get('kind') and r.get('kind') != q['kind']: continue
            if q.get('bhk') not in (None, '') and str(r.get('bhk')) != str(q['bhk']): continue
            if q.get('days') and str(r.get('days')) != str(q['days']): continue
            out.append(r)
        return out

    @app.get('/api/broker/stats/rent')
    def broker_rent(req: Request):
        active_account(req)
        return J({'rows': rent_rows(dict(req.query_params)), 'built': b.feed().get('built')})

    @app.post('/api/broker/keys')
    def broker_key_new(req: Request):
        u, a = active_account(req, need_active=False)
        limit('broker-keys:' + str(u['id']), 10, 3600)
        with closing(b.db()) as c:
            if c.execute('SELECT COUNT(*) FROM broker_keys WHERE account_id=? AND revoked_at IS NULL', (a['id'],)).fetchone()[0] >= 5:
                raise HTTPException(400, 'You can have up to 5 active keys. Revoke one first.')
            k = b.new_key(c, a)
        b.ph('broker_key_created', u['id'], {**PRODUCT})
        return J(k)

    @app.delete('/api/broker/keys/{kid}')
    def broker_key_revoke(kid: int, req: Request):
        u, a = active_account(req, need_active=False)
        with closing(b.db()) as c:
            c.execute('UPDATE broker_keys SET revoked_at=? WHERE id=? AND account_id=? AND revoked_at IS NULL', (int(time.time()), kid, a['id'])); c.commit()
        return J({'ok': True})

    @app.get('/api/broker/invoice/{number}')
    def broker_invoice(number: str, req: Request):
        u = me_or_401(req)
        with closing(b.db()) as c:
            a = b.account_row(c, u['id'])
            r = c.execute('SELECT data FROM broker_invoices WHERE number=? AND account_id=?', (number.replace('_', '/'), a['id'] if a else -1)).fetchone()
        if not r: raise HTTPException(404, 'Invoice not found.')
        return HTMLResponse(b.invoice_html(json.loads(r['data'])), headers=H)

    # ---------------- public API v1 (key) ----------------
    def key_auth(req: Request):
        raw = (req.headers.get('authorization') or '').removeprefix('Bearer ').strip()
        ka = b.key_account(raw)
        if not ka: raise HTTPException(401, 'Missing or unknown API key.')
        k, a = ka
        try: limit('v1:' + str(k['id']), 60, 60)
        except HTTPException: raise HTTPException(429, 'Rate limit: 60 requests a minute.', headers={'Retry-After': '30'})
        return k, a

    def call(a, req, status, cost=0):
        b.ph('broker_api_call', a['user_id'], {**PRODUCT, 'endpoint': req.url.path, 'method': req.method, 'status': status, 'paise': cost})

    def v1_active(a):
        with closing(b.db()) as c:
            if not b.can_use(c, a): raise HTTPException(402, 'No active plan or credit. Add credit in your dashboard.')

    @app.get('/api/v1/places')
    def v1_places(req: Request, cursor: int = 0):
        k, a = key_auth(req); v1_active(a)
        f = b.filters(req.query_params)
        since = req.query_params.get('updated_since')
        rows = b.search(f)
        if since: rows = [p for p in rows if (p.get('posted') or '') >= since or ((p.get('closed') or {}).get('at') or '') >= since[:10]]
        page = rows[cursor:cursor + 100]
        call(a, req, 200)
        return J({'places': page, 'next_cursor': cursor + 100 if cursor + 100 < len(rows) else None, 'total': len(rows)})

    @app.get('/api/v1/places/{pid}')
    def v1_place(pid: str, req: Request):
        k, a = key_auth(req); v1_active(a)
        p = b.place(pid)
        if not p: raise HTTPException(404, 'Unknown place.')
        call(a, req, 200)
        return J({'place': p})

    @app.post('/api/v1/places/{pid}/unlock')
    def v1_unlock(pid: str, req: Request):
        k, a = key_auth(req)
        lead, new, s = b.open_place(a['user_id'], pid, 'api')
        call(a, req, 200, lead['paise'] if new else 0)
        return J({'lead': lead, 'charged_paise': lead['paise'] if new else 0, 'charged_units': lead['units'] if new else 0,
                  'new': new, 'balance': {'credit_paise': s['credit_paise'], 'leads_left': s['leads_left']}})

    @app.post('/api/v1/unlock')
    async def v1_unlock_many(req: Request):
        k, a = key_auth(req)
        body = await req.json()
        ids = [str(x) for x in (body.get('place_ids') or [])][:50]
        max_spend = body.get('max_spend')
        spent, out = 0, []
        for pid in ids:
            p = b.place(pid)
            if not p: out.append({'place_id': pid, 'error': 'not_found'}); continue
            if p.get('status') != 'live':
                with closing(b.db()) as c: had = c.execute('SELECT 1 FROM broker_leads WHERE account_id=? AND place_id=?', (a['id'], pid)).fetchone()
                if not had: out.append({'place_id': pid, 'error': 'closed' if p.get('status') == 'closed' else 'held'}); continue
            price = LEAD_PAISE[2 if p.get('has_phone') else 1]
            if max_spend is not None and spent + price > int(max_spend):
                with closing(b.db()) as c: had = c.execute('SELECT 1 FROM broker_leads WHERE account_id=? AND place_id=?', (a['id'], pid)).fetchone()
                if not had: out.append({'place_id': pid, 'error': 'max_spend'}); continue
            try:
                lead, new, s = b.open_place(a['user_id'], pid, 'api')
            except HTTPException as e:
                out.append({'place_id': pid, 'error': {402: 'insufficient_balance', 409: 'closed', 404: 'not_found'}.get(e.status_code, 'error')}); continue
            spent += lead['paise'] if new else 0
            out.append({'place_id': pid, 'lead': lead, 'charged_paise': lead['paise'] if new else 0, 'new': new})
        call(a, req, 200, spent)
        with closing(b.db()) as c: s = b.summary(c, b.account_row(c, a['user_id']))
        return J({'results': out, 'charged_paise': spent, 'balance': {'credit_paise': s['credit_paise'], 'leads_left': s['leads_left']}})

    @app.get('/api/v1/unlocked')
    def v1_unlocked(req: Request, since: int = 0, cursor: int = 0):
        k, a = key_auth(req)
        with closing(b.db()) as c:
            rows = c.execute('SELECT * FROM broker_leads WHERE account_id=? AND at>=? ORDER BY at, id LIMIT 101 OFFSET ?', (a['id'], since, cursor)).fetchall()
        more = len(rows) > 100
        call(a, req, 200)
        return J({'leads': [b.lead_data(b.place(r['place_id']) or {'place_id': r['place_id']}, r) for r in rows[:100]],
                  'next_cursor': cursor + 100 if more else None})

    @app.get('/api/v1/stats/rent')
    def v1_rent(req: Request):
        k, a = key_auth(req); v1_active(a)
        call(a, req, 200)
        return J({'rows': rent_rows(dict(req.query_params)), 'built': b.feed().get('built')})

    @app.get('/api/v1/account')
    def v1_account(req: Request):
        k, a = key_auth(req)
        with closing(b.db()) as c: s = b.summary(c, b.account_row(c, a['user_id']))
        call(a, req, 200)
        return J({'account': s, 'key': {'id': k['id'], 'prefix': k['prefix'], 'created_at': k['created_at']},
                  'prices': {'lead_with_phone_paise': LEAD_PAISE[2], 'lead_without_phone_paise': LEAD_PAISE[1], 'gst_rate': GST_RATE}})

    @app.get('/api/v1/ledger')
    def v1_ledger(req: Request, since: int = 0):
        k, a = key_auth(req)
        with closing(b.db()) as c:
            rows = c.execute('SELECT delta_paise,delta_units,reason,order_id,lead_id,at FROM broker_ledger WHERE account_id=? AND at>=? ORDER BY at, id LIMIT 1000',
                             (a['id'], since)).fetchall()
        call(a, req, 200)
        return J({'entries': [dict(r) for r in rows]})

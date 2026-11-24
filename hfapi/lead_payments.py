"""Private lead quotes, guest Razorpay checkout, and verified account claims."""
import hashlib
import hmac
import logging
import re
import secrets
import time
from contextlib import closing
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

LABELS = {'month':'All Access','concierge':'Concierge'}
PHONE = re.compile(r'91[6-9]\d{9}')
PAYMENT = re.compile(r'pay_[A-Za-z0-9]+')
ORDER = re.compile(r'order_[A-Za-z0-9]+')
CLAIM_COOKIE = 'hf_pay_return'
HEADERS = {'Cache-Control':'no-store','X-Robots-Tag':'noindex, nofollow','Referrer-Policy':'no-referrer'}
RAZORPAY = 'https://api.razorpay.com/v1'

SCHEMA = """
CREATE TABLE IF NOT EXISTS lead_payment_links(
 id TEXT PRIMARY KEY, lead_id TEXT NOT NULL, phone TEXT, user_id INTEGER,
 plan TEXT NOT NULL, amount INTEGER NOT NULL, created_at INTEGER NOT NULL,
 expires_at INTEGER NOT NULL, order_id TEXT UNIQUE, creating_at INTEGER,
 payment_id TEXT UNIQUE, paid_at INTEGER, claimed_at INTEGER
);
CREATE INDEX IF NOT EXISTS lead_payment_links_contact ON lead_payment_links(lead_id,created_at);
CREATE INDEX IF NOT EXISTS lead_payment_links_phone ON lead_payment_links(phone,created_at);
CREATE INDEX IF NOT EXISTS lead_payment_links_user ON lead_payment_links(user_id,created_at);
"""


class LeadPayments:
    def __init__(self, db, config, site, user, grant, notify, policy, guarantee):
        self.db, self.config, self.site, self.user = db, config, site, user
        self.grant, self.notify, self.policy, self.guarantee = grant, notify, policy, guarantee

    def mac(self, scope, value):
        key = self.config('SESSION_SECRET')
        if not key:
            raise HTTPException(503,'Payment links are temporarily unavailable.')
        return hmac.new(key.encode(),scope.encode()+b'\0'+value,hashlib.sha256).hexdigest()

    def token(self, link_id):
        return link_id+self.mac('guest-payment',link_id.encode())[:32]

    def path(self, link_id):
        return '/pay/'+self.token(link_id)+'/'

    def identify(self, token):
        if not re.fullmatch(r'[0-9a-f]{64}',token) or not hmac.compare_digest(self.token(token[:32]),token):
            raise HTTPException(404,'This payment link could not be found.',headers=HEADERS)
        return token[:32]

    def row(self, token):
        link_id = self.identify(token)
        with closing(self.db()) as c:
            row = c.execute("""SELECT l.*,p.status AS ledger_status FROM lead_payment_links l
                LEFT JOIN payments p ON p.order_id=l.order_id WHERE l.id=?""",(link_id,)).fetchone()
        if not row:
            raise HTTPException(404,'This payment link could not be found.',headers=HEADERS)
        return row

    @staticmethod
    def status(row):
        if 'ledger_status' in row.keys() and row['ledger_status']=='refunded':
            return 'refunded'
        if row['claimed_at']:
            return 'claimed'
        if row['paid_at']:
            return 'paid'
        return 'expired' if row['expires_at']<=int(time.time()) else 'open'


    def auth(self):
        return self.config('RAZORPAY_KEY_ID'),self.config('RAZORPAY_KEY_SECRET')

    def origin(self, req):
        if req.headers.get('origin')!=self.site:
            raise HTTPException(403,'Open the original HiFlatmate payment link.',headers=HEADERS)

    async def checkout(self, token, req):
        self.origin(req)
        row = self.row(token)
        stamp = int(time.time())
        if self.status(row)!='open':
            raise HTTPException(409,'This link is already paid or expired. Refresh to check its status.')
        if not row['order_id']:
            with closing(self.db()) as c:
                lease = c.execute("""UPDATE lead_payment_links SET creating_at=? WHERE id=? AND order_id IS NULL
                    AND expires_at>? AND (creating_at IS NULL OR creating_at<?)""",
                    (stamp,row['id'],stamp,stamp-25))
                c.commit()
                if not lease.rowcount:
                    raise HTTPException(409,'Checkout is getting ready. Try again in a moment.')
            # Only an order saved in SQLite is returned to a buyer, including after a retry.
            try:
                async with httpx.AsyncClient(timeout=12) as client:
                    result = await client.post(RAZORPAY+'/orders',auth=self.auth(),json={
                        'amount':row['amount'],'currency':'INR','receipt':f"hf-lead-{row['id'][:18]}-{stamp}",
                        'partial_payment':False,'notes':{'channel':'lead_payment_link'}})
                result.raise_for_status()
                evidence = result.json()
                order_id = evidence.get('id','')
                if (not ORDER.fullmatch(order_id) or evidence.get('amount')!=row['amount']
                    or evidence.get('currency')!='INR'):
                    raise ValueError('Unexpected order response')
                with closing(self.db()) as c:
                    c.execute('UPDATE lead_payment_links SET order_id=?,creating_at=NULL WHERE id=? AND creating_at=?',
                              (order_id,row['id'],stamp))
                    c.commit()
            except (httpx.HTTPError,ValueError,TypeError,AttributeError):
                raise HTTPException(502,'Razorpay could not open. Try again in a moment.') from None
        else:
            state = await self.reconcile(row)
            if state!='open':
                return {'status':state}
        row = self.row(token)
        if not row['order_id'] or self.status(row)!='open':
            return {'status':self.status(row)}
        return {'status':'open','key':self.auth()[0],'order_id':row['order_id'],'amount':row['amount'],
                'timeout':max(1,min(900,row['expires_at']-int(time.time()))),'label':LABELS[row['plan']]}

    @staticmethod
    def matches(row, payment):
        pid = payment.get('id')
        return (isinstance(pid,str) and PAYMENT.fullmatch(pid) and payment.get('order_id')==row['order_id']
                and payment.get('amount')==row['amount'] and payment.get('currency')=='INR'
                and not payment.get('amount_refunded'))

    async def provider_state(self, row, payment_id=None):
        """Only capture a provider-confirmed authorized payment for this exact order."""
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                endpoint = f'/payments/{payment_id}' if payment_id else f"/orders/{row['order_id']}/payments"
                answer = await client.get(RAZORPAY+endpoint,auth=self.auth())
                answer.raise_for_status()
                body = answer.json()
                items = [body] if payment_id else body.get('items',[])
                pending = False
                for item in items:
                    if not self.matches(row,item):
                        continue
                    if item.get('status')=='authorized':
                        pending = True
                        result = await client.post(RAZORPAY+f"/payments/{item['id']}/capture",auth=self.auth(),
                                                   json={'amount':row['amount'],'currency':'INR'})
                        item = result.json() if result.is_success else item
                    if self.matches(row,item) and item.get('status')=='captured':
                        return 'captured', item
                    pending |= item.get('status') in ('created','authorized')
                return ('pending' if pending or payment_id else 'open'),None
        except (httpx.HTTPError,ValueError,TypeError,AttributeError):
            return 'pending',None

    async def reconcile(self, row, payment_id=None):
        state = self.status(row)
        if state in ('paid','claimed','refunded') or not row['order_id']:
            return state
        evidence, item = await self.provider_state(row,payment_id)
        if evidence=='captured':
            self.webhook(item)
            return self.status(self.row(self.token(row['id'])))
        return state if evidence=='open' else evidence

    async def verify(self, token, req, body):
        self.origin(req)
        row = self.row(token)
        oid, pid, signature = (body.get('razorpay_'+k,'') for k in ('order_id','payment_id','signature'))
        if (not isinstance(pid,str) or not PAYMENT.fullmatch(pid) or not isinstance(signature,str)
            or not oid or oid!=row['order_id']
            or not hmac.compare_digest(hmac.new(self.auth()[1].encode(),f'{oid}|{pid}'.encode(),hashlib.sha256).hexdigest(),signature)):
            raise HTTPException(400,'The payment confirmation could not be verified. Check the link again shortly.')
        return {'status':await self.reconcile(row,pid)}

    def webhook(self, payment):
        if payment.get('status')!='captured':
            return False
        with closing(self.db()) as c:
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT * FROM lead_payment_links WHERE order_id=?',(payment.get('order_id'),)).fetchone()
            if not row or not self.matches(row,payment):
                return False
            if row['paid_at']:
                return True
            paid = int(time.time())
            c.execute('UPDATE lead_payment_links SET payment_id=?,paid_at=? WHERE id=?',(payment['id'],paid,row['id']))
            row = dict(row,payment_id=payment['id'],paid_at=paid)
            who = c.execute('SELECT id FROM users WHERE id=?',(row['user_id'],)).fetchone() if row['user_id'] else None
            if not who and row['phone'] and PHONE.fullmatch(row['phone']):
                who = c.execute('SELECT id FROM users WHERE phone_verified=1 AND phone=?',(row['phone'][2:],)).fetchone()
            attached = self.attach(c,row,who['id']) if who else None
            c.commit()
        if attached:
            self.notify(*attached)
        return True

    def attach(self, c, row, uid):
        paid_at = row['paid_at']
        order_id = row['order_id']
        stamp = int(time.time())
        acquired = not c.execute("SELECT 1 FROM payments WHERE user_id=? AND status='paid'",(uid,)).fetchone()
        c.execute("""INSERT INTO payments(order_id,user_id,plan,listing_id,amount,status,payment_id,
                created_at,updated_at,src,policy_version,product_total,pricing_version)
                VALUES(?,?,?,NULL,?,'paid',?,?,?,?,?,?,'lead-payment-link-v1')""",
                (order_id,uid,row['plan'],row['amount'],row['payment_id'],row['created_at'],paid_at,
                 '{"l":{"utm_source":"sales","utm_medium":"payment_link"}}',self.policy,row['amount']))
        self.grant(c,uid,row['plan'],None,order_id)
        c.execute('INSERT OR IGNORE INTO payment_receipts VALUES(?,NULL)',(order_id,))
        c.execute('UPDATE lead_payment_links SET user_id=?,claimed_at=? WHERE id=?',(uid,stamp,row['id']))
        saved = c.execute('SELECT * FROM payments WHERE order_id=?',(order_id,)).fetchone()
        return saved,'lead_link',acquired

    @staticmethod
    def eligible(row, account):
        if not account:
            return False
        if row['user_id']:
            return row['user_id']==account['id']
        return bool(row['phone'] and account.get('phone_verified')
                    and '91'+str(account.get('phone') or '')==row['phone'])

    async def claim(self, token, req):
        self.origin(req)
        account = self.user(req,need=True)
        row = self.row(token)
        if self.status(row)=='refunded' or not row['paid_at'] or not self.eligible(row,account):
            raise HTTPException(403,'Sign in with the account or verified phone number for this payment link.')
        if not row['claimed_at']:
            evidence, payment = await self.provider_state(row,row['payment_id'])
            if evidence!='captured' or payment['id']!=row['payment_id']:
                raise HTTPException(409,'We could not confirm the payment for this claim. Contact support or try again shortly.')
            with closing(self.db()) as c:
                c.execute('BEGIN IMMEDIATE')
                row = c.execute('SELECT * FROM lead_payment_links WHERE id=?',(row['id'],)).fetchone()
                latest = c.execute('SELECT * FROM users WHERE id=?',(account['id'],)).fetchone()
                if not latest or not self.eligible(row,dict(latest)):
                    raise HTTPException(403,'Use the account or verified phone for this link.')
                attached = self.attach(c,row,account['id']) if not row['claimed_at'] else None
                c.commit()
            if attached:
                self.notify(*attached)
        return {'next':self.destination(row)}

    @staticmethod
    def destination(row):
        return '/app/?brief='+row['order_id'] if row['plan']=='concierge' else '/app/?acct=1'

    def sign_in(self, token, req):
        row = self.row(token)
        if not row['paid_at']:
            return RedirectResponse(self.path(row['id']),303,headers=HEADERS)
        account = self.user(req)
        if self.eligible(row,account):
            return RedirectResponse(self.path(row['id']),303,headers=HEADERS)
        params = {'next':'/pay/return/'}
        if account and not row['user_id'] and not account['phone_verified']:
            params['verify']='1'
        response = RedirectResponse('/login/?'+urlencode(params),303,headers=HEADERS)
        response.set_cookie(CLAIM_COOKIE,token,max_age=3600,httponly=True,secure=True,samesite='lax')
        return response

    def return_from_login(self, req):
        token = req.cookies.get(CLAIM_COOKIE,'')
        try:
            self.identify(token)
            destination = '/pay/'+token+'/'
        except HTTPException:
            destination = '/app/?acct=1'
        response = RedirectResponse(destination,303,headers=HEADERS)
        response.delete_cookie(CLAIM_COOKIE,secure=True,httponly=True,samesite='lax')
        return response

    def page(self, token, req):
        try:
            row = self.row(token)
        except HTTPException:
            return payment_page('Payment link unavailable','Ask HiFlatmate for the original link.',status=404)
        state, account = self.status(row), self.user(req)
        label = LABELS[row['plan']]
        if state=='refunded':
            return payment_page('Payment refunded','This payment was refunded. Contact HiFlatmate with any questions.')
        if state=='expired' and not row['order_id']:
            return payment_page('Payment link expired','Ask HiFlatmate for a fresh link.',status=410)
        if state in ('paid','claimed'):
            if self.eligible(row,account):
                if state=='claimed':
                    action = f'<a class="cta" href="{self.destination(row)}">'+('Complete your Concierge brief' if row['plan']=='concierge' else 'Open your account')+'</a>'
                    note = f'This payment was applied to {label} on your account.'
                else:
                    action = '<button class="cta" id="claim">Activate my plan</button>'
                    note = f'Activate {label} on this account.'
            else:
                sign_in_label = 'Sign in to your account' if row['user_id'] else 'Sign in or create an account'
                sign_in = '<a class="cta" href="sign-in">'+sign_in_label+'</a>'
                if not account:
                    action = sign_in
                    note = ('Sign in to the account this link was sent to.' if row['user_id']
                            else 'Use the same mobile number this link was sent to. You can also sign in with Google and verify that number.')
                elif not row['user_id'] and not account['phone_verified']:
                    action = '<a class="cta" href="sign-in">Verify my mobile number</a>'
                    note = 'Verify the mobile number this link was sent to to activate your plan.'
                else:
                    action = '<button class="cta" id="switch">Switch account</button>'
                    note = 'Sign in with the account or verified number this link was sent to.'
            return payment_page('Payment received',note,action,js=True)
        deadline = datetime.fromtimestamp(row['expires_at'],ZoneInfo('Asia/Kolkata')).strftime('%d %b at %I:%M %p IST')
        price = f"₹{row['amount']/100:,.2f}".removesuffix('.00')
        desc = ('Browse and contact across listings for 90 days.' if row['plan']=='month' else
                'Personal matching and help arranging viewings. Includes 90 days of All Access.')
        action = f'<p class="amount">{price}</p><p>One-time payment · taxes included</p>'
        if row['plan']=='concierge':
            action += '<details><summary>Money-back guarantee</summary><p>'+escape(self.guarantee)+'</p></details>'
        if state=='open':
            action += f'<button class="cta" id="pay">Pay {price}</button><small>Secure payment by Razorpay · Link expires {deadline}</small>'
        else:
            action += '<p>This payment link expired. If you already paid, check the payment below.</p>'
        if row['order_id']:
            action += '<button class="secondary" id="check">Check payment</button>'
        return payment_page(label,desc,action,js=True)


def payment_page(title,note,action='',js=False,status=200):
    script = '<script src="/pay/lead-checkout.js" defer></script>' if js else ''
    return HTMLResponse(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>{escape(title)} · HiFlatmate</title><link rel="icon" href="/favicon.svg" type="image/svg+xml">{script}
<style>body{{margin:0;padding:24px;min-height:80vh;display:grid;place-items:center;background:#f8f7f2;color:#20223a;font:16px/1.5 system-ui,sans-serif}}
main{{width:min(100%,430px);border:1px solid #e6e5df;border-radius:24px;background:white;padding:24px;box-sizing:border-box}}
strong{{color:#65385a}}h1{{line-height:1.1;margin:18px 0}}p{{overflow-wrap:anywhere}}.amount{{font-size:38px;font-weight:800;margin:16px 0 0}}.cta,.secondary{{box-sizing:border-box;display:block;text-align:center;width:100%;border:1px solid #a35970;border-radius:12px;padding:11px;background:#ffa7bc;color:#20223a;font:700 16px system-ui;text-decoration:none;cursor:pointer}}
.secondary{{margin-top:14px;background:white;border-color:#d8d9e3}}small{{display:block;margin-top:12px;color:#575a70}}[disabled]{{opacity:.55}}[hidden]{{display:none!important}}details{{margin-bottom:16px}}
</style><main><strong>HiFlatmate</strong><h1>{escape(title)}</h1><p>{escape(note)}</p>{action}
<p id="payment-status" role="status"></p><small>Need help? <a href="mailto:support@hiflatmate.com">Contact HiFlatmate</a></small></main></html>""",
                        status_code=status,headers=HEADERS)


class CheckoutAccessFilter(logging.Filter):
    """Bearer links must stay out of the Uvicorn journal as well as Caddy logs."""
    def filter(self, record):
        args = record.args
        return not (isinstance(args, tuple) and len(args)==5 and str(args[2]).startswith('/pay/'))

def register(app, desk, limit, ip):
    logging.getLogger('uvicorn.access').addFilter(CheckoutAccessFilter())

    @app.get('/pay/lead-checkout.js')
    def checkout_script():
        return FileResponse(Path(__file__).with_name('lead_checkout.js'),media_type='text/javascript',headers=HEADERS)

    @app.get('/pay/return/')
    def checkout_return(req:Request):
        return desk.return_from_login(req)

    @app.get('/pay/{token}/')
    def checkout_page(token:str, req:Request):
        return desk.page(token,req)

    @app.get('/pay/{token}/sign-in')
    def checkout_login(token:str, req:Request):
        return desk.sign_in(token,req)

    @app.post('/pay/{token}/start')
    async def checkout_start(token:str, req:Request):
        limit('lead-pay-start:'+ip(req),30,600)
        return await desk.checkout(token,req)

    @app.post('/pay/{token}/verify')
    async def checkout_verify(token:str, req:Request, body:dict):
        limit('lead-pay-verify:'+ip(req),30,600)
        return await desk.verify(token,req,body)

    @app.post('/pay/{token}/status')
    async def checkout_status(token:str, req:Request):
        desk.origin(req)
        limit('lead-pay-status:'+ip(req),60,600)
        return {'status':await desk.reconcile(desk.row(token))}

    @app.post('/pay/{token}/claim')
    async def checkout_claim(token:str, req:Request):
        limit('lead-pay-claim:'+ip(req),30,600)
        return await desk.claim(token,req)

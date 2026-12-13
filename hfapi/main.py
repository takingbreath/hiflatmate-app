"""HiFlatmate customer API."""
import base64, datetime as dt, hashlib, hmac, json, math, os, re, secrets, sqlite3, time, urllib.parse
from html import escape as html_esc
from contextlib import closing
import httpx
from customer import init as customer_init, merge_users, claim_free, feedback
import retention
import founders
import analytics_identity
import lead_payments
import truecaller
from fastapi import FastAPI, Request, Response, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse, RedirectResponse

BASE = os.environ.get('HF_BASE', './local-data')
ENV = {}
try:
    with open(f'{BASE}/.env') as config_file:
        for line in config_file:
            if '=' in line and not line.startswith('#'):
                k, v = line.rstrip('\n').split('=', 1); ENV[k] = v
except (PermissionError, FileNotFoundError):
    # systemd reads the root-only file through EnvironmentFile before dropping privileges.
    if not os.environ.get('SESSION_SECRET'):
        raise RuntimeError('HiFlatmate service configuration is unavailable.') from None
E = lambda k, d='': ENV.get(k) or os.environ.get(k) or d
SITE = os.environ.get('HF_SITE', 'https://hiflatmate.com')
DB = f'{BASE}/data/hiflatmate.db'
LOCKED = f'{BASE}/data/locked.json'
# Amounts here describe legacy orders only; new checkout amounts come from retention.order_quote.
PLANS = {p: {'amount': retention.BASE[t], 'days': 30 if t=='one' else 90, 'label': retention.LABEL[t]} for p,t in retention.FAMILY.items()}
SINGLE = {'one', 'one_x'}
CONCIERGE = {p for p,t in retention.FAMILY.items() if t=='concierge'}
COOKIE = 'hf_s'

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

def db():
    c = sqlite3.connect(DB, timeout=10); c.row_factory = sqlite3.Row
    c.execute('PRAGMA journal_mode=WAL'); return c

with closing(db()) as c:
    c.executescript('''
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, phone TEXT UNIQUE, email TEXT, google_sub TEXT UNIQUE, name TEXT, created_at INTEGER);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER, created_at INTEGER, expires_at INTEGER);
    CREATE TABLE IF NOT EXISTS otps(phone TEXT PRIMARY KEY, code_hash TEXT, expires_at INTEGER, attempts INTEGER, sent_at INTEGER);
    CREATE TABLE IF NOT EXISTS saves(user_id INTEGER, listing_id TEXT, created_at INTEGER, PRIMARY KEY(user_id, listing_id));
    CREATE TABLE IF NOT EXISTS views(listing_id TEXT, day TEXT, n INTEGER, PRIMARY KEY(listing_id, day));
    CREATE TABLE IF NOT EXISTS payments(order_id TEXT PRIMARY KEY, user_id INTEGER, plan TEXT, listing_id TEXT, amount INTEGER, status TEXT, payment_id TEXT, created_at INTEGER, updated_at INTEGER);
    CREATE TABLE IF NOT EXISTS entitlements(id INTEGER PRIMARY KEY, user_id INTEGER, kind TEXT, listing_id TEXT, city TEXT, expires_at INTEGER, order_id TEXT UNIQUE);
    CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, user_id INTEGER, email TEXT, city TEXT, filters TEXT, active INTEGER DEFAULT 1, created_at INTEGER);
    CREATE TABLE IF NOT EXISTS alert_sent(alert_id INTEGER, listing_id TEXT, PRIMARY KEY(alert_id, listing_id));
    CREATE TABLE IF NOT EXISTS geocache(q TEXT PRIMARY KEY, lat REAL, lng REAL, name TEXT, at INTEGER);
    CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, listing_id TEXT, reason TEXT, user_id INTEGER, ip TEXT, at INTEGER);
    CREATE TABLE IF NOT EXISTS rescue_mail(order_id TEXT PRIMARY KEY, user_id INTEGER, at INTEGER);
    CREATE TABLE IF NOT EXISTS taken(user_id INTEGER, listing_id TEXT, at INTEGER, PRIMARY KEY(user_id, listing_id));
    CREATE TABLE IF NOT EXISTS concierge(order_id TEXT PRIMARY KEY, user_id INTEGER, status TEXT, brief TEXT, created_at INTEGER, updated_at INTEGER);
    CREATE TABLE IF NOT EXISTS survey(order_id TEXT PRIMARY KEY, user_id INTEGER, answer TEXT, at INTEGER);
    CREATE TABLE IF NOT EXISTS followup_mail(order_id TEXT PRIMARY KEY, user_id INTEGER, at INTEGER);
    ''')
    # ad source (sales plan, 20 Nov 2026): JSON {f: first touch, l: last touch} from the hf_src cookie (an.js) on new users and on each order
    for _t in ('users', 'payments'):
        if 'src' not in {r[1] for r in c.execute(f'PRAGMA table_info({_t})')}: c.execute(f'ALTER TABLE {_t} ADD COLUMN src TEXT')
    c.commit()
    customer_init(c)
    retention.init(c)
    c.executescript(lead_payments.SCHEMA)
    # Owner, 1 Dec 2026: All Access and Concierge passes paid from now open up to 25 places (NULL = older pass, no limit).
    if 'place_limit' not in {r[1] for r in c.execute('PRAGMA table_info(entitlements)')}: c.execute('ALTER TABLE entitlements ADD COLUMN place_limit INTEGER')
    c.execute('CREATE TABLE IF NOT EXISTS pass_opens(entitlement_id INTEGER NOT NULL, place_key TEXT NOT NULL, listing_id TEXT, at INTEGER NOT NULL, PRIMARY KEY(entitlement_id, place_key))')
    c.execute(truecaller.SCHEMA)   # owner, 4 Dec 2026: Truecaller one-tap login requests (rows live one day)
    c.commit()

def src_of(req: Request):
    """The hf_src cookie as compact JSON text, or None. Only known keys, short values."""
    raw = req.cookies.get('hf_src') or ''
    try: d = json.loads(urllib.parse.unquote(raw)) if raw else None
    except Exception: return None
    if not isinstance(d, dict): return None
    keep = ('utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 'gclid', 'gbraid', 'wbraid', 'fbclid', 'rdt_cid', 'msclkid', 'ref', 'lp', 't', 'landing_experiment', 'landing_variant')
    out = {w: {k: str(v)[:160] for k, v in d[w].items() if k in keep} for w in ('f', 'l') if isinstance(d.get(w), dict)}
    return json.dumps(out, separators=(',', ':')) if out else None

def channel(t):
    """One word for where a visit came from: the utm source, else the ad click id, else the referring site, else direct."""
    if not t: return 'direct'
    if t.get('utm_source'): return (t['utm_source'] + ('/' + t['utm_medium'] if t.get('utm_medium') else ''))[:60]
    for k, v in (('gclid', 'google_ads'), ('gbraid', 'google_ads'), ('wbraid', 'google_ads'), ('fbclid', 'facebook'), ('rdt_cid', 'reddit_ads'), ('msclkid', 'bing_ads')):
        if t.get(k): return v
    return t.get('ref') or 'direct'

def src_props(src):
    """PostHog properties for a stored ad source: first and last channel, and the last campaign."""
    try: d = json.loads(src) if src else {}
    except Exception: d = {}
    l, f = d.get('l') or {}, d.get('f') or {}
    return {'src_last': channel(l), 'src_first': channel(f), 'src_campaign': l.get('utm_campaign'), 'src_term': l.get('utm_term'), 'src_content': l.get('utm_content'), 'landing_experiment':l.get('landing_experiment'), 'landing_variant':l.get('landing_variant')}

def capi_purchase(uid, row, req: Request = None):
    """Meta Conversions API: one Purchase per paid order, same event id as the browser pixel (the order id). Off until
    META_PIXEL_ID and META_CAPI_TOKEN are in .env. Never raises, never blocks."""
    pix, tok = E('META_PIXEL_ID'), E('META_CAPI_TOKEN')
    if not pix or not tok: return
    with closing(db()) as c: u = c.execute('SELECT email, phone FROM users WHERE id=?', (uid,)).fetchone()
    h = lambda s: hashlib.sha256(s.strip().lower().encode()).hexdigest()
    ud = {'external_id': [h(f'u_{uid}')]}
    if u and u['email']: ud['em'] = [h(u['email'])]
    if u and u['phone']: ud['ph'] = [h('91' + re.sub(r'\D', '', u['phone'])[-10:])]
    try: last = (json.loads(row['src'] or '{}').get('l') or {})
    except Exception: last = {}
    if last.get('fbclid'): ud['fbc'] = f"fb.1.{int(last.get('t') or time.time()) * 1000}.{last['fbclid']}"
    if req is not None:
        ud['client_ip_address'] = ip(req); ud['client_user_agent'] = req.headers.get('user-agent', '')[:400]
        if req.cookies.get('_fbp'): ud['fbp'] = req.cookies['_fbp']
    ev = {'event_name': 'Purchase', 'event_time': int(time.time()), 'event_id': row['order_id'], 'action_source': 'website', 'event_source_url': SITE + '/',
          'user_data': ud, 'custom_data': {'currency': 'INR', 'value': row['amount'] / 100, 'content_ids': [row['listing_id'] or 'all'], 'content_type': 'product'}}
    def go():
        try: httpx.post(f"https://graph.facebook.com/{E('META_GRAPH_VERSION', 'v25.0')}/{pix}/events", params={'access_token': tok}, json={'data': [ev]}, timeout=8)
        except Exception: pass
    import threading; threading.Thread(target=go, daemon=True).start()

import placedb   # Step 3 (30 Nov 2026): places and private listing data from the database, files as the fallback
def locked(): return placedb.locked(BASE)

def _json_cached(path, cache={}):
    try:
        m = os.path.getmtime(path)
        if cache.get(path, (0,))[0] != m:
            with open(path) as f: cache[path] = (m,json.load(f))
        return cache[path][1]
    except FileNotFoundError: return {}

_hits = {}
def limit(key, n, per):
    now = time.time(); q = [t for t in _hits.get(key, []) if now - t < per]
    if len(q) >= n: raise HTTPException(429, 'Too many tries. Please wait a little and try again.')
    q.append(now); _hits[key] = q

def ip(req: Request): return req.headers.get('x-forwarded-for', req.client.host if req.client else '').split(',')[0].strip()

def user(req: Request, need=False):
    tok = req.cookies.get(COOKIE)
    if tok:
        with closing(db()) as c:
            r = c.execute('SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires_at>?', (tok, int(time.time()))).fetchone()
            if r: return dict(r)
    if need: raise HTTPException(401, 'Please log in first.')
    return None

def start_session(resp: Response, uid: int):
    tok = secrets.token_hex(32); now = int(time.time())
    with closing(db()) as c:
        c.execute('INSERT INTO sessions VALUES(?,?,?,?)', (tok, uid, now, now + 30 * 86400)); c.commit()
    resp.set_cookie(COOKIE, tok, max_age=30 * 86400, httponly=True, secure=True, samesite='lax', path='/')

MEASUREMENT_VERSION = 'acquisition-2026-11-20-v1'
PH_KEY = E('POSTHOG_KEY', '')
ANALYTICS_ROSTER = f'{BASE}/data/analytics_internal.json'
def ph(event, uid, props=None, set_=None, set_once=None):
    """Send one event to PostHog in the background. Never raises, never blocks the request."""
    if not PH_KEY or not uid: return
    host=(urllib.parse.urlparse(SITE).hostname or '').lower()
    try: internal, identity = analytics_identity.for_user_id(db, uid, ANALYTICS_ROSTER)
    except Exception:
        internal = analytics_identity.internal_user({'id': uid}, ANALYTICS_ROSTER)
        identity = {'is_internal_user': internal, '$internal_or_test_user': internal} if isinstance(uid, int) else {}
    pr = dict(props or {}); pr.update(source='server',event_source='server',measurement_version=MEASUREMENT_VERSION,
        site_host=host,environment='production' if host in ('hiflatmate.com','www.hiflatmate.com') else 'nonproduction',
        is_internal_traffic=internal,identity_class='authenticated' if isinstance(uid,int) else 'anonymous_unclassified')
    person=dict(set_ or {})
    person.update(identity)
    if person: pr['$set'] = person
    if set_once: pr['$set_once'] = set_once
    body = {'api_key': PH_KEY, 'event': event, 'distinct_id': f'u_{uid}', 'properties': pr, 'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    def go():
        try: httpx.post('https://us.i.posthog.com/i/v0/e/', json=body, timeout=8)
        except Exception: pass
    import threading; threading.Thread(target=go, daemon=True).start()

MEASUREMENT_STAGES = {'bootstrap','sdk_asset_loaded','sdk_script_error','sdk_script_failed','sdk_ready','sdk_ready_timeout','sdk_request_error','loader_error','local_capture_error'}
MEASUREMENT_PAGES = {'landing','app','login','pricing','question','question_hub','guide','place','city','near','need','rent_report','area','info'}

@app.post('/api/measurement/health/{stage}')
async def measurement_health(stage: str, req: Request):
    """Minimal loader diagnostics, independent of the browser SDK. Never a funnel step.

    Anonymous reports remain first-party HTTP diagnostics; only an authenticated
    account can emit a private PostHog health event. Identity comes from our session,
    never from the supplied page nonce. An SDK-ready report does not prove ingestion.
    """
    if req.headers.get('origin') != SITE.rstrip('/'): raise HTTPException(403, 'Same-origin diagnostics only.')
    if req.headers.get('dnt') == '1' or req.headers.get('sec-gpc') == '1': return Response(status_code=204)
    page = req.query_params.get('p', '')
    if stage not in MEASUREMENT_STAGES or not re.fullmatch(r'[0-9a-f]{32}', page): raise HTTPException(400, 'Invalid diagnostic.')
    limit('measurement-health:' + ip(req), 60, 60)
    raw = await req.body()
    if len(raw) > 900: raise HTTPException(400, 'Diagnostic too large.')
    try: body = json.loads(raw)
    except ValueError: raise HTTPException(400, 'Invalid diagnostic.')
    if not isinstance(body, dict) or set(body) - {'page_type','pending','diagnostic_test','status'}: raise HTTPException(400, 'Unsupported diagnostic fields.')
    if body.get('page_type') not in MEASUREMENT_PAGES or type(body.get('pending')) is not int or not 0 <= body['pending'] <= 1000 or type(body.get('diagnostic_test')) is not bool: raise HTTPException(400, 'Invalid diagnostic fields.')
    if 'status' in body and (type(body['status']) is not int or not 0 <= body['status'] <= 599): raise HTTPException(400, 'Invalid diagnostic status.')
    u = user(req)
    if u:
        ph('browser_measurement_health', u['id'], {**body,'stage':stage,'measurement_page_id':page,'diagnostic_version':'browser-health-2026-11-24-v1'})
    return Response(status_code=204)

def entitled(uid, listing_id=None):
    now = int(time.time())
    with closing(db()) as c:
        rows = c.execute('SELECT kind, listing_id, expires_at, order_id FROM entitlements WHERE user_id=? AND expires_at>?', (uid, now)).fetchall()
    return any(r['kind'] == 'all' or (listing_id and r['listing_id'] == listing_id) for r in rows), [dict(r) for r in rows]

def payment_prefill(u):
    contact = re.sub(r'\D', '', u.get('phone') or '')
    if re.fullmatch(r'[6-9]\d{9}', contact): contact = '+91' + contact
    elif re.fullmatch(r'91[6-9]\d{9}', contact): contact = '+' + contact
    else: contact = ''
    return {'contact': contact, 'email': u.get('email') or '', 'name': u.get('name') or ''}

@app.get('/api/health')
def health(): return {'ok': True, 'listings_locked': len(locked()), 'pricing_version':retention.VERSION, 'places': placedb.status(BASE), 'truecaller_ready': bool(E('TRUECALLER_APP_KEY'))}

@app.get('/api/support/whatsapp')
def support_whatsapp(req:Request,intent:str='help',order_id:str='',page:str='/app/'):
    try:
        data=json.load(open(f'{BASE}/data/support.json'))
        phone=re.sub(r'\D','',data.get('whatsapp',''))
    except (OSError,ValueError):phone=''
    if not re.fullmatch(r'91[6-9]\d{9}',phone):raise HTTPException(503,'WhatsApp support is temporarily unavailable. Please email support@hiflatmate.com.')
    if intent=='founder':
        u=user(req,need=True)
        with closing(db()) as c: row=c.execute("SELECT 1 FROM payments WHERE order_id=? AND user_id=? AND status='paid'",(order_id,u['id'])).fetchone()
        if not row:raise HTTPException(404,'Paid order not found.')
        text='Hi HiFlatmate, I would like an optional founder call about my home search. Order: '+order_id
    else:
        path=urllib.parse.urlsplit(page).path
        path=path if path.startswith('/') and not path.startswith('//') else '/app/'
        text='Hi HiFlatmate, I need help. Page: '+SITE+path[:200]
    return RedirectResponse('https://wa.me/'+phone+'?text='+urllib.parse.quote(text),headers={'Cache-Control':'no-store','X-Robots-Tag':'noindex'})

@app.post('/api/founder-call')
async def founder_call(req:Request):
    u=user(req,need=True)
    if req.headers.get('origin') and req.headers['origin'].rstrip('/')!=SITE.rstrip('/'):raise HTTPException(403,'Please request a call from HiFlatmate.')
    raw=(await req.body()).decode()[:2048]
    b=json.loads(raw) if 'application/json' in req.headers.get('content-type','') else {k:v[0] for k,v in urllib.parse.parse_qs(raw).items()}
    oid=str(b.get('order_id') or '')[:100]
    with closing(db()) as c:
        row=c.execute("SELECT acquisition_cohort FROM payments WHERE order_id=? AND user_id=? AND status='paid'",(oid,u['id'])).fetchone()
        if not row:raise HTTPException(404,'Paid order not found.')
        c.execute('INSERT INTO founder_calls VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET order_id=excluded.order_id,requested_at=excluded.requested_at,cohort=excluded.cohort',(u['id'],oid,int(time.time()),'whatsapp',row['acquisition_cohort']));c.commit()
    ph('founder_call_requested',u['id'],{'order_id':oid,'acquisition_cohort':row['acquisition_cohort'],'channel':'whatsapp'},set_={'founder_call_requested':True})
    return RedirectResponse('/api/support/whatsapp?intent=founder&order_id='+urllib.parse.quote(oid),status_code=303)

@app.get('/api/me')
def me(req: Request):
    u = user(req)
    if not u: return {'user': None, 'closed': closed_ids()}
    with closing(db()) as c:
        has_paid = c.execute("SELECT 1 FROM payments WHERE user_id=? AND status IN ('paid','refunded') LIMIT 1", (u['id'],)).fetchone() is not None
        saved = [r['listing_id'] for r in c.execute('SELECT listing_id FROM saves WHERE user_id=?', (u['id'],))]
        al = [dict(r) for r in c.execute('SELECT id, email, city, filters, created_at FROM alerts WHERE user_id=? AND active=1', (u['id'],))]
    _, ent = entitled(u['id'])
    return {'user': {'id': u['id'], 'phone': u['phone'], 'email': u['email'], 'name': u['name'], 'created_at': u['created_at'], 'analytics_internal': analytics_identity.internal_user(u, ANALYTICS_ROSTER), 'phone_verified': bool(u['phone_verified']), 'google_verified': bool(u['google_verified'])}, 'has_paid': has_paid, 'saved': saved, 'entitlements': ent, 'alerts': al, 'closed': closed_ids()}

# ---------- phone OTP (same MSG91 flow and template as SkySurf) ----------
def otp_hash(phone, code): return hmac.new(E('SESSION_SECRET').encode(), f'{phone}:{code}'.encode(), 'sha256').hexdigest()

@app.post('/api/auth/otp/start')
async def otp_start(req: Request):
    body = await req.json(); phone = re.sub(r'\D', '', str(body.get('phone', '')))[-10:]
    if not re.fullmatch(r'[6-9]\d{9}', phone): raise HTTPException(400, 'Enter a 10-digit Indian mobile number.')
    limit('otp-ip:' + ip(req), 8, 3600); limit('otp-ph:' + phone, 4, 3600)
    now = int(time.time())
    with closing(db()) as c:
        r = c.execute('SELECT sent_at FROM otps WHERE phone=?', (phone,)).fetchone()
        if r and now - r['sent_at'] < 45: raise HTTPException(429, 'We just sent a code. Wait a few seconds before you ask for a new one.')
        code = f'{secrets.randbelow(10000):04d}'
        c.execute('INSERT OR REPLACE INTO otps VALUES(?,?,?,?,?)', (phone, otp_hash(phone, code), now + 600, 0, now)); c.commit()
    payload = {'template_id': E('MSG91_OTP_TEMPLATE_ID'), 'short_url': '0', 'realTimeResponse': '1', 'recipients': [{'mobiles': f'91{phone}', 'var1': phone, 'var2': code}]}
    async with httpx.AsyncClient(timeout=10) as h:
        r = await h.post('https://control.msg91.com/api/v5/flow', json=payload, headers={'authkey': E('MSG91_AUTH_KEY'), 'accept': 'application/json', 'content-type': 'application/json'})
    ok = r.status_code == 200 and (r.json().get('type', '').lower() == 'success')
    if not ok: raise HTTPException(502, 'We could not send the SMS. Please try again, or log in with Google.')
    return {'sent': True}

@app.post('/api/auth/otp/verify')
async def otp_verify(req: Request):
    body = await req.json(); link_user = user(req, need=True) if body.get('link') else None
    phone = re.sub(r'\D', '', str(body.get('phone', '')))[-10:]; code = re.sub(r'\D', '', str(body.get('code', '')))
    limit('otpv-ip:' + ip(req), 30, 3600)
    now = int(time.time())
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        if link_user: link_user=dict(c.execute('SELECT * FROM users WHERE id=?',(link_user['id'],)).fetchone())
        r = c.execute('SELECT * FROM otps WHERE phone=?', (phone,)).fetchone()
        if not r or r['expires_at'] < now: raise HTTPException(400, 'The code has expired. Ask for a new one.')
        if r['attempts'] >= 5: raise HTTPException(429, 'Too many wrong codes. Ask for a new one.')
        if not hmac.compare_digest(r['code_hash'], otp_hash(phone, code)):
            c.execute('UPDATE otps SET attempts=attempts+1 WHERE phone=?', (phone,)); c.commit()
            raise HTTPException(400, 'That code is not right. Check the SMS and try again.')
        c.execute('DELETE FROM otps WHERE phone=?', (phone,))
        uid, u = bind_phone(c, phone, link_user, req, now)
        c.commit()
    phone_login_events(uid, u, link_user, 'phone', req, now)
    resp = JSONResponse({'ok': True, 'new_user': not bool(u or link_user), 'uid': uid}); start_session(resp, uid); return resp

def bind_phone(c, phone, link_user, req, now, name=None):
    """Inside an open transaction: the account for a verified 10-digit phone (found, new, or linked to the
    signed-in account). Shared by phone OTP and Truecaller so both follow the same identity rules.
    Returns (uid, the existing phone account row or None)."""
    u = c.execute('SELECT id FROM users WHERE phone=?', (phone,)).fetchone()
    if link_user:
        uid = link_user['id']
        if link_user.get('phone') and link_user['phone'] != phone: raise HTTPException(409, 'Your account already has a verified phone. Please use that number.')
        try:
            if u and u['id'] != uid: merge_users(c, uid, u['id'])
            c.execute('UPDATE users SET phone=?,phone_verified=1 WHERE id=?', (phone,uid))
        except ValueError as e: raise HTTPException(409,str(e))
    else:
        uid = u['id'] if u else c.execute('INSERT INTO users(phone,phone_verified,created_at,src) VALUES(?,1,?,?)', (phone,now,src_of(req))).lastrowid
        c.execute('UPDATE users SET phone_verified=1 WHERE id=?', (uid,))
    if name: c.execute('UPDATE users SET name=COALESCE(name,?) WHERE id=?', (name, uid))
    return uid, u

def phone_login_events(uid, u, link_user, method, req, now):
    if link_user: ph('identity_linked', uid, {'method': method})
    if not u and not link_user: ph('user_signed_up', uid, {'method': method, **src_props(src_of(req))}, set_once={'signup_method': method, 'signed_up_at': now, 'src_first': src_props(src_of(req))['src_first']})
    ph('user_logged_in', uid, {'method': method, 'new_user': not bool(u or link_user)}, set_={'last_login_method': method})

# ---------- Truecaller one-tap login (Android browsers only; owner, 4 Dec 2026; see truecaller.py) ----------
def same_origin(req: Request):
    o = req.headers.get('origin')
    if o and o.rstrip('/') != SITE.rstrip('/'): raise HTTPException(403, 'Please log in from HiFlatmate.')

@app.post('/api/auth/truecaller/start')
async def truecaller_start(req: Request):
    same_origin(req)
    key = E('TRUECALLER_APP_KEY')
    if not key: raise HTTPException(503, 'Truecaller login is not ready. Please use your mobile number.')
    limit('tc-start:' + ip(req), 40, 3600)
    try: body = await req.json()
    except ValueError: body = {}
    body = body if isinstance(body, dict) else {}
    secret = req.cookies.get(truecaller.COOKIE) or ''
    if not truecaller.valid_nonce(secret): secret = truecaller.new_browser_secret()
    nonce, now = truecaller.new_nonce(), int(time.time())
    with closing(db()) as c:
        c.execute('DELETE FROM truecaller_requests WHERE created_at<?', (now - 86400,))
        c.execute('INSERT INTO truecaller_requests(nonce,browser_hash,status,created_at,updated_at) VALUES(?,?,?,?,?)', (nonce, truecaller.browser_hash(secret), 'new', now, now)); c.commit()
    resp = JSONResponse({'nonce': nonce, 'url': truecaller.deep_link(key, nonce, SITE, verify=bool(body.get('verify'))), 'expires_in': truecaller.REQUEST_LIFE}, headers={'Cache-Control': 'no-store'})
    resp.set_cookie(truecaller.COOKIE, secret, max_age=86400, httponly=True, secure=True, samesite='lax', path=truecaller.COOKIE_PATH)
    return resp

async def truecaller_fetch(nonce, token, endpoint):
    """Read the user's verified number with the access token (background task; the callback must answer in 3 s)."""
    phone = name = detail = None
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as h:
            r = await h.get(endpoint, headers={'Authorization': 'Bearer ' + token, 'Cache-Control': 'no-cache'})
        if r.status_code == 200: phone, name, detail = truecaller.read_profile(r.json())
        else: detail = f'profile_http_{r.status_code}'
    except Exception as e: detail = 'profile_' + type(e).__name__[:40]
    with closing(db()) as c:
        c.execute("UPDATE truecaller_requests SET status=?,phone=?,name=?,detail=?,updated_at=? WHERE nonce=? AND status='token'", ('verified' if phone else 'failed', phone, name, detail, int(time.time()), nonce)); c.commit()

@app.post('/api/auth/truecaller/callback')
async def truecaller_callback(req: Request, bg: BackgroundTasks):
    """Truecaller's server posts here (no browser). Always 2xx; unknown or late requests are ignored."""
    limit('tc-callback:' + ip(req), 600, 60)
    raw = (await req.body())[:8192]
    try: b = json.loads(raw or b'{}')
    except ValueError: b = {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode('utf-8', 'ignore')).items()}
    b = b if isinstance(b, dict) else {}
    nonce, status, token = str(b.get('requestId') or ''), str(b.get('status') or '')[:40], b.get('accessToken')
    ok = JSONResponse({'ok': True})
    if not truecaller.valid_nonce(nonce): return ok
    now = int(time.time())
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        r = c.execute('SELECT status, created_at FROM truecaller_requests WHERE nonce=?', (nonce,)).fetchone()
        if not r or r['status'] not in truecaller.OPEN or now - r['created_at'] > truecaller.REQUEST_LIFE: return ok
        if isinstance(token, str) and 8 <= len(token) <= 4096:
            ep = truecaller.safe_endpoint(b.get('endpoint'))
            if not ep:
                c.execute("UPDATE truecaller_requests SET status='failed',detail='bad_endpoint',updated_at=? WHERE nonce=?", (now, nonce)); c.commit(); return ok
            c.execute("UPDATE truecaller_requests SET status='token',updated_at=? WHERE nonce=?", (now, nonce)); c.commit()
            bg.add_task(truecaller_fetch, nonce, token, ep)
        elif status == 'flow_invoked':
            c.execute("UPDATE truecaller_requests SET status='invoked',updated_at=? WHERE nonce=? AND status='new'", (now, nonce)); c.commit()
        elif status:
            c.execute('UPDATE truecaller_requests SET status=?,detail=?,updated_at=? WHERE nonce=?', ('rejected' if status == 'user_rejected' else 'failed', status, now, nonce)); c.commit()
    return ok

@app.post('/api/auth/truecaller/poll')
async def truecaller_poll(req: Request):
    """The login page asks for the result of its own request. On `verified` this logs the browser in, once."""
    same_origin(req)
    limit('tc-poll:' + ip(req), 1500, 3600)
    try: body = await req.json()
    except ValueError: body = {}
    body = body if isinstance(body, dict) else {}
    nonce = str(body.get('nonce') or '')
    if not truecaller.valid_nonce(nonce): raise HTTPException(400, 'Unknown Truecaller request.')
    link_user = user(req, need=True) if body.get('link') else None
    secret, now = req.cookies.get(truecaller.COOKIE) or '', int(time.time())
    no_store = {'Cache-Control': 'no-store'}
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        r = c.execute('SELECT * FROM truecaller_requests WHERE nonce=?', (nonce,)).fetchone()
        if not r or not hmac.compare_digest(r['browser_hash'], truecaller.browser_hash(secret)): raise HTTPException(404, 'This Truecaller request has ended. Please try again.')
        st, age = r['status'], now - r['created_at']
        if (st in truecaller.OPEN + ('token',) and age > truecaller.REQUEST_LIFE) or (st == 'verified' and age > 2 * truecaller.REQUEST_LIFE): st = 'expired'
        if st != 'verified':
            return JSONResponse({'status': {'new': 'waiting', 'invoked': 'opened', 'token': 'checking'}.get(st, st)}, headers=no_store)
        if link_user: link_user = dict(c.execute('SELECT * FROM users WHERE id=?', (link_user['id'],)).fetchone())
        uid, u = bind_phone(c, r['phone'], link_user, req, now, name=r['name'])
        c.execute("UPDATE truecaller_requests SET status='used',phone=NULL,name=NULL,updated_at=? WHERE nonce=?", (now, nonce))
        c.commit()
    phone_login_events(uid, u, link_user, 'truecaller', req, now)
    resp = JSONResponse({'status': 'verified', 'ok': True, 'new_user': not bool(u or link_user), 'uid': uid}, headers=no_store)
    start_session(resp, uid); return resp

# ---------- Google login ----------
def google_redirect(destination):
    return RedirectResponse(destination, status_code=303,
                            headers={'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer'})

@app.get('/api/auth/google/start')
def google_start(req: Request, next: str = '/app/', link: bool = False):
    if not E('GOOGLE_CLIENT_ID'): return RedirectResponse('/login/?error=google_not_ready')
    link_uid = user(req, need=True)['id'] if link else 0
    state = secrets.token_urlsafe(24)
    nxt = next if next.startswith('/') and not next.startswith('//') and '\\' not in next and '|' not in next and not any(ord(c)<32 for c in next) else '/app/'
    url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode({'client_id': E('GOOGLE_CLIENT_ID'), 'redirect_uri': f'{SITE}/api/auth/google/callback', 'response_type': 'code', 'scope': 'openid email profile', 'state': state, 'prompt': 'select_account'})
    resp = google_redirect(url); resp.set_cookie('hf_g', f'{state}|{nxt}|{link_uid}', max_age=600, httponly=True, secure=True, samesite='lax', path='/api/auth/google'); return resp

@app.get('/api/auth/google/callback')
async def google_cb(req: Request, code: str = '', state: str = ''):
    parts = (req.cookies.get('hf_g') or '').split('|')
    st, nxt = (parts + ['', ''])[:2]
    link_uid = int(parts[2]) if len(parts)==3 and parts[2].isdigit() else 0
    nxt = nxt if nxt.startswith('/') and not nxt.startswith('//') and '\\' not in nxt and not any(ord(c)<32 for c in nxt) else '/app/'
    def failed(reason):
        params={'error':reason,'next':nxt}
        if link_uid: params['verify']='1'
        return google_redirect('/login/?'+urllib.parse.urlencode(params))
    current = user(req)
    if link_uid and (not current or current['id'] != link_uid): return failed('link_session')
    if not code or not st or not hmac.compare_digest(st, state):
        # Changing browser view can revisit Google's return after hf_g was
        # cleared. Honor the existing session without exchanging the code.
        if current and code and state and not st:
            return google_redirect('/app/')
        return failed('google')
    async with httpx.AsyncClient(timeout=10) as h:
        t = await h.post('https://oauth2.googleapis.com/token', data={'code': code, 'client_id': E('GOOGLE_CLIENT_ID'), 'client_secret': E('GOOGLE_CLIENT_SECRET'), 'redirect_uri': f'{SITE}/api/auth/google/callback', 'grant_type': 'authorization_code'})
        if t.status_code != 200: return failed('google')
        info = (await h.get('https://openidconnect.googleapis.com/v1/userinfo', headers={'Authorization': 'Bearer ' + t.json()['access_token']})).json()
    sub, email, name = info.get('sub'), info.get('email'), info.get('name')
    if not sub or not email or info.get('email_verified') is not True: return failed('google_unverified')
    now = int(time.time())
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        if link_uid: current=dict(c.execute('SELECT * FROM users WHERE id=?',(link_uid,)).fetchone())
        u = c.execute('SELECT id FROM users WHERE google_sub=?', (sub,)).fetchone()
        if link_uid:
            uid = link_uid
            if current.get('google_sub') and current['google_sub'] != sub: return failed('identity_conflict')
            try:
                if u and u['id'] != uid: merge_users(c,uid,u['id'])
                c.execute('UPDATE users SET google_sub=?,email=?,name=COALESCE(name,?),google_verified=1 WHERE id=?', (sub,email,name,uid))
            except ValueError: return failed('identity_conflict')
        else:
            uid = u['id'] if u else c.execute('INSERT INTO users(google_sub,email,name,google_verified,created_at,src) VALUES(?,?,?,1,?,?)', (sub,email,name,now,src_of(req))).lastrowid
            c.execute('UPDATE users SET google_verified=1,email=? WHERE id=?', (email,uid))
        c.commit()
    if link_uid: ph('identity_linked',uid,{'method':'google'})
    if not u and not link_uid: ph('user_signed_up', uid, {'method': 'google', **src_props(src_of(req))}, set_once={'signup_method': 'google', 'signed_up_at': now, 'src_first': src_props(src_of(req))['src_first']})
    ph('user_logged_in', uid, {'method': 'google', 'new_user': not bool(u or link_uid)}, set_={'last_login_method': 'google'})
    dest = nxt if nxt.startswith('/') and not nxt.startswith('//') and '\\' not in nxt and not any(ord(c)<32 for c in nxt) else '/app/'
    dest += ('&' if '?' in dest else '?') + 'login=google' + ('' if u or link_uid else '&new=1')
    resp = google_redirect(dest); start_session(resp, uid); resp.delete_cookie('hf_g', path='/api/auth/google'); return resp

@app.post('/api/logout')
def logout(req: Request):
    tok = req.cookies.get(COOKIE)
    if tok:
        with closing(db()) as c: c.execute('DELETE FROM sessions WHERE token=?', (tok,)); c.commit()
    resp = JSONResponse({'ok': True}); resp.delete_cookie(COOKIE, path='/'); return resp

# ---------- saves, views, interest ----------
@app.post('/api/save')
async def save(req: Request):
    u = user(req, need=True); b = await req.json(); lid = str(b.get('id', ''))
    if lid not in locked(): raise HTTPException(404, 'Unknown place.')
    with closing(db()) as c:
        if b.get('on', True): c.execute('INSERT OR IGNORE INTO saves VALUES(?,?,?)', (u['id'], lid, int(time.time())))
        else: c.execute('DELETE FROM saves WHERE user_id=? AND listing_id=?', (u['id'], lid))
        c.commit()
    return {'ok': True}

@app.post('/api/view')
async def view(req: Request):
    b = await req.json(); lid = str(b.get('id', ''))
    if lid not in locked(): return {'ok': False}
    try: limit(f'view:{ip(req)}:{lid}', 1, 6 * 3600)
    except HTTPException: return {'ok': True}
    day = time.strftime('%Y-%m-%d')
    with closing(db()) as c:
        c.execute('INSERT INTO views VALUES(?,?,1) ON CONFLICT(listing_id, day) DO UPDATE SET n=n+1', (lid, day)); c.commit()
    return {'ok': True}

@app.get('/api/stats')
def stats():
    week = time.strftime('%Y-%m-%d', time.localtime(time.time() - 7 * 86400))
    with closing(db()) as c:
        saves = {r['listing_id']: r['n'] for r in c.execute('SELECT listing_id, COUNT(*) n FROM saves GROUP BY listing_id')}
        views = {r['listing_id']: r['n'] for r in c.execute('SELECT listing_id, SUM(n) n FROM views WHERE day>=? GROUP BY listing_id', (week,))}
        taken_n = {r['listing_id']: r['n'] for r in c.execute('SELECT listing_id, COUNT(*) n FROM taken GROUP BY listing_id')}
    L = locked()
    saves = {k: v for k, v in saves.items() if k in L}; views = {k: v for k, v in views.items() if k in L}; taken_n = {k: v for k, v in taken_n.items() if k in L}
    return JSONResponse({'saves': saves, 'views7': views, 'taken': taken_n}, headers={'Cache-Control': 'public, max-age=60'})

# ---------- the locked part of a listing ----------
def has_phone(lid):
    """Owner, 8 Dec 2026: a place with a phone number (or the same poster's number from another post) versus a
    "message only" place. The public card says the same (`ph`), so this is not a secret."""
    d = locked().get(lid) or {}
    return any(re.fullmatch(r'\d{10}', str(p.get('phone') or '')) for p in d.get('people') or []) or bool(d.get('phones'))

@app.get('/api/listing/{lid}')
def listing(lid: str, req: Request):
    d = locked().get(lid)
    if not d: raise HTTPException(404, 'Unknown place.')
    phone = has_phone(lid)
    u = user(req)
    if not u:
        if lid in withheld_listings(): return JSONResponse({'need':'review','review_hold':True},status_code=503)
        return JSONResponse({'need': 'login', 'phone': phone}, status_code=401)
    ok, _ = entitled(u['id'], lid)
    if lid in withheld_listings() and not ok:return JSONResponse({'need':'review','review_hold':True},status_code=503)
    if not ok: return JSONResponse({'need': 'pay', 'plans': PLANS, 'phone': phone}, status_code=402)
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        if pass_access(c, u['id'], lid, int(time.time())) == 'limit':
            c.rollback()
            ph('tenant_lead_limit_reached', u['id'], {'item_id': lid, 'limit': PASS_LIMIT})
            return JSONResponse({'need': 'limit', 'limit': PASS_LIMIT, 'used': PASS_LIMIT, 'plans': PLANS, 'phone': phone}, status_code=402)
        c.execute('INSERT INTO access_views VALUES(?,?,?) ON CONFLICT(user_id,listing_id) DO UPDATE SET at=excluded.at',(u['id'],lid,int(time.time())));c.commit()
    return {**{k: v for k, v in d.items() if k != 'pid'}, 'review_hold':lid in withheld_listings()}

# ---------- payments (Razorpay) ----------
def rz_auth(): return (E('RAZORPAY_KEY_ID'), E('RAZORPAY_KEY_SECRET'))

PASS_LIMIT = 25   # owner, 1 Dec 2026: places a NEW All Access or Concierge pass opens in its 90 days

def place_key(lid):
    """One place counts once: reposts of the same place share its permanent place id (files mode: the listing code)."""
    try: info = placedb.info(BASE, lid)
    except Exception: info = None
    return (info or {}).get('place') or lid

def pass_access(c, uid, lid, now):
    """'ok' or 'limit'. Caller checked entitled() and holds BEGIN IMMEDIATE. Records the place against a limited pass."""
    rows = c.execute('SELECT id,kind,listing_id,expires_at,place_limit FROM entitlements WHERE user_id=? AND expires_at>?', (uid, now)).fetchall()
    if any(r['kind'] != 'all' and r['listing_id'] == lid for r in rows): return 'ok'
    passes = [r for r in rows if r['kind'] == 'all']
    if not passes or any(r['place_limit'] is None for r in passes): return 'ok'
    if not has_phone(lid): return 'ok'   # owner, 8 Dec 2026: a message-only place does not use one of the 25 places
    key = place_key(lid); ids = [r['id'] for r in passes]
    if c.execute(f'SELECT 1 FROM pass_opens WHERE place_key=? AND entitlement_id IN ({",".join("?" * len(ids))})', (key, *ids)).fetchone(): return 'ok'
    for r in sorted(passes, key=lambda r: r['expires_at']):
        if c.execute('SELECT COUNT(*) FROM pass_opens WHERE entitlement_id=?', (r['id'],)).fetchone()[0] < r['place_limit']:
            c.execute('INSERT OR IGNORE INTO pass_opens VALUES(?,?,?,?)', (r['id'], key, lid, now)); return 'ok'
    return 'limit'

def grant(c, uid, plan, lid, order_id):
    if c.execute('SELECT 1 FROM entitlements WHERE order_id=?', (order_id,)).fetchone(): return
    exp = int(time.time()) + PLANS[plan]['days'] * 86400
    one = plan in SINGLE
    c.execute('INSERT INTO entitlements(user_id, kind, listing_id, city, expires_at, order_id, place_limit) VALUES(?,?,?,?,?,?,?)', (uid, 'one' if one else 'all', lid if one else None, 'Bangalore', exp, order_id, None if one else PASS_LIMIT))
    if plan in CONCIERGE:
        now = int(time.time())
        c.execute('INSERT OR IGNORE INTO concierge VALUES(?,?,?,?,?,?)', (order_id, uid, 'new', None, now, now))

def offers_for(uid, lid=None):
    # Compatibility for older callers; monetary quotes always come from /api/offers.
    with closing(db()) as c: q=retention.catalog(c,uid,['user:'+str(uid)],lid or '',int(time.time()),E('CONCIERGE_ON')=='1',renew=False)
    return {p:p in q for p in PLANS}

def quote_actor(req,response):
    device=trial_device(req) or secrets.token_hex(24)
    if not trial_device(req):response.set_cookie('hf_d',device+'.'+_trial_key('device-cookie',device),max_age=365*86400,httponly=True,secure=True,samesite='lax',path='/')
    return _trial_key('offer',device)

_founder_hold_check=0
async def refresh_founder_holds():
    """Read provider evidence before releasing hour-old unpaid holds. Never initiate a charge."""
    global _founder_hold_check
    now=int(time.time())
    if now-_founder_hold_check<60:return
    _founder_hold_check=now
    with closing(db()) as c:
        seats=c.execute('SELECT user_id FROM founder_seats WHERE paid_at IS NULL AND reserved_at<?',(now-3600,)).fetchall()
        orders={r['user_id']:[dict(p) for p in c.execute('SELECT order_id FROM payments WHERE user_id=? AND acquisition_cohort=?',(r['user_id'],founders.COHORT))] for r in seats}
    import asyncio
    async def check(uid,rows):
        if not rows:return uid,False # An unknown provider-create result must not be guessed.
        async with httpx.AsyncClient(timeout=6) as h:
            for row in rows:
                r=await h.get('https://api.razorpay.com/v1/orders/'+row['order_id']+'/payments',auth=rz_auth())
                if r.status_code!=200 or any(p.get('status')!='failed' for p in r.json().get('items',[])):return uid,False
        return uid,True
    results=await asyncio.gather(*(asyncio.wait_for(check(uid,rows),10) for uid,rows in orders.items()),return_exceptions=True)
    for result in results:
        if isinstance(result,Exception) or not result[1]:continue
        uid=result[0]
        with closing(db()) as c:
            c.execute('BEGIN IMMEDIATE')
            # A webhook may have confirmed payment while the provider reads were in flight.
            if not c.execute("SELECT 1 FROM payments WHERE user_id=? AND status='paid'",(uid,)).fetchone():
                c.execute('DELETE FROM founder_seats WHERE user_id=? AND paid_at IS NULL AND reserved_at<?',(uid,now-3600))
            c.commit()

@app.get('/api/offers')
async def offers(req: Request,response:Response,listing_id: str = ''):
    response.headers['Cache-Control']='no-store'
    await refresh_founder_holds()
    u=user(req);actor=quote_actor(req,response)
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        now=int(time.time())
        retention.bind_actor(c,u['id'] if u else None,[actor])
        q=retention.catalog(c,u['id'] if u else None,[actor],listing_id,now,E('CONCIERGE_ON')=='1')
        state=None if any(x.get('founder_offer') for x in q.values()) else retention.offer_state(c,u['id'] if u else None,[actor],now);c.commit()
    if listing_id and not has_phone(listing_id): q={k:v for k,v in q.items() if k not in SINGLE}   # owner, 8 Dec 2026: Single only with a phone number
    return dict({p:p in q for p in PLANS},quotes=q,offer_state=state,pricing_version=retention.VERSION,server_time=now)

@app.post('/api/offers/retain')
async def retain(req:Request,response:Response):
    u=user(req);b=await req.json();uid=u['id'] if u else None
    actor=quote_actor(req,response);lid=str(b.get('listing_id') or '')
    limit('retain:'+actor,12,3600)
    if lid in withheld_listings():raise HTTPException(409,'This listing is under review. Please choose another place.')
    if lid and (lid not in live_places() or lid in closed_ids()):raise HTTPException(409,'This place is no longer available. Try another match.')
    reason=b.get('reason')
    pending=None
    with closing(db()) as c:
        if reason in ('checkout','return'):
            if not uid:raise HTTPException(401,'Sign in to check your payment first.')
            pending=c.execute("SELECT * FROM payments WHERE order_id=? AND user_id=? AND status='created'",(b.get('order_id'),uid)).fetchone()
            if not pending:raise HTTPException(400,'Check an unfinished payment before requesting this offer.')
        elif uid:
            pending=c.execute("SELECT * FROM payments WHERE user_id=? AND status='created' AND created_at>? ORDER BY created_at DESC LIMIT 1",(uid,int(time.time())-86400)).fetchone()
    if pending:
        state=await pay_status(pending['order_id'],req)
        if state['status']!='unpaid':return JSONResponse({'detail':'We are checking your earlier payment. Please do not pay again yet.','code':'payment_unresolved','order_id':pending['order_id']},status_code=409)
    focus=b.get('offer_tier') or ('concierge' if reason in ('checkout','return') and pending and retention.FAMILY.get(pending['plan'])=='concierge' else 'month')
    if focus not in ('month','concierge'):raise HTTPException(400,'Choose All Access or Concierge.')
    try:
        with closing(db()) as c:
            c.execute('BEGIN IMMEDIATE')
            now=int(time.time());current=retention.catalog(c,uid,[actor],lid,now,E('CONCIERGE_ON')=='1')
            direct_concierge=bool(pending and retention.FAMILY.get(pending['plan'])=='concierge' and reason in ('checkout','return'))
            prior_offer=any(q['offer_id'] and q['tier'] in ('month','concierge') for q in current.values())
            if focus=='concierge' and not (direct_concierge or prior_offer):raise ValueError('Open your All Access offer, or review your unfinished Concierge checkout first.')
            q=retention.grant_offers(c,uid,actor,[actor],lid,now,reason,E('CONCIERGE_ON')=='1',focus)
            concierge_available=any(x['tier']=='concierge' for x in q.values())
            month_available=any(x['tier']=='month' for x in q.values())
            state=retention.offer_state(c,uid,[actor],now)
            q={p:x for p,x in q.items() if not x['offer_id'] or x['tier']==focus};c.commit()
    except ValueError as ex:raise HTTPException(400,str(ex))
    ph('retention_offer_eligible',uid or actor,{'reason':reason,'tiers':list({x['tier'] for x in q.values() if x['offer_id']})})
    return {'quotes':q,'offer_state':state,'offer_tier':focus,'concierge_available':concierge_available,'month_available':month_available,'pricing_version':retention.VERSION,'server_time':int(time.time())}

@app.post('/api/pay/order')
async def pay_order(req: Request):
    u = user(req, need=True); limit('pay:' + str(u['id']), 30, 3600); b = await req.json(); plan = b.get('plan'); lid = str(b.get('listing_id') or '')
    if plan not in PLANS: raise HTTPException(400, 'Unknown plan.')
    if lid and (lid not in live_places() or lid in closed_ids()): raise HTTPException(409, 'This place is no longer available. Please choose another place.')
    if plan in SINGLE:
        with closing(db()) as c: covered = retention._has(c, u['id'], 'one', int(time.time()), lid)
        if covered: raise HTTPException(409,'You already have access to this place.')
    if plan in SINGLE and lid not in locked(): raise HTTPException(400, 'Pick a place to unlock.')
    if plan in SINGLE and not has_phone(lid): raise HTTPException(409, 'Single is for places with a phone number. This place is message only: choose All Access, or a place that shows "Phone number".')
    with closing(db()) as c:
        try:q=retention.order_quote(c,u['id'],[quote_actor(req,Response())],lid,plan,int(time.time()),E('CONCIERGE_ON')=='1',b.get('expected_amount'),b.get('offer_id'),b.get('pricing_version'))
        except ValueError as ex:raise HTTPException(409,str(ex))
        pending=c.execute("SELECT order_id FROM payments WHERE user_id=? AND status='created' AND created_at>? ORDER BY created_at DESC LIMIT 1",(u['id'],int(time.time())-86400)).fetchone()
    if pending:
        state=await pay_status(pending['order_id'],req)
        if state['status'] not in ('unpaid',):raise HTTPException(409,'Your previous payment needs checking. Open your account before paying again.')
    if not E('RAZORPAY_KEY_ID'): raise HTTPException(503, 'Payments open very soon. Please check back in a little while.')
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        try:
            q=retention.order_quote(c,u['id'],[quote_actor(req,Response())],lid,plan,int(time.time()),E('CONCIERGE_ON')=='1',b.get('expected_amount'),b.get('offer_id'),b.get('pricing_version'))
            if q.get('acquisition_cohort'): founders.reserve(c,u['id'],int(time.time()))
            c.commit()
        except ValueError as ex:raise HTTPException(409,str(ex))
    amt = q['amount']
    async with httpx.AsyncClient(timeout=15) as h:
        r = await h.post('https://api.razorpay.com/v1/orders', auth=rz_auth(), json={'amount': amt, 'currency': 'INR', 'receipt': f'hf-{u["id"]}-{int(time.time())}', 'notes': {'user_id': str(u['id']), 'plan': plan, 'listing_id': lid, 'site': 'hiflatmate.com', 'acquisition_cohort': q.get('acquisition_cohort','')}})
    if r.status_code != 200:
        if q.get('acquisition_cohort'):
            with closing(db()) as c: founders.release_unissued(c,u['id']);c.commit()
        raise HTTPException(502, 'Payment could not start. Please try again.')
    o = r.json(); now = int(time.time())
    src = src_of(req)
    if not src:   # no ad cookie in this browser (cleared, other device): fall back to the source saved when the user signed up
        with closing(db()) as c: src = (c.execute('SELECT src FROM users WHERE id=?', (u['id'],)).fetchone() or [None])[0]
    with closing(db()) as c:
        c.execute('INSERT INTO payments(order_id,user_id,plan,listing_id,amount,status,payment_id,created_at,updated_at,src,policy_version,product_total,credit_order_id,offer_id,pricing_version,acquisition_cohort) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(o['id'],u['id'],plan,lid or None,amt,'created',None,now,now,src,q['policy_version'],q['total'],q['credit_order_id'],q['offer_id'],q['pricing_version'],q.get('acquisition_cohort')));c.commit()
    ph('order_created', u['id'], {'order_id': o['id'], 'plan': plan, 'item_id': lid or None, 'value': amt / 100, 'currency': 'INR', 'acquisition_cohort':q.get('acquisition_cohort'), **src_props(src)})
    return {'order_id': o['id'], 'key_id': E('RAZORPAY_KEY_ID'), 'amount': amt, 'currency': 'INR', 'description': PLANS[plan]['label'], 'quote':q,'policy':retention.policy_summary(dict(plan=plan,policy_version=q['policy_version'])),'prefill': payment_prefill(u),'server_time':int(time.time())}

@app.post('/api/pay/verify')
async def pay_verify(req: Request):
    u = user(req, need=True); b = await req.json()
    oid, pid, sig = b.get('razorpay_order_id', ''), b.get('razorpay_payment_id', ''), b.get('razorpay_signature', '')
    good = hmac.new(E('RAZORPAY_KEY_SECRET').encode(), f'{oid}|{pid}'.encode(), 'sha256').hexdigest()
    if not hmac.compare_digest(good, sig): raise HTTPException(400, 'We could not confirm this payment. If money left your account, write to us.')
    with closing(db()) as c:
        row = c.execute('SELECT * FROM payments WHERE order_id=? AND user_id=?', (oid,u['id'])).fetchone()
    if not row: raise HTTPException(404,'Order not found.')
    async with httpx.AsyncClient(timeout=15) as h:
        response = await h.get(f'https://api.razorpay.com/v1/payments/{pid}', auth=rz_auth())
        p = response.json() if response.status_code==200 else {}
        matches = p.get('order_id')==oid and p.get('amount')==row['amount'] and p.get('currency')=='INR'
        if matches and p.get('status')=='authorized':
            cp = await h.post(f'https://api.razorpay.com/v1/payments/{pid}/capture', auth=rz_auth(), json={'amount':row['amount'],'currency':'INR'})
            if cp.status_code==200: p=cp.json()
    if p.get('order_id')!=oid or p.get('amount')!=row['amount'] or p.get('currency')!='INR' or p.get('status')!='captured':
        raise HTTPException(400,'We could not confirm this payment. If money left your account, write to us.')
    complete_payment(oid,pid,'verify',req)
    return payment_summary(oid,u['id'])


def complete_payment(oid,pid,via,req=None):
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM payments WHERE order_id=?',(oid,)).fetchone()
        if not row or row['status']=='refunded': return
        first = row['status'] != 'paid'
        acquired = not c.execute("SELECT 1 FROM payments WHERE user_id=? AND status='paid'",(row['user_id'],)).fetchone()
        if first:
            c.execute("UPDATE payments SET status='paid',payment_id=?,updated_at=? WHERE order_id=?",(pid,int(time.time()),oid))
            grant(c,row['user_id'],row['plan'],row['listing_id'],oid)
            founders.complete(c,row,int(time.time()))
            c.execute('INSERT OR IGNORE INTO payment_receipts VALUES(?,NULL)',(oid,))
        c.commit()
        row=c.execute('SELECT * FROM payments WHERE order_id=?',(oid,)).fetchone()
    if first:
        notify_paid_order(row,via,acquired,req)


def notify_paid_order(row,via,acquired,req=None):
    oid=row['order_id']
    props={'order_id':oid,'plan':row['plan'],'item_id':row['listing_id'],'value':row['amount']/100,'currency':'INR','via':via,'acquisition_cohort':row['acquisition_cohort'],**src_props(row['src'])}
    ph('payment_captured',row['user_id'],props,set_={'paid':True,'plan':row['plan'],**({'acquisition_cohort':row['acquisition_cohort'],'founder_member':True} if row['acquisition_cohort'] else {})})
    if acquired: ph('customer_acquired',row['user_id'],props)
    if via!='lead_link': capi_purchase(row['user_id'],row,req)
    if row['plan'] in CONCIERGE:
        with closing(db()) as c: cu=c.execute('SELECT * FROM users WHERE id=?',(row['user_id'],)).fetchone()
        if cu: concierge_notify(dict(cu),row)
    import threading; threading.Thread(target=send_receipts,daemon=True).start()


lead_checkout = lead_payments.LeadPayments(db,E,SITE,user,grant,notify_paid_order,retention.POLICY,retention.GUARANTEE)
lead_payments.register(app,lead_checkout,limit,ip)


def payment_summary(oid,uid):
    with closing(db()) as c:
        r=c.execute('SELECT * FROM payments WHERE order_id=? AND user_id=?',(oid,uid)).fetchone()
        if not r: raise HTTPException(404,'Order not found.')
        ent=c.execute('SELECT expires_at FROM entitlements WHERE order_id=?',(oid,)).fetchone()
    return {'ok':r['status']=='paid','status':r['status'],'order_id':oid,'plan':r['plan'],'label':PLANS[r['plan']]['label'],
            'amount':r['amount'],'listing_id':r['listing_id'],'expires_at':ent['expires_at'] if ent else None,'brief':r['plan'] in CONCIERGE,'policy':retention.policy_summary(r),'product_total':r['product_total'],'credit_order_id':r['credit_order_id'],'acquisition_cohort':r['acquisition_cohort']}


@app.get('/api/pay/status/{oid}')
async def pay_status(oid:str,req:Request):
    u=user(req,need=True); limit('pay-status:'+str(u['id']),120,600)
    result=payment_summary(oid,u['id'])
    if result['ok'] or result['status']=='refunded': return result
    try:
        async with httpx.AsyncClient(timeout=10) as h:
            response=await h.get(f'https://api.razorpay.com/v1/orders/{oid}/payments',auth=rz_auth())
        if response.status_code != 200: return dict(result,status='unknown')
        items=response.json().get('items',[])
        for p in items:
            matches=p.get('order_id')==oid and p.get('amount')==result['amount'] and p.get('currency')=='INR'
            if matches and p.get('status')=='authorized':
                # The buyer already authorized this payment. Recover a lost SDK callback using provider evidence.
                async with httpx.AsyncClient(timeout=10) as h:
                    captured=await h.post(f"https://api.razorpay.com/v1/payments/{p['id']}/capture",auth=rz_auth(),json={'amount':result['amount'],'currency':'INR'})
                cp=captured.json() if captured.status_code==200 else {}
                if cp.get('order_id')==oid and cp.get('amount')==result['amount'] and cp.get('currency')=='INR' and cp.get('status')=='captured':p=cp
            if matches and p.get('status')=='captured':
                complete_payment(oid,p['id'],'recovery',req); return payment_summary(oid,u['id'])
        pending=any(p.get('status') in ('authorized','created') for p in items)
        return dict(result,status='pending' if pending else 'unpaid',can_offer=not pending)
    except Exception: return dict(result,status='unknown')


@app.get('/api/orders')
def orders(req:Request):
    u=user(req,need=True)
    with closing(db()) as c:
        rows=c.execute("SELECT p.*,e.expires_at FROM payments p LEFT JOIN entitlements e ON e.order_id=p.order_id WHERE p.user_id=? AND p.status IN ('paid','refunded') ORDER BY p.updated_at DESC LIMIT 30",(u['id'],)).fetchall()
        pending=c.execute("SELECT order_id,listing_id,plan,created_at FROM payments WHERE user_id=? AND status='created' AND created_at>? ORDER BY created_at DESC LIMIT 1",(u['id'],int(time.time())-86400)).fetchone()
    return {'orders':[dict(order_id=r['order_id'],status=r['status'],plan=r['plan'],amount=r['amount'],listing_id=r['listing_id'],expires_at=r['expires_at'],label=PLANS[r['plan']]['label'],policy=retention.policy_summary(r)) for r in rows],'pending':dict(pending) if pending else None}

@app.post('/api/pay/webhook')
async def pay_webhook(req:Request):
    raw=await req.body();sec=E('RAZORPAY_WEBHOOK_SECRET')
    if not sec or not hmac.compare_digest(hmac.new(sec.encode(),raw,'sha256').hexdigest(),req.headers.get('x-razorpay-signature','')): raise HTTPException(400,'bad signature')
    ev=json.loads(raw)
    if ev.get('event') in ('payment.captured','order.paid'):
        p=ev.get('payload',{}).get('payment',{}).get('entity',{})
        with closing(db()) as c: row=c.execute('SELECT * FROM payments WHERE order_id=?',(p.get('order_id'),)).fetchone()
        if row and p.get('status')=='captured' and p.get('amount')==row['amount'] and p.get('currency')=='INR': complete_payment(row['order_id'],p['id'],'webhook')
        elif not row and not broker.webhook(p) and not broker_links.webhook(p): lead_checkout.webhook(p)
    return {'ok':True}

# ---------- email (SES) and alerts ----------
def send_mail(to, subject, html, text):
    if not E('AWS_ACCESS_KEY_ID'): return False
    import boto3
    ses = boto3.client('sesv2', region_name=E('AWS_REGION', 'ap-south-1'), aws_access_key_id=E('AWS_ACCESS_KEY_ID'), aws_secret_access_key=E('AWS_SECRET_ACCESS_KEY'))
    ses.send_email(FromEmailAddress=E('MAIL_FROM', 'HiFlatmate <alerts@hiflatmate.com>'), Destination={'ToAddresses': [to]}, ReplyToAddresses=['support@hiflatmate.com'],
                   Content={'Simple': {'Subject': {'Data': subject}, 'Body': {'Html': {'Data': html}, 'Text': {'Data': text}}}})
    return True

# ---------- upsell ladder: "We find it for you", "already taken" marks, "did you find a place?" (sales plan, 20 Nov 2026) ----------
OPS_MAIL = 'support@hiflatmate.com'

def _mail_bg(to, subject, text):
    def go():
        try: send_mail(to, subject, '<pre style="font:14px/1.5 Arial,sans-serif;white-space:pre-wrap">' + html_esc(text) + '</pre>', text)
        except Exception as e: print('mail failed', type(e).__name__, e)
    import threading; threading.Thread(target=go, daemon=True).start()

def concierge_notify(u, row):
    """A "We find it for you" payment: tell the team at once. The buyer's brief follows from the form (/api/concierge/brief)."""
    ph('concierge_bought', u['id'], {'order_id': row['order_id'], 'plan': row['plan'], 'value': row['amount'] / 100})
    _mail_bg(OPS_MAIL, f"We find it for you: new order {row['order_id']}",
             f"Plan: {row['plan']} (Rs {row['amount'] // 100})\nUser: u_{u['id']} {u.get('name') or ''}\nEmail: {u.get('email') or '-'}\nPhone: {u.get('phone') or '-'}\n\n"
             "Promise: a shortlist of up to 5 places that are still free, within 48 hours, and help to book visits.\nThe brief follows in a second email when the buyer fills the form.")

@app.post('/api/concierge/brief')
async def concierge_brief(req: Request):
    u=user(req,need=True);b=await req.json();now=int(time.time())
    keep=('office','areas','budget','move_in','kind','for','food','phone','notes','callback_window')
    brief={k:str(b.get(k) or '').strip()[:400] for k in keep if b.get(k)}
    with closing(db()) as c:
        r=c.execute("SELECT p.*,s.brief FROM payments p JOIN concierge s ON s.order_id=p.order_id WHERE s.user_id=? AND (?='' OR s.order_id=?) AND p.status='paid' ORDER BY p.created_at DESC LIMIT 1",(u['id'],str(b.get('order_id') or ''),str(b.get('order_id') or ''))).fetchone()
        if not r:raise HTTPException(404,'Concierge order not found.')
        if r['policy_version']==retention.POLICY:
            if not all(brief.get(k) for k in ('areas','budget','move_in','kind','phone','callback_window')):raise HTTPException(400,'Add your areas, rent budget, move-in date, place type, phone and preferred callback time.')
            if not re.fullmatch(r'[1-9][0-9]{2,6}',brief['budget']):raise HTTPException(400,'Enter a monthly rent budget in rupees, using digits only.')
            if not re.fullmatch(r'(?:\+?91)?[6-9][0-9]{9}',re.sub(r'[\s()-]','',brief['phone'])):raise HTTPException(400,'Enter a valid Indian mobile number for your representative.')
        elif not brief:raise HTTPException(400,'Please add your requirements.')
        c.execute("UPDATE concierge SET brief=?,status=CASE WHEN status IN ('new','brief') THEN 'brief' ELSE status END,updated_at=? WHERE order_id=?",(json.dumps(brief),now,r['order_id']))
        retention.complete_brief(c,r['order_id'],now,brief)
        c.execute('UPDATE assisted_delivery SET callback_window=? WHERE order_id=?',(brief.get('callback_window'),r['order_id']));c.commit()
    ph('concierge_brief',u['id'],{'order_id':r['order_id'],'fields':len(brief)})
    _mail_bg(OPS_MAIL,'Concierge brief: '+r['order_id'],'Assign a representative. Call at the preferred time; shortlist within 48 hours. New-policy guarantee: '+retention.GUARANTEE+'\n\n'+ '\n'.join(f'{k}: {v}' for k,v in brief.items()))
    return {'ok':True,'order_id':r['order_id']}

@app.get('/api/concierge/service')
def concierge_service(req:Request,order_id:str=''):
    u=user(req,need=True)
    with closing(db()) as c:
        r=c.execute("SELECT p.*,s.brief,s.status FROM payments p JOIN concierge s ON s.order_id=p.order_id WHERE p.user_id=? AND p.status='paid' AND (?='' OR p.order_id=?) ORDER BY p.created_at DESC LIMIT 1",(u['id'],order_id,order_id)).fetchone()
        if not r:raise HTTPException(404,'Concierge order not found.')
        return retention.service_state(c,r,int(time.time()))

@app.post('/api/concierge/refund-request')
async def concierge_refund_request(req:Request):
    u=user(req,need=True);b=await req.json();now=int(time.time())
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        r=c.execute("SELECT p.*,s.brief,s.status FROM payments p JOIN concierge s ON s.order_id=p.order_id WHERE p.order_id=? AND p.user_id=? AND p.status='paid'",(str(b.get('order_id') or ''),u['id'])).fetchone()
        if not r:raise HTTPException(404,'Order not found.')
        state=retention.service_state(c,r,now)
        if state['refund_requested_at']:return {'ok':True,'already_requested':True}
        if not state['refund_eligible']:raise HTTPException(409,'The guarantee deadline has not passed, or both milestones are recorded. Contact support if a milestone is incorrect or for any other refund request.')
        c.execute('UPDATE assisted_delivery SET refund_requested_at=? WHERE order_id=?',(now,r['order_id']));c.commit()
    _mail_bg(OPS_MAIL,'Concierge guarantee refund request: '+r['order_id'],f"User u_{u['id']} requested the full Concierge payment of Rs {r['amount']/100:g}. Review delivery evidence and arrange the refund. No money has been moved automatically.")
    ph('assisted_refund_requested',u['id'],{'order_id':r['order_id'],'value':r['amount']/100})
    return {'ok':True}

@app.post('/api/taken')
async def mark_taken(req: Request):
    """An unlocked place is already rented: the buyer tells us. Two marks from different people mean the place is gone."""
    u = user(req, need=True); b = await req.json(); lid = str(b.get('id', ''))
    if lid not in locked(): raise HTTPException(404, 'Unknown place.')
    ok, _ = entitled(u['id'], lid)
    if not ok: raise HTTPException(403, 'Unlock the place first.')
    return save_feedback(u['id'],lid,'already_taken',None)

def survey_token(order_id): return hmac.new(E('SESSION_SECRET').encode(), f'survey:{order_id}'.encode(), 'sha256').hexdigest()[:24]

@app.get('/api/survey')
def survey(o: str = '', a: str = '', t: str = ''):
    """One click from the "Did you find a place?" email (rescue_send.py followup)."""
    if a not in ('yes', 'no') or not o or not hmac.compare_digest(survey_token(o), t): return _page(400, 'This link does not work', '<p>Please write to support@hiflatmate.com.</p>')
    with closing(db()) as c:
        row = c.execute('SELECT user_id FROM payments WHERE order_id=?', (o,)).fetchone()
        if not row: return _page(404, 'This link does not work', '<p>Please write to support@hiflatmate.com.</p>')
        c.execute('INSERT INTO survey VALUES(?,?,?,?) ON CONFLICT(order_id) DO UPDATE SET answer=excluded.answer, at=excluded.at', (o, row['user_id'], a, int(time.time()))); c.commit()
    ph('survey_answer', row['user_id'], {'order_id': o, 'found': a == 'yes'})
    if a == 'yes':
        return _page(200, 'Great, congratulations!', '<p>Thank you for telling us. If a friend is looking for a room, send them this link: '
                     '<a href="https://hiflatmate.com/?hf_m=referral">hiflatmate.com</a>.</p><p>Good luck in the new place.</p>')
    conc = offers_for(row['user_id']).get('up_concierge')
    return _page(200, 'Sorry, not yet', '<p>Thank you for telling us. New places come in every day. Open the app to see the newest ones.</p>'
                 + ('<p><b>We can do the calling for you.</b> We check which places are still free, send you a shortlist of up to 5 and help you book visits. '
                    'Your eligible earlier payment is credited. Review the current upgrade price before paying. <a class="btn pri" href="/app/?concierge=1">Ask us to find it</a></p>' if conc else '')
                 + '<p>Tell us what you need: reply to our email, or <a href="mailto:support@hiflatmate.com?body=Hi%20HiFlatmate%2C%20I%20have%20not%20found%20a%20place%20yet." data-wa>email our support team</a>.</p>')

def describe(f):
    """Short words for what an alert covers, for emails."""
    p = []
    if f.get('areas'): p.append(', '.join(f['areas']))
    if f.get('near'): p.append(f"{f['near'].get('radius') or 5:g} km of {f['near'].get('name')}")
    if f.get('max'): p.append(f"up to Rs {f['max']:,}")
    if f.get('dep'): p.append(f"deposit up to Rs {f['dep']:,}")
    if f.get('for'): p.append({'Female':'for women','Male':'for men','Any':'open to all'}.get(f['for'], 'preference not stated'))
    if f.get('by'): p.append('available now' if f['by'] == 'now' else 'move in by ' + f['by'])
    for k in ('kinds', 'bhk', 'homes', 'vibes', 'must'):
        if f.get(k): p.append(', '.join(f[k]))
    if f.get('q'): p.append('"' + f['q'] + '"')
    return ' · '.join(p) or 'all of Bangalore'

@app.post('/api/alerts')
async def add_alert(req: Request):
    u = user(req, need=True); b = await req.json()
    email = str(b.get('email') or u.get('email') or '').strip()
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}', email): raise HTTPException(400, 'Enter a valid email address.')
    limit('alert:' + str(u['id']), 10, 3600)
    f = {}
    for k in ('areas', 'kinds', 'bhk', 'homes', 'vibes', 'must'):
        v = b.get(k)
        if isinstance(v, list) and v: f[k] = [str(x)[:60] for x in v][:30]
    for k in ('max', 'dep'):
        if isinstance(b.get(k), (int, float)) and b[k] > 0: f[k] = int(b[k])
    if b.get('for') in ('Female', 'Male', 'Any'): f['for'] = b['for']
    if b.get('noDate') is False: f['noDate'] = False
    if b.get('by') == 'now' or (isinstance(b.get('by'), str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', b['by'])): f['by'] = b['by']
    if isinstance(b.get('q'), str) and b['q'].strip(): f['q'] = b['q'].strip()[:100]
    n = b.get('near')
    if isinstance(n, dict) and n.get('lat') is not None and n.get('lng') is not None:
        f['near'] = {'name': str(n.get('name') or '')[:80], 'lat': float(n['lat']), 'lng': float(n['lng']), 'radius': float(n.get('radius') or 5)}
    with closing(db()) as c:
        aid = c.execute('INSERT INTO alerts(user_id, email, city, filters, created_at) VALUES(?,?,?,?,?)', (u['id'], email, b.get('city', 'Bangalore'), json.dumps(f), int(time.time()))).lastrowid
        if not u.get('email'): c.execute('UPDATE users SET email=? WHERE id=?', (email, u['id']))
        c.commit()
    ph('alert_saved', u['id'], {'areas': len(f.get('areas') or []), 'near': bool(f.get('near')), 'max_rent': f.get('max')})
    areas = describe(f)
    try:
        send_mail(email, 'Your HiFlatmate alert is on', f'<p>Hi,</p><p>Your alert for <b>{html_esc(areas)}</b> in Bangalore is on. We email you when a new place that matches all of this comes up, at most once a day.</p><p><a href="{SITE}/app/">Open HiFlatmate</a></p><p style="color:#777;font-size:12px">To stop alerts, open HiFlatmate and turn the alert off.</p>',
                  f'Your alert for {areas} in Bangalore is on. We email you when a new place that matches all of this comes up, at most once a day. {SITE}/app/')
    except Exception: pass
    return {'ok': True, 'id': aid}

@app.get('/api/alerts/off')
def alert_off(a: int = 0, t: str = ''):
    good = hmac.new(E('SESSION_SECRET').encode(), f'alert-off:{a}'.encode(), 'sha256').hexdigest()[:32]
    if not a or not hmac.compare_digest(good, t): return RedirectResponse('/app/', status_code=303)
    with closing(db()) as c: c.execute('UPDATE alerts SET active=0 WHERE id=?', (a,)); c.commit()
    return Response('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Alert stopped · HiFlatmate</title>'
                    '<body style="font-family:Arial,sans-serif;max-width:480px;margin:60px auto;padding:0 16px;color:#232946"><h1 style="font-size:24px">Alert stopped</h1>'
                    '<p>You will not get emails for this alert any more.</p><p><a href="/app/" style="color:#232946;font-weight:700">Back to HiFlatmate</a></p></body>', media_type='text/html')

@app.delete('/api/alerts/{aid}')
def del_alert(aid: int, req: Request):
    u = user(req, need=True)
    with closing(db()) as c: c.execute('UPDATE alerts SET active=0 WHERE id=? AND user_id=?', (aid, u['id'])); c.commit()
    return {'ok': True}

# ---------- places and prompt search ----------
GAZ = {}
try: GAZ = json.load(open(f'{BASE}/data/places.json'))
except FileNotFoundError: pass

import asyncio
_NOM_LOCK = asyncio.Lock(); _NOM_LAST = [0.0]

async def _google_place(q):
    """Google Places (New) text search, used first when a working key is set (GOOGLE_PLACES_KEY)."""
    k = E('GOOGLE_PLACES_KEY')
    if not k: return None
    limit('gplaces-day', 2000, 86400)
    async with httpx.AsyncClient(timeout=10) as h:
        r = await h.post('https://places.googleapis.com/v1/places:searchText', headers={'X-Goog-Api-Key': k, 'X-Goog-FieldMask': 'places.displayName,places.location,places.shortFormattedAddress'},
                         json={'textQuery': q + ', Bengaluru', 'maxResultCount': 1, 'locationRestriction': {'rectangle': {'low': {'latitude': 12.70, 'longitude': 77.30}, 'high': {'latitude': 13.30, 'longitude': 77.95}}}})
    p = (r.json().get('places') or [None])[0] if r.status_code == 200 else None
    if not p: return None
    return {'name': p['displayName']['text'], 'area': (p.get('shortFormattedAddress') or '').split(',')[-2].strip() if ',' in (p.get('shortFormattedAddress') or '') else '', 'lat': p['location']['latitude'], 'lng': p['location']['longitude']}

async def _nominatim(q):
    async with _NOM_LOCK:                                   # one request per second, wait instead of failing
        gap = 1.1 - (time.time() - _NOM_LAST[0])
        if gap > 0: await asyncio.sleep(gap)
        _NOM_LAST[0] = time.time()
        async with httpx.AsyncClient(timeout=10, headers={'User-Agent': 'HiFlatmate/1.0 (https://hiflatmate.com)'}) as h:
            r = await h.get('https://nominatim.openstreetmap.org/search', params={'q': q + ', Bengaluru', 'format': 'json', 'limit': 1, 'viewbox': '77.30,13.30,77.95,12.70', 'bounded': 1, 'countrycodes': 'in'})
    res = r.json()[:1] if r.status_code == 200 else []
    if not res: return None
    parts = [x.strip() for x in res[0].get('display_name', '').split(',')]
    area = next((x for x in parts[1:4] if x and not x.lower().startswith(('bengaluru', 'bangalore')) and not x.isdigit()), '')
    return {'name': parts[0] or q.strip().title(), 'area': area, 'lat': float(res[0]['lat']), 'lng': float(res[0]['lon'])}

async def geocode(q):
    key = q.strip().lower()
    if not key: return None
    for name, v in GAZ.items():
        if key == name.lower() or (len(key) > 4 and key in name.lower()): return {'name': name, 'lat': v[0], 'lng': v[1]}
    with closing(db()) as c:
        r = c.execute('SELECT * FROM geocache WHERE q=?', (key,)).fetchone()
        if r: return json.loads(r['name']) if (r['name'] or '').startswith('{') else ({'name': r['name'], 'lat': r['lat'], 'lng': r['lng']} if r['lat'] is not None else None)
    out = None
    try: out = await _google_place(q)
    except Exception: out = None
    if not out:
        try: out = await _nominatim(q)
        except Exception: return None
    with closing(db()) as c:
        c.execute('INSERT OR REPLACE INTO geocache VALUES(?,?,?,?,?)', (key, out and out['lat'], out and out['lng'], json.dumps(out) if out else None, int(time.time()))); c.commit()
    return out

# ---------- reports, poster photos, old place addresses ----------
@app.post('/api/report')
async def report(req: Request):
    b = await req.json(); lid = str(b.get('id', ''))[:12]; reason = str(b.get('reason', ''))[:40]
    if lid not in locked(): raise HTTPException(404, 'Unknown place.')
    limit('report:' + ip(req), 10, 3600)
    u = user(req)
    with closing(db()) as c:
        c.execute('INSERT INTO reports(listing_id, reason, user_id, ip, at) VALUES(?,?,?,?,?)', (lid, reason, u['id'] if u else None, ip(req), int(time.time()))); c.commit()
    try: send_mail('support@hiflatmate.com', f'HiFlatmate report: {reason} {lid}', f'<p>Place {lid}: {reason}</p>', f'Place {lid}: {reason}')
    except Exception: pass
    return {'ok': True}

@app.get('/api/avatar/{key}')
def avatar(key: str, req: Request):
    if not re.fullmatch(r'[0-9a-f]{6,16}', key): raise HTTPException(404)
    fp = f'{BASE}/data/avatars/{key}.jpg'   # public since 19 Nov (owner): every visitor sees the poster photo
    if not os.path.exists(fp): raise HTTPException(404)
    return Response(open(fp, 'rb').read(), media_type='image/jpeg', headers={'Cache-Control': 'public, max-age=604800', 'X-Robots-Tag': 'noindex'})

def _ver():
    try: return open('/var/www/hiflatmate/assets/ver.txt').read().strip()
    except Exception: return '1'

def _page(status, title, body):
    return Response(f'<!doctype html><html lang="en-IN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>{title} · HiFlatmate</title>'
                    f'<link rel="stylesheet" href="/assets/fonts.css"><link rel="stylesheet" href="/assets/hf.css?v={_ver()}"></head><body>'
                    '<header class="hdr gut"><div class="wrap"><a class="logo" href="/"><span class="hi">hi</span>flatmate</a></div></header>'
                    f'<main class="page gut"><div class="wrap"><h1>{title}</h1>{body}</div></main></body></html>', status_code=status, media_type='text/html')

@app.get('/r/{sid}')
def short_link(sid: str):
    """The link people copy and share: /r/<id> opens the place page (or the place it moved to, or the app)."""
    sid = sid.strip('/').lower()[:6]
    if place_held(sid): return review_page()
    live = placedb.live(BASE); gone = placedb.gone(BASE)
    if sid in live: return RedirectResponse(live[sid], status_code=301)
    g = gone.get(sid) or {}
    if g.get('moved'): return RedirectResponse(g['moved'], status_code=301)
    if g.get('url'): return RedirectResponse(g['url'], status_code=301)   # the API answers 410 with similar places there
    if re.fullmatch(r'[a-z0-9]{6}', sid): return RedirectResponse(f'/app/?open={sid}', status_code=302)
    raise HTTPException(404)

def _place_redirect_or_refresh(target, requested_path):
    # Caddy reaches this fallback only when the static file is absent. Never redirect it to itself.
    if urllib.parse.urlsplit(target).path.rstrip('/') == requested_path.rstrip('/'):
        response = _page(503, 'This listing is being refreshed', '<p>Please try again shortly, or browse current places in Bangalore.</p><p><a class="btn pri" href="/bangalore/">See current places</a></p>')
        response.headers['Retry-After'] = '60'
        response.headers['Cache-Control'] = 'no-store'
        return response
    return RedirectResponse(target, status_code=301)

@app.get('/bangalore/{rest:path}')
def old_place(rest: str):
    m = re.search(r'(?:^|/)r/([a-z0-9]{6})(?:-|/|$)', rest)
    live = placedb.live(BASE); gone = placedb.gone(BASE)
    if m:
        sid = m.group(1)
        if place_held(sid): return review_page()
        if sid in live: return _place_redirect_or_refresh(live[sid], '/bangalore/' + rest)
        g = gone.get(sid)
        if g and g.get('moved'): return _place_redirect_or_refresh(g['moved'], '/bangalore/' + rest)
        if g:
            back = f'/bangalore/{g["area"]}/' if g.get('area') else '/bangalore/'
            crumbs = '<a href="/">Home</a> › <a href="/bangalore/">Bangalore</a>' + (f' › <a href="{back}">{html_esc(g["areaName"])}</a>' if g.get('areaName') else '')
            sim = ''.join(f'<a class="card" href="{html_esc(x["u"])}"><div class="ph">' + (f'<img src="/p/{html_esc(x["ph"])}" alt="{html_esc(x["t"])}" width="640" height="480" loading="lazy">' if x.get('ph') else '') +
                          f'</div><div class="bd"><div class="rent">{html_esc(x.get("rent") or "")}</div><div class="t">{html_esc(x["t"])}</div></div></a>' for x in (g.get('similar') or []))
            return _page(410, 'This listing is no longer active', f'<nav class="crumbs">{crumbs}</nav><p class="answer">{html_esc(g.get("title", "This listing"))} is no longer listed. Explore current listings below and confirm availability with the poster.</p>'
                         f'<div class="grid">{sim}</div><p style="margin-top:16px"><a class="btn pri" href="{back}">See all places{" in " + html_esc(g["areaName"]) if g.get("areaName") else ""}</a> <a class="btn" href="/app/?alert=1">Get an alert for new places</a></p>')
    return _page(404, 'Page not found', '<p class="answer">We could not find this page.</p><p><a class="btn pri" href="/bangalore/">See all places in Bangalore</a></p>')

@app.get('/api/geocode')
async def geocode_api(q: str, req: Request):
    limit('geo:' + ip(req), 30, 600)
    return {'place': await geocode(q[:120])}

PARSE_PROMPT = '''You turn a flat-hunting request in Bangalore into search filters. Reply with ONE JSON object and nothing else.
Keys (omit a key when the request does not say it):
"kinds": list from ["Room in shared flat","Whole flat for rent","PG / co-living"] (a room/flatmate/sharing = Room in shared flat; a 1BHK/2BHK/whole flat/house = Whole flat for rent; PG/hostel/co-living = PG / co-living)
"bhk": list from ["1RK","1BHK","2BHK","3BHK","4BHK"]
"homes": list from ["Gated society","Apartment building","Independent house","PG / co-living"] when the building type is requested
"max_rent": integer INR per month ("20k" = 20000)
"max_deposit": integer INR
"for": "Female", "Male" or "Any" ("for women", "girls only", "I am a woman" = Female; "for men", "boys only", "I am a man" = Male; "open to all", "any gender", "male or female" = Any. Omit when no preference is stated. Any means explicitly open to all, not no preference.)
"areas": list of Bangalore localities named in the request, exactly as in this list when possible: AREAS
"near": the office, college, metro station or landmark the person wants to be close to, as written (e.g. "Manyata Tech Park", "Christ University")
"radius_km": number, if a distance is given ("within 5 km")
"by": move-in date as YYYY-MM-DD if a date is given ("by 1st Dec" = 2026-12-01, "now"/"immediately" = TODAY)
"must": list from ["Attached bath","Furnished","No brokerage","Non-veg OK","Veg only","Pets at home","No smoking","Gym","Pool","Parking","Cook","Maid","Wi-Fi","Near metro"]
"vibe": list from ["Social","Calm","Fitness","Food","Pets","Work from home","Big society","Just the flat"]
"words": up to 3 other important words or short phrases to search in the post text, including in combination with other filters (e.g. "lake view"). Do not repeat anything represented by another filter.
Today is TODAY.'''

@app.post('/api/parse')
async def parse(req: Request):
    limit('parse:' + ip(req), 40, 600)
    b = await req.json(); q = str(b.get('q', ''))[:300].strip()
    if not q: raise HTTPException(400, 'Type what you are looking for.')
    areas = b.get('areas') or []
    prompt = PARSE_PROMPT.replace('AREAS', ', '.join(areas[:120])).replace('TODAY', time.strftime('%Y-%m-%d', time.gmtime(time.time() + 19800)))
    f = {}
    try:
        async with httpx.AsyncClient(timeout=20) as h:
            r = await h.post('https://openrouter.ai/api/v1/chat/completions', headers={'Authorization': 'Bearer ' + E('OPENROUTER_API_KEY'), 'X-Title': 'HiFlatmate'},
                             json={'model': 'meta/muse-ember', 'temperature': 0, 'max_tokens': 1500, 'reasoning': {'effort': 'minimal'}, 'response_format': {'type': 'json_object'},
                                   'messages': [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': q}]})
        txt = r.json()['choices'][0]['message']['content']
        f = json.loads(txt[txt.find('{'): txt.rfind('}') + 1])
    except Exception:
        f = {}
    # an "area" we do not know (a society, a landmark, a misspelt place) becomes a place on the map
    known = {a.lower() for a in areas}
    if isinstance(f.get('areas'), list) and known:
        unknown = [a for a in f['areas'] if str(a).lower() not in known]
        f['areas'] = [a for a in f['areas'] if str(a).lower() in known]
        if unknown and not f.get('near'): f['near'] = str(unknown[0])
    near = None
    if f.get('near'): near = await geocode(str(f['near']))
    if not near and not f.get('areas') and not any(f.get(k) for k in ('kinds', 'bhk', 'max_rent', 'for', 'must', 'vibe')):
        near = await geocode(q)                      # plain place name: try the whole text on the map
        if near: f.pop('words', None)
        elif not f: f = {'words': q.split()[:3]}
    return {'filters': f, 'near': near}

# ---------- conversion journey: one free unlock, linked identities, contact outcomes ----------
@app.get('/api/place-status')
def place_status(req: Request, id: str):
    """Owner, 30 Nov 2026: every place keeps its page; its status shows only after login ("Check availability").
    available: live (contact flow as usual); not_sure: closed by age, posted up to 60 days ago; likely_taken: older;
    taken: the poster said it is filled or a customer reported it closed. similar: the app with the same area, type, gender."""
    u = user(req)
    if not u: raise HTTPException(401, 'Log in to check availability.')
    limit('pstat:' + str(u['id']), 200, 3600)
    sid = id.strip().lower()[:6]
    if place_held(sid): return {'status': 'review'}
    pi = placedb.info(BASE, sid)
    live = sid in live_places() and sid not in closed_ids()
    if not pi and not live: raise HTTPException(404, 'Unknown place.')
    inf = (pi or {}).get('info') or {}
    q = [(k, v) for k, v in (('area', inf.get('area')), ('kind', {'Room in shared flat': 'room', 'Whole flat for rent': 'flat', 'PG / co-living': 'pg'}.get(inf.get('kind'))),
                            ('for', inf.get('for') if inf.get('for') in ('Female', 'Male') else None)) if v]
    out = {'title': inf.get('title'), 'posted': (inf.get('posted') or '')[:10], 'url': (pi or {}).get('url'),
           'similar': '/app/?' + urllib.parse.urlencode(q + [('src', 'check-availability')])}
    if live: return {**out, 'status': 'available'}
    if inf.get('taken') or sid in closed_ids(): return {**out, 'status': 'taken'}
    try: age = (dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).replace(tzinfo=None) - dt.datetime.fromisoformat(inf['posted'][:16])).days
    except Exception: age = 999
    return {**out, 'status': 'not_sure' if age <= 60 else 'likely_taken'}

def live_places(): return placedb.live(BASE)

def withheld_listings(): return set(_json_cached(f'{BASE}/data/withheld_listings.json').get('held', {}))

def place_held(sid):
    """review D13 (30 Nov 2026): a held listing code, or a place code whose place is held. The place of a held post keeps
    the id and URL of another of its posts (hfsite/place_ids.py), so 14 of 31 held place pages answered 404."""
    if sid in withheld_listings(): return True
    try: return ((placedb.info(BASE, sid) or {}).get('status') == 'held')
    except Exception: return False

def review_page():
    # 3 Dec 2026 (owner: "make all these changes", SEO findings item 4): a review hold can last days, and a 503 for days
    # tells Google the site is failing (it slows the crawl). 200 + noindex takes the page out of the index until the hold ends.
    response = _page(200, 'This listing is under review', '<p>We are checking the details of this listing. Explore other available places while we review it.</p><p><a class="btn pri" href="/app/">Explore places</a></p>')
    response.headers.update({'Cache-Control':'no-store','X-Robots-Tag':'noindex'})
    return response

def closed_ids():
    with closing(db()) as c: return [r[0] for r in c.execute("SELECT listing_id FROM listing_status WHERE status='closed'")]


def publish_availability():
    # Private aggregate copied by deploy before builds; read live by the API immediately.
    import threading
    if not hasattr(publish_availability,'lock'): publish_availability.lock=threading.Lock()
    with publish_availability.lock:
        target=f'{BASE}/data/availability.json';tmp=target+'.tmp'
        with open(tmp,'w') as f: json.dump({'closed':closed_ids()},f)
        os.replace(tmp,target)


def _trial_key(kind,value):
    return hmac.new(E('SESSION_SECRET').encode(),f'{kind}:{value}'.encode(),'sha256').hexdigest()


def trial_device(req):
    raw=req.cookies.get('hf_d','');nonce,_,sig=raw.partition('.')
    return nonce if len(nonce)==48 and hmac.compare_digest(_trial_key('device-cookie',nonce),sig) else None


@app.get('/api/free/status')
def free_status(req:Request):
    u=user(req);nonce=trial_device(req) or secrets.token_hex(24)
    enabled=E('FREE_UNLOCK_ON','1')=='1'
    result={'enabled':enabled,'eligible':False,'needs_login':not bool(u),'needs_phone':False,'needs_google':False}
    with closing(db()) as c:
        device_used=c.execute('SELECT 1 FROM free_unlocks WHERE device_key=?',(_trial_key('device',nonce),)).fetchone()
        used=c.execute('SELECT listing_id FROM free_unlocks WHERE user_id=?',(u['id'],)).fetchone() if u else None
    result['device_used']=bool(device_used)
    if u:
        result.update(eligible=enabled and not bool(used or device_used),used_listing=used['listing_id'] if used else None,
                      needs_phone=not bool(u['phone_verified']),needs_google=False)
    resp=JSONResponse(result,headers={'Cache-Control':'no-store'})
    if not trial_device(req): resp.set_cookie('hf_d',nonce+'.'+_trial_key('device-cookie',nonce),max_age=365*86400,httponly=True,secure=True,samesite='lax',path='/')
    return resp


@app.post('/api/free/claim')
async def free_claim(req:Request):
    u=user(req,need=True);limit('free:'+str(u['id']),10,3600)
    if E('FREE_UNLOCK_ON','1')!='1': raise HTTPException(409,'The free unlock offer has ended.')
    if not u['phone_verified']: raise HTTPException(409,'Verify your phone number to get your free unlock.')
    nonce=trial_device(req)
    if not nonce: raise HTTPException(409,'Please reload the contact options and try again. Cookies are needed for the free unlock.')
    b=await req.json();lid=str(b.get('listing_id') or '')
    if lid in withheld_listings():raise HTTPException(409,'This listing is under review. Please choose another place.')
    if lid not in live_places() or lid in closed_ids(): raise HTTPException(409,'This place is no longer available. Choose another place for your free unlock.')
    ok,access=entitled(u['id'],lid)
    if not ok and not has_phone(lid): raise HTTPException(409,'The free unlock works on places with a phone number. Choose a place that shows "Phone number".')   # owner, 8 Dec 2026 (an earlier claim stays idempotent)
    if ok:
        with closing(db()) as c: prior=c.execute('SELECT 1 FROM free_unlocks WHERE user_id=? AND listing_id=?',(u['id'],lid)).fetchone()
        if not prior: raise HTTPException(409,'You already have access to this place. Choose another place for your free unlock.')
    now=int(time.time())
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        try: first=claim_free(c,u['id'],lid,_trial_key('phone',u['phone']),_trial_key('google',u['google_sub']) if u['google_sub'] else _trial_key('account',str(u['id'])),_trial_key('device',nonce),_trial_key('network',ip(req)),now)
        except ValueError as e: raise HTTPException(409,str(e))
        c.commit()
        ent=c.execute('SELECT expires_at FROM entitlements WHERE user_id=? AND listing_id=? ORDER BY expires_at DESC LIMIT 1',(u['id'],lid)).fetchone()
    if not ent or ent['expires_at']<=now: raise HTTPException(409,'Your free access to this place has ended. Choose a paid plan to continue.')
    if first: ph('free_unlock_claimed',u['id'],{'item_id':lid,'plan':'free'})
    return {'ok':True,'plan':'free','label':'Free unlock','listing_id':lid,'expires_at':ent['expires_at'],'first':first}


@app.post('/api/contact/attempt')
async def contact_attempt(req:Request):
    u=user(req,need=True);limit('contact:'+str(u['id']),120,3600);b=await req.json()
    lid=str(b.get('listing_id') or '');attempt=str(b.get('attempt_id') or '');method=b.get('method')
    if not re.fullmatch(r'[a-zA-Z0-9-]{16,64}',attempt) or method not in ('phone','whatsapp','post','email','form'): raise HTTPException(400,'Invalid contact action.')
    ok,_=entitled(u['id'],lid)
    if not ok: raise HTTPException(403,'Unlock this place first.')
    with closing(db()) as c: c.execute('INSERT OR IGNORE INTO contact_attempts VALUES(?,?,?,?,?)',(attempt,u['id'],lid,method,int(time.time())));c.commit()
    return {'ok':True}


def save_feedback(uid,lid,outcome,attempt):
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        try: count=feedback(c,uid,lid,outcome,attempt,int(time.time()))
        except ValueError as e: raise HTTPException(400,str(e))
        c.commit()
    publish_availability()
    ph('contact_outcome',uid,{'item_id':lid,'outcome':outcome,'taken_reports':count})
    return {'ok':True,'closed':lid in closed_ids(),'outcome':outcome}


@app.post('/api/contact/feedback')
async def contact_feedback(req:Request):
    u=user(req,need=True);limit('feedback:'+str(u['id']),30,3600);b=await req.json();lid=str(b.get('listing_id') or '')
    with closing(db()) as c:
        allowed=c.execute("SELECT 1 FROM entitlements WHERE user_id=? AND ((kind='all' AND expires_at>?) OR listing_id=?)",(u['id'],int(time.time()),lid)).fetchone()
        if not allowed: allowed=c.execute("SELECT 1 FROM contact_attempts WHERE user_id=? AND listing_id=?",(u['id'],lid)).fetchone()
    if not allowed or lid not in locked(): raise HTTPException(403,'You can give feedback on a place you unlocked.')
    return save_feedback(u['id'],lid,str(b.get('outcome') or ''),b.get('attempt_id') or None)


@app.get('/api/contact/feedback/{lid}')
def contact_feedback_get(lid:str,req:Request):
    u=user(req,need=True)
    with closing(db()) as c: r=c.execute('SELECT outcome,updated_at FROM contact_outcomes WHERE user_id=? AND listing_id=?',(u['id'],lid)).fetchone()
    return {'feedback':dict(r) if r else None}


def send_receipts():
    """Durable queue: new payments enqueue in the same transaction. Rescue timer retries failed sends."""
    with closing(db()) as c:
        todo=[r[0] for r in c.execute('SELECT order_id FROM payment_receipts WHERE sent_at IS NULL OR (sent_at<0 AND sent_at>?)',(-int(time.time())+600,))]
    for oid in todo:
        now=int(time.time())
        with closing(db()) as c:
            c.execute('BEGIN IMMEDIATE')
            lease=c.execute('UPDATE payment_receipts SET sent_at=? WHERE order_id=? AND (sent_at IS NULL OR (sent_at<0 AND sent_at>?))',(-now,oid,-now+600))
            if not lease.rowcount: continue
            row=c.execute('SELECT p.*,u.email,e.expires_at FROM payments p JOIN users u ON u.id=p.user_id JOIN entitlements e ON e.order_id=p.order_id WHERE p.order_id=?',(oid,)).fetchone();c.commit()
        try:
            if row and row['email']:
                from datetime import datetime
                from zoneinfo import ZoneInfo
                expires=datetime.fromtimestamp(row['expires_at'],ZoneInfo('Asia/Kolkata')).strftime('%d %b %Y, %I:%M %p IST')
                text=f"Your {PLANS[row['plan']]['label']} is active.\nPaid: Rs {row['amount']/100:g} (taxes included).\nOrder: {oid}\nAccess ends: {expires}.\nOpen your account: {SITE}/app/?acct=1\nQuestions: support@hiflatmate.com"
                text+='\nTerms for this order: '+retention.policy_summary(row)['summary']
                if row['plan'] in CONCIERGE: text+=f'\nYour representative and progress: {SITE}/app/?service=1'
                if row['product_total']:text+=f"\nTier total including eligible prior credit: Rs {row['product_total']/100:g}."
                if not send_mail(row['email'],'Your HiFlatmate access is active','<pre>'+html_esc(text)+'</pre>',text): raise RuntimeError('mail not configured')
            with closing(db()) as c: c.execute('UPDATE payment_receipts SET sent_at=? WHERE order_id=?',(now,oid));c.commit()
        except Exception:
            with closing(db()) as c: c.execute('UPDATE payment_receipts SET sent_at=NULL WHERE order_id=?',(oid,));c.commit()


# ---------- HiFlatmate for brokers (owner, 1 Dec 2026): hfapi/broker_plan.py ----------
import broker_plan
broker = broker_plan.Broker(db, E, SITE, BASE, locked, lambda ev, uid, props=None, set_=None: ph(ev, uid, props, set_),
                            send_mail, internal=lambda c, uid: founders.internal(c, uid), rz_auth=rz_auth)
with closing(db()) as _c: broker.init(_c)
broker_plan.register(app, broker, user, limit, ip, src_of)


# Broker Excel download

import broker_desk
desk = broker_desk.Desk(db, E, SITE, broker)
with closing(db()) as _c: desk.init(_c)
broker_desk.register(app, desk, limit, ip)


# ---------- broker payment links (owner, 13 Dec 2026): a number of credits at the owner's price (hfapi/broker_offers.py) ----------
import broker_offers
broker_links = broker_offers.Offers(db, E, SITE, broker, user)
with closing(db()) as _c: broker_links.init(_c)
broker.claim = broker_links.claim_for   # /api/broker/me adds paid credits for the user's verified phone or Google email
broker_offers.register(app, broker_links, limit, ip)

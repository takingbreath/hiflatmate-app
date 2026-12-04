"""Truecaller one-tap login for Android browsers (owner, 4 Dec 2026).

Flow (Truecaller "mobile websites" SDK, https://truecaller4developers.gitbook.io/truecaller-sdk/mobile-websites):
1. The login page asks /api/auth/truecaller/start for a request nonce and the deep link.
2. The page opens truecallersdk://truesdk/web_verify?...; the Truecaller app shows its sheet.
3. Truecaller POSTs to /api/auth/truecaller/callback: first {requestId, status: flow_invoked}, then either
   {requestId, accessToken, endpoint} or {requestId, status: user_rejected}.
4. The server reads the verified phone number from `endpoint` with the token (GET, Bearer, 10 minute token life).
5. The page polls /api/auth/truecaller/poll; on `verified` the server logs the browser in.

Safety: a request belongs to the browser that started it (hf_tc cookie, stored as a hash) and logs in once.
The token is sent only to an https host under truecaller.com, never to an endpoint a caller chooses.
No poster or seeker data goes to Truecaller; we only read the user's own number and name.
"""
import hashlib, re, secrets, urllib.parse

SCHEMA = '''CREATE TABLE IF NOT EXISTS truecaller_requests(
  nonce TEXT PRIMARY KEY, browser_hash TEXT NOT NULL, status TEXT NOT NULL, phone TEXT, name TEXT, detail TEXT,
  created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL)'''
COOKIE = 'hf_tc'
COOKIE_PATH = '/api/auth/truecaller'
REQUEST_LIFE = 15 * 60          # Truecaller tokens live 10 minutes; the user also needs time to tap Continue
DEFAULT_ENDPOINT = 'https://profile4-noneu.truecaller.com/v1/default'   # documented example, used only if none is sent
OPEN = ('new', 'invoked')       # states that still accept a Truecaller callback
NONCE_RE = re.compile(r'[A-Za-z0-9_-]{8,64}')


def new_nonce(): return secrets.token_urlsafe(24)        # 32 URL-safe characters (Truecaller allows 8 to 64)
def new_browser_secret(): return secrets.token_urlsafe(24)
def browser_hash(secret): return hashlib.sha256(('hf-truecaller:' + (secret or '')).encode()).hexdigest()
def valid_nonce(n): return isinstance(n, str) and bool(NONCE_RE.fullmatch(n))


def deep_link(app_key, nonce, site='https://hiflatmate.com', verify=False):
    """The truecallersdk:// link. Parameter names and allowed values are from the Truecaller initialisation page."""
    q = [('type', 'btmsheet'), ('requestNonce', nonce), ('partnerKey', app_key), ('partnerName', 'HiFlatmate'),
         ('lang', 'en'), ('privacyUrl', site.rstrip('/') + '/privacy/'), ('termsUrl', site.rstrip('/') + '/terms/'),
         ('loginPrefix', 'continue'), ('loginSuffix', 'verifymobile' if verify else 'login'),
         ('ctaPrefix', 'continuewith'), ('ctaColor', '#232946'), ('ctaTextColor', '#ffffff'),
         ('btnShape', 'rect'), ('skipOption', 'useanothernum')]
    return 'truecallersdk://truesdk/web_verify?' + urllib.parse.urlencode(q, quote_via=urllib.parse.quote, safe='')


def safe_endpoint(endpoint):
    """Return the profile URL only when it is https on a truecaller.com host, else None.

    The callback is public, so a forged callback could name any URL. Without this check a forged
    callback could point us at a server that answers with someone else's phone number."""
    if endpoint in (None, ''): return DEFAULT_ENDPOINT
    if not isinstance(endpoint, str) or len(endpoint) > 300: return None
    try: u = urllib.parse.urlsplit(endpoint)
    except ValueError: return None
    host = (u.hostname or '').lower()
    if u.scheme != 'https' or u.username or u.password or u.port not in (None, 443): return None
    if not (host == 'truecaller.com' or host.endswith('.truecaller.com')): return None
    return endpoint


def indian_mobile(value):
    """10-digit Indian mobile from a Truecaller phone (e.g. 919999999999 or +91 99999 99999), else None."""
    d = re.sub(r'\D', '', str(value or ''))
    if len(d) == 12 and d.startswith('91'): d = d[2:]
    elif len(d) == 11 and d.startswith('0'): d = d[1:]
    return d if re.fullmatch(r'[6-9]\d{9}', d) else None


def read_profile(p):
    """(phone, name, problem) from the Truecaller profile JSON. Only the user's own number and name are kept."""
    if not isinstance(p, dict): return None, None, 'bad_profile'
    nums = p.get('phoneNumbers')
    nums = nums if isinstance(nums, list) else [nums]
    phone = next((x for x in (indian_mobile(n) for n in nums) if x), None)
    if not phone: return None, None, 'not_indian_mobile'
    n = p.get('name') if isinstance(p.get('name'), dict) else {}
    name = ' '.join(str(n.get(k) or '').strip() for k in ('first', 'last')).strip()[:80] or None
    return phone, name, None

"""Build the B2B broker pages (owner, 1 Dec 2026; plan docs/strategy/broker-plan-2026-12-01.md, landing v2
docs/strategy/broker-landing-v2-plan.md, contracts docs/strategy/broker-build-contracts.md):

  /brokers/           landing for the annual plan (brokers.tpl.html): phone feed, three cards, one product view,
                      payback line, one price card, six questions
  /brokers/app/       dashboard shell (assets/brokers.js draws it from the /api/broker/* endpoints)
  /brokers/api/       landing for API buyers (a separate audience: developers at large firms and proptech teams)
  /brokers/api/docs/  API reference (left navigation, text, code panel with cURL / Python / Node.js tabs)
  /brokers/terms/     broker terms (placeholder text; the owner's lawyer replaces it)

the "thousands" line, the area count and the example rows (real public facts, contact values masked). Works without
the feed: the numbers are left out and the rows use clearly generic examples.
Number rule (owner, 1 Dec 2026): no exact counts on the page. "Thousands" only when the last full month had 2,000+
new places; areas are rounded down to 50.
Rules: every page noindex,nofollow; no sitemap entry; no link from tenant pages; never the word for the listing source.
HF_BROKER_FEED and HF_BROKER_OUT override the feed path and the output folder (local checks)."""
import datetime as dt, hashlib, html, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
FEED = os.environ.get('HF_BROKER_FEED', os.path.join(HERE, 'server', 'broker_feed.json'))
OUT = os.environ.get('HF_BROKER_OUT', os.path.join(HERE, 'brokers'))
BASE = 'https://hiflatmate.com/api/v1'
esc = lambda s: html.escape(str(s if s is not None else ''), quote=True)


def ver(rel):
    try: return hashlib.sha1(open(os.path.join(HERE, rel), 'rb').read()).hexdigest()[:8]
    except OSError: return '0'


def inr(n):
    """₹ with Indian digit grouping: 120000 -> ₹1,20,000."""
    n = int(round(n)); s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r'(\d)(?=(\d\d)+$)', r'\1,', head)
        s = head + ',' + tail
    return ('-' if n < 0 else '') + '₹' + s


def load_feed():
    try:
        with open(FEED, encoding='utf-8') as f: d = json.load(f)
        return d if isinstance(d.get('places'), dict) else None
    except (OSError, ValueError): return None


# ---------- shared page parts ----------
def head(title, desc):
    return f'''<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="noindex,nofollow">
<meta name="theme-color" content="#ffffff">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="/assets/fonts.css">
<link rel="stylesheet" href="/assets/brokers.css?v={ver('assets/brokers.css')}">
<script>(function(c,l,a,r,i,t,y){{c[a]=c[a]||function(){{(c[a].q=c[a].q||[]).push(arguments)}};t=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);}})(window,document,"clarity","script","");</script>
<script src="/assets/an.js?v={ver('assets/an.js')}" defer></script>'''


def header():
    return '''<header class="bh"><div class="wrap">
<a class="blogo" href="/brokers/" aria-label="HiFlatmate for brokers"><span class="hi">hi</span>flatmate<span class="tag">for brokers</span></a>
<nav class="bnav" aria-label="Broker pages"><a class="hide-s" href="/brokers/#pricing">Pricing</a><a href="/brokers/api/">API</a><a class="btn-login" href="/login/?next=/brokers/app/" data-login-link>Log in</a></nav>
</div></header>'''


def footer():
    return '''<footer class="bf"><div class="wrap cols">
<div><p><b>HiFlatmate for brokers</b> is a service of Peereve Technologies Private Limited.<br>
Registered office: 176F, Sainik Colony, Jammu, 180011, India.<br>Corporate office: Gali 1, Sector 21, Noida, 201301, India.<br>
GSTIN 01AANCP6432F1ZM · <a href="mailto:support@hiflatmate.com">support@hiflatmate.com</a></p></div>
<nav aria-label="Legal"><a href="/brokers/terms/">Broker terms</a><a href="/brokers/api/">API</a><a href="/brokers/api/docs/">API docs</a><a href="/privacy/">Privacy</a><a href="/refund/">Refund policy</a></nav>
</div></footer>'''


def scripts():
    return f'<script src="/assets/brokers.js?v={ver("assets/brokers.js")}" defer></script>'


def page(title, desc, bpage, body, foot=True):
    return f'''<!doctype html>
<html lang="en">
<head>
{head(title, desc)}
</head>
<body data-bpage="{bpage}">
{header()}
{body}
{footer() if foot else ''}
{scripts()}
</body>
</html>
'''


# ---------- numbers from the feed (rounded down, with floors) ----------
def month_numbers(feed):
    """New places in the last full calendar month before the feed was built, and areas with a live place."""
    if not feed: return {}
    try: built = dt.datetime.fromisoformat(feed.get('built'))
    except Exception: built = dt.datetime.now()
    first = built.replace(day=1)
    last_month = (first - dt.timedelta(days=1)).strftime('%Y-%m')
    ps = [p for p in feed['places'].values() if isinstance(p, dict) and p.get('status') != 'held']
    monthly = sum(1 for p in ps if (p.get('first_posted') or '')[:7] == last_month)
    areas = len({p.get('area') for p in ps if p.get('status') == 'live' and p.get('area')})
    return {'monthly': monthly, 'areas': areas}


def lede(nums):
    if nums.get('monthly', 0) >= 2000:
        return 'Thousands of new flat and flatmate listings every month, from owners and tenants, with the number to call.'
    return 'New flat and flatmate listings every day, from owners and tenants, with the number to call.'


def proof(nums):
    """Plain numbers under the hero button (not tiles: a coloured tile reads as a button)."""
    cells = []
    if nums.get('monthly', 0) >= 2000: cells.append(('Thousands', 'new listings a month'))
    elif nums.get('monthly', 0) >= 1000: cells.append(('1,000+', 'new listings a month'))
    if nums.get('areas', 0) >= 50: cells.append((f"{nums['areas'] // 50 * 50}+", 'areas in Bangalore'))
    cells.append(('Direct', 'from owners and tenants'))
    return '<dl class="proof" data-sec="proof">' + ''.join(f'<div><dt>{esc(n)}</dt><dd>{esc(l)}</dd></div>' for n, l in cells) + '</dl>'


# ---------- example rows (real public facts of recent places; contacts masked) ----------
EXAMPLES = [
    {'place_id': 'ex1', 'kind': 'Whole flat for rent', 'area': 'HSR Layout', 'bhk': 2, 'rent': 32000, 'furn': 'Semi furnished', 'has_phone': True, 'status': 'live'},
    {'place_id': 'ex2', 'kind': 'Room in shared flat', 'area': 'Bellandur', 'bhk': 3, 'rent': 16000, 'furn': 'Fully furnished', 'has_phone': True, 'status': 'live'},
    {'place_id': 'ex3', 'kind': 'Whole flat for rent', 'area': 'Whitefield', 'bhk': 1, 'rent': 22000, 'furn': None, 'has_phone': True, 'status': 'live'},
    {'place_id': 'ex4', 'kind': 'Room in shared flat', 'area': 'Koramangala', 'bhk': 2, 'rent': 18500, 'furn': 'Fully furnished', 'has_phone': True, 'status': 'live'},
    {'place_id': 'ex5', 'kind': 'Whole flat for rent', 'area': 'Marathahalli', 'bhk': 3, 'rent': 41000, 'furn': 'Semi furnished', 'has_phone': True, 'status': 'live'},
    {'place_id': 'ex6', 'kind': 'Room in shared flat', 'area': 'Electronic City', 'bhk': 2, 'rent': 12500, 'furn': None, 'has_phone': True, 'status': 'live'},
]


def bhk_txt(b):
    if b in (None, ''): return ''
    s = str(b).upper().replace(' ', '')
    return s if 'BHK' in s or 'RK' in s else s + ' BHK'


def short_type(p):
    k, b = p.get('kind') or '', bhk_txt(p.get('bhk'))
    if k.startswith('Whole'): return f'{b} whole flat' if b else 'Whole flat'
    if k.startswith('PG'): return 'PG room'
    return f'Room in {b} flat' if b else 'Room in shared flat'


def recent(feed, n, need_phone=True):
    """Newest live places with a rent (and a phone), one per area first."""
    if not feed: return EXAMPLES[:n]
    ps = [p for p in feed['places'].values() if isinstance(p, dict) and p.get('status') == 'live' and p.get('rent')
          and p.get('area') and (p.get('has_phone') or not need_phone) and 6000 <= p['rent'] <= 150000]
    ps.sort(key=lambda p: (p['rent'] % 500 == 0, p.get('posted') or ''), reverse=True)   # round rents read as examples
    out, seen = [], set()
    for p in ps:
        if p['area'] in seen: continue
        out.append(p); seen.add(p['area'])
        if len(out) >= n: break
    return out if len(out) >= min(n, 4) else EXAMPLES[:n]


def icon(p):
    k = p.get('kind') or ''
    if k.startswith('Whole'):
        b = str(p.get('bhk') or '').replace('.0', '')
        return f'<span class="ic ic-flat">{esc(b) or "1"}<small>BHK</small></span>'
    return f'<span class="ic ic-room">{"PG" if k.startswith("PG") else "Room"}</span>'


def wrow(p, tag):
    """One row of the product list. tag: 'new', 'today', 'yesterday' or 'taken'."""
    sub = ' · '.join(x for x in (p.get('area'), p.get('furn')) if x)
    t = {'new': '<span class="tag new">New</span>', 'today': '<span class="tag">Today</span>',
         'yesterday': '<span class="tag">Yesterday</span>', 'taken': '<span class="tag taken">Taken</span>'}[tag]
    act = '<span class="wcall off">–</span>' if tag == 'taken' else '<span class="wcall">Call</span>'
    return (f'<li class="wr{" is-taken" if tag == "taken" else ""}">{icon(p)}<div class="wt"><b>{esc(short_type(p))}</b><span>{esc(sub)}</span></div>'
            f'<div class="wrent">{inr(p["rent"])}</div>{t}{act}</li>')


def hero_visual(feed):
    """The real product, not a device drawing: the broker's list of new places, an opened lead and the morning email."""
    ps = recent(feed, 16)
    rows = ps[:5]
    tags = ['new', 'new', 'today', 'taken', 'today']
    lst = ''.join(wrow(p, tags[i]) for i, p in enumerate(rows))
    lead = rows[0]
    pool = [{'h': icon(p), 't': short_type(p), 's': ' · '.join(x for x in (p.get('area'), p.get('furn')) if x), 'r': inr(p['rent'])}
            for p in (ps[5:] or EXAMPLES)]
    return f'''<div class="hv" role="img" aria-label="Example of the broker dashboard: a list of new flats and rooms with rent and a Call button, an opened listing with a masked phone number and Call and WhatsApp buttons, and the morning email with new places in your areas.">
  <div class="win" aria-hidden="true">
    <div class="wbar"><i></i><i></i><i></i><span>hiflatmate.com/brokers</span></div>
    <div class="wtool"><span class="fchip on">All areas</span><span class="fchip">Any type</span><span class="fchip">₹10k to ₹60k</span><span class="fchip">With phone</span></div>
    <ul class="wlist" data-wlist>{lst}</ul>
  </div>
  <div class="float flead" aria-hidden="true">
    <div class="fl-h"><span class="dot"></span>Lead opened</div>
    <b>{esc(short_type(lead))} · {esc(lead.get("area"))}</b>
    <span class="fl-r">{inr(lead["rent"])} a month</span>
    <div class="fl-n">+91 98xxx xxxxx</div>
    <div class="fl-b"><span class="b call">Call</span><span class="b wa">WhatsApp</span></div>
  </div>
  <div class="float fmail" aria-hidden="true"><span class="env"></span><div><b>9:00 AM · Your morning email</b><span>14 new places in your areas</span></div></div>
  <script type="application/json" data-wpool>{json.dumps(pool, ensure_ascii=False)}</script>
</div>'''


def bento_list(feed):
    ps = recent(feed, 16)
    ps = ps[8:13] if len(ps) >= 13 else ps[:5]
    return '<ul class="wlist mini" aria-hidden="true">' + ''.join(wrow(p, t) for p, t in zip(ps, ['new', 'new', 'today', 'today', 'yesterday'])) + '</ul>'


BASE_PAISE, STEP_PAISE, SLOTS = 4999900, 500000, 3   # as hfapi/broker_plan.py (START, STEP, slots per step)


def short_inr(paise):
    return inr(paise // 100)


def ladder(price_paise=BASE_PAISE, left=SLOTS, slots=SLOTS):
    """The price staircase (owner, 1 Dec 2026: "the thing the other guy uses"): sold steps struck with a tick, the
    current step in butter with one dot per place (filled = still open), the next steps rising and fading.
    brokers.js redraws it from /api/broker/price with the same markup."""
    past = max(0, (price_paise - BASE_PAISE) // STEP_PAISE)
    steps = []
    for k in range(min(past, 2), 0, -1): steps.append(('past', price_paise - k * STEP_PAISE))
    steps.append(('now', price_paise))
    k = 1
    while len(steps) < 6: steps.append(('next', price_paise + k * STEP_PAISE)); k += 1
    cols = []
    for i, (kind, p) in enumerate(steps):
        h = 30 + i * 9
        if kind == 'past':
            inner = '<svg viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
            lab = f'<s>{short_inr(p)}</s>'
        elif kind == 'now':
            inner = ''.join(f'<i class="{"open" if j < left else "sold"}"></i>' for j in range(slots))
            lab = f'<b>{short_inr(p)}</b>'
        else:
            inner, lab = '', short_inr(p)
        cols.append(f'<div class="st {kind}"><span class="pr">{lab}</span><span class="bar" style="height:{h}px">{inner}</span></div>')
    cap = f'<b>{left} of {slots} left at {short_inr(price_paise)}.</b> Price rises {short_inr(STEP_PAISE)} after every {slots} sales.'
    return (f'<div class="ladder" data-ladder><div class="steps" role="img" aria-label="Price steps: {left} of {slots} plans left at {short_inr(price_paise)}, '
            f'then {short_inr(price_paise + STEP_PAISE)}.">{"".join(cols)}</div><p class="lcap" data-ladder-cap>{cap}</p></div>')


def landing(feed):
    nums = month_numbers(feed)
    tpl = open(os.path.join(HERE, 'brokers.tpl.html'), encoding='utf-8').read()
    parts = {'HEAD': head('HiFlatmate for brokers: find new clients before other brokers do',
                          'New flat and flatmate listings in Bangalore every day, from owners and tenants, with the number to call. One annual plan for rental brokers.'),
             'HEADER': header(), 'FOOTER': footer(), 'SCRIPTS': scripts(), 'LEDE': esc(lede(nums)), 'HERO_VISUAL': hero_visual(feed),
             'PROOF': proof(nums), 'BENTO_LIST': bento_list(feed), 'LADDER': ladder()}
    for k, v in parts.items(): tpl = tpl.replace('{{' + k + '}}', v)
    assert '{{' not in tpl, 'unfilled placeholder in brokers.tpl.html'
    return tpl


def app_page():
    body = '''<main class="app"><div class="wrap">
<div id="bapp" data-clarity-mask="true"><p class="empty">Loading your dashboard…</p></div>
<noscript><p class="empty">The dashboard needs JavaScript.</p></noscript>
</div></main>'''
    return page('Dashboard · HiFlatmate for brokers', 'Your broker dashboard.', 'app', body)


# ---------- code samples (cURL, Python, Node.js) ----------
def color_json(s):
    s = esc(s)
    s = re.sub(r'(&quot;[a-z_]+&quot;)(:)', r'<span class="k">\1</span>\2', s)
    s = re.sub(r'(:\s*)(&quot;[^&]*&quot;)', r'\1<span class="s">\2</span>', s)
    return re.sub(r'(:\s*)(-?\d+(?:\.\d+)?|true|false|null)([,\n])', r'\1<span class="n">\2</span>\3', s)


def samples(method, path, query=None, body=None):
    """Return {'curl', 'python', 'node'} source text for one request (escaped HTML with comment colouring)."""
    query = query or {}
    qs = '&'.join(f'{k}={str(v).replace(" ", "+")}' for k, v in query.items())
    url = BASE + path + (('?' + qs) if qs else '')
    # cURL
    c = [f'curl {"-X " + method + " " if method != "GET" else ""}"{url}" \\', '  -H "Authorization: Bearer $HF_KEY"']
    if body is not None:
        c[-1] += ' \\'; c += ['  -H "Content-Type: application/json" \\', f"  -d '{json.dumps(body, ensure_ascii=False)}'"]
    # Python
    py = ['import os, requests', '', f'r = requests.{method.lower()}(', f'    "{BASE + path}",']
    if query: py.append('    params={' + ', '.join(f'"{k}": {json.dumps(v, ensure_ascii=False)}' for k, v in query.items()) + '},')
    if body is not None: py.append(f'    json={json.dumps(body, ensure_ascii=False)},')
    py += ['    headers={"Authorization": f"Bearer {os.environ[\'HF_KEY\']}"},', '    timeout=30,', ')', 'r.raise_for_status()', 'print(r.json())']
    # Node.js (18+, built-in fetch)
    nd = []
    if query:
        nd.append('const params = new URLSearchParams({ ' + ', '.join(f'{k}: {json.dumps(str(v), ensure_ascii=False)}' for k, v in query.items()) + ' });')
        nd.append(f'const r = await fetch(`{BASE + path}?${{params}}`, {{')
    else:
        nd.append(f'const r = await fetch("{BASE + path}", {{')
    if method != 'GET': nd.append(f'  method: "{method}",')
    hdr = '  headers: { Authorization: `Bearer ${process.env.HF_KEY}`' + (', "Content-Type": "application/json"' if body is not None else '') + ' },'
    nd.append(hdr)
    if body is not None: nd.append(f'  body: JSON.stringify({json.dumps(body, ensure_ascii=False)}),')
    nd += ['});', 'console.log(await r.json());']
    return {'curl': esc('\n'.join(c)), 'python': esc('\n'.join(py)), 'node': esc('\n'.join(nd))}


LANGS = [('curl', 'cURL'), ('python', 'Python'), ('node', 'Node.js')]


def codebox(title, s):
    tabs = ''.join(f'<button type="button" role="tab" data-lang="{k}" aria-selected="{"true" if i == 0 else "false"}">{v}</button>' for i, (k, v) in enumerate(LANGS))
    pres = ''.join(f'<pre data-lang="{k}"{"" if i == 0 else " hidden"}><code>{s[k]}</code></pre>' for i, (k, _) in enumerate(LANGS))
    return (f'<div class="cbox" data-cbox><div class="cbh"><span class="ct">{esc(title)}</span><div class="ctabs" role="tablist">{tabs}</div>'
            f'<button type="button" class="copy" data-copy>Copy</button></div>{pres}</div>')


def jsonbox(title, obj):
    return (f'<div class="cbox resp" data-cbox><div class="cbh"><span class="ct">{esc(title)}</span>'
            f'<button type="button" class="copy" data-copy>Copy</button></div><pre><code>{color_json(json.dumps(obj, indent=2, ensure_ascii=False))}</code></pre></div>')


def params(rows):
    body = ''.join(f'<div class="prm"><div class="pn"><code>{esc(n)}</code><span class="pt">{esc(t)}</span>{"<span class=req>required</span>" if r else ""}</div><p>{d}</p></div>'
                   for n, t, r, d in rows)
    return f'<div class="prms">{body}</div>'


def endpoint(method, path):
    return f'<div class="ep"><span class="m m-{method.lower()}">{method}</span><code>{esc(path)}</code></div>'


def sample_place(feed):
    ps = recent(feed, 1)
    p = dict(ps[0]) if ps else dict(EXAMPLES[0])
    keep = ['place_id', 'url', 'status', 'closed', 'kind', 'area', 'soc', 'bhk', 'rent', 'deposit', 'furn', 'for', 'avail', 'title', 'summary',
            'photo', 'posted', 'first_posted', 'days_on_market', 'reposts', 'last_repost', 'rent_first', 'rent_change', 'has_phone', 'contact_kinds']
    d = {k: p.get(k) for k in keep}
    if d.get('url') and not str(d['url']).startswith('http'): d['url'] = 'https://hiflatmate.com' + d['url']
    if d.get('photo') and not str(d['photo']).startswith('http'): d['photo'] = 'https://hiflatmate.com' + d['photo']
    return d


# ---------- /brokers/api/ : landing for API buyers ----------
def api_landing(feed):
    nums = month_numbers(feed)
    p = sample_place(feed)
    much = 'Thousands of new flats and rooms every month, as JSON.' if nums.get('monthly', 0) >= 2000 else 'New flats and rooms every day, as JSON.'
    req = esc(f'GET /v1/places?area={(p.get("area") or "HSR Layout").replace(" ", "+")}&has_phone=1')
    js_lines = [('place_id', p.get('place_id')), ('area', p.get('area')), ('kind', p.get('kind')), ('rent', p.get('rent')),
                ('posted', p.get('posted')), ('has_phone', True)]
    resp = '{\n' + ',\n'.join(f'  <span class="k">"{k}"</span>: ' + (f'<span class="s">"{esc(v)}"</span>' if isinstance(v, str) else f'<span class="n">{json.dumps(v)}</span>')
                              for k, v in js_lines) + '\n}'
    body = f'''<main class="apil">
<section class="hero api-hero" data-sec="api_hero"><div class="wrap grid">
<div class="copy">
<span class="eyebrow">HiFlatmate API</span>
<h1>Bangalore rental listings in your own software.</h1>
<p class="lede">{esc(much)} Search for free. Pay only for the contacts you unlock.</p>
<div class="cta"><div class="btn-row"><a class="btn pri lg" href="/brokers/app/?buy=credits" data-cta="api_hero_key">Get an API key</a><a class="btn lg" href="/brokers/api/docs/" data-cta="api_hero_docs">Read the docs</a></div></div>
</div>
<div class="flow" data-flow role="img" aria-label="A request for places goes to the HiFlatmate API, a JSON place comes back, and a row fills in a CRM table.">
<div class="fbox req"><div class="fh">Your request</div><pre><code data-type>{req}</code></pre></div>
<div class="arrow" aria-hidden="true"></div>
<div class="fbox res"><div class="fh">200 OK · JSON</div><pre><code>{resp}</code></pre></div>
<div class="arrow" aria-hidden="true"></div>
<div class="fbox crm"><div class="fh">Your CRM</div><div class="crow h"><span>Area</span><span>Type</span><span>Rent</span></div>
<div class="crow"><span>Bellandur</span><span>Room</span><span>₹16,000</span></div>
<div class="crow new"><span>{esc(p.get("area"))}</span><span>{esc("Whole flat" if str(p.get("kind") or "").startswith("Whole") else "Room")}</span><span>{inr(p.get("rent") or 0)}</span></div></div>
</div>
</div></section>
<section class="sec" id="pricing" data-sec="api_price"><div class="wrap pgrid">
<div class="pleft">
<h2>Pay per contact. Nothing else.</h2>
<p class="sub">Made for developers at broker firms and property apps.</p>
<div class="devlist">
<div><h3>REST and JSON</h3><p>Bearer key, one base URL, clear error codes.</p></div>
<div><h3>Only what changed</h3><p>Send <code>updated_since</code> and get new and closed places since your last call.</p></div>
<div><h3>Safe to retry</h3><p>A second unlock of the same place returns the same data and costs nothing.</p></div>
</div>
<p class="apilink"><a href="/brokers/api/docs/" data-cta="api_docs_link">Read the API docs</a> · Need the annual plan instead? <a href="/brokers/">See the plan</a></p>
</div>
<div class="pcard">
<div class="pname">API credits</div>
<div class="amt">₹200 <small>+ GST per contact</small></div>
<p class="muted">₹100 + GST when the place has no phone number. Each place is charged once.</p>
<ul><li>Search and place details are free</li><li>Prepaid credits from ₹5,000 + GST</li><li>Credits stay valid for 365 days</li><li>Closed places are never charged</li><li>GST invoice for every top-up</li></ul>
<a class="btn pri lg wide" href="/brokers/app/?buy=credits" data-cta="api_price_key">Get an API key</a>
</div>
</div></section>
</main>'''
    return page('HiFlatmate API: Bangalore rental listings as JSON', 'Bangalore flat and room listings as JSON. Search for free, pay ₹200 + GST per contact you unlock, charged once per place.', 'api', body)


# ---------- /brokers/api/docs/ : reference ----------
def docs_page(feed):
    p = sample_place(feed)
    pid = p.get('place_id') or 'rpwzjq'
    area = p.get('area') or 'HSR Layout'
    lead = {**p, 'opened': True,
            'contacts': {'people': [{'name': 'R. K.', 'phone': '+91 98xxx xxxxx', 'role': 'owner'}], 'phones': ['+91 98xxx xxxxx'],
                         'whatsapp': ['+91 98xxx xxxxx'], 'emails': [], 'links': [], 'forms': []},
            'text': '(the full text of the listing)', 'society': p.get('soc'), 'location': {'maps': 'https://maps.google.com/?q=…'},
            'post_url': 'https://…', 'opened_at': 1764566400, 'units': 0, 'paise': 20000}
    acct = {'company': 'Sharma Realty', 'gstin': '29ABCDE1234F1Z5', 'billing_state': 'Karnataka', 'invoice_email': 'accounts@example.com',
            'plan': None, 'starts_at': None, 'ends_at': None, 'period_ends_at': None, 'price_paise': None, 'renew_price_paise': None,
            'units_total': 0, 'units_used': 0, 'units_left': 0, 'leads_left': 0, 'credit_paise': 480000,
            'credits': [{'paise_left': 480000, 'expires_at': 1796102400}], 'active': True}
    secs = []

    def sec(sid, title, text, code=''):
        secs.append((sid, title, f'<section class="ds" id="{sid}"><div class="dt"><h2>{esc(title)}</h2>{text}</div><div class="dc">{code}</div></section>'))

    sec('intro', 'Introduction', f'''<p>The HiFlatmate API gives you new flat and room listings in Bangalore as JSON: the public facts of every place, and the
contact of a place when you unlock it. It is the same data as the broker dashboard.</p>
<p>Base URL: <code>{BASE}</code>. Every request and answer is JSON. Times of posts are in India time (IST), other times are Unix seconds.
Money is in paise (₹200 = <code>20000</code>).</p>
<p><b>Price.</b> Search and place details are free. An unlock costs ₹200 + GST for a place with a phone number and ₹100 + GST
for a place without one. Each place is charged once per account.</p>''',
        codebox('Your first call', samples('GET', '/account')))
    sec('quickstart', 'Quickstart', '''<ol class="steps"><li><b>Add credits.</b> Log in to the <a href="/brokers/app/">dashboard</a>, add your billing details and add credits (from ₹5,000 + GST). An annual plan also works.</li>
<li><b>Create a key.</b> In <b>Account → API keys</b>, create a key. It shows once. Keep it in a secret store, for example the environment variable <code>HF_KEY</code>.</li>
<li><b>Search, then unlock.</b> List places with your filters. Unlock only the places you want to call.</li></ol>''',
        codebox('Search places', samples('GET', '/places', {'area': area, 'has_phone': 1})))
    sec('auth', 'Authentication', '''<p>Send your key in the <code>Authorization</code> header of every request. Keys start with <code>hfk_</code>.
A missing, wrong or revoked key gets <code>401</code>. You can revoke a key and create a new one in the dashboard at any time.</p>
<p>Keep keys on your server. Do not put a key in a web page or a mobile app.</p>''',
        '<div class="cbox"><div class="cbh"><span class="ct">Header</span></div><pre><code>Authorization: Bearer hfk_…</code></pre></div>')
    sec('errors', 'Errors', '''<p>An error has an HTTP status, a text <code>detail</code> for people and a <code>need</code> code for your program.</p>
<table class="dtbl"><thead><tr><th>Status</th><th><code>need</code></th><th>Meaning</th></tr></thead><tbody>
<tr><td>400</td><td><code>error</code></td><td>A filter has a bad value, for example <code>bhk=two</code>.</td></tr>
<tr><td>401</td><td><code>login</code></td><td>The key is missing, wrong or revoked.</td></tr>
<tr><td>402</td><td><code>leads</code></td><td>No active plan or credit, or not enough credit for this unlock.</td></tr>
<tr><td>404</td><td><code>not_found</code></td><td>No place with this id.</td></tr>
<tr><td>409</td><td><code>closed</code></td><td>The place is closed or under review. Nothing is charged.</td></tr>
<tr><td>429</td><td><code>rate_limit</code></td><td>Too many requests. Wait for the seconds in <code>Retry-After</code>.</td></tr>
</tbody></table>''',
        jsonbox('402 Payment Required', {'detail': 'No leads or credit left. Add credit to open more places.', 'need': 'leads'}))
    sec('limits', 'Rate limits', '''<p>60 requests a minute per key. Above that, the API answers <code>429</code> with a <code>Retry-After</code> header
(seconds). One bulk unlock of 50 places counts as one request.</p>''',
        '<div class="cbox"><div class="cbh"><span class="ct">429 Too Many Requests</span></div><pre><code>Retry-After: 30\n\n{\n  <span class="k">"detail"</span>: <span class="s">"Rate limit: 60 requests a minute."</span>,\n  <span class="k">"need"</span>: <span class="s">"rate_limit"</span>\n}</code></pre></div>')
    sec('pagination', 'Pagination', '''<p>Lists answer up to 100 items and a <code>next_cursor</code>. Send it as <code>cursor</code> to get the next page.
<code>next_cursor</code> is <code>null</code> on the last page.</p>
<p>To sync, keep the time of your last call and send it as <code>updated_since</code>. You get places that were posted, reposted or closed since then.</p>''',
        codebox('Next page', samples('GET', '/places', {'updated_since': '2026-12-01T09:00', 'cursor': 100})))
    sec('billing', 'Credits and charges', '''<ul><li>An unlock uses the leads of an annual plan first (a place without a phone number uses half a lead), then credits, the oldest first.</li>
<li>Each place is charged once per account. Unlocking it again, or a repost of the same place, returns the same data with <code>charged_paise: 0</code> and <code>new: false</code>. So a retry is always safe.</li>
<li>Closed places and places under review cannot be unlocked and are never charged.</li>
<li>Credits stay valid for 365 days from each top-up. Every top-up gets a GST invoice in the dashboard.</li></ul>''')
    common = [('area', 'string, repeatable', False, f'Area name, for example <code>{esc(area)}</code>. Repeat it for more areas (up to 30).'),
              ('kind', 'string', False, '<code>Room in shared flat</code>, <code>Whole flat for rent</code> or <code>PG / co-living</code>.'),
              ('bhk', 'integer', False, 'Flat size, for example <code>2</code>.'),
              ('rent_min, rent_max', 'integer', False, 'Monthly rent in rupees.'),
              ('furn', 'string', False, '<code>Fully furnished</code>, <code>Semi furnished</code> or <code>Unfurnished</code>.'),
              ('has_phone', '0 or 1', False, '<code>1</code>: only places with a phone number.'),
              ('reposted', '0 or 1', False, '<code>1</code>: only places that were posted more than once.'),
              ('min_days, max_days', 'integer', False, 'Days on the market.'),
              ('q', 'string', False, 'Words to find in the title, summary, society and area.'),
              ('status', 'string', False, '<code>live</code> (default), <code>closed</code> or <code>all</code>.'),
              ('updated_since', 'string', False, 'IST time, for example <code>2026-12-01T09:00</code>. Places posted, reposted or closed since then.'),
              ('cursor', 'integer', False, 'From <code>next_cursor</code> of the last page.')]
    sec('places-list', 'List places', endpoint('GET', '/v1/places') + '''<p>Search places, newest first. Free. Needs an active plan or credit.</p>''' + params(common)
        + '<p>Answer: <code>places</code> (Place objects), <code>next_cursor</code>, <code>total</code>.</p>',
        codebox('Request', samples('GET', '/places', {'area': area, 'kind': 'Whole flat for rent', 'rent_max': 40000, 'has_phone': 1}))
        + jsonbox('Response', {'places': [p], 'next_cursor': 100, 'total': 214}))
    sec('places-get', 'Retrieve a place', endpoint('GET', '/v1/places/{place_id}') + '<p>One place with its public facts. Free.</p>'
        + params([('place_id', 'string', True, 'The permanent id of the place.')]),
        codebox('Request', samples('GET', f'/places/{pid}')) + jsonbox('Response', {'place': p}))
    sec('unlock', 'Unlock a place', endpoint('POST', '/v1/places/{place_id}/unlock') + '''<p>The contact, the full text, the map link and the post link of one
place. Charged once: ₹200 + GST with a phone number, ₹100 + GST without. Errors: <code>402</code>, <code>404</code>, <code>409</code>.</p>'''
        + params([('place_id', 'string', True, 'The place to unlock.')])
        + '<p>Answer: <code>lead</code> (the Place object with <code>contacts</code>, <code>text</code>, <code>location</code>, <code>post_url</code>), <code>charged_paise</code>, <code>new</code>, <code>balance</code>.</p>',
        codebox('Request', samples('POST', f'/places/{pid}/unlock'))
        + jsonbox('Response (contact masked here)', {'lead': lead, 'charged_paise': 20000, 'charged_units': 0, 'new': True,
                                                     'balance': {'credit_paise': 480000, 'leads_left': 0}}))
    sec('unlock-bulk', 'Unlock many places', endpoint('POST', '/v1/unlock') + '<p>Up to 50 places in one call, with an optional spending limit.</p>'
        + params([('place_ids', 'array of strings', True, 'Up to 50 place ids.'),
                  ('max_spend', 'integer', False, 'The most credit this call may spend, in paise. Places above the limit get the error <code>max_spend</code>.')])
        + '<p>Each result has the <code>lead</code>, or an <code>error</code>: <code>not_found</code>, <code>closed</code>, <code>held</code>, <code>max_spend</code> or <code>insufficient_balance</code>.</p>',
        codebox('Request', samples('POST', '/unlock', body={'place_ids': [pid, 'q7m2xd'], 'max_spend': 50000}))
        + jsonbox('Response', {'results': [{'place_id': pid, 'lead': {'place_id': pid, '…': '…'}, 'charged_paise': 20000, 'new': True},
                                           {'place_id': 'q7m2xd', 'error': 'closed'}],
                               'charged_paise': 20000, 'balance': {'credit_paise': 460000, 'leads_left': 0}}))
    sec('unlocked', 'List unlocked places', endpoint('GET', '/v1/unlocked') + '<p>The places this account already unlocked, oldest first, with their contacts. Free.</p>'
        + params([('since', 'integer', False, 'Unix seconds. Only unlocks at or after this time.'), ('cursor', 'integer', False, 'From <code>next_cursor</code>.')]),
        codebox('Request', samples('GET', '/unlocked', {'since': 1764547200})) + jsonbox('Response', {'leads': [{'place_id': pid, '…': '…'}], 'next_cursor': None}))
    sec('rent', 'Rent statistics', endpoint('GET', '/v1/stats/rent') + '<p>Rent by area, type and size, from the places of the last 30 or 90 days. Groups with fewer than 5 places are left out. Free.</p>'
        + params([('area', 'string', False, 'Area name.'), ('kind', 'string', False, 'Place type.'), ('bhk', 'integer', False, 'Flat size.'), ('days', '30 or 90', False, 'Period.')]),
        codebox('Request', samples('GET', '/stats/rent', {'area': area, 'days': 30}))
        + jsonbox('Response', {'rows': [{'area': area, 'kind': 'Room in shared flat', 'bhk': None, 'days': 30, 'n': 43, 'p25': 12000, 'median': 15000, 'p75': 17700}], 'built': '2026-12-01T11:30'}))
    sec('account', 'Account', endpoint('GET', '/v1/account') + '<p>Your credit with expiry dates, the leads left on an annual plan, the key and the prices.</p>',
        codebox('Request', samples('GET', '/account'))
        + jsonbox('Response', {'account': acct, 'key': {'id': 12, 'prefix': 'hfk_8f2a', 'created_at': 1764560000},
                               'prices': {'lead_with_phone_paise': 20000, 'lead_without_phone_paise': 10000, 'gst_rate': 18}}))
    sec('ledger', 'Ledger', endpoint('GET', '/v1/ledger') + '''<p>Every change to your balance, oldest first, up to 1,000 entries per call. <code>reason</code> is
<code>topup</code>, <code>annual</code> or <code>lead</code>.</p>''' + params([('since', 'integer', False, 'Unix seconds.')]),
        codebox('Request', samples('GET', '/ledger', {'since': 1764547200}))
        + jsonbox('Response', {'entries': [{'delta_paise': 500000, 'delta_units': None, 'reason': 'topup', 'order_id': 'order_…', 'lead_id': None, 'at': 1764550000},
                                           {'delta_paise': -20000, 'delta_units': None, 'reason': 'lead', 'order_id': None, 'lead_id': 311, 'at': 1764566400}]}))
    fields = [('place_id', 'string', 'Permanent id. A repost of the same place keeps it.'), ('url', 'string', 'Public page of the place.'),
              ('status', 'string', '<code>live</code>, <code>closed</code> or <code>held</code> (under review).'),
              ('closed', 'object or null', '<code>{"reason": "filled|deleted|taken|expired", "at": "YYYY-MM-DD"}</code>.'),
              ('kind', 'string', 'Place type.'), ('area', 'string', 'Area name.'), ('soc', 'string or null', 'Society name, when public.'),
              ('bhk', 'integer or null', 'Flat size.'), ('rent, deposit', 'integer or null', 'Rupees.'), ('furn', 'string or null', 'Furnishing.'),
              ('for', 'string or null', '<code>For men</code>, <code>For women</code> or <code>Open to all</code>.'), ('avail', 'string or null', 'Move-in date.'),
              ('title, summary', 'string', 'Short public text.'), ('photo', 'string or null', 'First public photo.'),
              ('posted, first_posted', 'string', 'IST time of the newest post and of the first post.'),
              ('days_on_market', 'integer', 'Days since the first post (for a closed place: until it closed).'),
              ('reposts, last_repost', 'integer, string', 'Number of posts and the date of the last one.'),
              ('rent_first, rent_change', 'integer or null', 'Rent in the first post and the change since then.'),
              ('has_phone', 'boolean', 'The listing has a phone number. Sets the unlock price.'),
              ('contact_kinds', 'array', 'Which contact ways exist (no values), for example <code>["phone", "whatsapp"]</code>.'),
              ('contacts, text, location, post_url', 'unlock only', 'Phone, WhatsApp, email and links; the full text; the map link; the link to the listing.')]
    ftbl = ''.join(f'<tr><td><code>{esc(n)}</code></td><td>{esc(t)}</td><td>{d}</td></tr>' for n, t, d in fields)
    sec('place-object', 'The Place object', f'<table class="dtbl"><thead><tr><th>Field</th><th>Type</th><th>Meaning</th></tr></thead><tbody>{ftbl}</tbody></table>',
        jsonbox('Place', p))
    sec('changelog', 'Changelog', '''<p><b>v1 · 1 December 2026.</b> First version: places, unlock, bulk unlock, unlocked, rent statistics, account, ledger.</p>
<p>Changes inside v1 only add fields. A change that breaks a client gets a new version.</p>
<p>Questions: <a href="mailto:support@hiflatmate.com">support@hiflatmate.com</a>. Use of the data follows the <a href="/brokers/terms/">broker terms</a>.</p>''')
    groups = [('Start', ['intro', 'quickstart', 'auth', 'errors', 'limits', 'pagination', 'billing']),
              ('Endpoints', ['places-list', 'places-get', 'unlock', 'unlock-bulk', 'unlocked', 'rent', 'account', 'ledger']),
              ('Reference', ['place-object', 'changelog'])]
    title = {sid: t for sid, t, _ in secs}
    nav = ''.join(f'<p class="ng">{g}</p>' + ''.join(f'<a href="#{s}">{esc(title[s])}</a>' for s in ids) for g, ids in groups)
    body = f'''<main class="docs"><div class="dwrap">
<nav class="dnav" aria-label="API docs" data-dnav><details open><summary>On this page</summary>{nav}</details></nav>
<div class="dmain">
<div class="dhead"><span class="eyebrow">API reference · v1</span><h1>HiFlatmate API</h1>
<p class="lede">Bangalore flat and room listings as JSON. Search for free, pay only for the contacts you unlock.</p></div>
{''.join(h for _, _, h in secs)}
</div></div></main>'''
    return page('API docs · HiFlatmate for brokers', 'HiFlatmate API reference: authentication, errors, rate limits, pagination, places, unlock, rent statistics, account and ledger.', 'docs', body)


def terms_page():
    body = '''<main class="doc"><div class="wrap narrow">
<span class="eyebrow">Broker terms</span>
<h1>Terms for HiFlatmate for brokers</h1>
<p class="muted">Last updated: 1 December 2026. Draft: these terms will be replaced by the final text from our lawyer.</p>
<div class="note">These terms apply to the broker plans and the API. The general <a href="/terms/">terms of use</a> and the <a href="/privacy/">privacy policy</a> also apply.</div>
<h2>1. Who we are</h2>
<p>The service is run by Peereve Technologies Private Limited ("we"). Registered office: 176F, Sainik Colony, Jammu, 180011, India. GSTIN 01AANCP6432F1ZM. Contact: support@hiflatmate.com.</p>
<h2>2. What you buy</h2>
<p><b>Annual plan.</b> Access to the broker dashboard for 365 days from payment, with 250 leads. A lead is one place whose contact you open. A place with a phone number uses one lead; a place without a phone number uses half a lead. A place counts once per account. Unused leads end with the plan. The plan does not renew by itself.</p>
<p><b>Credits.</b> Prepaid credits for the API and for leads after the annual plan's leads. A place with a phone number costs ₹200, a place without one ₹100. Each top-up stays valid for 365 days from the payment; the oldest credit is used first.</p>
<p><b>Price.</b> The annual price shown at checkout applies to your purchase. The price for new buyers rises by ₹5,000 after every three sales. If you renew before your end date, you keep the price you first paid.</p>
<h2>3. Taxes and invoices</h2>
<p>All prices are without GST. GST at 18% is added at checkout. We issue a tax invoice for every payment with the company name, GSTIN (optional) and billing state you give us. You are responsible for these details being correct.</p>
<h2>4. Refunds</h2>
<p>Leads and credits that were used are not refunded. Unused credits and unused leads are not refunded. If we take a payment or a charge and do not deliver the data for it, we refund that payment or charge. Write to support@hiflatmate.com.</p>
<h2>5. One account, one person</h2>
<p>An account is for one person with one verified phone number. Do not share your login. We may limit active sessions. An API key belongs to its account; keep it secret and revoke it if it is exposed.</p>
<h2>6. Use of the data</h2>
<ul><li>Use the data only to offer rental services to your own clients.</li>
<li>Do not publish, resell or share exported data or contacts with the public or with other businesses.</li>
<li>Follow the law when you contact people, including the rules on telemarketing and personal data.</li>
<li>Stop contacting a person who asks you to stop.</li></ul>
<h2>7. What we do not promise</h2>
<p>Listings are posted by owners and flatmates. We remove posts that look like broker posts by rules, and we show a closed tag when we know a place is closed. We do not check identities, visit flats or promise that a place is still available or that a contact will answer.</p>
<h2>8. Suspension</h2>
<p>We may suspend an account that breaks these terms, for example by sharing a login, reselling data or misusing contacts. Paid amounts for the remaining time are not refunded in that case.</p>
<h2>9. Law</h2>
<p>These terms follow the laws of India.</p>
</div></main>'''
    return page('Broker terms · HiFlatmate for brokers', 'Terms for HiFlatmate broker plans and the API.', 'terms', body)


def write(rel, text):
    path = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: f.write(text)
    os.replace(tmp, path)


def main():
    feed = load_feed()
    pages = {'index.html': landing(feed), 'app/index.html': app_page(), 'api/index.html': api_landing(feed),
             'api/docs/index.html': docs_page(feed), 'terms/index.html': terms_page()}
    for rel, text in pages.items():
        assert 'facebook' not in text.lower(), f'source word in /brokers/{rel}'
        assert 'noindex' in text, rel
        write(rel, text)
    print(f'broker pages: {len(pages)} written to {os.path.relpath(OUT, HERE)} (feed: {"yes" if feed else "missing, examples used"})')


if __name__ == '__main__':
    main()

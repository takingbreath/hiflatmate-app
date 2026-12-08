"""Build the public, crawlable pages of hiflatmate.com as static HTML (Round 2).

Reads data.json (built by build_data.py), geo/, content/area_texts.json.
Writes: index.html (landing), bangalore/** (city, area, need, near and place pages), safety/, how-it-works/,
robots.txt, sitemap*.xml, assets/suggest.json, assets/og/*.png, server/places_live.json, server/gone.json.
Every page we want found shows the free facts without login, including the society name. Contact, full post text and exact location stay locked."""
import datetime as dt, glob, hashlib, heapq, html, json, math, os, re, shutil, statistics as st, urllib.parse
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    REPORTED_CLOSED = set(json.load(open(f'{HERE}/server/availability.json')).get('closed', []))
except FileNotFoundError:
    REPORTED_CLOSED = set()
W = os.path.dirname(HERE)
SITE = 'https://hiflatmate.com'
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
NOW = dt.datetime.fromisoformat(os.environ['HF_NOW']) if os.environ.get('HF_NOW') else dt.datetime.now(IST).replace(tzinfo=None)   # HF_NOW: equality runs (Step 4)
TODAY = NOW.date()
D = json.load(open(f'{HERE}/data.json'))
ROWS, GIFS, PLACES, METRO = D['rows'], D['gifs'], D['places'], D['metro']
GEO = json.load(open(f'{W}/geo/geo.json'))['loc']
TX = json.load(open(f'{HERE}/content/area_texts.json')) if os.path.exists(f'{HERE}/content/area_texts.json') else {'areas': {}, 'hubs': {}, 'city': {}}
ICONS = {}
OFFER = {'Room in shared flat', 'Whole flat for rent', 'PG / co-living'}
FIRST_WAVE = ['HSR Layout', 'Koramangala', 'Whitefield', 'Electronic City', 'Marathahalli', 'Indiranagar', 'Bellandur', 'BTM Layout', 'Sarjapur Road']
HUBS = [  # name, slug, point key in PLACES or fixed point
    ('Manyata Tech Park', 'manyata-tech-park', 'Manyata Tech Park', None),
    ('Bagmane Tech Park', 'bagmane-tech-park', 'Bagmane Tech Park', None),
    ('Embassy Tech Village', 'embassy-tech-village', 'Embassy Tech Village', None),
    ('ITPL Whitefield', 'itpl-whitefield', None, (12.9866, 77.7366)),
    ('Electronic City', 'electronic-city', 'Infosys Electronic City', None),
    ('RMZ Ecospace', 'rmz-ecospace', 'RMZ Ecospace', None),
]
NEAR_KM = 5.0
PER_PAGE = 40
FONTS = ('<link rel="preload" href="/assets/fonts/young-serif-latin.woff2" as="font" type="font/woff2" crossorigin>'
         '<link rel="preload" href="/assets/fonts/figtree-latin.woff2" as="font" type="font/woff2" crossorigin>'
         '<style>' + open(f'{HERE}/assets/fonts.css').read().replace('\n', '') + '</style>')

AN = json.load(open(f'{HERE}/content/analytics.json')) if os.path.exists(f'{HERE}/content/analytics.json') else {}
ANALYTICS = ''
if AN.get('clarity') and False:   # SEO layer 2 (20 Nov): Clarity loads from an.js after the first interaction or idle
    ANALYTICS += ('<script>(function(c,l,a,r,i,t,y){c[a]=c[a]||function(){(c[a].q=c[a].q||[]).push(arguments)};'
                  't=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);'
                  '})(window,document,"clarity","script","' + AN['clarity'] + '");</script>')
esc = lambda s: html.escape(str(s if s is not None else ''), quote=True)
def slug(s): return re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', (s or '').lower())).strip('-')
def km(a, b):
    r = math.pi / 180; x = math.sin((b[0] - a[0]) * r / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin((b[1] - a[1]) * r / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))
def metro_txt(r):
    if not r.get('metro'): return ''
    if r.get('metroApprox'): return f"near {r['metro']} metro" if r['metroKm'] < 1.5 else f"about {round(r['metroKm'])} km to {r['metro']} metro"
    return f"{r['metroKm']} km to {r['metro']} metro"
def qs(v): return urllib.parse.quote(str(v))
def money(n): return '₹{:,}'.format(int(n)) if n else ''
def alert_box(app_q, where):
    """Free email alert sign-up on area and near pages (sales plan, 20 Nov 2026: catch the visitor before the paywall).
    Logged out: login, then the app opens the alert sheet. Logged in: hf.js points the link straight at the alert sheet."""
    app = '/app/?' + app_q + '&alert=1'
    return (f'<section class="sec alertbox"><h2>Get new places {esc(where)} by email</h2><p class="prose">We email you once a day when a new place is posted here. It is free, and you can stop it with one click.</p>'
            f'<a class="btn pri" href="/login/?next={qs(app)}" data-alert="{esc(app)}">🔔 Email me new places</a>'
            '<p class="note" style="margin-top:12px">Moving soon and no time to call around? With <a href="/pricing/#find">Concierge</a> (standard ₹2,499), we check availability and your agreed requirements with the poster and send up to 5 availability-checked matches within 48 hours of your completed brief. The early-bird offer gives the first 10 new paid customers All Access for ₹399 or Concierge for ₹599, with no fixed end date or countdown. Eligibility and your exact price are shown before payment.</p></section>')
def kfmt(n): return ('₹%gk' % round(n / 1000, 1)).replace('.0k', 'k') if n else ''
def ic(name, cls=''): return ICONS.get(name, '').replace('<svg ', f'<svg class="i {cls}" width="18" height="18" aria-hidden="true" ', 1)
def posted(r):
    try: return dt.datetime.strptime(r['posted'][:16], '%Y-%m-%dT%H:%M')
    except Exception: return NOW - dt.timedelta(days=40)
def ago(r):
    h = (NOW - posted(r)).total_seconds() / 3600
    if h < 1: return 'just now'
    if h < 24: return f'{int(h)} h ago'
    d = int(h // 24); return 'yesterday' if d == 1 else f'{d} days ago'
def avail_label(r):
    a = r.get('avail')
    if not a: return (r.get('availText') or '').split(',')[0]
    try: d = dt.date.fromisoformat(a[:10])
    except Exception: return r.get('availText') or ''
    return 'Available now' if d <= TODAY + dt.timedelta(days=3) else 'From ' + d.strftime('%-d %b' if d.year == TODAY.year else '%-d %b %Y')
KSHORT = {'Room in shared flat': 'Room', 'Whole flat for rent': 'Whole flat', 'PG / co-living': 'PG'}
FOR = {'Female': 'women', 'Male': 'men'}
def contact_label(r):
    return {'Room in shared flat': 'Contact the flatmate', 'PG / co-living': 'Contact the PG'}.get(r['kind'], 'Contact the poster')
def title_of(r):
    k = r['kind']; b = r.get('bhk') or ''
    if k == 'Room in shared flat': t = f'Room in {b}' if b else 'Room in a shared flat'
    elif k == 'Whole flat for rent': t = f'{b} flat' if b else 'Whole flat'
    else: t = 'PG room'
    return t
HAS = {'phone': '📞 phone number', 'whatsapp': '💬 WhatsApp link', 'email': '✉️ email', 'map': '📍 exact location (Google Maps pin)', 'form': '📝 the poster’s form'}
def has_line(r):
    inc = [HAS[k] for k in r.get('has') or [] if k in HAS]
    return f'<p class="incl"><b>This post includes:</b> {" · ".join(inc)}</p>' if inc else ''
def poster_history(r):
    return ''
def slug_of(r): return slug(title_of(r) + ('-' + FOR[r['for']] if r.get('for') in FOR else ''))[:40]

def is_live(r):
    if r.get('gone') or r['id'] in REPORTED_CLOSED: return False
    return is_open(posted(r), r.get('avail'), NOW)
offers = sorted([r for r in ROWS if r['kind'] in OFFER and (r.get('city') or 'Bangalore') == 'Bangalore'], key=posted, reverse=True)
import sys; sys.path.insert(0, HERE)
from live_rule import is_open
LIVE = [row for row in offers if is_live(row)]
GONE = [row for row in offers if not is_live(row)]
DUP = {}
GROUP = {row["id"]: row["id"] for row in offers}
HELD_GROUPS = set()

AREA = {}  # name -> slug
for r in LIVE:
    if r.get('loc'): AREA.setdefault(r['loc'], slug(r['loc']))
def url_of(r):
    a = AREA.get(r.get('loc'))
    return f"/bangalore/{a}/r/{r['id']}-{slug_of(r)}/" if a else f"/bangalore/r/{r['id']}-{slug_of(r)}/"
def first_url(r): return url_of(r) if r.get('loc') in AREA or not r.get('loc') else f"/bangalore/{slug(r['loc'])}/r/{r['id']}-{slug_of(r)}/"
# Step 3 (30 Nov 2026): a place keeps the id and URL of its first publication (hfsite/place_ids.py); a repost changes
import place_ids
try: PREV_REG = json.load(open(f'{HERE}/server/places_registry.json'))
except FileNotFoundError: PREV_REG = {}
BYID = {r['id']: r for r in offers}
G_MEM, G_REP, G_ST = defaultdict(list), {}, {}
for r in offers: G_MEM[GROUP[r['id']]].append(r['id'])
for r in LIVE: G_REP[GROUP[r['id']]] = r['id']; G_ST[GROUP[r['id']]] = 'live'
for r in GONE:   # the newest post of a place that is no longer live (GONE is newest first)
    k = GROUP[r['id']]
    if k not in G_ST: G_REP[k] = r['id']; G_ST[k] = 'closed'
# owner, 30 Nov 2026: a closed place keeps its page for always (neutral copy, "Check availability"); known taken = the poster
# (neutral, no poster name or picture); after login "Check availability" says it is no longer available.
for k in HELD_GROUPS:
    if k in G_MEM: G_REP[k] = G_MEM[k][0]; G_ST[k] = 'held'
G_MEM = {k: v for k, v in G_MEM.items() if k in G_REP}
PLACE_OF, REG = place_ids.assign(G_MEM, G_REP, G_ST, PREV_REG, lambda pid, sid: first_url(dict(BYID[sid], id=pid)),
                                 taken={r['id'] for r in ROWS}, now=NOW.strftime('%Y-%m-%dT%H:%M'))
for r in LIVE + GONE: r['_place'] = PLACE_OF[GROUP[r['id']]]; r['_url'] = REG['places'][r['_place']]['url']
CLOSED_REPS = [BYID[G_REP[k]] for k in G_MEM if G_ST.get(k) == 'closed']
TAKEN = {G_REP[k] for k in G_MEM if G_ST.get(k) == 'closed' and (BYID[G_REP[k]].get('gone') == 'filled' or any(x in REPORTED_CLOSED for x in G_MEM[k]))}
DELETED = {G_REP[k] for k in G_MEM if G_ST.get(k) == 'closed' and BYID[G_REP[k]].get('gone') == 'deleted'}
OLD_DAYS = 90   # owner, 30 Nov 2026 (privacy): pages of posts older than this show no poster name or picture
def no_poster(r): return (NOW - posted(r)).days > OLD_DAYS or r['id'] in DELETED
def page_info(r):
    """What the API needs to answer "Check availability" after login (hfapi/main.py place_status)."""
    return {'posted': r.get('posted'), 'avail': r.get('avail'), 'taken': r['id'] in TAKEN or r['id'] in DELETED, 'area': r.get('loc'), 'kind': r.get('kind'),
            'for': r.get('for'), 'title': title_of(r) + (', ' + r['loc'] if r.get('loc') else '')}
for r in LIVE + CLOSED_REPS: REG['places'][r['_place']]['info'] = page_info(r)
# society pages (owner, 30 Nov 2026; the society name is public since 19 Nov, the exact address stays paid): a society with
# 3+ live places gets /bangalore/society/<slug>/ (indexed from 5); its place pages link to it
def soc_key(n): return re.sub(r'[^a-z0-9]+', ' ', (n or '').lower()).strip()
SOC = defaultdict(lambda: {'live': [], 'old': []})
for r in LIVE:
    if r.get('soc') and len(soc_key(r['soc'])) >= 4: SOC[soc_key(r['soc'])]['live'].append(r)
for r in CLOSED_REPS:
    if r.get('soc') and soc_key(r['soc']) in SOC: SOC[soc_key(r['soc'])]['old'].append(r)
SOC_PAGE = {}
for k, v in SOC.items():
    if len(v['live']) < 3: continue
    name = Counter(r['soc'].strip() for r in v['live']).most_common(1)[0][0]
    area = Counter(r.get('loc') for r in v['live'] if r.get('loc')).most_common(1)
    SOC_PAGE[k] = {'name': name, 'area': area[0][0] if area else None, 'path': f'/bangalore/society/{slug(name)}/', 'index': len(v['live']) >= 5}
NEW7 = sum(1 for r in LIVE if (NOW - posted(r)).total_seconds() < 7 * 86400)   # sales copy (20 Nov): the pass sells "new places every day", not a fixed count
HEAT =sorted((r.get('cc', 0) or 0) + (r.get('rc', 0) or 0) for r in LIVE)
HOT = max(5, HEAT[int(len(HEAT) * .85)] if HEAT else 5)
BY_AREA = defaultdict(list)
for r in LIVE:
    if r.get('loc'): BY_AREA[r['loc']].append(r)
def area_pt(name): return GEO.get(name)

# ---------- shared page parts ----------
def head(title, desc, path, robots='index,follow', og_img='/assets/og/bangalore.png', ld=None, body_cls='', extra='', inline_css=False):
    title=re.sub(r'\b[\d,]+ (?=(?:places|rooms|listings)\b)', '', title)
    desc=re.sub(r'\b[\d,]+ (?=(?:places|rooms|listings)\b)', '', desc)
    desc=desc[:1].upper()+desc[1:]   # 30 Nov 2026: a removed count must not leave a small first letter
    url = SITE + path
    lds = ''.join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in (ld or []))
    return f'''<!doctype html>
<html lang="en-IN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{robots + (',max-image-preview:large' if robots == 'index,follow' else '')}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website"><meta property="og:site_name" content="HiFlatmate"><meta property="og:locale" content="en_IN">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}{og_img}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{esc(title)}"><meta name="twitter:description" content="{esc(desc)}"><meta name="twitter:image" content="{SITE}{og_img}">
<meta name="theme-color" content="#ffffff">
<link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
{FONTS}
{('<style>' + HF_CSS + '</style><link rel="prefetch" href="/assets/hf.css?v=' + VER + '" as="style">') if inline_css else '<link rel="stylesheet" href="/assets/hf.css?v=' + VER + '">'}
<link rel="stylesheet" href="/assets/journey.css?v={VER}">
{lds}
<script src="/assets/landing.js?v={VER}"></script>
{ANALYTICS}
<script src="/assets/an.js?v={VER}" defer></script>{extra}
</head>
<body id="top"{(' class="' + body_cls + '"') if body_cls else ''}>'''

def header(home=False):
    return f'''<header class="hdr gut"><div class="wrap"><a class="logo" href="/" aria-label="HiFlatmate home"><span class="hi">hi</span>flatmate</a>
<nav><a class="hide-s" href="/bangalore/">Bangalore</a>{'' if home else '<a class="hide-s" href="/pricing/">Pricing</a>'}<a class="btn-login" id="acct" href="/login/">Log in</a></nav></div></header>'''

def footer():
    top = sorted(BY_AREA, key=lambda a: (-len(BY_AREA[a]), a))[:8]
    areas = ''.join(f'<li><a href="/bangalore/{AREA[a]}/">Flatmates in {esc(a)}</a></li>' for a in top if a in AREA_PAGES)
    hubs = ''.join(f'<li><a href="/bangalore/near/{s}/">Near {esc(n)}</a></li>' for n, s, *_ in HUBS if s in NEAR_PAGES)
    return f'''<footer class="foot"><div class="in">
<div class="brand"><a class="logo" href="/" aria-label="HiFlatmate home"><span class="hi">hi</span>flatmate</a><p>Rooms, flats and flatmates in Bangalore. No brokerage.</p></div>
<div class="fcols">
<div><p class="fh">Areas</p><ul><li><a href="/bangalore/">Flats and flatmates in Bangalore</a></li>{areas}</ul></div>
<div><p class="fh">Near offices</p><ul>{hubs}<li><a href="/bangalore/near/">All offices, colleges and metro</a></li><li><a href="/bangalore/earlier/">Earlier posts by area</a></li>{'<li><a href="/bangalore/society/">Rooms by society</a></li>' if SOC_PAGE else ''}<li><a href="/bangalore/rent-report/">Bangalore rent report</a></li><li><a href="/data/">Rent data (CSV, JSON)</a></li>{'<li><a href="/guides/">Guides</a></li>' if GUIDES else ''}{'<li><a href="/bangalore/questions/">Questions and answers</a></li>' if FAQ.get('city') else ''}</ul></div>
<div><p class="fh">HiFlatmate</p><ul><li><a href="/about/">About</a></li><li><a href="/how-it-works/">How it works</a></li><li><a href="/safety/">Safety</a></li><li><a href="/pricing/">Pricing</a></li><li><a href="/contact/">Contact us</a></li></ul></div>
<div><p class="fh">Legal</p><ul><li><a href="/terms/">Terms</a></li><li><a href="/privacy/">Privacy</a></li><li><a href="/refund/">Refunds and cancellations</a></li><li><a href="/shipping/">Delivery policy</a></li></ul></div>
</div></div>
<p class="co">HiFlatmate is a service of Peereve Technologies Private Limited. <a href="/contact/">Contact us</a>.</p>
</footer>
<a class="help" href="/api/support/whatsapp" target="_blank" rel="noopener" data-wa><svg class="wa" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2m0 2a8 8 0 1 1-4.5 14.6l-.4-.2-2.3.6.6-2.2-.3-.5A8 8 0 0 1 12 4m-3 3c-.4 0-.8.2-1 .5-.7 1-.6 2.4.2 3.9 1.2 2.3 3.4 4.2 5.8 4.9 1.4.4 2.4.1 3-.8.3-.4.5-1 .4-1.3-.1-.2-1.9-1.1-2.2-1.2-.3-.1-.5 0-.7.3l-.8.9c-.2.2-.4.2-.7.1-1.4-.6-2.6-1.6-3.3-2.9-.2-.3-.1-.5.1-.7l.6-.8c.2-.2.2-.4.1-.7L9.5 7.3c-.1-.2-.2-.3-.5-.3"/></svg><span>Need help?</span></a>
<script src="/assets/offers.js?v={VER}" defer></script>
<script src="/assets/journey.js?v={VER}" defer></script>
<script src="/assets/hf.js?v={VER}" defer></script>
</body></html>'''

def crumbs(items):
    out = []
    for i, (name, path) in enumerate(items):
        out.append(f'<a href="{path}">{esc(name)}</a>' if i < len(items) - 1 else f'<span aria-current="page">{esc(name)}</span>')
    ld = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': SITE + p} for i, (n, p) in enumerate(items)]}
    return '<nav class="crumbs wrap" aria-label="Breadcrumb">' + ' › '.join(out) + '</nav>', ld

def card(r, dist_from=None, eager=False, sizes=None, browse=False, neutral=False):
    """neutral (30 Nov 2026, earlier posts): no move-in, no 'new' or 'in demand' badge, no poster name; the post date only."""
    ph = (r.get('photos') or [])[:1]
    title = title_of(r) + (' · ' + r['loc'] if r.get('loc') else '')
    alt = photo_alt(r)
    img = pic(ph[0], alt, eager, sizes or CARD_SIZES, card=True) if ph else f'<div class="none">{esc(r.get("bhk") or KSHORT[r["kind"]])}<small>No photos in the post</small></div>'
    if not ph and r.get('gif') in GIFS:
        g=GIFS[r['gif']]
        img=(f'<figure class="card-vibe"><picture><source media="(prefers-reduced-motion: reduce)" srcset="https://media.giphy.com/media/{esc(g["id"])}/480w_s.jpg"><img src="https://media.giphy.com/media/{esc(g["id"])}/giphy.webp" alt="Vibe illustration, no property photos shared" width="640" height="480" loading="lazy"></picture><figcaption>Vibe illustration · No photos shared · GIPHY</figcaption></figure>')
    heat = (r.get('cc') or 0) + (r.get('rc') or 0)
    new = (NOW - posted(r)).total_seconds() < 86400
    badge = '' if neutral else '<span class="badge">New today</span>' if new else ('<span class="badge hot">🔥 In demand</span>' if heat >= HOT else '')
    stk = f'<span class="stk">{esc(r.get("vemoji") or "")} {esc(r.get("vtag") or "")}</span>' if r.get('vtag') else ''
    av = '' if neutral else avail_label(r)
    stl = f'<span class="now">{esc(av)}</span>' if av == 'Available now' else esc(av)
    who = FOR.get(r.get('for'))
    st_ = ' · '.join(x for x in [stl, 'for ' + who if who else '', esc(r.get('home') or '')] if x)
    ex = []
    if dist_from:   # most places are located by their area only: say "about" then
        d_ = dist_from[1]
        ex.append(f'<span class="dist">{("about " + str(max(1, round(d_))) + " km") if r.get("metroApprox") else f"{d_:.1f} km"} from {esc(dist_from[0])}</span>')
    if r.get('metro') and not (dist_from and dist_from[0] == r['metro'] + ' metro'): ex.append('🚇 ' + esc(metro_txt(r)))
    if heat: ex.append(f'👀 {heat} interested')
    by = r.get('by') or 'Anonymous'
    rent = f'{money(r["rent"])}<small>/month</small>' if r.get('rent') else '<small>Rent not given</small>'
    # 3 Dec 2026 (SEO findings item 5): the href is always the place page, so Google follows it; browse cards keep the
    # 21 Nov browse-first rule (a visitor's click opens the place in the app) through data-app-open in hf.js
    return f'''<a class="card" href="{r['_url']}" data-id="{r['id']}" data-listing-card="{r['id']}"{f' data-app-open="{esc(r["id"])}"' if browse else ''}>
<div class="ph">{img}{badge}{stk}</div>
<div class="bd"><div class="rent">{rent}</div><div class="t">{esc(title)}</div>{('<div class="soc">🏢 ' + esc(r['soc']) + '</div>') if r.get('soc') else ''}<div class="st">{st_}</div><div class="ex">{' · '.join(ex)}</div>
{f'<div class="by">Posted on {posted(r).strftime("%-d %b %Y")}</div>' if neutral else f'<div class="by"><span class="ini"{av_attr(r)}>{esc(by[0])}</span>{esc(by)} · {ago(r)}</div>'}</div></a>'''

# cards are 264-380 css px wide: 360w and 640w are enough (SEO layer 2: the 1280 file was picked on phones)
CARD_SIZES = '(max-width:599px) calc(100vw - 40px), (max-width:899px) calc(50vw - 40px), 270px'
AVATARS = {f[:-4] for f in os.listdir(f'{HERE}/server/avatars') if f.endswith('.jpg')} if os.path.isdir(f'{HERE}/server/avatars') else set()
def av_attr(r):   # only posters with a photo get data-p, so the page never asks /api/avatar for a photo that does not exist
    p_ = r.get('poster') or ''
    return f' data-p="{esc(p_)}"' if p_ in AVATARS else ''
def photo_alt(r, i=None, n=None):
    bits = [x for x in [(r.get('furn') or '').replace('Fully furnished', 'furnished').replace('Semi furnished', 'semi-furnished').replace('Unfurnished', 'unfurnished')] if x]
    t = title_of(r)
    room = []
    if r['kind'] == 'Room in shared flat' and r.get('room') and r['room'] != 'Private room': room.append(r['room'].lower())
    if r.get('bath') and 'ttached' in r['bath']: room.append('attached bathroom')
    if r.get('balcony'): room.append('balcony')
    s_ = ' '.join(bits + [t[0].lower() + t[1:] if bits else t]) + (' with ' + ' and '.join(room) if room else '') + (' in ' + r['loc'] if r.get('loc') else ', Bangalore')
    s_ = s_[0].upper() + s_[1:]
    return s_ + (f', photo {i} of {n}' if i else '')
try: R2_PUB = set(json.load(open(f'{HERE}/server/pub_photos.json')))   # 30 Nov 2026: old photos live only in R2
except FileNotFoundError: R2_PUB = set()
def _has_pub(n): return n in R2_PUB or os.path.exists(f'{HERE}/pub_p/{n}')
def pic(name, alt, eager=False, sizes='100vw', card=False):
    b = name[:-4]
    att = 'fetchpriority="high"' if eager else 'loading="lazy"'
    if _has_pub(f'{b}.webp'):
        big = f', /p/{b}-1280.webp 1280w' if _has_pub(f'{b}-1280.webp') and not card else ''
        return (f'<picture><source type="image/webp" srcset="/p/{b}-360.webp 360w, /p/{b}.webp 640w{big}" sizes="{sizes}">'
                f'<img src="/p/{name}" alt="{esc(alt)}" width="640" height="480" {att} decoding="async"></picture>')
    return f'<img src="/p/{name}" alt="{esc(alt)}" width="640" height="480" {att} decoding="async">'

def stats_for(rs):
    rooms = [r['rent'] for r in rs if r['kind'] == 'Room in shared flat' and r.get('rent')]
    deps = [r['depositAmt'] for r in rs if r.get('depositAmt')]
    return {'n': len(rs), 'rooms': len(rooms), 'min': min(rooms) if rooms else None, 'max': max(rooms) if rooms else None,
            'median': int(round(st.median(rooms), -2)) if rooms else None, 'dep': int(round(st.median(deps), -3)) if deps else None,
            'women': sum(r.get('for') == 'Female' for r in rs), 'men': sum(r.get('for') == 'Male' for r in rs), 'any': min((r['rent'] for r in rs if r.get('rent')), default=None)}

def stat_boxes(s, query=''):
    base=dict(urllib.parse.parse_qsl(query))
    def tile(text, filters):
        href='/app/?'+urllib.parse.urlencode({**base,**filters})
        return f'<a class="stat" data-app-link="quick_filter" href="{esc(href)}"><b>{text}</b><span>Explore places ↗</span></a>'
    return '<div class="stats">'+''.join([tile('Shared flats',{'kind':'room'}),tile('Whole flats',{'kind':'flat'}),tile('For women',{'for':'Female'}),tile('Under ₹15,000',{'max':'15000'})])+'</div>'

def faq_block(faqs):
    if not faqs: return ''
    return '<div class="faq">' + ''.join(f'<details><summary>{esc(f["q"])}</summary><p>{esc(f["a"])}'
                                         + (f' <a href="{esc(f["link"]["href"])}">{esc(f["link"]["text"])}</a>' if isinstance(f.get('link'), dict) and f['link'].get('href', '').startswith('/') else '')
                                         + '</p></details>' for f in faqs) + '</div>'

def write(path, content, cta=None):
    """cta (30 Nov 2026, owner: every SEO page leads into /app): (href, label) adds a large app button under the H1 and the
    phone sticky bar; href carries src=seo-<page type> so the funnel can be measured per page type."""
    if cta:
        b = f'<a class="btn pri" data-app-link="page_cta" href="{esc(cta[0])}">{esc(cta[1])}</a>'
        content = content.replace('</h1>', f'</h1><p class="appcta">{b}</p>', 1)
        content = content.replace('</body>', f'<a class="stickycta" data-app-link="page_sticky" href="{esc(cta[0])}">{esc(cta[1])}</a></body>', 1)
    # Hide inventory-size marketing without altering property facts or statistical report samples.
    if '/r/' not in path and '/rent-report' not in path and not path.startswith(('/data/','/guides/')):
        content=re.sub(r'\b[\d,]+ (?=(?:live )?(?:places|listings)\b)', '', content)
        content=re.sub(r'\b[\d,]+ new today\b', 'New listings added daily', content)
        content=re.sub(r'\b[\d,]+ (?=rooms, flats and PGs\b)', '', content)
        content=re.sub(r'(class="answer">)([a-z])', lambda m: m.group(1)+m.group(2).upper(), content)   # "places in X are..." -> "Places in X are..."
    # Display punctuation consistently without rewriting stored listing descriptions.
    content = content.replace(chr(8212), ' - ')
    content = PS.stamp(path, content)
    fp = os.path.join(HERE, path.strip('/'), 'index.html') if path.endswith('/') else os.path.join(HERE, path.strip('/'))
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    open(fp, 'w').write(content)
    SIZES[path] = len(content.encode())

SIZES, SITEMAP_PAGES, SITEMAP_PLACES = {}, [], []
# (the API then answers 301 or 410); deploy.sh syncs this folder with --delete
shutil.rmtree(f'{HERE}/bangalore', ignore_errors=True)
from page_state import PageState, UPD   # honest dates + 7-day index hold (20 Nov 2026)
PS = PageState(HERE, TODAY)
UPDATED = UPD   # each page's own date replaces this marker in write()
VER = hashlib.sha1(open(f'{HERE}/assets/hf.css', 'rb').read() + open(f'{HERE}/assets/hf.js', 'rb').read() + open(f'{HERE}/assets/an.js', 'rb').read() + open(f'{HERE}/assets/offers.js', 'rb').read() + open(f'{HERE}/assets/journey.js', 'rb').read() + open(f'{HERE}/assets/journey.css', 'rb').read() + open(f'{HERE}/assets/landing.js', 'rb').read()).hexdigest()[:8] if os.path.exists(f'{HERE}/assets/hf.js') else '1'
def lastmod(rs): return max((posted(r) for r in rs), default=NOW).strftime('%Y-%m-%d')

# which pages exist (needed by footer and links before pages are written)
AREA_PAGES = {a for a, rs in BY_AREA.items() if PS.hold(f'/bangalore/{AREA[a]}/', len(rs) >= 3)}
def hub_pt(h): return PLACES.get(h[2]) if h[2] else h[3]
NEAR = {}
for h in HUBS:
    pt = hub_pt(h)
    if not pt: continue
    near = sorted(((km(pt, (r['lat'], r['lng'])), r) for r in LIVE if r.get('lat') is not None), key=lambda x: x[0])
    NEAR[h[1]] = (h, pt, [(d, r) for d, r in near if d <= NEAR_KM])
NEAR_PAGES = {s for s, (_, _, rs) in NEAR.items() if PS.hold(f'/bangalore/near/{s}/', len(rs) >= 5)}
HF_CSS = open(f'{HERE}/assets/hf.css').read().replace('\n', '')
exec(open(f'{HERE}/seo_layer.py').read())   # SEO layer 2 (20 Nov 2026): metro, office, college pages, rent report, guides
exec(open(f'{HERE}/rent_data.py').read())   # rent data v2 (20 Nov 2026): report, monthly editions, /data/ files (replaces seo_layer.rent_report)

# ---------- pagination: every live place is linked from an indexable list page ----------
def pager(base, n, cur):
    if n <= 1: return ''
    u = lambda i: base if i == 1 else f'{base}page/{i}/'
    prev = f'<a class="btn" rel="prev" href="{u(cur - 1)}">← Previous</a>' if cur > 1 else ''
    nxt = f'<a class="btn pri" rel="next" href="{u(cur + 1)}">Next page →</a>' if cur < n else ''
    nums = ' '.join(f'<a href="{u(i)}">{i}</a>' if i != cur else f'<b aria-current="page">{i}</b>' for i in range(1, n + 1))
    return f'<nav class="pager" aria-label="More pages">{prev}{nxt}<div class="nums">Pages: {nums}</div></nav>'

PAGER_PATHS = {}   # base -> its /page/N/ paths (3 Dec 2026: the paged lists of sitemap pages go into the sitemap)
def extra_pages(base, title, desc, h1, items, per, card_fn, crumb_items):
    n = max(1, math.ceil(len(items) / per))
    for i in range(2, n + 1):
        path = f'{base}page/{i}/'; PAGER_PATHS.setdefault(base, []).append(path)
        cr, ld = crumbs(crumb_items + [(f'Page {i}', path)])
        write(path, f'''{head(f'{title} (page {i}) | HiFlatmate', desc, path, 'index,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>{esc(h1)} (page {i})</h1>
<section class="sec"><div class="grid">{''.join(card_fn(x, j < 2) for j, x in enumerate(items[(i - 1) * per:i * per]))}</div>{pager(base, n, i)}</section></div></main>
{footer()}''')
    return n

NEED_TEXT = {
    'female': ('These places ask for a woman flatmate, or say women are welcome. Many are rooms in flats where other women already live. Check who lives there, the guest rules and the notice period before you pay anything.',
               [('Are these rooms only for women?', 'Each place says who it is for. "For women" means the poster asked for a woman flatmate. Ask the poster about guests and house rules.'),
                ('Which areas have the most rooms for women?', 'The area buttons above show where most rooms for women are this month. Tap one to see only that area.'),
                ('How do I stay safe when I visit?', 'Visit in daylight, meet the flatmates in the flat and never pay token money before you see the room. Our safety page has more tips.')]),
    'male': ('These places ask for a man flatmate. Most are rooms in shared 2BHK or 3BHK flats near the big tech areas. Check the rent split, the deposit and the notice period before you move in.',
             [('Are these rooms only for men?', 'Each place says who it is for. "For men" means the poster asked for a man flatmate.'),
              ('What is usually not included in the rent?', 'Many posts list maintenance, electricity, Wi-Fi, a cook or a maid as extra. Each place shows what the poster wrote.'),
              ('How do I avoid scams?', 'Never pay token money before you see the room and meet the flatmates. Pay the deposit only against a written agreement.')]),
    'rooms': ('A single room in a shared flat is the most common choice for people who move to Bangalore for work. You get your own room and share the kitchen and living room. You usually pay a deposit and a share of the bills.',
              [('What does a single room cost?', 'It depends on the area. The typical rent above comes from the places listed now and changes as new posts come in.'),
               ('What is usually included?', 'Rent often excludes maintenance, electricity, Wi-Fi and a cook or maid. Each place lists what the poster wrote.'),
               ('A room in a flat or a PG?', 'A flat gives more space and privacy and usually needs a larger deposit. A PG often includes food and cleaning and needs a smaller deposit.')]),
    'whole-flats': ('These are whole flats for rent, usually for a group of friends, a couple or a family. Deposits for whole flats are often higher than for single rooms. Check the lease length and what the maintenance covers.',
                    [('How large is the deposit for a whole flat?', 'Each place shows the deposit the poster asked for. Ask whether it is refundable and what the landlord may deduct.'),
                     ('Can I rent a whole flat with friends?', 'Yes. Many of these posts welcome working professionals who share. Check the house rules for guests and pets.'),
                     ('Do I pay brokerage here?', 'HiFlatmate charges no brokerage. You talk to the person who posted the flat.')]),
    'under-15000': ('These places cost ₹15,000 a month or less, before extras. Lower rents are more common further from the tech parks and in PGs. Add maintenance, electricity and food when you compare.',
                    [('Which areas are cheaper?', 'The area buttons above show where most of these places are this month.'),
                     ('What extras should I add to the rent?', 'Maintenance, electricity, Wi-Fi and a cook or maid often come on top. Each place lists what the poster wrote.'),
                     ('Is a cheap room a risk?', 'Not by itself. Still, never pay token money before you see the room and meet the flatmates.')]),
}

# ---------- place pages ----------
_SIM = {}
def similar(r, n=6):
    """The n nearest live places of the same kind (item 2, 30 Nov 2026: the same order as the old full sort by km(),
    with the same float operations, but heapq.nsmallest and the cosines of the live places computed once)."""
    if not _SIM:
        rad = math.pi / 180
        for i, x in enumerate(LIVE):
            _SIM.setdefault(x['kind'], []).append((i, x, x.get('lat'), x.get('lng'), math.cos(x['lat'] * rad) if x.get('lat') is not None else None))
    pool = _SIM.get(r['kind'], [])
    if r.get('lat') is None: return [x for _, x, *_ in pool if x is not r][:n]
    rad = math.pi / 180; a0, a1 = r['lat'], r['lng']; ca = math.cos(a0 * rad)
    def key(t):
        if t[2] is None: return (99, t[0])
        x = math.sin((t[2] - a0) * rad / 2) ** 2 + ca * t[4] * math.sin((t[3] - a1) * rad / 2) ** 2
        return (12742 * math.asin(math.sqrt(x)), t[0])
    return [t[1] for t in heapq.nsmallest(n, (t for t in pool if t[1] is not r), key=key)]

FACT_ROWS = [('Rent', lambda r: (money(r['rent']) + ' a month') if r.get('rent') else 'Ask the poster'),
             ('Deposit', lambda r: money(r['depositAmt']) if r.get('depositAmt') else ''), ('Maintenance', lambda r: money(r['maint']) + ' a month' if r.get('maint') else ''),
             ('Move in', lambda r: r.get('availText') or avail_label(r)), ('Room', lambda r: r.get('room') or ''),
             ('Bathroom', lambda r: r.get('bath') or ''), ('Furnishing', lambda r: r.get('furn') or ''),
             ('Home', lambda r: ' '.join(x for x in [r.get('bhk'), r.get('home')] if x)), ('For', lambda r: {'Female': 'Women', 'Male': 'Men'}.get(r.get('for'), 'Open to all' if r.get('for') == 'Any' else 'Preference not stated')),
             ('Flatmates', lambda r: f"{r['mc']} live here" if r.get('mc') else ''), ('Society', lambda r: r.get('soc') or ''), ('Area', lambda r: r.get('loc') or 'Bangalore'),
             ('Nearest metro', lambda r: metro_txt(r)[0].upper() + metro_txt(r)[1:] if r.get('metro') else ''), ('Posted', lambda r: posted(r).strftime('%-d %b %Y'))]

AMEN_E = {'Swimming pool': '🏊', 'Gym': '🏋️', 'Clubhouse': '🏛️', 'Table tennis': '🏓', 'Badminton': '🏸', 'Tennis': '🎾', 'Squash': '🎾', 'Basketball': '🏀', 'Cricket': '🏏', 'Football': '⚽',
          'Jogging track': '🏃', 'Cycling track': '🚴', 'Kids play area': '🛝', 'Garden / park': '🌳', 'Yoga / meditation': '🧘', 'Indoor games': '🎲', 'Pool table': '🎱', 'Co-working space': '💻',
          'Library': '📚', 'Supermarket': '🛒', 'Cafe / food court': '☕', 'Party hall': '🎉', 'Amphitheatre': '🎭', 'Spa / sauna': '🧖', 'Lift': '🛗', 'Power backup': '🔋', '24x7 security': '🛡️',
          'CCTV': '📹', 'Car parking': '🚗', 'Bike parking': '🏍️', 'EV charging': '⚡', 'Gas pipeline': '🔥', '24x7 water': '💧', 'Rooftop / terrace': '🌇', 'Pet park': '🐾',
          'AC': '❄️', 'Geyser': '🚿', 'Washing machine': '🧺', 'Fridge': '🧊', 'TV': '📺', 'Microwave': '♨️', 'Oven': '♨️', 'Air fryer': '🍟', 'Dishwasher': '🍽️', 'Water purifier': '💧',
          'Sofa': '🛋️', 'Dining table': '🍽️', 'Wi-Fi': '📶', 'Inverter': '🔋', 'Modular kitchen': '🍳', 'Gas stove': '🔥', 'Utensils': '🥄', 'Bed': '🛏️', 'Mattress': '🛏️', 'Wardrobe': '🚪',
          'Study table': '📝', 'Chair': '🪑', 'Curtains': '🪟', 'Bathtub': '🛁', 'Private balcony': '🌤️', 'Attached bathroom': '🚽', 'Cook': '🧑‍🍳', 'Maid': '🧹', 'Housekeeping': '🧹',
          'Laundry': '👕', 'Meals included': '🍛'}
COST_L = [('rent', 'Rent'), ('maintenance', 'Maintenance'), ('deposit', 'Deposit (refundable)'), ('setup_cost', 'One-time setup share'), ('brokerage', 'Brokerage'),
          ('electricity', 'Electricity'), ('wifi', 'Wi-Fi'), ('cook', 'Cook'), ('maid', 'Maid'), ('food', 'Food')]
ROLE = {'owner': 'Owner', 'flatmate': 'Flatmate', 'poster': 'Posted it', 'caretaker': 'Caretaker'}
def chips(arr): return '<div class="chips">' + ''.join(f'<span class="chip2">{("<i>" + AMEN_E[a] + "</i>") if a in AMEN_E else ""}{esc(a)}</span>' for a in arr) + '</div>'
def more_blocks(r):
    out = []
    if r.get('highlights'): out.append('<div class="sec"><h2>Why you may like it</h2><ul class="hl">' + ''.join(f'<li>{esc(h)}</li>' for h in r['highlights'][:3]) + '</ul></div>')
    mates = [m for m in r.get('mates') or [] if isinstance(m, dict) and any(m.get(k) for k in ('gender', 'age', 'work', 'about'))]
    if mates and r['kind'] != 'Whole flat for rent':
        li = []
        for m in mates:
            g = {'Female': ('👩', 'Woman'), 'Male': ('👨', 'Man')}.get(m.get('gender'), ('🧑', 'Flatmate'))
            head_ = ', '.join(x for x in [g[1], f"{m['age']} yrs" if m.get('age') else ''] if x)
            li.append(f'<li><b>{g[0]} {esc(head_)}</b>{(" · " + esc(m["work"])) if m.get("work") else ""}{("<span>" + esc(m["about"]) + "</span>") if m.get("about") else ""}</li>')
        out.append('<div class="sec"><h2>Your flatmates</h2><ul class="mates">' + ''.join(li) + '</ul></div>')
    if r.get('amen'): out.append('<div class="sec"><h2>In the society</h2>' + chips(r['amen']) + '</div>')
    if r.get('inHome'): out.append('<div class="sec"><h2>In the home</h2>' + chips(r['inHome']) + '</div>')
    if r.get('extras'): out.append('<div class="sec"><h2>Also</h2>' + chips(r['extras']) + '</div>')
    c = r.get('costs') or {}
    rows = [f'<div><dt>{l}</dt><dd>{("None" if k in ("brokerage", "setup_cost", "deposit") else "Included in rent") if c[k] == 0 else money(c[k])}</dd></div>' for k, l in COST_L if k not in ("rent","deposit") and c.get(k) is not None]
    if c.get('other'): rows.append(f'<div><dt>Other</dt><dd>{esc(c["other"])}</dd></div>')
    if rows: out.append('<div class="sec"><h2>Costs</h2><dl class="facts">' + ''.join(rows) + '</dl></div>')
    L = r.get('lease') or {}
    lease = [(k, L.get(f)) for k, f in (('Notice period', 'notice'), ('Lock-in', 'lock_in'), ('Minimum stay', 'min_stay'), ('Available until', 'until')) if L.get(f)]
    if r.get('rules') or lease:
        out.append('<div class="sec"><h2>House rules and terms</h2>' + (('<ul class="hl">' + ''.join(f'<li>{esc(x)}</li>' for x in r['rules']) + '</ul>') if r.get('rules') else '')
                   + (('<dl class="facts">' + ''.join(f'<div><dt>{k}</dt><dd>{esc(v)}</dd></div>' for k, v in lease) + '</dl>') if lease else '') + '</div>')
    if r.get('nearby'): out.append('<div class="sec"><h2>Nearby</h2><ul class="hl">' + ''.join(f'<li>📍 {esc(n["place"])}{(" · " + esc(n["distance"])) if n.get("distance") else ""}</li>' for n in r['nearby']) + '</ul></div>')
    primary=[x for x in out if '<h2>Why you may like it' in x or '<h2>Costs' in x or '<h2>Your flatmates' in x]
    secondary=[x for x in out if x not in primary]
    return ''.join(primary)+(('<details class="listing-more"><summary>Amenities, house rules & nearby</summary>'+''.join(secondary)+'</details>') if secondary else '')
WA_SVG = ICONS.get('whatsapp-logo-fill', '')
def locked_preview(r):
    k = r.get('lock') or {}; ppl = k.get('people') or []
    rows = [f'<div class="person locked"><div class="pn"><b>🔒 {"Name" if i < (k.get("named") or 0) else "Contact"} hidden</b>{("<span>" + ROLE[role] + "</span>") if role in ROLE else ""}</div>'
            f'<div class="pc"><span class="call">📞 +91 ●●●●● ●●●●●</span><span class="wa">{WA_SVG}<span>WhatsApp</span></span></div></div>' for i, role in enumerate(ppl)]
    li = []
    if not ppl: li.append('💬 Message the person who posted it')
    if k.get('map'): li.append('📍 Exact location (Google Maps pin)')
    if k.get('email'): li.append('✉️ Email address')
    if k.get('form'): li.append('📝 The poster’s form')
    if k.get('links'): li.append('🔗 More photos or videos (links in the post)')
    if k.get('words'): li.append(f'📝 The full post ({k["words"]} words)')
    return '<div class="preview">' + ''.join(rows) + (('<ul class="hl">' + ''.join(f'<li>{x}</li>' for x in li) + '</ul>') if li else '') + '</div>'

def app_like(r, src):
    """The app with this place's area, type and gender, tagged with the page type (owner, 30 Nov 2026: every SEO page leads
    into /app, where the funnel is measured)."""
    q = [('area', r['loc'])] if r.get('loc') else []
    q += [('kind', {'Room in shared flat': 'room', 'Whole flat for rent': 'flat', 'PG / co-living': 'pg'}[r['kind']])] if r.get('kind') in OFFER else []
    q += [('for', r['for'])] if r.get('for') in ('Female', 'Male') else []
    return '/app/?' + urllib.parse.urlencode(q + [('src', src)])

# owner, 30 Nov 2026: a closed page never says whether the place is available; the poster's words about it go
AVAIL_RX = re.compile(r',?\s*\b(?:(?:is\s+)?(?:available|vacant|free)\s+(?:now|immediately|right away|from\s+[^,.;]+)|ready\s+(?:now|to move in|for (?:immediate )?occupancy)'
                      r'|immediate(?:ly)?\s+available|available\s+for\s+immediate\s+[a-z ]+|(?:for\s+)?immediate\s+(?:occupancy|move[- ]in|possession)|vacant)\b', re.I)
def _neutral(t):
    if not isinstance(t, str): return t
    cap = t[:1].isupper(); t = AVAIL_RX.sub('', t)
    t = re.sub(r'\s+([,.;])', r'\1', re.sub(r'\s{2,}', ' ', t)).strip(' ,;')
    return t[:1].upper() + t[1:] if cap and t else t
def neutral_row(r):
    r = dict(r)
    for f in ('summary', 'quote', 'mabout'): r[f] = _neutral(r.get(f))
    for f in ('highlights', 'extras'):
        if isinstance(r.get(f), list): r[f] = [x for x in (_neutral(x) for x in r[f]) if x]
    return r
PAGE_CACHE = f'{HERE}/server/page_cache'
CODE_VER = hashlib.sha1(b''.join(open(f, 'rb').read() for f in sorted(glob.glob(f'{HERE}/*.py')) + sorted(f for f in glob.glob(f'{HERE}/content/faqs/*') if os.path.isfile(f))) + VER.encode()).hexdigest()[:16]
PAGE_HITS = [0, 0]
# ---------- SEO plan step 1 (30 Nov 2026): facts only HiFlatmate can show on a place page, from live data ----------
# Rent and deposit against live places of the same kind (and BHK for whole flats) in the same area (5+ others), and the
# nearest office and tech-park pages (straight-line distance, rounded). No generated text: numbers from our own posts.
def _cmp_key(x): return (x.get('loc'), x['kind'], (x.get('bhk') or '') if x['kind'] == 'Whole flat for rent' else '')
CMP_RENT, CMP_DEP = defaultdict(list), defaultdict(list)
for _x in LIVE:
    if _x.get('loc') and _x.get('rent'):
        CMP_RENT[_cmp_key(_x)].append((_x['id'], _x['rent']))
        if _x.get('depositAmt') and _x['rent'] > 0 and 0 < _x['depositAmt'] / _x['rent'] <= 12:
            CMP_DEP[_cmp_key(_x)].append((_x['id'], _x['depositAmt'] / _x['rent']))
def _median(v):
    v = sorted(v); n = len(v)
    return (v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2) if n else None
def _months(m):
    m = round(m * 2) / 2
    return f'{int(m)} month' + ('' if m == 1 else 's') if m == int(m) else f'{m:g} months'
_WHAT = {'Room in shared flat': 'a room in a shared flat', 'PG / co-living': 'a PG room'}
def rent_compare(r):
    if not (r.get('loc') and r.get('rent')): return ''
    k = _cmp_key(r); out = ''
    rents = [v for i, v in CMP_RENT.get(k, []) if i != r['id']]
    what = _WHAT.get(r['kind']) or (f"a {r['bhk']} flat" if r.get('bhk') else 'a whole flat')
    if len(rents) >= 5:
        m = _median(rents); d = (r['rent'] - m) / m
        rel = 'about the same as' if abs(d) < 0.05 else f"{round(abs(d) * 100)}% {'above' if d > 0 else 'below'}"
        out = f"The rent of {money(r['rent'])} a month is {rel} the typical rent for {what} in {r['loc']}: {money(round(m / 100) * 100)}, from {len(rents)} live posts."
        if r['kind'] == 'Room in shared flat': out += ' Rooms with an attached bathroom, a balcony or full furniture often cost more, so compare like with like.'
    deps = [v for i, v in CMP_DEP.get(k, []) if i != r['id']]
    if r.get('depositAmt') and r['rent'] and len(deps) >= 5 and 0 < r['depositAmt'] / r['rent'] <= 12:
        out += f" The deposit is {_months(r['depositAmt'] / r['rent'])} of rent; the typical deposit here is {_months(_median(deps))}."
    return out.strip()
OFFICE_PTS = [(h[0], NEAR[sl][1], f'/bangalore/near/{sl}/') for sl, h in ((s_, NEAR[s_][0]) for s_ in sorted(NEAR_PAGES))]
OFFICE_PTS += [(x.get('where') or x['name'], x['pt'], f'/bangalore/near/{sl}/') for sl, x in sorted(NP.items())
               if x['type'] in ('office', 'college') and x.get('state') == 'index']
def near_offices(r, n=3, max_km=6.0):
    if r.get('lat') is None or r.get('lng') is None: return []
    pt = (r['lat'], r['lng']); seen, out = set(), []
    for d, name, path in sorted((km(pt, p_), nm, pa) for nm, p_, pa in OFFICE_PTS):
        if d > max_km or len(out) >= n: break
        key = name.split(',')[0].strip().lower()
        if key in seen: continue
        seen.add(key); out.append((d, name, path))
    return out
def place_compare(r):
    rc = rent_compare(r); offs = near_offices(r)
    if not rc and not offs and not r.get('metro'): return ''
    li = ''.join(f'<li><a href="{esc(pa)}">{esc(nm)}</a>: about {max(0.5, round(d * 2) / 2):g} km</li>' for d, nm, pa in offs)
    if r.get('metro'): li += f'<li>🚇 {esc(metro_txt(r)[0].upper() + metro_txt(r)[1:])}</li>'
    return ('<section class="sec"><h2>Rent and commute</h2>' + (f'<p class="prose">{esc(rc)}</p>' if rc else '')
            + (f'<p class="note">Distances are straight-line and rounded.</p><ul class="qlinks">{li}</ul>' if li else '') + '</section>')

def place_page(r, closed=False):
    """closed pages (30 Nov 2026): most pages over time; their HTML is reused for up to a week while the place itself,
    its title and the code are unchanged (similar places and the footer refresh weekly), so the build time stays flat."""
    if closed:
        key = hashlib.sha1(json.dumps([r, TITLE_TAIL.get(r['id']), r['id'] in TAKEN, SOC_PAGE.get(soc_key(r.get('soc'))), list(TODAY.isocalendar()[:2]), CODE_VER, no_poster(r)],
                                      sort_keys=True, default=str).encode()).hexdigest()
        cf = f"{PAGE_CACHE}/{r['id']}.json"
        try:
            c = json.load(open(cf))
            if c.get('key') == key:
                PAGE_HITS[0] += 1; write(r['_url'], c['html'])
                if r.get('loc'): SITEMAP_PLACES.append((r['_url'], posted(r).strftime('%Y-%m-%d')))
                return
        except (FileNotFoundError, ValueError): pass
        PAGE_HITS[1] += 1
        r = neutral_row(r)
    t = title_of(r); loc = r.get('loc')
    h1 = _base_h1(r, closed) + TITLE_TAIL.get(r['id'], '')
    title = f'{h1} | HiFlatmate'
    desc = (r.get('summary') or h1)[:150] + (f' Move in: {r["availText"]}.' if r.get('availText') and not closed else '')
    if len(desc) < 70: desc = (desc.rstrip('. ') + '. ').lstrip('. ') + 'See the rent, deposit and photos, then check availability.'   # short summaries
    items = [('Home', '/'), ('Bangalore', '/bangalore/')] + ([(loc, f'/bangalore/{AREA[loc]}/')] if loc in AREA_PAGES else []) + [(t, r['_url'])]
    cr, ld = crumbs(items)
    photos = r.get('photos') or []
    gal = ('<div class="galw"><div class="gal">' + ''.join(pic(p, photo_alt(r, i + 1, len(photos)), i == 0, '(max-width:600px) 86vw, 520px') for i, p in enumerate(photos)) + '</div>'
           + (f'<button class="garrow l" type="button" aria-label="Previous photo">‹</button><button class="garrow r" type="button" aria-label="Next photo">›</button><div class="pcount"><span class="pc-i">1</span> / {len(photos)}</div>' if len(photos) > 1 else '') + '</div>') if photos else ''
    facts = '<dl class="facts">' + ''.join(f'<div><dt>{k}</dt><dd>{esc(f(r))}</dd></div>' for k, f in FACT_ROWS if k in ('Rent','Deposit','Area','Furnishing','Home','For') and f(r)) + '</dl>'
    tags = '<div class="tags">' + ''.join(f'<span class="tag">{esc(x)}</span>' for x in (r.get('tags') or [])) + '</div>' if r.get('tags') else ''
    quote = f'<p class="prose">“{esc(r["quote"])}”</p>' if r.get('quote') else ''
    about_mates = f'<p class="prose">{esc(r["mabout"])}</p>' if r.get('mabout') else ''
    by = r.get('by') or 'Anonymous'
    np_ = r.get('byPosts') or 1
    heat = (r.get('cc') or 0) + (r.get('rc') or 0)
    sim = similar(r)
    # 30 Nov 2026: what the place is (no offer and no availability: the page never says whether it is still free)
    pld = {'@context': 'https://schema.org', '@type': {'Whole flat for rent': 'Apartment', 'Room in shared flat': 'Room'}.get(r['kind'], 'Accommodation'),
           'name': h1, 'url': SITE + r['_url'], 'description': (r.get('summary') or h1)[:300],
           'address': {'@type': 'PostalAddress', **({'addressLocality': loc} if loc else {}), 'addressRegion': 'Karnataka', 'addressCountry': 'IN'}}
    if photos: pld['image'] = [SITE + '/p/' + p_ for p_ in photos[:6]]
    m_ = re.match(r'(\d)', r.get('bhk') or '')
    if m_ and r['kind'] == 'Whole flat for rent': pld['numberOfRooms'] = int(m_.group(1))
    if r.get('sqft'):
        try: pld['floorSize'] = {'@type': 'QuantitativeValue', 'value': int(r['sqft']), 'unitCode': 'FTK'}
        except (TypeError, ValueError): pass
    if r.get('amen'): pld['amenityFeature'] = [{'@type': 'LocationFeatureSpecification', 'name': str(x_), 'value': True} for x_ in r['amen'][:12]]
    if r.get('lat') is not None and r.get('geo') == 'area': pld['geo'] = {'@type': 'GeoCoordinates', 'latitude': round(r['lat'], 2), 'longitude': round(r['lng'], 2)}
    body = f'''{head(title, desc, r['_url'], 'index,follow' if loc else 'noindex,follow', og_img=('/p/' + photos[0]) if photos else '/assets/og/bangalore.png', ld=[ld, pld])}
{header()}
<div class="gut">{cr}</div>
<main class="page gut" data-place="{r['id']}" data-contact="{contact_label(r)}" data-area="{esc(loc or '')}" data-kind="{esc(r.get('kind') or '')}" data-rent="{r.get('rent') or ''}"><div class="wrap">
<h1>{esc(h1)}</h1>
<p class="updated">Posted on {posted(r).strftime('%-d %b %Y')}{'' if closed else ' · ' + ('🔥 In demand · ' if heat >= HOT else '') + ((str(heat) + (' person' if heat == 1 else ' people') + ' interested · ') if heat else '') + '<span id="saves"></span>'}</p>
{gal}
<div class="two" style="margin-top:16px">
<div>
<p class="answer">{esc(r.get('summary') or '')}</p>
{('<p class="note alsoas">The same person also offers this flat as ' + ' or '.join(esc(x) for x in r['alsoAs']) + '.</p>') if r.get('alsoAs') else ''}
{facts}
{place_compare(r)}
<p class="morelike"><a class="btn pri" data-app-link="more_like_this" href="{esc(app_like(r, 'seo-listing'))}">See more places like this</a>{(' <a class="more" href="' + SOC_PAGE[soc_key(r.get('soc'))]['path'] + '">More places in ' + esc(SOC_PAGE[soc_key(r.get('soc'))]['name']) + ' →</a>') if r.get('soc') and soc_key(r.get('soc')) in SOC_PAGE else ''}</p>
{more_blocks(r)}
{('<div class="sec" style="padding-top:18px"><h2>Who you will live with</h2>' + about_mates + quote + tags + '</div>') if r['kind'] != 'Whole flat for rent' and (about_mates or quote) else (('<div class="sec" style="padding-top:18px"><h2>Good to know</h2>' + tags + '</div>') if tags else '')}
{'' if no_poster(r) else f'<div class="who"><span class="ini"{av_attr(r)}>{esc(by[0])}</span><div><b>Posted by {esc(by)}</b><div class="note">Last name hidden for privacy</div></div></div>'}
<div class="share"><label for="shl">Link to this place</label><div class="shrow"><input id="shl" readonly value="{SITE}/r/{r['id']}"><button class="btn" type="button" data-copy="{SITE}/r/{r['id']}">🔗 Copy</button><button class="btn" type="button" data-share="{SITE}/r/{r['id']}" hidden>Share</button></div></div>
</div>
{lock_box(r, h1, closed)}
</div>
<a class="stickycta" href="{'#lock' if not closed else esc(lock_href(r))}">{'Check availability' if not (closed and r['id'] in TAKEN) else 'See similar places'}</a>
{(lambda fq: f'<section class="sec"><h2>Questions about this place</h2>{faq_block(fq)}</section>' if fq else '')(page_faqs('listing', BY_AREA.get(loc) or [], loc or 'Bangalore', [], 'listing', None, {'area': loc or 'Bangalore'}, this=r))}
<section class="sec"><h2>Similar places nearby</h2><div class="grid">{''.join(card(x) for x in sim)}</div>
<p>{f'<a class="more" href="/bangalore/{AREA[loc]}/">All places in {esc(loc)} →</a>' if loc in AREA_PAGES else '<a class="more" href="/bangalore/">All places in Bangalore →</a>'}</p></section>
</div></main>
{footer()}'''
    write(r['_url'], body)
    if loc: SITEMAP_PLACES.append((r['_url'], posted(r).strftime('%Y-%m-%d')))
    if closed:
        os.makedirs(PAGE_CACHE, exist_ok=True)
        tmp = f"{PAGE_CACHE}/{r['id']}.json.tmp"; json.dump({'key': key, 'html': body}, open(tmp, 'w')); os.replace(tmp, f"{PAGE_CACHE}/{r['id']}.json")

def lock_href(r):
    return app_like(r, 'seo-listing-taken') if r['id'] in TAKEN else f"/app/?open={r['id']}&check=1&src=seo-listing"

def lock_box(r, h1, closed):
    """The contact box. A live place keeps the contact flow (journey.js); a closed place only offers "Check availability"
    (the status shows after login, in the app) or, when it is known to be taken, says so and leads to similar places."""
    foot = (f'<p class="note" style="margin-top:12px">' + ('' if closed else f'<button class="linkbtn" data-save="{r["id"]}" type="button">Shortlist this place</button> · ')
            + f'<button class="linkbtn" data-report="{r["id"]}" type="button">Report</button> · <button class="linkbtn" data-claim="{r["id"]}" type="button">I posted this: remove it</button></p>')
    if closed and r['id'] in TAKEN:
        return (f'<aside class="lock" id="lock"><h2>This place is no longer available</h2><p>See similar places that you can contact now.</p>'
                f'<a class="btn pri" data-app-link="taken_similar" href="{esc(lock_href(r))}">See similar places</a>{foot}</aside>')
    if closed:
        return (f'<aside class="lock" id="lock"><h2>Interested in this place?</h2><p>Check the latest status of this place, then contact the poster.</p>'
                f'<a class="btn pri" data-app-link="check_availability" href="{esc(lock_href(r))}">Check availability</a>'
                f'<p class="note">Never pay a deposit or token money before you see the place.</p>{foot}</aside>')
    # owner, 8 Dec 2026: say before the unlock if the post has a phone number or can only be messaged
    tag = ('' if r.get('ph') is None else '<p class="phtag y">📞 Phone number</p>' if r.get('ph') else
           '<p class="phtag n">💬 Message only: this post has no phone number</p>')
    return (f'<aside class="lock" id="lock" data-n="{len(LIVE)}"><h2>Interested in this place?</h2>{tag}<p>Check the latest status of this place, then contact the poster.</p>'
            f'<div data-journey-id="{r["id"]}" data-journey-area="{esc(r.get("loc") or "")}" data-journey-kind="{ {"Room in shared flat": "room", "Whole flat for rent": "flat", "PG / co-living": "pg"}.get(r.get("kind"), "") }" data-journey-rent="{r.get("rent") or 0}" data-journey-title="{esc(h1)}" data-journey-photos="{esc(json.dumps(["/p/"+p for p in (r.get("photos") or [])[:3]]))}" data-journey-label="{esc(contact_label(r))}">'
            f'<a class="btn pri" href="/app/?open={r["id"]}&amp;src=seo-listing">Check availability</a></div>'
            f'<p class="note">Never pay a deposit or token money before you see the place.</p>{foot}</aside>')

# whole flats: add the move-in month to the title; any title still shared gets the furnishing, then the floor, the society,
# the post date, and only then the short id.
# SEO plan step 1 (30 Nov 2026): a live place's title uses the words people search ("Room for rent in HSR Layout",
# "2BHK flat for rent in Cox Town"); a closed place keeps a neutral title with no "for rent" (owner: no availability words).
def _base_h1(r, closed=False):
    t = title_of(r); loc = r.get('loc'); who = FOR.get(r.get('for')); b = r.get('bhk') or ''
    rent = ', ' + money(r['rent']) + '/month' if r.get('rent') else ''
    if closed or r['kind'] not in ('Room in shared flat', 'Whole flat for rent'):
        head_ = f"{t}{', ' + loc if loc else ''}"
    elif r['kind'] == 'Room in shared flat':
        head_ = f"Room for rent in {loc}, {b + ' shared flat' if b else 'shared flat'}" if loc else f"Room for rent in {'a ' + b if b else 'a'} shared flat, Bangalore"
    else:
        head_ = f"{b + ' flat' if b else 'Whole flat'} for rent in {loc or 'Bangalore'}"
    return f"{head_}{rent}{', for ' + who if who else ''}"
def _movein(r):
    a = r.get('avail')
    try: d = dt.date.fromisoformat(a[:10])
    except Exception: return ''
    return ', ready now' if d <= TODAY + dt.timedelta(days=3) else ', from ' + d.strftime('%B' if d.year == TODAY.year else '%B %Y')
TITLE_TAIL = {r['id']: _movein(r) for r in LIVE if r['kind'] == 'Whole flat for rent'}
PAGED = LIVE + CLOSED_REPS   # 30 Nov 2026: closed places keep their page; titles stay unique over both
_CLOSED_IDS = {r['id'] for r in CLOSED_REPS}
_soc_txt = lambda r: ', ' + r['soc'].strip() if r.get('soc') and 4 <= len(r['soc'].strip()) <= 40 and r['soc'].strip().lower() not in (r.get('loc') or '').lower() else ''
for _step in (lambda r: ', ' + r['furn'].lower() if r.get('furn') else '', lambda r: ', ' + str(r['floor']) if r.get('floor') else '',
              _soc_txt, lambda r: ', posted ' + posted(r).strftime('%-d %b'), lambda r: ' (' + r['id'] + ')'):
    _c = Counter(_base_h1(r, r['id'] in _CLOSED_IDS) + TITLE_TAIL.get(r['id'], '') for r in PAGED)
    for r in PAGED:
        if _c[_base_h1(r, r['id'] in _CLOSED_IDS) + TITLE_TAIL.get(r['id'], '')] > 1: TITLE_TAIL[r['id']] = TITLE_TAIL.get(r['id'], '') + _step(r)
for r in LIVE: place_page(r)
for r in CLOSED_REPS: place_page(r, closed=True)
print(f'closed place pages: {len(CLOSED_REPS)} (reused {PAGE_HITS[0]}, built {PAGE_HITS[1]})')

# ---------- area pages ----------
AREA_SUBS = [   # 30 Nov 2026 (owner): men and whole-flat pages per area, like the women pages (5+ live places)
    ('male', lambda r: r.get('for') == 'Male', 'Male flatmates in {a}, Bangalore', 'For men', [('for', 'Male')]),
    ('whole-flats', lambda r: r['kind'] == 'Whole flat for rent', 'Whole flats for rent in {a}, Bangalore', 'Whole flats', [('kind', 'flat')]),
]
def nearby_areas(a, n=6):
    p = area_pt(a)
    if not p: return []
    c = sorted(((km(p, area_pt(o)), o) for o in AREA_PAGES if o != a and area_pt(o)), key=lambda x: x[0])
    return c[:n]

def hub_dists(a, n=3):
    p = area_pt(a)
    if not p: return []
    return sorted(((km(p, hub_pt(h)), h[0], h[1]) for h in HUBS if hub_pt(h)), key=lambda x: x[0])[:n]

def area_source_notes(tx):
    """Keep the local guide's checked sources beside its text, separate from live listing dates."""
    try:
        reviewed = dt.date.fromisoformat(tx.get('reviewed', ''))
    except (ValueError, TypeError):
        return ''
    if reviewed > TODAY:
        return ''
    publishers = {
        'www.embassyofficeparks.com': 'Embassy REIT',
        'eopwebsvr.blob.core.windows.net': 'Embassy REIT availability brochure',
        'hal-india.co.in': 'Hindustan Aeronautics Limited',
        'site.bbmp.gov.in': 'BBMP road records',
        'www.pib.gov.in': 'Press Information Bureau',
        'kride.in': 'K-RIDE',
        'sansad.in': 'Parliament of India',
        'pms.bbmpgov.in': 'BBMP parks',
        'data.opencity.in': 'Government records hosted by OpenCity',
        'www.bagmanegroup.com': 'Bagmane Group',
        'kla.kar.nic.in': 'Karnataka Legislative Council',
    }
    links = []
    seen = set()
    for url in tx.get('sources') or []:
        if not isinstance(url, str) or url in seen:
            continue
        source = urllib.parse.urlparse(url)
        if source.scheme not in ('https', 'http') or not source.hostname or source.username or source.password:
            continue
        seen.add(url)
        host = source.hostname.lower()
        label = publishers.get(host, host.removeprefix('www.'))
        links.append(f'<li><a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)}</a></li>')
    if not links:
        return ''
    return (f'<details class="note"><summary>Guide sources · reviewed '
            f'<time datetime="{reviewed.isoformat()}">{reviewed.strftime("%d %b %Y")}</time></summary>'
            f'<ul>{"".join(links)}</ul></details>')

ALSO = {'Sarjapur Road': 'Sarjapur', 'HAL / Old Airport Road': 'Old Airport Road', 'Electronic City': 'E-City', 'CV Raman Nagar': 'C V Raman Nagar', 'BTM Layout': 'BTM', 'HSR Layout': 'HSR', 'JP Nagar': 'J P Nagar'}
def area_faqs(a, rs, s_):
    out = []
    rooms = [r['rent'] for r in rs if r['kind'] == 'Room in shared flat' and r.get('rent')]
    deps = sorted(r['depositAmt'] for r in rs if r.get('depositAmt'))
    flats = [r for r in rs if r['kind'] == 'Whole flat for rent']
    fr = sorted(r['rent'] for r in flats if r.get('rent'))
    if len(rooms) >= 2:
        out.append({'id': 'area-room-rent', 'q': f'How much is the rent for a single room in {a}?', 'a': f'Right now, single rooms in shared flats in {a} cost {money(min(rooms))} to {money(max(rooms))} a month. The typical rent is {money(s_["median"])}. This comes from {len(rooms)} live places on HiFlatmate, updated {UPDATED}.'})
    if len(deps) >= 2:
        out.append({'id': 'area-deposit', 'q': f'How much deposit do flatmates ask for in {a}?', 'a': f'Deposits in the current posts in {a} go from {money(deps[0])} to {money(deps[-1])}. The typical deposit is {money(s_["dep"])}. Ask the poster if it is refundable and what they may deduct.'})
    w = s_['women']
    out.append({'id': 'area-women', 'q': f'Are there rooms for women in {a}?', 'a': (f'Yes. There are places in {a} that ask for a woman flatmate right now.' if w else f'Right now no place in {a} asks only for women. Many places welcome anyone, and nearby areas have rooms for women.')})
    if flats:
        out.append({'id': 'area-whole-flat', 'q': f'Can I rent a whole flat in {a}?', 'a': f'Yes. Whole flats are listed in {a} right now' + (f', from {money(fr[0])} a month' if fr else '') + '. Whole flats suit friends who move in together, couples and families.'})
    m = Counter(r['metro'] for r in rs if r.get('metro')).most_common(1)
    if m:
        out.append({'id': 'area-metro', 'q': f'Which metro station is near {a}?', 'a': f'For most places in {a}, the nearest metro station is {m[0][0]}. Each place shows its own distance to the nearest station.'})
    hubs = hub_dists(a, 2)
    if hubs:
        out.append({'id': 'area-hub-distance', 'q': f'How far is {a} from {hubs[0][1]}' + (f' and {hubs[1][1]}?' if len(hubs) > 1 else '?'), 'a': ' '.join(f'{hn} is about {d:.0f} km away in a straight line.' if d >= 1 else f'{hn} is under 1 km away.' for d, hn, hs in hubs) + ' Travel time depends on traffic.'})
    near = nearby_areas(a, 4)
    if near:
        out.append({'id': 'area-nearby', 'q': f'Which areas near {a} also have flatmates?', 'a': 'Nearby areas with places right now: ' + ', '.join(f'{o}' for d, o in near) + '.'})
    out.append({'id': 'area-no-broker', 'q': f'How do I find a flatmate in {a} without a broker?', 'a': f'Browse the {len(rs)} places above for free. Shortlist the ones you like, unlock the contact and talk to the poster directly. HiFlatmate charges no brokerage and leaves out posts that look like broker posts.'})
    return out

for a in sorted(AREA_PAGES):
    rs = BY_AREA[a]; s = stats_for(rs); sl = AREA[a]; path = f'/bangalore/{sl}/'
    tx = TX['areas'].get(a, {})
    indexable = bool(tx.get('guide'))   # the page exists only while it meets its threshold (or is held 7 days)
    fem_ok = PS.hold(f'{path}female/', sum(r.get('for') == 'Female' for r in rs) >= 5)
    rng = f' Single rooms in shared flats cost {money(s["min"])} to {money(s["max"])} a month (typical {money(s["median"])}).' if s['median'] and s['rooms'] >= 2 else ''
    answer = f'HiFlatmate has {s["n"]} rooms, flats and PGs in {a}{" (" + ALSO[a] + ")" if a in ALSO else ""}, posted in the last few weeks.{rng}'
    title = f'Flatmates in {a}, Bangalore: Rooms for Rent{" from " + money(s["min"]) if s["min"] else ""} | HiFlatmate'   # SEO plan step 1: search words
    desc = f'{s["n"]} rooms, flats and PGs in {a}, Bangalore. Rent, deposit, move-in date and nearest metro for each. Updated {UPDATED}.'
    cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), (a, path)])
    near = nearby_areas(a)
    hubs = hub_dists(a)
    commute = tx.get('commute') or ''
    hub_line = ''.join(f'<a class="tile" href="/bangalore/near/{hs}/">{esc(hn)}<span>{d:.1f} km</span></a>' if hs in NEAR_PAGES else f'<div class="tile">{esc(hn)}<span>{d:.1f} km</span></div>' for d, hn, hs in hubs)
    guide = ''.join(f'<p>{esc(p)}</p>' for p in (tx.get('guide') or '').split('\n\n') if p.strip())
    fem = [r for r in rs if r.get('for') == 'Female']
    sub = f'<a class="chip" href="{path}female/">For women <span aria-hidden="true">↗</span></a>' if fem_ok else ''
    # 30 Nov 2026 (owner): more landing pages per area, each with an app button; no counts in their copy
    SUBS = [(key, fn, h1t, chip, q) for key, fn, h1t, chip, q in AREA_SUBS if PS.hold(f'{path}{key}/', sum(1 for r in rs if fn(r)) >= 5)]
    sub += ''.join(f'<a class="chip" href="{path}{key}/">{chip} <span aria-hidden="true">↗</span></a>' for key, fn, h1t, chip, q in SUBS)
    body = f'''{head(title, desc, path, 'index,follow' if indexable else 'noindex,follow', f'/assets/og/{sl}.png', [ld])}
{header()}
<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap">
<h1>Flatmates and rooms for rent in {esc(a)}, Bangalore</h1>
<p class="answer">{esc(answer)}</p>
{(lambda t: f'<p class="prose asof">{esc(t)} <a href="/bangalore/rent-report/">Bangalore rent report</a></p>' if t else '')(as_of_area(a, rs))}
<p class="updated">Updated {UPDATED}</p>
{stat_boxes(s, "area="+urllib.parse.quote(a))}
<div class="chips" style="margin-top:10px">{sub}<a class="chip" href="/app/?area={qs(a)}">Filter these places</a></div>
{area_listings(a, rs) or f'<section class="sec"><h2>Places in {esc(a)}, newest first</h2><div class="grid">' + ''.join(card(r, eager=i < 2) for i, r in enumerate(rs)) + '</div></section>'}
{alert_box('area=' + qs(a), 'in ' + a)}
{area_map(a)}
{f'<section class="sec"><h2>Living in {esc(a)}</h2><div class="prose">{guide}</div>{area_source_notes(tx)}</section>' if guide else ''}
{f'<section class="sec"><h2>Getting to work from {esc(a)}</h2>{"<p class=prose>" + esc(commute) + "</p>" if commute else ""}<div class="tiles">{hub_line}</div><p class="note">Straight-line distances. Travel time depends on traffic.</p></section>' if hubs else ''}
<section class="sec"><h2>Questions about {esc(a)}</h2>{faq_block(page_faqs('area', rs, a, area_faqs(a, rs, s), 'areas', a, {'area': a}, tail=tx.get('faqs') or []))}</section>
{f'<section class="sec"><h2>Areas near {esc(a)}</h2><div class="tiles">' + ''.join(f'<a class="tile" href="/bangalore/{AREA[o]}/">{esc(o)}<span>{d:.1f} km</span></a>' for d, o in near) + '</div></section>' if near else ''}
{area_links(a)}
{rentfair_box(a)}
</div></main>
{footer()}'''
    write(path, body, ('/app/?' + urllib.parse.urlencode([('area', a), ('src', 'seo-area')]), f'See all places in {a}'))
    if indexable: SITEMAP_PAGES.append((path, lastmod(rs)))
    if fem_ok:
        fp = f'{path}female/'
        crf, ldf = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), (a, path), ('For women', fp)])
        sf = stats_for(fem)
        bodyf = f'''{head(f'Female Flatmates in {a}, Bangalore: {len(fem)} rooms for women | HiFlatmate', f'{len(fem)} rooms and flats for women in {a}, Bangalore. Rent, deposit, move-in date and metro for each.', fp, 'index,follow' if indexable else 'noindex,follow', f'/assets/og/{sl}.png', [ldf])}
{header()}<div class="gut">{crf}</div>
<main class="page gut"><div class="wrap"><h1>Female flatmates in {esc(a)}, Bangalore</h1>
<p class="answer">{len(fem)} places in {esc(a)} are for women, posted in the last few weeks.{" Single rooms typically cost " + money(sf["median"]) + " a month." if sf["median"] else ""}</p><p class="updated">Updated {UPDATED}</p>
<section class="sec"><div class="grid">{''.join(card(r) for r in fem)}</div><p><a class="more" href="{path}">All places in {esc(a)} →</a></p></section>
{(lambda fq: f'<section class="sec"><h2>Questions about rooms for women in {esc(a)}</h2>{faq_block(fq)}</section>' if fq else '')(page_faqs('area-female', fem, a, [], 'areas', None, {'area': a}))}</div></main>{footer()}'''
        write(fp, bodyf, ('/app/?' + urllib.parse.urlencode([('area', a), ('for', 'Female'), ('src', 'seo-area-women')]), f'See all places in {a} for women'))
        if indexable: SITEMAP_PAGES.append((fp, lastmod(fem)))
    for key, fn, h1t, chip, q in SUBS:
        sp = f'{path}{key}/'; srs = [r for r in rs if fn(r)]; ss = stats_for(srs)
        h1s = h1t.format(a=a)
        crs, lds = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), (a, path), (chip, sp)])
        typical = (' Single rooms typically cost ' + money(ss['median']) + ' a month.') if ss['median'] and key != 'whole-flats' else ''
        bodys = f'''{head(f'{h1s} | HiFlatmate', f'{h1s}: rent, deposit, move-in date and nearest metro for each place. Browse free, then contact the poster.', sp, 'index,follow' if indexable else 'noindex,follow', f'/assets/og/{sl}.png', [lds])}
{header()}<div class="gut">{crs}</div>
<main class="page gut"><div class="wrap"><h1>{esc(h1s)}</h1>
<p class="answer">Places in {esc(a)} posted on HiFlatmate, newest first.{typical}</p><p class="updated">Updated {UPDATED}</p>
<section class="sec"><div class="grid">{''.join(card(r) for r in srs)}</div><p><a class="more" href="{path}">All places in {esc(a)} →</a></p></section></div></main>{footer()}'''
        write(sp, bodys, ('/app/?' + urllib.parse.urlencode([('area', a)] + q + [('src', 'seo-area-' + key)]), {'male': f'See all places in {a} for men', 'whole-flats': f'See all whole flats in {a}'}[key]))
        if indexable: SITEMAP_PAGES.append((sp, lastmod(srs)))

# ---------- need pages (city filters) ----------
NEEDS = [
    ('female', 'Female flatmates in Bangalore', 'rooms for women', lambda r: r.get('for') == 'Female', 'for=Female'),
    ('male', 'Male flatmates in Bangalore', 'rooms for men', lambda r: r.get('for') == 'Male', 'for=Male'),
    ('rooms', 'Flatmates and rooms for rent in Bangalore', 'rooms in shared flats', lambda r: r['kind'] == 'Room in shared flat', 'kind=room'),
    ('whole-flats', 'Whole flats for rent in Bangalore', 'whole flats', lambda r: r['kind'] == 'Whole flat for rent', 'kind=flat'),
    ('pg', 'PG and co-living in Bangalore', 'PG and co-living places', lambda r: r['kind'] == 'PG / co-living', 'kind=pg'),
    ('under-15000', 'Rooms under ₹15,000 in Bangalore', 'places under ₹15,000 a month', lambda r: r.get('rent') and r['rent'] <= 15000, 'max=15000'),
]
NEED_PAGES = {}
# SEO plan step 1 (30 Nov 2026): titles in the words people search, with no place count (owner: no counts in copy)
NEED_TITLE = {'female': 'Female Flatmates in Bangalore: Rooms for Women', 'male': 'Male Flatmates in Bangalore: Rooms for Men',
              'rooms': 'Flatmates in Bangalore: Rooms for Rent in Shared Flats', 'whole-flats': 'Whole Flats for Rent in Bangalore, No Brokerage',
              'pg': 'PG and Co-living in Bangalore', 'under-15000': 'Rooms for Rent under ₹15,000 in Bangalore'}
for sl, h1, noun, f, q in NEEDS:
    rs = [r for r in LIVE if f(r)]
    if not PS.hold(f'/bangalore/{sl}/', len(rs) >= 10): continue
    path = f'/bangalore/{sl}/'; NEED_PAGES[sl] = (h1, len(rs))
    s = stats_for(rs)
    cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), (h1.replace(' in Bangalore', ''), path)])
    by_a = Counter(r.get('loc') for r in rs if r.get('loc') in AREA_PAGES)
    npg = extra_pages(path, h1, f'{len(rs)} {noun} in Bangalore, posted in the last few weeks.', h1, rs, PER_PAGE, lambda r, e: card(r, eager=e), [('Home', '/'), ('Bangalore', '/bangalore/'), (h1.replace(' in Bangalore', ''), path)])
    body = f'''{head(f'{NEED_TITLE.get(sl, h1)} | HiFlatmate', f'{len(rs)} {noun} in Bangalore, posted in the last few weeks. Rent, deposit, move-in date and nearest metro for each.', path, 'index,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>{esc(h1)}</h1>
<p class="answer">Explore {esc(noun)} in Bangalore. New listings added every day.{" Single rooms typically cost " + money(s["median"]) + " a month." if s["median"] else ""}</p><p class="updated">Updated {UPDATED}</p>
<div class="chips">{''.join(f'<a class="chip" href="/app/?{q}&amp;area={urllib.parse.quote(a)}" data-app-link="area">{esc(a)} <span aria-hidden="true">↗</span></a>' for a, n in by_a.most_common(10))}</div>
<p class="prose" style="margin-top:14px">{esc(NEED_TEXT.get(sl, ('', []))[0])}</p>
<section class="sec"><h2>Newest places</h2><div class="grid">{''.join(card(r, eager=i < 2, browse=True) for i, r in enumerate(rs[:PER_PAGE]))}</div>
{pager(path, npg, 1)}<p><a class="more" href="/app/?{q}">Explore matching places →</a></p></section>
{(lambda fq: '<section class="sec"><h2>Questions</h2>' + faq_block(fq) + '</section>' if fq else '')(page_faqs('filter', rs, 'Bangalore', [{'q': a, 'a': b} for a, b in (NEED_TEXT.get(sl) or ('', []))[1]], 'filters', sl, {}))}
</div></main>{footer()}'''
    write(path, body, (f'/app/?{q}&src=seo-need', 'See all ' + noun)); SITEMAP_PAGES.append((path, lastmod(rs)))

# ---------- near pages (offices) ----------
for sl, (h, pt, near) in NEAR.items():
    if sl not in NEAR_PAGES: continue
    name = h[0]; path = f'/bangalore/near/{sl}/'
    rs = [r for d, r in near]; s = stats_for(rs)
    areas = Counter(r.get('loc') for r in rs if r.get('loc'))
    best = sorted(((km(pt, area_pt(a)) if area_pt(a) else 9, a, n) for a, n in areas.items()), key=lambda x: (x[0] > 3.5, -x[2], x[0]))[:5]
    tx = TX['hubs'].get(name, {})
    cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), (f'Near {name}', path)])
    best_html = ''.join((f'<a class="tile col" href="/bangalore/{AREA[a]}/">' if a in AREA_PAGES else '<div class="tile col">') + f'<b>{esc(a)}</b><small>{d:.1f} km away</small>' + ('</a>' if a in AREA_PAGES else '</div>') for d, a, n in best)
    body = f'''{head(f'Flatmates near {name}: {len(rs)} rooms within 5 km | HiFlatmate', f'{len(rs)} rooms, flats and PGs within 5 km of {name}, Bangalore, nearest first. Best areas to live for this office.', path, 'index,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Flatmates near {esc(name)}</h1>
<p class="answer">{len(rs)} rooms, flats and PGs are within 5 km of {esc(name)}, posted in the last few weeks.{" Single rooms typically cost " + money(s["median"]) + " a month." if s["median"] else ""}</p><p class="updated">Updated {UPDATED}</p>
{near_sub_chips(path, near, pt, 5)}
<section class="sec"><h2>Best areas for {esc(name)}</h2><div class="tiles">{best_html}</div>{f'<p class="prose" style="margin-top:12px">{esc(tx["about"])}</p>' if tx.get('about') else ''}{hub_offices_here(sl)}</section>
<section class="sec"><h2>Places nearest first</h2><div class="grid">{''.join(card(r, (name, d), eager=i < 2) for i, (d, r) in enumerate(near[:PER_PAGE]))}</div>{pager(path, extra_pages(path, f'Flatmates near {name}', f'Rooms, flats and PGs within 5 km of {name}, nearest first.', f'Flatmates near {name}', near, PER_PAGE, lambda x, e: card(x[1], (name, x[0]), eager=e), [('Home', '/'), ('Bangalore', '/bangalore/'), (f'Near {name}', path)]), 1)}
<p><a class="more" href="/app/?near={qs(name)}">Change distance or filters →</a></p></section>{alert_box('near=' + qs(name), 'near ' + name)}</div></main>{footer()}'''
    write(path, body, ('/app/?' + urllib.parse.urlencode([('near', name), ('lat', pt[0]), ('lng', pt[1]), ('src', 'seo-near')]), f'See all places near {name}')); SITEMAP_PAGES.append((path, lastmod(rs)))
    near_subs(path, name, pt, near, 5, [('Home', '/'), ('Bangalore', '/bangalore/'), (f'Near {name}', path)], True, 'near')

seo_write()   # SEO layer 2 pages (metro, offices, colleges, near index, rent report, guides)

# ---------- city hub ----------
s = stats_for(LIVE)
city_tx = TX.get('city', {})
cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/')])
area_tiles = ''.join(f'<a class="tile" href="/bangalore/{AREA[a]}/">{esc(a)}<span aria-hidden="true">↗</span></a>' for a in sorted(AREA_PAGES, key=lambda a: (-len(BY_AREA[a]), a)))
need_tiles = ''.join(f'<a class="tile" href="/app/?{dict((x[0],x[4]) for x in NEEDS)[sl]}" data-app-link="need">{esc(h1.replace(" in Bangalore", ""))}<span aria-hidden="true">↗</span></a>' for sl, (h1, n) in NEED_PAGES.items())
hub_tiles = ''.join(f'<a class="tile" href="/app/?near={urllib.parse.quote(NEAR[sl][0][0])}&amp;lat={NEAR[sl][1][0]}&amp;lng={NEAR[sl][1][1]}" data-app-link="near">{esc(NEAR[sl][0][0])}<span aria-hidden="true">↗</span></a>' for sl in sorted(NEAR_PAGES))
city_archive_pages=extra_pages('/bangalore/', 'Flats and flatmates in Bangalore', 'Fresh rooms, flats and flatmates in Bangalore, newest first.', 'All places in Bangalore', LIVE, 20, lambda r,e:card(r,eager=e), [('Home','/'),('Bangalore','/bangalore/')])
area_options=''.join(f'<option value="{esc(a)}">{esc(a)}</option>' for a in sorted(BY_AREA))
area_app_tiles=''.join(f'<a class="chip" href="/app/?area={urllib.parse.quote(a)}" data-app-link="area">{esc(a)} ↗</a>' for a in sorted(BY_AREA,key=lambda a:-len(BY_AREA[a]))[:8])
city_quick=[('👩 For women','for=Female'),('👨 For men','for=Male'),('🏠 Shared flats','kind=room'),('🔑 Whole flats','kind=flat'),('💸 Under ₹15,000','max=15000')]
body = f'''{head('Flats and Flatmates in Bangalore | HiFlatmate', 'Find a flat or flatmate in Bangalore. Browse photos, rent and move-in dates. New listings added every day. No brokerage.', '/bangalore/', 'index,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut city-entry"><div class="wrap">
<section class="city-intro"><span class="browse-kicker">YOUR NEXT MOVE</span><h1>Find your place in Bangalore.</h1><p class="answer">No brokerage. New listings added every day.</p>
<form action="/app/" method="get" class="city-search" data-browse-form>
<label>Area<select name="area"><option value="">Anywhere in Bangalore</option>{area_options}</select></label>
<label>Budget<select name="max"><option value="">Any budget</option><option value="10000">Up to ₹10,000</option><option value="15000">Up to ₹15,000</option><option value="20000">Up to ₹20,000</option><option value="30000">Up to ₹30,000</option></select></label>
<label>Looking for<select name="kind"><option value="">Room or whole flat</option><option value="room">Room in a shared flat</option><option value="flat">Whole flat</option></select></label>
<label>Roommate preference<select name="for"><option value="">Show everything</option><option value="Female">For women</option><option value="Male">For men</option><option value="Any">Open to all</option></select></label>
<button class="btn pri" type="submit">View places ↗</button></form>
<div class="browse-quick">{''.join(f'<a href="/app/?{q}" data-app-link="quick_filter">{label}</a>' for label,q in city_quick)}</div>
</section>
<section class="sec city-preview"><div class="browse-section-head"><h2>Take a look around</h2><a href="/app/" data-app-link="all" class="more">See all ↗</a></div><div class="grid">{''.join(card(r,eager=i<2,browse=True) for i,r in enumerate(LIVE[:6]))}</div></section>
<section class="sec"><h2>Have an area in mind?</h2><div class="chips">{area_app_tiles}</div></section>
<details class="browse-directory"><summary>Explore areas, offices & Bangalore guides</summary>
<section class="sec"><h2>Area guides</h2><div class="tiles">{area_tiles}</div></section>
<section class="sec"><h2>Near your office</h2><div class="tiles">{hub_tiles}</div></section>{hub_links()}
<section class="sec"><h2>More listing pages</h2>{pager('/bangalore/',city_archive_pages,1)}</section>
{f'<section class="sec"><h2>Finding a room in Bangalore</h2><p class="prose">{esc(city_tx["about"])}</p></section>' if city_tx.get('about') else ''}
</details>
<details class="browse-directory"><summary>Questions about finding a place</summary>{faq_block(page_faqs('city',LIVE,'Bangalore',[],'city',None,{},tail=city_tx.get('faqs') or []))}</details>
</div></main>{footer()}'''
write('/bangalore/', body, ('/app/?src=seo-city', 'See all places in Bangalore')); SITEMAP_PAGES.append(('/bangalore/', lastmod(LIVE)))

# ---------- earlier posts (30 Nov 2026, owner: every place stays): one list per area links every closed place page ----------
EARLIER = defaultdict(list)
for r in CLOSED_REPS:
    if r.get('loc'): EARLIER[r['loc']].append(r)
EARLIER_PATH = {}
for a in sorted(EARLIER):
    rs = sorted(EARLIER[a], key=posted, reverse=True)
    base = f"/bangalore/{AREA.get(a) or slug(a)}/earlier/"; EARLIER_PATH[a] = base
    items = [('Home', '/'), ('Bangalore', '/bangalore/')] + ([(a, f'/bangalore/{AREA[a]}/')] if a in AREA_PAGES else []) + [('Earlier posts', base)]
    cr, ld = crumbs(items)
    title = f'Earlier posts: rooms and flats in {a}'
    desc = f'Rooms, whole flats and PGs posted earlier in {a}, Bangalore. Check the status of any place, or see the places in {a} that you can contact now.'
    n = max(1, math.ceil(len(rs) / PER_PAGE))
    cta = f'<p><a class="btn pri" data-app-link="earlier_area" href="{esc("/app/?" + urllib.parse.urlencode([("area", a), ("src", "seo-earlier")]))}">See places in {esc(a)} in the app</a></p>'
    write(base, f'''{head(f'{title} | HiFlatmate', desc, base, 'index,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>{esc(title)}</h1>
<p class="answer">These places were posted earlier on HiFlatmate. Open a place to check its status, or see the places that you can contact now.</p>{cta}
<section class="sec"><div class="grid">{''.join(card(x, eager=j < 2, neutral=True) for j, x in enumerate(rs[:PER_PAGE]))}</div>{pager(base, n, 1)}</section></div></main>
{footer()}''')
    extra_pages(base, title, desc, title, rs, PER_PAGE, lambda x, e: card(x, eager=e, neutral=True), items)
    SITEMAP_PAGES.append((base, lastmod(rs)))
cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), ('Earlier posts', '/bangalore/earlier/')])
write('/bangalore/earlier/', f'''{head('Earlier posts by area in Bangalore | HiFlatmate', 'Rooms, flats and PGs posted earlier on HiFlatmate, by area of Bangalore.', '/bangalore/earlier/', 'index,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Earlier posts by area</h1>
<p class="answer">Places posted earlier on HiFlatmate, by area. For places that you can contact now, open the app.</p>
<p><a class="btn pri" data-app-link="earlier_index" href="/app/?src=seo-earlier">See places in the app</a></p>
<div class="tiles">{''.join(f'<a class="tile" href="{p_}">{esc(a)}<span aria-hidden="true">↗</span></a>' for a, p_ in sorted(EARLIER_PATH.items()))}</div></div></main>
{footer()}''')
SITEMAP_PAGES.append(('/bangalore/earlier/', lastmod(CLOSED_REPS)))

# ---------- society pages ----------
for k, sp in sorted(SOC_PAGE.items(), key=lambda x: x[1]['name']):
    v = SOC[k]; name, a, path = sp['name'], sp['area'], sp['path']
    rs = sorted(v['live'], key=posted, reverse=True); old = sorted(v['old'], key=posted, reverse=True)
    ss = stats_for(rs)
    where = f'{name}, {a}' if a else name
    items = [('Home', '/'), ('Bangalore', '/bangalore/')] + ([(a, f'/bangalore/{AREA[a]}/')] if a in AREA_PAGES else []) + [(name, path)]
    cr, ld = crumbs(items)
    typical = (' Single rooms here typically cost ' + money(ss['median']) + ' a month.') if ss['median'] and ss['rooms'] >= 2 else ''
    body = f'''{head(f'Rooms and flats in {where}, Bangalore | HiFlatmate', f'Rooms in shared flats and whole flats in {where}, Bangalore: rent, deposit, move-in date and photos for each place. Browse free, then contact the poster.', path, 'index,follow' if sp['index'] else 'noindex,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Rooms and flats in {esc(where)}</h1>
<p class="answer">Places in {esc(name)} posted on HiFlatmate, newest first.{typical} The exact address shows after you unlock a place.</p><p class="updated">Updated {UPDATED}</p>
<section class="sec"><div class="grid">{''.join(card(r, eager=i < 2) for i, r in enumerate(rs))}</div></section>
{('<section class="sec"><h2>Earlier posts in ' + esc(name) + '</h2><div class="grid">' + ''.join(card(r, neutral=True) for r in old[:12]) + '</div></section>') if old else ''}
<p>{f'<a class="more" href="/bangalore/{AREA[a]}/">All places in {esc(a)} →</a>' if a in AREA_PAGES else '<a class="more" href="/bangalore/">All places in Bangalore →</a>'} · <a class="more" href="/bangalore/society/">All societies</a></p>
</div></main>{footer()}'''
    write(path, body, ('/app/?' + urllib.parse.urlencode(([('area', a)] if a else []) + [('src', 'seo-society')]), f'See all places in {a}' if a else 'See all places in Bangalore'))
    if sp['index']: SITEMAP_PAGES.append((path, lastmod(rs)))
if SOC_PAGE:
    cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), ('Societies', '/bangalore/society/')])
    write('/bangalore/society/', f'''{head('Rooms and flats by society in Bangalore | HiFlatmate', 'Gated societies and apartment buildings in Bangalore with rooms and flats posted on HiFlatmate.', '/bangalore/society/', 'index,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Rooms and flats by society</h1>
<p class="answer">Societies and apartment buildings in Bangalore with places posted on HiFlatmate.</p>
<div class="tiles">{''.join(f'<a class="tile" href="{v["path"]}">{esc(v["name"])}<span>{esc(v["area"] or "")}</span></a>' for v in sorted(SOC_PAGE.values(), key=lambda v: v['name']))}</div></div></main>
{footer()}''', ('/app/?src=seo-society-index', 'See all places in Bangalore'))
    SITEMAP_PAGES.append(('/bangalore/society/', lastmod(LIVE)))

# ---------- landing page ----------
new_today = LIVE[:10]
top_areas = sorted(AREA_PAGES, key=lambda a: (-len(BY_AREA[a]), a))[:8]
n_new = sum(1 for r in LIVE if (NOW - posted(r)).total_seconds() < 86400)
org = {'@context': 'https://schema.org', '@type': 'Organization', 'name': 'HiFlatmate', 'legalName': 'Peereve Technologies Private Limited', 'url': SITE + '/', 'logo': SITE + '/assets/logo-512.png',
       'email': 'support@hiflatmate.com',
       'address': json.load(open(f'{HERE}/content/brand.json'))['registeredAddress'],
       'location': {'@type': 'Place', 'name': 'Corporate office', 'address': json.load(open(f'{HERE}/content/brand.json'))['corporateAddress']}}
org.update({'foundingDate': '2026-11', 'areaServed': {'@type': 'City', 'name': 'Bangalore'}})   # company facts; no personal founder details
if SAME_AS: org['sameAs'] = SAME_AS   # content/brand.json (written by the brand session)
web = {'@context': 'https://schema.org', '@type': 'WebSite', 'name': 'HiFlatmate', 'alternateName': 'hiflatmate.com', 'url': SITE + '/'}
SEARCH_SVG = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M229.66,218.34l-50.07-50.06a88.11,88.11,0,1,0-11.31,11.31l50.06,50.07a8,8,0,0,0,11.32-11.32ZM40,112a72,72,0,1,1,72,72A72.08,72.08,0,0,1,40,112Z"/></svg>'
ARROW = '<svg class="arr" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M221.66,133.66l-72,72a8,8,0,0,1-11.32-11.32L196.69,136H40a8,8,0,0,1,0-16H196.69L138.34,61.66a8,8,0,0,1,11.32-11.32l72,72A8,8,0,0,1,221.66,133.66Z"/></svg>'
# office squircles on the dark panel: one emoji and one candy colour per office
HUB_LOOK = {'rmz-ecospace': ('🌿', 'mint'), 'embassy-tech-village': ('🏘️', 'peach'), 'itpl-whitefield': ('🏢', 'lav'),
            'bagmane-tech-park': ('🌳', 'butter'), 'manyata-tech-park': ('🏙️', 'blush'), 'electronic-city': ('⚡', 'sky')}
def hub_li(sl):
    e, c = HUB_LOOK.get(sl, ('💼', 'lav')); n = len(NEAR[sl][2])
    return (f'<li><a href="/app/?near={esc(NEAR[sl][0][0])}&amp;lat={NEAR[sl][1][0]}&amp;lng={NEAR[sl][1][1]}"><span class="emo" style="--c:var(--{c})" aria-hidden="true">{e}</span>'
            f'<span><b>{esc(NEAR[sl][0][0])}</b><small>Explore nearby places</small></span></a></li>')
# three real room photos for the closing card: newest furnished places that have photos
def end_src(name):
    b = name[:-4] if name.endswith('.jpg') else name
    return f'/p/{b}.webp' if os.path.exists(f'{HERE}/pub_p/{b}.webp') else f'/p/{b}.jpg'
LIVE_PH = {p_[:-4] for r in LIVE for p_ in (r.get('photos') or [])}
LP = json.load(open(f'{HERE}/content/landing_photos.json')) if os.path.exists(f'{HERE}/content/landing_photos.json') else {}
end_ph = [x for x in LP.get('photos', []) if x in LIVE_PH][:3]
# fill the gap: most-liked furnished rooms with several photos, first photo
for r in sorted((r for r in LIVE if len(r.get('photos') or []) >= 3 and r['kind'] == 'Room in shared flat' and r.get('furn') in ('Fully furnished', 'Semi furnished')),
                key=lambda r: -((r.get('cc') or 0) + (r.get('rc') or 0))):
    if len(end_ph) >= 3: break
    if r['photos'][0][:-4] not in end_ph and not any(x.startswith(r['id'] + '_') for x in end_ph): end_ph.append(r['photos'][0][:-4])
end_art = ''.join(f'<img src="{end_src(x)}" alt="" width="200" height="250" loading="lazy" decoding="async">' for x in end_ph)
live_line = '<b>New listings added every day.</b>'
LANDING_JS = """<script>document.documentElement.classList.add('js');if('IntersectionObserver' in window)document.documentElement.classList.add('hero-on')</script>"""
LANDING_TAIL = """<script>
(function(){
  if(!('IntersectionObserver' in window)){document.querySelectorAll('[data-shelf]').forEach(function(el){el.setAttribute('data-on','')});return;}
  var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.setAttribute('data-on','');io.unobserve(e.target);}});},{rootMargin:'0px 0px -12% 0px'});
  document.querySelectorAll('[data-shelf]').forEach(function(el){io.observe(el)});
  var hero=document.querySelector('.hero');
  if(hero)new IntersectionObserver(function(es){document.documentElement.classList.toggle('hero-on',es[0].isIntersecting);},{rootMargin:'0px 0px -35% 0px'}).observe(hero);
  document.querySelectorAll('[data-focus-search]').forEach(function(a){a.addEventListener('click',function(ev){ev.preventDefault();window.scrollTo({top:0,behavior:'smooth'});setTimeout(function(){var q=document.getElementById('sq');if(q)q.focus({preventScroll:true});},450);});});
})();
</script>"""
landing = f'''{head('Flats and Flatmates in Bangalore: Rooms, PGs, No Brokerage | HiFlatmate', f'Fresh rooms, flats and flatmates in Bangalore. New listings added every day. Rent, deposit, move-in date and nearest metro. Contact the poster directly, no brokerage.', '/', 'index,follow', '/assets/og/bangalore.png', [org, web], 'home', LANDING_JS, inline_css=True)}
{header(home=True)}
<main>
<section class="hero gut"><div class="in">
<div class="cluster" aria-hidden="true"><span style="--c:var(--blush);--e:var(--blush-e)">🏠</span><span>🔑</span><span style="--c:var(--butter);--e:var(--butter-e)">🛋️</span><span style="--c:var(--lav);--e:var(--lav-e)">🚇</span><span style="--c:var(--mint);--e:var(--mint-e)">💼</span><span>🐶</span><span style="--c:var(--peach);--e:var(--peach-e)">☕</span></div>
<h1>Find your next flat and flatmate in Bangalore. <span class="nowrap">No brokerage.</span></h1>
<p class="lede">{live_line} Compare rent, photos and move-in dates. Search near your office, college or favourite area.</p>
<form class="sbox" id="sform" role="search" action="/app/" method="get" autocomplete="off">
<label class="sr" for="sq">Where do you work, study or want to live?</label>
<div class="fwrap"><div class="field">{SEARCH_SVG}<input id="sq" name="q" type="search" placeholder="Office, college or area" aria-autocomplete="list" aria-controls="sugg" enterkeyhint="search"><button class="clear" type="button" id="sclear" aria-label="Clear" hidden>×</button></div>
<div class="sugg" id="sugg" role="listbox" hidden></div></div>
<p class="hint">Try Manyata Tech Park or HSR Layout</p>
<div class="toggles" role="group" aria-label="Quick filters">
<button class="tg" type="button" data-t="for=Female" aria-pressed="false">Women only</button>
<button class="tg" type="button" data-t="max=15000" aria-pressed="false">Under ₹15k</button>
<button class="tg" type="button" data-t="kind=room" aria-pressed="false">Single room</button>
<button class="tg" type="button" data-t="now=1" aria-pressed="false">Move in now</button>
</div>
<button class="btn pri lg wide go" type="submit">Search places {ARROW}</button>
</form>
<a class="newbie" href="#offices">New to Bangalore? Start with your office</a>
</div></section>

<section class="band" aria-labelledby="h-new"><h2 id="h-new" class="gut">{'New today' if n_new >= 5 else 'Newest places'}</h2>
<div class="strip">{''.join(card(r, eager=i < 2, sizes='264px') for i, r in enumerate(new_today))}</div>
<div class="center gut"><a class="btn lg" href="/app/">Explore places {ARROW}</a></div></section>

<section class="band gut" id="offices" aria-labelledby="h-off"><h2 id="h-off">Start with your office</h2>
<div class="night"><ul>{''.join(hub_li(sl) for sl in sorted(NEAR_PAGES, key=lambda x: (-len(NEAR[x][2]), x)))}</ul>
<p>Another office or college? <a href="#top" data-focus-search>Type it in the search</a>.</p></div></section>

<section class="band gut" aria-labelledby="h-areas"><h2 id="h-areas">Popular areas</h2>
<ul class="areas">{''.join(f'<li><a class="tile" href="/app/?area={esc(a)}">{esc(a)}<span aria-hidden="true">↗</span></a></li>' for a in top_areas)}</ul></section>

<section class="band gut" aria-labelledby="h-picks"><h2 id="h-picks">Quick picks</h2>
<ul class="picks" data-shelf>{''.join(f'<li style="--i:{i}"><a class="pick" href="/app/?{dict((x[0],x[4]) for x in NEEDS)[sl]}"><b aria-hidden="true">↗</b><span>{esc(h1.replace(" in Bangalore", ""))}</span></a></li>' for i, (sl, (h1, n)) in enumerate(NEED_PAGES.items()))}</ul>
<p class="seolinks" style="margin-top:14px">{' · '.join(f'<a href="/bangalore/{sl}/">{esc(NEED_TITLE.get(sl, h1).split(":")[0].replace(", No Brokerage", ""))}</a>' for sl in NEED_PAGES)}</p></section>

<section class="band gut" aria-labelledby="h-end"><div class="endcard">
<div class="endart" aria-hidden="true">{end_art}</div>
<div class="endbody"><h2 id="h-end">Your next room is one search away.</h2>
<ol class="steps"><li><span>1</span>Search by office, college or area</li><li><span>2</span>Compare photos, rent and metro</li><li><span>3</span>Find a match and get in touch</li></ol>
<p class="free">Find a room in a shared flat, a whole flat, or your next flatmate. No brokerage.</p>
<a class="btn pri lg" href="/app/">Search places {ARROW}</a></div>
</div></section>
</main>
{footer().replace('<script src="/assets/hf.js', LANDING_TAIL + '<script src="/assets/hf.js', 1)}'''
write('/', landing); SITEMAP_PAGES.insert(0, ('/', lastmod(LIVE)))

# ---------- trust pages ----------
def simple(path, h1, title, desc, inner):
    cr, ld = crumbs([('Home', '/'), (h1, path)])
    write(path, f'''{head(title, desc, path, 'index,follow', '/assets/og/bangalore.png', [ld])}{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>{esc(h1)}</h1><div class="prose">{inner}</div>{static_faqs(path)}</div></main>{footer()}''')
    SITEMAP_PAGES.append((path, TODAY.isoformat()))
simple('/how-it-works/', 'How HiFlatmate works', 'How HiFlatmate works | HiFlatmate', 'Search rooms and flatmates in Bangalore for free. See photos, rent and move-in date. See standard plans and the first-ten-customer early-bird offer.',
       '''<p><b>1. Search for free.</b> Type your office, college or area. You see every matching place with photos, rent, deposit, move-in date, who lives there and the nearest metro. No login needed.</p>
<p><b>2. Shortlist.</b> Log in with your phone or Google to save places and get an email when a new place matches.</p>
<p><b>3. Unlock and message.</b> Standard prices are ₹499 for Single (one listing for 30 days) and ₹699 for All Access (up to 25 places of your choice in 90 days, new places included). The early-bird offer gives the first 10 new paid customers All Access for ₹399 or Concierge for ₹599, with no fixed end date or countdown. Eligibility and your exact price are shown before payment. You get the poster's contact and the full post. You talk to the person directly. We charge no brokerage and take nothing from the rent.</p>
<p><b>New places every day.</b> New listings are added every day. We show each one in the same format: rent, deposit, move-in date, area, photos and who lives there. Posts that look like broker posts are left out, and a place leaves the site 14 days after its move-in date, or 21 days after its newest post when it gives no date, and at once when the post is deleted or the place is taken.</p>
<p><b>Too busy to call?</b> With Concierge (standard ₹2,499), we check availability and your agreed requirements with the poster and send up to 5 availability-checked matches within 48 hours of your completed brief. Viewing support and All Access for 90 days are included. <a href="/pricing/#find">See how it works</a>.</p>
<p><b>Is this your post?</b> Open it and choose "I posted this: remove it". We remove it within 2 working days.</p>''')
simple('/safety/', 'Safety when you look for a room', 'Safety tips for finding flatmates in Bangalore | HiFlatmate', 'How to avoid rent and token-money scams when you look for a room or flatmates in Bangalore.',
       '''<p>Most people who post a room are real flatmates. A few are not. These rules keep you safe.</p>
<ul><li>Never pay token money or a deposit before you see the place and meet the flatmates.</li>
<li>Be careful when someone says they are abroad or out of town and asks you to pay to "hold" the room.</li>
<li>Do not pay a visit fee. Real flatmates do not charge for a visit.</li>
<li>Meet in the flat, in daylight if you can. Tell a friend where you go.</li>
<li>Ask for a written agreement that states the rent, deposit, notice period and what the deposit covers.</li>
<li>Pay the deposit to the person named on the lease or the agreement, not to a third person.</li></ul>
<p><b>What our labels mean.</b> "New today" means posted in the last 24 hours. "In demand" means many people reacted to or commented on the post. "Interested" counts those reactions, comments and saves on HiFlatmate. We do not verify identities or visit flats.</p>
<p><b>Report a post.</b> Use "Report" on any place page, or write to support@hiflatmate.com. We review reports within 2 working days.</p>''')

# ---------- 404 page ----------
open(f'{HERE}/404.html', 'w').write(f'''{head('Page not found | HiFlatmate', 'This page does not exist on HiFlatmate.', '/404.html', 'noindex,follow')}{header()}
<main class="page gut"><div class="wrap"><h1>Page not found</h1><p class="answer">We could not find this page. It may have moved.</p>
<p><a class="btn pri" href="/bangalore/">See all places in Bangalore</a> <a class="btn" href="/">Search by office or area</a></p></div></main>{footer()}''')

faq_link_sweep()   # FAQ links to pages that this run did not build go away

# ---------- robots, sitemaps, suggestions, server data ----------
open(f'{HERE}/robots.txt', 'w').write(f'''User-agent: *
Allow: /
Disallow: /api/
Disallow: /account/
Disallow: /app/
Disallow: /login/
Disallow: /*?sort=
Disallow: /*?q=

Sitemap: {SITE}/sitemap.xml
Sitemap: {SITE}/feed.xml
''')
def urlset(items):
    return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join(f'<url><loc>{SITE}{p}</loc><lastmod>{m}</lastmod></url>\n' for p, m in items) + '</urlset>\n'
for tp in ('/about/', '/contact/', '/pricing/'):
    if os.path.exists(f'{HERE}{tp}index.html'): SITEMAP_PAGES.append((tp, dt.date.fromtimestamp(os.path.getmtime(f'{HERE}{tp}index.html')).isoformat()))
# 3 Dec 2026 (SEO findings item 5): the /page/N/ lists of every sitemap page (most links to new places are on them, and
# Google knew none of them); not the lists of earlier posts, which link closed places only
_in_map = {p_ for p_, _ in SITEMAP_PAGES}
SITEMAP_PAGES += [(pp, TODAY.isoformat()) for b_, pps in PAGER_PATHS.items() if b_ in _in_map and not b_.endswith('/earlier/') for pp in pps]
open(f'{HERE}/sitemap-pages.xml', 'w').write(urlset([(p_, PS.lastmod(p_, m_)) for p_, m_ in SITEMAP_PAGES]))
PS.save()
# 30 Nov 2026 (owner: every new listing found by Google fast): new places (last 7 days) in their own small sitemap and an
# Atom feed (Google reads both); live places; earlier places in files of at most 40,000 URLs (the limit is 50,000)
LIVE_URLS = {r['_url'] for r in LIVE}
NEW_CUT = (NOW - dt.timedelta(days=7)).strftime('%Y-%m-%d')
sm_new = [x for x in SITEMAP_PLACES if x[0] in LIVE_URLS and x[1] >= NEW_CUT]
sm_live = [x for x in SITEMAP_PLACES if x[0] in LIVE_URLS and x[1] < NEW_CUT]
sm_old = sorted((x for x in SITEMAP_PLACES if x[0] not in LIVE_URLS), key=lambda x: (x[1], x[0]), reverse=True)
files = [('sitemap-listings-new.xml', sm_new), ('sitemap-listings-bangalore.xml', sm_live)]
# 3 Dec 2026 (owner: "make all these changes", SEO findings item 3): closed places keep their page and their links from
# /bangalore/<area>/earlier/, but leave the sitemaps. Google crawls about 15 place pages a day; the sitemap now asks it
# only for places that people can still contact. sm_old stays computed for the count in the build log.
for f in glob.glob(f'{HERE}/sitemap-listings-earlier-*.xml'): os.remove(f)
print(f'sitemaps: {len(sm_new)} new, {len(sm_live)} older live places; {len(sm_old)} closed places not listed')
for f, items in files: open(f'{HERE}/{f}', 'w').write(urlset(items))
open(f'{HERE}/sitemap.xml', 'w').write('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    + ''.join(f'<sitemap><loc>{SITE}/{f}</loc><lastmod>{max([m for _, m in items] or [TODAY.isoformat()])}</lastmod></sitemap>\n' for f, items in [('sitemap-pages.xml', SITEMAP_PAGES)] + files)
    + '</sitemapindex>\n')
newest = sorted(LIVE, key=posted, reverse=True)[:50]
def _iso(r): return posted(r).strftime('%Y-%m-%dT%H:%M:00+05:30')
open(f'{HERE}/feed.xml', 'w').write('<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom">\n'
    f'<title>New rooms and flats in Bangalore | HiFlatmate</title><id>{SITE}/feed.xml</id><link rel="self" href="{SITE}/feed.xml"/><link href="{SITE}/bangalore/"/>'
    f'<updated>{_iso(newest[0]) if newest else NOW.strftime("%Y-%m-%dT%H:%M:00+05:30")}</updated>\n'
    + ''.join(f'<entry><title>{esc(title_of(r) + (", " + r["loc"] if r.get("loc") else ""))}</title><id>{SITE}{r["_url"]}</id><link href="{SITE}{r["_url"]}"/>'
              f'<updated>{_iso(r)}</updated><summary>{esc((r.get("summary") or "")[:300])}</summary></entry>\n' for r in newest)
    + '</feed>\n')
# search suggestions: areas, offices and colleges, metro stations
sug = []
for a, sl in AREA.items():
    sug.append({'t': 'a', 'n': a, 'c': len(BY_AREA[a]), 'u': f'/bangalore/{sl}/' if a in AREA_PAGES else f'/app/?area={qs(a)}'})
hub_names = {h[2] or h[0]: h for h in HUBS}
ALIASES = {'Haralur', 'Haralur Road', 'Bagalur Cross', 'Manyata'}
taken = []  # points of offices already listed, to drop a second name for the same campus
for h in HUBS:
    if h[1] in NEAR_PAGES:
        sug.append({'t': 'o', 'n': h[0], 'c': len(NEAR[h[1]][2]), 'u': f'/bangalore/near/{h[1]}/'}); taken.append(hub_pt(h))
for name, pt in PLACES.items():
    if name in AREA or name in ALIASES or name in hub_names or not pt: continue
    is_metro = name.endswith('metro station')
    t = 'm' if is_metro else ('a' if name in GEO else 'o')
    if t == 'o' and any(km(pt, q) < 0.6 for q in taken): continue
    if t == 'o': taken.append(pt)
    c = sum(1 for r in LIVE if r.get('lat') is not None and km(pt, (r['lat'], r['lng'])) <= NEAR_KM)
    if c == 0 and t != 'a': continue
    sug.append({'t': t, 'n': name.replace(' metro station', '') if is_metro else name, 'c': c, 'u': (metro_url(name.replace(' metro station', '')) if is_metro else off_url(name, pt)) or f'/app/?near={qs(name)}', 'near': 1})
# offices, tech parks and colleges from OpenStreetMap, each with its nearest area (big companies have many sites)
OFF = []
RESEARCH = json.load(open(f'{HERE}/content/offices_research.json')) if os.path.exists(f'{HERE}/content/offices_research.json') else []
pts_all = [(n, p_) for n, p_ in GEO.items() if p_]
for o in sorted(RESEARCH, key=lambda x: not x.get('main')):
    pt = (o['lat'], o['lng'])
    na = min(pts_all, key=lambda x: km(pt, x[1]))
    c = sum(1 for r in LIVE if r.get('lat') is not None and km(pt, (r['lat'], r['lng'])) <= NEAR_KM)
    ra = re.split(r'\s*[/(,]\s*', o.get('area') or '')[0].strip()
    OFF.append([o['n'], ra if 2 < len(ra) < 30 else (na[0] if km(pt, na[1]) <= 5 else ''), c, o['lat'], o['lng'], 0, o.get('label', '')] + ([u_] if (u_ := off_url(o['n'], pt)) else []))
norm_n = lambda t: re.sub(r'[^a-z0-9]', '', t.lower())
RES_PTS = [(norm_n(o['n']), (o['lat'], o['lng'])) for o in RESEARCH]
if os.path.exists(f'{HERE}/content/offices_osm.json'):
    have = {x['n'].lower() for x in sug}
    pts = [(n, p_) for n, p_ in GEO.items() if p_]
    for o in json.load(open(f'{HERE}/content/offices_osm.json'))['items']:
        pt = (o['lat'], o['lng'])
        if any(nn and (nn in norm_n(o['n']) or norm_n(o['n']) in nn) and km(pt, rp) < 0.8 for nn, rp in RES_PTS): continue
        near_area = min(pts, key=lambda x: km(pt, x[1]))
        da = km(pt, near_area[1])
        if o['n'].lower() in have and da > 0: pass
        c = sum(1 for r in LIVE if r.get('lat') is not None and km(pt, (r['lat'], r['lng'])) <= NEAR_KM)
        OFF.append([o['n'], near_area[0] if da <= 5 else '', c, o['lat'], o['lng'], 1 if o['k'] == 'college' else 0] + (['', u_] if (u_ := off_url(o['n'], pt)) else []))
json.dump({'s': sug, 'o': OFF}, open(f'{HERE}/assets/suggest.json', 'w'), ensure_ascii=False, separators=(',', ':'))
os.makedirs(f'{HERE}/server', exist_ok=True)
def sim_of(r):
    pool = similar(r)   # preserve room/whole-flat intent and prefer nearer matches, as on live listing pages
    return [{'u': x['_url'], 't': title_of(x) + (', ' + x['loc'] if x.get('loc') else ''), 'rent': money(x.get('rent')), 'ph': (x.get('photos') or [None])[0]} for x in pool[:6]]
# Step 3: the gone page data is kept per place (the newest post of a closed place); the two API maps come from the registry
GONE_INFO = {}
for r in GONE:
    if G_ST.get(GROUP[r['id']]) == 'gone' and r['_place'] not in GONE_INFO:
        GONE_INFO[r['_place']] = {'title': title_of(r) + (', ' + r['loc'] if r.get('loc') else ''), 'area': AREA.get(r.get('loc')) if r.get('loc') in AREA_PAGES else None,
                                  'areaName': r.get('loc') if r.get('loc') in AREA_PAGES else None, 'similar': sim_of(r)}
for p, info in GONE_INFO.items(): REG['places'][p]['gone'] = info
live_map, gone = place_ids.maps(REG, GONE_INFO)
json.dump(live_map, open(f'{HERE}/server/places_live.json', 'w'))
json.dump(gone, open(f'{HERE}/server/gone.json', 'w'))
json.dump(REG, open(f'{HERE}/server/places_registry.next.json', 'w'), separators=(',', ':'))
open(f'{HERE}/assets/ver.txt', 'w').write(VER)
big = sorted(SIZES.items(), key=lambda x: -x[1])[:3]
print(f'live {len(LIVE)} gone {len(GONE)} reposts {len(DUP)} | areas {len(AREA_PAGES)} (indexable {sum(1 for a in AREA_PAGES if TX["areas"].get(a, {}).get("guide"))}) needs {len(NEED_PAGES)} near {len(NEAR_PAGES)} | pages {len(SIZES)} sitemap {len(SITEMAP_PAGES)}+{len(SITEMAP_PLACES)} | biggest {[(p, s // 1024) for p, s in big]} KB')

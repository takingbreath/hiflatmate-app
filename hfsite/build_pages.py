"""Build hfsite/app/index.html (the search page) from app.tpl.html and data.json. The landing page and SEO pages come from build_site.py."""
import json, re, glob, os
d = json.load(open('data.json'))
try:
    REPORTED_CLOSED = set(json.load(open('server/availability.json')).get('closed', []))
except FileNotFoundError:
    REPORTED_CLOSED = set()
from live_rule import is_open
icons = {}
J = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
# ---- app page ----
t = open('app.tpl.html').read()
he = t.index('</style>') + len('</style>')
head, body = t[:he], t[he:]
head = head.replace('<title>HiFlatmate Design Samples</title>\n<meta name="claude:viewport-fit-sides" content="cover">\n', '')
body = re.sub(r'<div class="proto gut".*?</div></div>\n', '', body, count=1, flags=re.S)
assert "P.get('open')" in body
head = head.replace('</style>', "[hidden]{display:none!important}\nimg{max-width:100%}\n.foot{margin:56px 0 0;padding:20px 0 40px;border-top:1px solid var(--line);color:var(--muted);font-size:13px}\n.foot a{color:var(--muted)}\n</style>")
body = body.replace("<div style=\"height:80px\"></div></div></main>`;", "<footer class=\"foot\"><p><a href=\"/pricing/\">Pricing</a> · <a href=\"/contact/\">Contact us</a> · <a href=\"/terms/\">Terms</a> · <a href=\"/privacy/\">Privacy</a> · <a href=\"/refund/\">Refunds</a> · <a href=\"/shipping/\">Delivery</a></p><p>New listings are added every day. Check the details with the poster before you pay a deposit. Memes via GIPHY. HiFlatmate is a service of Peereve Technologies Private Limited.</p></footer></div></main>`;")
assert 'Peereve' in body
body = body.replace('Memes via GIPHY.', 'Memes via GIPHY. Place suggestions © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> · <a href="/assets/bangalore-places.json">Place data</a>.', 1)
HELP = '<a class="help" href="/api/support/whatsapp" target="_blank" rel="noopener" data-wa><svg class="wa" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2m0 2a8 8 0 1 1-4.5 14.6l-.4-.2-2.3.6.6-2.2-.3-.5A8 8 0 0 1 12 4m-3 3c-.4 0-.8.2-1 .5-.7 1-.6 2.4.2 3.9 1.2 2.3 3.4 4.2 5.8 4.9 1.4.4 2.4.1 3-.8.3-.4.5-1 .4-1.3-.1-.2-1.9-1.1-2.2-1.2-.3-.1-.5 0-.7.3l-.8.9c-.2.2-.4.2-.7.1-1.4-.6-2.6-1.6-3.3-2.9-.2-.3-.1-.5.1-.7l.6-.8c.2-.2.2-.4.1-.7L9.5 7.3c-.1-.2-.2-.3-.5-.3"/></svg><span>Need help?</span></a>'
CSS_HELP = '.help{position:fixed;right:max(14px,env(safe-area-inset-right,0px));bottom:calc(14px + env(safe-area-inset-bottom,0px));z-index:45;display:inline-flex;align-items:center;gap:8px;height:46px;padding:0 16px 0 13px;border-radius:999px;background:#fff;border:2px solid #e2e3eb;box-shadow:0 3px 0 0 #e2e3eb,0 14px 30px -10px rgba(17,20,42,.30);color:#151a33;font-weight:600;font-size:14.5px;text-decoration:none;font-family:Figtree,system-ui,sans-serif}\n.help svg.wa{width:22px;height:22px;color:#1fb855;fill:currentColor}'
JS_HELP = "<script>document.querySelectorAll('[data-wa]').forEach(function(a){a.href='/api/support/whatsapp?page='+encodeURIComponent(location.pathname);});</script>"
head = head.replace('</style>', CSS_HELP + '\n</style>', 1)
body = body + HELP + JS_HELP
AN = json.load(open('content/analytics.json'))
import hashlib
AV = hashlib.sha1(open('assets/an.js', 'rb').read()).hexdigest()[:8]
LV=hashlib.sha1(open('assets/landing.js','rb').read()).hexdigest()[:8]
head = head + f'<script src="/assets/landing.js?v={LV}"></script><script src="/assets/an.js?v={AV}" defer></script>'
OV = hashlib.sha1(open('assets/offers.js', 'rb').read()).hexdigest()[:8]   # upsell ladder (sales plan, 20 Nov 2026)
head = head + f'<script src="/assets/offers.js?v={OV}" defer></script>'
JV = hashlib.sha1(open('assets/journey.js', 'rb').read() + open('assets/journey.css', 'rb').read()).hexdigest()[:8]
head += f'<link rel="stylesheet" href="/assets/journey.css?v={JV}"><script src="/assets/journey.js?v={JV}" defer></script>'
TV = hashlib.sha1(open('assets/tc-nudge.js', 'rb').read()).hexdigest()[:8]   # Truecaller sheet at high-intent taps (owner, 4 Dec 2026); after an.js
head += f'<script src="/assets/tc-nudge.js?v={TV}" defer></script>'

if AN.get('clarity'):
    # Clarity loads after the page has loaded (fast app start, 26 Nov 2026): calls made before that wait in its queue
    head = head + '<script>(function(c,l,a,r,i,t,y){c[a]=c[a]||function(){(c[a].q=c[a].q||[]).push(arguments)};function go(){t=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);}if(l.readyState==="complete")go();else c.addEventListener("load",go);})(window,document,"clarity","script","' + AN['clarity'] + '");</script>'
doc = ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
       '<title>HiFlatmate · Places in Bangalore</title>\n<meta name="robots" content="noindex">\n<meta name="theme-color" content="#ffffff">\n<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n'
       + head + '\n</head>\n<body>\n' + body + '\n</body>\n</html>\n')
import datetime as dt
NOW = dt.datetime.fromisoformat(os.environ['HF_NOW']) if os.environ.get('HF_NOW') else dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).replace(tzinfo=None)   # HF_NOW: equality runs (Step 4)
OFFER = {'Room in shared flat', 'Whole flat for rent', 'PG / co-living'}
def live(r):
    try: p = dt.datetime.strptime(r['posted'][:16], '%Y-%m-%dT%H:%M')
    except Exception: return False
    if r.get('gone') or r['id'] in REPORTED_CLOSED or (r.get('city') or 'Bangalore') != 'Bangalore': return False
    if r['kind'] in OFFER: return is_open(p, r.get('avail'), NOW)
    return (NOW - p).days <= 30
rows = sorted((row for row in d['rows'] if live(row)), key=lambda row: row['posted'], reverse=True)
# SEO layer 2 (20 Nov): av=1 only when the poster has a photo, so the app never asks /api/avatar for a missing one (404)
AVS = {f[:-4] for f in os.listdir('server/avatars') if f.endswith('.jpg')} if os.path.isdir('server/avatars') else set()
for r in rows:
    if r.get('poster') in AVS: r['av'] = 1
print('app rows', len(rows), 'of', len(d['rows']))
doc = doc.replace('__DATA__', J(rows)).replace('__ICONS__', J(icons)).replace('__GIFS__', J(d['gifs'])).replace('__PLACES__', J(d['places'])).replace('__AREA_POINTS__', J(json.load(open('../geo/geo.json'))['loc']))
doc = doc.replace('__BANGALORE_PLACES__', J(json.load(open('assets/bangalore-places.json'))['places']))
os.makedirs('app', exist_ok=True); open('app/index.html', 'w').write(doc)
open('../check_app.js', 'w').write(re.search(r'<script>(.*?)</script>', doc, re.S).group(1))
# ---- landing page: built by build_site.py ----
print('app KB', len(doc) // 1024)

# ---- fast start (26 Nov 2026, owner: "make this page super fast"; paid ads land here) ----
# The full page above is 2.3 MB: every field of every place inline, so a phone draws nothing for 3-8 s.
# Now: list fields -> /b/data.<hash>.js, app code -> /b/app.<hash>.js (both defer, cached for a year),
# detail-only fields -> /b/detail.<hash>.json (loaded after the first screen or when a place opens),
# and the first screen (header, filters, first cards) is built here by running the app (prerender_app.cjs).
# The full page stays in server/app_full.html for the prerender. HF_APP_FAST=0 keeps the old single page.
if os.environ.get('HF_APP_FAST', '1') != '0':
    import subprocess, shutil
    try: import brotli   # .br copies for Caddy (precompressed br); without it Caddy compresses on the fly
    except ImportError: brotli = None
    open('server/app_full.html', 'w').write(doc)
    DETAIL = {'costs', 'lock', 'highlights', 'nearby', 'extras', 'inHome', 'amen', 'mates', 'rules', 'lease', 'rentText', 'availText', 'deposit', 'balcony', 'has', 'alsoAs', 'near'}
    UNUSED = {'bySince', 'idealFor', 'broker', 'floor', 'byPlaces', 'nPhotos', 'byPosts', 'sqft', 'geo', 'gif_family'}   # no app code read them on 26 Nov: detail file only
    # A field used by cards, filters, search or counts must NOT be in DETAIL or UNUSED: those arrive after the first screen.
    EMPTY = (None, '', [], {})
    lrows = [{k: v for k, v in r.items() if k not in DETAIL | UNUSED} for r in rows]
    drows = {r['id']: {k: r[k] for k in sorted(DETAIL | UNUSED) if k in r and r[k] not in EMPTY} for r in rows}   # unused fields stay available after the detail file loads
    m = re.search(r'<script>\nconst DATA = __DATA__;\n(.*?)</script>', head + '</head>' + body, re.S)
    assert m, 'app script not found'
    code = m.group(1).replace('__ICONS__', J(icons)).replace('__GIFS__', J(d['gifs'])).replace('__PLACES__', J(d['places'])).replace('__AREA_POINTS__', J(json.load(open('../geo/geo.json'))['loc'])).replace('__BANGALORE_PLACES__', J(json.load(open('assets/bangalore-places.json'))['places']))
    assert '__' + 'DATA__' not in code and 'const DATA' not in code
    shutil.rmtree('b', ignore_errors=True); os.makedirs('b')
    def put(name, ext, text):
        raw = text.encode()
        fn = f'{name}.{hashlib.sha1(raw).hexdigest()[:10]}.{ext}'
        open('b/' + fn, 'wb').write(raw)
        if brotli: open('b/' + fn + '.br', 'wb').write(brotli.compress(raw, quality=11))
        return '/b/' + fn
    data_url = put('data', 'js', 'const DATA=' + J(lrows) + ';\n')
    app_url = put('app', 'js', code)
    detail_url = put('detail', 'json', json.dumps(drows, ensure_ascii=False, separators=(',', ':')))
    open('../check_app.js', 'w').write(code)
    # entries to build: no filter, each kind, the areas with most places, and a room in the top areas (paid ads use these)
    offer_rows = [r for r in rows if r['kind'] in OFFER]
    from collections import Counter
    top = [a for a, _ in Counter(r['loc'] for r in offer_rows if r.get('loc')).most_common(16)]
    from urllib.parse import urlencode
    akey = lambda a: re.sub(r'[^a-z0-9]', '', a.lower())
    variants = [{'key': '', 'search': ''}] + [{'key': 'kind=' + k, 'search': '?kind=' + k} for k in ('room', 'flat', 'pg')]
    variants += [{'key': 'area=' + akey(a), 'search': '?' + urlencode({'area': a})} for a in top]
    variants += [{'key': 'area=' + akey(a) + '&kind=room', 'search': '?' + urlencode({'area': a, 'kind': 'room'})} for a in top[:8]]
    json.dump(variants, open('server/app_variants.json', 'w'))
    with open('server/app_stats.json', 'w') as stats:
        json.dump({}, stats)
    pre = {}
    try:
        subprocess.run(['node', 'prerender_app.cjs', 'server/app_full.html', 'server/app_variants.json', 'server/app_stats.json', 'server/app_pre.json'], check=True, timeout=600)
        pre = json.load(open('server/app_pre.json'))
    except Exception as e:
        print('app prerender FAILED, page starts without the server-built screen:', e)
    # one copy of the shared header and of each card: 28 entries share most of their markup
    heads = {v[:v.index('<div class="qbar">')] for v in pre.values()}
    hdr = heads.pop() if len(heads) == 1 else ''
    cards, packed = [], {}
    def pack(mm):
        if mm.group(0) not in cards: cards.append(mm.group(0))
        return '\u0001' + str(cards.index(mm.group(0))) + '\u0002'
    for k, v in pre.items():
        packed[k] = re.sub(r'<article class="card".*?</article>', pack, v[len(hdr):], flags=re.S)
    svgs = []
    def svg(mm):
        if mm.group(0) not in svgs: svgs.append(mm.group(0))
        return '\u0003' + str(svgs.index(mm.group(0))) + '\u0004'
    SV = lambda s: re.sub(r'<svg.*?</svg>', svg, s, flags=re.S)
    hdr, cards, packed = SV(hdr), [SV(c) for c in cards], {k: SV(v) for k, v in packed.items()}
    first = {}
    for k, v in pre.items():
        mm = re.search(r'<source type="image/webp" srcset="([^"]+)" sizes="([^"]+)"><img [^>]*data-first=', v)
        if mm: first[k] = [mm.group(1), mm.group(2)]
    # in <head>, before any style file: choose the entry, start its first photo; with no entry, start the two big files
    EARLY = ('<script>(function(){var K=null;try{var FP=' + J(first) + ',E=' + J(sorted(pre)) + ';'
        "var F=['sf','prompt','area','for','max','kind','now','near','lat','lng','radius','dep','q','by','noDate','sort','view','shortlist','bhk','home','vibe','must','open','restore','save','acct','alert','concierge','offer'];"
        "var P=new URLSearchParams(location.search),o=[],ok=true;"
        "P.forEach(function(v,k){if(k==='area')o.push('area='+v.toLowerCase().replace(/[^a-z0-9]/g,''));else if(k==='kind')o.push('kind='+v);else if(F.indexOf(k)>=0||(k==='phone'&&v==='only'))ok=false;});"
        "if(!ok)return;var k=o.sort().join('&');if(E.indexOf(k)<0)return;"
        "try{if(localStorage.getItem('hf5-view')==='list')return;var rp=localStorage.getItem('hf:room-preference');if(rp&&rp!=='any')return;}catch(e){}"
        "try{if(!o.length){var s=JSON.parse(sessionStorage.getItem('hf:search')||'null');if(s&&Date.now()-s.at<86400000)return;}}catch(e){}"
        "K=k;var f=FP[k];if(f){var l=document.createElement('link');l.rel='preload';l.as='image';l.type='image/webp';l.setAttribute('imagesrcset',f[0]);l.setAttribute('imagesizes',f[1]);l.setAttribute('fetchpriority','high');document.head.appendChild(l);}"
        "}catch(e){}finally{window.__hfKey=K;if(K===null){[" + J(data_url) + ',' + J(app_url) + "].forEach(function(u){var l=document.createElement('link');l.rel='preload';l.as='script';l.href=u;document.head.appendChild(l);});}}})();</script>")
    # in <body>, right after #app: draw the server-built screen; a tap before the app starts is kept and done after
    INJECT = ('<script>(function(){try{var k=window.__hfKey;if(k==null)return;var PRE=' + J({'h': hdr, 'c': cards, 'e': packed, 's': svgs}) + ';'
        "var h=PRE.e[k];if(h==null)return;"
        "h=PRE.h+h.replace(/\u0001([0-9]+)\u0002/g,function(m,i){return PRE.c[+i];}).replace(/\u0003([0-9]+)\u0004/g,function(m,i){return PRE.s[+i];});"
        "var fr=document.getElementById('frame');if(fr)fr.classList.toggle('narrow',fr.clientWidth<760);"
        "document.getElementById('app').innerHTML=h;window.__hfPre=k||'all';"
        "document.addEventListener('click',function(e){if(window.__hfBooted)return;var t=e.target.closest&&e.target.closest('[data-act]');if(!t||!document.getElementById('app').contains(t))return;e.preventDefault();e.stopPropagation();window.__hfPending={act:t.dataset.act,v:t.dataset.v};},true);"
        "document.addEventListener('submit',function(e){if(window.__hfBooted)return;e.preventDefault();e.stopPropagation();window.__hfPending={submit:1};},true);"
        '}catch(e){}})();</script>')
    fast = doc.replace(m.group(0).replace('__DATA__', J(rows)).replace('__ICONS__', J(icons)).replace('__GIFS__', J(d['gifs'])).replace('__PLACES__', J(d['places'])).replace('__AREA_POINTS__', J(json.load(open('../geo/geo.json'))['loc'])).replace('__BANGALORE_PLACES__', J(json.load(open('assets/bangalore-places.json'))['places'])),
        f'<script>window.HF_DETAIL="{detail_url}";</script><script src="{data_url}" defer></script><script src="{app_url}" defer></script>', 1)
    assert fast != doc, 'app script was not replaced'
    assert fast.count('<div id="app"></div>') == 1
    fast = fast.replace('<div id="app"></div>', '<div id="app"></div>' + INJECT, 1)
    # before any style file: choose the server-built screen and start its photo; without one, start the two big files
    assert fast.count('<meta name="viewport"') == 1
    fast = re.sub(r'(<meta name="viewport"[^>]*>\n?)', lambda mm: mm.group(1) + EARLY, fast, count=1)
    open('app/index.html', 'w').write(fast)
    print('app fast KB', len(fast) // 1024, '| data KB', len(J(lrows)) // 1024, '| detail KB', len(json.dumps(drows, ensure_ascii=False)) // 1024, '| code KB', len(code) // 1024, '| entries', len(pre))

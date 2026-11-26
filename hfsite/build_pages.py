"""Build hfsite/app/index.html (the search page) from app.tpl.html and data.json. The landing page and SEO pages come from build_site.py."""
import json, re, glob, os
d = json.load(open('data.json'))
try:
    REPORTED_CLOSED = set(json.load(open('server/availability.json')).get('closed', []))
except FileNotFoundError:
    REPORTED_CLOSED = set()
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

if AN.get('clarity'):
    head = head + '<script>(function(c,l,a,r,i,t,y){c[a]=c[a]||function(){(c[a].q=c[a].q||[]).push(arguments)};t=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);})(window,document,"clarity","script","' + AN['clarity'] + '");</script>'
doc = ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
       '<title>HiFlatmate · Places in Bangalore</title>\n<meta name="robots" content="noindex">\n<meta name="theme-color" content="#ffffff">\n<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n'
       + head + '\n</head>\n<body>\n' + body + '\n</body>\n</html>\n')
import datetime as dt
NOW = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).replace(tzinfo=None)
OFFER = {'Room in shared flat', 'Whole flat for rent', 'PG / co-living'}
def live(r):
    try: p = dt.datetime.strptime(r['posted'][:16], '%Y-%m-%dT%H:%M')
    except Exception: return False
    if r.get('gone') or r['id'] in REPORTED_CLOSED or (NOW - p).days > 30 or (r.get('city') or 'Bangalore') != 'Bangalore': return False
    if r['kind'] in OFFER and r.get('avail'):
        try:
            if dt.date.fromisoformat(r['avail'][:10]) < NOW.date() - dt.timedelta(days=21): return False
        except Exception: pass
    return True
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

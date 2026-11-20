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
body = body.replace("<div style=\"height:80px\"></div></div></main>`;", "<footer class=\"foot\"><p><a href=\"/pricing/\">Pricing</a> · <a href=\"/contact/\">Contact us</a> · <a href=\"/terms/\">Terms</a> · <a href=\"/privacy/\">Privacy</a> · <a href=\"/refund/\">Refunds</a> · <a href=\"/shipping/\">Delivery</a></p><p>Owners, tenants and flatmates post new places every day. Check the details with the poster before you pay a deposit. Memes via GIPHY. HiFlatmate is a service of Peereve Technologies Private Limited.</p></footer></div></main>`;")
assert 'Peereve' in body
HELP = '<a class="help" href="https://wa.me/000000000000?text=Hi%20HiFlatmate%2C%20I%20need%20help." target="_blank" rel="noopener" data-wa><svg class="wa" width="20" height="20" aria-hidden="true" viewBox="0 0 256 256" fill="currentColor"><path d="M152.58,145.23l23,11.48A24,24,0,0,1,152,176a72.08,72.08,0,0,1-72-72A24,24,0,0,1,99.29,80.46l11.48,23L101,118a8,8,0,0,0-.73,7.51,56.47,56.47,0,0,0,30.15,30.15A8,8,0,0,0,138,155ZM232,128A104,104,0,0,1,79.12,219.82L45.07,231.17a16,16,0,0,1-20.24-20.24l11.35-34.05A104,104,0,1,1,232,128Zm-40,24a8,8,0,0,0-4.42-7.16l-32-16a8,8,0,0,0-8,.5l-14.69,9.8a40.55,40.55,0,0,1-16-16l9.8-14.69a8,8,0,0,0,.5-8l-16-32A8,8,0,0,0,104,64a40,40,0,0,0-40,40,88.1,88.1,0,0,0,88,88A40,40,0,0,0,192,152Z"/></svg><span>Need help?</span></a>'
CSS_HELP = '.help{position:fixed;right:max(14px,env(safe-area-inset-right,0px));bottom:calc(14px + env(safe-area-inset-bottom,0px));z-index:45;display:inline-flex;align-items:center;gap:8px;height:46px;padding:0 16px 0 13px;border-radius:999px;background:#fff;border:2px solid #e2e3eb;box-shadow:0 3px 0 0 #e2e3eb,0 14px 30px -10px rgba(17,20,42,.30);color:#151a33;font-weight:600;font-size:14.5px;text-decoration:none;font-family:Figtree,system-ui,sans-serif}\n.help svg.wa{width:22px;height:22px;color:#1fb855;fill:currentColor}'
JS_HELP = "<script>document.querySelectorAll('[data-wa]').forEach(function(a){a.href='https://wa.me/000000000000?text='+encodeURIComponent('Hi HiFlatmate, I need help.\\nPage: '+location.href);});</script>"
head = head.replace('</style>', CSS_HELP + '\n</style>', 1)
body = body + HELP + JS_HELP
AN = json.load(open('content/analytics.json'))
import hashlib
AV = hashlib.sha1(open('assets/an.js', 'rb').read()).hexdigest()[:8]
head = head + f'<script src="/assets/an.js?v={AV}" defer></script>'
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
doc = doc.replace('__DATA__', J(rows)).replace('__ICONS__', J(icons)).replace('__GIFS__', J(d['gifs'])).replace('__PLACES__', J(d['places']))
os.makedirs('app', exist_ok=True); open('app/index.html', 'w').write(doc)
open('../check_app.js', 'w').write(re.search(r'<script>(.*?)</script>', doc, re.S).group(1))
# ---- landing page: built by build_site.py ----
print('app KB', len(doc) // 1024)

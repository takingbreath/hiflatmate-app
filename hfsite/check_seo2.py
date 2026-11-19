"""Checks for SEO layer 2 (20 Nov 2026). Usage: python3 check_seo2.py [base]   (default https://hiflatmate.com)
- every sitemap URL answers 200, has <meta name="robots" content="index...">, a self canonical, a unique title,
  a description, og:title/og:url and a BreadcrumbList (home excepted);
- 0 orphan listings: every place URL in the sitemap is linked from at least one indexable non-place page;
- no page asks /api/avatar for a poster without a photo (data-p only where server/avatars has the file);
- no society name in the text of the new page types (metro, office, college, near index, rent report, guides);
  listing cards keep their society line (owner decision, 19 Nov ~21:45 IST: the society name is public)."""
import json, os, re, sys, urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__))
BASE = (sys.argv[1] if len(sys.argv) > 1 else 'https://hiflatmate.com').rstrip('/')
SITE = 'https://hiflatmate.com'
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'hf-seo2-check'}), timeout=30) as r: return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: return e.code, ''
    except Exception as e: return 0, str(e)
st, idx = get(BASE + '/sitemap.xml')
maps = re.findall(r'<loc>([^<]+)</loc>', idx)
urls = []
for m in maps: urls += re.findall(r'<loc>([^<]+)</loc>', get(m.replace(SITE, BASE))[1])
print('sitemap URLs', len(urls), 'unique', len(set(urls)))
with ThreadPoolExecutor(3 if "localhost" in BASE else 12) as ex: pages = dict(zip(urls, ex.map(lambda u: get(u.replace(SITE, BASE)), urls)))
bad = defaultdict(list); titles = Counter()
avs = {f[:-4] for f in os.listdir(f'{H}/server/avatars') if f.endswith('.jpg')}
socs = set()
try:
    for v in json.load(open(f'{H}/server/locked.json')).values():
        if v.get('society') and len(v['society'].strip()) >= 6: socs.add(v['society'].strip())
except Exception: pass
# office campus names (offices_research labels) are business addresses, not a listing's society
CAMPUS = ' '.join(o.get('label', '') for o in json.load(open(f'{H}/content/offices_research.json'))).lower()
socs = {x for x in socs if x.lower() not in CAMPUS}
NEWTYPE = re.compile(r'/bangalore/near/[^/]+-metro/|/bangalore/rent-report/|/guides/|/bangalore/near/$')
links_to = Counter()
for u, (code, h) in pages.items():
    if code != 200: bad['status'].append((u, code)); continue
    if re.search(r'<meta name="robots" content="[^"]*noindex', h): bad['not indexable'].append(u)   # no robots tag = indexable
    c = re.search(r'<link rel="canonical" href="([^"]+)"', h)
    if not c or c.group(1) != u: bad['canonical'].append((u, c.group(1) if c else None))
    t = re.search(r'<title>([^<]*)</title>', h); titles[t.group(1) if t else ''] += 1
    if not re.search(r'<meta name="description" content="[^"]{30,}', h): bad['description'].append(u)
    if 'og:title' not in h or f'og:url" content="{u}"' not in h: bad['og'].append(u)
    if re.search(r'/(bangalore|guides)/', u) and 'BreadcrumbList' not in h: bad['breadcrumb'].append(u)   # generated pages
    for p in re.findall(r'data-p="([^"]*)"', h):
        if p and p not in avs: bad['avatar without photo'].append((u, p))
    if '/r/' not in u:
        for l in set(re.findall(r'href="(/bangalore/[^"#?]*/r/[^"#?]+)"', h)): links_to[SITE + l] += 1
    if NEWTYPE.search(u) or ('/bangalore/near/' in u and u.count('/') == 6):
        h2 = re.sub(r'<div class="soc">.*?</div>', '', h)   # cards show the society name: owner decision 19 Nov ~21:45 IST
        hit = [s_ for s_ in socs if s_ in h2]
        if hit: bad['society name on new page'].append((u, hit[:3]))
# list pages beyond page 1 (/page/N/, index,follow, not in the sitemap) also link places
todo = {l for u, (code, h) in pages.items() if '/r/' not in u for l in re.findall(r'href="(/[^"#?]*/page/\d+/)"', h)}
done = set()
while todo:
    l = todo.pop(); done.add(l)
    code, h = get(BASE + l)
    if code != 200 or not re.search(r'<meta name="robots" content="index', h): bad['pager page'].append((l, code)); continue
    for x in set(re.findall(r'href="(/bangalore/[^"#?]*/r/[^"#?]+)"', h)): links_to[SITE + x] += 1
    todo |= {x for x in re.findall(r'href="(/[^"#?]*/page/\d+/)"', h) if x not in done}
print('pager pages', len(done))
dup = [t for t, n in titles.items() if n > 1]
if dup: bad['duplicate title'] = dup
places = [u for u in urls if '/r/' in u]
orph = [u for u in places if not links_to.get(u)]
if orph: bad['orphan listing'] = orph
kinds = Counter('metro' if u.endswith('-metro/') else 'near' if '/bangalore/near/' in u else 'guide' if '/guides/' in u else 'place' if '/r/' in u else 'other' for u in urls)
print('by type', dict(kinds))
for k, v in bad.items(): print(f'FAIL {k}: {len(v)}', v[:5])
print('ALL PASS' if not bad else 'SOME CHECKS FAILED')

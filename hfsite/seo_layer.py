"""Render local area, metro, office, and guide pages."""
import glob, secrets as _secrets
SEO_DIR = f'{HERE}/content/seo'
def _j(p, dflt):
    try: return json.load(open(p))
    except Exception: return dflt
METRO_ALL = json.load(open(f'{W}/geo/metro.json'))
MTX = _j(f'{SEO_DIR}/metro_texts.json', {})
OTX = {}
for _f in sorted(glob.glob(f'{SEO_DIR}/office_texts_part*.json')) + [f'{SEO_DIR}/office_texts.json']:   # writers' parts, then hand edits (merged per key)
    for _k, _v in _j(_f, {}).items(): OTX.setdefault(_k, {}).update(_v)
SKIP = {k for k, v in OTX.items() if isinstance(v, dict) and v.get('skip')}   # the writer could not confirm a real office there: no page
def dem_of(name):
    return ''

RESEARCH = _j(f'{HERE}/content/offices_research.json', [])
norm_n = lambda t: re.sub(r'[^a-z0-9]', '', t.lower())
RES_PTS = [(norm_n(o['n']), (o['lat'], o['lng'])) for o in RESEARCH]
METRO_MIN, OFFICE_MIN, OVERLAP, MERGE_KM = 7, 5, 0.7, 1.0
PTS = [(r, (r['lat'], r['lng'])) for r in LIVE if r.get('lat') is not None]
def near_list(pt, rad):
    out = [(km(pt, p), r) for r, p in PTS]
    return sorted([x for x in out if x[0] <= rad], key=lambda x: (round(x[0], 1), -posted(x[1]).timestamp()))
def nurl(sl): return f'/bangalore/near/{sl}/'
NP = {}          # slug -> page plan (metro, office, college)
CHILDREN = defaultdict(list)   # parent slug -> names of offices folded into it
LINE_OF = lambda t: ' and '.join(f'{x} Line' for x in (t.get('lines') or ([t['line']] if t.get('line') else [])))

# ---------- metro stations ----------
for m in METRO_ALL:
    t = MTX.get(m['name'])
    if not t or t.get('status') != 'open' or not t.get('text'): continue
    pt = (m['lat'], m['lng']); nl = near_list(pt, 1.5)
    NP[slug(m['name']) + '-metro'] = {'type': 'metro', 'name': m['name'], 'pt': pt, 'near': nl, 'rad': 1.5, 'tx': t,
                                     'state': 'index' if PS.hold(nurl(slug(m['name']) + '-metro'), len(nl) >= METRO_MIN) else 'thin'}
def nearest_metro(pt):
    m = min(METRO_ALL, key=lambda m: km(pt, (m['lat'], m['lng'])))
    sl = slug(m['name']) + '-metro'
    return m['name'], km(pt, (m['lat'], m['lng'])), (sl if NP.get(sl, {}).get('state') == 'index' else None), MTX.get(m['name'], {})

# ---------- offices and colleges ----------
_CLEAN = re.compile(r'\s*\((?:india|bangalore|bengaluru)\)|\b(?:pvt\.?|private)\s+(?:ltd\.?|limited)\b\.?|\b(?:ltd\.?|limited|inc\.?|llp)$', re.I)
def clean_name(n): return re.sub(r'\s+', ' ', _CLEAN.sub('', n)).strip(' ,.-') or n
GEO_PTS = [(n, p_) for n, p_ in GEO.items() if p_]
def area_of(pt):
    n, p_ = min(GEO_PTS, key=lambda x: km(pt, x[1]))
    return n if km(pt, p_) <= 6 else ''
_osm = _j(f'{HERE}/content/offices_osm.json', {'items': []})['items']
_all_names = Counter(slug(clean_name(o['n'])) for o in list(RESEARCH) + _osm)
HUB_SLUGS = {h[1] for h in HUBS}
cands, used = [], set(HUB_SLUGS) | set(NP)
def _add(c):
    base = slug(clean_name(c['n']))[:50]
    if base in HUB_SLUGS: return
    if _all_names[base] > 1: base = slug(clean_name(c['n']) + ' ' + (c['label'] or area_of(c['pt'])))[:60]
    s_, i = base, 2
    while s_ in used: s_ = f'{base}-{i}'; i += 1
    used.add(s_); c['slug'] = s_; cands.append(c)
for o in RESEARCH:
    _add({'n': o['n'], 'label': o.get('label') or '', 'pt': (o['lat'], o['lng']), 'group': 'office', 'park': False, 'src': 'r',
          'dem': dem_of(o['n']), 'approx': o.get('approx')})
_seen_osm = []
for o in _osm:
    d_ = dem_of(o['n'])
    if not d_: continue
    pt = (o['lat'], o['lng'])
    if any(nn and (nn in norm_n(o['n']) or norm_n(o['n']) in nn) and km(pt, rp) < 0.8 for nn, rp in RES_PTS): continue
    if any(norm_n(o['n']) == n2 and km(pt, p2) < 0.5 for n2, p2 in _seen_osm): continue
    _seen_osm.append((norm_n(o['n']), pt))
    _add({'n': o['n'], 'label': '', 'pt': pt, 'group': 'college' if o['k'] == 'college' else 'office', 'park': o['k'] == 'park', 'src': 'o', 'dem': d_})
cands = [c for c in cands if c['slug'] not in SKIP]
for c in cands:   # corrected map points (office_texts.json lat/lng)
    if OTX.get(c['slug'], {}).get('lat'): c['pt'] = (OTX[c['slug']]['lat'], OTX[c['slug']]['lng'])
INDEXED = [(sl, NEAR[sl][1], {r['id'] for _, r in NEAR[sl][2]}, 'office') for sl in sorted(NEAR_PAGES)]
for c in cands:
    c['rad'] = 3.0 if c['group'] == 'college' else NEAR_KM
    c['near'] = near_list(c['pt'], c['rad'])
for c in sorted(cands, key=lambda c: (not c['dem'], not c['park'], c['src'] != 'r', -len(c['near']), c['slug'])):
    ids = {r['id'] for _, r in c['near']}
    if not PS.hold(nurl(c['slug']), len(ids) >= OFFICE_MIN): c['state'] = 'thin'; continue
    best = None
    for sl, pt, s2, g in INDEXED:
        if g != c['group']: continue
        d_ = km(c['pt'], pt)
        if d_ <= MERGE_KM and len(ids & s2) / max(1, len(ids)) >= OVERLAP and (best is None or d_ < best[0]): best = (d_, sl)
    if best:
        c['state'] = 'child'; c['parent'] = best[1]; CHILDREN[best[1]].append(OTX.get(c['slug'], {}).get('name') or clean_name(c['n']))
        continue
    INDEXED.append((c['slug'], c['pt'], ids, c['group']))
    c['state'] = 'index' if (OTX.get(c['slug']) or {}).get('text') else 'notext'
for c in cands:
    if c['state'] != 'child':
        c['type'] = c['group']; c['name'] = OTX.get(c['slug'], {}).get('name') or clean_name(c['n']); NP[c['slug']] = c
# one place name per page: the campus (label) when we know it, else the locality; repeated names get the locality too
for x in NP.values():
    if x['type'] == 'metro': continue
    camp = x.get('label') if x.get('label') and norm_n(x['label']) not in norm_n(x['name']) else ''
    x['where'] = f"{x['name']}, {camp}" if camp else x['name']
_wc = Counter(x['where'].lower() for x in NP.values() if x['type'] != 'metro')
for x in NP.values():
    if x['type'] != 'metro' and _wc[x['where'].lower()] > 1 and (a_ := area_of(x['pt'])) and a_.lower() not in x['where'].lower(): x['where'] += f', {a_}'
_wc = Counter(x['where'].lower() for x in NP.values() if x['type'] != 'metro')
for sl, x in NP.items():
    if x['type'] != 'metro' and _wc[x['where'].lower()] > 1: x['where'] += f' ({sl})'   # last resort, keeps titles unique
def is_idx(sl): return sl in NEAR_PAGES or NP.get(sl, {}).get('state') == 'index'
def p_url(sl): return nurl(sl)


# ---------- links used by area pages, the hub, the footer and the landing search ----------
def area_links(a):
    p = area_pt(a)
    if not p: return ''
    ms = sorted((km(p, x['pt']), sl, x) for sl, x in NP.items() if x['type'] == 'metro' and x['state'] == 'index' and km(p, x['pt']) <= 2.5)[:4]
    offs = sorted(((km(p, x['pt']), sl, x) for sl, x in NP.items() if x['type'] == 'office' and x['state'] == 'index' and km(p, x['pt']) <= 3), key=lambda y: (-len(y[2]['near']), y[0]))[:8]
    cols = sorted((km(p, x['pt']), sl, x) for sl, x in NP.items() if x['type'] == 'college' and x['state'] == 'index' and km(p, x['pt']) <= 3)[:4]
    hubs_ = [(km(p, NEAR[sl][1]), sl, {'name': NEAR[sl][0][0]}) for sl in NEAR_PAGES if km(p, NEAR[sl][1]) <= 3]
    tile = lambda d_, sl, x: f'<a class="tile" href="{nurl(sl)}">{esc((x.get("where") or x["name"]) + (" metro" if x.get("type") == "metro" else ""))}<span>{d_:.1f} km</span></a>'
    out = ''
    if ms: out += f'<h3>Metro stations near {esc(a)}</h3><div class="tiles">' + ''.join(tile(*y) for y in ms) + '</div>'
    if offs or hubs_: out += f'<h3>Offices and tech parks near {esc(a)}</h3><div class="tiles">' + ''.join(tile(*y) for y in sorted(hubs_) + offs) + '</div>'
    if cols: out += f'<h3>Colleges near {esc(a)}</h3><div class="tiles">' + ''.join(tile(*y) for y in cols) + '</div>'
    gs = guides_for_area(a)
    if gs: out += f'<h3>Guides for {esc(a)}</h3><ul class="hl">' + ''.join(f'<li><a href="/guides/{sl}/">{esc(m_["title"])}</a></li>' for sl, m_ in gs) + '</ul>'
    return (f'<section class="sec"><h2>Rooms near offices, colleges and metro in {esc(a)}</h2>{out}'
            '<p class="note">Straight-line distances from the centre of the area. <a href="/bangalore/near/">All offices, colleges and metro stations</a> · '
            '<a href="/bangalore/rent-report/">Bangalore rent report</a></p></section>') if out else \
           '<p class="note"><a href="/bangalore/rent-report/">See typical rents in every area: the Bangalore rent report</a></p>'

def hub_links():
    ms = sorted(((sl, x) for sl, x in NP.items() if x['type'] == 'metro' and x['state'] == 'index'), key=lambda y: -len(y[1]['near']))
    offs = sorted(((sl, x) for sl, x in NP.items() if x['type'] == 'office' and x['state'] == 'index'), key=lambda y: -len(y[1]['near']))
    t = lambda sl, x: f'<a class="tile" href="/app/?near={qs(x.get("where") or x["name"])}&amp;lat={x["pt"][0]}&amp;lng={x["pt"][1]}" data-app-link="near"><span>{esc(x.get("where") or x["name"])}</span></a>'
    out = ''
    if ms: out += '<section class="sec"><h2>Near a metro station</h2><div class="tiles">' + ''.join(t(*y) for y in ms) + '</div></section>'
    if offs: out += ('<section class="sec"><h2>More offices and tech parks</h2><div class="tiles">' + ''.join(t(*y) for y in offs[:24]) + '</div>'
                     '<p><a class="more" href="/bangalore/near/">All offices, colleges and metro stations →</a></p></section>')
    out += '<section class="sec"><h2>Rents by area</h2><p class="prose">Typical single-room rent, deposit and the number of places in each area, from live posts. <a href="/bangalore/rent-report/">Open the Bangalore rent report →</a></p></section>'
    return out

def off_url(name, pt):
    """page URL for a suggest.json office entry, when that office has an indexable page or was folded into one"""
    best = None
    for sl, x in NP.items():
        if x['type'] == 'metro': continue
        if norm_n(x['n']) == norm_n(name) and km(pt, x['pt']) < 0.3: best = sl; break
    if best and is_idx(best): return nurl(best)
    for c in cands:
        if c['state'] == 'child' and norm_n(c['n']) == norm_n(name) and km(pt, c['pt']) < 0.3: return nurl(c['parent'])
    return None
def metro_url(name):
    sl = slug(name) + '-metro'
    return nurl(sl) if NP.get(sl, {}).get('state') == 'index' else None

# ---------- area map: area centres only (never a place's point), inline SVG, no outside files (audit 20 Nov) ----------
def area_map(a, R=4.0):
    c = area_pt(a)
    if not c: return ''
    W_, H_ = 640, 400; sc = min(W_, H_) / 2 / R * 0.92          # px per km
    def xy(pt):
        dx = (pt[1] - c[1]) * 111.32 * math.cos(math.radians(c[0])); dy = (pt[0] - c[0]) * 110.57
        return W_ / 2 + dx * sc, H_ / 2 - dy * sc
    pts = [(o, area_pt(o), len(BY_AREA.get(o, []))) for o in sorted(BY_AREA) if area_pt(o) and km(c, area_pt(o)) <= R * 1.25]
    ms = [m for m in METRO_ALL if km(c, (m['lat'], m['lng'])) <= R * 1.1]
    out = [f'<svg class="amap" viewBox="0 0 {W_} {H_}" role="img" aria-labelledby="amap-t"><title id="amap-t">Map of {esc(a)} and nearby areas with live places (area centres, approximate)</title>',
           f'<rect width="{W_}" height="{H_}" rx="18" fill="#f4f6fb"/>']
    boxes = []   # label boxes already placed: a label that would overlap one is left out (the circle stays)
    def free(x0, y0, w, h):
        if x0 < 2 or x0 + w > W_ - 2 or y0 < 2 or y0 + h > H_ - 2: return False
        if any(not (x0 + w < bx or bx + bw < x0 or y0 + h < by or by + bh < y0) for bx, by, bw, bh in boxes): return False
        boxes.append((x0, y0, w, h)); return True
    circ, labs = [], []
    for o, pt, n in sorted(pts, key=lambda t: (t[0] != a, -t[2], t[0])):
        x, y = xy(pt)
        if not (-40 < x < W_ + 40 and -40 < y < H_ + 40): continue
        r = max(10, min(46, 7 + 4.2 * math.sqrt(n)))
        cur = o == a
        fill, stroke = ('#ffa3b6', '#e0607e') if cur else ('#cfd5f3', '#9aa5dd')
        el = f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r:.0f}" fill="{fill}" fill-opacity="{0.85 if cur else 0.55}" stroke="{stroke}" stroke-width="2"/>'
        fs = 15 if cur else 12.5; t = f'{o}'; w = len(t) * fs * 0.56
        lab = f'<text x="{x:.0f}" y="{y + r + 15:.0f}" text-anchor="middle" font-size="{fs}" font-weight="{700 if cur else 500}" fill="#151a33">{esc(t)}</text>' if free(x - w / 2, y + r + 2, w, fs + 2) else ''
        item = (f'<a href="/bangalore/{AREA[o]}/">' + el + lab + '</a>') if (o in AREA_PAGES and not cur) else el + lab
        (circ.insert(0, item) if not cur else circ.append(item))   # the current area is drawn last (on top)
    for m in ms:
        x, y = xy((m['lat'], m['lng']))
        w = len(m['name']) * 11 * 0.56
        if 8 < x < W_ - 8 and 8 < y < H_ - 8 and free(x - 6, y - 6, w + 16, 13):
            labs.append(f'<rect x="{x - 5:.0f}" y="{y - 5:.0f}" width="10" height="10" rx="2" fill="#151a33"/><text x="{x + 9:.0f}" y="{y + 4:.0f}" font-size="11" fill="#4a5070">{esc(m["name"])}</text>')
    out += circ + labs
    out.append(f'<line x1="20" y1="{H_ - 22}" x2="{20 + sc:.0f}" y2="{H_ - 22}" stroke="#151a33" stroke-width="3"/><text x="20" y="{H_ - 30}" font-size="11" fill="#4a5070">1 km</text>'
               f'<text x="{W_ - 18}" y="28" text-anchor="end" font-size="12" fill="#4a5070">N ↑</text></svg>')
    return (f'<section class="sec"><h2>Where the places are</h2>{"".join(out)}'
            '<p class="note">Circles sit on area centres and grow with the number of live places. They never show an address. Squares are metro stations.</p></section>')

# ---------- sub-area sections (HSR sectors, Koramangala blocks), from public text only ----------
SUBAREA = {'HSR Layout': ('Sector', r'\b(?:sector|sec)\s*-?\s*(\d)\b|\b(\d)(?:st|nd|rd|th)\s+sector\b', 'sector'),
           'Koramangala': ('Block', r'\b(\d)(?:st|nd|rd|th)?\s*block\b|\bblock\s*(\d)\b', 'block')}
def pub_text(r): return ' '.join(str(x) for x in [r.get('summary'), r.get('quote'), r.get('mabout'), ' '.join(r.get('highlights') or []),
                                                   ' '.join((n.get('place') or '') for n in (r.get('nearby') or []) if isinstance(n, dict)), ' '.join(r.get('tags') or [])] if x)
def area_listings(a, rs):
    if a not in SUBAREA: return None
    word, pat, idp = SUBAREA[a]
    grp = defaultdict(list); rest = []
    for r in rs:
        m_ = re.search(pat, pub_text(r), re.I)
        (grp[int(m_.group(1) or m_.group(2))] if m_ else rest).append(r)
    if not grp: return None
    ords = lambda n: f'{n}{"th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")}'
    lab = (lambda n: f'{a} Sector {n}') if word == 'Sector' else (lambda n: f'{a} {ords(n)} Block')
    jump = ''.join(f'<a class="chip" href="#{idp}-{n}">{esc(lab(n))}</a>' for n in sorted(grp))
    out = [f'<section class="sec"><h2>Places in {esc(a)} by {word.lower()}</h2><div class="chips">{jump}' + (f'<a class="chip" href="#{idp}-other">Other parts <span>{len(rest)}</span></a>' if rest else '') + '</div>']
    i = 0
    for n in sorted(grp):
        out.append(f'<h3 id="{idp}-{n}" class="subh">{esc(lab(n))}</h3><div class="grid">' + ''.join(card(r, eager=(i := i + 1) <= 2) for r in grp[n]) + '</div>')
    if rest: out.append(f'<h3 id="{idp}-other" class="subh">Other places in {esc(a)}</h3><div class="grid">' + ''.join(card(r) for r in rest) + '</div>')
    out.append(f'<p class="note">The {word.lower()} comes from the post. Places that do not name one are under “Other places”.</p></section>')
    return ''.join(out)

# ---------- FAQ blocks (content/faqs/*.json from the questions session; format in its README.md) ----------
sys.path.insert(0, f'{HERE}/content/faqs')
try:
    if not os.path.exists(f'{HERE}/content/faqs/READY'): raise RuntimeError('content/faqs/READY not there yet (the questions session creates it when its files are final)')
    import faq_rules as _fq
    FAQ = _fq.load_faqs(f'{HERE}/content/faqs')
except Exception as _e:
    print('faqs: not loaded:', _e); _fq, FAQ = None, {}
def page_faqs(page, rs, place, code_items, file=None, key=None, values=None, tail=(), this=None, limit=16):
    """code questions (with ids) + live-data rules + written items + the owner-approved area texts' faqs (tail);
    the questions session's faq_rules.select() drops repeats and trims to 16 by rank (tail always stays)"""
    code_items = [dict(c) for c in code_items]
    if not _fq or not FAQ: return (code_items + list(tail))[:16]
    try:
        rules = (_fq.rule_items(FAQ, page, rs, LIVE, place, TODAY, UPDATED, money, **({'this': this} if this is not None else {})) if rs else [])
        written = _fq.written_items(FAQ, file, key, {**(values or {}), 'name': (values or {}).get('name', place), 'updated': UPDATED}) if file else []
        return _fq.select(code_items, rules, written, tail, FAQ, limit=limit)
    except Exception as _e:
        print('faqs: error on', page, place, _e); return (code_items + list(tail))[:16]
# ---------- one page per question (content/questions/<slug>.json, format: content/questions/README.md; owner yes 20 Nov) ----------
QDIR = os.environ.get('HF_QUESTIONS_DIR') or f'{HERE}/content/questions'   # the env var is for tests only
QUESTIONS = []   # (slug, q) built in question_pages()
Q_BUILT = {}     # slug -> {'h1', 'topic', 'order', 'idx'}
def _q_table(t):
    if not t: return ''
    return ('<div class="tablew"><table class="rtable">' + (f'<caption>{esc(t.get("caption") or "")}</caption>' if t.get('caption') else '')
            + '<thead><tr>' + ''.join(f'<th scope="col">{esc(c)}</th>' for c in t.get('columns') or []) + '</tr></thead><tbody>'
            + ''.join('<tr>' + ''.join((f'<th scope="row">{esc(c)}</th>' if k == 0 else f'<td>{esc(c)}</td>') for k, c in enumerate(row)) + '</tr>' for row in t.get('rows') or [])
            + '</tbody></table></div>' + (f'<p class="note">{esc(t["note"])}</p>' if t.get('note') else ''))
def _faq_by_ids(ids):
    """written items from content/faqs/*.json by id (any file); items whose placeholders cannot be filled are left out"""
    found = {}
    def walk(o):
        if isinstance(o, dict):
            if o.get('id') and o.get('q') and o.get('a') and o.get('status', 'ready') == 'ready': found.setdefault(o['id'], o)
            for v in o.values(): walk(v)
        elif isinstance(o, list):
            for v in o: walk(v)
    for k_, v in FAQ.items():
        if k_ != 'rules': walk(v)
    out = []
    for i_ in ids or []:
        it = found.get(i_)
        if not it: continue
        q2 = it['q']; a2 = it['a'].replace('{updated}', UPDATED)
        if re.search(r'\{\w+\}', q2 + a2): continue
        out.append({'q': q2, 'a': a2, 'link': it.get('link')})
    return out
def question_pages():
    if not _fq or not hasattr(_fq, 'load_questions'): return
    try: qs_all = _fq.load_questions(QDIR)
    except Exception as e: print('questions: not loaded:', e); return
    for q in qs_all:
        sl = str(q.get('slug') or '')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', sl) or not q.get('h1') or not q.get('answer'): print('questions: skipped (slug, h1 or answer missing):', sl); continue
        path = f'/bangalore/questions/{sl}/'
        try:
            m = _fq.page_metrics(q, LIVE, TODAY, UPDATED)
            if not _fq._ok(q.get('needs'), m): print('questions: skipped (needs not met):', sl); continue
            ans = _fq.fill(q['answer'], m, money)
            if ans is None: print('questions: skipped (answer placeholder empty):', sl); continue
            secs = []
            for sec in q.get('sections') or []:
                if sec.get('needs') and not _fq._ok(sec['needs'], m): continue
                md = _fq.fill(sec.get('md') or '', m, money)
                if md is None: continue
                t = _fq.table(sec['table'], LIVE, TODAY, money) if sec.get('table') else None
                secs.append(f'<section class="sec"><h2>{esc(sec.get("h2") or "")}</h2><div class="prose guide">{md_html(md)}</div>{_q_table(t)}</section>')
            L = q.get('listing') or {}
            rows = _fq.match(L.get('spec') or {}, LIVE, TODAY, limit=9)
        except Exception as e:
            print('questions: error on', sl, e); continue
        QUESTIONS.append((sl, q))
        app = '/app/' + (L.get('app') or '?'); app += ('&' if '?' in app and not app.endswith('?') else '') + f'from_q={sl}'   # attribution in the app (an.js)
        lst = (f'<section class="sec"><h2>{esc(L.get("heading") or "Places posted now")}</h2><div class="grid">{"".join(card(r) for r in rows)}</div>'
               f'<p><a class="more" href="{esc(app)}">See all {m.get("match_n") or len(rows)} {"place" if (m.get("match_n") or len(rows)) == 1 else "places"} →</a></p></section>') if rows else ''
        A = q.get('alert') or {}
        alert_app = '/app/' + (A.get('app') or '?alert=1') + f'&from_q={sl}'
        alert = (f'<section class="sec alertbox"><h2>Get new places by email</h2><p class="prose">{esc(A.get("text") or "We email you once a day when a new place matches. Free, and you can stop it with one click.")}</p>'
                 f'<a class="btn pri" href="/login/?next={qs(alert_app)}" data-alert="{esc(alert_app)}">🔔 Email me new places</a></section>')
        links = [x for x in (q.get('links') or []) if isinstance(x, dict) and str(x.get('href', '')).startswith('/')]
        G = q.get('guide') if isinstance(q.get('guide'), dict) and str((q.get('guide') or {}).get('href', '')).startswith('/') else None
        lk_html = ('<section class="sec"><h2>Read next</h2><ul class="qlinks">' + (f'<li><a href="{esc(G["href"])}">{esc(G.get("text") or G["href"])}</a></li>' if G else '')
                   + ''.join(f'<li><a href="{esc(x["href"])}">{esc(x.get("text") or x["href"])}</a></li>' for x in links) + '</ul></section>') if (links or G) else ''
        rel = [x for x in (q.get('related') or []) if re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', str(x)) and x != sl][:5]
        h1_of = {str(x.get('slug')): str(x.get('h1')) for x in qs_all}
        rel_html = ('<section class="sec"><h2>Related questions</h2><ul class="qlinks">' + ''.join(f'<li><a href="/bangalore/questions/{x}/">{esc(h1_of.get(x, x))}</a></li>' for x in rel) + '</ul></section>') if rel else ''
        more = _faq_by_ids(q.get('faq_ids'))
        more_html = f'<section class="sec"><h2>More questions</h2>{faq_block(more)}</section>' if more else ''
        src = [u for u in (q.get('sources') or []) if str(u).startswith('http')]
        foot = ((f'<p class="note">{esc(q["method"])}' + (f' Facts checked {esc(str(q["checked"]))}.' if q.get('checked') else '') + '</p>') if q.get('method') else '')
        foot += ('<h2 id="sources">Sources</h2><ol class="srcs">' + ''.join(f'<li><a href="{esc(u)}" rel="noopener nofollow" target="_blank">{esc(urllib.parse.urlparse(u).netloc.replace("www.", ""))}</a></li>' for u in src) + '</ol>') if src else ''
        body_txt = ans + ' ' + ' '.join(re.sub(r'<[^>]+>', ' ', x) for x in secs)
        idx = len(body_txt.split()) >= 120
        Q_BUILT[sl] = {'h1': str(q['h1']), 'topic': q.get('topic') or 'More', 'order': q.get('order', 999), 'idx': idx}
        org_ = {'@type': 'Organization', 'name': 'HiFlatmate', 'url': SITE + '/'}
        cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), ('Questions', '/bangalore/questions/'), (str(q['h1']), path)])
        au = str(q.get('author') or 'HiFlatmate')
        au_ld = org_ if au.strip().lower() in ('hiflatmate', 'hiflatmate team') else {'@type': 'Person', 'name': au.split(',')[0].strip(), **({'jobTitle': au.split(',', 1)[1].strip().split(' of ')[0].strip().capitalize()} if ',' in au else {}), **({'worksFor': org_} if 'hiflatmate' in au.lower() else {})}
        q_upd = min(str(q.get('updated') or TODAY.isoformat())[:10], TODAY.isoformat())
        art = {'@context': 'https://schema.org', '@type': 'Article', 'headline': str(q['h1'])[:110], 'description': q.get('description') or '',
               'dateModified': q_upd, 'author': au_ld, 'publisher': org_, 'mainEntityOfPage': SITE + path, 'inLanguage': 'en-IN'}
        title = (q.get('title') or str(q['h1']))[:70] + ' | HiFlatmate'
        desc = q.get('description') or ans[:155]
        write(path, f"""{head(title, desc, path, 'index,follow' if idx else 'noindex,follow', '/assets/og/bangalore.png', [ld, art])}
{header()}<div class="gut">{cr}</div>
<main class="page gut" data-question="{sl}"><article class="wrap"><h1>{esc(q['h1'])}</h1>
<p class="answer">{esc(ans)}</p><p class="updated">By {esc(au.split(',')[0])} · Updated {UPDATED}</p>
{''.join(secs)}
{lst}
{alert}
{more_html}
{rel_html}{lk_html}
<div class="prose guide">{foot}</div>
<p class="note"><a href="/bangalore/questions/">All questions</a> · <a href="/bangalore/">All places in Bangalore</a> · <a href="/bangalore/rent-report/">Rent report</a></p>
</article></main>{footer()}""")
        if idx: SITEMAP_PAGES.append((path, lastmod(LIVE)))
def _link_name(u):
    u0 = u.split('#')[0]
    g = next((m_['title'] for sl, m_, _ in GUIDES if u0 == f'/guides/{sl}/'), None)
    if g: return g
    a = next((a for a, sl in AREA.items() if u0 == f'/bangalore/{sl}/'), None)
    if a: return f'Flats and flatmates in {a}'
    n = re.fullmatch(r'/bangalore/near/([^/]+)/', u0)
    if n and n.group(1) in NP: return 'Rooms near ' + NP[n.group(1)].get('where', NP[n.group(1)]['name'])
    if n and n.group(1) in NEAR: return 'Rooms near ' + NEAR[n.group(1)][0][0]
    return {'/bangalore/rent-report/': 'Bangalore rent report', '/bangalore/': 'All places in Bangalore', '/pricing/': 'Pricing', '/safety/': 'Safety tips',
            '/bangalore/questions/': 'All questions'}.get(u0, u0.strip('/').split('/')[-1].replace('-', ' ').capitalize())
def questions_page():
    """/bangalore/questions/: every written city question and every city live-data rule, no 16 cap (questions session v2)"""
    if not FAQ.get('city'): return
    path = '/bangalore/questions/'
    fq = page_faqs('city', LIVE, 'Bangalore', [], 'city', None, {}, limit=60)
    if len(fq) < 8: return
    cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), ('Questions and answers', path)])
    body = f'''{head('Renting in Bangalore: Questions and Answers | HiFlatmate', f'{len(fq)} answers about renting a room or flat in Bangalore: rent, deposit, notice, flatmates and safety. Rent and deposit answers use live posts, updated {UPDATED}.', path, 'index,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Renting in Bangalore: questions and answers</h1>
<p class="answer">Answers to the questions people ask most before they rent a room or a flat in Bangalore. Rent and deposit answers come from live posts on HiFlatmate.</p><p class="updated">Updated {UPDATED}</p>
{''.join(f'<section class="sec"><h2>{esc(tp)}</h2><ul class="glist">' + ''.join(f'<li><a href="/bangalore/questions/{s2}/"><b>{esc(v["h1"])}</b></a></li>' for s2, v in sorted(((s2, v) for s2, v in Q_BUILT.items() if v['topic'] == tp), key=lambda y: (y[1]['order'], y[0]))) + '</ul></section>' for tp in sorted({v['topic'] for v in Q_BUILT.values()}, key=lambda t: min(v['order'] for v in Q_BUILT.values() if v['topic'] == t)))}
<section class="sec">{('<h2>Quick answers</h2>' if Q_BUILT else '') + faq_block(fq)}</section>
<p class="note"><a href="/bangalore/">All places in Bangalore</a> · <a href="/bangalore/rent-report/">Rent report</a> · <a href="/guides/">Guides</a></p>
</div></main>{footer()}'''
    write(path, body); SITEMAP_PAGES.append((path, lastmod(LIVE)))
def faq_link_sweep():
    """after every page is written: an FAQ link whose target page was not built in this run (and is not a hand-written
    page on disk) is removed, the answer stays (content/faqs/README.md rule)"""
    exists = lambda u: u.split('#')[0] in SIZES or os.path.exists(os.path.join(HERE, u.split('#')[0].strip('/'), 'index.html')) or os.path.exists(os.path.join(HERE, u.split('#')[0].strip('/')))
    dropped = 0
    for path in list(SIZES):
        fp = os.path.join(HERE, path.strip('/'), 'index.html') if path.endswith('/') else os.path.join(HERE, path.strip('/'))
        if not fp.endswith('.html') or not os.path.exists(fp): continue
        h = open(fp).read()
        if '<div class="faq">' not in h and 'class="qlinks"' not in h: continue
        def fix(m_):
            nonlocal dropped
            if exists(m_.group(1)): return m_.group(0)
            dropped += 1; return ''
        h2 = re.sub(r' <a href="(/[^"]*)">[^<]*</a>(?=</p></details>)', fix, h)
        h2 = re.sub(r'<li><a href="(/[^"]*)">[^<]*</a></li>', lambda m_: m_.group(0) if exists(m_.group(1)) else (fix(m_) and ''), h2) if 'class="qlinks"' in h2 else h2
        h2 = re.sub(r'<section class="sec"><h2>[^<]*</h2><ul class="qlinks"></ul></section>', '', h2)   # a list that lost all its links
        if h2 != h: open(fp, 'w').write(h2)
    if dropped: print('faqs: links dropped (target not built):', dropped)
def static_faqs(path):
    fq = page_faqs(None, [], 'Bangalore', [], 'static', path, {}) if (FAQ.get('static') or {}).get('pages', {}).get(path) else []
    return f'<section class="sec"><h2>Questions</h2>{faq_block(fq)}</section>' if fq else ''

# ---------- page writers (phase B) ----------
def _dist_txt(d_):
    return 'under 1 km' if d_ < 1 else f'{d_:.1f} km'
def _faqs_near(name, rs, s_, extra):
    out = []
    kinds = Counter(KSHORT[r['kind']] for r in rs)
    out.append({'id': 'near-count', 'q': f'What places can I find near {name}?', 'a': 'Browse ' + ', '.join(k.lower() for k in kinds) + f' near {name}. New listings are added every day. Updated {UPDATED}.'})
    rooms = sorted(r['rent'] for r in rs if r['kind'] == 'Room in shared flat' and r.get('rent'))
    if len(rooms) >= 2: out.append({'id': 'near-room-rent', 'q': f'How much does a room near {name} cost?', 'a': f'Single rooms in shared flats near {name} cost {money(rooms[0])} to {money(rooms[-1])} a month now. The typical rent is {money(s_["median"])}.'})
    deps = sorted(r['depositAmt'] for r in rs if r.get('depositAmt'))
    if len(deps) >= 2: out.append({'id': 'near-deposit', 'q': f'How much deposit do I pay near {name}?', 'a': f'Deposits in these posts go from {money(deps[0])} to {money(deps[-1])}. The typical deposit is {money(s_["dep"])}.'})
    w = s_['women']
    out.append({'id': 'near-women', 'q': f'Are there rooms for women near {name}?', 'a': 'Yes. Some places ask for a woman flatmate. Use the filters to find a suitable match.' if w else 'No place here asks only for women right now. Many places welcome anyone.'})
    return out + extra

def _best_areas(pt, rs):
    areas = Counter(r.get('loc') for r in rs if r.get('loc'))
    return sorted(((km(pt, area_pt(a)) if area_pt(a) else 9, a, n) for a, n in areas.items()), key=lambda x: (x[0] > 3.5, -x[2], x[0]))[:5]
def _area_tiles(best):
    return ''.join((f'<a class="tile col" href="/bangalore/{AREA[a]}/">' if a in AREA_PAGES else '<div class="tile col">') + f'<b>{esc(a)}</b><small>{d:.1f} km away · {n} {"place" if n == 1 else "places"}</small>' + ('</a>' if a in AREA_PAGES else '</div>') for d, a, n in best)

# ---------- 30 Nov 2026 (owner): office pages for women and for men ----------
NEAR_SUBS = [('female', 'Female', 'women', 'For women', 'a woman flatmate'), ('male', 'Male', 'men', 'For men', 'a man flatmate')]
_SUB_PLAN, _SUB_SEEN = {}, defaultdict(list)   # parent path -> keys made; key -> [(pt, rad, first-page ids)] of pages made
def _near_sub_plan(path, near, pt, rad):
    """Which sub pages a near page gets: 5+ places for that group (7-day hold), and the first-page places must not overlap
    70%+ both ways with a sub page already made within 1 km with the same radius (the seo_check 'overlap' rule).
    Hub offices are planned first, so the bigger page keeps its sub pages."""
    if path in _SUB_PLAN: return _SUB_PLAN[path]
    keys = []
    for key, val, w, chip, who in NEAR_SUBS:
        ids = {r['id'] for _, r in [y for y in near if y[1].get('for') == val][:PER_PAGE]}
        if not PS.hold(f'{path}{key}/', len(ids) >= 5): continue
        if any(rd == rad and km(p2, pt) <= 1.0 and len(ids & s2) >= 0.7 * len(ids) and len(ids & s2) >= 0.7 * len(s2) for p2, rd, s2 in _SUB_SEEN[key]): continue
        _SUB_SEEN[key].append((pt, rad, ids)); keys.append(key)
    _SUB_PLAN[path] = keys
    return keys
def near_sub_chips(path, near, pt, rad):
    ch = ''.join(f'<a class="chip" href="{path}{key}/">{chip} <span aria-hidden="true">↗</span></a>' for key, val, w, chip, _ in NEAR_SUBS if key in _near_sub_plan(path, near, pt, rad))
    return f'<div class="chips" style="margin-top:10px">{ch}</div>' if ch else ''
def near_subs(path, name, pt, near, rad, crumb_items, idx, kind, where=None):
    """near = [(km, row)] nearest first; name goes into the app link, where (name plus place, unique) into the page text."""
    app_name, name = name, where or name
    for key, val, w, chip, who in NEAR_SUBS:
        if key not in _near_sub_plan(path, near, pt, rad): continue
        sp = f'{path}{key}/'; sub = [(d, r) for d, r in near if r.get('for') == val]; srs = [r for _, r in sub]; ss = stats_for(srs)
        h1 = f'Rooms for {w} near {name}'
        cr_, ld_ = crumbs(list(crumb_items) + [(chip, sp)])
        areas = Counter(r.get('loc') for r in srs if r.get('loc'))
        top = [a for a, _ in areas.most_common(4)]
        typ = f' A single room typically costs {money(ss["median"])} a month.' if ss['median'] else ''
        faqs = [{'id': f'near-{key}-only', 'q': f'Are these rooms only for {w}?', 'a': f'Each place says who it is for. "{chip}" means the poster asked for {who}. Ask the poster about guests and house rules before you pay anything.'}]
        if top: faqs.append({'id': f'near-{key}-areas', 'q': f'Which areas near {name} have rooms for {w}?', 'a': 'Most of these places are in ' + ', '.join(top) + '. Travel time depends on traffic.'})
        faqs.append({'id': f'near-{key}-check', 'q': 'Is the place still available?', 'a': 'Places go fast. Use Check availability on a place, or open the full search to see the newest places first.'})
        body = f'''{head(f'PG and Rooms for {w.title()} near {name} | HiFlatmate', f'Rooms, flats and PGs for {w} within {rad:g} km of {name}, Bangalore, nearest first. Rent, deposit and distance for each place.', sp, 'index,follow' if idx else 'noindex,follow', '/assets/og/bangalore.png', [ld_])}
{header()}<div class="gut">{cr_}</div>
<main class="page gut"><div class="wrap"><h1>{esc(h1)}</h1>
<p class="answer">Places within {rad:g} km of {esc(name)} that ask for {who}, nearest first.{typ}</p><p class="updated">Updated {UPDATED}</p>
<section class="sec"><div class="grid">{''.join(card(r, (name, d), eager=i < 2) for i, (d, r) in enumerate(sub[:PER_PAGE]))}</div><p><a class="more" href="{path}">All places near {esc(name)} →</a></p></section>
<section class="sec"><h2>Questions about rooms for {w} near {esc(name)}</h2>{faq_block(faqs)}</section></div></main>{footer()}'''
        write(sp, body, ('/app/?' + urllib.parse.urlencode([('near', app_name), ('lat', pt[0]), ('lng', pt[1]), ('for', val), ('src', f'seo-{kind}-{w}')]), f'See all places for {w} near {name}'))
        if idx: SITEMAP_PAGES.append((sp, lastmod(srs)))

def near_page(sl, x):
    path = nurl(sl); name = x['name']; rs = [r for _, r in x['near']]; s_ = stats_for(rs) if rs else None
    idx = x['state'] == 'index'
    pt = x['pt']; rad = x['rad']
    is_m = x['type'] == 'metro'
    label = f'{name} metro station' if is_m else name
    short = f'{name} metro' if is_m else name
    best = _best_areas(pt, rs)
    if is_m:
        t = x['tx']; line = LINE_OF(t)
        h1 = f'Rooms, PGs and flats near {name} metro station'
        title = f'Rooms for Rent and PG near {name} Metro Station, within 1.5 km | HiFlatmate'   # SEO plan step 1: search words, no count
        desc = f'{len(rs)} rooms, flats and PGs within 1.5 km of {name} metro station{" (" + line + ")" if line else ""}, Bangalore, nearest first. Rent, deposit and move-in date for each.'
        info = (f'<p class="chips" style="margin-top:6px">' + (f'<span class="chip">🚇 {esc(line)}</span>' if line else '') + (f'<span class="chip">Interchange: {esc(t["interchange"])}</span>' if t.get('interchange') else '') + '</p>')
        about = f'<section class="sec"><h2>About {esc(name)} metro station</h2><p class="prose">{esc(t["text"])}</p></section>'
        offs = sorted((km(pt, y['pt']), s2, y) for s2, y in NP.items() if y['type'] != 'metro' and y['state'] == 'index' and km(pt, y['pt']) <= 2.5)[:6]
        hubs_ = [(km(pt, NEAR[h][1]), h, {'name': NEAR[h][0][0]}) for h in NEAR_PAGES if km(pt, NEAR[h][1]) <= 2.5]
        offs = sorted(hubs_ + offs)[:8]
        extra_sec = (f'<section class="sec"><h2>Offices and colleges near {esc(name)} metro</h2><div class="tiles">' + ''.join(f'<a class="tile" href="{nurl(s2)}">{esc(y.get("where") or y["name"])}<span>{d:.1f} km</span></a>' for d, s2, y in offs) + '</div></section>') if offs else ''
        others = sorted((km(pt, y['pt']), s2, y) for s2, y in NP.items() if y['type'] == 'metro' and s2 != sl and y['state'] == 'index')[:4]
        extra_sec += (f'<section class="sec"><h2>Other metro stations nearby</h2><div class="tiles">' + ''.join(f'<a class="tile" href="{nurl(s2)}">{esc(y["name"])}<span>{d:.1f} km</span></a>' for d, s2, y in others) + '</div></section>') if others else ''
        faq_x = [{'id': 'metro-areas', 'q': f'Which areas are near {name} metro station?', 'a': 'Places listed near this station are in ' + ', '.join(f'{a}' for d, a, n in best) + '.'}] if best else []
        if line: faq_x.append({'id': 'metro-line', 'q': f'Which metro line is {name} on?', 'a': f'{name} is on the {line} of Namma Metro.' + (f' It is an interchange with {t["interchange"]}.' if t.get('interchange') else '')})
    else:
        t = OTX.get(sl) or {}
        where = x['where']
        kind_w = 'college' if x['type'] == 'college' else 'office'
        h1 = f'Rooms, PGs and flats near {where}'
        title = f'Rooms for Rent and PG near {where}, within {rad:g} km | HiFlatmate'   # SEO plan step 1: search words, no count
        desc = f'{len(rs)} rooms, flats and PGs within {rad:g} km of {where}, Bangalore, nearest first. Typical rent, best areas to live and the nearest metro.'
        mn, md, msl, mt = nearest_metro(pt)
        mline = LINE_OF(mt)
        metro_line = (f'<p class="prose">🚇 Nearest metro: ' + (f'<a href="{nurl(msl)}">{esc(mn)}</a>' if msl else esc(mn)) + (f' ({esc(mline)})' if mline else '') + f', about {md:.1f} km in a straight line.</p>')
        info = ''
        kids = CHILDREN.get(sl, [])
        about = (f'<section class="sec"><h2>About {esc(name)}</h2>' + (f'<p class="prose">{esc(t["text"])}</p>' if t.get('text') else '') + metro_line
                 + (f'<p class="prose"><b>Offices here:</b> {esc(", ".join(sorted(set(kids))))}. Places for these offices are the same as on this page.</p>' if kids else '') + '</section>')
        others = sorted((km(pt, y['pt']), s2, y) for s2, y in NP.items() if y['type'] != 'metro' and s2 != sl and y['state'] == 'index' and km(pt, y['pt']) <= 3)[:6]
        others += [(km(pt, NEAR[h][1]), h, {'name': NEAR[h][0][0]}) for h in NEAR_PAGES if km(pt, NEAR[h][1]) <= 3]
        extra_sec = (f'<section class="sec"><h2>Other offices and colleges nearby</h2><div class="tiles">' + ''.join(f'<a class="tile" href="{nurl(s2)}">{esc(y.get("where") or y["name"])}<span>{d:.1f} km</span></a>' for d, s2, y in sorted(others)[:8]) + '</div></section>') if others else ''
        faq_x = [{'id': 'office-metro', 'q': f'Which metro station is nearest to {name}?', 'a': f'{mn} metro station{" (" + mline + ")" if mline else ""} is about {md:.1f} km away in a straight line.'}]
        if best: faq_x.append({'id': 'office-areas', 'q': f'Which areas are good to live in near {name}?', 'a': 'Areas with places now, closest first: ' + ', '.join(f'{a} ({d:.1f} km)' for d, a, n in sorted(best)) + '. Travel time depends on traffic.'})
    if rs:
        rng = f' A single room in a shared flat typically costs {money(s_["median"])} a month.' if s_['median'] else (f' Rents start at {money(s_["any"])} a month.' if s_['any'] else '')
        answer = f'{len(rs)} rooms, flats and PGs are within {rad:g} km of {label}, posted in the last few weeks.{rng}'
    else:
        answer = f'No place within {rad:g} km of {label} is listed right now. New places come in every day: see the nearest areas below or search all of Bangalore.'
    crumb_items = [('Home', '/'), ('Bangalore', '/bangalore/'), ('Near offices and metro', '/bangalore/near/'), (f'Near {short}', path)]
    cr, ld = crumbs(crumb_items)
    near = x['near']
    npg = extra_pages(path, f'Rooms near {short}', f'Rooms, flats and PGs within {rad:g} km of {label}, nearest first.', f'Rooms near {short}', near, PER_PAGE,
                      lambda y, e: card(y[1], (short, y[0]), eager=e), crumb_items) if idx else 1
    if not idx:   # extra pages of a noindex page: not written (the list fits one page or is cut)
        near = near[:PER_PAGE]
    lst = (f'<section class="sec"><h2>Places nearest first</h2><div class="grid">' + ''.join(card(r, (short, d), eager=i < 2) for i, (d, r) in enumerate(near[:PER_PAGE])) + '</div>'
           + pager(path, npg, 1) + f'<p><a class="more" href="/app/?near={qs(label if is_m else name)}&lat={pt[0]}&lng={pt[1]}">Change distance or filters →</a></p></section>') if near else ''
    if not rs:   # nothing within the radius: show the nearest areas' pages instead
        best = sorted(((km(pt, area_pt(a)), a, len(BY_AREA[a])) for a in AREA_PAGES if area_pt(a)), key=lambda y: y[0])[:5]
    body = f'''{head(title, desc, path, 'index,follow' if idx else 'noindex,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>{esc(h1)}</h1>{info}
<p class="answer">{esc(answer)}</p>{near_sub_chips(path, x['near'], pt, rad) if idx and not is_m else ''}{f'<p class="prose asof">As of {UPDATED}: {esc(as_of_near(rs, rad))} <a href="/bangalore/rent-report/">Bangalore rent report</a></p>' if rs else ''}<p class="updated">Updated {UPDATED}</p>
{stat_boxes(s_, "near="+qs(label if is_m else name)+"&lat="+str(pt[0])+"&lng="+str(pt[1])) if rs else ''}
{lst}
{alert_box(f'near={qs(label if is_m else name)}&lat={pt[0]}&lng={pt[1]}', 'near ' + short) if rs else ''}
{f'<section class="sec"><h2>{"Best areas near " + esc(short) if rs else "Nearest areas with places"}</h2><div class="tiles">{_area_tiles(best)}</div><p class="note">Straight-line distances. Travel time depends on traffic.</p></section>' if best else ''}
{about}
{f'<section class="sec"><h2>Questions about rooms near {esc(short)}</h2>{faq_block(page_faqs(x["type"], rs, short, _faqs_near(short, rs, s_, faq_x), "near", x["type"], {"name": name}))}</section>' if rs else ''}
{extra_sec}
<p class="note"><a href="/bangalore/near/">All offices, colleges and metro stations</a> · <a href="/bangalore/rent-report/">Bangalore rent report</a></p>
</div></main>{footer()}'''
    write(path, body, ('/app/?' + urllib.parse.urlencode([('near', label if is_m else name), ('lat', pt[0]), ('lng', pt[1]), ('src', 'seo-' + x['type'])]), f'See all places near {short}') if rs else None)   # 30 Nov 2026: app button
    if idx: SITEMAP_PAGES.append((path, lastmod(rs)))
    if idx and not is_m: near_subs(path, name, pt, x['near'], rad, crumb_items, True, x['type'], x['where'])

def hub_offices_here(sl):
    kids = CHILDREN.get(sl, [])
    return f'<p class="prose" style="margin-top:12px"><b>Offices here:</b> {esc(", ".join(sorted(set(kids))))}.</p>' if kids else ''

def near_index():
    path = '/bangalore/near/'
    cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), ('Near offices and metro', path)])
    def tiles(items): return '<div class="tiles">' + ''.join(f'<a class="tile" href="{nurl(sl)}">{esc(n)}</a>' for sl, n, c in items) + '</div>'   # 30 Nov 2026: no place counts
    ms = sorted(((sl, x['name'], len(x['near'])) for sl, x in NP.items() if x['type'] == 'metro' and x['state'] == 'index'), key=lambda y: y[1])
    hubs_ = [(sl, NEAR[sl][0][0], len(NEAR[sl][2])) for sl in sorted(NEAR_PAGES)]
    offs = sorted(((sl, x['where'], len(x['near'])) for sl, x in NP.items() if x['type'] == 'office' and x['state'] == 'index'), key=lambda y: y[1].lower())
    cols = sorted(((sl, x['name'], len(x['near'])) for sl, x in NP.items() if x['type'] == 'college' and x['state'] == 'index'), key=lambda y: y[1].lower())
    n = len(ms) + len(hubs_) + len(offs) + len(cols)
    body = f'''{head('Rooms near Offices, Colleges and Metro Stations in Bangalore | HiFlatmate', f'Rooms, flats and PGs near offices, tech parks, colleges and Namma Metro stations in Bangalore. Each page lists live places nearest first, with typical rent.', path, 'index,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Rooms near offices, colleges and metro stations</h1>
<p class="answer">Pick your office, college or metro station. Each page lists the live rooms, flats and PGs around it, nearest first, with the typical rent and the best areas to live.</p><p class="updated">Updated {UPDATED}</p>
<section class="sec"><h2>Tech parks</h2>{tiles(hubs_)}</section>
{f'<section class="sec"><h2>Namma Metro stations</h2>{tiles(ms)}</section>' if ms else ''}
{f'<section class="sec"><h2>Offices</h2>{tiles(offs)}</section>' if offs else ''}
{f'<section class="sec"><h2>Colleges</h2>{tiles(cols)}</section>' if cols else ''}
</div></main>{footer()}'''
    write(path, body); SITEMAP_PAGES.append((path, lastmod(LIVE)))

def rent_report():
    path = '/bangalore/rent-report/'
    cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), ('Rent report', path)])
    med = lambda v: int(round(st.median(v), -2)) if v else None
    rows_ = []
    for a in sorted(BY_AREA, key=lambda a: -len(BY_AREA[a])):
        rs = BY_AREA[a]
        if len(rs) < 3: continue
        rooms = [r['rent'] for r in rs if r['kind'] == 'Room in shared flat' and r.get('rent')]
        deps = [r['depositAmt'] for r in rs if r['kind'] == 'Room in shared flat' and r.get('depositAmt')]
        rows_.append((a, len(rs), len(rooms), med(rooms) if len(rooms) >= 3 else None, med(deps) if len(deps) >= 3 else None, sum(r.get('for') == 'Female' for r in rs)))
    allroom = [r['rent'] for r in LIVE if r['kind'] == 'Room in shared flat' and r.get('rent')]
    alldep = [r['depositAmt'] for r in LIVE if r['kind'] == 'Room in shared flat' and r.get('depositAmt')]
    flats = defaultdict(list)
    for r in LIVE:
        if r['kind'] == 'Whole flat for rent' and r.get('rent') and r.get('bhk'): flats[r['bhk']].append(r['rent'])
    pg = [r['rent'] for r in LIVE if r['kind'] == 'PG / co-living' and r.get('rent')]
    city = [('Single room in a shared flat', len(allroom), med(allroom)), ('Deposit for a single room', len(alldep), med(alldep))]
    city += [(f'Whole {b} flat', len(v), med(v)) for b, v in sorted(flats.items()) if len(v) >= 3]
    if len(pg) >= 3: city.append(('PG or co-living bed or room', len(pg), med(pg)))
    td = lambda v: money(v) if v else '<span class="muted">too few</span>'
    table = ('<div class="tablew"><table class="rtable"><caption>Live places by area, ' + UPDATED + '</caption><thead><tr><th scope="col">Area</th><th scope="col">Places now</th><th scope="col">Single-room rent (median)</th><th scope="col">Deposit (median)</th><th scope="col">For women</th></tr></thead><tbody>'
             + ''.join(f'<tr><th scope="row">' + (f'<a href="/bangalore/{AREA[a]}/">{esc(a)}</a>' if a in AREA_PAGES else esc(a)) + f'</th><td>{n}</td><td>{td(m_)}' + (f' <small>({nr})</small>' if m_ else '') + f'</td><td>{td(dp)}</td><td>{w}</td></tr>' for a, n, nr, m_, dp, w in rows_)
             + '</tbody></table></div>')
    ctab = ('<div class="tablew"><table class="rtable"><thead><tr><th scope="col">Type</th><th scope="col">Places with a rent</th><th scope="col">Median a month</th></tr></thead><tbody>'
            + ''.join(f'<tr><th scope="row">{esc(k)}</th><td>{n}</td><td>{td(m_)}</td></tr>' for k, n, m_ in city) + '</tbody></table></div>')
    top = sorted((x for x in rows_ if x[3]), key=lambda x: x[3])
    summ = (f'The median rent for a single room in a shared flat in Bangalore is {money(med(allroom))} a month, from {len(allroom)} live posts. '
            + (f'Of the areas with enough posts, {top[0][0]} is the lowest ({money(top[0][3])}) and {top[-1][0]} the highest ({money(top[-1][3])}). ' if len(top) >= 2 else '')
            + (f'The median deposit for a single room is {money(med(alldep))}.' if alldep else ''))
    ds = {'@context': 'https://schema.org', '@type': 'Dataset', 'name': 'Bangalore rent report: single-room rent, deposit and supply by area',
          'description': 'Median monthly rent for a single room in a shared flat, median deposit and the number of live places per area in Bangalore, from live HiFlatmate posts of the last 30 days.',
          'url': SITE + path, 'dateModified': TODAY.isoformat(), 'temporalCoverage': f'{(TODAY - dt.timedelta(days=30)).isoformat()}/{TODAY.isoformat()}',
          'spatialCoverage': {'@type': 'Place', 'name': 'Bangalore, Karnataka, India'}, 'creator': {'@type': 'Organization', 'name': 'HiFlatmate', 'url': SITE + '/'},
          'isAccessibleForFree': True, 'license': SITE + '/terms/',
          'variableMeasured': ['Median single-room rent (INR per month)', 'Median deposit (INR)', 'Number of live places']}
    body = f'''{head(f'Bangalore Rent Report, {NOW.strftime("%B %Y")}: Single-Room Rent by Area | HiFlatmate', f'Median single-room rent, deposit and live supply in {len(rows_)} Bangalore areas, from live posts. Method and date stated. Updated {UPDATED}.', path, 'index,follow', og_image('rent-report', f'Bangalore rent report, {NOW.strftime("%B %Y")}', f'Typical single room {money(med(allroom))} a month · {len(rows_)} areas'), [ld, ds])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Bangalore rent report: rooms and flats by area</h1>
<p class="answer">{esc(summ)}</p><p class="updated">Data date: {UPDATED}. Rebuilt every time the site updates.</p>
<section class="sec"><h2>Bangalore at a glance</h2>{ctab}</section>
<section class="sec"><h2>Rent and supply by area</h2>{table}</section>
<section class="sec"><h2>How we count</h2><div class="prose">
<p>We use every live place on HiFlatmate: rooms, whole flats and PGs posted in the last few weeks that are still open. A repost or the same flat posted by two people counts once. Posts that look like broker posts are left out.</p>
<p>The median is the middle value: half of the places cost less, half cost more. We show a median only when an area has at least 3 values. The number in brackets is the number of single-room rents behind the median.</p>
<p>Rent is the monthly amount in the post. Maintenance, electricity and food are usually extra. Deposits are for single rooms only. Small areas and new areas change fast, so check the date above.</p>
</div></section>
{static_faqs(path)}
<p class="note"><a href="/bangalore/">All places in Bangalore</a> · <a href="/bangalore/near/">Rooms near offices and metro</a></p>
</div></main>{footer()}'''
    write(path, body); SITEMAP_PAGES.append((path, lastmod(LIVE)))

# ---------- share images (1200x630) for guides and the rent report, made with og.py's card(); the file name holds a hash of the text ----------
def og_image(key, title, line):
    try:
        import og as _og
        h_ = hashlib.sha1((title + '|' + line).encode()).hexdigest()[:8]
        rel = f'/assets/og/{key}-{h_}.png'
        if not os.path.exists(HERE + rel): _og.card(HERE + rel, title, line)
        return rel
    except Exception as e:
        print('og image not made:', key, e); return '/assets/og/bangalore.png'

# ---------- guides (content/guides/*.md, written by another session; only "approved" ones are published) ----------
GDIR = os.environ.get('HF_GUIDES_DIR') or f'{HERE}/content/guides'   # the env var is for tests only
def _fm(txt):
    meta, body_ = {}, txt
    m_ = re.match(r'^---\s*\n(.*?)\n---\s*\n?(.*)$', txt, re.S)
    if m_:
        body_ = m_.group(2); key = None
        for line in m_.group(1).splitlines():
            if re.match(r'^\s+-\s+', line) and key:
                meta.setdefault(key, []); meta[key] = (meta[key] if isinstance(meta[key], list) else [meta[key]]) + [line.strip()[1:].strip().strip('"\'')]
                continue
            k, _, v = line.partition(':')
            if not _: continue
            key = k.strip(); v = v.strip()
            if v.startswith('[') and v.endswith(']'): meta[key] = [x.strip().strip('"\'') for x in v[1:-1].split(',') if x.strip()]
            else: meta[key] = v.strip('"\'') if v else []
    return meta, body_
def _inline(t):
    t = esc(t)
    t = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', lambda m_: f'<a href="{m_.group(2)}"' + (' rel="noopener" target="_blank"' if m_.group(2).startswith('http') and 'hiflatmate.com' not in m_.group(2) else '') + f'>{m_.group(1)}</a>', t)
    t = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', t); t = re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)', r'<i>\1</i>', t)
    return re.sub(r'`([^`]+)`', r'<code>\1</code>', t)
def md_html(md):
    out, para, lst, tbl = [], [], None, []
    def flush():
        nonlocal para, lst, tbl
        if para: out.append('<p>' + _inline(' '.join(para)) + '</p>'); para = []
        if lst: out.append(f'<{lst[0]}>' + ''.join(f'<li>{_inline(x)}</li>' for x in lst[1]) + f'</{lst[0]}>'); lst = None
        if tbl:
            rows = [[c.strip() for c in r.strip().strip('|').split('|')] for r in tbl if not re.match(r'^\s*\|?\s*:?-{2,}', r)]
            if rows: out.append('<div class="tablew"><table class="rtable"><thead><tr>' + ''.join(f'<th scope="col">{_inline(c)}</th>' for c in rows[0]) + '</tr></thead><tbody>'
                                + ''.join('<tr>' + ''.join(f'<td>{_inline(c)}</td>' for c in r) + '</tr>' for r in rows[1:]) + '</tbody></table></div>')
            tbl = []
    for line in md.splitlines():
        s_ = line.rstrip()
        if not s_.strip(): flush(); continue
        if re.match(r'^\s*(?:-{3,}|\*{3,}|_{3,})\s*$', s_): flush(); out.append('<hr>'); continue   # a rule line (the agreement template)
        h = re.match(r'^(#{1,4})\s+(.*)$', s_)
        if h:
            flush(); lvl = max(2, len(h.group(1)))   # the page title is the only h1
            out.append(f'<h{lvl} id="{slug(h.group(2))}">{_inline(h.group(2))}</h{lvl}>'); continue
        if s_.lstrip().startswith('|'): para and flush(); tbl.append(s_); continue
        li = re.match(r'^\s*(?:([-*+])|(\d+)[.)])\s+(.*)$', s_)
        if li:
            tag = 'ol' if li.group(2) else 'ul'
            if para or (lst and lst[0] != tag): flush()
            if not lst: lst = (tag, [])
            lst[1].append(li.group(3)); continue
        if s_.startswith('>'): flush(); out.append('<blockquote><p>' + _inline(s_.lstrip('> ')) + '</p></blockquote>'); continue
        if lst and line.startswith('  '): lst[1][-1] += ' ' + s_.strip(); continue
        if lst: flush()
        para.append(s_.strip())
    flush()
    return '\n'.join(out)
def guide_list():
    idx = _j(f'{GDIR}/index.json', None)
    if idx is None: return []
    items = idx.get('guides', idx.get('items', idx)) if isinstance(idx, dict) else idx
    if isinstance(items, dict): items = [dict(v, slug=k) if isinstance(v, dict) else {'slug': k, 'status': v} for k, v in items.items()]
    out = []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict) or str(it.get('status', '')).lower() != 'approved': continue
        sl = slug(it.get('slug') or os.path.splitext(os.path.basename(it.get('file') or ''))[0])
        fp = os.path.join(GDIR, it.get('file') or f'{sl}.md')
        if not sl or not os.path.exists(fp): continue
        meta, md = _fm(open(fp).read())
        if not meta.get('title'): continue
        md = re.sub(r'^\s*#\s+' + re.escape(meta['title'].strip()) + r'\s*\n', '', md, count=1, flags=re.I)   # the page h1 already shows the title
        meta['_md_links'] = md
        meta['_attach'] = [a_ for a_ in (it.get('attachments') or []) if isinstance(a_, str) and re.fullmatch(r'[\w.-]+\.(?:docx|pdf|xlsx)', a_) and os.path.exists(os.path.join(GDIR, a_))]
        out.append((sl, meta, md))
    return out
GUIDES = guide_list()
def guides_for_area(a):
    al = {a.lower(), ALSO.get(a, a).lower()}
    return [(sl, m_) for sl, m_, md in GUIDES if any(x.lower() in al for x in (m_.get('areas') if isinstance(m_.get('areas'), list) else [m_.get('areas') or ''])) or any(x in (m_.get('title', '') + ' ' + str(m_.get('description', ''))).lower() for x in al)]
DATE_RE = re.compile(r'\b(\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* 20\d\d)\b')
def _live_line(h, md, upd_h):
    """a guide that quotes our live numbers gets one line under its first section with a rupee figure (the text stays as the owner approved it)"""
    if not re.search(r'our data|live posts|live places', md, re.I): return h
    para = next((b for b in re.split(r'\n\s*\n', md) if re.search(r'our data|live posts|live places', b, re.I)), '')
    dm = DATE_RE.search(para) or next((x for x in DATE_RE.finditer(md) if x.group(1).endswith(str(TODAY.year))), None)
    when = dm.group(1) if dm else upd_h   # the date next to our numbers, else a date of this year in the guide, else its own date
    line = f'<p class="note livenum">Numbers in this guide are from {esc(when)}. This month\'s numbers: <a href="/bangalore/rent-report/">Bangalore rent report</a></p>'
    parts = re.split(r'(?=<h2)', h)
    for i, p_ in enumerate(parts):
        if '₹' in p_:
            parts[i] = p_ + line
            return ''.join(parts)
    return h
def _guide_extras(sl, m_):
    out = ''
    for a_ in m_.get('_attach') or []:
        os.makedirs(f'{HERE}/guides/{sl}', exist_ok=True); shutil.copyfile(os.path.join(GDIR, a_), f'{HERE}/guides/{sl}/{a_}')
        if m_.get('_md_links', '').count(a_): continue   # the guide links the file itself
        out += f'<p><a class="btn" href="/guides/{sl}/{a_}" download>Download the editable file ({a_.rsplit(".", 1)[1].upper()})</a></p>'
    src = [u for u in (m_.get('sources') if isinstance(m_.get('sources'), list) else []) if str(u).startswith('http')]
    if src: out += '<h2 id="sources">Sources</h2><ol class="srcs">' + ''.join(f'<li><a href="{esc(u)}" rel="noopener nofollow" target="_blank">{esc(urllib.parse.urlparse(u).netloc.replace("www.", ""))}</a></li>' for u in src) + '</ol>'
    return out
def write_guides():
    shutil.rmtree(f'{HERE}/guides', ignore_errors=True)
    if not GUIDES: return
    org_ = {'@type': 'Organization', 'name': 'HiFlatmate', 'url': SITE + '/'}
    for sl, m_, md in GUIDES:
        path = f'/guides/{sl}/'
        cr, ld = crumbs([('Home', '/'), ('Guides', '/guides/'), (m_['title'], path)])
        upd = min(str(m_.get('updated') or TODAY.isoformat())[:10], TODAY.isoformat())   # never a future date
        au = m_.get('author') or 'HiFlatmate'
        art = {'@context': 'https://schema.org', '@type': 'Article', 'headline': m_['title'][:110], 'description': m_.get('description') or '', 'dateModified': upd,
               'datePublished': str(m_.get('published') or upd)[:10], 'author': ({'@type': 'Organization', 'name': 'HiFlatmate', 'url': SITE + '/'} if str(au).strip().lower() in ('hiflatmate', 'hiflatmate team', 'the hiflatmate team')
                          else {'@type': 'Person', 'name': str(au).split(',')[0].strip(), **({'jobTitle': str(au).split(',', 1)[1].strip().split(' of ')[0].strip().capitalize()} if ',' in str(au) else {}),
                                **({'worksFor': org_} if 'hiflatmate' in str(au).lower() else {})}),
               'publisher': org_, 'mainEntityOfPage': SITE + path, 'inLanguage': 'en-IN'}
        try: upd_h = dt.date.fromisoformat(upd).strftime('%-d %b %Y')
        except Exception: upd_h = upd
        write(path, f'''{head(m_['title'] + ' | HiFlatmate', m_.get('description') or m_['title'], path, 'index,follow', og_image('guide-' + sl, re.sub(r'\s*\(.*?\)\s*$', '', m_['title']), 'Guide · HiFlatmate Bangalore'), [ld, art])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><article class="wrap"><h1>{esc(m_['title'])}</h1><p class="updated">By {esc(au)} · Updated {esc(upd_h)}</p>
<div class="prose guide">{_live_line(md_html(md), md, upd_h)}{_guide_extras(sl, m_)}</div>
<p class="note"><a href="/guides/">All guides</a> · <a href="/bangalore/">Rooms and flats in Bangalore</a> · <a href="/bangalore/rent-report/">Rent report</a></p></article></main>{footer()}''')
        PS.date[path] = upd   # a guide's date is its own "updated" field (a person edits it when the text changes)
        SITEMAP_PAGES.append((path, upd))
    cr, ld = crumbs([('Home', '/'), ('Guides', '/guides/')])
    write('/guides/', f'''{head('Guides to Renting a Room in Bangalore | HiFlatmate', f'{len(GUIDES)} guides on finding a room, flat or flatmate in Bangalore: areas, rent, deposits and safety.', '/guides/', 'index,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Guides to renting in Bangalore</h1>
<ul class="glist">{''.join(f'<li><a href="/guides/{sl}/"><b>{esc(m_["title"])}</b></a><span>{esc(m_.get("description") or "")}</span></li>' for sl, m_, md in GUIDES)}</ul>{static_faqs('/guides/')}</div></main>{footer()}''')
    PS.date['/guides/'] = max(min(str(m_.get('updated') or TODAY.isoformat())[:10], TODAY.isoformat()) for _, m_, _ in GUIDES)
    SITEMAP_PAGES.append(('/guides/', PS.date['/guides/']))

# ---------- brand links for the Organization JSON-LD ----------
BRAND = _j(f'{HERE}/content/brand.json', {})
SAME_AS = [u for u in (BRAND.get('sameAs') or (BRAND.get('organization') or {}).get('sameAs') or []) if isinstance(u, str) and u.startswith('https://')]

# ---------- IndexNow key (public by design) and near redirects for Caddy ----------
_kf = f'{SEO_DIR}/indexnow_key.txt'
if not os.path.exists(_kf): open(_kf, 'w').write(_secrets.token_hex(16))
INDEXNOW_KEY = open(_kf).read().strip()

def write_text_queue():
    """content/seo/text_queue.json: pages that pass their data rules but have no checked text yet, so they stay noindex.
    The monthly Claude task drafts texts for these; a person approves; then the text goes into the file named in "put"."""
    q = []
    for c in cands:
        if c['state'] == 'notext':
            q.append({'type': c['group'], 'path': nurl(c['slug']), 'slug': c['slug'], 'name': c['n'], 'label': c['label'], 'lat': c['pt'][0], 'lng': c['pt'][1],
                      'area': area_of(c['pt']), 'places': len(c['near']), 'demand': c['dem'], 'offices_here': CHILDREN.get(c['slug'], []),
                      'put': 'content/seo/office_texts.json {slug: {name, text, sources}}'})
    for m in METRO_ALL:
        t = MTX.get(m['name'])
        n = len(near_list((m['lat'], m['lng']), 1.5))
        if n >= METRO_MIN and not (t and t.get('status') == 'open' and t.get('text')):
            q.append({'type': 'metro', 'path': nurl(slug(m['name']) + '-metro'), 'name': m['name'], 'lat': m['lat'], 'lng': m['lng'], 'places': n,
                      'put': 'content/seo/metro_texts.json {name: {line, lines, interchange, opened, status, road, nearby, text, sources}}'})
    for a in sorted(AREA_PAGES):
        if not (TX['areas'].get(a) or {}).get('guide'):
            q.append({'type': 'area', 'path': f'/bangalore/{AREA[a]}/', 'name': a, 'places': len(BY_AREA[a]),
                      'put': 'content/area_texts.json areas.{name}: {guide, commute, faqs}'})
    json.dump({'built': NOW.strftime('%Y-%m-%d %H:%M IST'), 'rule': 'each page here passes its data rule but has no checked text, so it is noindex',
               'items': q}, open(f'{SEO_DIR}/text_queue.json', 'w'), indent=1, ensure_ascii=False)
def seo_write():
    for sl, x in NP.items(): near_page(sl, x)
    near_index(); rent_report(); write_guides(); question_pages(); questions_page()
    open(f'{HERE}/{INDEXNOW_KEY}.txt', 'w').write(INDEXNOW_KEY)
    lines = ['# made by build_site.py (seo_layer.py): offices folded into a parent near page. Do not edit by hand.']
    for c in sorted(cands, key=lambda c: c['slug']):
        if c['state'] == 'child':
            lines += [f'redir /bangalore/near/{c["slug"]}/ /bangalore/near/{c["parent"]}/ 301', f'redir /bangalore/near/{c["slug"]} /bangalore/near/{c["parent"]}/ 301']
    open(f'{HERE}/server/near_redirects.caddy', 'w').write('\n'.join(lines) + '\n')
    write_text_queue()
    # office campus and brand names that are also a listing's society text (seo_check "society"): business addresses,
    # not a listing's private society. 30 Nov 2026: a hand edit of the server file was lost at the next deploy, so they live here.
    allow_extra = {'Bhartiya City', 'Bharatiya City', 'Brigade Metropolis', 'Colive'}
    json.dump(sorted({o['label'] for o in RESEARCH if o.get('label')} | allow_extra), open(f'{HERE}/server/seo_allow.json', 'w'), ensure_ascii=False)   # for hfapi/seo_check.py
    st_ = Counter((x['type'], x['state']) for x in NP.values())
    print('seo layer 2:', dict(st_), '| folded', sum(1 for c in cands if c['state'] == 'child'), '| guides', len(GUIDES), '| sameAs', len(SAME_AS))

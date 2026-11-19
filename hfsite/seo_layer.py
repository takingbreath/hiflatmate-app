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
    t = lambda sl, x: f'<a class="tile" href="{nurl(sl)}">{esc((x.get("where") or x["name"]))}<span>{len(x["near"])}</span></a>'
    out = ''
    if ms: out += '<section class="sec"><h2>Near a metro station</h2><div class="tiles">' + ''.join(t(*y) for y in ms) + '</div></section>'
    if offs: out += ('<section class="sec"><h2>More offices and tech parks</h2><div class="tiles">' + ''.join(t(*y) for y in offs[:24]) + '</div>'
                     f'<p><a class="more" href="/bangalore/near/">All {sum(1 for x in NP.values() if x["state"] == "index") + len(NEAR_PAGES)} offices, colleges and metro stations →</a></p></section>')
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
    jump = ''.join(f'<a class="chip" href="#{idp}-{n}">{esc(lab(n))} <span>{len(grp[n])}</span></a>' for n in sorted(grp))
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
# ---------- one page per question (content/questions/<slug>.md, written by the questions session; owner yes 20 Nov) ----------
QDIR = os.environ.get('HF_QUESTIONS_DIR') or f'{HERE}/content/questions'   # the env var is for tests only
KIND_Q = {'room': 'Room in shared flat', 'flat': 'Whole flat for rent', 'pg': 'PG / co-living'}
def _num_(v):
    try: return int(str(v).replace(',', '').replace('₹', '').strip())
    except Exception: return None
def question_list():
    out = []
    if not os.path.isdir(QDIR): return out
    for fn in sorted(os.listdir(QDIR)):
        if not fn.endswith('.md'): continue
        sl = fn[:-3]
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', sl): print('questions: bad file name', fn); continue
        meta, md = _fm(open(os.path.join(QDIR, fn)).read())
        if str(meta.get('status', '')).lower() != 'ready' or not meta.get('q'): continue
        out.append((sl, meta, md))
    return out
QUESTIONS = []   # filled in question_pages(): the front-matter reader (_fm) is defined further down
Q_BUILT = {}   # slug -> (q, indexable, updated)
def q_places(m_):
    """the question's listing filter: (places nearest/newest first as (km or None, row), place name, app query, near point)"""
    pt = None; place = 'Bangalore'; qs_ = []
    if m_.get('near') and (m_['near'] in NP or m_['near'] in NEAR):
        x = NP.get(m_['near'])
        if x: pt, items, place = x['pt'], list(x['near']), (x['name'] + ' metro' if x['type'] == 'metro' else x['name'])
        else: h_, pt, near_ = NEAR[m_['near']]; items, place = list(near_), h_[0]
        qs_.append(f'near={qs(place)}&lat={pt[0]}&lng={pt[1]}')
    elif m_.get('area'):
        items = [(None, r) for r in LIVE if r.get('loc') == m_['area']]; place = m_['area']; qs_.append(f'area={qs(place)}')
    else:
        items = [(None, r) for r in LIVE]
    f_ = m_.get('for') if m_.get('for') in ('Female', 'Male') else None
    k_ = KIND_Q.get(str(m_.get('kind') or '').lower())
    mx, mn = _num_(m_.get('max_rent')), _num_(m_.get('min_rent'))
    if f_: items = [x for x in items if x[1].get('for') == f_]; qs_.append(f'for={f_}')
    if k_: items = [x for x in items if x[1]['kind'] == k_]; qs_.append('kind=' + str(m_['kind']).lower())
    if mx: items = [x for x in items if x[1].get('rent') and x[1]['rent'] <= mx]; qs_.append(f'max={mx}')
    if mn: items = [x for x in items if x[1].get('rent') and x[1]['rent'] >= mn]
    return items, place, '&'.join(qs_), pt
def _fill_blocks(md, m, extra):
    """placeholders per block: a block with a placeholder that has no value is left out"""
    out = []
    for blk in re.split(r'\n\s*\n', md):
        b2 = _fq._fill(blk, m, money, extra) if _fq else blk
        if re.search(r'\{\w+\}', b2): continue
        out.append(b2)
    return '\n\n'.join(out)
def question_pages():
    QUESTIONS[:] = question_list()
    org_ = {'@type': 'Organization', 'name': 'HiFlatmate', 'url': SITE + '/'}
    for sl, m_, md in QUESTIONS:
        path = f'/bangalore/questions/{sl}/'
        items, place, appq, pt = q_places(m_)
        rs = [r for _, r in items]
        m = _fq.metrics(rs, LIVE, TODAY, UPDATED, None) if _fq and rs else {}
        nearq = bool(m_.get('near'))
        extra = {'place': place, 'updated': UPDATED, 'at_place': ('near ' if nearq else 'in ') + place, 'At_place': ('Near ' if nearq else 'In ') + place}
        md2 = _fill_blocks(md, m, extra)
        md2 = re.sub(r'^\s*#\s+' + re.escape(str(m_['q']).strip()) + r'\s*\n', '', md2, count=1, flags=re.I)
        paras = [b for b in re.split(r'\n\s*\n', md2.strip()) if b.strip()]
        lead = paras[0] if paras and not paras[0].lstrip().startswith(('#', '|', '-', '1.')) else ''
        rest = '\n\n'.join(paras[1:] if lead else paras)
        box = ''
        rid = m_.get('rule')
        rule = next((r for r in ((FAQ.get('rules') or {}).get('rules') or []) if r.get('id') == rid), None) if rid and _fq else None
        if rule and m and _fq._ok(rule.get('needs'), m):
            a = _fq._fill(rule['a'], m, money, extra)
            for p_ in rule.get('parts', []):
                if _fq._ok(p_.get('needs'), m): a += ' ' + _fq._fill(p_['a'], m, money, extra)
            if not re.search(r'\{\w+\}', a):
                box = f'<section class="sec numbers"><h2>In numbers, today</h2><p class="prose">{esc(a)}</p></section>'
        words = len(re.sub(r'<[^>]+>', ' ', md_html(md2) + box).split())
        filtered = bool(appq) or bool(m_.get('for') or m_.get('kind') or m_.get('max_rent') or m_.get('min_rent'))
        idx = words >= 120 and (rs or not filtered)
        upd = min(str(m_.get('updated') or TODAY.isoformat())[:10], TODAY.isoformat())
        Q_BUILT[sl] = (str(m_['q']), idx, upd)
        cards = ''.join(card(r, (place, d) if d is not None else None, eager=False) for d, r in items[:9])
        app = '/app/?' + appq if appq else '/app/'
        lst = (f'<section class="sec"><h2>Places that match, now</h2><div class="grid">{cards}</div>'
               f'<p><a class="more" href="{esc(app)}">See all {len(rs)} {"place" if len(rs) == 1 else "places"} with this filter →</a></p></section>') if rs else \
              f'<section class="sec"><h2>Places that match, now</h2><p class="prose">No live place matches this right now. New places come in every day.</p></section>'
        alert_app = app + ('&' if '?' in app else '?') + 'alert=1'
        alert = (f'<section class="sec alertbox"><h2>Get new places by email</h2><p class="prose">We email you once a day when a new place matches'
                 f'{(" " + esc(place)) if place != "Bangalore" else ""}. Free, and you can stop it with one click.</p>'
                 f'<a class="btn pri" href="/login/?next={qs(alert_app)}" data-alert="{esc(alert_app)}">🔔 Email me new places</a></section>')
        built_q = {s2 for s2, _, _ in QUESTIONS}
        rel = [x for x in (m_.get('related') if isinstance(m_.get('related'), list) else []) if x in built_q and x != sl][:5]
        rel_html = ('<section class="sec"><h2>Related questions</h2><ul class="qlinks">' + ''.join(f'<li><a href="/bangalore/questions/{x}/">{esc(next((q2 for s2, mm, _ in QUESTIONS if s2 == x for q2 in [mm["q"]]), x))}</a></li>' for x in rel) + '</ul></section>') if rel else ''
        lk = [x for x in (m_.get('links') if isinstance(m_.get('links'), list) else []) if str(x).startswith('/')]
        lk_html = ('<section class="sec"><h2>Read next</h2><ul class="qlinks">' + ''.join(f'<li><a href="{esc(x)}">{esc(_link_name(x))}</a></li>' for x in lk) + '</ul></section>') if lk else ''
        src = [u for u in (m_.get('sources') if isinstance(m_.get('sources'), list) else []) if str(u).startswith('http')]
        src_html = ('<h2 id="sources">Sources</h2><ol class="srcs">' + ''.join(f'<li><a href="{esc(u)}" rel="noopener nofollow" target="_blank">{esc(urllib.parse.urlparse(u).netloc.replace("www.", ""))}</a></li>' for u in src) + '</ol>') if src else ''
        au = m_.get('author') or 'HiFlatmate'
        cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), ('Questions', '/bangalore/questions/'), (str(m_['q']), path)])
        art = {'@context': 'https://schema.org', '@type': 'Article', 'headline': str(m_['q'])[:110], 'description': m_.get('description') or '', 'dateModified': upd,
               'author': ({'@type': 'Organization', 'name': 'HiFlatmate', 'url': SITE + '/'} if str(au).strip().lower() in ('hiflatmate', 'hiflatmate team')
                          else {'@type': 'Person', 'name': str(au).split(',')[0].strip(), **({'worksFor': org_} if 'hiflatmate' in str(au).lower() else {})}),
               'publisher': org_, 'mainEntityOfPage': SITE + path, 'inLanguage': 'en-IN'}
        title = (m_.get('title') or str(m_['q']))[:70] + ' | HiFlatmate'
        desc = m_.get('description') or re.sub(r'\s+', ' ', re.sub(r'[*_`\[\]]|\(.*?\)', '', lead))[:155]
        write(path, f'''{head(title, desc, path, 'index,follow' if idx else 'noindex,follow', '/assets/og/bangalore.png', [ld, art])}
{header()}<div class="gut">{cr}</div>
<main class="page gut" data-question="{sl}"><article class="wrap"><h1>{esc(m_['q'])}</h1>
{('<div class="answer">' + md_html(lead) + '</div>') if lead else ''}<p class="updated">By {esc(str(au).split(',')[0])} · Updated {UPDATED}</p>
{box}
<div class="prose guide">{md_html(rest)}</div>
{lst}
{alert}
{rel_html}{lk_html}
<div class="prose guide">{src_html}</div>
<p class="note"><a href="/bangalore/questions/">All questions</a> · <a href="/bangalore/">All places in Bangalore</a> · <a href="/bangalore/rent-report/">Rent report</a></p>
</article></main>{footer()}''')
        if idx: SITEMAP_PAGES.append((path, lastmod(rs) if rs else TODAY.isoformat()))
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
{('<section class="sec"><h2>Questions with their own page</h2><ul class="glist">' + ''.join(f'<li><a href="/bangalore/questions/{s2}/"><b>{esc(q2)}</b></a></li>' for s2, (q2, i2, u2) in sorted(Q_BUILT.items(), key=lambda y: (y[1][2], y[0]), reverse=True)) + '</ul></section>') if Q_BUILT else ''}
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
    out.append({'id': 'near-count', 'q': f'How many rooms and PGs are near {name}?', 'a': f'{len(rs)} places are listed now: ' + ', '.join(f'{n} {k.lower()}{"s" if n > 1 else ""}' for k, n in kinds.most_common()) + f'. All were posted in the last 30 days. Updated {UPDATED}.'})
    rooms = sorted(r['rent'] for r in rs if r['kind'] == 'Room in shared flat' and r.get('rent'))
    if len(rooms) >= 2: out.append({'id': 'near-room-rent', 'q': f'How much does a room near {name} cost?', 'a': f'Single rooms in shared flats near {name} cost {money(rooms[0])} to {money(rooms[-1])} a month now. The typical rent is {money(s_["median"])}.'})
    deps = sorted(r['depositAmt'] for r in rs if r.get('depositAmt'))
    if len(deps) >= 2: out.append({'id': 'near-deposit', 'q': f'How much deposit do I pay near {name}?', 'a': f'Deposits in these posts go from {money(deps[0])} to {money(deps[-1])}. The typical deposit is {money(s_["dep"])}.'})
    w = s_['women']
    out.append({'id': 'near-women', 'q': f'Are there rooms for women near {name}?', 'a': f'Yes. {w} of the {len(rs)} places ask for a woman flatmate.' if w else 'No place here asks only for women right now. Many places welcome anyone.'})
    return out + extra

def _best_areas(pt, rs):
    areas = Counter(r.get('loc') for r in rs if r.get('loc'))
    return sorted(((km(pt, area_pt(a)) if area_pt(a) else 9, a, n) for a, n in areas.items()), key=lambda x: (x[0] > 3.5, -x[2], x[0]))[:5]
def _area_tiles(best):
    return ''.join((f'<a class="tile col" href="/bangalore/{AREA[a]}/">' if a in AREA_PAGES else '<div class="tile col">') + f'<b>{esc(a)}</b><small>{d:.1f} km away · {n} {"place" if n == 1 else "places"}</small>' + ('</a>' if a in AREA_PAGES else '</div>') for d, a, n in best)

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
        title = f'PG and Rooms near {name} Metro Station: {len(rs)} places within 1.5 km | HiFlatmate'
        desc = f'{len(rs)} rooms, flats and PGs within 1.5 km of {name} metro station{" (" + line + ")" if line else ""}, Bangalore, nearest first. Rent, deposit and move-in date for each.'
        info = (f'<p class="chips" style="margin-top:6px">' + (f'<span class="chip">🚇 {esc(line)}</span>' if line else '') + (f'<span class="chip">Interchange: {esc(t["interchange"])}</span>' if t.get('interchange') else '') + '</p>')
        about = f'<section class="sec"><h2>About {esc(name)} metro station</h2><p class="prose">{esc(t["text"])}</p></section>'
        offs = sorted((km(pt, y['pt']), s2, y) for s2, y in NP.items() if y['type'] != 'metro' and y['state'] == 'index' and km(pt, y['pt']) <= 2.5)[:6]
        hubs_ = [(km(pt, NEAR[h][1]), h, {'name': NEAR[h][0][0]}) for h in NEAR_PAGES if km(pt, NEAR[h][1]) <= 2.5]
        offs = sorted(hubs_ + offs)[:8]
        extra_sec = (f'<section class="sec"><h2>Offices and colleges near {esc(name)} metro</h2><div class="tiles">' + ''.join(f'<a class="tile" href="{nurl(s2)}">{esc(y.get("where") or y["name"])}<span>{d:.1f} km</span></a>' for d, s2, y in offs) + '</div></section>') if offs else ''
        others = sorted((km(pt, y['pt']), s2, y) for s2, y in NP.items() if y['type'] == 'metro' and s2 != sl and y['state'] == 'index')[:4]
        extra_sec += (f'<section class="sec"><h2>Other metro stations nearby</h2><div class="tiles">' + ''.join(f'<a class="tile" href="{nurl(s2)}">{esc(y["name"])}<span>{d:.1f} km</span></a>' for d, s2, y in others) + '</div></section>') if others else ''
        faq_x = [{'id': 'metro-areas', 'q': f'Which areas are near {name} metro station?', 'a': 'Places listed near this station are in ' + ', '.join(f'{a} ({n})' for d, a, n in best) + '.'}] if best else []
        if line: faq_x.append({'id': 'metro-line', 'q': f'Which metro line is {name} on?', 'a': f'{name} is on the {line} of Namma Metro.' + (f' It is an interchange with {t["interchange"]}.' if t.get('interchange') else '')})
    else:
        t = OTX.get(sl) or {}
        where = x['where']
        kind_w = 'college' if x['type'] == 'college' else 'office'
        h1 = f'Rooms, PGs and flats near {where}'
        title = f'PG and Flats near {where}: {len(rs)} places within {rad:g} km | HiFlatmate'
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
        if best: faq_x.append({'id': 'office-areas', 'q': f'Which areas are good to live in near {name}?', 'a': 'Areas with places now, closest first: ' + ', '.join(f'{a} ({d:.1f} km, {n} {"place" if n == 1 else "places"})' for d, a, n in sorted(best)) + '. Travel time depends on traffic.'})
    if rs:
        rng = f' A single room in a shared flat typically costs {money(s_["median"])} a month.' if s_['median'] else (f' Rents start at {money(s_["any"])} a month.' if s_['any'] else '')
        answer = f'{len(rs)} rooms, flats and PGs are within {rad:g} km of {label}, posted in the last 30 days.{rng}'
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
<p class="answer">{esc(answer)}</p><p class="updated">Updated {UPDATED}</p>
{stat_boxes(s_) if rs else ''}
{lst}
{f'<section class="sec"><h2>{"Best areas near " + esc(short) if rs else "Nearest areas with places"}</h2><div class="tiles">{_area_tiles(best)}</div><p class="note">Straight-line distances. Travel time depends on traffic.</p></section>' if best else ''}
{about}
{f'<section class="sec"><h2>Questions about rooms near {esc(short)}</h2>{faq_block(page_faqs(x["type"], rs, short, _faqs_near(short, rs, s_, faq_x), "near", x["type"], {"name": name}))}</section>' if rs else ''}
{extra_sec}
<p class="note"><a href="/bangalore/near/">All offices, colleges and metro stations</a> · <a href="/bangalore/rent-report/">Bangalore rent report</a></p>
</div></main>{footer()}'''
    write(path, body)
    if idx: SITEMAP_PAGES.append((path, lastmod(rs)))

def hub_offices_here(sl):
    kids = CHILDREN.get(sl, [])
    return f'<p class="prose" style="margin-top:12px"><b>Offices here:</b> {esc(", ".join(sorted(set(kids))))}.</p>' if kids else ''

def near_index():
    path = '/bangalore/near/'
    cr, ld = crumbs([('Home', '/'), ('Bangalore', '/bangalore/'), ('Near offices and metro', path)])
    def tiles(items): return '<div class="tiles">' + ''.join(f'<a class="tile" href="{nurl(sl)}">{esc(n)}<span>{c}</span></a>' for sl, n, c in items) + '</div>'
    ms = sorted(((sl, x['name'], len(x['near'])) for sl, x in NP.items() if x['type'] == 'metro' and x['state'] == 'index'), key=lambda y: y[1])
    hubs_ = [(sl, NEAR[sl][0][0], len(NEAR[sl][2])) for sl in sorted(NEAR_PAGES)]
    offs = sorted(((sl, x['where'], len(x['near'])) for sl, x in NP.items() if x['type'] == 'office' and x['state'] == 'index'), key=lambda y: y[1].lower())
    cols = sorted(((sl, x['name'], len(x['near'])) for sl, x in NP.items() if x['type'] == 'college' and x['state'] == 'index'), key=lambda y: y[1].lower())
    n = len(ms) + len(hubs_) + len(offs) + len(cols)
    body = f'''{head('Rooms near Offices, Colleges and Metro Stations in Bangalore | HiFlatmate', f'Rooms, flats and PGs near {n} offices, tech parks, colleges and Namma Metro stations in Bangalore. Each page lists live places nearest first, with typical rent.', path, 'index,follow', '/assets/og/bangalore.png', [ld])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Rooms near offices, colleges and metro stations</h1>
<p class="answer">Pick your office, college or metro station. Each page lists the live rooms, flats and PGs around it, nearest first, with the typical rent and the best areas to live. The number on each tile is the number of places nearby now.</p><p class="updated">Updated {UPDATED}</p>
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
    body = f'''{head(f'Bangalore Rent Report, {NOW.strftime("%B %Y")}: Single-Room Rent by Area | HiFlatmate', f'Median single-room rent, deposit and live supply in {len(rows_)} Bangalore areas, from live posts. Method and date stated. Updated {UPDATED}.', path, 'index,follow', '/assets/og/bangalore.png', [ld, ds])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Bangalore rent report: rooms and flats by area</h1>
<p class="answer">{esc(summ)}</p><p class="updated">Data date: {UPDATED}. Rebuilt every time the site updates.</p>
<section class="sec"><h2>Bangalore at a glance</h2>{ctab}</section>
<section class="sec"><h2>Rent and supply by area</h2>{table}</section>
<section class="sec"><h2>How we count</h2><div class="prose">
<p>We use every live place on HiFlatmate: rooms, whole flats and PGs posted in the last 30 days that are still open. A repost or the same flat posted by two people counts once. Posts that look like broker posts are left out.</p>
<p>The median is the middle value: half of the places cost less, half cost more. We show a median only when an area has at least 3 values. The number in brackets is the number of single-room rents behind the median.</p>
<p>Rent is the monthly amount in the post. Maintenance, electricity and food are usually extra. Deposits are for single rooms only. Small areas and new areas change fast, so check the date above.</p>
</div></section>
{static_faqs(path)}
<p class="note"><a href="/bangalore/">All places in Bangalore</a> · <a href="/bangalore/near/">Rooms near offices and metro</a></p>
</div></main>{footer()}'''
    write(path, body); SITEMAP_PAGES.append((path, lastmod(LIVE)))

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
        write(path, f'''{head(m_['title'] + ' | HiFlatmate', m_.get('description') or m_['title'], path, 'index,follow', '/assets/og/bangalore.png', [ld, art])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><article class="wrap"><h1>{esc(m_['title'])}</h1><p class="updated">By {esc(au)} · Updated {esc(upd_h)}</p>
<div class="prose guide">{md_html(md)}{_guide_extras(sl, m_)}</div>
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
    json.dump(sorted({o['label'] for o in RESEARCH if o.get('label')}), open(f'{HERE}/server/seo_allow.json', 'w'), ensure_ascii=False)   # for hfapi/seo_check.py
    st_ = Counter((x['type'], x['state']) for x in NP.values())
    print('seo layer 2:', dict(st_), '| folded', sum(1 for c in cands if c['state'] == 'child'), '| guides', len(GUIDES), '| sameAs', len(SAME_AS))

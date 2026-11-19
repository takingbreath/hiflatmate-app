"""Bangalore rent data (AEO data session spec, 20 Nov 2026): one aggregate data set from the live places, rendered as
/bangalore/rent-report/, frozen monthly editions /bangalore/rent-report/YYYY-MM/, files under /data/ and the as-of
sentences on area and near pages.

Executed by build_site.py right after seo_layer.py (it replaces seo_layer's rent_report()). Aggregates only: no names,
no post ids, no quotes, no society names, no single-place coordinates.

Minimum samples: a median only with n >= 5, P25/P75 only with n >= 10, a share (%) only with a base n >= 10. Pages write
"too few"; files leave the cell empty. Asking rents from live posts, not signed leases.
Editions: the first build of a month saves hfsite/server/editions/YYYY-MM.json; every later build renders the edition
from that file, so it never changes. History: the first build of a day appends one snapshot per area x kind to
hfsite/server/rent_history.csv (local data, not in git: keep it in the backups)."""
import csv as _csv, io as _io

DATA_DIR = f'{HERE}/data'
ED_DIR = f'{HERE}/server/editions'
HIST = f'{HERE}/server/rent_history.csv'
LICENSE = 'https://creativecommons.org/licenses/by/4.0/'
REPORT = '/bangalore/rent-report/'
MIN_MED, MIN_PCT, MIN_SHARE = 5, 10, 10
KINDS_F = [('room_in_shared_flat', lambda r: r['kind'] == 'Room in shared flat'), ('whole_flat_1bhk', lambda r: r['kind'] == 'Whole flat for rent' and r.get('bhk') == '1BHK'),
           ('whole_flat_2bhk', lambda r: r['kind'] == 'Whole flat for rent' and r.get('bhk') == '2BHK'), ('whole_flat_3bhk', lambda r: r['kind'] == 'Whole flat for rent' and r.get('bhk') == '3BHK'),
           ('pg', lambda r: r['kind'] == 'PG / co-living')]
AREA_COLS = ['as_of', 'area', 'area_slug', 'kind', 'places', 'rent_n', 'rent_median_inr', 'rent_p25_inr', 'rent_p75_inr', 'deposit_n', 'deposit_median_inr',
             'deposit_months_median', 'for_women', 'for_men', 'for_any', 'not_stated']
NEAR_COLS = ['as_of', 'page', 'name', 'url', 'places', 'room_n', 'room_median_inr']
CITY_COLS = ['as_of', 'measure', 'n', 'value', 'unit']
DICT = [('as_of', 'Date and time (IST) of the data build', 'ISO 8601'), ('area', 'Bangalore locality as named in the posts', 'text'),
        ('area_slug', 'Locality in the URL of its HiFlatmate page', 'text'), ('kind', 'room_in_shared_flat, whole_flat_1bhk, whole_flat_2bhk, whole_flat_3bhk or pg', 'text'),
        ('places', 'Live places of this kind in the area (reposts counted once)', 'count'), ('rent_n', 'Places that state a monthly rent', 'count'),
        ('rent_median_inr', 'Median asking rent a month (empty when rent_n < 5)', 'INR'), ('rent_p25_inr', '25th percentile of asking rent (empty when rent_n < 10)', 'INR'),
        ('rent_p75_inr', '75th percentile of asking rent (empty when rent_n < 10)', 'INR'), ('deposit_n', 'Places that state both a deposit and a rent', 'count'),
        ('deposit_median_inr', 'Median deposit (empty when deposit_n < 5)', 'INR'), ('deposit_months_median', 'Median of deposit divided by monthly rent (empty when deposit_n < 5)', 'months'),
        ('for_women', 'Places that ask for a woman', 'count'), ('for_men', 'Places that ask for a man', 'count'), ('for_any', 'Places open to anyone', 'count'),
        ('not_stated', 'Places that do not say who they are for', 'count'), ('page', 'metro, office, college or techpark', 'text'), ('name', 'Station, office, college or tech park', 'text'),
        ('url', 'HiFlatmate page for that place', 'URL'), ('room_n', 'Single rooms with a rent within the page radius', 'count'),
        ('room_median_inr', 'Median asking rent of those rooms (empty when room_n < 5)', 'INR'), ('measure', 'Name of a city-level figure (see the report)', 'text'),
        ('n', 'Posts behind the figure', 'count'), ('value', 'The figure', 'see unit'), ('unit', 'INR, months, percent or count', 'text'), ('snapshot_date', 'Day of the snapshot (history file)', 'date')]

def _q(v, k):   # quartile k (1 or 3), inclusive method, rounded to ₹100
    return int(round(st.quantiles(v, n=4, method='inclusive')[k - 1], -2))
def _rs(rs):
    """the numbers for one set of places, min-n rules applied (None = too few)"""
    rent = sorted(r['rent'] for r in rs if r.get('rent'))
    dep = [(r['depositAmt'], r['rent']) for r in rs if r.get('rent') and r.get('depositAmt')]
    fw = sum(r.get('for') == 'Female' for r in rs); fm = sum(r.get('for') == 'Male' for r in rs); fa = sum(r.get('for') == 'Any' for r in rs)
    return {'places': len(rs), 'rent_n': len(rent), 'rent_median_inr': int(round(st.median(rent), -2)) if len(rent) >= MIN_MED else None,
            'rent_p25_inr': _q(rent, 1) if len(rent) >= MIN_PCT else None, 'rent_p75_inr': _q(rent, 3) if len(rent) >= MIN_PCT else None,
            'deposit_n': len(dep), 'deposit_median_inr': int(round(st.median([d for d, _ in dep]), -3)) if len(dep) >= MIN_MED else None,
            'deposit_months_median': round(st.median([d / r_ for d, r_ in dep]), 1) if len(dep) >= MIN_MED else None,
            'for_women': fw, 'for_men': fm, 'for_any': fa, 'not_stated': len(rs) - fw - fm - fa}
def _share(k, n): return round(100 * k / n) if n >= MIN_SHARE else None
def _med(v, r=-2): return int(round(st.median(v), r)) if len(v) >= MIN_MED else None
def months_txt(x): return ('%.1f' % x).rstrip('0').rstrip('.') if x is not None else None

def report_data():
    """the whole data set, as plain JSON-able values (also the edition file)"""
    rooms = [r for r in LIVE if r['kind'] == 'Room in shared flat']
    city = _rs(rooms)
    dep = [(r['depositAmt'] / r['rent']) for r in rooms if r.get('rent') and r.get('depositAmt')]
    extras = []
    for key, lab in (('maintenance', 'Maintenance'), ('maid', 'Maid'), ('cook', 'Cook'), ('wifi', 'Wi-Fi'), ('electricity', 'Electricity')):
        v = [r['costs'][key] for r in LIVE if isinstance((r.get('costs') or {}).get(key), (int, float)) and r['costs'][key] > 0]
        if len(v) >= 10: extras.append({'key': key, 'label': lab, 'n': len(v), 'median_inr': _med(v)})
    setup = [r['costs']['setup_cost'] for r in LIVE if isinstance((r.get('costs') or {}).get('setup_cost'), (int, float)) and r['costs']['setup_cost'] > 0]
    by_for = {k: [r['rent'] for r in rooms if r.get('rent') and r.get('for') == k] for k in ('Female', 'Male')}
    furn = {k: [r['rent'] for r in rooms if r.get('rent') and r.get('furn') == k] for k in ('Fully furnished', 'Semi furnished')}
    bhk = {k: [r['rent'] for r in rooms if r.get('rent') and r.get('bhk') == k] for k in ('2BHK', '3BHK')}
    flats = {k: [r['rent'] for r in LIVE if r['kind'] == 'Whole flat for rent' and r.get('rent') and r.get('bhk') == k] for k in ('1BHK', '2BHK', '3BHK')}
    nxt = (TODAY.replace(day=1) + dt.timedelta(days=62)).replace(day=1) - dt.timedelta(days=1)   # last day of next month
    av = [r for r in LIVE if r.get('avail')]
    def _d(a):
        try: return dt.date.fromisoformat(a[:10])
        except Exception: return None
    free = sum(1 for r in av if _d(r['avail']) and _d(r['avail']) <= nxt)
    D = {'as_of': NOW.strftime('%Y-%m-%dT%H:%M+05:30'), 'as_of_human': NOW.strftime('%-d %B %Y'), 'edition': NOW.strftime('%Y-%m'), 'edition_human': NOW.strftime('%B %Y'),
         'live_places': len(LIVE), 'city_rooms': city,
         'deposit': {'n': len(dep), 'months_median': round(st.median(dep), 1) if len(dep) >= MIN_MED else None,
                     'le2_pct': _share(sum(x <= 2.0 + 1e-9 for x in dep), len(dep)), 'ge3_pct': _share(sum(x >= 3.0 - 1e-9 for x in dep), len(dep))},
         'extras': extras, 'setup': {'n': len(setup), 'median_inr': _med(setup) if len(setup) >= 10 else None},
         'for': {'women': sum(r.get('for') == 'Female' for r in LIVE), 'men': sum(r.get('for') == 'Male' for r in LIVE), 'any': sum(r.get('for') == 'Any' for r in LIVE),
                 'not_stated': sum(r.get('for') not in ('Female', 'Male', 'Any') for r in LIVE),
                 'women_room_n': len(by_for['Female']), 'women_room_median': _med(by_for['Female']), 'men_room_n': len(by_for['Male']), 'men_room_median': _med(by_for['Male'])},
         'setup_rent': {'furnished_n': len(furn['Fully furnished']), 'furnished_median': _med(furn['Fully furnished']), 'semi_n': len(furn['Semi furnished']), 'semi_median': _med(furn['Semi furnished']),
                        'in2bhk_n': len(bhk['2BHK']), 'in2bhk_median': _med(bhk['2BHK']), 'in3bhk_n': len(bhk['3BHK']), 'in3bhk_median': _med(bhk['3BHK'])},
         'flats': [{'bhk': k, 'n': len(v), 'median': _med(v)} for k, v in flats.items()],
         'move_in': {'n': len(LIVE), 'stated': len(av), 'stated_pct': _share(len(av), len(LIVE)), 'free_by': nxt.isoformat(), 'free_n': free},
         'areas': [], 'near': []}
    for a in sorted(BY_AREA, key=lambda a: (-len(BY_AREA[a]), a)):
        rs = BY_AREA[a]
        row = {'area': a, 'area_slug': AREA.get(a, slug(a)), 'page': a in AREA_PAGES, 'kinds': {}}
        for kn, f in KINDS_F:
            sub = [r for r in rs if f(r)]
            if sub: row['kinds'][kn] = _rs(sub)
        row['all'] = _rs(rs)
        D['areas'].append(row)
    near = [('techpark', NEAR[s_][0][0], nurl(s_), [r for _, r in NEAR[s_][2]], NEAR_KM) for s_ in sorted(NEAR_PAGES)]
    near += [(x['type'], x.get('where') or x['name'], nurl(s_), [r for _, r in x['near']], x['rad']) for s_, x in sorted(NP.items()) if x['state'] == 'index']
    for typ, name, url, rs, rad in near:
        rr = [r['rent'] for r in rs if r['kind'] == 'Room in shared flat' and r.get('rent')]
        D['near'].append({'page': typ, 'name': name, 'url': url, 'radius_km': rad, 'places': len(rs), 'room_n': len(rr), 'room_median_inr': _med(rr)})
    return D

def as_of_area(a, rs):
    """one as-of fact sentence for an area page (clauses that fail min-n are left out)"""
    s_ = _rs([r for r in rs if r['kind'] == 'Room in shared flat'])
    if s_['rent_median_inr'] is None: return ''
    t = f"As of {UPDATED}, rooms in shared flats in {a} ask a median {money(s_['rent_median_inr'])} a month ({s_['rent_n']} posts"
    t += (f", middle half {money(s_['rent_p25_inr'])}–{money(s_['rent_p75_inr'])})" if s_['rent_p25_inr'] else ')')
    if s_['deposit_months_median'] is not None: t += f"; the median deposit is {months_txt(s_['deposit_months_median'])} months of rent"
    w = sum(r.get('for') == 'Female' for r in rs)
    if len(rs) >= MIN_SHARE: t += f"; {w} of {len(rs)} places {'is' if w == 1 else 'are'} for women"
    return t + '.'
def as_of_near(rs, rad):
    rr = [r['rent'] for r in rs if r['kind'] == 'Room in shared flat' and r.get('rent')]
    m = _med(rr)
    return f"{len(rs)} places within about {rad:g} km; room median {money(m)} ({len(rr)} posts)." if m else f"{len(rs)} places within about {rad:g} km."

# ---------- editions and history (local state, never in git) ----------
def edition_data(D):
    os.makedirs(ED_DIR, exist_ok=True)
    fp = f'{ED_DIR}/{D["edition"]}.json'
    if not os.path.exists(fp) and not os.environ.get('HF_NO_STATE'):
        json.dump(D, open(fp, 'w'), ensure_ascii=False, indent=1)
    eds = {}
    for fn in sorted(os.listdir(ED_DIR)):
        if re.fullmatch(r'\d{4}-\d\d\.json', fn): eds[fn[:7]] = json.load(open(f'{ED_DIR}/{fn}'))
    if D['edition'] not in eds: eds[D['edition']] = D   # test build: show the edition without saving it
    return eds
def area_rows(D, as_of=None):
    out = []
    for row in D['areas']:
        for kn, s_ in row['kinds'].items():
            out.append({'as_of': as_of or D['as_of'], 'area': row['area'], 'area_slug': row['area_slug'], 'kind': kn, **{k: s_[k] for k in AREA_COLS[4:]}})
    return out
def history_append(D):
    if os.environ.get('HF_NO_STATE'): return
    day = TODAY.isoformat()
    have = set()
    if os.path.exists(HIST):
        for r in _csv.DictReader(open(HIST)): have.add(r['snapshot_date'])
    if day in have: return
    new = not os.path.exists(HIST)
    with open(HIST, 'a', newline='') as f:
        w = _csv.DictWriter(f, fieldnames=['snapshot_date'] + AREA_COLS)
        if new: w.writeheader()
        for r in area_rows(D): w.writerow({'snapshot_date': day, **{k: ('' if r.get(k) is None else r[k]) for k in AREA_COLS}})

# ---------- files under /data/ ----------
def _csv_text(cols, rows):
    b = _io.StringIO(); w = _csv.DictWriter(b, fieldnames=cols, lineterminator='\n'); w.writeheader()
    for r in rows: w.writerow({k: ('' if r.get(k) is None else r[k]) for k in cols})
    return b.getvalue()
def city_rows(D):
    c = D['city_rooms']; d = D['deposit']; f = D['for']; sr = D['setup_rent']; mv = D['move_in']
    R = [('room_rent_median', c['rent_n'], c['rent_median_inr'], 'INR'), ('room_rent_p25', c['rent_n'], c['rent_p25_inr'], 'INR'), ('room_rent_p75', c['rent_n'], c['rent_p75_inr'], 'INR'),
         ('room_deposit_median', c['deposit_n'], c['deposit_median_inr'], 'INR'), ('room_deposit_months_median', d['n'], d['months_median'], 'months'),
         ('room_deposit_2_months_or_less', d['n'], d['le2_pct'], 'percent'), ('room_deposit_3_months_or_more', d['n'], d['ge3_pct'], 'percent')]
    R += [(f'extra_{e["key"]}_median', e['n'], e['median_inr'], 'INR') for e in D['extras']]
    R += [('setup_cost_median', D['setup']['n'], D['setup']['median_inr'], 'INR'),
          ('places_for_women', D['live_places'], f['women'], 'count'), ('places_for_men', D['live_places'], f['men'], 'count'), ('places_for_anyone', D['live_places'], f['any'], 'count'),
          ('places_not_stated', D['live_places'], f['not_stated'], 'count'), ('room_rent_median_for_women', f['women_room_n'], f['women_room_median'], 'INR'),
          ('room_rent_median_for_men', f['men_room_n'], f['men_room_median'], 'INR'), ('room_rent_median_fully_furnished', sr['furnished_n'], sr['furnished_median'], 'INR'),
          ('room_rent_median_semi_furnished', sr['semi_n'], sr['semi_median'], 'INR'), ('room_rent_median_in_2bhk', sr['in2bhk_n'], sr['in2bhk_median'], 'INR'),
          ('room_rent_median_in_3bhk', sr['in3bhk_n'], sr['in3bhk_median'], 'INR')]
    R += [(f'whole_flat_{x["bhk"].lower()}_rent_median', x['n'], x['median'], 'INR') for x in D['flats']]
    R += [('move_in_date_stated', mv['n'], mv['stated_pct'], 'percent'), (f'free_to_move_in_by_{mv["free_by"]}', mv['stated'], mv['free_n'], 'count')]
    return [{'as_of': D['as_of'], 'measure': m_, 'n': n, 'value': v, 'unit': u} for m_, n, v, u in R]
def write_files(D, base, url_base, citation):
    os.makedirs(base, exist_ok=True)
    files = {'bangalore-rent-by-area.csv': _csv_text(AREA_COLS, area_rows(D)), 'bangalore-rent-city.csv': _csv_text(CITY_COLS, city_rows(D)),
             'bangalore-rent-near.csv': _csv_text(NEAR_COLS, [{'as_of': D['as_of'], **{k: x[k] for k in NEAR_COLS[1:]}} for x in D['near']])}
    js = {'as_of': D['as_of'], 'edition': D['edition'], 'license': LICENSE, 'citation': citation, 'source': 'Listings come from public flatmate posts in Bangalore online groups and from posts made on HiFlatmate, read and checked by HiFlatmate.', 'method_url': SITE + REPORT + '#method',
          'city': {k: D[k] for k in ('live_places', 'city_rooms', 'deposit', 'extras', 'setup', 'for', 'setup_rent', 'flats', 'move_in')},
          'areas': [{'area': r['area'], 'area_slug': r['area_slug'], 'kinds': r['kinds']} for r in D['areas']], 'near': D['near']}
    files['bangalore-rent-report.json'] = json.dumps(js, ensure_ascii=False, indent=1)
    for fn, txt in files.items(): open(f'{base}/{fn}', 'w').write(txt)
    return {fn: len(t.encode()) for fn, t in files.items()}

# ---------- pages ----------
def _cite(D, url):
    return f'Source: HiFlatmate Bangalore Rent Report, {D["edition_human"]}, hiflatmate.com ({url}). Median asking rents from live posts. CC BY 4.0.'
def _dataset_ld(D, url, frozen, files_url):
    return {'@context': 'https://schema.org', '@type': 'Dataset', 'name': f'Bangalore rent report, {D["edition_human"]}' + (' edition' if frozen else ''),
            'description': 'Median asking rent, quartiles and deposit for single rooms in shared flats, whole flats and PGs per Bangalore area, with extra costs, who rooms are for and move-in dates. Aggregates of live posts listed on HiFlatmate.',
            'url': url, 'dateModified': D['as_of'][:10], 'temporalCoverage': f'{(dt.date.fromisoformat(D["as_of"][:10]) - dt.timedelta(days=30)).isoformat()}/{D["as_of"][:10]}',
            'spatialCoverage': {'@type': 'Place', 'name': 'Bangalore, Karnataka, India'}, 'creator': {'@type': 'Organization', 'name': 'HiFlatmate', 'url': SITE + '/'},
            'isAccessibleForFree': True, 'license': LICENSE, 'citation': _cite(D, url), 'measurementTechnique': 'median of asking rents in live posts',
            'variableMeasured': ['Median asking rent (INR per month)', '25th and 75th percentile of asking rent (INR)', 'Median deposit (INR)', 'Deposit in months of rent', 'Live places'],
            'distribution': [{'@type': 'DataDownload', 'encodingFormat': 'text/csv', 'contentUrl': f'{files_url}bangalore-rent-by-area.csv'},
                             {'@type': 'DataDownload', 'encodingFormat': 'text/csv', 'contentUrl': f'{files_url}bangalore-rent-city.csv'},
                             {'@type': 'DataDownload', 'encodingFormat': 'application/json', 'contentUrl': f'{files_url}bangalore-rent-report.json'}]}
TF = '<span class="muted">too few</span>'
def _m(v): return money(v) if v else TF
def render_report(D, eds, path, frozen=False):
    c = D['city_rooms']; d = D['deposit']; f = D['for']; when = D['as_of_human'] if frozen else UPDATED
    lead = (f'As of {when}, a single room in a shared flat in Bangalore has a median asking rent of {money(c["rent_median_inr"])} a month'
            + (f' (middle half {money(c["rent_p25_inr"])}–{money(c["rent_p75_inr"])}, {c["rent_n"]} live posts).' if c['rent_p25_inr'] else f' ({c["rent_n"]} live posts).')) if c['rent_median_inr'] else f'As of {when}, too few room posts give a rent.'
    if d['months_median'] is not None: lead += f' The median deposit for a room is {months_txt(d["months_median"])} months of rent ({money(c["deposit_median_inr"])}).' if c['deposit_median_inr'] else f' The median deposit for a room is {months_txt(d["months_median"])} months of rent.'
    if f['women_room_median'] and f['men_room_median']: lead += f' Rooms for women ask a median {money(f["women_room_median"])}; rooms for men {money(f["men_room_median"])}.'
    ranked = sorted((r for r in D['areas'] if r['kinds'].get('room_in_shared_flat', {}).get('rent_median_inr')), key=lambda r: r['kinds']['room_in_shared_flat']['rent_median_inr'])
    lead2 = (f'Of the areas with at least 5 priced rooms, {ranked[0]["area"]} is the lowest ({money(ranked[0]["kinds"]["room_in_shared_flat"]["rent_median_inr"])}) and {ranked[-1]["area"]} the highest ({money(ranked[-1]["kinds"]["room_in_shared_flat"]["rent_median_inr"])}). These are asking rents in posts, not signed leases.'
             if len(ranked) >= 2 else 'These are asking rents in posts, not signed leases.')
    def aname(r): return f'<a href="/bangalore/{r["area_slug"]}/">{esc(r["area"])}</a>' if r['page'] and not frozen else esc(r['area'])
    rows_ = []
    for r in D['areas']:
        if r['all']['places'] < 3: continue
        k = r['kinds'].get('room_in_shared_flat') or {'rent_n': 0, 'rent_median_inr': None, 'rent_p25_inr': None, 'rent_p75_inr': None, 'deposit_n': 0, 'deposit_months_median': None}
        rows_.append(f'<tr><th scope="row">{aname(r)}</th><td>{r["all"]["places"]}</td><td>{_m(k["rent_median_inr"])} <small>({k["rent_n"]})</small></td>'
                     f'<td>{(money(k["rent_p25_inr"]) + "–" + money(k["rent_p75_inr"])) if k["rent_p25_inr"] else TF}</td>'
                     f'<td>{months_txt(k["deposit_months_median"]) or TF} <small>({k["deposit_n"]})</small></td><td>{r["all"]["for_women"]}</td></tr>')
    area_tab = ('<div class="tablew"><table class="rtable"><caption>Live places by area, ' + esc(when) + ' (areas with 3+ places)</caption><thead><tr><th scope="col">Area</th><th scope="col">Places now</th>'
                '<th scope="col">Room rent, median (n)</th><th scope="col">Middle half (P25–P75)</th><th scope="col">Room deposit, months of rent (n)</th><th scope="col">For women</th></tr></thead><tbody>'
                + ''.join(rows_) + '</tbody></table></div>')
    S = []
    if d['months_median'] is not None:
        S.append(f'<section class="sec"><h2>Deposit</h2><p class="prose">For a single room, the median deposit is {months_txt(d["months_median"])} months of rent ({d["n"]} posts that give both).'
                 + (f' {d["le2_pct"]}% of these posts ask 2 months or less and {d["ge3_pct"]}% ask 3 months or more.' if d['le2_pct'] is not None else '') + '</p></section>')
    if D['extras'] or D['setup']['median_inr']:
        tr = ''.join(f'<tr><th scope="row">{esc(e["label"])}</th><td>{_m(e["median_inr"])}</td><td>{e["n"]}</td></tr>' for e in D['extras'])
        S.append('<section class="sec"><h2>Extra monthly costs</h2><p class="prose">Many posts add costs on top of the rent. Medians of the posts that state an amount above zero (only costs that 10 or more posts state).</p>'
                 '<div class="tablew"><table class="rtable"><thead><tr><th scope="col">Cost</th><th scope="col">Median a month</th><th scope="col">Posts (n)</th></tr></thead><tbody>' + tr + '</tbody></table></div>'
                 + (f'<p class="prose">One-time setup cost (a share of furniture and appliances): median {money(D["setup"]["median_inr"])} ({D["setup"]["n"]} posts).</p>' if D['setup']['median_inr'] else '') + '</section>')
    S.append(f'<section class="sec"><h2>Who the rooms are for</h2><p class="prose">Of {D["live_places"]} live places, {f["women"]} ask for a woman, {f["men"]} for a man, {f["any"]} are open to anyone and {f["not_stated"]} do not say.'
             + (f' Rooms for women ask a median {money(f["women_room_median"])} ({f["women_room_n"]} posts); rooms for men {money(f["men_room_median"])} ({f["men_room_n"]} posts).' if f['women_room_median'] and f['men_room_median'] else '') + '</p></section>')
    sr = D['setup_rent']
    rr = [('Fully furnished room', sr['furnished_median'], sr['furnished_n']), ('Semi-furnished room', sr['semi_median'], sr['semi_n']), ('Room in a 2BHK', sr['in2bhk_median'], sr['in2bhk_n']),
          ('Room in a 3BHK', sr['in3bhk_median'], sr['in3bhk_n'])] + [(f'Whole {x["bhk"]} flat', x['median'], x['n']) for x in D['flats']]
    S.append('<section class="sec"><h2>Rent by setup</h2><div class="tablew"><table class="rtable"><thead><tr><th scope="col">Type</th><th scope="col">Median a month</th><th scope="col">Posts (n)</th></tr></thead><tbody>'
             + ''.join(f'<tr><th scope="row">{esc(k)}</th><td>{_m(v)}</td><td>{n}</td></tr>' for k, v, n in rr) + '</tbody></table></div>'
             '<p class="note">Different flats in different areas: compare like with like.</p></section>')
    mv = D['move_in']
    if mv['stated_pct'] is not None:
        S.append(f'<section class="sec"><h2>Move-in dates</h2><p class="prose">{mv["stated_pct"]}% of live places state a move-in date ({mv["stated"]} of {mv["n"]}). {mv["free_n"]} of them are free to move in by {dt.date.fromisoformat(mv["free_by"]).strftime("%-d %B %Y")}.</p></section>')
    top = sorted((x for x in D['near'] if x['places']), key=lambda x: (-x['places'], x['name']))[:10]
    if top:
        S.append('<section class="sec"><h2>By tech corridor and metro station</h2><div class="tablew"><table class="rtable"><thead><tr><th scope="col">Near</th><th scope="col">Places</th><th scope="col">Room median (n)</th></tr></thead><tbody>'
                 + ''.join(f'<tr><th scope="row">' + (f'<a href="{x["url"]}">{esc(x["name"])}</a>' if not frozen else esc(x['name'])) + f' <small>({x["radius_km"]:g} km)</small></th><td>{x["places"]}</td><td>{_m(x["room_median_inr"])} <small>({x["room_n"]})</small></td></tr>' for x in top)
                 + '</tbody></table></div><p class="note">Places within about 1.5 km of a station, 5 km of an office or tech park and 3 km of a college. Many locations come from the area named in the post, so distances are approximate.</p></section>')
    ed_list = ''.join(f'<li><a href="{REPORT}{k}/">{esc(v["edition_human"])} edition</a> <small>(data as of {esc(v["as_of_human"])})</small></li>' for k, v in sorted(eds.items(), reverse=True))
    CH = _j(f'{SEO_DIR}/rent_report_changelog.json', [])
    ch = ''.join(f'<tr><td>{esc(x.get("date", ""))}</td><td>{esc(x.get("change", ""))}</td></tr>' for x in sorted(CH, key=lambda x: x.get('date', ''), reverse=True))
    if not frozen:
        S.append(f'<section class="sec"><h2>Editions</h2><p class="prose">Each month we freeze a copy of this report, so a citation keeps pointing at the same numbers.</p><ul class="qlinks">{ed_list}</ul>'
                 + (f'<h3>Changelog</h3><div class="tablew"><table class="rtable"><thead><tr><th scope="col">Date</th><th scope="col">What changed</th></tr></thead><tbody>{ch}</tbody></table></div>' if ch else '') + '</section>')
    cite_url = SITE + (path if frozen else f'{REPORT}{D["edition"]}/')
    cite = _cite(D, cite_url)
    S.append(f'<section class="sec cite" id="cite"><h2>Cite this data</h2><p class="prose"><code>{esc(cite)}</code></p>'
             f'<p class="note">HTML: <code>{esc(f"""<a href="{cite_url}">HiFlatmate Bangalore Rent Report, {D["edition_human"]}</a> (CC BY 4.0)""")}</code></p>'
             f'<p class="prose">Download: <a href="{"/data/editions/" + D["edition"] + "/" if frozen else "/data/"}">CSV and JSON files</a>. The data files and the report tables are free to use under <a href="{LICENSE}" rel="license noopener">CC BY 4.0</a>; name HiFlatmate as the source. Post text and photos are not covered.</p></section>')
    S.append(f'''<section class="sec" id="method"><h2>How we count</h2><div class="prose">
<p>Listings come from public flatmate posts in Bangalore online groups and from posts made on HiFlatmate, read and checked by HiFlatmate. We use every live place listed on HiFlatmate: rooms, whole flats and PGs posted in the last 30 days that are still open. A repost, or the same flat posted by two people, counts once. Posts that look like broker posts are left out.</p>
<p>All rents are asking rents in posts, not signed leases. The median is the middle value; the middle half runs from the 25th percentile (P25) to the 75th percentile (P75), so half of the rents fall inside it.</p>
<p>Minimum samples: a median needs at least 5 posts, P25 and P75 need at least 10, and a share in percent needs a base of at least 10. Below that the report says "too few" and the data files leave the cell empty. The number in brackets is the number of posts behind each figure.</p>
<p>Deposit in months of rent is the median of each post's deposit divided by its monthly rent, for posts that state both. Extra costs are the amounts that posts state above zero.</p>
<p>This report is rebuilt every time the listings update (several times a day). Each month's edition is frozen at its first build of that month. Column meanings: the <a href="/data/#dictionary">data dictionary</a>.</p>
</div></section>''')
    title = f'Bangalore Rent Report, {D["edition_human"]} edition | HiFlatmate' if frozen else f'Bangalore Rent Report, {D["edition_human"]}: Room Rent and Deposit by Area | HiFlatmate'
    desc = (f'Frozen {D["edition_human"]} edition: median asking rent, middle half and deposit in months of rent for single rooms in {sum(1 for r in D["areas"] if r["all"]["places"] >= 3)} Bangalore areas. CSV and JSON, CC BY 4.0.'
            if frozen else f'Median asking rent, middle half and deposit in months of rent for single rooms in {sum(1 for r in D["areas"] if r["all"]["places"] >= 3)} Bangalore areas, from live posts. CSV and JSON downloads, CC BY 4.0. Updated {UPDATED}.')
    items = [('Home', '/'), ('Bangalore', '/bangalore/'), ('Rent report', REPORT)] + ([(f'{D["edition_human"]} edition', path)] if frozen else [])
    cr, ld = crumbs(items)
    files_url = SITE + ('/data/editions/' + D['edition'] + '/' if frozen else '/data/')
    nav = (f'<p class="note"><a href="{REPORT}">Latest report</a> · <a href="/data/editions/{D["edition"]}/bangalore-rent-by-area.csv">CSV of this edition</a></p>' if frozen
           else f'<p class="note">This month\'s edition: <a href="{REPORT}{D["edition"]}/">{esc(D["edition_human"])}</a> · <a href="/data/">Download the data (CSV, JSON)</a> · <a href="#cite">Cite this data</a></p>')
    og = og_image('rent-report' + ('-' + D['edition'] if frozen else ''), f'Bangalore rent report, {D["edition_human"]}', f'Median single room {money(c["rent_median_inr"])} a month · {sum(1 for r in D["areas"] if r["all"]["places"] >= 3)} areas' if c['rent_median_inr'] else 'Rent by area')
    body = f'''{head(title, desc, path, 'index,follow', og, [ld, _dataset_ld(D, SITE + path, frozen, files_url)])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Bangalore rent report{(": " + esc(D["edition_human"]) + " edition") if frozen else ": rooms and flats by area"}</h1>
<p class="answer">{esc(lead)}</p><p class="prose">{esc(lead2)}</p>
<p class="updated">{"Frozen edition, data as of " + esc(D["as_of_human"]) if frozen else "Data date: " + UPDATED + ". Rebuilt every time the listings update."}</p>
{nav}
<section class="sec"><h2>Rent and supply by area</h2>{area_tab}</section>
{''.join(S)}
{'' if frozen else static_faqs(REPORT)}
<p class="note"><a href="/bangalore/">All places in Bangalore</a> · <a href="/bangalore/near/">Rooms near offices and metro</a> · <a href="/bangalore/questions/">Questions and answers</a></p>
</div></main>{footer()}'''
    write(path, body)
    if frozen: PS.date[path] = D['as_of'][:10]
    SITEMAP_PAGES.append((path, D['as_of'][:10] if frozen else lastmod(LIVE)))

def data_page(D, sizes):
    path = '/data/'
    cr, ld = crumbs([('Home', '/'), ('Bangalore rent data', path)])
    desc_f = {'bangalore-rent-by-area.csv': 'One row per area and kind: places, rent median and quartiles, deposit, who it is for.',
              'bangalore-rent-city.csv': 'City-level figures from the report: rent, deposit, extra costs, who rooms are for, move-in.',
              'bangalore-rent-near.csv': 'Places and room median near each metro station, office, college and tech park page.',
              'bangalore-rent-history.csv': 'One snapshot per day (area x kind), same columns as by-area plus snapshot_date. Starts 20 November 2026.',
              'bangalore-rent-report.json': 'Everything above in one JSON file, with licence and citation.'}
    rows = ''.join(f'<tr><th scope="row"><a href="/data/{fn}">{fn}</a></th><td>{esc(desc_f.get(fn, ""))}</td><td>{max(1, sz // 1024)} KB</td></tr>' for fn, sz in sizes.items())
    dic = ''.join(f'<tr><th scope="row"><code>{esc(k)}</code></th><td>{esc(v)}</td><td>{esc(u)}</td></tr>' for k, v, u in DICT)
    ld2 = _dataset_ld(D, SITE + path, False, SITE + '/data/')
    body = f'''{head('Bangalore Rent Data: CSV and JSON Downloads (CC BY 4.0) | HiFlatmate', f'Free Bangalore rent data by area: median asking rent, quartiles, deposit in months of rent and supply. CSV and JSON, updated with every listing update, CC BY 4.0.', path, 'index,follow', '/assets/og/bangalore.png', [ld, ld2])}
{header()}<div class="gut">{cr}</div>
<main class="page gut"><div class="wrap"><h1>Bangalore rent data</h1>
<p class="answer">Free data files behind the <a href="{REPORT}">Bangalore rent report</a>: aggregates of live posts listed on HiFlatmate, per area and city-wide. Listings come from public flatmate posts in Bangalore online groups and from posts made on HiFlatmate, read and checked by HiFlatmate. Data as of {UPDATED}. No personal data: no names, posts or exact locations.</p>
<section class="sec"><h2>Files</h2><div class="tablew"><table class="rtable"><thead><tr><th scope="col">File</th><th scope="col">What it holds</th><th scope="col">Size</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="note">Monthly frozen copies: <a href="/data/editions/{D["edition"]}/">/data/editions/{D["edition"]}/</a>. Every file has an <code>as_of</code> column.</p></section>
<section class="sec" id="dictionary"><h2>Data dictionary</h2><div class="tablew"><table class="rtable"><thead><tr><th scope="col">Column</th><th scope="col">Meaning</th><th scope="col">Unit</th></tr></thead><tbody>{dic}</tbody></table></div></section>
<section class="sec"><h2>Licence and citation</h2><p class="prose">The data files and the report tables are free to use under <a href="{LICENSE}" rel="license noopener">CC BY 4.0</a>. Name HiFlatmate as the source:</p>
<p class="prose"><code>{esc(_cite(D, SITE + REPORT + D["edition"] + "/"))}</code></p><p class="prose">Method: <a href="{REPORT}#method">how we count</a>.</p></section>
</div></main>{footer()}'''
    write(path, body); SITEMAP_PAGES.append((path, lastmod(LIVE)))

def rent_report():
    """replaces seo_layer.rent_report(): the live report, the frozen editions, /data/ files and page"""
    D = report_data()
    eds = edition_data(D)
    render_report(D, eds, REPORT)
    for k, E in eds.items():
        render_report(E, eds, f'{REPORT}{k}/', frozen=True)
        szs = write_files(E, f'{DATA_DIR}/editions/{k}', f'/data/editions/{k}/', _cite(E, SITE + REPORT + k + '/'))
        cr_, ld_ = crumbs([('Home', '/'), ('Bangalore rent data', '/data/'), (f'{E["edition_human"]} edition files', f'/data/editions/{k}/')])
        write(f'/data/editions/{k}/', f'''{head(f'Bangalore Rent Data, {E["edition_human"]} Edition Files | HiFlatmate', f'Frozen CSV and JSON files of the Bangalore rent report, {E["edition_human"]} edition (data as of {E["as_of_human"]}). CC BY 4.0.', f'/data/editions/{k}/', 'noindex,follow', '/assets/og/bangalore.png', [ld_])}
{header()}<div class="gut">{cr_}</div>
<main class="page gut"><div class="wrap"><h1>Rent data files, {esc(E["edition_human"])} edition</h1>
<p class="answer">Frozen copies, data as of {esc(E["as_of_human"])}. The report: <a href="{REPORT}{k}/">{esc(E["edition_human"])} edition</a>. Column meanings: <a href="/data/#dictionary">data dictionary</a>. Licence: CC BY 4.0.</p>
<ul class="qlinks">{''.join(f'<li><a href="/data/editions/{k}/{fn}">{fn}</a> <small>({max(1, sz // 1024)} KB)</small></li>' for fn, sz in sorted(szs.items()))}</ul></div></main>{footer()}''')
        PS.date[f'/data/editions/{k}/'] = E['as_of'][:10]
    sizes = write_files(D, DATA_DIR, '/data/', _cite(D, SITE + REPORT + D['edition'] + '/'))
    history_append(D)
    if os.path.exists(HIST):
        h = open(HIST).read(); open(f'{DATA_DIR}/bangalore-rent-history.csv', 'w').write(h); sizes['bangalore-rent-history.csv'] = len(h.encode())
    data_page(D, dict(sorted(sizes.items())))

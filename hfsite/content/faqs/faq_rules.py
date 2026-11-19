"""Reference code for the FAQ files in this folder (format: README.md).

Owned by the questions session. The site build may import it or copy it:

    from content.faqs.faq_rules import load_faqs, faqs_for
    F = load_faqs(HERE + '/content/faqs')
    items = faqs_for(F, 'area', rs, LIVE, place='HSR Layout', today=TODAY, updated=UPDATED, money=money, key='HSR Layout')

It reads only the places passed in. It changes nothing.
"""
import datetime as dt
import json
import os
import re
import statistics as st

ROOM, FLAT, PG = 'Room in shared flat', 'Whole flat for rent', 'PG / co-living'


def _med(v, r=100):
    return int(round(st.median(v) / r) * r) if v else None


def _num(x):
    if isinstance(x, (int, float)) and x > 0:
        return x
    if isinstance(x, str):
        m = re.fullmatch(r'\s*₹?\s*([\d,]+)\s*', x)
        if m:
            v = int(m.group(1).replace(',', ''))
            return v if v > 0 else None
    return None


def _date(a):
    try:
        return dt.date.fromisoformat(str(a)[:10])
    except Exception:
        return None


def _rules_text(r):
    return ' | '.join(r.get('rules') or []).lower()


def is_veg(r):
    t = r.get('tags') or []
    return 'Veg only' in t or any(k in _rules_text(r) for k in ('vegetarian only', 'vegetarian flatmate', 'vegetarian preferred', 'pure veg'))


def is_nonveg(r):
    t = r.get('tags') or []
    return 'Non-veg OK' in t or any(k in _rules_text(r) for k in ('non-veg', 'no food restriction'))


def is_pets(r):
    t = r.get('tags') or []
    return 'Pet friendly' in t or 'Pets at home' in t or 'pets allowed' in _rules_text(r)


def metrics(rs, live, today, updated, this=None):
    """All metrics of README.md for one page's place set rs. live = all LIVE places (for city figures).
    this = the place of a place page (listing rules compare it with rs, its area's places)."""
    m = {'n': len(rs), 'updated': updated}
    rooms = [r for r in rs if r['kind'] == ROOM and r.get('rent')]
    rv = [r['rent'] for r in rooms]
    m['rooms_n'] = len(rv)
    if rv:
        q = st.quantiles(rv, n=4) if len(rv) >= 4 else [min(rv), st.median(rv), max(rv)]
        m.update(room_median=_med(rv), room_p25=_med([q[0]]), room_p75=_med([q[2]]), room_min=min(rv), room_max=max(rv))
    city = [r['rent'] for r in live if r['kind'] == ROOM and r.get('rent')]
    m['city_room_median'] = _med(city)
    if rv and city:
        d = (m['room_median'] - m['city_room_median']) / m['city_room_median']
        m['room_vs_city_pct'] = int(round(abs(d) * 100))
        m['room_vs_city'] = 'about the same as' if abs(d) < 0.05 else ('higher than' if d > 0 else 'lower than')
        m['room_vs_city_txt'] = 'about the same as' if abs(d) < 0.05 else f"{m['room_vs_city_pct']}% {'higher' if d > 0 else 'lower'} than"
    # area ranking over all LIVE (same on every page): areas with >= 5 priced rooms
    by_area = {}
    for r in live:
        if r['kind'] == ROOM and r.get('rent') and r.get('loc'):
            by_area.setdefault(r['loc'], []).append(r['rent'])
    ranked = sorted((_med(v), a) for a, v in by_area.items() if len(v) >= 5)
    m['ranked_areas_n'] = len(ranked)
    if len(ranked) >= 6:
        fmt = lambda xs: ', '.join(f"{a} ({'₹{:,}'.format(v)})" for v, a in xs[:-1]) + f" and {xs[-1][1]} ({'₹{:,}'.format(xs[-1][0])})"
        m['cheap_areas'] = fmt(ranked[:3])
        m['dear_areas'] = fmt(ranked[::-1][:3])
    m['under10_n'] = sum(1 for x in rv if x <= 10000)
    m['under15_n'] = sum(1 for x in rv if x <= 15000)
    dep = [r for r in rooms if r.get('depositAmt')]
    m['dep_n'] = len(dep)
    if dep:
        ratios = [r['depositAmt'] / r['rent'] for r in dep]
        m['dep_median'] = _med([r['depositAmt'] for r in dep], 1000)
        mo = round(st.median(ratios) * 2) / 2
        m['dep_months'] = str(int(mo)) if mo == int(mo) else str(mo)
        m['dep_le2_pct'] = int(round(100 * sum(x <= 2.0 for x in ratios) / len(ratios)))
    m['women_n'] = sum(r.get('for') == 'Female' for r in rs)
    m['men_n'] = sum(r.get('for') == 'Male' for r in rs)
    wr = [r['rent'] for r in rooms if r.get('for') == 'Female']
    m['women_room_n'], m['women_room_median'] = len(wr), _med(wr)
    ba = [r['rent'] for r in rooms if r.get('bath') == 'Attached']
    bc = [r['rent'] for r in rooms if r.get('bath') == 'Common']
    m['bath_n'] = sum(1 for r in rooms if r.get('bath'))
    m['bath_att_n'], m['bath_att_median'] = len(ba), _med(ba)
    m['bath_com_n'], m['bath_com_median'] = len(bc), _med(bc)
    fu = [r['rent'] for r in rooms if r.get('furn') == 'Fully furnished']
    se = [r['rent'] for r in rooms if r.get('furn') == 'Semi furnished']
    m['furn_n'], m['furn_median'], m['semi_n'], m['semi_median'] = len(fu), _med(fu), len(se), _med(se)
    for b, k in (('1BHK', 'flat1'), ('2BHK', 'flat2'), ('3BHK', 'flat3')):
        v = [r['rent'] for r in rs if r['kind'] == FLAT and r.get('rent') and r.get('bhk') == b]
        m[k + '_n'], m[k + '_median'] = len(v), _med(v, 500)
    su = [x for x in (_num((r.get('costs') or {}).get('setup_cost')) for r in rs if r['kind'] == ROOM) if x]
    m['setup_n'], m['setup_median'] = len(su), _med(su, 500)
    for c in ('maintenance', 'cook', 'maid'):
        v = [x for x in (_num((r.get('costs') or {}).get(c)) or (_num(r.get('maint')) if c == 'maintenance' else None) for r in rs) if x]
        k = 'maint' if c == 'maintenance' else c
        m[k + '_n'], m[k + '_median'] = len(v), _med(v)
    soon = today + dt.timedelta(days=3)
    nm = (today.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
    nm2 = (nm + dt.timedelta(days=32)).replace(day=1)
    ds = [_date(r.get('avail')) for r in rs]
    m['ready_n'] = sum(1 for d in ds if d and d <= soon)
    m['month_n'] = sum(1 for d in ds if d and soon < d < nm)
    m['next_month_n'] = sum(1 for d in ds if d and nm <= d < nm2)
    m['next_month_name'] = nm.strftime('%B')
    mc = {}
    for r in rs:
        if r.get('metro'):
            mc[r['metro']] = mc.get(r['metro'], 0) + 1
    if mc:
        top = max(mc.items(), key=lambda x: x[1])
        m['metro_top'], m['metro_top_n'] = top
    # exact distances only: metroApprox rows use the area centre, not the flat
    mk = [r['metroKm'] for r in rs if isinstance(r.get('metroKm'), (int, float)) and not r.get('metroApprox')]
    m['metro_km_n'] = len(mk)
    if mk:
        m['metro_km_median'] = f'{st.median(mk):.1f}'
    m['metro_1km_n'] = sum(1 for x in mk if x <= 1.0)
    m['veg_n'] = sum(map(is_veg, rs))
    m['nonveg_n'] = sum(map(is_nonveg, rs))
    m['pets_n'] = sum(map(is_pets, rs))
    m['gated_n'] = sum(r.get('home') == 'Gated society' for r in rs)
    m['gated_pct'] = int(round(100 * m['gated_n'] / len(rs))) if rs else 0
    if this is not None and this.get('kind') == ROOM and this.get('rent') and m.get('room_median'):
        others = [r['rent'] for r in rooms if r is not this and r.get('id') != this.get('id')]
        if others:
            om = _med(others)
            m['this_rent'], m['area_room_median'], m['area_rooms_n'] = this['rent'], om, len(others)
            d = (this['rent'] - om) / om
            m['this_vs_area_txt'] = 'about the same as' if abs(d) < 0.05 else f"{int(round(abs(d) * 100))}% {'above' if d > 0 else 'below'}"
            if this.get('depositAmt'):
                mo = round(this['depositAmt'] / this['rent'] * 2) / 2
                m['this_dep_months'] = str(int(mo)) if mo == int(mo) else str(mo)
    pg = [r['rent'] for r in rs if r['kind'] == PG and r.get('rent')]
    m['pg_n'] = sum(r['kind'] == PG for r in rs)
    m['pg_rent_n'], m['pg_median'] = len(pg), _med(pg)
    return m


MONEY_KEYS = re.compile(r'(median|_p25|_p75|_min|_max|this_rent)$')


def _fill(text, m, money, extra):
    vals = dict(extra)
    for k, v in m.items():
        if v is None:
            continue
        vals[k] = money(v) if (MONEY_KEYS.search(k) and isinstance(v, (int, float))) else v
    return re.sub(r'\{(\w+)\}', lambda x: str(vals.get(x.group(1), x.group(0))), text)


def _ok(needs, m):
    for k, v in (needs or {}).items():
        x = m.get(k)
        if x is None or (isinstance(x, (int, float)) and x < v):
            return False
    return True


def load_faqs(folder):
    F = {}
    for name in ('rules', 'city', 'filters', 'areas', 'near', 'listing', 'static'):
        p = os.path.join(folder, name + '.json')
        if os.path.exists(p):
            F[name] = json.load(open(p))
    return F


def rule_items(F, page, rs, live, place, today, updated, money, this=None):
    """Live-data questions for one page. page: area | area-female | metro | office | college | filter | city | listing.
    For 'listing': rs = the places of the place's area, place = the area name, this = the place itself."""
    m = metrics(rs, live, today, updated, this)
    near = page in ('metro', 'office', 'college')
    ex = {'place': place, 'at_place': ('near ' if near else 'in ') + place, 'At_place': ('Near ' if near else 'In ') + place}
    out = []
    for r in (F.get('rules') or {}).get('rules', []):
        if page not in r['pages'] or not _ok(r.get('needs'), m):
            continue
        if r.get('unless') and _ok(r['unless'], m):   # skip when every 'unless' minimum is met
            continue
        a = _fill(r['a'], m, money, ex)
        for p in r.get('parts', []):
            if _ok(p.get('needs'), m):
                a += ' ' + _fill(p['a'], m, money, ex)
        a = a.strip()
        if not a or '{' in a:   # no part applied, or a placeholder had no value: skip, never show a broken answer
            continue
        out.append({'id': r['id'], 'q': _fill((r.get('q_near') if near else None) or r['q'], m, money, ex), 'a': a, 'link': r.get('link'),
                    'replaces': r.get('replaces'), 'rank': r.get('rank', 2)})
    return out


def written_items(F, file, key, values):
    """Written questions. file: city | filters | areas | near | listing | static. key: slug / area name / page type / path (None for city, listing)."""
    d = F.get(file) or {}
    items = d.get('faqs', []) if key is None else (d.get('pages', {}).get(key) or [])
    out = []
    for it in items:
        if it.get('status', 'ready') != 'ready':
            continue
        q = re.sub(r'\{(\w+)\}', lambda x: str(values.get(x.group(1), x.group(0))), it['q'])
        a = re.sub(r'\{(\w+)\}', lambda x: str(values.get(x.group(1), x.group(0))), it['a'])
        out.append({'id': it['id'], 'q': q, 'a': a, 'link': it.get('link'), 'replaces': it.get('replaces'), 'rank': it.get('rank', 2)})
    return out


def merge(code_items, new_items, limit=12):
    """code_items: [{'id','q','a'}] from the build code. A new item whose 'replaces' (an id or a list of ids) names a
    code item takes that item's place; other new items go after. Same q twice: the first wins."""
    def reps(it):
        r = it.get('replaces')
        return [r] if isinstance(r, str) else list(r or [])
    by_rep = {}
    for it in new_items:
        for rid in reps(it):
            by_rep.setdefault(rid, it)
    code_ids = {c.get('id') for c in code_items}
    out, used = [], set()
    for c in code_items:
        it = by_rep.get(c.get('id'))
        if it is None:
            out.append(c)
        elif id(it) not in used:
            out.append(it); used.add(id(it))
    out += [it for it in new_items if id(it) not in used and not (set(reps(it)) & code_ids)]
    seen, res = set(), []
    for it in out:
        k = it['q'].strip().lower()
        if k in seen:
            continue
        seen.add(k)
        res.append(it)
    return res[:limit]


def select(code_items, rules, written, tail=(), F=None, limit=16):
    """The whole FAQ list for one page, in page order: code questions, live-data rules, written items, then the
    owner-approved area texts' faqs (tail).
    - code questions listed in rules.json "drop_code_ids" are left out (they repeat a section that the page shows anyway);
    - 'replaces' and same-question rules as in merge();
    - over `limit`: drop rank 3 items from the end, then rank 2; code questions (rank 1) and the tail stay."""
    drop = set(((F or {}).get('rules') or {}).get('drop_code_ids', []))
    code = [dict(c, rank=c.get('rank', 1)) for c in code_items if c.get('id') not in drop]
    items = merge(code, list(rules) + list(written), limit=10 ** 6) + [dict(t, rank=0) for t in tail]
    seen, out = set(), []
    for it in items:
        k = it['q'].strip().lower()
        if k not in seen:
            seen.add(k)
            out.append(it)
    for lvl in (3, 2, 1):
        while len(out) > limit and any(it.get('rank') == lvl for it in out):
            out.pop(max(i for i, it in enumerate(out) if it.get('rank') == lvl))
    return out


# ---------------------------------------------------------------- question pages (content/questions/*.json)
# Format: content/questions/README.md. The build imports these the same way as the FAQ functions above.

def load_questions(folder):
    """All question pages, in file-name order. Pages with status other than 'ready' are left out."""
    out = []
    if not os.path.isdir(folder):
        return out
    for fn in sorted(os.listdir(folder)):
        if fn.endswith('.json'):
            q = json.load(open(os.path.join(folder, fn)))
            if q.get('status', 'ready') == 'ready':
                out.append(q)
    return sorted(out, key=lambda q: (q.get('order', 999), q['slug']))


def _cheap_areas(live, n=3):
    by_area = {}
    for r in live:
        if r['kind'] == ROOM and r.get('rent') and r.get('loc'):
            by_area.setdefault(r['loc'], []).append(r['rent'])
    ranked = sorted((_med(v), a) for a, v in by_area.items() if len(v) >= 5)
    return [a for _, a in ranked[:n]]


def match(spec, live, today, limit=12):
    """Places for a page's listing module, newest first unless spec sort says 'rent'.
    spec keys (all optional): kind room|flat|pg, max_rent, min_rent, for Female|Male|anyone, areas [names] or "$cheap_areas",
    dep_months_max, ready_now (bool), bhk "1BHK"|"2BHK"|..., ideal "Couples"|"Bachelors"."""
    K = {'room': ROOM, 'flat': FLAT, 'pg': PG}
    areas = spec.get('areas')
    if areas == '$cheap_areas':
        areas = _cheap_areas(live)
    soon = today + dt.timedelta(days=3)
    out = []
    for r in live:
        if spec.get('kind') and r['kind'] != K[spec['kind']]:
            continue
        if spec.get('max_rent') and not (r.get('rent') and r['rent'] <= spec['max_rent']):
            continue
        if spec.get('min_rent') and not (r.get('rent') and r['rent'] >= spec['min_rent']):
            continue
        f = spec.get('for')
        if f in ('Female', 'Male') and r.get('for') != f:
            continue
        if f == 'anyone' and r.get('for') in ('Female', 'Male'):
            continue
        if f == 'not-female' and r.get('for') == 'Female':
            continue
        if areas and r.get('loc') not in areas:
            continue
        if spec.get('dep_months_max'):
            if not (r.get('rent') and r.get('depositAmt') and r['depositAmt'] / r['rent'] <= spec['dep_months_max'] + 1e-9):
                continue
        if spec.get('ready_now'):
            d = _date(r.get('avail'))
            if not (d and d <= soon):
                continue
        if spec.get('bhk') and r.get('bhk') not in (spec['bhk'] if isinstance(spec['bhk'], list) else [spec['bhk']]):
            continue
        if spec.get('ideal') and spec['ideal'] not in (r.get('idealFor') or []):
            continue
        out.append(r)
    if spec.get('sort') == 'rent':
        out.sort(key=lambda r: r.get('rent') or 10 ** 9)
    return out[:limit] if limit else out


def page_metrics(q, live, today, updated):
    """Metrics for one question page: on all LIVE places, or on the listing's places when q['metrics_on'] == 'listing'.
    Adds page-level counts: under5_n, any_n, couples_n, match_n (places the listing spec matches, no limit), cheap_list."""
    rs = live
    spec = (q.get('listing') or {}).get('spec') or {}
    matched = match(spec, live, today, limit=0)
    if q.get('metrics_on') == 'listing':
        rs = matched
    m = metrics(rs, live, today, updated)
    rv = [r['rent'] for r in rs if r['kind'] == ROOM and r.get('rent')]
    m['under5_n'] = sum(1 for x in rv if x <= 5000)
    m['any_n'] = sum(1 for r in rs if r.get('for') not in ('Female', 'Male'))
    m['couples_n'] = sum(1 for r in rs if 'Couples' in (r.get('idealFor') or []))
    m['flats_n'] = sum(1 for r in rs if r['kind'] == FLAT)
    m['match_n'] = len(matched)
    ca = _cheap_areas(live)
    if ca:
        m['cheap_list'] = ', '.join(ca[:-1]) + ' and ' + ca[-1] if len(ca) > 1 else ca[0]
    return m


def fill(text, m, money):
    """Placeholders {metric} in a page's answer or section. Returns None when a placeholder has no value."""
    out = _fill(text, m, money, {})
    return None if re.search(r'\{\w+\}', out) else out


def _row_med(v, r=100):
    return _med(v, r) if len(v) >= 5 else None


def table(name, live, today, money=lambda n: '₹{:,}'.format(int(n))):
    """Named data tables for question pages. Each returns {caption, columns, rows, note} or None when too thin.
    Cells are plain strings. A median shows only with 5+ posts; fewer shows 'too few'."""
    TF = 'too few'
    M = lambda v, r=100: money(_med(v, r)) if len(v) >= 5 else TF
    rooms = [r for r in live if r['kind'] == ROOM and r.get('rent')]
    if name == 'area_rooms':
        by = {}
        for r in rooms:
            if r.get('loc'):
                by.setdefault(r['loc'], []).append(r)
        rows = []
        for a, rr in by.items():
            if len(rr) < 5:
                continue
            dm = [x['depositAmt'] / x['rent'] for x in rr if x.get('depositAmt')]
            mo = round(st.median(dm) * 2) / 2 if len(dm) >= 5 else None
            rows.append((_med([x['rent'] for x in rr]), [a, str(len(rr)), money(_med([x['rent'] for x in rr])),
                                                          (f"{mo:g} months" if mo else TF)]))
        rows.sort(key=lambda x: x[0])
        if len(rows) < 3:
            return None
        return {'caption': 'Single rooms in shared flats by area, cheapest first (areas with 5+ priced rooms)',
                'columns': ['Area', 'Rooms with a rent', 'Typical rent a month', 'Typical deposit'], 'rows': [r for _, r in rows],
                'note': 'Typical = median. Deposit in months of rent.'}
    if name == 'budget_bands':
        bands = [(0, 10000, 'Up to ₹10,000'), (10001, 15000, '₹10,001 to ₹15,000'), (15001, 20000, '₹15,001 to ₹20,000'),
                 (20001, 25000, '₹20,001 to ₹25,000'), (25001, 10 ** 9, 'Above ₹25,000')]
        n = len(rooms)
        if n < 20:
            return None
        rows = []
        for lo, hi, lab in bands:
            c = sum(1 for r in rooms if lo <= r['rent'] <= hi)
            rows.append([lab, str(c), f'{round(100 * c / n)}%'])
        return {'caption': 'Single rooms in shared flats by monthly rent', 'columns': ['Rent a month', 'Rooms', 'Share'], 'rows': rows,
                'note': f'{n} live rooms with a rent.'}
    if name == 'deposit_months':
        rr = [r['depositAmt'] / r['rent'] for r in rooms if r.get('depositAmt')]
        n = len(rr)
        if n < 20:
            return None
        bands = [(0, 1.0, '1 month or less'), (1.01, 2.0, 'More than 1, up to 2 months'), (2.01, 3.0, 'More than 2, up to 3 months'),
                 (3.01, 4.0, 'More than 3, up to 4 months'), (4.01, 99, 'More than 4 months')]
        rows = []
        for lo, hi, lab in bands:
            c = sum(1 for x in rr if lo <= round(x, 2) <= hi)
            rows.append([lab, str(c), f'{round(100 * c / n)}%'])
        return {'caption': 'Deposit for a single room, in months of rent', 'columns': ['Deposit', 'Rooms', 'Share'], 'rows': rows,
                'note': f'{n} live rooms that give both rent and deposit.'}
    if name == 'extras':
        rows = []
        for key, lab in (('maintenance', 'Maintenance'), ('cook', 'Cook'), ('maid', 'Maid'), ('wifi', 'Wi-Fi'),
                         ('electricity', 'Electricity'), ('setup_cost', 'Setup cost (one time)')):
            v = [x for x in (_num((r.get('costs') or {}).get(key)) or (_num(r.get('maint')) if key == 'maintenance' else None) for r in live) if x]
            rows.append([lab, str(len(v)), M(v)])
        return {'caption': 'Costs that posts add to the rent', 'columns': ['Cost', 'Posts that give an amount', 'Typical amount'],
                'rows': rows, 'note': 'Monthly unless marked. A post may give its own share or the whole flat\'s bill.'}
    if name == 'room_features':
        def two(lab, a, b, la, lb):
            return [[f'{lab}: {la}', str(len(a)), M(a)], [f'{lab}: {lb}', str(len(b)), M(b)]]
        rows = []
        rows += two('Bathroom', [r['rent'] for r in rooms if r.get('bath') == 'Attached'], [r['rent'] for r in rooms if r.get('bath') == 'Common'], 'attached', 'shared')
        rows += two('Furniture', [r['rent'] for r in rooms if r.get('furn') == 'Fully furnished'], [r['rent'] for r in rooms if r.get('furn') == 'Semi furnished'], 'fully furnished', 'semi-furnished')
        rows += two('Flat size', [r['rent'] for r in rooms if r.get('bhk') == '2BHK'], [r['rent'] for r in rooms if r.get('bhk') == '3BHK'], 'room in a 2BHK', 'room in a 3BHK')
        return {'caption': 'Typical single-room rent by what the room has', 'columns': ['Room', 'Rooms', 'Typical rent a month'], 'rows': rows,
                'note': 'Different flats in different areas, so the gaps are a guide, not an exact price for a feature.'}
    if name == 'flat_bhk':
        rows = []
        for b in ('1BHK', '2BHK', '3BHK'):
            fl = [r for r in live if r['kind'] == FLAT and r.get('rent') and r.get('bhk') == b]
            dm = [r['depositAmt'] / r['rent'] for r in fl if r.get('depositAmt')]
            mo = round(st.median(dm) * 2) / 2 if len(dm) >= 5 else None
            rows.append([b, str(len(fl)), M([r['rent'] for r in fl], 500), f'{mo:g} months' if mo else TF])
        return {'caption': 'Whole flats for rent by size', 'columns': ['Flat', 'Flats with a rent', 'Typical rent a month', 'Typical deposit'],
                'rows': rows, 'note': 'Typical = median.'}
    if name == 'who_for':
        rows = []
        for lab, f in (('For women', lambda r: r.get('for') == 'Female'), ('For men', lambda r: r.get('for') == 'Male'),
                       ('For anyone (or not stated)', lambda r: r.get('for') not in ('Female', 'Male'))):
            pl = [r for r in live if f(r)]
            rows.append([lab, str(len(pl)), M([r['rent'] for r in pl if r['kind'] == ROOM and r.get('rent')])])
        return {'caption': 'Who the places are for', 'columns': ['Places', 'Count', 'Typical single-room rent'], 'rows': rows, 'note': ''}
    if name == 'move_in':
        soon = today + dt.timedelta(days=3)
        nm = (today.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
        nm2 = (nm + dt.timedelta(days=32)).replace(day=1)
        ds = [_date(r.get('avail')) for r in live]
        rows = [['Available now', str(sum(1 for d in ds if d and d <= soon))],
                [f"Later in {today.strftime('%B')}", str(sum(1 for d in ds if d and soon < d < nm))],
                [f"In {nm.strftime('%B')}", str(sum(1 for d in ds if d and nm <= d < nm2))],
                ['Date not given', str(sum(1 for d in ds if not d))]]
        return {'caption': 'When places are free to move in', 'columns': ['Move-in', 'Places'], 'rows': rows, 'note': ''}
    if name == 'kinds':
        rows = []
        for lab, k in (('Room in a shared flat', ROOM), ('Whole flat', FLAT), ('PG or co-living', PG)):
            pl = [r for r in live if r['kind'] == k]
            dm = [r['depositAmt'] / r['rent'] for r in pl if r.get('rent') and r.get('depositAmt')]
            mo = round(st.median(dm) * 2) / 2 if len(dm) >= 5 else None
            rows.append([lab, str(len(pl)), M([r['rent'] for r in pl if r.get('rent')]), f'{mo:g} months' if mo else TF])
        return {'caption': 'Live places by type', 'columns': ['Type', 'Places', 'Typical rent a month', 'Typical deposit'], 'rows': rows,
                'note': 'Whole-flat rent is for the whole flat.'}
    raise KeyError(name)

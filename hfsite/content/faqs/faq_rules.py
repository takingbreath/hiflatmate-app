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

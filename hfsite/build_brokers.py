"""Build the B2B broker pages (owner, 1 Dec 2026; plan docs/strategy/broker-plan-2026-12-01.md, contracts
docs/strategy/broker-build-contracts.md):

  /brokers/        landing (brokers.tpl.html): hero animation, proof strip, product views, calculator, pricing, API, FAQ
  /brokers/app/    dashboard shell (assets/brokers.js draws it from the /api/broker/* endpoints)
  /brokers/api/    API documentation
  /brokers/terms/  broker terms (placeholder text; the owner's lawyer replaces it)

the proof numbers, the product views (real public facts, contact values masked) and the API example. Works without the
feed: the proof strip is left out and the views use clearly generic examples.
Rules: every page noindex,nofollow; no sitemap entry; no link from tenant pages; never the word for the listing source.
HF_BROKER_FEED and HF_BROKER_OUT override the feed path and the output folder (local checks)."""
import datetime as dt, hashlib, html, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
FEED = os.environ.get('HF_BROKER_FEED', os.path.join(HERE, 'server', 'broker_feed.json'))
OUT = os.environ.get('HF_BROKER_OUT', os.path.join(HERE, 'brokers'))
CYCLE = 8.0   # seconds of one hero animation loop
esc = lambda s: html.escape(str(s if s is not None else ''), quote=True)


def ver(rel):
    try: return hashlib.sha1(open(os.path.join(HERE, rel), 'rb').read()).hexdigest()[:8]
    except OSError: return '0'


def inr(n):
    """₹ with Indian digit grouping: 120000 -> ₹1,20,000."""
    n = int(round(n)); s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r'(\d)(?=(\d\d)+$)', r'\1,', head)
        s = head + ',' + tail
    return ('-' if n < 0 else '') + '₹' + s


def load_feed():
    try:
        with open(FEED, encoding='utf-8') as f: d = json.load(f)
        return d if isinstance(d.get('places'), dict) else None
    except (OSError, ValueError): return None


# ---------- shared page parts ----------
def head(title, desc):
    return f'''<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="noindex,nofollow">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="/assets/fonts.css">
<link rel="stylesheet" href="/assets/brokers.css?v={ver('assets/brokers.css')}">
<script>(function(c,l,a,r,i,t,y){{c[a]=c[a]||function(){{(c[a].q=c[a].q||[]).push(arguments)}};t=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);}})(window,document,"clarity","script","");</script>
<script src="/assets/an.js?v={ver('assets/an.js')}" defer></script>'''


def header():
    return '''<header class="bh"><div class="wrap">
<a class="blogo" href="/brokers/" aria-label="HiFlatmate for brokers"><span class="hi">hi</span>flatmate<span class="tag">for brokers</span></a>
<nav class="bnav" aria-label="Broker pages"><a class="hide-s" href="/brokers/#how">How it works</a><a class="hide-s" href="/brokers/#pricing">Pricing</a><a href="/brokers/api/">API</a><a href="/login/?next=/brokers/app/" data-login-link>Log in</a></nav>
</div></header>'''


def footer():
    return '''<footer class="bf"><div class="wrap cols">
<div><p><b>HiFlatmate for brokers</b> is a service of Peereve Technologies Private Limited.<br>
Registered office: 176F, Sainik Colony, Jammu, 180011, India.<br>Corporate office: Gali 1, Sector 21, Noida, 201301, India.<br>
GSTIN 01AANCP6432F1ZM · <a href="mailto:support@hiflatmate.com">support@hiflatmate.com</a></p></div>
<nav aria-label="Legal"><a href="/brokers/terms/">Broker terms</a><a href="/brokers/api/">API docs</a><a href="/privacy/">Privacy</a><a href="/refund/">Refund policy</a></nav>
</div></footer>'''


def scripts():
    return f'<script src="/assets/brokers.js?v={ver("assets/brokers.js")}" defer></script>'


def page(title, desc, bpage, body):
    return f'''<!doctype html>
<html lang="en">
<head>
{head(title, desc)}
</head>
<body data-bpage="{bpage}">
{header()}
{body}
{footer()}
{scripts()}
</body>
</html>
'''


# ---------- hero animation: inline SVG + CSS keyframes ----------
def keyframes(name, frames):
    """frames: [(seconds, 'css;css')] -> @keyframes with percentages of CYCLE."""
    parts = []
    for t, css in frames:
        parts.append(f'{round(t / CYCLE * 100, 2)}%{{{css}}}')
    return f'@keyframes {name}{{{"".join(parts)}}}'


def chip_svg(x, y, text, kind):
    fill, stroke, color = {'new': ('#fff0f3', '#ffd0da', '#232946'), 'ok': ('#e9f6ef', '#cde9da', '#1f7a4d'),
                           'soft': ('#f6f6fa', '#e7e8ef', '#232946')}[kind]
    w = round(len(text) * 5.9 + 14)
    return (f'<rect x="{x}" y="{y}" width="{w}" height="17" rx="8.5" fill="{fill}" stroke="{stroke}"/>'
            f'<text class="chipt" x="{x + 7}" y="{y + 12}" fill="{color}">{esc(text)}</text>'), w


def hero_animation():
    X, W, H, Y0, STEP = 16, 328, 46, 26, 54
    cards = [  # (title, sub, broker?, chips)
        ('Room in 3 BHK · HSR Layout · ₹16,000', 'Posted 40 min ago', False, [('New today', 'new')]),
        ('10+ flats in all areas · brokerage applies', 'Posted today', True, []),
        ('2 BHK whole flat · Bellandur · ₹34,000', '12 days on market', False, [('Reposted 3×', 'soft'), ('Rent ↓ ₹2,000', 'ok')]),
        ('Bachelor flats in 20+ societies · call now', 'Posted today', True, []),
        ('1 BHK whole flat · Whitefield · ₹22,000', 'Posted 3 h ago', False, [('Phone ✓', 'ok')]),
    ]
    shift = {2: -54, 4: -108}
    hit = {1: 2.45, 3: 2.85}
    css, svg = [], []
    svg.append('<text class="lbl" x="16" y="15">NEW POSTS</text>')
    chip_i = 0
    for i, (title, sub, broker, chips) in enumerate(cards):
        y = Y0 + STEP * i; a = 0.2 + 0.25 * i
        g = [f'<g class="c c{i}">', f'<rect x="{X}" y="{y}" width="{W}" height="{H}" rx="10" fill="#fff" stroke="#e7e8ef"/>',
             f'<circle cx="{X + 18}" cy="{y + 23}" r="9" fill="#e7e8ef"/>',
             f'<text class="ct" x="{X + 36}" y="{y + 19}">{esc(title)}</text>',
             f'<text class="cs" x="{X + 36}" y="{y + 36}">{esc(sub)}</text>']
        cx = X + 144
        for text, kind in chips:
            s, w = chip_svg(cx, y + 24, text, kind)
            g.append(f'<g class="ch ch{chip_i}">{s}</g>')
            t0 = 4.5 + 0.15 * chip_i
            css.append(keyframes(f'hch{chip_i}', [(0, 'opacity:0'), (t0, 'opacity:0'), (t0 + 0.25, 'opacity:1'), (7.5, 'opacity:1'), (7.9, 'opacity:0'), (8, 'opacity:0')]))
            css.append(f'.ha .ch{chip_i}{{animation:hch{chip_i} 8s linear infinite}}')
            cx += w + 6; chip_i += 1
        if broker:
            g.append(f'<g class="bo bo{i}"><rect x="{X}" y="{y}" width="{W}" height="{H}" rx="10" fill="#fdecef" stroke="#f6c9d1"/>'
                     f'<text class="ct" x="{X + 36}" y="{y + 28}" style="fill:#b3364b">Broker post removed</text>'
                     f'<path d="M{X + 14} {y + 18} l10 10 M{X + 24} {y + 18} l-10 10" stroke="#b3364b" stroke-width="2"/></g>')
            h = hit[i]
            css.append(keyframes(f'hbo{i}', [(0, 'opacity:0'), (h, 'opacity:0'), (h + 0.15, 'opacity:1'), (8, 'opacity:1')]))
            css.append(f'.ha .bo{i}{{opacity:1;animation:hbo{i} 8s linear infinite}}')
            css.append(keyframes(f'hc{i}', [(0, 'opacity:0;transform:translateY(-16px)'), (a, 'opacity:0;transform:translateY(-16px)'),
                                             (a + 0.4, 'opacity:1;transform:translateY(0)'), (3.4, 'opacity:1;transform:translateY(0)'),
                                             (3.8, 'opacity:0;transform:translateY(0)'), (8, 'opacity:0;transform:translateY(0)')]))
            css.append(f'.ha .c{i}{{opacity:0}}')
        else:
            s = shift.get(i, 0)
            fr = [(0, 'opacity:0;transform:translateY(-16px)'), (a, 'opacity:0;transform:translateY(-16px)'),
                  (a + 0.4, 'opacity:1;transform:translateY(0)')]
            if s: fr += [(3.9, 'opacity:1;transform:translateY(0)'), (4.4, f'opacity:1;transform:translateY({s}px)')]
            fr += [(7.5, f'opacity:1;transform:translateY({s}px)'), (7.9, f'opacity:0;transform:translateY({s}px)'), (8, f'opacity:0;transform:translateY({s}px)')]
            css.append(keyframes(f'hc{i}', fr))
            if s: css.append(f'.ha .c{i}{{transform:translateY({s}px)}}')
        css.append(f'.ha .c{i}{{animation:hc{i} 8s linear infinite}}')
        g.append('</g>')
        svg.append(''.join(g))
    # the broker filter line sweeps down over the cards
    svg.append('<g class="fl"><line x1="8" y1="20" x2="352" y2="20" stroke="#e0768e" stroke-width="2.5" stroke-dasharray="6 4"/>'
               '<rect x="262" y="10" width="90" height="20" rx="10" fill="#e0768e"/><text class="chipt" x="273" y="24" fill="#fff">Broker filter</text></g>')
    css.append(keyframes('hfl', [(0, 'opacity:0;transform:translateY(0)'), (2.0, 'opacity:0;transform:translateY(0)'), (2.1, 'opacity:1;transform:translateY(0)'),
                                 (3.1, 'opacity:1;transform:translateY(270px)'), (3.3, 'opacity:0;transform:translateY(270px)'), (8, 'opacity:0;transform:translateY(270px)')]))
    css.append('.ha .fl{opacity:0;animation:hfl 8s linear infinite}')
    # flows from the kept cards to three outputs
    ends = [68, 180, 292]
    for k, ex in enumerate(ends):
        svg.append(f'<path class="fw fw{k}" d="M180 186 C180 244, {ex} 238, {ex} 296" fill="none" stroke="#232946" stroke-width="1.6" pathLength="1" stroke-dasharray="1"/>')
        css.append(keyframes(f'hfw{k}', [(0, 'opacity:0;stroke-dashoffset:1'), (5.0, 'opacity:0;stroke-dashoffset:1'), (5.05, 'opacity:1;stroke-dashoffset:1'),
                                         (5.6, 'opacity:1;stroke-dashoffset:0'), (7.5, 'opacity:1;stroke-dashoffset:0'), (7.9, 'opacity:0;stroke-dashoffset:0'), (8, 'opacity:0;stroke-dashoffset:0')]))
        css.append(f'.ha .fw{k}{{stroke-dashoffset:0;animation:hfw{k} 8s linear infinite}}')
    oy = 300
    out0 = ('<g class="o o0"><rect x="16" y="300" width="104" height="130" rx="10" fill="#fff" stroke="#cfd2de"/>'
            '<text class="lbl" x="26" y="318">DASHBOARD</text>'
            + ''.join(f'<rect x="26" y="{330 + 24 * r}" width="{60 - 8 * r}" height="7" rx="3.5" fill="#d9dbe6"/>'
                      f'<rect x="26" y="{341 + 24 * r}" width="34" height="7" rx="3.5" fill="{["#ffd0da", "#cde9da", "#e7e8ef", "#cde9da"][r]}"/>'
                      f'<rect x="92" y="{330 + 24 * r}" width="18" height="7" rx="3.5" fill="#232946"/>' for r in range(4)) + '</g>')
    out1 = ('<g class="o o1"><rect x="128" y="300" width="104" height="130" rx="10" fill="#fff" stroke="#cfd2de"/>'
            '<text class="lbl" x="138" y="318">EXCEL</text><rect x="138" y="326" width="84" height="14" fill="#eef5f0" stroke="#dfe3e8"/>'
            + ''.join(f'<rect x="138" y="{340 + 14 * r}" width="84" height="14" fill="#fff" stroke="#dfe3e8"/>' for r in range(5))
            + '<line x1="166" y1="326" x2="166" y2="410" stroke="#dfe3e8"/><line x1="194" y1="326" x2="194" y2="410" stroke="#dfe3e8"/></g>')
    js_lines = ['{', ' "rent": 34000,', ' "reposts": 3,', ' "has_phone": true', '}']
    out2 = ('<g class="o o2"><rect x="240" y="300" width="104" height="130" rx="10" fill="#151a33"/>'
            '<text class="lbl" x="250" y="318" style="fill:#ffb4c4">API</text>'
            + ''.join(f'<text class="mono" x="250" y="{338 + 15 * r}" xml:space="preserve">{esc(l)}</text>' for r, l in enumerate(js_lines)) + '</g>')
    svg += [out0, out1, out2]
    for k in range(3):
        t0 = 5.4 + 0.15 * k
        css.append(keyframes(f'ho{k}', [(0, 'opacity:0;transform:translateY(10px)'), (t0, 'opacity:0;transform:translateY(10px)'),
                                        (t0 + 0.4, 'opacity:1;transform:translateY(0)'), (7.5, 'opacity:1;transform:translateY(0)'),
                                        (7.9, 'opacity:0;transform:translateY(0)'), (8, 'opacity:0;transform:translateY(0)')]))
        css.append(f'.ha .o{k}{{animation:ho{k} 8s linear infinite}}')
    # base styles are the last frame; animations run only for people who allow motion
    anim = [c for c in css if c.startswith('@keyframes') or 'animation:' in c]
    base = [re.sub(r';?animation:[^;}]*', '', c) for c in css if not c.startswith('@keyframes')]
    base = [b for b in base if not re.search(r'\{\s*\}$', b)]
    style = ('<style>' + ''.join(base) + '@media (prefers-reduced-motion:no-preference){'
             + ''.join(c for c in anim) + '}</style>')
    return (style + '<svg class="ha" viewBox="0 0 360 440" xmlns="http://www.w3.org/2000/svg" aria-hidden="true" focusable="false">'
            + ''.join(svg) + '</svg>')


# ---------- product views from the feed (public facts only; contacts masked) ----------
KIND_SHORT = {'Room in shared flat': 'Room in shared flat', 'Whole flat for rent': 'Whole flat', 'PG / co-living': 'PG'}
EXAMPLES = [
    {'place_id': 'ex1', 'title': 'Room in a 3 BHK in HSR Layout', 'kind': 'Room in shared flat', 'area': 'HSR Layout', 'bhk': 3, 'rent': 16000,
     'posted': '', 'days_on_market': 0, 'reposts': 1, 'rent_change': None, 'has_phone': True, 'status': 'live', 'closed': None},
    {'place_id': 'ex2', 'title': '2 BHK whole flat in Bellandur', 'kind': 'Whole flat for rent', 'area': 'Bellandur', 'bhk': 2, 'rent': 34000,
     'posted': '', 'days_on_market': 12, 'reposts': 3, 'rent_change': -2000, 'has_phone': True, 'status': 'live', 'closed': None},
    {'place_id': 'ex3', 'title': 'Room in a 2 BHK in Marathahalli', 'kind': 'Room in shared flat', 'area': 'Marathahalli', 'bhk': 2, 'rent': 14500,
     'posted': '', 'days_on_market': 4, 'reposts': 2, 'rent_change': None, 'has_phone': False, 'status': 'live', 'closed': None},
    {'place_id': 'ex4', 'title': '1 BHK whole flat in Whitefield', 'kind': 'Whole flat for rent', 'area': 'Whitefield', 'bhk': 1, 'rent': 22000,
     'posted': '', 'days_on_market': 9, 'reposts': 1, 'rent_change': None, 'has_phone': True, 'status': 'closed', 'closed': {'reason': 'filled', 'at': ''}},
]
CLOSED = {'filled': 'poster said filled', 'deleted': 'post deleted', 'taken': 'reported taken', 'expired': 'expired'}


def bhk_txt(b):
    if b in (None, ''): return ''
    s = str(b).upper().replace(' ', '')
    return s if 'BHK' in s or 'RK' in s else s + ' BHK'


def chips(p, built):
    out = []
    if p.get('status') == 'closed' and p.get('closed'):
        c = p['closed']; out.append(('closed', 'Closed: ' + CLOSED.get(c.get('reason'), c.get('reason') or 'closed')))
    elif (p.get('days_on_market') or 0) <= 1:
        out.append(('new', 'New today'))
    if (p.get('reposts') or 1) > 1: out.append(('', f"Reposted {p['reposts']}×"))
    rc = p.get('rent_change')
    if rc: out.append(('down' if rc < 0 else 'up', f"Rent {'↓' if rc < 0 else '↑'} {inr(abs(rc))}"))
    if (p.get('days_on_market') or 0) > 1: out.append(('', f"{p['days_on_market']} days on market"))
    out.append(('ok', 'Phone ✓') if p.get('has_phone') else ('off', 'No phone'))
    return '<div class="chips">' + ''.join(f'<span class="chip {k}">{esc(t)}</span>' for k, t in out) + '</div>'


def pick(feed):
    if not feed: return EXAMPLES, True
    ps = [p for p in feed['places'].values() if isinstance(p, dict) and p.get('status') == 'live' and p.get('rent')]
    ps.sort(key=lambda p: (p.get('posted') or ''), reverse=True)
    out, areas = [], set()
    # one new, one reposted with a rent change, one without phone, one with many days: varied signals
    tests = [lambda p: p.get('has_phone') and (p.get('days_on_market') or 0) <= 1,
             lambda p: (p.get('reposts') or 1) > 1 and (p.get('rent_change') or 0) < 0,
             lambda p: not p.get('has_phone'),
             lambda p: p.get('has_phone') and (p.get('days_on_market') or 0) >= 7]
    for t in tests:
        for p in ps:
            if p['place_id'] in {o['place_id'] for o in out} or p.get('area') in areas: continue
            if t(p): out.append(p); areas.add(p.get('area')); break
    for p in ps:
        if len(out) >= 4: break
        if p['place_id'] not in {o['place_id'] for o in out}: out.append(p)
    return (out or EXAMPLES)[:4], not out


def view_list(ps, built):
    rows = []
    for p in ps:
        meta = ' · '.join(x for x in (KIND_SHORT.get(p.get('kind'), p.get('kind') or ''), bhk_txt(p.get('bhk')), p.get('area') or '') if x)
        rows.append(f'<div class="vrow"><div><div class="t">{esc(p.get("title") or meta)}</div><div class="m">{esc(meta)}</div></div>'
                    f'<div class="r">{inr(p["rent"]) if p.get("rent") else ""}</div>{chips(p, built)}</div>')
    return ''.join(rows)


def view_lead(p):
    meta = ' · '.join(x for x in (KIND_SHORT.get(p.get('kind'), p.get('kind') or ''), p.get('area') or '') if x)
    return (f'<div class="lead"><div class="m muted">{esc(meta)} · {inr(p["rent"]) if p.get("rent") else ""}</div>'
            f'<div class="t" style="font-weight:700;color:var(--navy)">{esc(p.get("title") or meta)}</div>'
            '<div class="muted small" style="margin-top:10px">Poster</div><div class="ph">+91 98xxx xxxxx</div>'
            '<div class="chips"><span class="chip ok">WhatsApp</span><span class="chip">Call</span><span class="chip">Map location</span><span class="chip">Open post</span></div>'
            '<div class="muted small" style="margin-top:12px">Full post</div><div class="skel" style="width:96%"></div><div class="skel" style="width:88%"></div><div class="skel" style="width:70%"></div>'
            '<p class="small muted" style="margin:10px 0 0">Example. Contact masked on this page.</p></div>')


def view_xl(ps):
    head_ = ''.join(f'<th>{h}</th>' for h in ('Place', 'Area', 'Type', 'BHK', 'Rent', 'Phone', 'Days on market', 'Reposts', 'Post link'))
    body = ''.join(
        f'<tr><td>{esc(p["place_id"])}</td><td>{esc(p.get("area") or "")}</td><td>{esc(KIND_SHORT.get(p.get("kind"), p.get("kind") or ""))}</td>'
        f'<td>{esc(bhk_txt(p.get("bhk")))}</td><td class="n">{inr(p["rent"]) if p.get("rent") else ""}</td>'
        f'<td>{"98xxx xxxxx" if p.get("has_phone") else "–"}</td><td class="n">{p.get("days_on_market") or 0}</td>'
        f'<td class="n">{p.get("reposts") or 1}</td><td>Open post</td></tr>' for p in ps)
    return f'<table class="xl"><thead><tr>{head_}</tr></thead><tbody>{body}</tbody></table>'


def view_stats(feed):
    rows = []
    if feed:
        rs = [r for r in feed.get('rent_stats') or [] if r.get('days') == 30 and r.get('median')]
        rs.sort(key=lambda r: -(r.get('n') or 0))
        seen = set()
        for r in rs:
            k = (r.get('area'), r.get('kind'))
            if k in seen: continue
            seen.add(k); rows.append(r)
            if len(rows) >= 5: break
    if not rows:
        rows = [{'area': 'Bellandur', 'kind': 'Room in shared flat', 'bhk': None, 'n': 40, 'p25': 13000, 'median': 15500, 'p75': 18000},
                {'area': 'HSR Layout', 'kind': 'Whole flat for rent', 'bhk': 2, 'n': 22, 'p25': 30000, 'median': 34000, 'p75': 39000}]
    body = ''.join(f'<tr><td>{esc(r.get("area"))}</td><td>{esc(KIND_SHORT.get(r.get("kind"), r.get("kind")))}</td><td>{esc(bhk_txt(r.get("bhk")) or "All")}</td>'
                   f'<td class="n">{r.get("n")}</td><td class="n">{inr(r["p25"])}</td><td class="n"><b>{inr(r["median"])}</b></td><td class="n">{inr(r["p75"])}</td></tr>' for r in rows)
    return ('<table class="xl" style="min-width:440px"><thead><tr><th>Area</th><th>Type</th><th>BHK</th><th>Places</th><th>25%</th><th>Median</th><th>75%</th></tr></thead>'
            f'<tbody>{body}</tbody></table>')


def view_mail(ps):
    p = ps[0]
    lines = ''.join(f'<div class="vrow"><div><div class="t">{esc(q.get("title") or q.get("area"))}</div><div class="m">{esc(q.get("area") or "")} · {"Phone ✓" if q.get("has_phone") else "No phone"}</div></div><div class="r">{inr(q["rent"]) if q.get("rent") else ""}</div></div>' for q in ps[:3])
    return (f'<div class="mailv"><div class="subj">3 new places for your search “{esc(p.get("area") or "your area")}”</div>'
            f'<div class="muted small">Public facts only. Open the contact in your dashboard.</div>{lines}</div>')


def proof(feed):
    pr = (feed or {}).get('proof') or {}
    if not pr: return ''
    stats = []
    if pr.get('live'): stats.append((f"{int(pr['live']):,}", 'places live now'))
    if pr.get('new_7d'): stats.append((f"{int(pr['new_7d']):,}", 'new places in the last 7 days'))
    if pr.get('with_phone_pct') is not None: stats.append((f"{float(pr['with_phone_pct']):.0f}%", 'of live places have a phone number'))
    if pr.get('reposted_pct') is not None: stats.append((f"{float(pr['reposted_pct']):.0f}%", 'of live places were reposted at least once'))
    if not stats: return ''
    when = ''
    try: when = dt.datetime.fromisoformat(feed.get('built')).strftime('%-d %b %Y, %-I:%M %p IST')
    except Exception: pass
    cells = ''.join(f'<div class="s"><div class="n">{esc(n)}</div><div class="l">{esc(l)}</div></div>' for n, l in stats)
    return (f'<section class="proof" data-sec="proof" aria-label="Measured numbers"><div class="wrap">{cells}'
            f'<div class="when">Measured on the live list{(" · " + esc(when)) if when else ""}. Broker posts are not counted.</div></div></section>')


def color_json(s):
    s = esc(s)
    s = re.sub(r'(&quot;[a-z_]+&quot;)(:)', r'<span class="k">\1</span>\2', s)
    return re.sub(r'(:\s*)(&quot;[^&]*&quot;)', r'\1<span class="s">\2</span>', s)


def api_sample(ps):
    p = next((q for q in ps if q.get('has_phone')), ps[0])
    req = ('<span class="c"># 1. Search: free</span>\n'
           f'curl "https://hiflatmate.com/api/v1/places?area={esc((p.get("area") or "Bellandur").replace(" ", "+"))}&amp;has_phone=1" \\\n'
           '  -H "Authorization: Bearer hfk_…"\n\n'
           '<span class="c"># 2. Unlock one place: ₹200 + GST once</span>\n'
           f'curl -X POST https://hiflatmate.com/api/v1/places/{esc(p["place_id"])}/unlock \\\n'
           '  -H "Authorization: Bearer hfk_…"')
    res = {'place_id': p['place_id'], 'area': p.get('area'), 'kind': p.get('kind'), 'rent': p.get('rent'),
           'days_on_market': p.get('days_on_market'), 'reposts': p.get('reposts'), 'rent_change': p.get('rent_change'),
           'status': p.get('status'), 'contacts': {'phones': ['+91 98xxx xxxxx']}, 'post_url': 'https://…',
           'charged_paise': 20000, 'credit_left_paise': 480000}
    return req, color_json(json.dumps(res, indent=2, ensure_ascii=False))


# ---------- pages ----------
def landing(feed):
    built = (feed or {}).get('built') or ''
    ps, _generic = pick(feed)
    req, res = api_sample(ps)
    tpl = open(os.path.join(HERE, 'brokers.tpl.html'), encoding='utf-8').read()
    parts = {'HEAD': head('HiFlatmate for brokers: new owner and flatmate listings in Bangalore',
                          'Every new owner and flatmate listing in Bangalore, broker posts removed. Phone numbers, closed tags, repost signals, rent statistics, Excel export and an API.'),
             'HEADER': header(), 'FOOTER': footer(), 'SCRIPTS': scripts(), 'ANIM': hero_animation(), 'PROOF': proof(feed),
             'VIEW_LIST': view_list(ps, built), 'VIEW_LEAD': view_lead(ps[0]), 'VIEW_XL': view_xl(ps), 'VIEW_STATS': view_stats(feed),
             'VIEW_MAIL': view_mail(ps), 'API_REQ': req, 'API_RES': res}
    for k, v in parts.items(): tpl = tpl.replace('{{' + k + '}}', v)
    assert '{{' not in tpl, 'unfilled placeholder in brokers.tpl.html'
    return tpl


def app_page():
    body = '''<main class="app"><div class="wrap">
<div id="bapp" data-clarity-mask="true"><p class="empty">Loading your dashboard…</p></div>
<noscript><p class="empty">The dashboard needs JavaScript.</p></noscript>
</div></main>'''
    return page('Dashboard · HiFlatmate for brokers', 'Your broker dashboard.', 'app', body)


def api_page():
    rows = [
        ('GET', '/api/v1/places', 'free', 'Search places. Query: <code>updated_since</code>, <code>area</code>, <code>kind</code>, <code>bhk</code>, <code>rent_min</code>, <code>rent_max</code>, <code>status</code> (live, closed, all), <code>has_phone</code> (1 or 0), <code>cursor</code>. 100 places per page.'),
        ('GET', '/api/v1/places/{place_id}', 'free', 'One place: public facts and signals.'),
        ('POST', '/api/v1/places/{place_id}/unlock', '₹200 / ₹100 once', 'Contact, full text, location and <code>post_url</code>. The same call again returns the same data for free. Send an <code>Idempotency-Key</code> header to retry safely.'),
        ('POST', '/api/v1/unlock', 'sum', 'Body <code>{"place_ids": [...], "max_spend": 100000}</code>, up to 50 ids. Per id: the data, or a reason: <code>closed</code>, <code>held</code>, <code>insufficient_balance</code>.'),
        ('GET', '/api/v1/unlocked', 'free', 'Places this account already opened. Query: <code>since</code>.'),
        ('GET', '/api/v1/stats/rent', 'free', 'Rent statistics. Query: <code>area</code>, <code>kind</code>, <code>bhk</code>, <code>days</code> (30 or 90).'),
        ('GET', '/api/v1/account', 'free', 'Credit balance with expiry dates, leads left on an annual plan, key details.'),
        ('GET', '/api/v1/ledger', 'free', 'Every top-up and charge. Query: <code>since</code>.'),
    ]
    table = ''.join(f'<tr><td><code>{m}</code></td><td><code>{esc(p)}</code></td><td>{c}</td><td>{d}</td></tr>' for m, p, c, d in rows)
    errors = ''.join(f'<tr><td><code>{c}</code></td><td>{d}</td></tr>' for c, d in (
        ('401', 'The key is missing, wrong or revoked.'), ('402', 'Not enough credit (or leads) for this unlock.'),
        ('404', 'Unknown place id.'), ('409', 'The place is closed or held for review. Nothing is charged.'),
        ('429', 'More than 60 requests a minute on this key. Wait for <code>Retry-After</code> seconds.')))
    fields = ''.join(f'<tr><td><code>{f}</code></td><td>{d}</td></tr>' for f, d in (
        ('place_id', 'Permanent id of the place. Reposts of the same place keep it.'), ('status', '<code>live</code> or <code>closed</code>.'),
        ('closed', 'null, or <code>{"reason": "filled|deleted|taken|expired", "at": "YYYY-MM-DD"}</code>.'),
        ('kind, area, bhk, rent, deposit, furn, for, avail', 'Public facts of the place.'),
        ('posted, first_posted', 'Time of the newest post and of the first post of the place (IST).'),
        ('days_on_market', 'Days since the first post (for a closed place: until it closed).'),
        ('reposts, last_repost', 'Number of posts of the place and the date of the last one.'),
        ('rent_first, rent_change', 'Rent in the first post, and the change since then.'),
        ('has_phone', 'true when the poster gave a phone number. An unlock of such a place costs ₹200; else ₹100.'),
        ('contacts, text, location, post_url', 'Only in an unlock answer: phone, WhatsApp, email and links the poster gave, the full post, the map location when given, and the link to the post.')))
    unlock = json.dumps({'place_id': 'rpwzjq', 'status': 'live', 'area': 'Bellandur', 'kind': 'Whole flat for rent', 'bhk': 2, 'rent': 34000,
                         'days_on_market': 12, 'reposts': 3, 'rent_change': -2000, 'has_phone': True,
                         'contacts': {'people': [{'name': 'R. K.', 'phone': '98xxxxxxxx', 'role': 'owner'}], 'phones': ['98xxxxxxxx']},
                         'text': '2 BHK in … (full post)', 'location': {'lat': 12.9, 'lng': 77.6, 'maps': 'https://…'},
                         'post_url': 'https://…', 'charged_paise': 20000, 'credit_left_paise': 480000}, indent=2, ensure_ascii=False)
    body = f'''<main class="doc"><div class="wrap narrow">
<span class="eyebrow">API · version 1</span>
<h1>HiFlatmate API for brokers</h1>
<p class="lead muted" style="font-size:18px">The same places, signals and contacts as the dashboard, in your own system. Search is free. You pay only to unlock a contact, and each place is charged once.</p>
<div class="note"><b>Pricing.</b> ₹200 per place with a phone number, ₹100 per place without one, plus 18% GST. Prepaid credits from ₹5,000 + GST, valid 365 days from each top-up; the oldest credit is used first. An annual-plan account uses its leads first, then credits. <a href="/brokers/app/?buy=credits" data-cta="docs_credits">Add credits</a></div>
<h2>Start</h2>
<ol><li>Log in to the <a href="/brokers/app/">dashboard</a> and add your billing details.</li><li>Add credits.</li><li>Create a key in <b>Account → API keys</b>. The key shows once; keep it secret.</li></ol>
<h2>Authentication</h2>
<p>Base URL <code>https://hiflatmate.com/api/v1/</code>. Send the key in every request:</p>
<pre class="code">Authorization: Bearer hfk_…</pre>
<p>Answers are JSON. Rate limit: 60 requests a minute per key.</p>
<h2>Endpoints</h2>
<div class="tbl"><table><thead><tr><th>Method</th><th>Path</th><th>Cost</th><th>What it does</th></tr></thead><tbody>{table}</tbody></table></div>
<h2>Examples</h2>
<h3>Search places with a phone number in an area</h3>
<pre class="code">curl "https://hiflatmate.com/api/v1/places?area=Bellandur&amp;has_phone=1&amp;status=live" \\
  -H "Authorization: Bearer hfk_…"</pre>
<p>The answer has <code>places</code> and <code>next_cursor</code>. Send <code>cursor=&lt;next_cursor&gt;</code> for the next page. To get only what changed, send <code>updated_since</code> with the time of your last call.</p>
<h3>Unlock one place</h3>
<pre class="code">curl -X POST https://hiflatmate.com/api/v1/places/rpwzjq/unlock \\
  -H "Authorization: Bearer hfk_…" \\
  -H "Idempotency-Key: 6f1c0c1e-unlock-rpwzjq"</pre>
<pre class="code">{color_json(unlock)}</pre>
<p class="small muted">Example answer; contact values are masked here.</p>
<h3>Unlock many places with a spending limit</h3>
<pre class="code">curl -X POST https://hiflatmate.com/api/v1/unlock \\
  -H "Authorization: Bearer hfk_…" -H "Content-Type: application/json" \\
  -d '{{"place_ids": ["rpwzjq", "886hwe"], "max_spend": 50000}}'</pre>
<p><code>max_spend</code> is in paise. The call stops before it would spend more.</p>
<h3>Check your balance</h3>
<pre class="code">curl https://hiflatmate.com/api/v1/account -H "Authorization: Bearer hfk_…"</pre>
<h2>Place fields</h2>
<div class="tbl"><table><thead><tr><th>Field</th><th>Meaning</th></tr></thead><tbody>{fields}</tbody></table></div>
<h2>Errors</h2>
<div class="tbl"><table><thead><tr><th>Code</th><th>Meaning</th></tr></thead><tbody>{errors}</tbody></table></div>
<h2>Rules</h2>
<ul><li>Each place is charged once per account. A repost of the same place keeps its <code>place_id</code> and costs nothing more.</li>
<li>Closed and held places cannot be unlocked, and nothing is charged.</li>
<li>Prices are in paise in every answer (₹200 = <code>20000</code>).</li>
<li>Use of the data follows the <a href="/brokers/terms/">broker terms</a>.</li></ul>
<p>Questions: <a href="mailto:support@hiflatmate.com">support@hiflatmate.com</a></p>
</div></main>'''
    return page('API docs · HiFlatmate for brokers', 'HiFlatmate API for brokers: search, unlock contacts, rent statistics. ₹200 / ₹100 + GST per place, charged once.', 'api', body)


def terms_page():
    body = '''<main class="doc"><div class="wrap narrow">
<span class="eyebrow">Broker terms</span>
<h1>Terms for HiFlatmate for brokers</h1>
<p class="muted">Last updated: 1 December 2026. Draft: these terms will be replaced by the final text from our lawyer.</p>
<div class="note">These terms apply to the broker plans and the API. The general <a href="/terms/">terms of use</a> and the <a href="/privacy/">privacy policy</a> also apply.</div>
<h2>1. Who we are</h2>
<p>The service is run by Peereve Technologies Private Limited ("we"). Registered office: 176F, Sainik Colony, Jammu, 180011, India. GSTIN 01AANCP6432F1ZM. Contact: support@hiflatmate.com.</p>
<h2>2. What you buy</h2>
<p><b>Annual plan.</b> Access to the broker dashboard for 365 days from payment, with 250 leads. A lead is one place whose contact you open. A place with a phone number uses one lead; a place without a phone number uses half a lead. A place counts once per account. Unused leads end with the plan. The plan does not renew by itself.</p>
<p><b>Credits.</b> Prepaid credits for the API and for leads after the annual plan's leads. A place with a phone number costs ₹200, a place without one ₹100. Each top-up stays valid for 365 days from the payment; the oldest credit is used first.</p>
<p><b>Price.</b> The annual price shown at checkout applies to your purchase. The price for new buyers rises by ₹5,000 after every three sales. If you renew before your end date, you keep the price you first paid.</p>
<h2>3. Taxes and invoices</h2>
<p>All prices are without GST. GST at 18% is added at checkout. We issue a tax invoice for every payment with the company name, GSTIN (optional) and billing state you give us. You are responsible for these details being correct.</p>
<h2>4. Refunds</h2>
<p>Leads and credits that were used are not refunded. Unused credits and unused leads are not refunded. If we take a payment or a charge and do not deliver the data for it, we refund that payment or charge. Write to support@hiflatmate.com.</p>
<h2>5. One account, one person</h2>
<p>An account is for one person with one verified phone number. Do not share your login. We may limit active sessions. An API key belongs to its account; keep it secret and revoke it if it is exposed.</p>
<h2>6. Use of the data</h2>
<ul><li>Use the data only to offer rental services to your own clients.</li>
<li>Do not publish, resell or share exported data or contacts with the public or with other businesses.</li>
<li>Follow the law when you contact people, including the rules on telemarketing and personal data.</li>
<li>Stop contacting a person who asks you to stop.</li></ul>
<h2>7. What we do not promise</h2>
<p>Listings are posted by owners and flatmates. We remove posts that look like broker posts by rules, and we show a closed tag when we know a place is closed. We do not check identities, visit flats or promise that a place is still available or that a contact will answer.</p>
<h2>8. Suspension</h2>
<p>We may suspend an account that breaks these terms, for example by sharing a login, reselling data or misusing contacts. Paid amounts for the remaining time are not refunded in that case.</p>
<h2>9. Law</h2>
<p>These terms follow the laws of India.</p>
</div></main>'''
    return page('Broker terms · HiFlatmate for brokers', 'Terms for HiFlatmate broker plans and the API.', 'terms', body)


def write(rel, text):
    path = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: f.write(text)
    os.replace(tmp, path)


def main():
    feed = load_feed()
    pages = {'index.html': landing(feed), 'app/index.html': app_page(), 'api/index.html': api_page(), 'terms/index.html': terms_page()}
    for rel, text in pages.items():
        assert 'facebook' not in text.lower(), f'source word in /brokers/{rel}'
        assert 'noindex' in text, rel
        write(rel, text)
    print(f'broker pages: {len(pages)} written to {os.path.relpath(OUT, HERE)} (feed: {"yes" if feed else "missing, examples used"})')


if __name__ == '__main__':
    main()

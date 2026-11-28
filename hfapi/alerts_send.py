"""Email new matching places to saved HiFlatmate alerts.
Run by hiflatmate-alerts.timer as user hiflatmate. Sends each place to an alert at most once (table alert_sent).
Only places posted after the alert was made count. Up to 10 places per email."""
import hashlib, hmac, html, json, math, os, sqlite3, sys, time
from contextlib import closing
from datetime import datetime
from zoneinfo import ZoneInfo

BASE = os.environ.get('HF_BASE', './local-data')
SITE = os.environ.get('HF_SITE', 'https://hiflatmate.com')
DATA = os.environ.get('HF_DATA', os.path.join(BASE, 'data', 'data.json'))   # private since 29 Nov 2026
ENV = {}
try:
    with open(f'{BASE}/.env') as config_file:
        for line in config_file:
            if '=' in line and not line.startswith('#'):
                k, v = line.rstrip('\n').split('=', 1); ENV[k] = v
except (PermissionError, FileNotFoundError):
    # systemd reads the root-only file through EnvironmentFile before dropping privileges.
    if not os.environ.get('SESSION_SECRET'):
        raise RuntimeError('HiFlatmate service configuration is unavailable.') from None
E = lambda k, d='': ENV.get(k) or os.environ.get(k) or d
IST = ZoneInfo('Asia/Kolkata')
OFFER = {'Room in shared flat', 'Whole flat for rent', 'PG / co-living'}
DRY = '--dry' in sys.argv


def km(a, b, c, d):
    p = math.pi / 180
    x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))


def posted_ts(r):
    try: return datetime.strptime(r['posted'][:16], '%Y-%m-%dT%H:%M').replace(tzinfo=IST).timestamp()
    except Exception: return 0


def has(r, m):
    tags = r.get('tags') or []
    if m == 'Attached bath': return r.get('bath') == 'Attached'
    if m == 'Furnished': return r.get('furn') == 'Fully furnished'
    if m == 'Pets at home': return 'Pets at home' in tags or 'Pet friendly' in tags
    return m in tags


def matches(r, f):
    """The same rules as the search app (match() in app.tpl.html), for the filters an alert stores."""
    if r.get('kind') not in OFFER: return False
    if f.get('areas') and r.get('loc') not in f['areas']: return False
    if f.get('max') and not (r.get('rent') and r['rent'] <= f['max']): return False
    g = f.get('for')
    if g and r.get('kind') != 'Whole flat for rent':
        if g == 'Any' and r.get('for') != 'Any': return False
        if g != 'Any' and r.get('for') not in (g, 'Any'): return False
    if f.get('kinds') and r.get('kind') not in f['kinds']: return False
    if f.get('dep') and not (r.get('depositAmt') and r['depositAmt'] <= f['dep']): return False
    if f.get('noDate') is False and not r.get('avail'): return False
    if f.get('by'):
        lim = datetime.now(IST).strftime('%Y-%m-%d') if f['by'] == 'now' else f['by']
        if r.get('avail') and r['avail'] > lim: return False
    if f.get('bhk') and r.get('bhk') not in f['bhk']: return False
    if f.get('homes') and r.get('home') not in f['homes']: return False
    if f.get('vibes') and r.get('vgroup') not in f['vibes']: return False
    if f.get('must') and not all(has(r, m) for m in f['must']): return False
    if f.get('q'):
        hay = ' '.join(str(r.get(k) or '') for k in ('area', 'loc', 'soc', 'summary', 'quote', 'mabout', 'vtag')) + ' ' + ' '.join(r.get('tags') or [])
        if not all(w in hay.lower() for w in f['q'].lower().split()): return False
    n = f.get('near')
    if n and n.get('lat') is not None:
        if r.get('lat') is None or km(r['lat'], r['lng'], n['lat'], n['lng']) > float(n.get('radius') or 5): return False
    return True


def describe(f):
    """Short words for what an alert covers, for emails."""
    p = []
    if f.get('areas'): p.append(', '.join(f['areas']))
    if f.get('near'): p.append(f"{f['near'].get('radius') or 5:g} km of {f['near'].get('name')}")
    if f.get('max'): p.append(f"up to Rs {f['max']:,}")
    if f.get('dep'): p.append(f"deposit up to Rs {f['dep']:,}")
    if f.get('for'): p.append({'Female':'for women','Male':'for men','Any':'open to all'}.get(f['for'], 'preference not stated'))
    if f.get('by'): p.append('available now' if f['by'] == 'now' else 'move in by ' + f['by'])
    for k in ('kinds', 'bhk', 'homes', 'vibes', 'must'):
        if f.get(k): p.append(', '.join(f[k]))
    if f.get('q'): p.append('"' + f['q'] + '"')
    return ' · '.join(p) or 'all of Bangalore'


def off_link(aid):
    t = hmac.new(E('SESSION_SECRET').encode(), f'alert-off:{aid}'.encode(), hashlib.sha256).hexdigest()[:32]
    return f'{SITE}/api/alerts/off?a={aid}&t={t}'


def send_mail(to, subject, body_html, body_text):
    import boto3
    ses = boto3.client('sesv2', region_name=E('AWS_REGION', 'ap-south-1'), aws_access_key_id=E('AWS_ACCESS_KEY_ID'), aws_secret_access_key=E('AWS_SECRET_ACCESS_KEY'))
    ses.send_email(FromEmailAddress=E('MAIL_FROM', 'HiFlatmate <alerts@hiflatmate.com>'), Destination={'ToAddresses': [to]}, ReplyToAddresses=['support@hiflatmate.com'],
                   Content={'Simple': {'Subject': {'Data': subject}, 'Body': {'Html': {'Data': body_html}, 'Text': {'Data': body_text}}}})


def email_for(aid, f, places):
    esc = html.escape
    what = ', '.join(f.get('areas') or []) or (f['near']['name'] if f.get('near') else 'Bangalore')
    full = describe(f)
    n = len(places)
    subject = f'{n} new {"place" if n == 1 else "places"} for you: {what}'
    items, lines = [], []
    for r in places:
        url = SITE + LIVE_URL[r['id']] if r['id'] in LIVE_URL else f'{SITE}/app/?open={r["id"]}'
        rent = f'₹{r["rent"]:,}/mo' if r.get('rent') else 'Rent not given'
        title = f'{r.get("kind") or "Place"} · {r.get("loc") or ""}'.strip(' ·')
        extra = f'{r["metroKm"]} km to {r["metro"]} metro' if r.get('metro') else ''
        items.append(f'<tr><td style="padding:12px 0;border-bottom:1px solid #D4D8F0"><a href="{url}" style="color:#232946;font-weight:700;font-size:16px;text-decoration:none">{esc(rent)} · {esc(title)}</a>'
                     f'<div style="color:#444;font-size:14px;margin-top:4px">{esc(r.get("summary") or "")}</div>'
                     f'<div style="color:#777;font-size:12px;margin-top:4px">{esc(r.get("availText") or "")}{" · " if extra and r.get("availText") else ""}{esc(extra)}</div></td></tr>')
        lines.append(f'- {rent} · {title}: {url}')
    off = off_link(aid)
    body_html = (f'<div style="font-family:Arial,sans-serif;max-width:560px;margin:auto;color:#232946">'
                 f'<p style="font-size:18px;font-weight:700">New places that match your alert</p><p style="color:#555;font-size:14px;margin-top:-6px">{esc(full)}</p>'
                 f'<table style="width:100%;border-collapse:collapse">{"".join(items)}</table>'
                 f'<p style="margin-top:18px"><a href="{SITE}/app/" style="background:#EEBBC3;color:#232946;padding:10px 16px;font-weight:700;text-decoration:none;border:2px solid #232946">See all places</a></p>'
                 f'<p style="color:#777;font-size:12px;margin-top:24px">Good places go fast, so message early. You get this email because you made an alert on HiFlatmate. '
                 f'<a href="{off}" style="color:#777">Stop this alert</a>.<br>HiFlatmate, a service of Peereve Technologies Private Limited, Jammu, India.</p></div>')
    body_text = f'New places that match your alert ({what}):\n\n' + '\n'.join(lines) + f'\n\nSee all places: {SITE}/app/\nStop this alert: {off}\n'
    return subject, body_html, body_text


LIVE_URL = {}


def main():
    try: LIVE_URL.update(json.load(open(f'{BASE}/data/places_live.json')))
    except Exception: pass
    rows = json.load(open(DATA))['rows']
    sent_emails = 0
    with closing(sqlite3.connect(f'{BASE}/data/hiflatmate.db', timeout=10)) as c:
        c.row_factory = sqlite3.Row
        c.execute('CREATE TABLE IF NOT EXISTS alert_mail(alert_id INTEGER, at INTEGER)')
        for a in c.execute('SELECT * FROM alerts WHERE active=1').fetchall():
            last = c.execute('SELECT MAX(at) FROM alert_mail WHERE alert_id=?', (a['id'],)).fetchone()[0]
            if last and time.time() - last < 20 * 3600: continue        # at most one email a day per alert
            f = json.loads(a['filters'] or '{}')
            done = {x[0] for x in c.execute('SELECT listing_id FROM alert_sent WHERE alert_id=?', (a['id'],))}
            new = [r for r in rows if r['id'] not in done and posted_ts(r) >= a['created_at'] and matches(r, f)]
            if not new: continue
            new.sort(key=posted_ts, reverse=True)
            pick = new[:10]
            subject, h, t = email_for(a['id'], f, pick)
            if DRY:
                print(a['id'], a['email'], subject); continue
            try:
                send_mail(a['email'], subject, h, t)
            except Exception as e:
                print('send failed', a['id'], type(e).__name__, e); continue
            c.executemany('INSERT OR IGNORE INTO alert_sent VALUES(?,?)', [(a['id'], r['id']) for r in new])
            c.execute('INSERT INTO alert_mail VALUES(?,?)', (a['id'], int(time.time())))
            c.commit(); sent_emails += 1
    print(f'{time.strftime("%Y-%m-%d %H:%M")} alert emails sent: {sent_emails}')


if __name__ == '__main__':
    main()

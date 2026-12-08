"""Customer download for previously issued broker Excel links."""
import hashlib
import hmac
import json
import logging
import re
import sqlite3
import time
from contextlib import closing
from html import escape

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, Response

import broker_plan

SENDER = 'support@hiflatmate.com'
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
HEADERS = {'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex, nofollow', 'Referrer-Policy': 'no-referrer'}

SCHEMA = '''
CREATE TABLE IF NOT EXISTS broker_sends(id TEXT PRIMARY KEY, account_id INTEGER NOT NULL, channel TEXT NOT NULL,
 recipient TEXT NOT NULL, place_ids TEXT NOT NULL, filters TEXT, rows INTEGER NOT NULL, new_leads INTEGER NOT NULL,
 units INTEGER NOT NULL, paise INTEGER NOT NULL, created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL,
 emailed_at INTEGER);
CREATE INDEX IF NOT EXISTS broker_sends_account ON broker_sends(account_id, created_at);
'''


class Desk:
    def __init__(self, db, E, site, broker):
        self.db, self.E, self.site, self.b = db, E, site, broker

    def init(self, c):
        c.executescript(SCHEMA)
        # Owner, 8 Dec 2026: no record of whether a sheet was downloaded. Drop the old counters and their values.
        cols = {r[1] for r in c.execute('PRAGMA table_info(broker_sends)')}
        for col in ('downloads', 'last_download_at'):
            if col not in cols: continue
            try: c.execute(f'ALTER TABLE broker_sends DROP COLUMN {col}')
            except sqlite3.OperationalError: pass   # another process that imports the API dropped it first
        c.commit()

    def mac(self, scope, value):
        key = self.E('SESSION_SECRET')
        if not key: raise HTTPException(503, 'Sheet download is unavailable.')
        return hmac.new(key.encode(), scope.encode() + b'\0' + value, hashlib.sha256).hexdigest()


    # ---- accounts


    # ---- places: the broker dashboard's own filters (broker_plan.Broker.filters and match)

    def token(self, sid):
        return sid + self.mac('broker-sheet', sid.encode())[:32]


    # ---- the sheet, built again from the account's own leads
    def filename(self, row):
        return 'hiflatmate-places-' + broker_plan.ist(row['created_at'], '%Y-%m-%d-%H%M') + '.xlsx'

    def sheet(self, row):
        ids = json.loads(row['place_ids'])
        with closing(self.db()) as c:
            a = c.execute('SELECT * FROM broker_accounts WHERE id=?', (row['account_id'],)).fetchone()
            q = ','.join('?' * len(ids))
            leads = {r['place_id']: r for r in c.execute(f'SELECT * FROM broker_leads WHERE account_id=? AND place_id IN ({q})',
                                                          (row['account_id'], *ids)).fetchall()}
        places = [self.b.place(pid) or {'place_id': pid} for pid in ids]
        data = {pid: self.b.lead_data(p, leads[pid]) for pid, p in zip(ids, places) if pid in leads}
        return self.b.xlsx(self.b.export_rows(places, data, True), self.b.footer(a, row['created_at']))


    # ---- the link the broker opens
    def by_token(self, token):
        if not re.fullmatch(r'[0-9a-f]{64}', token or '') or not hmac.compare_digest(self.token(token[:32]), token):
            return None
        with closing(self.db()) as c:
            return c.execute('SELECT * FROM broker_sends WHERE id=?', (token[:32],)).fetchone()

    def page(self, token):
        row = self.by_token(token)
        if not row:
            return sheet_page('Link not found', 'Check that you opened the whole link.', status=404)
        if row['expires_at'] <= time.time():
            return sheet_page('This link has expired', 'Ask HiFlatmate for a new sheet. Your places are also in your dashboard.',
                              f'<a class="secondary" href="{self.site}/brokers/app/">Open your dashboard</a>', status=410)
        n = row['rows']
        until = broker_plan.ist(row['expires_at'], '%d %b %Y')
        return sheet_page(f"{n} place{'s' if n != 1 else ''} from HiFlatmate",
                          'An Excel sheet with the places and their contact details. For your own work only.',
                          f'<a class="cta" href="file" download>Download the Excel sheet</a><small>This link works until {until}.</small>'
                          f'<a class="secondary" href="{self.site}/brokers/app/">Open your dashboard</a>')

    def download(self, token):
        row = self.by_token(token)
        if not row or row['expires_at'] <= time.time():
            raise HTTPException(404 if not row else 410, 'This link has expired or was not found.')
        # Nothing is recorded here: the send already charged the account (owner, 8 Dec 2026).
        return Response(self.sheet(row), media_type=XLSX, headers={**HEADERS, 'Content-Disposition': f'attachment; filename="{self.filename(row)}"'})


def sheet_page(title, note, action='', status=200):
    # Owner, 8 Dec 2026: opening or downloading a sheet is not tracked anywhere. So this page has no script, no
    # image and no icon request (data: icon), and sends no referrer: it makes no request besides the file itself.
    return HTMLResponse(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>{escape(title)} · HiFlatmate</title><link rel="icon" href="data:,">
<style>body{{margin:0;padding:24px;min-height:80vh;display:grid;place-items:center;background:#f8f7f2;color:#20223a;font:16px/1.5 system-ui,sans-serif}}
main{{width:min(100%,430px);border:1px solid #e6e5df;border-radius:24px;background:white;padding:24px;box-sizing:border-box}}
strong{{color:#65385a}}h1{{line-height:1.15;margin:18px 0 8px}}p{{overflow-wrap:anywhere;color:#575a70}}
.cta,.secondary{{box-sizing:border-box;display:block;text-align:center;width:100%;border:1px solid #a35970;border-radius:12px;padding:12px;background:#ffa7bc;color:#20223a;font:700 16px system-ui;text-decoration:none;margin-top:16px}}
.secondary{{background:white;border-color:#d8d9e3}}small{{display:block;margin-top:10px;color:#575a70}}
</style><main><strong>HiFlatmate for Brokers</strong><h1>{escape(title)}</h1><p>{escape(note)}</p>{action}
<small>Questions? <a href="mailto:{SENDER}">{SENDER}</a></small></main></html>""", status_code=status, headers=HEADERS)


class SheetAccessFilter(logging.Filter):
    """Sheet links are bearer URLs: keep them out of the Uvicorn journal (Caddy skips them too)."""
    def filter(self, record):
        args = record.args
        return not (isinstance(args, tuple) and len(args) == 5 and str(args[2]).startswith('/sheet/'))


def register(app, desk, limit, ip):
    logging.getLogger('uvicorn.access').addFilter(SheetAccessFilter())


    @app.get('/sheet/{token}/')
    def sheet_view(token: str, req: Request):
        limit('broker-sheet:' + ip(req), 60, 600)
        return desk.page(token)

    @app.get('/sheet/{token}/file')
    def sheet_file(token: str, req: Request):
        limit('broker-sheet:' + ip(req), 60, 600)
        return desk.download(token)

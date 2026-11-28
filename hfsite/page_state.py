"""Page state for honest dates and stable indexing (20 Nov 2026, owner's maintenance rules).

State file: hfsite/server/page_state.json (local only: server/ is never rsynced and never in git).
  {"/bangalore/hsr-layout/": {"h": "<content hash>", "d": "2026-11-19", "idx": true, "below": "2026-11-21"}}

1. Honest freshness. build_site.py writes the text "Updated <date>" as the marker UPD into every page. write() hashes
   what a reader gets from the page (the <main> part, title and description) after it turns each listing card into its
   id and drops what moves by itself every day ("3 days ago", "New today", interest counts, other pages' counts on tiles).
   Only when that hash changes does the page get today's date; otherwise it keeps its stored date. The same date is the
   sitemap <lastmod>. So the date moves when the listing set or the text changes, never just because a build ran.
2. Index stability. hold(path, ok) gets the page's raw rule result (for example "7+ places within 1.5 km"). A page
   becomes indexable the first time ok is true. When ok turns false, the page stays indexable until ok has been false
   on every build for 7 days in a row ("below" holds the first day); then it goes to noindex. One good build resets it.
   Held pages carry <!-- hf-hold below-since=... --> so the weekly check (hfapi/seo_check.py) accepts them.
First run: dates and index flags are seeded from the sitemap of the previous build, so nothing jumps.
HF_NO_STATE=1 (test builds) reads the state but does not save it."""
import datetime as _dt, hashlib as _hl, json as _json, os as _os, re as _re

UPD = '⁣UPD⁣'          # invisible marker that stands for the page's own "updated" date
HOLD_DAYS = 7

class PageState:
    def __init__(self, here, today):
        self.fp = f'{here}/server/page_state.json'
        self.today = today
        try: self.s = _json.load(open(self.fp))
        except Exception: self.s = {}
        self.date = {}             # path -> date used on this build
        self.seen = set()
        if not self.s:             # seed from the previous build's sitemap
            try:
                for loc, mod in _re.findall(r'<loc>https://hiflatmate\.com([^<]+)</loc><lastmod>([^<]+)</lastmod>', open(f'{here}/sitemap-pages.xml').read()):
                    self.s[loc] = {'d': mod, 'idx': True, 'seed': 1}
            except Exception: pass

    # ---------- 1. honest dates ----------
    @staticmethod
    def _norm(html):
        m = _re.search(r'<main.*</main>', html, _re.S)
        body = m.group(0) if m else html
        head = ' '.join(_re.findall(r'<title>[^<]*</title>|<meta name="(?:description|robots)" content="[^"]*">', html))
        t = head + body
        # 29 Nov 2026: cards also carry data-listing-card; without [^>]* the card (with its view count) stayed in the hash
        t = _re.sub(r'<a class="card" href="[^"]*" data-id="([^"]+)"[^>]*>.*?</a>', r'[card \1]', t, flags=_re.S)
        t = _re.sub(r'(<a class="tile[^"]*"[^>]*>[^<]*)<span>[^<]*</span>', r'\1', t)          # other pages' counts on tiles
        t = _re.sub(r'\b\d+ h ago\b|\b\d+ days ago\b|\byesterday\b|\bjust now\b', '', t)
        t = _re.sub(r'\d+ new today\.?|New today|Newest places|🔥 In demand ·?|\d+ (?:people|person) interested ·?', '', t)
        t = _re.sub(r' \(\d+\)', '', t)                                                      # "HSR Layout (5)" in FAQ lists
        return t

    def stamp(self, path, html):
        """returns the page with its real date in place of UPD; remembers the date for the sitemap"""
        n_ = self._norm(html)
        h = _hl.sha1(n_.encode()).hexdigest()[:16]
        if _os.environ.get('HF_DUMP_NORM'):   # debugging only: write what the hash covers
            fp = _os.path.join(_os.environ['HF_DUMP_NORM'], path.strip('/').replace('/', '__') or 'home')
            open(fp, 'w').write(n_)
        st = self.s.setdefault(path, {})
        if st.pop('seed', None) and 'h' not in st: st['h'] = h       # first run: keep the seeded date
        if st.get('h') != h or not st.get('d'):
            st['h'] = h; st['d'] = self.today.isoformat()
        self.date[path] = st['d']; self.seen.add(path)
        human = _dt.date.fromisoformat(st['d']).strftime('%-d %b %Y')
        html = html.replace(UPD, human)
        if st.get('below') and st.get('idx'):
            html = html.replace('<body', f'<!-- hf-hold below-since={st["below"]} -->\n<body', 1)
        return html

    def lastmod(self, path, fallback):
        return self.date.get(path) or fallback

    # ---------- 2. stable indexing ----------
    def hold(self, path, ok):
        st = self.s.setdefault(path, {})
        if ok:
            st['idx'] = True; st.pop('below', None); return True
        if not st.get('idx'): return False
        b = st.setdefault('below', self.today.isoformat())
        if (self.today - _dt.date.fromisoformat(b)).days >= HOLD_DAYS:
            st['idx'] = False; st.pop('below', None); return False
        return True

    def held(self, path):
        return bool(self.s.get(path, {}).get('below'))

    def save(self):
        if _os.environ.get('HF_NO_STATE'): return
        _os.makedirs(_os.path.dirname(self.fp), exist_ok=True)
        tmp = self.fp + '.tmp'
        _json.dump(self.s, open(tmp, 'w'), indent=0, sort_keys=True)
        _os.replace(tmp, self.fp)

"""Read published listing and availability data."""
import json, os, sys, threading, time

CHECK = 20
_S = {'version': None, 'checked': 0, 'live': None, 'gone': None, 'locked': None, 'source': None, 'error': None, 'loaded': 0}
_L = threading.Lock()


def _url():
    return os.environ.get('HFDB_DATABASE_URL')


def _maps(places, posts):
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path: sys.path.insert(0, here)
    import place_ids
    return place_ids.maps({'places': places, 'posts': posts})


def _load_db():
    import psycopg
    with psycopg.connect(_url(), connect_timeout=3, options='-c statement_timeout=20000') as db, db.cursor() as cur:
        cur.execute('SELECT version FROM site_version WHERE id=1'); row = cur.fetchone()
        if not row: raise RuntimeError('no publication in the database yet')
        if row[0] == _S['version'] and _S['source'] == 'db': return False
        cur.execute('SELECT place_id, status, url, rep_sid, merged_into, gone, info FROM places')
        places = {p: {'status': s, 'url': u, 'rep_sid': r, 'merged_into': m, **({'gone': g} if g else {}), **({'info': i} if i else {})}
                  for p, s, u, r, m, g, i in cur.fetchall()}
        cur.execute('SELECT sid, place_id FROM place_posts'); posts = dict(cur.fetchall())
        _S.update(places=places, posts=posts)
        cur.execute('SELECT sid, data FROM listing_private'); locked = dict(cur.fetchall())
        live, gone = _maps(places, posts)
        _S.update(version=row[0], live=live, gone=gone, locked=locked, source='db', error=None, loaded=time.time())
        return True


def _load_files(base):
    names = ('places_live.json', 'gone.json', 'locked.json')
    mt = tuple(os.path.getmtime(f'{base}/data/{n}') if os.path.exists(f'{base}/data/{n}') else 0 for n in names)
    if _S['source'] == 'files' and _S.get('mtimes') == mt: return
    def j(name):
        try:
            with open(f'{base}/data/{name}') as f: return json.load(f)
        except FileNotFoundError: return {}
    _S.update(live=j('places_live.json'), gone=j('gone.json'), locked=j('locked.json'), source='files', loaded=time.time(), mtimes=mt)


def _fresh(base):
    now = time.time()
    if _S['live'] is not None and now - _S['checked'] < CHECK: return
    with _L:
        if _S['live'] is not None and now - _S['checked'] < CHECK: return
        _S['checked'] = now
        if _url():
            try: _load_db(); return
            except Exception as e: _S['error'] = f'{type(e).__name__}: {e}'[:300]
        if _S['live'] is None or _S['source'] == 'files':
            _load_files(base)   # first start without the database, or files mode: follow the deployed files


def info(base, code):
    """30 Nov 2026: the status data of the place a listing code belongs to (None when unknown or in files mode):
    {'status': place status, 'url': ..., 'info': {...}} (hfsite/build_site.py page_info)."""
    _fresh(base)
    places, posts = _S.get('places') or {}, _S.get('posts') or {}
    p = posts.get(code) or (code if code in places else None)
    seen = set()
    while p in places and places[p].get('merged_into') and p not in seen: seen.add(p); p = places[p]['merged_into']
    pl = places.get(p)
    return {'place': p, 'status': pl['status'], 'url': pl['url'], 'info': pl.get('info') or {}} if pl else None


def live(base): _fresh(base); return _S['live']
def gone(base): _fresh(base); return _S['gone']
def locked(base): _fresh(base); return _S['locked']
def status(base):
    _fresh(base)
    return {k: _S[k] for k in ('source', 'version', 'error')} | {'loaded': round(_S['loaded']), 'live': len(_S['live'] or {})}

"""Stable URLs and route maps for published listing IDs."""
import hashlib

A36 = '0123456789abcdefghijklmnopqrstuvwxyz'


def code(seed):
    n = int(hashlib.sha1(seed.encode()).hexdigest()[:12], 16) % 36 ** 6
    o = ''
    for _ in range(6): o = A36[n % 36] + o; n //= 36
    return o


def final(pid, places):
    seen = set()
    while pid in places and places[pid].get('merged_into') and pid not in seen:
        seen.add(pid); pid = places[pid]['merged_into']
    return pid


def assign(groups, rep, status, prev, url_for, taken=(), now=''):
    previous = prev.get('places', {})
    places, posts = {}, {}
    for group, members in groups.items():
        sid = rep[group]
        old = previous.get(sid, {})
        places[sid] = {
            'rep_sid': sid,
            'url': old.get('url') or url_for(sid, sid),
            'status': status[group],
            'first_seen': old.get('first_seen') or now,
        }
        for member in members:
            posts[member] = sid
    return {group: sid for group, sid in rep.items()}, {'places': places, 'posts': posts}


def maps(registry, gone_info=None):
    """The two lookup maps the API needs, from the registry rows (the same shape as the old places_live.json and
    gone.json): live {code: url} for every live place id and its shown listing (only these can be unlocked or
    bought); gone {code: {...}}: 'moved' for older listings of a live place, for closed places (their page stays)
    and for merged places, the 410 page data for gone places."""
    places, posts = registry['places'], registry['posts']
    gone_info = gone_info or {}
    live, gone = {}, {}
    for p, pl in places.items():
        if pl.get('status') == 'live':
            live[p] = pl['url']
            if pl.get('rep_sid'): live[pl['rep_sid']] = pl['url']
    def target(p):
        p = final(p, places); pl = places.get(p) or {}
        if pl.get('status') in ('live', 'closed'): return {'moved': pl['url']}   # a closed place keeps its page
        if pl.get('status') == 'gone': return dict(gone_info.get(p) or pl.get('gone') or {}, url=pl['url'])
        return None
    for p, pl in places.items():
        if p in live: continue
        t = target(p)
        if t: gone[p] = t
    for s, p in posts.items():
        if s in live: continue
        t = target(p)
        if t: gone[s] = t
    return live, gone

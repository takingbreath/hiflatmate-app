"""Curated, repeat-aware GIF selection. Only presentation fields may change."""
from collections import Counter, deque
import hashlib,json,re
from pathlib import Path

CATALOG=Path(__file__).parent/'content/vibe-gifs.json'

def load_catalog(path=CATALOG):
    data=json.loads(Path(path).read_text())
    for key,g in data['assets'].items():
        if g.get('key')!=key or not re.fullmatch(r'[A-Za-z0-9]+',g.get('id','')):raise ValueError('Invalid GIF asset: '+key)
        if not (0<g.get('w',0)<=8192 and 0<g.get('h',0)<=8192):raise ValueError('Invalid GIF dimensions: '+key)
    for family,keys in data['pools'].items():
        if family not in data['assets'] or any(k not in data['assets'] for k in keys):raise ValueError('Unknown GIF pool asset: '+family)
        if len({data['assets'][k]['id'] for k in keys})<3:raise ValueError('A situation needs at least three distinct GIFs: '+family)
    return data

def eligible(asset,row):
    needs=asset.get('requires_any') or []
    tags=' '.join(str(t).lower() for t in row.get('tags',[]))
    return not needs or any(term.lower() in tags for term in needs)

def apply_variety(rows,gifs,catalog=None):
    catalog=catalog or load_catalog();assets=catalog['assets'];gifs.update(assets)
    recent=deque(maxlen=3);used=Counter();eligible_n=0
    # Same data snapshot => same choice, independent of Python hash seed or input order.
    ordered=sorted(rows,key=lambda r:(str(r.get('posted','')),str(r.get('id',''))),reverse=True)
    for row in ordered:
        family=row.get('gif_family') or row.get('gif')
        if family not in catalog['pools']:continue
        candidates=[k for k in catalog['pools'][family] if eligible(assets[k],row)]
        if not candidates:continue
        def score(key):
            gid=assets[key]['id'];distance=list(reversed(recent)).index(gid) if gid in recent else None
            penalty=4-distance if distance is not None else 0
            stable=hashlib.sha256((str(row['id'])+':'+key).encode()).hexdigest()
            return penalty,used[gid],stable
        chosen=min(candidates,key=score);gid=assets[chosen]['id']
        row['gif_family']=family;row['gif']=chosen;used[gid]+=1;recent.append(gid);eligible_n+=1
    return {'listings':eligible_n,'library':len(assets),'used':len(used),'largest_use':max(used.values(),default=0)}

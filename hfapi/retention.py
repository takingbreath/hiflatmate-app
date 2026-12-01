"""Server-priced retention offers and auditable Concierge delivery. No provider calls or automatic refunds."""
import json, secrets, time
import founders

VERSION = 'retention-2026-11-v4'
OFFER_SECONDS = 3 * 60
COOLDOWNS = (3600, 86400)
OFFER_TOTAL = {'one':47900, 'month':49900, 'concierge':199900}
POLICY = 'assisted-2026-11-v1'
BASE = {'one':49900, 'month':69900, 'concierge':249900}
FLOOR = {'one':24900, 'month':49900, 'concierge':199900}
FAMILY = {'one':'one','one_x':'one','month':'month','month_x':'month','up_all':'month',
          'concierge':'concierge','concierge_x':'concierge','up_concierge':'concierge','up_concierge_x':'concierge'}
LABEL = {'one':'Single','month':'All Access','concierge':'Concierge'}
GUARANTEE = 'Within 7 calendar days of your first completed brief, we must provide both an availability-checked match that fits your agreed requirements and a viewing slot confirmed with you and the poster and scheduled within that period. If either is missing, request a full refund of this Concierge payment.'
SCHEMA = '''
CREATE TABLE IF NOT EXISTS retention_offers(id TEXT PRIMARY KEY, actor TEXT NOT NULL, user_id INTEGER, tier TEXT NOT NULL,
 listing_id TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL, created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL,
 UNIQUE(actor,tier,listing_id));
CREATE TABLE IF NOT EXISTS retention_windows(id TEXT PRIMARY KEY, cycle INTEGER NOT NULL, started_at INTEGER NOT NULL,
 expires_at INTEGER NOT NULL, next_at INTEGER NOT NULL, tiers TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS retention_identities(actor TEXT PRIMARY KEY, window_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assisted_delivery(order_id TEXT PRIMARY KEY, brief_at INTEGER, deadline INTEGER,
 refund_requested_at INTEGER, callback_window TEXT, representative TEXT);
CREATE TABLE IF NOT EXISTS assisted_events(id INTEGER PRIMARY KEY,order_id TEXT NOT NULL,kind TEXT NOT NULL,
 listing_id TEXT,scheduled_at INTEGER,note TEXT,at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS assisted_notices(order_id TEXT,kind TEXT,sent_at INTEGER,PRIMARY KEY(order_id,kind));
CREATE TABLE IF NOT EXISTS assisted_briefs(id INTEGER PRIMARY KEY,order_id TEXT,brief TEXT,at INTEGER);
CREATE TABLE IF NOT EXISTS access_views(user_id INTEGER,listing_id TEXT,at INTEGER,PRIMARY KEY(user_id,listing_id));
'''


def init(c):
    c.executescript(SCHEMA)
    cols={r[1] for r in c.execute('PRAGMA table_info(payments)')}
    for name,typ in [('policy_version','TEXT'),('product_total','INTEGER'),('credit_order_id','TEXT'),('offer_id','TEXT'),('pricing_version','TEXT')]:
        if name not in cols:c.execute(f'ALTER TABLE payments ADD COLUMN {name} {typ}')
    if 'original_brief' not in {r[1] for r in c.execute('PRAGMA table_info(assisted_delivery)')}:c.execute('ALTER TABLE assisted_delivery ADD COLUMN original_brief TEXT')
    now=int(time.time())
    c.execute("UPDATE retention_offers SET expires_at=? WHERE actor NOT LIKE 'v4:%' AND expires_at>?",(now,now))
    c.commit()
    founders.init(c)


def paid_total(c,row):
    if row['product_total'] is not None:return row['product_total']
    # Earlier +200 upgrades did not store their credited purchase. Recover the actual chain, not a guessed 699.
    if row['plan']=='up_all':
        prior=c.execute("SELECT amount FROM payments WHERE user_id=? AND status='paid' AND plan IN ('one','one_x') AND updated_at<=? ORDER BY updated_at DESC, rowid DESC LIMIT 1",(row['user_id'],row['created_at'])).fetchone()
        return row['amount']+(prior['amount'] if prior else 0)
    return row['amount']


def credit(c,uid,tier,now):
    if not uid or tier=='one':return None
    rows=c.execute("SELECT p.*,e.kind FROM payments p JOIN entitlements e ON e.order_id=p.order_id WHERE p.user_id=? AND p.status='paid' AND e.expires_at>? ORDER BY e.id DESC",(uid,now)).fetchall()
    eligible=[]
    for r in rows:
        family=FAMILY.get(r['plan'])
        if family not in ('one','month') or (tier=='month' and family!='one'):continue
        if family=='one' and r['updated_at']<now-86400:continue
        if c.execute("SELECT 1 FROM payments WHERE credit_order_id=? AND status='paid'",(r['order_id'],)).fetchone():continue
        eligible.append((paid_total(c,r),r))
    return max(eligible,key=lambda x:x[0]) if eligible else None


def _pass_room(c,e):
    """Owner, 1 Dec 2026: a pass with a place limit (main.PASS_LIMIT) is full after that many places (NULL = no limit)."""
    lim=e['place_limit'] if 'place_limit' in e.keys() else None
    if lim is None:return True
    try:return c.execute('SELECT COUNT(*) FROM pass_opens WHERE entitlement_id=?',(e['id'],)).fetchone()[0]<lim
    except Exception:return True


def _has(c,uid,kind,now,lid=''):
    """'all': an active pass with room left. 'one': access to this listing (its own unlock, or a pass that has room or
    already opened it). A full pass no longer blocks buying a new pass or a Single."""
    if not uid:return False
    for e in c.execute("SELECT * FROM entitlements WHERE user_id=? AND expires_at>?",(uid,now)).fetchall():
        if e['kind']=='all':
            if _pass_room(c,e):return True
            if kind=='one' and lid:
                try:
                    if c.execute('SELECT 1 FROM pass_opens WHERE entitlement_id=? AND listing_id=?',(e['id'],lid)).fetchone():return True
                except Exception:pass
        elif kind=='one' and e['listing_id']==lid:return True
    return False


def _names(uid,actors):
    return list(dict.fromkeys([*actors,*(['user:'+str(uid)] if uid else [])]))


def _linked_window(c,names):
    if not names:return None
    marks=','.join('?' for _ in names)
    rows=c.execute(f'SELECT DISTINCT w.* FROM retention_windows w JOIN retention_identities i ON i.window_id=w.id WHERE i.actor IN ({marks})',names).fetchall()
    if not rows:return None
    # Linking an account/browser cannot replace an older window with a fresh clock.
    winner=dict(min(rows,key=lambda r:(-r['cycle'],r['started_at'],r['id'])))
    ids=[r['id'] for r in rows];tiers=sorted({t for r in rows for t in json.loads(r['tiers'])})
    if tiers!=json.loads(winner['tiers']):
        winner['tiers']=json.dumps(tiers);c.execute('UPDATE retention_windows SET tiers=? WHERE id=?',(winner['tiers'],winner['id']))
    if len(ids)>1:
        c.execute('UPDATE retention_identities SET window_id=? WHERE window_id IN ('+','.join('?' for _ in ids)+')',(winner['id'],*ids))
    for name in names:
        c.execute('INSERT INTO retention_identities VALUES(?,?) ON CONFLICT(actor) DO UPDATE SET window_id=excluded.window_id WHERE window_id!=excluded.window_id',(name,winner['id']))
    return winner


def merge_identities(c,keep,other):
    _linked_window(c,['user:'+str(keep),'user:'+str(other)])


def _window(c,uid,actors,now,start=False,renew=True):
    names=_names(uid,actors);w=_linked_window(c,names)
    if not w and renew:
        marks=','.join('?' for _ in actors) or 'NULL'
        old=c.execute(f'SELECT DISTINCT tier FROM retention_offers WHERE user_id=? OR actor IN ({marks})',(uid or -1,*actors)).fetchall()
        if start or old:
            # Owner explicitly reset all old unpaid quotes. Existing payment records are untouched.
            tiers=sorted({'month',*('concierge' for r in old if r['tier']=='concierge')})
            w=dict(id=secrets.token_urlsafe(18),cycle=0,started_at=now,expires_at=now+OFFER_SECONDS,next_at=now+OFFER_SECONDS+COOLDOWNS[0],tiers=json.dumps(tiers))
            c.execute('INSERT INTO retention_windows VALUES(:id,:cycle,:started_at,:expires_at,:next_at,:tiers)',w)
            for name in names:c.execute('INSERT INTO retention_identities VALUES(?,?)',(name,w['id']))
    elif w and renew and now>=w['next_at']:
        w.update(cycle=w['cycle']+1,started_at=now,expires_at=now+OFFER_SECONDS)
        w['next_at']=w['expires_at']+COOLDOWNS[w['cycle']%2]
        c.execute('UPDATE retention_windows SET cycle=:cycle,started_at=:started_at,expires_at=:expires_at,next_at=:next_at WHERE id=:id',w)
    return w


def offer_state(c,uid,actors,now):
    w=_linked_window(c,_names(uid,actors))
    if not w:return None
    single_used=uid and c.execute("SELECT 1 FROM payments WHERE user_id=? AND status='paid' AND plan='one_x'",(uid,)).fetchone()
    return {'cycle_key':'v4:'+w['id']+':'+str(w['cycle']),'cycle':w['cycle'],'active':now<w['expires_at'],
            'started_at':w['started_at'],'expires_at':w['expires_at'],'next_eligible_at':w['next_at'],'window_seconds':OFFER_SECONDS,
            'single_total':OFFER_TOTAL['one'] if now<w['expires_at'] and not single_used else BASE['one']}


def catalog(c,uid,actors,lid,now,on,renew=True):
    pilot=founders.quotes(c,uid,now,on)
    if pilot is not None:return pilot
    w=_window(c,uid,actors,now,renew=renew)
    active=bool(w and now<w['expires_at'])
    if active:
        namespace='v4:'+w['id']+':'+str(w['cycle'])
        for tier in ['one',*json.loads(w['tiers'])]:
            if tier=='one' and not lid:continue
            scope=lid if tier=='one' else ''
            c.execute('INSERT OR IGNORE INTO retention_offers VALUES(?,?,?,?,?,?,?,?)',(secrets.token_urlsafe(18),namespace,uid,tier,scope,'cycle',w['started_at'],w['expires_at']))
    quotes={};has_all=_has(c,uid,'all',now)
    has_service=bool(uid and c.execute("SELECT 1 FROM concierge WHERE user_id=? AND status NOT IN ('completed','refunded','cancelled')",(uid,)).fetchone())
    for tier in BASE:
        if tier=='one' and (not lid or _has(c,uid,'one',now,lid)):continue
        if tier=='month' and has_all:continue
        if tier=='concierge' and (not on or has_service):continue
        cr=credit(c,uid,tier,now);credit_amount=cr[0] if cr else 0;credit_id=cr[1]['order_id'] if cr else None
        target=BASE[tier]
        if tier=='month' and cr and credit_amount<49900:target=FLOOR[tier]
        plan='up_all' if tier=='month' and cr else 'up_concierge' if tier=='concierge' and cr else tier
        def make(plan,total,offer=None):
            amount=total-credit_amount
            if amount<=0:return
            quotes[plan]={'plan':plan,'tier':tier,'label':LABEL[tier],'amount':amount,'total':total,'credit':credit_amount,
                          'credit_order_id':credit_id,'offer_id':offer['id'] if offer else None,'expires_at':min(offer['expires_at'],w['expires_at']) if offer else None,
                          'offer_window_seconds':OFFER_SECONDS if offer else None,
                          'days':30 if tier=='one' else 90,'guarantee':GUARANTEE if tier=='concierge' else None,
                          'policy_version':POLICY,'pricing_version':VERSION}
        make(plan,target)
        scope=lid if tier=='one' else ''
        if uid:
            used=c.execute("SELECT 1 FROM payments WHERE user_id=? AND status='paid' AND plan IN (?,?)",(uid,{'one':'one_x','month':'month_x','concierge':'concierge_x'}[tier],'up_concierge_x' if tier=='concierge' else '__none__')).fetchone()
            if used:continue
        offer=c.execute('SELECT * FROM retention_offers WHERE actor=? AND tier=? AND listing_id=? AND expires_at>?',(namespace,tier,scope,now)).fetchone() if active else None
        if offer and OFFER_TOTAL[tier]<target:
            discounted='up_concierge_x' if tier=='concierge' and cr else {'one':'one_x','month':'month_x','concierge':'concierge_x'}[tier]
            make(discounted,OFFER_TOTAL[tier],offer)
    return quotes


def grant_offers(c,uid,actor,actors,lid,now,reason,on,tier="month"):
    if reason not in ('price','dismiss','checkout','return'):raise ValueError('Choose a valid offer moment.')
    if tier not in ('month','concierge'):raise ValueError('Choose All Access or Concierge.')
    bind_actor(c,uid,actors)
    w=_window(c,uid,actors,now,start=True)
    if w and now<w['expires_at'] and tier=='concierge' and on:
        tiers=sorted({*json.loads(w['tiers']),tier});c.execute('UPDATE retention_windows SET tiers=? WHERE id=?',(json.dumps(tiers),w['id']))
    return catalog(c,uid,actors,lid,now,on)


def bind_actor(c,uid,actors):
    if uid and actors:
        placeholders=','.join('?' for _ in actors)
        c.execute(f'UPDATE retention_offers SET user_id=? WHERE user_id IS NULL AND actor IN ({placeholders})',(uid,*actors))


def order_quote(c,uid,actors,lid,plan,now,on,expected,offer_id,version):
    pilot=founders.quotes(c,uid,now,on)
    if pilot is not None:
        q=pilot.get(plan)
        if not q or version!=q['pricing_version'] or expected!=q['amount'] or offer_id:
            raise ValueError('Your options changed. Review the current early-bird price before paying.')
        return q
    if version!=VERSION:raise ValueError('Plans have been updated. Reload contact options to see the current price and terms.')
    q=catalog(c,uid,actors,lid,now,on,renew=False).get(plan)
    if not q:raise ValueError('That offer has ended or you already have access. Please refresh your options.')
    if q['amount']!=expected or (q['offer_id'] or '')!=(offer_id or ''):raise ValueError('Your price has changed or the offer ended. Review the current price before paying.')
    if q['total']<FLOOR[q['tier']]:raise ValueError('This offer is below the allowed price.')
    return q


def policy_summary(row):
    modern=row['policy_version']==POLICY
    tier=FAMILY.get(row['plan'],'one')
    return {'version':POLICY if modern else 'legacy-7-day-contact-policy','assisted_guarantee':modern and tier=='concierge',
            'summary':GUARANTEE if modern and tier=='concierge' else 'Self-serve contact access; no lead-quality or viewing money-back guarantee.' if modern else 'The refund terms shown when this order was created remain applicable.',
            'refund_scope':'this_payment' if modern and tier=='concierge' else None}


def complete_brief(c,oid,now,brief=None):
    c.execute('INSERT INTO assisted_delivery(order_id,brief_at,deadline) VALUES(?,?,?) ON CONFLICT(order_id) DO UPDATE SET brief_at=COALESCE(brief_at,excluded.brief_at),deadline=COALESCE(deadline,excluded.deadline)',(oid,now,now+7*86400))
    if brief:
        encoded=json.dumps(brief)
        c.execute('UPDATE assisted_delivery SET original_brief=COALESCE(original_brief,?) WHERE order_id=?',(encoded,oid))
        c.execute('INSERT INTO assisted_briefs(order_id,brief,at) VALUES(?,?,?)',(oid,encoded,now))


def service_state(c,row,now):
    oid=row['order_id'];delivery=c.execute('SELECT * FROM assisted_delivery WHERE order_id=?',(oid,)).fetchone()
    events=[dict(r) for r in c.execute('SELECT id,kind,listing_id,scheduled_at,note,at FROM assisted_events WHERE order_id=? ORDER BY at,id',(oid,))]
    brief=json.loads(row['brief'] or '{}');deadline=delivery['deadline'] if delivery else None
    latest_visits={}
    for r in events:
        if r['kind'] in ('visit_confirmed','visit_cancelled'):latest_visits[r['listing_id']]=r
    active_visits=[r for r in latest_visits.values() if r['kind']=='visit_confirmed']
    lead=any(r['kind']=='lead_verified' and (not deadline or r['at']<=deadline) for r in events)
    visit=any(r['kind']=='visit_confirmed' and r['scheduled_at'] and deadline and r['scheduled_at']<=deadline and r['at']<=deadline for r in active_visits)
    policy=policy_summary(row);eligible=bool(policy['assisted_guarantee'] and deadline and now>=deadline and not (lead and visit))
    return {'order_id':oid,'amount':row['amount'],'label':'Concierge','brief':brief,'brief_at':delivery['brief_at'] if delivery else None,
            'deadline':deadline,'shortlist_due':delivery['brief_at']+48*3600 if delivery and delivery['brief_at'] else None,
            'representative':delivery['representative'] if delivery else None,'callback_window':delivery['callback_window'] if delivery else None,
            'original_brief':json.loads(delivery['original_brief'] or '{}') if delivery else {},'events':events,'verified_match':lead,'viewing_arranged':visit,'refund_eligible':eligible,
            'refund_requested_at':delivery['refund_requested_at'] if delivery else None,'policy':policy}


def record_service(c,oid,kind,lid,scheduled,note,now,representative=None):
    if kind not in ('representative_assigned','callback_completed','lead_verified','visit_confirmed','visit_cancelled','completed'):raise ValueError('Unknown service milestone.')
    row=c.execute("SELECT p.*,s.brief,s.status FROM payments p JOIN concierge s ON s.order_id=p.order_id WHERE p.order_id=? AND p.status='paid'",(oid,)).fetchone()
    if not row:raise ValueError('Paid Concierge order not found.')
    d=c.execute('SELECT * FROM assisted_delivery WHERE order_id=?',(oid,)).fetchone()
    if kind in ('lead_verified','visit_confirmed'):
        if not d or not d['brief_at'] or not lid or not note:raise ValueError('A completed brief, listing and confirmation note are required.')
    if kind=='visit_confirmed' and not c.execute("SELECT 1 FROM assisted_events WHERE order_id=? AND listing_id=? AND kind='lead_verified'",(oid,lid)).fetchone():raise ValueError('Verify this match against the brief before confirming its viewing.')
    if kind=='visit_cancelled' and (not lid or not note):raise ValueError('Choose the listing and explain the cancellation.')
    if kind=='representative_assigned' and not representative:raise ValueError('Add the representative name.')
    if kind=='visit_confirmed' and (not scheduled or scheduled<now or scheduled>d['deadline']):raise ValueError('Use a future viewing slot within the guarantee window.')
    if representative:
        c.execute('INSERT INTO assisted_delivery(order_id,representative) VALUES(?,?) ON CONFLICT(order_id) DO UPDATE SET representative=excluded.representative',(oid,representative[:80]))
    c.execute('INSERT INTO assisted_events(order_id,kind,listing_id,scheduled_at,note,at) VALUES(?,?,?,?,?,?)',(oid,kind,lid,scheduled,note[:600],now))
    if kind=='completed':c.execute("UPDATE concierge SET status='completed',updated_at=? WHERE order_id=?",(now,oid))

"""Bounded founding-customer prices. Provider-issued orders keep their promised terms."""
from pathlib import Path
import analytics_identity

COHORT = 'founders-2026-11-21'
HONORED_COHORT = 'founders-honored-prior-quote'
VERSION = 'founders-2026-12-v2'   # owner, 1 Dec 2026: ₹49 -> ₹399, ₹99 -> ₹599 for new orders
PRICES = {'month': 39900, 'concierge': 59900}
SCHEMA = '''
CREATE TABLE IF NOT EXISTS founder_campaign(id INTEGER PRIMARY KEY CHECK(id=1),enabled INTEGER NOT NULL DEFAULT 0,
 launched_at INTEGER NOT NULL,customer_limit INTEGER NOT NULL DEFAULT 10);
CREATE TABLE IF NOT EXISTS founder_seats(user_id INTEGER PRIMARY KEY,reserved_at INTEGER NOT NULL,
 paid_at INTEGER,member_number INTEGER UNIQUE,is_internal INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS founder_calls(user_id INTEGER PRIMARY KEY,order_id TEXT NOT NULL,
 requested_at INTEGER NOT NULL,channel TEXT NOT NULL,cohort TEXT);
'''

def init(c):
    c.executescript(SCHEMA)
    if 'acquisition_cohort' not in {r[1] for r in c.execute('PRAGMA table_info(payments)')}:
        c.execute('ALTER TABLE payments ADD COLUMN acquisition_cohort TEXT')
    c.commit()

def internal(c,uid):
    if not uid:return False
    row=c.execute('SELECT * FROM users WHERE id=?',(uid,)).fetchone()
    dbpath=c.execute('PRAGMA database_list').fetchone()[2]
    return analytics_identity.internal_user(dict(row) if row else {'id':uid},Path(dbpath).parent/'analytics_internal.json')

def eligible(c,uid):
    campaign=c.execute('SELECT * FROM founder_campaign WHERE id=1 AND enabled=1').fetchone()
    if not campaign:return False
    for seat in c.execute('SELECT user_id FROM founder_seats WHERE is_internal=0').fetchall():
        if internal(c,seat['user_id']):c.execute('UPDATE founder_seats SET is_internal=1,member_number=NULL WHERE user_id=?',(seat['user_id'],))
    if uid and (internal(c,uid) or c.execute('SELECT 1 FROM founder_seats WHERE user_id=?',(uid,)).fetchone()):return True
    if uid and c.execute("SELECT 1 FROM payments WHERE user_id=? AND status IN ('paid','refunded')",(uid,)).fetchone():return False
    # In-progress orders hold a seat. Stale holds require a provider check before release.
    return c.execute('SELECT COUNT(*) FROM founder_seats WHERE is_internal=0').fetchone()[0]<campaign['customer_limit']

def quotes(c,uid,now,on):
    if not eligible(c,uid):return None
    import retention
    result={}
    for tier in PRICES:
        if tier=='month' and retention._has(c,uid,'all',now):continue
        if tier=='concierge' and (not on or (uid and c.execute("SELECT 1 FROM concierge WHERE user_id=? AND status NOT IN ('completed','refunded','cancelled')",(uid,)).fetchone())):continue
        cr=retention.credit(c,uid,tier,now);credit=cr[0] if cr else 0
        if credit>=PRICES[tier]:continue
        plan='up_concierge' if tier=='concierge' and cr else tier
        result[plan]={'plan':plan,'tier':tier,'label':retention.LABEL[tier],'amount':PRICES[tier]-credit,
          'total':PRICES[tier],'base_total':retention.BASE[tier],'credit':credit,'credit_order_id':cr[1]['order_id'] if cr else None,
          'offer_id':None,'expires_at':None,'offer_window_seconds':None,'days':90,
          'guarantee':retention.GUARANTEE if tier=='concierge' else None,'policy_version':retention.POLICY,
          'pricing_version':VERSION,'acquisition_cohort':COHORT,'founder_offer':True}
    return result

def reserve(c,uid,now):
    """Caller holds BEGIN IMMEDIATE through eligibility and reservation, before provider creation."""
    if not eligible(c,uid):raise ValueError('The early-bird offer is fully allocated. Please review the current plans before paying.')
    c.execute('INSERT OR IGNORE INTO founder_seats(user_id,reserved_at,is_internal) VALUES(?,?,?)',(uid,now,int(internal(c,uid))))
    c.execute('UPDATE founder_seats SET reserved_at=? WHERE user_id=? AND paid_at IS NULL',(now,uid))

def release_unissued(c,uid):
    if not c.execute('SELECT 1 FROM payments WHERE user_id=? AND acquisition_cohort=?',(uid,COHORT)).fetchone():
        c.execute('DELETE FROM founder_seats WHERE user_id=? AND paid_at IS NULL',(uid,))

def complete(c,row,now):
    if row['acquisition_cohort']!=COHORT:return None
    if internal(c,row['user_id']):c.execute('UPDATE founder_seats SET is_internal=1,member_number=NULL WHERE user_id=?',(row['user_id'],))
    seat=c.execute('SELECT * FROM founder_seats WHERE user_id=?',(row['user_id'],)).fetchone()
    used={r[0] for r in c.execute('SELECT member_number FROM founder_seats WHERE member_number IS NOT NULL')}
    limit=(c.execute('SELECT customer_limit FROM founder_campaign WHERE id=1').fetchone() or [10])[0]
    number=next((i for i in range(1,limit+1) if i not in used),None)
    if (not seat or seat['paid_at'] is None) and number is None and not internal(c,row['user_id']):
        # A bank can confirm an older order after an unpaid hold was released. Honour it;
        # do not relabel an eleventh buyer as one of the first ten or change their access.
        c.execute('UPDATE payments SET acquisition_cohort=? WHERE order_id=?',(HONORED_COHORT,row['order_id']))
        return None
    if not seat:
        c.execute('INSERT INTO founder_seats(user_id,reserved_at,is_internal) VALUES(?,?,?)',(row['user_id'],row['created_at'],int(internal(c,row['user_id']))))
        seat=c.execute('SELECT * FROM founder_seats WHERE user_id=?',(row['user_id'],)).fetchone()
    if seat['paid_at'] is None:
        number=None if seat['is_internal'] else number
        c.execute('UPDATE founder_seats SET paid_at=?,member_number=? WHERE user_id=?',(now,number,row['user_id']))
    return c.execute('SELECT member_number FROM founder_seats WHERE user_id=?',(row['user_id'],)).fetchone()[0]

def merge(c,keep,other):
    a=c.execute('SELECT * FROM founder_seats WHERE user_id=?',(keep,)).fetchone()
    b=c.execute('SELECT * FROM founder_seats WHERE user_id=?',(other,)).fetchone()
    if b and not a:c.execute('UPDATE founder_seats SET user_id=? WHERE user_id=?',(keep,other))
    elif b and a:
        # Two proven identities are one customer; retain the paid/earlier member record.
        winner=min([a,b],key=lambda r:(r['paid_at'] is None,r['member_number'] or 999,r['reserved_at']))
        values=(winner['reserved_at'],winner['paid_at'],winner['member_number'],max(a['is_internal'],b['is_internal']))
        c.execute('DELETE FROM founder_seats WHERE user_id IN (?,?)',(keep,other))
        c.execute('INSERT INTO founder_seats VALUES(?,?,?,?,?)',(keep,*values))
    c.execute('UPDATE OR IGNORE founder_calls SET user_id=? WHERE user_id=?',(keep,other))
    c.execute('DELETE FROM founder_calls WHERE user_id=?',(other,))

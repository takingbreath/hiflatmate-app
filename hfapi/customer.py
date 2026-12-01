"""Customer identity, free-unlock and feedback rules. No provider calls or personal data in analytics."""
import sqlite3

SCHEMA = '''
CREATE TABLE IF NOT EXISTS free_unlocks(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, listing_id TEXT NOT NULL,
 phone_key TEXT UNIQUE NOT NULL, google_key TEXT UNIQUE NOT NULL, device_key TEXT UNIQUE NOT NULL, network_key TEXT NOT NULL, created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS free_unlock_user ON free_unlocks(user_id);
CREATE INDEX IF NOT EXISTS free_unlock_network ON free_unlocks(network_key, created_at);
CREATE TABLE IF NOT EXISTS contact_attempts(id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, listing_id TEXT NOT NULL, method TEXT NOT NULL, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS contact_outcomes(user_id INTEGER NOT NULL, listing_id TEXT NOT NULL, outcome TEXT NOT NULL, attempt_id TEXT, updated_at INTEGER NOT NULL, PRIMARY KEY(user_id,listing_id));
CREATE TABLE IF NOT EXISTS listing_status(listing_id TEXT PRIMARY KEY, status TEXT NOT NULL, reason TEXT, updated_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS payment_receipts(order_id TEXT PRIMARY KEY, sent_at INTEGER);
'''
OUTCOMES = {'spoke', 'waiting', 'already_taken', 'post_unavailable', 'contact_failed', 'not_suitable'}


def init(c):
    c.executescript(SCHEMA)
    cols = {r[1] for r in c.execute('PRAGMA table_info(users)')}
    for col in ('phone_verified', 'google_verified'):
        if col not in cols:
            c.execute(f'ALTER TABLE users ADD COLUMN {col} INTEGER NOT NULL DEFAULT 0')
            if col == 'phone_verified': c.execute('UPDATE users SET phone_verified=1 WHERE phone IS NOT NULL')
    c.commit()


def merge_users(c, keep, other):
    """Called only AFTER proof of both identities, inside the caller's transaction. Preserve paid access and claims."""
    if keep == other: return
    a = dict(c.execute('SELECT * FROM users WHERE id=?', (keep,)).fetchone())
    b = dict(c.execute('SELECT * FROM users WHERE id=?', (other,)).fetchone())
    for key in ('phone', 'google_sub'):
        if a.get(key) and b.get(key) and a[key] != b[key]:
            raise ValueError('This identity is linked to another account. Please sign in with your original account.')
    for table, columns in (('saves', 'listing_id,created_at'), ('taken', 'listing_id,at'), ('access_views','listing_id,at')):
        c.execute(f'INSERT OR IGNORE INTO {table}(user_id,{columns}) SELECT ?,{columns} FROM {table} WHERE user_id=?', (keep, other))
        c.execute(f'DELETE FROM {table} WHERE user_id=?', (other,))
    c.execute('INSERT OR IGNORE INTO contact_outcomes SELECT ?,listing_id,outcome,attempt_id,updated_at FROM contact_outcomes WHERE user_id=?', (keep, other))
    c.execute('DELETE FROM contact_outcomes WHERE user_id=?', (other,))
    for table in ('sessions', 'payments', 'entitlements', 'alerts', 'reports', 'concierge', 'survey', 'rescue_mail', 'followup_mail', 'free_unlocks', 'contact_attempts', 'retention_offers', 'lead_payment_links'):
        c.execute(f'UPDATE {table} SET user_id=? WHERE user_id=?', (keep, other))
    # broker product (1 Dec 2026): one broker account per person; keep the proven account's own if both exist
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='broker_accounts'").fetchone():
        c.execute('UPDATE OR IGNORE broker_accounts SET user_id=? WHERE user_id=?', (keep, other))
        for table in ('broker_orders', 'broker_price_slots'): c.execute(f'UPDATE {table} SET user_id=? WHERE user_id=?', (keep, other))
    import retention
    retention.merge_identities(c,keep,other)
    import founders
    founders.merge(c,keep,other)
    # Release the source row's UNIQUE identities only after all dependent rows have moved.
    c.execute('DELETE FROM users WHERE id=?', (other,))
    c.execute('UPDATE users SET phone=?,google_sub=?,email=?,name=?,phone_verified=?,google_verified=?,src=? WHERE id=?',
              (a['phone'] or b['phone'], a['google_sub'] or b['google_sub'], a['email'] or b['email'], a['name'] or b['name'],
               max(a['phone_verified'], b['phone_verified']), max(a['google_verified'], b['google_verified']), a['src'] or b['src'], keep))


def claim_free(c, uid, lid, phone_key, google_key, device_key, network_key, now):
    """Caller holds BEGIN IMMEDIATE: concurrent tabs cannot claim two listings. Claims never reset on logout/expiry."""
    prior = c.execute('SELECT listing_id FROM free_unlocks WHERE user_id=? OR phone_key=? OR google_key=?', (uid, phone_key, google_key)).fetchone()
    if prior:
        if prior['listing_id'] == lid and c.execute('SELECT 1 FROM free_unlocks WHERE user_id=? AND listing_id=?', (uid,lid)).fetchone():
            return False
        raise ValueError('Your free unlock has already been used. Choose Single or All Access for another place.')
    if c.execute('SELECT 1 FROM free_unlocks WHERE device_key=?', (device_key,)).fetchone():
        raise ValueError('The free unlock for this browser has already been used. You can still choose a paid plan or ask support for help.')
    if c.execute('SELECT COUNT(*) FROM free_unlocks WHERE network_key=? AND created_at>?', (network_key, now-86400)).fetchone()[0] >= 5:
        raise ValueError('Too many free unlocks from this network today. Try later, or ask support for help.')
    claim = c.execute('INSERT INTO free_unlocks(user_id,listing_id,phone_key,google_key,device_key,network_key,created_at) VALUES(?,?,?,?,?,?,?)',
                      (uid,lid,phone_key,google_key,device_key,network_key,now)).lastrowid
    c.execute('INSERT INTO entitlements(user_id,kind,listing_id,city,expires_at,order_id) VALUES(?,?,?,?,?,?)', (uid,'one',lid,'Bangalore',now+30*86400,f'free:{claim}'))
    return True


def feedback(c, uid, lid, outcome, attempt, now):
    if outcome not in OUTCOMES: raise ValueError('Choose one of the listed outcomes.')
    if attempt and not c.execute('SELECT 1 FROM contact_attempts WHERE id=? AND user_id=? AND listing_id=?', (attempt,uid,lid)).fetchone():
        raise ValueError('This contact attempt was not found. Please use the feedback button on the listing.')
    c.execute('INSERT INTO contact_outcomes VALUES(?,?,?,?,?) ON CONFLICT(user_id,listing_id) DO UPDATE SET outcome=excluded.outcome,attempt_id=excluded.attempt_id,updated_at=excluded.updated_at', (uid,lid,outcome,attempt,now))
    if outcome == 'already_taken': c.execute('INSERT OR IGNORE INTO taken VALUES(?,?,?)', (uid,lid,now))
    else: c.execute('DELETE FROM taken WHERE user_id=? AND listing_id=?', (uid,lid))
    count = c.execute('SELECT COUNT(DISTINCT t.user_id) FROM taken t WHERE listing_id=? AND EXISTS(SELECT 1 FROM entitlements e WHERE e.user_id=t.user_id AND (e.kind=\'all\' OR e.listing_id=t.listing_id))', (lid,)).fetchone()[0]
    if count >= 2:
        c.execute("INSERT INTO listing_status VALUES(?,'closed','two independent taken reports',?) ON CONFLICT(listing_id) DO UPDATE SET status='closed',reason=excluded.reason,updated_at=excluded.updated_at", (lid,now))
    return count

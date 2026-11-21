"""Account metadata for PostHog only; the private tester roster never enters public assets."""
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path


def internal_user(user, roster_path):
    if not user:
        return False
    if str(user.get('id')) == '1':
        return True
    try:
        roster = json.loads(Path(roster_path).read_text())
    except (OSError, ValueError):
        roster = {}
    if str(user.get('id')) in {str(x) for x in roster.get('user_ids', [])}:
        return True
    phone = re.sub(r'\D', '', str(user.get('phone') or ''))[-10:]
    return bool(user.get('phone_verified') and re.fullmatch(r'[6-9]\d{9}', phone)
                and hashlib.sha256(phone.encode()).hexdigest() in roster.get('phone_sha256', []))


def person_properties(user, internal=False):
    """Identity is an account ID, never an email/phone. Contacts are profile fields only."""
    result = {'account_id': 'u_' + str(user['id']), 'is_internal_user': bool(internal),
              '$internal_or_test_user': bool(internal), 'phone_verified': bool(user.get('phone_verified')),
              'email_verified': bool(user.get('google_verified'))}
    if user.get('name'):
        result['name'] = str(user['name']).strip()[:120]
    if user.get('google_verified') and user.get('email'):
        result['email'] = str(user['email']).strip()[:254]
    phone = re.sub(r'\D', '', str(user.get('phone') or ''))[-10:]
    if user.get('phone_verified') and re.fullmatch(r'[6-9]\d{9}', phone):
        result['phone'] = '+91' + phone
    if user.get('created_at'):
        result['account_created_at'] = int(user['created_at'])
    return result


def for_user_id(db, uid, roster_path):
    if not isinstance(uid, int):
        return False, {}
    with closing(db()) as c:
        row = c.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
        try:
            cohort=c.execute("SELECT acquisition_cohort FROM payments WHERE user_id=? AND status='paid' AND acquisition_cohort IS NOT NULL ORDER BY updated_at DESC LIMIT 1",(uid,)).fetchone()
        except sqlite3.OperationalError:cohort=None
    user = dict(row) if row else {'id': uid}
    internal = internal_user(user, roster_path)
    properties=person_properties(user, internal)
    if cohort:properties.update(acquisition_cohort=cohort[0],founder_member=cohort[0]=='founders-2026-11-21')
    return internal, properties

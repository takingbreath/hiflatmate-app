"""When a place is open (owner, 28 Nov 2026; replaces "30 days after the post, or 21 days after the move-in date").

Measured on 20,565 non-broker offers (20 Oct to 27 Nov): 76% give a move-in date, its median is 6 days after the
post (p90 27 days); 90% of places stop being reposted within 18 days. So:
- with a move-in date: open until the move-in date + 14 days, and at most 60 days after the post;
- without one: open for 21 days after the post.
The caller passes the newest post of a place, so a repost starts the time again. A deleted, filled or closed post
(gone, REPORTED_CLOSED) stays closed whatever this says.
"""
import datetime as dt

AFTER_MOVE_IN = 14
NO_DATE_DAYS = 21
MAX_DAYS = 60


def is_open(posted, avail, now):
    """posted: datetime of the post, avail: 'YYYY-MM-DD...' or None, now: datetime (all naive, IST)."""
    age = (now - posted).days
    d = None
    if avail:
        try: d = dt.date.fromisoformat(str(avail)[:10])
        except ValueError: d = None
    if d: return d >= now.date() - dt.timedelta(days=AFTER_MOVE_IN) and age <= MAX_DAYS
    return age <= NO_DATE_DAYS

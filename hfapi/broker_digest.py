"""Daily broker email (owner, 1 Dec 2026): one email per broker account with new places that match its saved searches.
Run by hiflatmate-broker-digest.timer at 09:00 IST as user hiflatmate. Public facts only; no lead is spent.
Also issues tax invoices that waited 7 days for the buyer's details (payment comes first since 1 Dec 2026).
--dry prints what would be sent."""
import sys, time
import main

if __name__ == '__main__':
    if '--dry' not in sys.argv:
        print(f'broker invoices issued after 7 days without details: {main.broker.issue_overdue()}')
    n = main.broker.digest(dry='--dry' in sys.argv)
    print(f'broker digest: {n} emails sent')
    time.sleep(3)   # let the PostHog events in background threads finish

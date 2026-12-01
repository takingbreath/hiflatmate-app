"""Daily broker email (owner, 1 Dec 2026): one email per broker account with new places that match its saved searches.
Run by hiflatmate-broker-digest.timer at 09:00 IST as user hiflatmate. Public facts only; no lead is spent.
--dry prints what would be sent."""
import sys, time
import main

if __name__ == '__main__':
    n = main.broker.digest(dry='--dry' in sys.argv)
    print(f'broker digest: {n} emails sent')
    time.sleep(3)   # let the PostHog events in background threads finish

"""Checks for when a place is open (live_rule.py, owner 28 Nov 2026). No live data."""
import datetime as dt
import unittest

from live_rule import is_open

NOW = dt.datetime(2026, 11, 28, 20, 0)


class LiveRuleTests(unittest.TestCase):
    def test_no_date_21_days_after_the_post(self):
        self.assertTrue(is_open(dt.datetime(2026, 11, 8, 9), None, NOW))     # 20 days
        self.assertFalse(is_open(dt.datetime(2026, 11, 6, 9), None, NOW))    # 22 days

    def test_move_in_date_plus_14_days(self):
        self.assertTrue(is_open(dt.datetime(2026, 11, 1), '2026-11-15', NOW))
        self.assertFalse(is_open(dt.datetime(2026, 11, 1), '2026-11-13', NOW))

    def test_far_move_in_date_stops_60_days_after_the_post(self):
        self.assertTrue(is_open(dt.datetime(2026, 10, 1), '2026-12-15', NOW))
        self.assertFalse(is_open(dt.datetime(2026, 9, 20), '2026-12-15', NOW))

    def test_bad_date_counts_as_no_date(self):
        self.assertTrue(is_open(dt.datetime(2026, 11, 27), 'soon', NOW))
        self.assertFalse(is_open(dt.datetime(2026, 11, 1), 'soon', NOW))


if __name__ == '__main__':
    unittest.main()

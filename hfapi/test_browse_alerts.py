"""Alert matching follows explicit room requirements; no mail is sent."""
import importlib.util, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch


class BrowseAlertTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as base:
            Path(base, '.env').write_text('')
            with patch.dict(os.environ, {'HF_BASE': base}):
                spec = importlib.util.spec_from_file_location('browse_alert_fixture', Path(__file__).with_name('alerts_send.py'))
                cls.alerts = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(cls.alerts)

    def test_explicit_preferences_and_unstated_do_not_collapse(self):
        row = {'kind': 'Room in shared flat'}
        for selected, allowed in [('Female', {'Female', 'Any'}), ('Male', {'Male', 'Any'}), ('Any', {'Any'})]:
            for posted in ['Female', 'Male', 'Any', None]:
                with self.subTest(selected=selected, posted=posted):
                    self.assertEqual(self.alerts.matches(dict(row, **{'for': posted}), {'for': selected}), posted in allowed)

    def test_no_preference_includes_unspecified_and_whole_flats_are_not_roommate_filtered(self):
        self.assertTrue(self.alerts.matches({'kind': 'Room in shared flat'}, {}))
        self.assertTrue(self.alerts.matches({'kind': 'Whole flat for rent'}, {'for': 'Female'}))

    def test_alerts_never_include_over_budget_or_drop_a_must_have(self):
        filters = {'for': 'Any', 'max': 10000, 'must': ['Gym'], 'noDate': False}
        row = {'kind': 'Room in shared flat', 'for': 'Any', 'rent': 9000, 'tags': ['Gym'], 'avail': '2026-12-01'}
        self.assertTrue(self.alerts.matches(row, filters))
        self.assertFalse(self.alerts.matches(dict(row, rent=11000), filters))
        self.assertFalse(self.alerts.matches(dict(row, tags=[]), filters))
        self.assertFalse(self.alerts.matches(dict(row, avail=None), filters))
        self.assertIn('open to all', self.alerts.describe(filters))


if __name__ == '__main__':
    unittest.main()

"""Quota boundaries without external services."""
import unittest
from datetime import datetime
from premium_quota import quota_window


class QuotaWindowTests(unittest.TestCase):
    def test_existing_contract_is_unchanged(self):
        start = datetime(2026, 1, 15)
        end = datetime(2027, 1, 15)
        self.assertEqual(quota_window({'course_limit': 2}, start, end,
                                     datetime(2026, 8, 1)), (start, end))

    def test_maputo_month_boundary_and_year_rollover(self):
        start = datetime(2026, 1, 15)
        end = datetime(2027, 1, 15)
        snapshot = {'course_quota_period': 'calendar_month'}
        self.assertEqual(quota_window(snapshot, start, end,
                                     datetime(2026, 12, 31, 21, 59)),
                         (datetime(2026, 11, 30, 22), datetime(2026, 12, 31, 22)))
        self.assertEqual(quota_window(snapshot, start, end,
                                     datetime(2026, 12, 31, 22)),
                         (datetime(2026, 12, 31, 22), end))

    def test_first_month_is_clipped_to_contract(self):
        start = datetime(2026, 1, 15)
        end = datetime(2026, 2, 15)
        self.assertEqual(quota_window({'course_quota_period': 'calendar_month'},
                                     start, end, start),
                         (start, datetime(2026, 1, 31, 22)))

    def test_expiry_and_invalid_mode_fail_closed(self):
        start = datetime(2026, 1, 1)
        end = datetime(2026, 2, 1)
        with self.assertRaises(ValueError):
            quota_window({}, start, end, end)
        with self.assertRaises(ValueError):
            quota_window({'course_quota_period': 'invalid'}, start, end, start)

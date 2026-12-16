import importlib
import unittest
from datetime import datetime, timezone

class DomainTests(unittest.TestCase):
    def test_duration_and_missing_are_distinct(self):
        from bmg_controltech.domain import duration
        self.assertEqual(duration({'t':'0:04:42'}),282)
        self.assertEqual(duration('1 day 01:02:03'),90123)
        for value in ('---','0:99:00',None):
            with self.assertRaises(ValueError): duration(value)



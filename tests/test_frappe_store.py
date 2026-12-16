"""Contract tests for direct writes (not a replacement for Bench tests)."""
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from bmg_controltech.persistence import FrappeStore


class Record(SimpleNamespace):
    def get(self, key):
        return getattr(self, key, None)

    def as_dict(self):
        return vars(self)


class FrappeStoreTests(unittest.TestCase):
    def fixture(self, exists):
        now = datetime(2024, 1, 3, 8)
        old = datetime(2024, 1, 2, 8)
        children = [Record(name=None, owner=None, creation=None,
                           parentfield='intervals', idx=i) for i in (1, 2)]
        doc = Record(name='101-2024-01-02', doctype='Controltech Daily Activity',
                     owner='original@example.invalid', creation=old,
                     modified=old, modified_by='old@example.invalid',
                     intervals=children, docstatus=0)
        doc.meta = SimpleNamespace(get_table_fields=lambda: [SimpleNamespace(fieldname='intervals')])
        doc.update = MagicMock()
        doc.get_all_children = lambda: children
        doc.db_insert = MagicMock()
        doc.db_update = MagicMock()
        doc.update_child_table = MagicMock()
        for child in children:
            child.db_insert = MagicMock()
        f = MagicMock()
        f.db.exists.return_value = exists
        f.get_doc.return_value = doc
        f.session.user = 'Administrator'
        f.utils.now_datetime.return_value = now
        return f, doc, children, old, now

    def test_update_refreshes_timestamp_without_changing_creation(self):
        f, doc, children, old, now = self.fixture(True)
        FrappeStore(f).put(doc.doctype, doc.name, {'intervals': []})
        self.assertEqual(doc.modified, now)
        self.assertEqual(doc.modified_by, 'Administrator')
        self.assertEqual(doc.creation, old)
        self.assertEqual(doc.owner, 'original@example.invalid')
        for child in children:
            self.assertTrue(child.name)
            self.assertEqual(child.modified, now)
            self.assertEqual(child.creation, now)
        doc.db_update.assert_called_once()
        doc.update_child_table.assert_called_once_with('intervals')

    def test_insert_assigns_child_names_and_complete_metadata_before_write(self):
        f, doc, children, old, now = self.fixture(False)
        def check_child(child):
            self.assertTrue(child.name, 'Do not let db_insert invoke naming hooks')
            self.assertEqual(child.parent, doc.name)
            self.assertEqual(child.parenttype, doc.doctype)
            self.assertEqual(child.parentfield, 'intervals')
            self.assertEqual(child.creation, now)
            self.assertEqual(child.modified, now)
            self.assertEqual(child.owner, 'Administrator')
            self.assertEqual(child.modified_by, 'Administrator')
            self.assertEqual(child.docstatus, 0)
        for child in children:
            child.db_insert.side_effect = lambda child=child: check_child(child)
        FrappeStore(f).put(doc.doctype, doc.name, {'intervals': []})
        self.assertEqual([c.idx for c in children], [1, 2])
        self.assertEqual(len({c.name for c in children}), 2)
        doc.db_insert.assert_called_once()

import unittest
from unittest.mock import MagicMock,patch

class SchemaTests(unittest.TestCase):
    def test_existing_schema_never_replaced(self):
        from bmg_controltech.setup import bootstrap
        f=MagicMock();f.db.exists.return_value=True
        with patch('bmg_controltech.setup.frappe',f),patch('bmg_controltech.setup.validate_schema'):
            bootstrap()
        f.get_doc.assert_not_called()

    def test_curated_schema_only(self):
        from bmg_controltech.setup import definitions
        definitions_=definitions()
        self.assertEqual({d['name'] for d in definitions_},{'Machine Location','Controltech Daily Activity','Controltech Activity Interval','Automatic Fleet Tracker'})
        for doc in definitions_:
            names=[f['fieldname'] for f in doc['fields']]
            self.assertEqual(len(names),len(set(names)))
            self.assertEqual(doc['custom'],1)

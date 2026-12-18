import unittest
from bmg_controltech.reconciliation import (
    reconcile, reconcile_document, variance_basis, validate_document,
)


class VarianceBasisTests(unittest.TestCase):
    def test_truck_types_use_engine_hours(self):
        for kind in ('Truck', 'Tipper', 'Flatbed', 'Lowbed', 'Bowser',
                     'Concrete Pump Truck'):
            self.assertEqual(variance_basis(kind), ('Engine Hours', True))

    def test_heavy_machine_types_use_working_hours(self):
        for kind in ('Excavator', 'Wheel Excavator', 'Backhoe', 'Bulldozer',
                     'Grader', 'Roller', 'Wheel Loader', 'Forklift', 'Crane'):
            self.assertEqual(variance_basis(kind), ('Working Hours', True))

    def test_unknown_type_is_not_guessed(self):
        self.assertEqual(variance_basis('Unknown/Needs review'),
                         ('Needs classification', False))
        self.assertEqual(variance_basis(''), ('Needs classification', False))


class ReconcileTests(unittest.TestCase):
    def test_truck_variance_uses_engine_hours(self):
        out = reconcile('Truck', working_hours=10.0, working_known=1,
                        engine_hours=6.285833, engine_known=1,
                        physical_hours=5.0, physical_known=1)
        self.assertEqual(out['variance_basis'], 'Engine Hours')
        self.assertEqual(out['variance_basis_hours'], 6.285833)
        self.assertEqual(out['variance_available'], 1)
        self.assertAlmostEqual(out['variance_hours'], 1.285833, places=6)
        self.assertEqual(out['variance_direction'], 'Tracker Greater')

    def test_machine_variance_uses_working_hours(self):
        out = reconcile('Excavator', working_hours=9.0, working_known=1,
                        engine_hours=2.0, engine_known=1,
                        physical_hours=10.0, physical_known=1)
        self.assertEqual(out['variance_basis'], 'Working Hours')
        self.assertEqual(out['variance_basis_hours'], 9.0)
        self.assertEqual(out['variance_hours'], -1.0)
        self.assertEqual(out['variance_direction'], 'Physical Greater')

    def test_missing_physical_is_not_confirmed_zero(self):
        out = reconcile('Truck', working_hours=4.0, working_known=1,
                        engine_hours=3.0, engine_known=1,
                        physical_hours=0.0, physical_known=0)
        self.assertEqual(out['variance_basis_hours'], 3.0)
        self.assertEqual(out['variance_available'], 0)
        self.assertEqual(out['variance_hours'], 0.0)
        self.assertEqual(out['variance_direction'], '')

    def test_confirmed_zero_physical_is_a_real_zero(self):
        out = reconcile('Truck', working_hours=4.0, working_known=1,
                        engine_hours=3.0, engine_known=1,
                        physical_hours=0.0, physical_known=1)
        self.assertEqual(out['variance_available'], 1)
        self.assertEqual(out['variance_hours'], 3.0)
        self.assertEqual(out['variance_direction'], 'Tracker Greater')

    def test_truck_missing_engine_does_not_fall_back(self):
        out = reconcile('Truck', working_hours=8.0, working_known=1,
                        engine_hours=0.0, engine_known=0,
                        physical_hours=6.0, physical_known=1)
        self.assertEqual(out['variance_available'], 0)
        self.assertEqual(out['variance_basis_hours'], 0.0)

    def test_machine_missing_working_does_not_fall_back(self):
        out = reconcile('Excavator', working_hours=0.0, working_known=0,
                        engine_hours=8.0, engine_known=1,
                        physical_hours=6.0, physical_known=1)
        self.assertEqual(out['variance_available'], 0)
        self.assertEqual(out['variance_basis_hours'], 0.0)

    def test_unknown_type_no_variance(self):
        out = reconcile('Unknown/Needs review', working_hours=4.0,
                        working_known=1, engine_hours=3.0, engine_known=1,
                        physical_hours=2.0, physical_known=1)
        self.assertEqual(out['variance_available'], 0)
        self.assertEqual(out['variance_basis'], 'Needs classification')


class DocumentReconcileTests(unittest.TestCase):
    def test_positive_physical_auto_confirms(self):
        doc = {'controltech_type': 'Truck', 'engine_hours': 5.0,
               'engine_hours_known': 1, 'gps_hours': 9.0,
               'gps_hours_known': 1, 'physical_hours': 4.0,
               'physical_hours_known': 0}
        reconcile_document(doc)
        self.assertEqual(doc['physical_hours_known'], 1)
        self.assertEqual(doc['variance_basis'], 'Engine Hours')
        self.assertEqual(doc['variance_available'], 1)
        self.assertEqual(doc['variance_hours'], 1.0)
        self.assertEqual(doc['variance_direction'], 'Tracker Greater')
        self.assertEqual(
            doc['data_quality'],
            'Variance calculated using Engine Hours minus confirmed Physical Hours.')

    def test_zero_requires_explicit_confirmation(self):
        doc = {'controltech_type': 'Truck', 'engine_hours': 5.0,
               'engine_hours_known': 1, 'physical_hours': 0.0,
               'physical_hours_known': 0}
        reconcile_document(doc)
        self.assertEqual(doc['physical_hours_known'], 0)
        self.assertEqual(doc['variance_available'], 0)
        self.assertEqual(
            doc['data_quality'],
            'Physical hours not confirmed. Enter Physical Hours and tick Physical Hours Confirmed.')
        doc['physical_hours_known'] = 1
        reconcile_document(doc)
        self.assertEqual(doc['variance_available'], 1)
        self.assertEqual(doc['variance_hours'], 5.0)
        self.assertEqual(doc['variance_direction'], 'Tracker Greater')

    def test_negative_physical_is_rejected(self):
        doc = {'controltech_type': 'Truck', 'engine_hours': 5.0,
               'engine_hours_known': 1, 'physical_hours': -1.0,
               'physical_hours_known': 1}
        with self.assertRaises(ValueError):
            reconcile_document(doc)

    def test_missing_required_measurement_message(self):
        doc = {'controltech_type': 'Excavator', 'gps_hours': 0.0,
               'gps_hours_known': 0, 'engine_hours': 5.0,
               'engine_hours_known': 1, 'physical_hours': 2.0,
               'physical_hours_known': 1}
        reconcile_document(doc)
        self.assertEqual(doc['variance_basis'], 'Working Hours')
        self.assertEqual(doc['variance_available'], 0)
        self.assertIn('Working Hours', doc['data_quality'])
        self.assertIn('Physical hours are retained', doc['data_quality'])

    def test_unclassified_message(self):
        doc = {'controltech_type': 'Unknown/Needs review',
               'physical_hours': 2.0, 'physical_hours_known': 1}
        reconcile_document(doc)
        self.assertEqual(doc['variance_basis'], 'Needs classification')
        self.assertEqual(doc['variance_available'], 0)
        self.assertIn('needs review', doc['data_quality'])

    def test_hooks_validate_event_uses_shared_reconcile(self):
        from bmg_controltech import hooks
        self.assertEqual(
            hooks.doc_events['Automatic Fleet Tracker']['validate'],
            'bmg_controltech.reconciliation.validate_document')

    def test_validate_document_uses_frappe_throw(self):
        from unittest.mock import MagicMock, patch
        fake = MagicMock()
        doc = {'controltech_type': 'Truck', 'engine_hours': 5.0,
               'engine_hours_known': 1, 'physical_hours': 4.0,
               'physical_hours_known': 0}
        with patch.dict('sys.modules', {'frappe': fake}):
            validate_document(doc)
        self.assertEqual(doc['variance_available'], 1)
        self.assertEqual(doc['variance_hours'], 1.0)


class SchemaReconciliationTests(unittest.TestCase):
    def test_schema_edits_physical_and_adds_computed_basis_fields(self):
        from bmg_controltech.setup import definitions
        tracker = next(d for d in definitions()
                       if d['name'] == 'Automatic Fleet Tracker')
        fields = {f['fieldname']: f for f in tracker['fields']}
        self.assertEqual(fields['physical_hours']['read_only'], 0)
        self.assertEqual(fields['physical_hours_known']['read_only'], 0)
        self.assertEqual(fields['physical_hours_known']['label'],
                         'Physical Hours Confirmed')
        self.assertEqual(fields['variance_direction']['options'],
                         '\nTracker Greater\nPhysical Greater\nNo Variance')
        self.assertEqual(fields['variance_basis']['fieldtype'], 'Data')
        self.assertEqual(fields['variance_basis']['read_only'], 1)
        self.assertEqual(fields['variance_basis_hours']['fieldtype'], 'Float')
        self.assertEqual(fields['variance_basis_hours']['read_only'], 1)
        self.assertEqual(fields['variance_basis_hours']['precision'], '6')

    def test_report_fixture_is_standard_script_report(self):
        import json
        from pathlib import Path
        root = Path(__file__).resolve().parents[1] / 'bmg_controltech' / 'bmg_controltech' / 'report' / 'daily_fleet_reconciliation_report'
        meta = json.loads((root / 'daily_fleet_reconciliation_report.json').read_text(encoding='utf-8'))
        self.assertEqual(meta['doctype'], 'Report')
        self.assertEqual(meta['report_name'], 'Daily Fleet Reconciliation Report')
        self.assertEqual(meta['ref_doctype'], 'Automatic Fleet Tracker')
        self.assertEqual(meta['report_type'], 'Script Report')
        self.assertEqual(meta['is_standard'], 'Yes')
        self.assertEqual(meta['module'], 'BMG Controltech')
        self.assertEqual({r['role'] for r in meta['roles']},
                         {'System Manager', 'Stock User'})
        self.assertTrue((root / 'daily_fleet_reconciliation_report.py').is_file())
        self.assertTrue((root / 'daily_fleet_reconciliation_report.js').is_file())


if __name__ == '__main__':
    unittest.main()

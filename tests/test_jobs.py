import unittest
from unittest.mock import MagicMock, patch
import sys

class JobTests(unittest.TestCase):
    def module(self):
        fake=MagicMock();sys.modules['frappe']=fake
        sys.modules.pop('bmg_controltech.jobs',None)
        import bmg_controltech.jobs as jobs
        return jobs,fake

    def test_disabled_does_not_enqueue(self):
        jobs,f=self.module();f.get_single.return_value.enabled=0
        jobs.enqueue_locations();jobs.enqueue_activity()
        f.enqueue.assert_not_called()

    def test_completion_only_after_verified_work(self):
        jobs,f=self.module();settings=f.get_single.return_value;settings.enabled=1
        lock=f.cache.lock.return_value;lock.acquire.return_value=True
        with patch.object(jobs,'check_ready'), patch.object(jobs,'sync_locations',side_effect=ValueError('SECRET')):
            jobs.run_locations()
        f.db.rollback.assert_called_once()
        self.assertFalse(any('SECRET' in str(c) for c in f.get_doc.call_args_list))
        f.db.set_single_value.assert_not_called()
        lock.release.assert_called_once()

    def test_success_commits_marker_after_verified_work(self):
        jobs,f=self.module();f.get_single.return_value.enabled=1
        f.cache.lock.return_value.acquire.return_value=True
        events=[]
        f.db.commit.side_effect=lambda:events.append('commit')
        f.db.set_single_value.side_effect=lambda *a:events.append('marker')
        with patch.object(jobs,'check_ready'), patch.object(jobs,'sync_locations',side_effect=lambda s:events.append('verified') or 3), patch.object(jobs,'write_log',side_effect=lambda *a:events.append('log')):
            self.assertEqual(jobs.run_locations(),'Completed')
        self.assertEqual(events,['verified','log','marker','commit'])

    def test_partial_activity_never_writes(self):
        jobs,f=self.module()
        f.get_meta.return_value.has_field.return_value=True
        f.get_all.return_value=[]
        with patch.object(jobs,'Client') as cls, patch.object(jobs,'upsert') as save:
            client=cls.return_value.__enter__.return_value
            client.units.return_value=[{'id':101,'nm':'Demo','sens':{}}]
            client.report.return_value=([],0)
            with self.assertRaises(ValueError):jobs.sync_activity(f.get_single.return_value,'2024-01-02')
            save.assert_not_called()

    def test_activity_job_preserves_physical_and_recalculates_on_type_change(self):
        jobs,f=self.module()
        f.get_meta.return_value.has_field.return_value=True
        day='2024-01-02'
        unit={'id':101,'nm':'BMG Excavator T 123 ABC',
              'sens':{'1':{'n':'Working','t':'digital'}}}
        cells=['BMG Excavator T 123 ABC','Working','','','9:00:00','Demo yard','---','---','1','---']
        child={'d':0,'c':cells,'t1':1704142800,'t2':1704175200}
        row={'d':1,'c':cells,'t1':1704142800,'t2':1704175200,'r':[child]}
        engine_row={'uid':101,'t1':1704142800,'t2':1704164400,'d':0,
                    'c':['BMG Excavator T 123 ABC','','','','',{'v':21600,'t':'6:00:00'}]}
        from types import SimpleNamespace
        machines=[{'name':'DEMO-A','registration_no':'T123ABC'}]
        def get_all(doctype,*a,**k):
            if doctype=='Equipment Machine':
                return machines
            return [SimpleNamespace(unit_id='101')]
        f.get_all.side_effect=get_all
        existing={'physical_hours':5.0,'physical_hours_known':1,
                  'controltech_type':'Truck','variance_basis':'Engine Hours',
                  'variance_hours':1.0,'variance_available':1}
        class Store:
            def __init__(self,frappe): pass
            def get(self,doctype,key):
                return dict(existing) if doctype=='Automatic Fleet Tracker' else None
        saved={}
        def fake_upsert(store,doctype,key,payload):
            saved[(doctype,key)]=dict(payload)
            return dict(payload,name=key)
        with patch.object(jobs,'Client') as cls, patch.object(jobs,'FrappeStore',Store), patch.object(jobs,'upsert',fake_upsert):
            client=cls.return_value.__enter__.return_value
            client.units.return_value=[unit]
            client.report.return_value=([{'d':1,'r':[row]}],32400)
            client.engine_report.return_value=[engine_row]
            count=jobs.sync_activity(f.get_single.return_value,day)
        self.assertEqual(count,1)
        target=saved[('Automatic Fleet Tracker','101-'+day)]
        self.assertEqual(target['physical_hours'],5.0)
        self.assertEqual(target['physical_hours_known'],1)
        self.assertEqual(target['controltech_type'],'Excavator')
        self.assertEqual(target['variance_basis'],'Working Hours')
        self.assertEqual(target['variance_basis_hours'],9.0)
        self.assertEqual(target['variance_hours'],4.0)
        self.assertEqual(target['variance_direction'],'Tracker Greater')
        self.assertEqual(target['variance_available'],1)
        self.assertNotIn('status',target)

    def test_overlap_does_not_run(self):
        jobs,f=self.module();f.get_single.return_value.enabled=1
        f.cache.lock.return_value.acquire.return_value=False
        with patch.object(jobs,'sync_locations') as sync:jobs.run_locations();sync.assert_not_called()

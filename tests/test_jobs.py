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

    def test_overlap_does_not_run(self):
        jobs,f=self.module();f.get_single.return_value.enabled=1
        f.cache.lock.return_value.acquire.return_value=False
        with patch.object(jobs,'sync_locations') as sync:jobs.run_locations();sync.assert_not_called()

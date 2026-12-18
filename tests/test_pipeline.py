import unittest
from datetime import datetime, timezone

class PipelineTests(unittest.TestCase):
    def fixture(self, objects=False):
        unit={'id':101,'nm':'Demo T 123 ABC','sens':{'1':{'n':'Working','t':'digital'}}}
        cells=['Demo T 123 ABC','Working','','','0:04:42','Demo yard','---','---','1','---']
        if objects: cells=[{'t':v,'u':101} for v in cells]
        child={'d':0,'c':cells,'t1':1704142800,'t2':1704143082}
        row={'d':1,'c':cells,'t1':1704142800,'t2':1704143082,'r':[child]}
        return [unit],[{'d':1,'r':[row]}]

    def test_activity_strings_objects_projection_and_collision(self):
        from bmg_controltech.domain import activities, project
        machines=[{'name':'DEMO-A','registration_no':'T123ABC'}, {'name':'DEMO-B','registration_no':'T 123 ABC'}]
        for objects in (False,True):
            units,table=self.fixture(objects)
            data=activities(units,table,machines,'2024-01-02',282)[0]
            self.assertEqual(data['working_seconds'],282)
            self.assertEqual(data['mapping_status'],'Ambiguous')
            self.assertEqual(data['equipment_machine'],'')
            data['name']=data['activity_key']
            target=project(data)
            self.assertEqual(target['gps_hours'],282/3600)
            self.assertNotIn('physical_hours',target)
            self.assertNotIn('status',target)
            self.assertEqual(target['ending_location'],'')
            self.assertEqual(target['starting_location'],'Demo yard')

    def test_zero_timestamp_placeholder_child_stays_unknown(self):
        from bmg_controltech.domain import activities
        units,table=self.fixture()
        row=table[0]['r'][0];child=row['r'][0]
        row['t1']=row['t2']=child['t1']=child['t2']=0
        row['c'][4]='0:00:00'
        data=activities(units,table,[],'2024-01-02',0)[0]
        self.assertEqual(data['duration_available'],0)
        self.assertIsNone(data['working_seconds'])
        child['t1']=1704142800
        with self.assertRaises(ValueError):activities(units,table,[],'2024-01-02',0)

    def test_partial_report_not_zero(self):
        from bmg_controltech.domain import activities
        units,table=self.fixture()
        data=activities(units,[],[],'2024-01-02',0)[0]
        self.assertEqual(data['duration_available'],0)
        self.assertIsNone(data['working_seconds'])
        table[0]['r'][0]['d']=2
        with self.assertRaises(ValueError):activities(units,table,[],'2024-01-02',282)

    def test_schedule_timezone_readiness_and_holes(self):
        from bmg_controltech.domain import due_days, window
        before=datetime(2024,1,5,2,59,tzinfo=timezone.utc)
        after=datetime(2024,1,5,3,0,tzinfo=timezone.utc)
        self.assertEqual(due_days(before,'2024-01-01',{'2024-01-02'},3,2),['2024-01-01','2024-01-03'])
        self.assertEqual(due_days(after,'2024-01-01',{'2024-01-03'},3,2),['2024-01-02','2024-01-04'])
        start,end=window('2024-01-04',after)
        self.assertEqual(end-start,86399)
        with self.assertRaises(ValueError): window('2024-01-05',after)

    def test_invalid_position_preserves_previous_fix(self):
        from bmg_controltech.domain import location
        previous={'has_position':1,'latitude':1.2,'longitude':3.4,'position_epoch':100,'position_time':'1970-01-01 03:01:40','speed_kph':2}
        result=location({'id':101,'nm':'Demo','pos':{'x':float('nan')}},200,previous)
        self.assertEqual(result['longitude'],3.4)
        self.assertEqual(result['position_epoch'],100)
        self.assertEqual(location({'id':102,'nm':'Demo'},200)['has_position'],0)

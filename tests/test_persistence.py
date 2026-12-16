import unittest

class Store:
    def __init__(self):self.data={};self.fail=False
    def get(self,dt,key):return self.data.get((dt,key))
    def put(self,dt,key,data):self.data[dt,key]={'name':key,'docstatus':0,**data};return self.data[dt,key]
    def read(self,dt,key):
        data=dict(self.data[dt,key])
        if self.fail:data['machine_name']='wrong'
        return data

class PersistenceTests(unittest.TestCase):
    def test_verified_idempotent_write_and_submitted_guard(self):
        from bmg_controltech.persistence import upsert
        store=Store();payload={'machine_name':'Demo','working_seconds':282}
        upsert(store,'Automatic Fleet Tracker','demo-key',payload)
        upsert(store,'Automatic Fleet Tracker','demo-key',payload)
        self.assertEqual(len(store.data),1)
        store.data['Automatic Fleet Tracker','demo-key']['docstatus']=1
        with self.assertRaises(ValueError):upsert(store,'Automatic Fleet Tracker','demo-key',{'working_seconds':600})
        self.assertEqual(store.data['Automatic Fleet Tracker','demo-key']['working_seconds'],282)

    def test_integer_telemetry_read_back_from_float_fields(self):
        from bmg_controltech.persistence import verify
        # Wialon speed and zero/integral coordinates are often JSON integers;
        # Frappe Float columns read them back as floating-point values.
        verify({'speed_kph':0,'latitude':1,'longitude':0},
               {'speed_kph':0.0,'latitude':1.0,'longitude':0.0})
        with self.assertRaises(ValueError):
            verify({'speed_kph':1},{'speed_kph':1.01})
        with self.assertRaises(ValueError):
            verify({'position_epoch':1700000000},{'position_epoch':1700000001})

    def test_readback_failure_blocks_completion(self):
        from bmg_controltech.persistence import upsert
        store=Store();store.fail=True
        with self.assertRaises(ValueError):upsert(store,'Machine Location','101',{'machine_name':'Demo'})

    def test_numeric_unknown_coercion_and_child_verification(self):
        from bmg_controltech.persistence import verify
        verify({'working_seconds':None,'intervals':[{'duration_seconds':282}]},{'working_seconds':0,'intervals':[{'duration_seconds':282,'name':'row'}]})
        with self.assertRaises(ValueError): verify({'intervals':[{'duration_seconds':282}]},{'intervals':[]})

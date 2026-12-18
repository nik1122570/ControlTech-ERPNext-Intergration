import unittest
from bmg_controltech import domain

class EngineTests(unittest.TestCase):
 def test_unknown_placeholder_and_reported_duration(self):
  self.assertTrue(hasattr(domain,'engine_values'),'engine normalization missing')
  units=[{'id':1,'nm':'HOWO'},{'id':2,'nm':'FAW TIPPER'}]
  def row(uid,begin,end,seconds):
   return {'uid':uid,'t1':begin,'t2':end,'d':0,'c':[units[uid-1]['nm'],'','','','',{'t':'0:00:02' if seconds else '0:00:00','v':seconds}]}
  result=domain.engine_values(units,[row(1,0,0,0),row(2,1704142800,1704143762,2)],'2024-01-02')
  self.assertEqual(result['1']['engine_hours_known'],0)
  self.assertIsNone(result['1']['engine_hours'])
  self.assertEqual(result['2']['engine_seconds'],2)
  self.assertAlmostEqual(result['2']['engine_hours'],2/3600)
  self.assertEqual(result['2']['engine_hours_known'],1)

 def test_known_zero_sum_and_missing_inventory(self):
  units=[{'id':1,'nm':'FAW'}]
  row={'uid':1,'t1':1704142800,'t2':1704143800,'d':0,'c':['FAW','','','','',{'v':0}]}
  result=domain.engine_values(units,[row],'2024-01-02')['1']
  self.assertEqual((result['engine_hours_known'],result['engine_seconds']),(1,0))
  row['c'][5]={'v':2}
  result=domain.engine_values(units,[row,row],'2024-01-02')['1']
  self.assertEqual(result['engine_seconds'],4)
  with self.assertRaises(ValueError):domain.engine_values(units,[],'2024-01-02')
  with self.assertRaises(ValueError):domain.engine_values(units,[row],'2024-01-03')

 def test_engine_report_all_units(self):
  from bmg_controltech.vendor import Client
  self.assertTrue(hasattr(Client,'engine_report'))
  client=Client('unused');calls=[]
  def call(service,args):
   calls.append((service,args))
   return {'reportResult':{'tables':[{'name':'unit_group_engine_hours','rows':0,'header_type':['','time_begin','time_end','location_begin','location_end','duration','absolute_eh_begin','absolute_eh_end','duration_move','duration_stay']}]}}
  client.call=call
  self.assertEqual(client.engine_report('2024-01-02',[{'id':1},{'id':2}],901,902),[])
  self.assertEqual(calls[0][1]['reportTemplateId'],3)
  self.assertEqual(calls[0][1]['reportObjectIdList'],[1,2])

 def test_projection_carries_engine_independently(self):
  result=domain.project({'engine_hours_known':1,'engine_seconds':2,'engine_source':'vendor','controltech_type':'Truck'})
  self.assertEqual(result.get('engine_hours_known'),1)
  self.assertAlmostEqual(result['engine_hours'],2/3600)
  self.assertEqual(result['controltech_type'],'Truck')
  self.assertNotIn('physical_hours',result)

 def test_explicit_type_before_brands(self):
  self.assertTrue(hasattr(domain,'controltech_type'),'type normalization missing')
  for name,expected in [('HOWO','Truck'),('SHACMAN T123 ABC','Truck'),('FAW','Truck'),('FAW TIPPER','Tipper'),('HOWO Flat bed','Flatbed'),('SHACMAN Lowbed','Lowbed'),('BMG Backhoe','Backhoe'),('BMG Reach Stacker','Reach Stacker'),('BMG ConcretePumpTruck','Concrete Pump Truck'),('BMG Wheel Excavator','Wheel Excavator'),('BMG Skid Loader','Skid Loader'),('unlabelled','Unknown/Needs review')]:
   self.assertEqual(domain.controltech_type(name),expected)

import unittest

class VendorTests(unittest.TestCase):
    def test_pagination_and_scope(self):
        from bmg_controltech.vendor import Client
        client=Client('unused')
        calls=[]
        def call(service,args):
            calls.append((service,args))
            if service=='core/search_items':
                start=args['from'];return {'totalItemsCount':3,'items':[{'id':i,'nm':'Demo '+str(i)} for i in range(start,min(start+2,3))]}
            if service=='report/exec_report':return {'reportResult':{'tables':[{'name':'unit_group_digital_sensors','rows':0,'totalRaw':[None]*4+[{'v':0}]}]}}
            raise AssertionError(service)
        client.call=call
        units=client.units()
        self.assertEqual(len(units),3)
        rows,total=client.report('2024-01-02',units,901,902)
        self.assertEqual(rows,[])
        self.assertEqual(total,0)
        self.assertEqual(calls[-1][1]['reportObjectIdList'],[0,1,2])
        self.assertEqual(calls[-1][1]['reportTemplateId'],8)

    def test_unstable_inventory_rejected(self):
        from bmg_controltech.vendor import Client, SourceError
        c=Client('unused'); responses=iter([{'totalItemsCount':2,'items':[{'id':1}]},{'totalItemsCount':3,'items':[{'id':2}]}])
        c.call=lambda *args:next(responses)
        with self.assertRaises(SourceError): c.units()

    def test_logout_finally_and_sanitized_transport(self):
        from bmg_controltech.vendor import Client, SourceError
        c=Client('synthetic-placeholder'); calls=[]
        def call(service,args):
            calls.append(service)
            return {'eid':'synthetic-session'}
        c.call=call
        with self.assertRaises(ValueError):
            with c: raise ValueError('fixture')
        self.assertEqual(calls,['token/login','core/logout'])
        class Transport:
            def post(self,*args,**kwargs):raise RuntimeError('sensitive-response')
        c=Client('synthetic-placeholder',transport=Transport())
        with self.assertRaises(SourceError) as err:c.call('token/login',{})
        self.assertNotIn('sensitive',str(err.exception))

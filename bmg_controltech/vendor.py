"""Fixed-host, server-side Wialon client; never log request/response bodies."""
import json
import time
import requests
from .domain import window

URL = 'https://hst-api.wialon.com/wialon/ajax.html'

class SourceError(Exception):
    pass

class Client:
    def __init__(self, token, transport=None):
        self.token = token
        self.sid = None
        self.transport = transport or requests.Session()
        self.deadline = time.monotonic() + 1200

    def call(self, service, args):
        if time.monotonic() >= self.deadline:
            raise SourceError('Source deadline exceeded')
        body = {'svc':service, 'params':json.dumps(args)}
        if self.sid:
            body['sid'] = self.sid
        try:
            response = self.transport.post(URL, data=body, timeout=(10,60), allow_redirects=False)
            if response.status_code != 200:
                raise SourceError('Source HTTP failure')
            data = response.json()
            if isinstance(data,dict) and data.get('error'):
                raise SourceError('Source API failure')
            return data
        except Exception:
            raise SourceError('Source request failed; check access and service availability') from None

    def __enter__(self):
        self.sid = self.call('token/login', {'token':self.token}).get('eid')
        if not self.sid:
            raise SourceError('Source login failed')
        return self

    def __exit__(self, *exc):
        try:
            if self.sid:
                # Always attempt logout, including after the processing deadline.
                self.deadline = time.monotonic() + 65
                self.call('core/logout', {})
        except SourceError:
            pass
        finally:
            self.sid = None
            if hasattr(self.transport,'close'):
                self.transport.close()

    def units(self, flags=4097):
        items, total = [], None
        while total is None or len(items) < total:
            data = self.call('core/search_items', {'spec':{'itemsType':'avl_unit','propName':'sys_name','propValueMask':'*','sortType':'sys_name'},'force':1,'flags':flags,'from':len(items),'to':len(items)+199})
            count, page = data.get('totalItemsCount'), data.get('items')
            if not isinstance(count,int) or count <= 0 or not page or (total is not None and total != count):
                raise SourceError('Empty, changed or partial inventory')
            total = count
            items.extend(page)
            if len(items) > total or len({u['id'] for u in items}) != len(items):
                raise SourceError('Duplicate or oversized inventory')
        return items

    def report(self, day, units, resource, group):
        start, end = window(day)
        result = self.call('report/exec_report', {'reportResourceId':int(resource),'reportTemplateId':8,'reportObjectId':int(group),'reportObjectSecId':0,'reportObjectIdList':[u['id'] for u in units],'interval':{'from':start,'to':end,'flags':0},'tzOffset':10800,'lang':'en'})
        tables = result['reportResult']['tables']
        if len(tables) != 1 or tables[0]['name'] != 'unit_group_digital_sensors':
            raise SourceError('Unexpected template 8 report schema')
        table = tables[0]
        rows = []
        count = table['rows']
        if not isinstance(count,int) or count < 0:
            raise SourceError('Invalid report count')
        while len(rows) < count:
            end_row = min(len(rows)+199,count-1)
            page = self.call('report/select_result_rows', {'tableIndex':0,'config':{'type':'range','data':{'from':len(rows),'to':end_row,'level':5,'rawValues':1,'unitInfo':1}}})
            if not isinstance(page,list) or not page or len(page) > end_row-len(rows)+1:
                raise SourceError('Incomplete report rows')
            rows.extend(page)
        raw = table['totalRaw'][4]
        total = raw.get('v') if isinstance(raw,dict) else raw
        if isinstance(total,bool) or not isinstance(total,(int,float)) or total < 0 or int(total) != total:
            raise SourceError('Missing raw duration total')
        return rows, int(total)

    def engine_report(self, day, units, resource, group):
        start, end = window(day)
        result = self.call('report/exec_report', {'reportResourceId':int(resource),'reportTemplateId':3,'reportObjectId':int(group),'reportObjectSecId':0,'reportObjectIdList':[u['id'] for u in units],'interval':{'from':start,'to':end,'flags':0},'tzOffset':10800,'lang':'en'})
        tables = result['reportResult']['tables']
        matches = [(i,t) for i,t in enumerate(tables) if t['name']=='unit_group_engine_hours']
        if len(matches)!=1: raise SourceError('Missing engine table')
        index, table = matches[0]
        if table.get('header_type',[])[1:] != ['time_begin','time_end','location_begin','location_end','duration','absolute_eh_begin','absolute_eh_end','duration_move','duration_stay']:
            raise SourceError('Unexpected engine schema')
        count, rows = table['rows'], []
        if not isinstance(count,int) or count<0: raise SourceError('Invalid engine row count')
        while len(rows)<count:
            end_row = min(len(rows)+199,count-1)
            page = self.call('report/select_result_rows', {'tableIndex':index,'config':{'type':'range','data':{'from':len(rows),'to':end_row,'level':5,'rawValues':1,'unitInfo':1}}})
            if not isinstance(page,list) or not page or len(page)>end_row-len(rows)+1:
                raise SourceError('Incomplete engine rows')
            rows.extend(page)
        return rows

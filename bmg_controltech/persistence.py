"""Verified, natural-key persistence with no submissions or business hooks."""
import math
from datetime import date, datetime
from uuid import uuid4


def verify(expected, actual):
    for key, value in expected.items():
        got = actual.get(key)
        if isinstance(value,list):
            if len(value) != len(got or []):
                raise ValueError('Readback child count mismatch')
            for left,right in zip(value,got):
                verify(left,right)
        elif value is None:
            if got not in (None,0,''):
                raise ValueError('Readback unknown mismatch')
        elif isinstance(value,int):
            # Float database columns can return 0.0 for source integer 0.
            # Keep integer/epoch comparisons exact, not relatively tolerant.
            if not isinstance(got,(int,float)) or value != got:
                raise ValueError('Readback numeric mismatch')
        elif isinstance(value,float):
            if not isinstance(got,(int,float)) or not math.isclose(value,got,abs_tol=0.000001):
                raise ValueError('Readback numeric mismatch')
        elif value == '':
            if got not in ('',None):
                raise ValueError('Readback blank mismatch')
        elif str(value) != (got.isoformat(sep=' ') if isinstance(got,datetime) else str(got)):
            raise ValueError('Readback value mismatch')


def upsert(store, doctype, key, payload):
    existing = store.get(doctype,key)
    if existing and existing.get('docstatus',0) != 0:
        # A submitted projection must never be rewritten or silently marked current.
        verify(payload,existing)
        return existing
    store.put(doctype,key,payload)
    actual = store.read(doctype,key)
    verify(payload,actual)
    return actual


class FrappeStore:
    def __init__(self, frappe):
        self.frappe = frappe

    def get(self,doctype,key):
        if self.frappe.db.exists(doctype,key):
            return self.read(doctype,key)
        return None

    def read(self,doctype,key):
        return self.frappe.get_doc(doctype,key).as_dict()

    def put(self,doctype,key,payload):
        f = self.frappe
        exists = f.db.exists(doctype,key)
        stamp = f.utils.now_datetime()
        if exists:
            doc = f.get_doc(doctype,key)
            doc.update(payload)
        else:
            doc = f.get_doc({'doctype':doctype,'name':key,**payload})
            doc.owner = f.session.user
            doc.creation = stamp
            doc.docstatus = 0
        doc.modified = stamp
        doc.modified_by = f.session.user
        # db_insert/db_update bypass Document.save metadata preparation. Assign
        # names directly too: db_insert otherwise invokes set_new_name hooks.
        for field in doc.meta.get_table_fields():
            if field.fieldname not in payload:
                continue
            for idx, child in enumerate(doc.get(field.fieldname) or [], 1):
                if not child.name:
                    child.name = uuid4().hex
                child.parent = key
                child.parenttype = doctype
                child.parentfield = field.fieldname
                child.idx = idx
                child.docstatus = doc.docstatus
                child.owner = child.owner or f.session.user
                child.creation = child.creation or stamp
                child.modified = stamp
                child.modified_by = f.session.user
        # Deliberately avoid insert/save and their coexisting Server Scripts.
        if exists:
            doc.db_update()
            if 'intervals' in payload:
                doc.update_child_table('intervals')
        else:
            doc.db_insert()
            for child in doc.get_all_children():
                child.db_insert()
        return doc.as_dict()

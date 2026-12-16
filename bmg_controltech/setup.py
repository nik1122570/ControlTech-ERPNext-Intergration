"""Create only absent compatibility DocTypes; never replace live schemas."""
import json
from pathlib import Path
import frappe


def definitions():
    return json.loads(Path(__file__).with_name('compatibility_schema.json').read_text(encoding='utf-8'))


def bootstrap():
    for definition in definitions():
        if not frappe.db.exists('DocType',definition['name']):
            frappe.get_doc(definition).insert(ignore_permissions=True)
    validate_schema()


def validate_schema():
    for definition in definitions():
        meta = frappe.get_meta(definition['name'])
        for field in definition['fields']:
            actual = meta.get_field(field['fieldname'])
            if not actual:
                raise ValueError('Missing compatibility field: '+definition['name']+'.'+field['fieldname'])
            # Existing equipment links are retained, not downgraded to Data.
            allowed = {field['fieldtype']}
            if field['fieldname']=='equipment_machine':
                allowed.add('Link')
            if field['fieldname'] in ('status','variance_direction'):
                allowed.add('Select')
            if actual.fieldtype not in allowed:
                raise ValueError('Incompatible field type: '+definition['name']+'.'+field['fieldname'])
            if field.get('options') and actual.options != field['options']:
                raise ValueError('Incompatible link/table options')
        if meta.autoname != definition.get('autoname') and not definition.get('istable'):
            raise ValueError('Incompatible natural-key naming: '+definition['name'])

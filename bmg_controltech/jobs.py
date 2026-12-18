"""Site-owned background jobs. No public RPC endpoints or document hooks."""
import time
import uuid
from datetime import datetime
import frappe
from .domain import TZ, activities, due_days, location, local_time, project, engine_values, controltech_type
from .reconciliation import reconcile_document
from .vendor import Client
from .persistence import FrappeStore, upsert

SETTINGS = 'Controltech Integration Settings'
LOG = 'Controltech Integration Run'


def enqueue_locations():
    enqueue('locations')


def enqueue_activity():
    enqueue('activity')


def enqueue(kind):
    if frappe.get_single(SETTINGS).enabled:
        frappe.enqueue('bmg_controltech.jobs.run_'+kind, queue='long', timeout=1800,
                       job_id='bmg-controltech-'+kind, deduplicate=True, enqueue_after_commit=True)


def check_ready(settings, kind):
    from .setup import validate_schema
    if frappe.db.get_single_value('System Settings','time_zone') != 'Africa/Dar_es_Salaam':
        raise ValueError('Site timezone must be Africa/Dar_es_Salaam')
    validate_schema()
    if not settings.get_password('location_token' if kind=='locations' else 'report_token',raise_exception=False):
        raise ValueError('Missing source credential')
    if kind == 'activity':
        if not settings.start_date or not settings.report_resource_id or not settings.report_group_id:
            raise ValueError('Missing activity configuration')
        if not frappe.db.exists('DocType','Equipment Machine'):
            raise ValueError('Equipment Machine dependency missing')


def write_log(kind, status, day=None, count=0):
    # Fixed vocabulary only: never exception messages, tokens, vendor bodies,
    # unit inventories or request parameters in logs.
    frappe.get_doc(dict(doctype=LOG, job_kind=kind, status=status,
                        activity_date=day, verified_count=count,
                        finished_at=frappe.utils.now_datetime())).insert(ignore_permissions=True)


def run_locations():
    return run('locations')


def run_activity():
    return run('activity')


def run(kind):
    settings = frappe.get_single(SETTINGS)
    if not settings.enabled:
        return 'Disabled'
    lock = frappe.cache.lock(frappe.cache.make_key('bmg-controltech-worker'), timeout=2100)
    if not lock.acquire(blocking=False):
        return 'Busy'
    day = None
    try:
        check_ready(settings,kind)
        if kind == 'activity':
            completed = {str(x.activity_date) for x in frappe.get_all(LOG, filters={'job_kind':'activity','status':'Completed'}, fields=['activity_date'], limit_page_length=0)}
            days = due_days(datetime.now(TZ), settings.start_date, completed, int(settings.catchup_days or 7), 1)
            if not days:
                return 'Up to date'
            day = days[0]
            count = sync_activity(settings,day)
        else:
            count = sync_locations(settings)
        # The completion log and last-success marker commit atomically with
        # all verified writes. Any failure rolls the entire day back.
        write_log(kind,'Completed',day,count)
        frappe.db.set_single_value(SETTINGS,'last_'+kind+'_success',frappe.utils.now_datetime())
        frappe.db.commit()
        return 'Completed'
    except Exception:
        frappe.db.rollback()
        write_log(kind,'Failed',day)
        frappe.db.commit()
        return 'Failed'
    finally:
        lock.release()


def sync_locations(settings):
    store = FrappeStore(frappe)
    with Client(settings.get_password('location_token')) as client:
        units = client.units(flags=1025)
    epoch = int(time.time())
    for unit in units:
        key = str(unit['id'])
        payload = location(unit,epoch,store.get('Machine Location',key))
        upsert(store,'Machine Location',key,payload)
    return len(units)


def sync_activity(settings,day):
    fields = ['name']
    meta = frappe.get_meta('Equipment Machine')
    fields += [field for field in ('registration_no','traffic_portal_registration') if meta.has_field(field)]
    if len(fields) == 1:
        raise ValueError('Equipment registration fields missing')
    machines = frappe.get_all('Equipment Machine', fields=fields, limit_page_length=0)
    with Client(settings.get_password('report_token')) as client:
        units = client.units()
        rows, total = client.report(day,units,settings.report_resource_id,settings.report_group_id)
        engine_rows = client.engine_report(day,units,settings.report_resource_id,settings.report_group_id)
    payloads = activities(units,rows,machines,day,total)
    engine = engine_values(units,engine_rows,day)
    for payload in payloads:
        payload.update(engine[payload['unit_id']])
        payload['controltech_type'] = controltech_type(payload['machine_name'])
    # Missing unit groups are partial source, not a successfully completed day.
    if any(p['activity_status']=='Incomplete report' for p in payloads):
        raise ValueError('Partial report inventory')
    stamp, run_id = local_time(int(time.time())), str(uuid.uuid4())
    store = FrappeStore(frappe)
    for payload in payloads:
        payload.update(source_resource=str(settings.report_resource_id),source_template='8',run_id=run_id,extracted_at=stamp)
        source = upsert(store,'Controltech Daily Activity',payload['activity_key'],payload)
        target = project(source)
        existing = store.get('Automatic Fleet Tracker',payload['activity_key'])
        if existing:
            # Manual physical hours are editable on the target; preserve them
            # across telemetry refreshes. Direct persistence bypasses validate,
            # so reconcile explicitly after applying the new source measurements.
            for field in ('physical_hours','physical_hours_known'):
                if existing.get(field) is not None:
                    target[field] = existing.get(field)
        target['last_synced_at'] = stamp
        reconcile_document(target)
        upsert(store,'Automatic Fleet Tracker',payload['activity_key'],target)
    persisted = frappe.get_all('Controltech Daily Activity',filters={'activity_date':day},fields=['unit_id'],limit_page_length=0)
    if len(persisted) != len(units) or {p.unit_id for p in persisted} != {str(u['id']) for u in units}:
        raise ValueError('Persisted inventory mismatch')
    return len(payloads)

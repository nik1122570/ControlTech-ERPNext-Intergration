"""Daily Fleet Reconciliation Report: Automatic Fleet Tracker detail report.

Replica of Daily Fleet Variance Report with Working Hours and Engine Hours
columns. Variance basis: Trucks -> Engine Hours; Heavy machines -> Working
Hours. Missing measurements stay blank and never produce a variance.
"""
import frappe


def execute(filters=None):
    filters = filters or {}
    from_date = filters.get('from_date')
    to_date = filters.get('to_date')
    if not from_date or not to_date:
        frappe.throw('From Date and To Date are required.')

    conditions = [
        'ft.tracking_date >= %(from_date)s',
        'ft.tracking_date <= %(to_date)s',
        'IFNULL(ft.docstatus, 0) < 2',
    ]
    values = {'from_date': from_date, 'to_date': to_date}
    for field in ('fleet_owner', 'asset_group', 'equipment_machine',
                  'variance_direction', 'controltech_type'):
        if filters.get(field):
            conditions.append('ft.`' + field + '` = %(' + field + ')s')
            values[field] = filters.get(field)
    if filters.get('exceptions_only'):
        conditions.append('ft.variance_available = 1 AND ft.variance_hours <> 0')
    if filters.get('missing_reason_only'):
        conditions.append('ft.variance_available = 1 AND ft.variance_hours <> 0')
        conditions.append("IFNULL(TRIM(ft.reason), '') = ''")

    query = """
        SELECT
            ft.name,
            ft.tracking_date,
            ft.controltech_type,
            ft.fleet_owner,
            ft.asset_group,
            COALESCE(NULLIF(ft.equipment_machine, ''), ft.machine_name) AS equipment_machine,
            ft.machine_name,
            ft.status,
            CASE WHEN ft.gps_hours_known = 1 THEN ft.gps_hours ELSE NULL END AS gps_hours,
            CASE WHEN ft.engine_hours_known = 1 THEN ft.engine_hours ELSE NULL END AS engine_hours,
            CASE WHEN ft.physical_hours_known = 1 THEN ft.physical_hours ELSE NULL END AS physical_hours,
            ft.variance_basis,
            ft.variance_available,
            CASE WHEN ft.variance_available = 1 THEN ft.variance_basis_hours ELSE NULL END AS variance_basis_hours,
            CASE WHEN ft.variance_available = 1 THEN ft.variance_hours ELSE NULL END AS variance_hours,
            ft.variance_direction,
            ft.mileage,
            ft.starting_location,
            ft.ending_location,
            ft.reason,
            ft.remarks,
            ft.cost_center,
            ft.project,
            ft.source_activity
        FROM `tabAutomatic Fleet Tracker` ft
        WHERE """ + " AND ".join(conditions) + """
        ORDER BY ft.tracking_date ASC, ft.creation ASC, ft.name ASC
    """

    result = frappe.db.sql(query, values, as_dict=True)
    for row in result:
        row['reason_required'] = (
            'Required' if row.get('variance_available') == 1
            and row.get('variance_hours') not in (None, 0)
            and not (row.get('reason') or '').strip() else ''
        )
        row.pop('variance_available', None)

    columns = [
        {'label': 'Date', 'fieldname': 'tracking_date', 'fieldtype': 'Date', 'width': 105},
        {'label': 'Type Indicated in Controltech', 'fieldname': 'controltech_type', 'fieldtype': 'Data', 'width': 150},
        {'label': 'Fleet Owner', 'fieldname': 'fleet_owner', 'fieldtype': 'Data', 'width': 100},
        {'label': 'Asset Group', 'fieldname': 'asset_group', 'fieldtype': 'Data', 'width': 100},
        {'label': 'Equipment Machine', 'fieldname': 'equipment_machine', 'fieldtype': 'Link', 'options': 'Equipment Machine', 'width': 150},
        {'label': 'Machine Name', 'fieldname': 'machine_name', 'fieldtype': 'Data', 'width': 175},
        {'label': 'Status', 'fieldname': 'status', 'fieldtype': 'Data', 'width': 100},
        {'label': 'Working Hours', 'fieldname': 'gps_hours', 'fieldtype': 'Float', 'width': 115},
        {'label': 'Engine Hours', 'fieldname': 'engine_hours', 'fieldtype': 'Float', 'width': 110},
        {'label': 'Physical Hours', 'fieldname': 'physical_hours', 'fieldtype': 'Float', 'width': 110},
        {'label': 'Variance Basis', 'fieldname': 'variance_basis', 'fieldtype': 'Data', 'width': 125},
        {'label': 'Basis Hours', 'fieldname': 'variance_basis_hours', 'fieldtype': 'Float', 'width': 100},
        {'label': 'Variance Hours', 'fieldname': 'variance_hours', 'fieldtype': 'Float', 'width': 115},
        {'label': 'Variance Direction', 'fieldname': 'variance_direction', 'fieldtype': 'Data', 'width': 140},
        {'label': 'Reason Required', 'fieldname': 'reason_required', 'fieldtype': 'Data', 'width': 115},
        {'label': 'Mileage', 'fieldname': 'mileage', 'fieldtype': 'Float', 'width': 95},
        {'label': 'Starting Location', 'fieldname': 'starting_location', 'fieldtype': 'Small Text', 'width': 220},
        {'label': 'Ending Location', 'fieldname': 'ending_location', 'fieldtype': 'Small Text', 'width': 220},
        {'label': 'Reason', 'fieldname': 'reason', 'fieldtype': 'Small Text', 'width': 220},
        {'label': 'Remarks', 'fieldname': 'remarks', 'fieldtype': 'Small Text', 'width': 220},
        {'label': 'Cost Center', 'fieldname': 'cost_center', 'fieldtype': 'Link', 'options': 'Cost Center', 'width': 150},
        {'label': 'Project', 'fieldname': 'project', 'fieldtype': 'Link', 'options': 'Project', 'width': 150},
        {'label': 'Automatic Fleet Tracker', 'fieldname': 'name', 'fieldtype': 'Link', 'options': 'Automatic Fleet Tracker', 'width': 160},
        {'label': 'Source Activity', 'fieldname': 'source_activity', 'fieldtype': 'Link', 'options': 'Controltech Daily Activity', 'width': 155},
    ]

    message = (
        '<div class="reconciliation-note" style="margin:8px 0 12px;padding:9px 12px;'
        'border-radius:6px;background:var(--bg-color,#f8fafc);color:var(--text-muted,#455a64);font-size:12px;">'
        '<b>Variance rule:</b> Trucks use Controltech Engine Hours; heavy machines use Working Hours. '
        'Variance = Basis Hours &minus; confirmed Physical Hours. '
        'Blank hours mean unavailable or not confirmed, not zero. '
        'Unknown equipment types need classification before a variance can be calculated.'
        '</div>'
    )
    return columns, result, message

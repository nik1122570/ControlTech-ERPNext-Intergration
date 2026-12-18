"""Physical-hours reconciliation shared by the validate hook and activity job.

Trucks are measured against Controltech Engine Hours. Heavy machines are
measured against Controltech Working Hours. Unknown types are not guessed and
never receive a variance. Physical hours must be explicitly confirmed, so a
missing figure or untouched zero is not treated as a reported zero.
"""
import math

TRUCK_TYPES = ('Truck', 'Tipper', 'Flatbed', 'Lowbed', 'Bowser',
               'Concrete Pump Truck')
MACHINE_TYPES = ('Excavator', 'Wheel Excavator', 'Backhoe', 'Bulldozer',
                 'Grader', 'Roller', 'Wheel Loader', 'Skid Loader',
                 'Reach Stacker', 'Forklift', 'Crane', 'Loader')


def variance_basis(controltech_type):
    """Return (basis label, is_classified)."""
    kind = (controltech_type or '').strip()
    if kind in TRUCK_TYPES:
        return 'Engine Hours', True
    if kind in MACHINE_TYPES:
        return 'Working Hours', True
    return 'Needs classification', False


def reconcile(controltech_type, working_hours, working_known, engine_hours,
              engine_known, physical_hours, physical_known):
    """Calculate variance without fabricating missing measurements."""
    basis, classified = variance_basis(controltech_type)
    result = {
        'variance_basis': basis,
        'variance_basis_hours': 0.0,
        'variance_hours': 0.0,
        'variance_direction': '',
        'variance_available': 0,
    }
    if not classified:
        return result

    if basis == 'Engine Hours':
        available = bool(engine_known)
        measured = engine_hours
    else:
        available = bool(working_known)
        measured = working_hours

    if not available or measured is None:
        return result
    result['variance_basis_hours'] = float(measured)

    if not physical_known or physical_hours is None:
        return result

    variance = float(measured) - float(physical_hours)
    if abs(variance) < 0.0000001:
        variance = 0.0
        direction = 'No Variance'
    elif variance > 0:
        direction = 'Tracker Greater'
    else:
        direction = 'Physical Greater'
    result.update(variance_available=1, variance_hours=variance,
                  variance_direction=direction)
    return result


def _get(doc, key):
    if isinstance(doc, dict):
        return doc.get(key)
    if hasattr(doc, 'get'):
        return doc.get(key)
    return getattr(doc, key, None)


def _put(doc, key, value):
    if isinstance(doc, dict):
        doc[key] = value
    else:
        setattr(doc, key, value)


def _number(value):
    if value is None or value == '':
        return 0.0
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return 0.0
    number = float(value)
    if not math.isfinite(number):
        raise ValueError('Physical Hours must be a finite number.')
    return number


def reconcile_document(doc, throw=None):
    """Apply reconciliation to a mapping or Frappe document in place."""
    if throw is None:
        def _raise(message):
            raise ValueError(message)
        throw = _raise
    physical = _get(doc, 'physical_hours')
    physical_value = _number(physical)
    if physical_value < 0:
        throw('Physical Hours cannot be negative.')
    if physical is not None and physical_value > 0:
        # Positive entry implies confirmation. A deliberate zero still needs
        # the Physical Hours Confirmed checkbox.
        _put(doc, 'physical_hours_known', 1)
    confirmed = bool(_get(doc, 'physical_hours_known'))
    kind = _get(doc, 'controltech_type') or ''
    basis, classified = variance_basis(kind)
    result = reconcile(
        kind,
        _get(doc, 'gps_hours'), _get(doc, 'gps_hours_known'),
        _get(doc, 'engine_hours'), _get(doc, 'engine_hours_known'),
        physical_value, confirmed,
    )
    for key, value in result.items():
        _put(doc, key, value)
    if not classified:
        _put(doc, 'data_quality',
             'Controltech type needs review; variance basis cannot be selected. '
             'Physical hours are retained.')
        return
    if basis == 'Engine Hours':
        available = bool(_get(doc, 'engine_hours_known'))
        measured = _get(doc, 'engine_hours')
    else:
        available = bool(_get(doc, 'gps_hours_known'))
        measured = _get(doc, 'gps_hours')
    if not available or measured is None:
        _put(doc, 'data_quality',
             'Required variance hours unavailable from Controltech (' + basis +
             '). Physical hours are retained.')
        return
    if not confirmed:
        _put(doc, 'data_quality',
             'Physical hours not confirmed. Enter Physical Hours and tick '
             'Physical Hours Confirmed.')
        return
    _put(doc, 'data_quality',
         'Variance calculated using ' + basis + ' minus confirmed Physical Hours.')


def validate_document(doc):
    """Frappe doc_event validate entry point for Automatic Fleet Tracker."""
    import frappe
    reconcile_document(doc, throw=frappe.throw)

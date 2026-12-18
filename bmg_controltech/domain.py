"""Pure source normalization. Unknown telemetry is never evidence of zero."""
import json
from .engine import engine_values, controltech_type
import math
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Africa/Dar_es_Salaam")

def text(value):
    return value.get("t") if isinstance(value, dict) else value

def duration(value):
    match = re.fullmatch(r"(?:(\d+) days? )?(\d+):(\d{2}):(\d{2})", str(text(value)))
    if not match:
        raise ValueError("Unavailable duration")
    days, hours, minutes, seconds = (int(x or 0) for x in match.groups())
    if minutes > 59 or seconds > 59:
        raise ValueError("Invalid duration")
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def local_time(epoch):
    return datetime.fromtimestamp(epoch, TZ).strftime('%Y-%m-%d %H:%M:%S')


def window(day, now=None):
    now = now or datetime.now(TZ)
    start = datetime.fromisoformat(str(day)).replace(tzinfo=TZ)
    if start.date() >= now.astimezone(TZ).date():
        raise ValueError('Only completed days supported')
    return int(start.timestamp()), int((start + timedelta(days=1)).timestamp()) - 1


def due_days(now, start_date, completed, lookback=7, limit=2):
    local = now.astimezone(TZ)
    latest = local.date() - timedelta(days=1 if local.hour >= 6 else 2)
    first = max(datetime.fromisoformat(str(start_date)).date(), latest - timedelta(days=lookback-1))
    days = []
    while first <= latest and len(days) < limit:
        if str(first) not in completed:
            days.append(str(first))
        first += timedelta(days=1)
    return days


def location(unit, epoch, previous=None):
    p = unit.get('pos') or {}
    valid = all(isinstance(p.get(k), (int, float)) and not isinstance(p.get(k), bool) and math.isfinite(p[k]) for k in ('x','y','t'))
    valid = valid and -180 <= p['x'] <= 180 and -90 <= p['y'] <= 90 and 0 < p['t'] < 32503680000
    result = dict(controltech_unit_id=str(unit['id']), machine_name=unit['nm'], fleet_group='Controltech - All accessible units', source='Controltech / Wialon', sync_epoch=epoch, last_successful_sync=local_time(epoch))
    if valid:
        result.update(has_position=1, latitude=p['y'], longitude=p['x'], position_epoch=int(p['t']), position_time=local_time(p['t']), sync_note='Last known device position retrieved.')
        if isinstance(p.get('s'), (int,float)) and math.isfinite(p['s']):
            result['speed_kph'] = p['s']
    elif previous and previous.get('has_position'):
        result.update({k:previous.get(k) for k in ('has_position','latitude','longitude','position_epoch','position_time','speed_kph')})
        result['sync_note'] = 'No valid new fix; previous last-known position retained.'
    else:
        result.update(has_position=0, sync_note='Position unavailable.')
    return result


def activities(units, table, machines, day, total_seconds):
    names, index, groups = {}, {}, {}
    for unit in units:
        names.setdefault(unit['nm'], []).append(unit['id'])
    for machine in machines:
        for key in ('registration_no','traffic_portal_registration'):
            reg = ''.join((machine.get(key) or '').split()).upper()
            if reg:
                index.setdefault(reg, set()).add(machine['name'])
    for group in table:
        if len(group.get('r', [])) != group['d']:
            raise ValueError('Incomplete day grouping')
        for row in group.get('r', []):
            ids = names.get(text(row['c'][0]), [])
            if len(ids) != 1:
                raise ValueError('Ambiguous unit identity')
            groups.setdefault(ids[0], []).append(row)
    result = []
    for unit in units:
        matches = set()
        for reg in re.findall(r'(?<![A-Z0-9])T\s*\d{3}\s*[A-Z]{3}(?![A-Z0-9])', unit['nm'].upper()):
            matches.update(index.get(''.join(reg.split()), set()))
        sensors = [s['n'] for s in unit.get('sens', {}).values() if s.get('t') == 'digital' and 'Working' in s.get('n','')]
        rec = dict(activity_key=str(unit['id'])+'-'+day, unit_id=str(unit['id']), machine_name=unit['nm'], activity_date=day, equipment_machine=next(iter(matches)) if len(matches)==1 else '', mapping_status='Matched' if len(matches)==1 else 'Ambiguous' if matches else 'Unmatched', source_timezone='Africa/Dar_es_Salaam', source_semantics='Vendor Working digital sensor activation; not ignition or billable hours', duration_available=0, working_seconds=None, working_hours=None, activity_status='Incomplete report', sensor_names=', '.join(sensors), intervals=[])
        rows, totals = groups.get(unit['id'], []), []
        for row in rows:
            children = row.get('r', [])
            if len(children) != row['d']:
                raise ValueError('Incomplete intervals')
            if not row.get('t1'):
                if row.get('t2') or duration(row['c'][4]) != 0:
                    raise ValueError('Invalid interval grouping')
                for child in children:
                    if child.get('t1') or child.get('t2') or child.get('d') or duration(child['c'][4]) != 0:
                        raise ValueError('Invalid placeholder interval')
                continue
            totals.append(duration(row['c'][4]))
            for child in children:
                cells = child['c']
                ids = {c['u'] for c in cells if isinstance(c, dict) and 'u' in c}
                if child['d'] or (ids and ids != {unit['id']}) or len(cells) < 10:
                    raise ValueError('Invalid report interval')
                begin, end = child['t1'], child['t2']
                start_day, end_day = window(day)
                if not start_day <= begin <= end <= end_day:
                    raise ValueError('Interval outside requested day')
                rec['intervals'].append(dict(sensor_name=text(cells[1]), begin_epoch=begin, end_epoch=end, begin_local=local_time(begin), end_local=local_time(end), duration_seconds=duration(cells[4]), vendor_duration=text(cells[4]), mileage=text(cells[6]), max_speed=text(cells[7]), activations_count=str(text(cells[8])), adjusted_mileage=text(cells[9]), source_row=json.dumps(child, separators=(',',':'))))
        if totals:
            seconds = sum(totals)
            if seconds != sum(i['duration_seconds'] for i in rec['intervals']):
                raise ValueError('Report totals mismatch')
            rec.update(duration_available=1, working_seconds=seconds, working_hours=seconds/3600, activity_status='Reported activity')
        elif rows:
            rec['activity_status'] = 'No reported activity' if sensors else 'Missing sensor'
        rec.update(interval_count=len(rec['intervals']), source_rows=json.dumps(rows, separators=(',',':')))
        result.append(rec)
    if sum(r['working_seconds'] or 0 for r in result) != total_seconds:
        raise ValueError('Report grand total mismatch')
    return result


def project(source):
    intervals = source.get('intervals') or []
    first = min(intervals, key=lambda i:i['begin_epoch']) if intervals else None
    last = max(intervals, key=lambda i:i['end_epoch']) if intervals else None
    known = bool(source.get('duration_available') and source.get('activity_status') == 'Reported activity' and source.get('working_seconds') is not None)
    result = {target:source.get(origin) for target,origin in {'source_activity':'name','unit_id':'unit_id','tracking_date':'activity_date','source_date':'activity_date','machine_name':'machine_name','equipment_machine':'equipment_machine','source_extracted_at':'extracted_at','source_timezone':'source_timezone','mapping_status':'mapping_status','source_activity_status':'activity_status','source_semantics':'source_semantics','source_run_id':'run_id'}.items()}
    engine_known = bool(source.get('engine_hours_known') and source.get('engine_seconds') is not None)
    result.update(engine_hours_known=int(engine_known), engine_seconds=source.get('engine_seconds') if engine_known else None, engine_hours=source['engine_seconds']/3600 if engine_known else None, engine_source=source.get('engine_source') or '', controltech_type=source.get('controltech_type') or controltech_type(source.get('machine_name')))
    result.update(gps_hours_known=int(known), working_seconds=source['working_seconds'] if known else None, gps_hours=source['working_seconds']/3600 if known else None, first_activity_at=first['begin_local'] if first else None, last_activity_at=last['end_local'] if last else None, starting_location=text(json.loads(first['source_row'])['c'][5]) if first else '', ending_location='', mileage_known=0, data_quality='Physical hours and mileage not provided by this feed; operational status requires review.')
    return result

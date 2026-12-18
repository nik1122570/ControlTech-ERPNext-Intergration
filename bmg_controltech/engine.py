"""Vendor engine duration and explicit unit-name type; not physical hours."""
import json
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def controltech_type(name):
    name = (name or '').upper()
    for pattern, label in [(r'REACH[ -]?STACKER','Reach Stacker'), (r'CONCRETE[ -]?PUMP[ -]?TRUCK','Concrete Pump Truck'), (r'WHEEL[ -]?EXCAVATOR','Wheel Excavator'), (r'WHEEL[ -]?LOADER','Wheel Loader'), (r'SKID[ -]?LOADER','Skid Loader'), (r'FLAT[ -]?BED', 'Flatbed'), (r'LOW[ -]?BED','Lowbed'), (r'TIPPER','Tipper'), (r'BACKHOE','Backhoe'), (r'EXCAVATOR','Excavator'), (r'BULLDOZER|DOZER','Bulldozer'), (r'GRADER','Grader'), (r'ROLLER','Roller'), (r'CRANE','Crane'), (r'BOWSER','Bowser'), (r'LOADER','Loader'), (r'FORKLIFT','Forklift'), (r'TRUCK','Truck')]:
        if re.search(r'\b(?:'+pattern+r')\b', name):
            return label
    if re.search(r'\b(?:HOWO|SHACMAN|FAW)\b', name):
        return 'Truck'
    return 'Unknown/Needs review'


def engine_values(units, rows, day):
    start = datetime.fromisoformat(str(day)).replace(tzinfo=ZoneInfo('Africa/Dar_es_Salaam'))
    begin_day, end_day = int(start.timestamp()), int((start+timedelta(days=1)).timestamp())-1
    names = {}
    for unit in units:
        names.setdefault(unit['nm'], []).append(str(unit['id']))
    groups = {str(unit['id']): [] for unit in units}
    for row in rows:
        cells = row.get('c') or []
        if len(cells) < 6 or row.get('d',0):
            raise ValueError('Unexpected engine report grouping')
        uid = str(row.get('uid') or '')
        label = cells[0].get('t') if isinstance(cells[0],dict) else cells[0]
        if not uid:
            ids = names.get(label,[])
            if len(ids) != 1: raise ValueError('Ambiguous engine unit')
            uid = ids[0]
        if uid not in groups or names.get(label) != [uid]:
            raise ValueError('Engine unit identity mismatch')
        groups[uid].append(row)
    if any(not group for group in groups.values()):
        raise ValueError('Incomplete engine inventory')
    result = {}
    for uid, group in groups.items():
        total, known = 0, False
        for row in group:
            cell = row['c'][5]
            value = cell.get('v') if isinstance(cell,dict) else None
            if value is None:
                text = cell.get('t') if isinstance(cell,dict) else cell
                match = re.fullmatch(r'(?:(\d+) days? )?(\d+):(\d{2}):(\d{2})',str(text))
                if not match: raise ValueError('Invalid engine duration')
                days,hours,minutes,seconds = [int(v or 0) for v in match.groups()]
                if minutes>59 or seconds>59: raise ValueError('Invalid engine duration')
                value = days*86400+hours*3600+minutes*60+seconds
            if isinstance(value,bool) or not isinstance(value,(int,float)) or value < 0 or int(value) != value:
                raise ValueError('Invalid engine seconds')
            begin,end = row.get('t1',0),row.get('t2',0)
            if not begin or not end:
                if value: raise ValueError('Engine duration without timestamps')
                continue
            if not begin_day <= begin <= end <= end_day:
                raise ValueError('Engine interval outside requested day')
            known = True
            total += int(value)
        result[uid] = dict(engine_hours_known=int(known),engine_seconds=total if known else None,engine_hours=total/3600 if known else None,engine_source='Controltech / Wialon template 3: unit_group_engine_hours duration',engine_source_rows=json.dumps(group,separators=(',',':')))
    return result

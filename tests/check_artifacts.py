"""Validate built distributions, not just the source checkout."""
from pathlib import Path
import tarfile
import zipfile

required = {
    'bmg_controltech/hooks.py', 'bmg_controltech/modules.txt',
    'bmg_controltech/patches.txt', 'bmg_controltech/compatibility_schema.json',
    'bmg_controltech/jobs.py', 'bmg_controltech/vendor.py', 'bmg_controltech/engine.py',
    'bmg_controltech/reconciliation.py',
    'bmg_controltech/bmg_controltech/report/daily_fleet_reconciliation_report/daily_fleet_reconciliation_report.json',
    'bmg_controltech/bmg_controltech/report/daily_fleet_reconciliation_report/daily_fleet_reconciliation_report.py',
    'bmg_controltech/bmg_controltech/report/daily_fleet_reconciliation_report/daily_fleet_reconciliation_report.js',
    'bmg_controltech/bmg_controltech/doctype/controltech_integration_settings/controltech_integration_settings.json',
    'bmg_controltech/bmg_controltech/doctype/controltech_integration_settings/controltech_integration_settings.py',
    'bmg_controltech/bmg_controltech/doctype/controltech_integration_run/controltech_integration_run.json',
}
files = list(Path('dist').glob('*'))
assert any(p.suffix=='.whl' for p in files)
assert any(p.name.endswith('.tar.gz') for p in files)
for path in files:
    if path.suffix == '.whl':
        with zipfile.ZipFile(path) as archive: names=set(archive.namelist())
    elif path.name.endswith('.tar.gz'):
        with tarfile.open(path) as archive: names={n.split('/',1)[1] for n in archive.getnames() if '/' in n}
    else: continue
    assert required <= names, (path,required-names)
    assert not any(n.endswith(('.log','.env')) or '__pycache__' in n for n in names)
    print(path.name+': required application assets verified')

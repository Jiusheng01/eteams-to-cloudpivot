#!/usr/bin/env python3
"""Read-only CloudPivot app inventory via existing logged-in CDP session."""
import hashlib, json, sys, time
from datetime import datetime
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
OUT = ROOT / 'closure' / 'artifacts' / 'cloudpivot' / 'inventory'
OUT.mkdir(parents=True, exist_ok=True)
import os
tr = CdpTransport(target_id=os.environ.get('CDP_TARGET_ID') or '1E69701F615F9047C202A6BA8EB84D93')
def call(name, method, api, body=None):
    r = tr.request_json(method, api, body)
    p = OUT / (name + '.json')
    p.write_text(json.dumps({'capturedAt': datetime.now().astimezone().isoformat(), 'method': method, 'api': api, 'status': r.status, 'body': r.body}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(name, r.status, (r.body or {}).get('errcode') if isinstance(r.body, dict) else '', (r.body or {}).get('errmsg') if isinstance(r.body, dict) else '')
    return r
r = call('apppackage_list_all', 'GET', '/api/api/app/apppackage/list_all')
if not (r.status == 200 and isinstance(r.body, dict) and r.body.get('errcode') == 0):
    r = call('apppackage_list_page', 'GET', '/api/api/app/apppackage/list_page?page=1&size=200')
call('appgroup_list_v2', 'GET', '/api/api/app/appgroup/list/v2')
# Save compact app identity list from apppackage list_all
b = r.body or {}; data = b.get('data') if isinstance(b, dict) else None
if isinstance(data, dict): data = data.get('content') or data.get('list') or data.get('data')
if not isinstance(data, list): data = []
apps=[]
for a in data:
    if not isinstance(a, dict): continue
    apps.append({k:a.get(k) for k in ['id','code','name','appNameSpace','groupId','enabled','publish','deleted','createdTime','modifiedTime','remarks','fromAppMarket','builtInApp']})
(OUT/'apps_compact.json').write_text(json.dumps({'capturedAt': datetime.now().astimezone().isoformat(), 'count': len(apps), 'apps': apps}, ensure_ascii=False, indent=2), encoding='utf-8')
print('apps', len(apps), [(a['code'],a['name'],a['appNameSpace']) for a in apps])
# Fetch trees for each enabled non-deleted app (bounded)
for i,a in enumerate(apps):
    if not a.get('code') or a.get('deleted'): continue
    code = a['code']
    call('trees_' + hashlib.sha256(code.encode()).hexdigest()[:10], 'GET', '/api/api/app/apppackage/trees?appCode=' + code + '&expandAll=true')
    time.sleep(0.25)
print('calls', tr.call_count)

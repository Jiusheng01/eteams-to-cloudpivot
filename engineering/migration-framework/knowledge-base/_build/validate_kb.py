# -*- coding: utf-8 -*-
import json, sys
from pathlib import Path
from collections import Counter
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kb_common import *

errors = []; warnings = []; checks = {}

# 1. all json parse
jsons = sorted(KB.rglob('*.json'))
for p in jsons:
    try: json.load(open(p, encoding='utf-8'))
    except Exception as e: errors.append('JSON parse: %s: %s' % (p, e))
checks['jsonFiles'] = len(jsons)

# 2. required files
need = ['INDEX.json','README.md','platforms/cloudpivot/FEATURE_INVENTORY.json','platforms/cloudpivot/FEATURE_INVENTORY.md','platforms/eteams/FEATURE_INVENTORY.json']
for d in ['api','controls','properties','layouts','relations','formulas','workflows','permissions','views','rules','actions','zip-format','experiments','compatibility','known-issues']:
    need.append(d+'/README.md')
for n in need:
    if not (KB/n).exists(): errors.append('missing '+n)
checks['requiredFiles'] = len(need)

inv = json.load(open(KB/'platforms/cloudpivot/FEATURE_INVENTORY.json', encoding='utf-8'))
fs = inv['features']
REQ = ['featureId','featureName','category','designer','configurationEntry','relatedApis','configurationSchema','defaults','dependencies','constraints','creationMethod','updateMethod','saveValidation','publishValidation','runtimeBehavior','zipRepresentation','importBehavior','verificationStatus','evidence','correspondingTests']
missing=[]; badstatus=[]; badev=[]; emptyev=[]
allowed = {'static_verified','sample_verified','save_verified','export_verified','import_verified','runtime_verified','needs_dependency','not_verified'}
pathcount=0; missingpaths=[]
def chk_ev(x):
    global pathcount
    if isinstance(x,dict) and 'path' in x:
        pathcount+=1
        if not os.path.exists(ROOT/x['path']): missingpaths.append(x['path'])
    elif isinstance(x,list):
        for y in x: chk_ev(y)
for f in fs:
    for k in REQ:
        if k not in f: missing.append((f.get('featureId'),k))
    if f.get('verificationStatus') not in allowed: badstatus.append(f.get('featureId'))
    ev=f.get('evidence')
    if not ev: emptyev.append(f.get('featureId'))
    chk_ev(ev)
    for k in ('applicableVersion',):
        if f.get(k)!='8.6.51': badev.append((f['featureId'], f.get(k)))
if missing: errors.append('feature missing fields %d' % len(missing))
if badstatus: errors.append('bad status '+str(badstatus[:10]))
if missingpaths: errors.append('missing evidence paths: '+str(sorted(set(missingpaths))[:20]))
if badev: errors.append('bad version '+str(badev[:10]))
checks['features']=len(fs); checks['evidencePathRefs']=pathcount
checks['byStatus']=dict(Counter(f['verificationStatus'] for f in fs))
checks['byClass']=dict(Counter(f['featureClass'] for f in fs))

# 3. path check across all generated JSON
allobjs=[]
for p in jsons:
    if p.name in ('VALIDATION_REPORT.json',): continue
    try: allobjs.append(json.load(open(p,encoding='utf-8')))
    except: pass
badall=[]
def walk(x):
    if isinstance(x,dict):
        if isinstance(x.get('path'),str) and x['path'].startswith(('cloudpivot-export/','eteams-research/','eteams-form-export/','eteams-workflow-export/','migration-framework/')):
            if not os.path.exists(ROOT/x['path']): badall.append(x['path'])
        for v in x.values(): walk(v)
    elif isinstance(x,list):
        for v in x: walk(v)
for o in allobjs: walk(o)
if badall: errors.append('all-json missing paths '+str(sorted(set(badall))[:20]))
checks['missingPathsAllJson']=len(set(badall))

# 4. recount assertions
sc = load(B1+'inputs/control_schemas.json'); mx = load(CLOUD+'01-controls/control-property-matrix.json')['items']; rg=load(CLOUD+'01-controls/control-registry.json')['items']
recount={'schemas':len(sc),'propInstances':sum(len(x['schema']['properties']) for x in sc),'distinctNames':len(set(p for x in sc for p in x['schema']['properties'])),'registry':len(rg),'matrix':len(mx)}
checks['recount']=recount
if recount['schemas']!=51 or recount['propInstances']!=1163 or recount['distinctNames']!=188 or recount['registry']!=50: errors.append('recount mismatch')

# 5. INDEX sections paths exist
idx=json.load(open(KB/'INDEX.json',encoding='utf-8'))
for s in idx['sections']:
    for k in ('path','readme'):
        if not (KB/s[k]).exists(): errors.append('INDEX section missing '+s[k])
checks['indexSections']=len(idx['sections'])

# 6. eteams
et=json.load(open(KB/'platforms/eteams/FEATURE_INVENTORY.json',encoding='utf-8'))
checks['eteamsCapabilityFeatures']=len(et['features']); checks['eteamsPlatformFeatureChecks']=len(et['platformFeatureChecks'])
if not et['features'] or not et['platformFeatureChecks']: errors.append('eteams inventory empty')

# 7. no forbidden claims
if checks['byStatus'].get('import_verified',0) or checks['byStatus'].get('runtime_verified',0):
    errors.append('import/runtime verified unexpectedly > 0')

report={'schemaVersion':'1.0.0','generatedAt':NOW,'ok':len(errors)==0,'errors':errors,'warnings':warnings,'checks':checks}
with open(KB/'VALIDATION_REPORT.json','w',encoding='utf-8',newline='\n') as fh: json.dump(report,fh,ensure_ascii=False,indent=2)
print(json.dumps(report,ensure_ascii=False)[:3000])
raise SystemExit(0 if not errors else 1)

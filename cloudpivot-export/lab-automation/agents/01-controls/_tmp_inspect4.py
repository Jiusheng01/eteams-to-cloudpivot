import json, sys
sys.stdout.reconfigure(encoding='utf-8')
schemas = json.load(open('cloudpivot-export/batch1/inputs/control_schemas.json', encoding='utf-8'))
defaults = json.load(open('cloudpivot-export/batch1/inputs/control_defaults.json', encoding='utf-8'))
print('schema entries:', len(schemas))
for s in schemas:
    print(s.get('key'), '| info.type=', s.get('info',{}).get('type'), '| fct=', s.get('info',{}).get('formControllerType'), '| title=', s.get('info',{}).get('title'), '| schema props=', len((s.get('schema') or {}).get('properties', {}) or {}), '| top keys=', list(s.keys()))
print()
print('defaults keys:', list(defaults.keys()))
print('defaults[1]:', json.dumps(defaults.get('1'), ensure_ascii=False)[:2500])
print()
print('schema SINGLE-LINE keys:', list(schemas[1].keys()))
print('schema SINGLE-LINE top:', json.dumps({k:v for k,v in schemas[1].items() if k!='schema'}, ensure_ascii=False)[:1200])
print('schema SINGLE-LINE schema keys:', list(schemas[1]['schema'].keys()))
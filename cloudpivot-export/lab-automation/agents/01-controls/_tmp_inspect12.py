import json, sys
sys.stdout.reconfigure(encoding='utf-8')
inv=json.load(open('cloudpivot-export/batch1/existing-samples-inventory.json',encoding='utf-8'))
print('inv keys:', list(inv.keys()))
print(json.dumps(inv, ensure_ascii=False)[:4000])
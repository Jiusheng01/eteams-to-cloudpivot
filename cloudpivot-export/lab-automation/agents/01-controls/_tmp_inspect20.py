import json, sys, re
sys.stdout.reconfigure(encoding='utf-8')
main=open('cloudpivot-export/tools/probe/main.af392519.js',encoding='utf-8',errors='ignore').read()
i=main.find('e[e.Rate=20]="Rate"'); j=main.find('}(o||(o={}))', i)
seg=main[i:j]
form={int(v):n for n,v in re.findall(r'e\[e\.(\w+)=(\d+)\]="\1"', seg)}
print('form enum count', len(form))
print(sorted(form.items()))
k=main.find('e[e.ShortText=0]="ShortText"'); end=main.find('}(i||(i={}))', k)
seg2=main[k:end]
data={n:int(v) for n,v in re.findall(r'e\[e\.(\w+)=(\d+)\]="\1"', seg2)}
print('data enum count', len(data))
print(data)
# widget registry keys
pairs=re.findall(r'o\.jM\.(\w+),\{title:"([^"]*)"', main)
reg={k for k,_ in pairs}
print('registry keys', len(reg))
print('registered types from keys:', sorted(form[n] for n in form if n in reg))
print('unregistered enum types:', sorted((k,v) for k,v in form.items() if k not in reg))
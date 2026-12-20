import hashlib, json, sys, datetime
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'src'))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
from eteams_to_cloudpivot.security.import_guard import ImportGuard
out=HERE/'after-publish.zip'
tr=CdpTransport(target_id='9D7F22F754D26EBB16B46328DD667D00')
r=tr.request_bytes('POST','/api/api/app/apppackage/export',{'appCode':'cplab_exp_01'})
out.write_bytes(r.body or b'')
import zipfile
z=zipfile.ZipFile(out)
names=z.namelist()
crc=z.testzip()
dm=[]
for n in names:
    if n.endswith('.dm.json'):
        try: dm+=json.loads(z.read(n)).get('bizSchema',[]) or []
        except Exception: pass
forms=[]
for n in names:
    if n.endswith('.form.json'):
        try: forms+=json.loads(z.read(n)).get('bizSheets',[]) or []
        except Exception: pass
model=next((m for m in dm if m.get('code')=='lab_cov_ctrl_01'),None)
form=next((s for s in forms if s.get('code')=='lab_cov_ctrl_01'),None)
attrs=json.loads((form or {}).get('publishedAttributesJson') or '{}')
res={'schemaVersion':'1.0.0','generatedAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'runId':'RUN-20261219-COV-CTRL-EXPORT','api':'POST /api/api/app/apppackage/export','status':r.status,'contentType':r.content_type,'bytes':len(r.body or b''),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'zipEntries':len(names),'crcError':crc,'appCode':'cplab_exp_01','modelInZip':bool(model),'modelPublished':model.get('published') if model else None,'formInZip':bool(form),'formPublished':form.get('published') if form else None,'publishedControlCount':len(attrs),'publishedControlTypes':sorted({x.get('type') for x in attrs.values() if isinstance(x,dict)}),'evidenceZip':str(out.relative_to(ROOT)).replace('\\','/')}
(HERE/'EXPORT_VERIFICATION.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:res[k] for k in ('status','bytes','sha256','zipEntries','crcError','modelInZip','modelPublished','formInZip','formPublished','publishedControlCount')},ensure_ascii=False))

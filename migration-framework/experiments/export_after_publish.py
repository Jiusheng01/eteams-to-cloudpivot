import hashlib,json,zipfile,sys
from pathlib import Path
sys.path.insert(0,str(Path("migration-framework/src").resolve()))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
out=Path("migration-framework/artifacts/runs/RUN-20261219-APP-PUBLISH/after-app-publish.zip")
r=CdpTransport().request_bytes("POST","/api/api/app/apppackage/export",{"appCode":"cplab_exp_01"})
print("status",r.status,"type",r.content_type,"bytes",len(r.body or b""))
out.write_bytes(r.body or b"")
print("sha",hashlib.sha256(out.read_bytes()).hexdigest())
z=zipfile.ZipFile(out); print("entries",len(z.namelist()),"crc",z.testzip())
dm=json.loads(z.read([n for n in z.namelist() if n.endswith(".dm.json")][0])); fm=json.loads(z.read([n for n in z.namelist() if n.endswith(".form.json")][0])); wf=json.loads(z.read([n for n in z.namelist() if n.endswith(".workflow.json")][0]));
print("dm",[(m.get("code"),m.get("published")) for m in dm.get("bizSchema",[])])
print("forms",[(s.get("schemaCode"),s.get("code"),s.get("published"),len(str(s.get("publishedAttributesJson") or ""))) for s in fm.get("bizSheets",[]) if s.get("code")==s.get("schemaCode")])
print("workflows",len(wf.get("processTemplateMetadas") or []),[(w.get("workflowCode"),w.get("published")) for w in wf.get("processTemplateMetadas") or []])

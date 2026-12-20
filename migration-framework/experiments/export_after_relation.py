import hashlib,json,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
tr=CdpTransport(); r=tr.request_bytes("POST","/api/api/app/apppackage/export",{"appCode":"cplab_exp_01"}); print("status",r.status,"type",r.content_type,"bytes",len(r.body or b""),str((r.body or b"")[:200])[:200])
out=Path("migration-framework/artifacts/runs/RUN-20261219-0004-V2-REL/after-relation.zip"); out.write_bytes(r.body or b"")
print("sha",hashlib.sha256(out.read_bytes()).hexdigest())
try:
    z=zipfile.ZipFile(out); print("entries",len(z.namelist()),"testzip",z.testzip()); print("\n".join(z.namelist()[:30]))
except Exception as e: print("ZIPERROR",e)
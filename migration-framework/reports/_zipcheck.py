import zipfile,json,hashlib,os
from pathlib import Path
for z in ["eteams-to-cloudpivot-v3.0.0-alpha.zip","eteams-to-cloudpivot-v3.0.0-alpha-private-evidence.zip"]:
    zz=zipfile.ZipFile(z); print(z,zz.testzip(),len(zz.namelist())); names=zz.namelist(); print("private overlap", ("eteams-to-cloudpivot-v3.0.0-alpha/artifacts/source-ir/" in " ".join(names)), "DELIVERY_MANIFEST", any("DELIVERY_MANIFEST" in n for n in names)); print("sample",names[:5])
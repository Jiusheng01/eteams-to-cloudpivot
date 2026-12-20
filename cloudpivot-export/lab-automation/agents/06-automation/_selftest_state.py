import sys, tempfile, pathlib
sys.path.insert(0, r"D:\奥哲迁移\自动化\cloudpivot-export\lab-automation\agents\06-automation")
from tools.state_store import StateStore
p = pathlib.Path(tempfile.mkdtemp()) / "state.json"
s = StateStore(p)
k = s.key("p", "d", "b")
s.mark(k, "completed")
print("state_store", s.is_done(k), StateStore(p).is_done(k))

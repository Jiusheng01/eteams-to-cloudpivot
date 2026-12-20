import sys, unittest, pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from eteams_to_cloudpivot.core.jsonutil import diff_json, plan_sha, pointer_get
from eteams_to_cloudpivot.validators.json_schema import validate
from eteams_to_cloudpivot.reconciliation.diff_engine import classify_diff, minimal_repair_plan, summarize

class CoreTests(unittest.TestCase):
    def test_diff_pointer_exact(self):
        d=diff_json({"a":{"b":1},"keep":[1,2]},{"a":{"b":2},"keep":[1,2]})
        self.assertEqual([x["pointer"] for x in d],["/a/b"])
    def test_pointer_escape(self): self.assertEqual(pointer_get({"a/b":{"~k":3}},"/a~1b/~0k"),3)
    def test_plan_sha_stable(self):
        p={"appCode":"cplab_exp_01","operations":[{"id":"a","api":"/api/x","method":"GET"}]}; self.assertEqual(plan_sha(p),plan_sha({"operations":p["operations"],"appCode":p["appCode"]}))
    def test_schema_required_enum_anyof(self):
        s={"type":"object","required":["a"],"properties":{"a":{"enum":[1,2]},"b":{"anyOf":[{"type":"string"},{"type":"null"}]}}}
        self.assertEqual(validate({"a":1,"b":None},s),[])
        self.assertTrue(validate({"a":3,"b":1},s))
    def test_diff_summary_and_repair_are_non_destructive(self):
        ds=classify_diff({}, {"x":1}, {"y":2}); sm=summarize(ds); self.assertEqual(sm["counts"]["missing"],1); self.assertEqual(sm["counts"]["unexpected"],1)
        rp=minimal_repair_plan(ds); self.assertTrue(rp["dryRun"]); self.assertTrue(all(not a.get("applyAllowed") for a in rp["actions"]))
if __name__=="__main__": unittest.main()

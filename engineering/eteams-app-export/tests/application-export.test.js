const assert = require("node:assert/strict");
const {spawnSync} = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {test} = require("node:test");
const vm = require("node:vm");

const origin = "https://weapp.eteams.cn";
const cli = path.join(__dirname, "..", "export_application.py");
const formId = "9000000000000000087";
const linkedFormId = "9000000000000000088";
const workflowId = "9000000000000000089";
const unrelatedId = "9000000000000000090";
const longValue = "9000000000000000092";
const bindings = [
    {id:formId,module:"biaoge",name:"同名表单"},
    {id:linkedFormId,module:"workflow",name:"同名表单"},
];

function mockBrowser(mode) {
    let blob;
    const requests = [];
    class BrowserURL extends URL {
        static createObjectURL(value) { blob = value; return "blob:test"; }
        static revokeObjectURL() {}
    }
    class DOMParser {
        parseFromString(xml) {
            assert.equal(xml,"<mxGraphModel/>");
            const cells = [
                {vertex:"1",nodeId:"1",nodeType:"0"},
                {edge:"1",linkId:"7",source:"node_1",target:"node_2",hasCondition:"1",linkConditionInfo:"8"},
                {vertex:"1",nodeId:"2",nodeType:"3"},
            ];
            return {getElementsByTagName:()=>cells.map(cell=>({
                attributes:Object.entries(cell).map(([name,value])=>({name,value}))
            }))};
        }
    }
    const fetch = async (address, options) => {
        const url = new URL(address);
        assert.equal(url.origin, origin);
        assert.equal(options.credentials,"same-origin");
        const name = url.pathname.split("/").at(-1);
        requests.push({name,workflowId:url.searchParams.get("workflowId")});
        let data;
        switch (name) {
            case "getBaseInfoListTree":
                assert.deepEqual(JSON.parse(options.body),{belongType:1});
                if (mode==="discovery failed") return new Response("forbidden",{status:403});
                data = {total:2,datas:[{id:"1",name:"审批",children:[
                    {id:workflowId,title:"流程",status:1},{id:unrelatedId,title:"同名流程",status:1}
                ]}]};
                break;
            case "getEditForm":
                data = {data:{formId:url.searchParams.get("workflowId")===workflowId?bindings:[
                    {id:"100",module:"biaoge",name:"同名表单"}
                ]}};
                break;
            case "checkNewForm":
                assert.equal(JSON.parse(options.body).formId,linkedFormId);
                data = {newForm:true};
                break;
            case "getBaseInfoForFormDesigner":
                assert.equal(JSON.parse(options.body).workflowId,workflowId);
                data = {newDesigner:true,defaultLayout:true,dynamicDefaultLayout:false,defaultLayoutId:"23",
                    subcompanySupport:false,workflowDesc:"",workflowName:"流程",workflowType:"",workflowTypeName:"",
                    fieldFilterConfig:[],sysFieldNewMode:false};
                break;
            case "getFormLayout": {
                const id = url.searchParams.get("formId");
                const module = id === formId ? "biaoge" : "workflow";
                const comps = module === "biaoge" ? [{
                    id:"51",type:"FormData",config:{type:"FormData",sformId:linkedFormId}
                }] : [];
                data = {form:{id,module,name:"同名表单"},
                    formLayoutMultiple:{id:"23",isDefault:true,terminalType:"PC"},
                    formLayout:{id:"24",multipleLayoutId:"23",pageLayouts:[
                        {pageId:"24",module:module==="biaoge"?"FORMDATAREPORT":"WORKFLOW",terminalType:"PC",comps}
                    ]}};
                break;
            }
            case "formComponent": data = {data:[]}; break;
            case "list":
            case "fields":
            case "listBusinessField": data = []; break;
            case "getXml":
                assert.equal(new URLSearchParams(options.body).get("workflowId"),workflowId);
                if (mode==="chart failed") {
                    return new Response('{"code":200,"status":true,"data":{"exception":true,"long":'+longValue+'}}');
                }
                return new Response('{"code":200,"status":true,"data":{"xml":"<mxGraphModel/>","long":'+longValue+'}}');
            case "getWfpNodeLinkTable": data = [{id:"7"}]; break;
            case "getGroupList": data = [{id:"9",groupName:"审批人"}]; break;
            case "getOperatorGroupList":
                assert.equal(url.searchParams.get("paramGroupId"),"9");
                data = [{ruleType:"role"}];
                break;
            case "getConditionSet": data = {mapBaseId:"8"}; break;
            case "getConditionList": data = [{conditionId:"8",conditionCn:"金额大于零"}]; break;
            default: data = {};
        }
        return new Response(JSON.stringify({code:200,status:true,data}));
    };
    const context = {URL:BrowserURL,URLSearchParams,Blob,AbortSignal,AbortController,DOMParser,fetch,
        location:{href:origin+"/sp/formreport/designer/business/"+formId,origin},
        document:{querySelector:()=>null,body:{appendChild(){}},createElement:()=>({click(){},remove(){}})},
        console:{info(){}},setTimeout:()=>{},clearTimeout:()=>{},
        alert:()=>assert.fail("统一采集只应下载一个文件")};
    context.window = context;
    return {context,requests,getBlob:()=>blob};
}

function python(args, cwd) {
    const result = spawnSync(process.env.PYTHON || "python", [cli,...args], {
        cwd, encoding:"utf8", env:{...process.env,PYTHONUTF8:"1",PYTHONDONTWRITEBYTECODE:"1"}
    });
    if (result.error) throw result.error;
    return result;
}

for (const [mode, expected] of [["complete",0],["chart failed",2],["discovery failed",2]]) {
    test("browser capture and application package: " + mode, async () => {
        const directory = fs.mkdtempSync(path.join(os.tmpdir(),"eteams-app-test-"));
        try {
            const prepared = python(["prepare","--out","snippet.js"], directory);
            assert.equal(prepared.status,0,prepared.stderr);
            const browser = mockBrowser(mode);
            await vm.runInNewContext(fs.readFileSync(path.join(directory,"snippet.js"),"utf8"),browser.context);
            const captured = await browser.getBlob().text();
            const capture = JSON.parse(captured);
            const onlyRoot = mode==="discovery failed";
            assert.equal(capture.forms.length,onlyRoot?1:2);
            assert.equal(capture.discovery.selected,onlyRoot?0:1);
            assert.ok(!browser.requests.some(request=>request.workflowId===unrelatedId && request.name!=="getEditForm"));
            fs.writeFileSync(path.join(directory,"capture.json"),captured);
            const built = python(["build","capture.json","--out","result"], directory);
            assert.equal(built.status,expected,built.stderr+" "+built.stdout);
            const result = file=>fs.readFileSync(path.join(directory,"result",file),"utf8");
            const manifest = JSON.parse(result("applications.json"));
            assert.equal(manifest.status,expected===0?"complete":"partial");
            const [application] = manifest.applications;
            assert.equal(application.rootForm.formId,formId);
            const saved = JSON.parse(result("forms/biaoge/"+formId+".json"));
            assert.equal(saved.layout,capture.forms[0].bundle.layout);
            if (!onlyRoot) {
                const mapping = JSON.parse(result("form-workflow-mapping.json"));
                assert.equal(mapping.bindings.length,2);
                const deps = JSON.parse(result("dependency-map.json"));
                assert.equal(deps.crossFormLinks[0].targetFormId,linkedFormId);
                assert.ok(result("raw/workflows/batch/"+workflowId+"/xml.json").includes(longValue));
                const detail = JSON.parse(result("workflows/"+workflowId+".json"));
                if (mode==="complete") {
                    assert.equal(detail.nodes[0].operatorGroups[0].ruleCount,1);
                    assert.equal(detail.links[0].conditions[0].conditionCn,"金额大于零");
                } else {
                    assert.equal(detail.collection.status,"partial");
                    assert.match(result("completeness.json"),/workflow_api_error/);
                }
            }
            const retry = python(["build","capture.json","--out","result"],directory);
            assert.equal(retry.status,1);
            assert.equal(JSON.parse(result("applications.json")).status,manifest.status);
        } finally {
            fs.rmSync(directory,{recursive:true,force:true});
        }
    });
}

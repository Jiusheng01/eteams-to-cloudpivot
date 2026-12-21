/* eteams 新旧表单配置导出 V6：仅适用于当前已登录的 weapp.eteams.cn。
   在表单设计页面通过 DevTools Sources > Snippets 运行。
   仅调用已观察到的只读查询接口；不会修改表单、读取 Cookie 或发送到其他域名。
   数据保存在本机；响应原文可能包含表单创建者等内部元数据，按公司规则保管。 */
var eteamsFormExporter = (() => {
    "use strict";
    const origin = "https://weapp.eteams.cn";
    const baseInfoPath = "/api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner";
    async function read(path, method="POST", payload, formEncoded=false) {
        const opts = {method, credentials:"same-origin"};
        if (typeof AbortSignal !== "undefined") opts.signal = AbortSignal.timeout(30000);
        if (method === "POST") {
            opts.headers = {"Content-Type":formEncoded?"application/x-www-form-urlencoded;charset=UTF-8":"application/json;charset=UTF-8"};
            opts.body = formEncoded?new URLSearchParams(payload):JSON.stringify(payload);
        }
        const r = await fetch(origin+path, opts);
        if (!r.ok) throw new Error(path + " HTTP " + r.status);
        const raw = await r.text();
        let data;
        try { data = JSON.parse(raw); } catch { throw new Error(path + " 未返回 JSON"); }
        return {raw,data};
    }
    function envelope(r, name, predicate) {
        if (r.data?.code !== 200 || r.data.status !== true || r.data.fail === true || !predicate(r.data.data))
            throw new Error(name + " 返回内容异常");
        return r.data.data;
    }
    // 新版：按已核实的审批/业务台账入口分别查询，不猜测模块接口。
    async function exportNew(outer) {
        const q=outer.searchParams, business=outer.pathname.match(/^\/sp\/formreport\/designer\/business\/(\d+)\/?$/);
        const module=business?"biaoge":"workflow", pageModule=business?"FORMDATAREPORT":"WORKFLOW";
        const apiModule=business?"formdatareport":"workflow/core";
        if (!business && (outer.pathname !== "/sp/workflow/formdesigner" || q.get("module") !== "workflow" ||
            q.get("wfSymbol") !== "workflow" || q.get("type") !== "edit"))
            throw new Error("未识别到已验证的新/老版表单入口");
        const formId=business?business[1]:q.get("formId"), workflowId=business?null:q.get("workflowId");
        if (!/^\d+$/.test(formId||"") || (!business&&!/^\d+$/.test(workflowId||"")))
            throw new Error("表单或工作流 ID 缺失");
        const specifiedLayout=q.get("layoutMultiId")||"";
        if(specifiedLayout&&!/^\d+$/.test(specifiedLayout))throw new Error("布局 ID 不是有效数字字符串");
        if (!business && (q.get("entrance") !== "wfpath" || q.get("isDefault") !== "true" || q.get("fixedStartNode") !== "1"))
            throw new Error("新版非默认布局/其他入口尚未验证，请从默认表单设计器打开");
        if(business&&(specifiedLayout||q.get("layoutId")))throw new Error("新版业务台账独立布局入口尚未验证");
        let layoutMultiId, base=null, payload;
        if(business) {
            payload={formId,module,layoutId:"",customParam:{},designerParam:{onlyLayout:false,convert:false},form:{id:formId}};
        } else {
            const init = {wfSymbol:"workflow",type:"edit",module:"workflow",layoutMultiId:specifiedLayout,
                entrance:q.get("entrance"),workflowId,listType:q.get("listType") || "",formId,
                fixedStartNode:q.get("fixedStartNode"),otherParams:{needStartNodeLayoutId:true}};
            base = await read(baseInfoPath,"POST",init);
            const b = envelope(base,"初始化",x=>x && typeof x==="object");
            if (b.newDesigner !== true) throw new Error("不是新版编辑器，请等待老版 iframe 加载后再运行");
            if (b.defaultLayout !== true || b.dynamicDefaultLayout !== false || typeof b.defaultLayoutId !== "string" ||
                !/^\d+$/.test(b.defaultLayoutId) || (specifiedLayout && specifiedLayout !== b.defaultLayoutId))
                throw new Error("无法确认当前默认布局，停止导出以免错表");
            layoutMultiId = b.defaultLayoutId;
            const customParam = {wfSymbol:init.wfSymbol,type:init.type,module:init.module,layoutMultiId,
                entrance:init.entrance,workflowId,listType:init.listType,formId,fixedStartNode:init.fixedStartNode};
            for (const key of ["subcompanySupport","workflowDesc","workflowName","workflowType","workflowTypeName","fieldFilterConfig","sysFieldNewMode"]) {
                if (!Object.hasOwn(b,key)) throw new Error("新版初始化缺少 "+key);
                customParam[key]=b[key];
            }
            customParam.isDefault=true;
            payload={formId,module:"workflow",layoutId:"",layoutMultiId,customParam,
                designerParam:{onlyLayout:false,convert:false},form:{id:formId}};
        }
        const layout=await read("/api/"+apiModule+"/form/builder/getFormLayout?"+new URLSearchParams({formId}),"POST",payload);
        const d=envelope(layout,"新版布局",x=>x&&typeof x==="object");
        const f=d.formLayout,m=d.formLayoutMultiple;
        if(business)layoutMultiId=m?.id;
        if (d.form?.id!==formId || d.form?.module!==module || typeof layoutMultiId!=="string" ||
            !/^\d+$/.test(layoutMultiId) || m?.id!==layoutMultiId || m?.isDefault!==true ||
            (business&&m?.terminalType!=="PC") ||
            f?.multipleLayoutId!==layoutMultiId || typeof f.id!=="string" || !/^\d+$/.test(f.id) ||
            !Array.isArray(f.pageLayouts) || !f.pageLayouts.length)
            throw new Error("返回表单与当前设计器不一致");
        const pages=f.pageLayouts;
        if(pages.some(p=>p.pageId!==f.id || !Array.isArray(p.comps) || p.module!==pageModule || (business&&p.terminalType!=="PC")))
            throw new Error("页面布局 ID 或组件结构不一致");
        const issues=[], templates={}, dictionaries={}, ids=new Set();
        let compCount=0;
        function scan(n) {
            if (!n || typeof n!=="object") return;
            if (typeof n.templateId==="string" && /^\d+$/.test(n.templateId)) ids.add(n.templateId);
            else if (typeof n.templateId==="number") {
                if (Number.isSafeInteger(n.templateId)&&n.templateId>0) ids.add(String(n.templateId));
                else issues.push({kind:"unsafe_template_id",detail:"数据源 ID 非安全整数，未猜测"});
            }
            Object.values(n).forEach(scan);
        }
        for(const p of pages) for(const c of p.comps) {compCount++; scan(c.config);}
        for(const templateId of ids) {
            try {
                const r=await read("/api/form/datasources/queryDataSourcesByTemplateId/"+templateId,"POST",{templateId});
                const t=r.data.formDataTemplate;
                if(t?.id!==templateId || !Array.isArray(t.detailsList) || t.detailsList.some(x=>x.templateId!==templateId))
                    throw new Error("数据源响应不匹配");
                templates[templateId]=r.raw;
                if(String(t.dropDownLevel)!=="1" || t.hasRelate===true || t.detailsList.some(x=>x.hasSubs===true||x.hasSubs==="true"))
                    issues.push({kind:"complex_template_pending",templateId,detail:"多级或关联选项未验证完整性"});
            } catch(err) {issues.push({kind:"template_request_failed",templateId,detail:String(err.message||err)});}
        }
        // 目录用于识别类型，不应当作当前表单字段；三个目录保留独立原文。
        async function catalog(key,path,method,body,validate) {
            try {
                const r=await read(path,method,body);
                envelope(r,key,validate);
                dictionaries[key]=r.raw;
            } catch(err){issues.push({kind:"dictionary_request_failed",name:key,detail:String(err.message||err)});}
        }
        await catalog("formComponent","/api/form/local/formComponent","POST",{needLayoutComponent:true},x=>Array.isArray(x?.data));
        await catalog("designerComponentList","/api/ebuilder/coms/component/list?"+new URLSearchParams({pageId:f.id,module:pageModule,returnCompTmpl:"1"}),"GET",undefined,Array.isArray);
        await catalog("allFields","/api/workflow/core/form/field/manage/list/all/fields","POST",{customParam:{needAllComponents:true},module:"form"},Array.isArray);
        await catalog("businessSystemFields","/api/"+apiModule+"/business/listBusinessField","POST",{module,browserParam:{module},scenario:"FORM_FIELD_QB_CODE"},Array.isArray);
        const bundle={source:"eteams-new-form",exportSchemaVersion:6,module,formId,...(business?{}:{workflowId}),layoutMultiId,
            activeLayoutId:f.id,layoutIdSource:business?"business_server_default_layout":"workflow_base_default_layout",componentCount:compCount,
            baseInfo:base?.raw??null,layout:layout.raw,templates,dictionaries,issues};
        return {bundle,name:d.form.name||f.name||formId,suffix:"新版表单配置"};
    }
    async function collectCurrent() {
        if (location.origin !== origin) throw new Error("请在已登录的泛微表单设计页面运行。");
        const outer = new URL(location.href);
        // 当前工作流设计器实际加载的 iframe 地址是布局 ID 的来源。
        const frame = document.querySelector("#form_builder");
        const inner = frame ? new URL(frame.getAttribute("src"), origin) : outer;
        if (inner.origin !== origin) throw new Error("表单编辑器不是同源页面");
        const match = inner.pathname.match(/^\/formapp\/freeform\/edit\/(\d+)\/(workflow|biaoge)\/?$/);
        if (!match) return exportNew(outer);
        const formId = match[1], module = match[2];
        const apiModule = module === "workflow" ? "workflow/core" : "formdatareport";
        if (inner.searchParams.has("apiModule") && inner.searchParams.get("apiModule") !== apiModule)
            throw new Error("表单模块与接口模块不一致");
        const outerId = outer.searchParams.get("formId") ||
            outer.pathname.match(/^\/sp\/formreport\/designer\/business\/(\d+)\/?$/)?.[1];
        if (outerId && outerId !== formId) throw new Error("表单 ID 不一致");
        let layoutMultiId = inner.searchParams.get("layoutMultiId");
        let layoutIdSource = "iframe_url";
        if (!layoutMultiId && frame) {
            try {
                const actual = new URL(frame.contentWindow.location.href);
                if (actual.origin === origin && actual.pathname === inner.pathname) {
                    layoutMultiId = actual.searchParams.get("layoutMultiId");
                    if (layoutMultiId) layoutIdSource = "loaded_iframe_url";
                }
            } catch { /* 访问不到 iframe 实际地址时不猜测 */ }
        }
        return exportOld({formId,module,apiModule,layoutMultiId,layoutIdSource,interactive:true});
    }
    async function exportOld({formId,module,apiModule,layoutMultiId,layoutIdSource,interactive=false,requireDefault=false}) {
        const query = (path, params, formEncoded) => read(path, "POST", params, formEncoded);
        const base = "/api/" + apiModule + "/form/old/";
        let preview;
        if (!layoutMultiId && module === "biaoge") {
            // 试验性默认布局查询：同一个已观察到的只读接口，不猜测任何 ID。
            // 仅接受服务端明确标为当前表单 PC 默认布局、版本对应一致的结果。
            try {
                const candidate = await query(base + "findPreviewFrom", {formId, module}, true);
                const d = candidate.data, f = d.formLayout, m = f?.formLayoutMultiple;
                if (d.formId === formId && d.form?.id === formId && d.form?.module === module &&
                    f?.formId === formId && typeof f.multipleLayoutId === "string" && /^\d+$/.test(f.multipleLayoutId) &&
                    m?.id === f.multipleLayoutId && m?.form?.id === formId && m?.isDefault === true &&
                    m?.terminalType === "PC" && m?.versionId === f.id && f.layoutDetail) {
                    preview = candidate;
                    layoutMultiId = f.multipleLayoutId;
                    layoutIdSource = "server_default_layout";
                }
            } catch { /* 不支持省略参数：回退到当前请求中手工取得的 ID */ }
            if (!layoutMultiId && interactive) {
                const entered = prompt("未能自动确认默认布局。请从当前表单 Network → findPreviewFrom → Payload 复制 layoutMultiId（仅数字）。\n当前表单 ID：" + formId);
                if (entered === null) return;
                layoutMultiId = entered.trim();
                layoutIdSource = "manual_observed_request";
            }
        }
        if (!layoutMultiId || !/^\d+$/.test(layoutMultiId))
            throw new Error("布局 ID 未识别，请核对当前表单的预览请求");
        if (!preview) preview = await query(base + "findPreviewFrom", {formId, module, layoutMultiId}, true);
        if (String(preview.data.formId) !== formId || !preview.data.formLayout?.layoutDetail ||
            String(preview.data.formLayout.multipleLayoutId) !== layoutMultiId)
            throw new Error("表单主响应与当前表单/布局不一致");
        if (module === "biaoge" && (preview.data.form?.module !== module ||
            preview.data.formLayout.formId !== formId || preview.data.formLayout.formLayoutMultiple?.id !== layoutMultiId))
            throw new Error("业务台账响应的模块/布局元数据不一致");
        if (requireDefault) {
            const f = preview.data.formLayout, m = f.formLayoutMultiple;
            if (preview.data.form?.id !== formId || preview.data.form.module !== module ||
                f.formId !== formId || m?.id !== layoutMultiId || m?.isDefault !== true ||
                m?.terminalType !== "PC" || m?.versionId !== f.id)
                throw new Error("无法确认关联表单的 PC 默认布局");
        }
        const layout = JSON.parse(preview.data.formLayout.layoutDetail);
        const fields = await query(base + "findFieldLayoutList", {formId, module});
        if (String(fields.data.formId) !== formId || !Array.isArray(fields.data.fieldLayoutList))
            throw new Error("字段列表响应与当前表单不一致");
        const ids = new Set();
        function scan(n) {
            if (!n || typeof n !== "object") return;
            // ID 需要保留为字符串，不能经 JS Number 舍入。
            if (typeof n.templateId === "string" && /^\d+$/.test(n.templateId)) ids.add(n.templateId);
            Object.values(n).forEach(scan);
        }
        scan(layout);
        const templates = {}, issues = [];
        for (const templateId of ids) {
            const item = templates[templateId] = {};
            try {
                const def = await query("/api/form/datasources/queryDataTemplateById", {templateId});
                if (String(def.data.templateId) !== templateId || !def.data.formDataTemplate)
                    throw new Error("模板定义不匹配");
                item.definition = def.raw;
                const details = await query("/api/formdatareport/biaoge/queryDateDetailsByDetails", {templateId, detailsLevel:"1"});
                if (String(details.data.templateId) !== templateId || !Array.isArray(details.data.templateDetailsList))
                    throw new Error("模板选项不匹配");
                item.details = details.raw;
                if (String(def.data.formDataTemplate.dropDownLevel) !== "1" || details.data.templateDetailsList.some(x => x.hasSubs === true || x.hasSubs === "true"))
                    issues.push({kind:"multilevel_template_pending", templateId, detail:"仅一级接口已验证，未猜测子级参数"});
            } catch (err) {
                issues.push({kind:"template_request_failed", templateId, detail:String(err.message || err)});
            }
        }
        const bundle = {source:"eteams-old-form", exportSchemaVersion:4, module, apiModule, formId, layoutMultiId, layoutIdSource,
            activeLayoutId:preview.data.formLayout.id,
            preview:preview.raw, fields:fields.raw, templates, issues};
        return {bundle,name:preview.data.form?.name || preview.data.formLayout.name || formId,suffix:"老版表单配置"};
    }
    async function collectLinked({formId,module,workflowId}) {
        if (location.origin !== origin || !/^\d+$/.test(formId) || !["biaoge","workflow"].includes(module) ||
            (module === "workflow" && !/^\d+$/.test(workflowId)))
            throw new Error("关联表单的 ID 或模块不明确");
        const apiModule = module === "workflow" ? "workflow/core" : "formdatareport";
        const check = await read("/api/"+apiModule+"/form/core/checkNewForm", "POST", {formId,module});
        const {newForm} = envelope(check,"识别关联表单设计器",x=>typeof x?.newForm === "boolean");
        if (module === "biaoge") {
            if (newForm) return exportNew(new URL("/sp/formreport/designer/business/"+formId, origin));
            return exportOld({formId,module,apiModule,requireDefault:true});
        }
        const params = {wfSymbol:"workflow",type:"edit",module,entrance:"wfpath",isDefault:"true",
            fixedStartNode:"1",formId,workflowId};
        if (newForm) return exportNew(new URL("/sp/workflow/formdesigner?"+new URLSearchParams(params),origin));
        const baseInfo = await read(baseInfoPath,"POST",{
            wfSymbol:params.wfSymbol,type:params.type,module,formId,layoutMultiId:"",entrance:"",
            workflowId:"",listType:"",fixedStartNode:"",otherParams:{needStartNodeLayoutId:true}
        });
        const base = envelope(baseInfo,"关联老版布局初始化",x=>typeof x?.defaultLayoutId === "string");
        const result = await exportOld({formId,module,apiModule,layoutMultiId:base.defaultLayoutId,
            layoutIdSource:"workflow_base_default_layout",requireDefault:true});
        result.bundle.baseInfo = baseInfo.raw;
        return result;
    }
    async function downloadCurrent() {
        try {
            const result = await collectCurrent();
            if (!result) return;
            const {bundle,name,suffix} = result;
            const blob = new Blob([JSON.stringify(bundle, null, 2)], {type:"application/json"});
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = String(name).replace(/[\\/:*?"<>|]/g,"_") + "_" + suffix + ".json";
            document.body.appendChild(a);
            a.click();
            a.remove();
            setTimeout(() => URL.revokeObjectURL(url), 1500);
            const description = bundle.source === "eteams-new-form"
                ? "新版配置已下载。组件："+bundle.componentCount
                : "配置已下载。布局来源："+bundle.layoutIdSource;
            alert(description+"；引用数据源："+Object.keys(bundle.templates).length+"；待核对问题："+bundle.issues.length+"。");
        } catch (err) {
            alert("导出停止：" + String(err.message || err));
        }
    }
    return {collectCurrent,collectLinked,downloadCurrent};
})();
if (typeof eteamsAppBundle === "undefined") eteamsFormExporter.downloadCurrent();

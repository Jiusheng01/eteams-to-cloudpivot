async function captureEteamsApplication() {
    const origin = "https://weapp.eteams.cn";
    if (location.origin !== origin) throw new Error("请在已登录的泛微表单设计页运行");

    const current = await eteamsFormExporter.collectCurrent();
    if (!current) throw new Error("表单采集已取消");
    const {formId, module} = current.bundle;
    const root = {formId, module, name:current.name};
    const rootKey = module + "/" + formId;
    const files = new Map();
    const forms = new Map([[rootKey, current]]);
    const expectedForms = new Map([[rootKey, root]]);
    const workflowItems = new Map();
    const relations = [];
    const issues = [];
    const basePath = "/api/bs/workflow/pathdef/baseSet";
    const listPath = basePath + "/getBaseInfoListTree";
    const currentUrl = new URL(location.href);
    const currentWorkflow = current.bundle.workflowId ||
        (module === "workflow" && currentUrl.pathname === "/sp/workflow/formdesigner"
            ? currentUrl.searchParams.get("workflowId") : null);
    const idString = value => typeof value === "string" && /^\d+$/.test(value) ? value
        : Number.isSafeInteger(value) && value > 0 ? String(value) : null;
    const errorText = error => String(error?.message || error);

    async function read(path, body) {
        const options = {credentials:"same-origin", signal:AbortSignal.timeout(30000)};
        if (body) Object.assign(options, {
            method:"POST", headers:{"Content-Type":"application/json;charset=UTF-8"}, body:JSON.stringify(body)
        });
        const response = await fetch(origin + path, options);
        if (!response.ok) throw new Error("HTTP " + response.status);
        const raw = await response.text();
        const envelope = JSON.parse(raw);
        if (envelope?.code !== 200 || envelope.status !== true || envelope.fail === true ||
            !envelope.data || envelope.data.exception) throw new Error("接口响应不完整");
        return envelope.data;
    }

    const candidates = new Map();
    let listed = 0;
    let checked = 0;
    try {
        const tree = await read(listPath, {belongType:1});
        if (!Array.isArray(tree.datas)) throw new Error("流程分类列表缺失");
        for (const category of tree.datas) {
            if (!Array.isArray(category?.children)) continue;
            for (const item of category.children) {
                const id = idString(item?.id);
                if (!id) {
                    issues.push({kind:"invalid_workflow_id"});
                    continue;
                }
                if (!candidates.has(id)) candidates.set(id,{
                    id, name:item.title || item.defaultWorkflowName || "", category, item:{...item,id}
                });
            }
        }
        listed = candidates.size;
        if (tree.total != null && Number(tree.total) !== listed)
            issues.push({kind:"workflow_count_mismatch", reported:tree.total, listed});
    } catch (error) {
        issues.push({kind:"workflow_list_failed", detail:errorText(error)});
    }
    if (idString(currentWorkflow) && !candidates.has(currentWorkflow)) {
        candidates.set(currentWorkflow, {id:currentWorkflow, name:current.name});
        issues.push({kind:"current_workflow_absent_from_list", workflowId:currentWorkflow});
    }

    // Only workflow IDs with explicit form bindings, or the current editor's workflow ID, enter the package.
    const grouped = new Map();
    for (const candidate of candidates.values()) {
        const {id, category, item} = candidate;
        let linked = [];
        try {
            const base = await read(basePath + "/getEditForm?belongType=1&workflowId=" + id);
            const config = base.data ?? base;
            if (!config || typeof config !== "object" || Array.isArray(config) ||
                (config.formId != null && !Array.isArray(config.formId)))
                throw new Error("流程表单绑定字段格式异常");
            if (config.formId == null && ![true, 1, "1"].includes(config.isFree))
                throw new Error("流程基础配置未返回表单绑定");
            linked = (config.formId || []).map(form=>({
                formId:idString(form?.id), module:form?.module, name:form?.name || ""
            }));
            if (linked.some(form=>!form.formId || !["workflow","biaoge"].includes(form.module)))
                issues.push({kind:"unresolved_form_binding", workflowId:id});
            checked++;
        } catch (error) {
            issues.push({kind:"workflow_binding_read_failed", workflowId:id, detail:errorText(error)});
        }
        const linkedToRoot = linked.some(form=>form.formId === formId && form.module === module);
        if (!linkedToRoot && id !== currentWorkflow) continue;
        workflowItems.set(id, {id,name:candidate.name});
        if (category) {
            if (!grouped.has(category)) grouped.set(category, []);
            grouped.get(category).push(item);
        }
        if (!linkedToRoot) {
            relations.push({...root, workflowId:id, evidence:"designer_url"});
            issues.push({kind:"current_workflow_binding_unconfirmed", workflowId:id});
        }
        for (const form of linked) {
            if (!form.formId || !["workflow","biaoge"].includes(form.module)) continue;
            const key = form.module + "/" + form.formId;
            if (!expectedForms.has(key)) expectedForms.set(key, {...form,workflowId:id});
            relations.push({...form,workflowId:id,evidence:"workflow_base_set"});
        }
    }
    const selectedCategories = Array.from(grouped, ([category, children])=>({...category,children}));
    const listedIds = new Set(selectedCategories.flatMap(category=>category.children.map(item=>item.id)));
    const extra = [...workflowItems.values()].filter(item=>!listedIds.has(item.id));
    if (extra.length) selectedCategories.push({children:extra.map(item=>({id:item.id,title:item.name}))});

    const workflowExporter = window.__eteamsWfExporter.make({
        validateResponses:true,
        storage:{save:(path,raw)=>files.set(path,raw),read:path=>files.get(path)}
    });
    for (const item of workflowItems.values()) {
        console.info("泛微应用导出 · 审批流程", item.id, item.name);
        try {
            await workflowExporter.runOne(item.id,item.name);
        } catch (error) {
            issues.push({kind:"workflow_collection_failed", workflowId:item.id, detail:errorText(error)});
        }
    }
    for (const [key, target] of expectedForms) {
        if (forms.has(key)) continue;
        try {
            forms.set(key, await eteamsFormExporter.collectLinked(target));
        } catch (error) {
            issues.push({kind:"linked_form_collection_failed", formId:target.formId, module:target.module,
                detail:errorText(error)});
        }
    }
    const capture = {
        schema:"eteams-app-capture/1", capturedAt:new Date().toISOString(), root,
        discovery:{listed, checked, selected:workflowItems.size},
        expectedForms:[...expectedForms.values()], forms:[...forms.values()].map(({name,bundle})=>({name,bundle})),
        relations, issues, workflowTree:{data:{datas:selectedCategories,total:workflowItems.size}},
        workflowFiles:Object.fromEntries([...files].filter(([path])=>/^\d+\//.test(path)))
    };
    const blob = new Blob([JSON.stringify(capture)], {type:"application/json"});
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "eteams-capture-" + formId + ".json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1500);
    console.info("泛微应用导出已下载", {forms:forms.size,workflows:workflowItems.size,issues:issues.length});
}

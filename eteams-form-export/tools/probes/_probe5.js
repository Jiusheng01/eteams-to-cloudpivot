async function call(path, body) {
  const r = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: {'Content-Type':'application/json;charset=UTF-8'}, body: JSON.stringify(body) });
  const t = await r.text();
  let j=null; try{j=JSON.parse(t)}catch(e){}
  return {status:r.status, json:j, text:t.slice(0,200)};
}
const out = {};
const variants = [
  ['workflow_default', { pageNo:1, pageSize:100, module:'workflow', formSearchEntity:{isDelete:0,orderData:'',moduleType:'WORKFLOW',menuCode:'',permissionSetCode:''} }],
  ['workflow_emptyEntity', { pageNo:1, pageSize:100, module:'workflow', formSearchEntity:{} }],
  ['workflow_noEntity', { pageNo:1, pageSize:100, module:'workflow' }],
  ['workflow_deleted', { pageNo:1, pageSize:100, module:'workflow', formSearchEntity:{isDelete:1,orderData:'',moduleType:'WORKFLOW',menuCode:'',permissionSetCode:''} }],
  ['biaoge', { pageNo:1, pageSize:100, module:'biaoge', formSearchEntity:{isDelete:0,orderData:'',moduleType:'BIAOGE',menuCode:'',permissionSetCode:''} }],
  ['formreport', { pageNo:1, pageSize:100, module:'formreport', formSearchEntity:{isDelete:0,orderData:'',moduleType:'WORKFLOW',menuCode:'',permissionSetCode:''} }],
  ['ebuilder', { pageNo:1, pageSize:100, module:'ebuilder', formSearchEntity:{isDelete:0,orderData:'',moduleType:'WORKFLOW',menuCode:'',permissionSetCode:''} }],
];
out.results = {};
for (const [k,b] of variants) {
  const r = await call('/api/workflow/core/form/formmanage/getFormPage', b);
  const d = r.json && r.json.data && r.json.data.pageDatas;
  out.results[k] = { status:r.status, code: r.json&&r.json.code, total: d&&d.totalCount, n: d&&d.result&&d.result.length, msg: r.json&&r.json.msg, preview: !d ? r.text : undefined };
}
// categories variants
for (const [k,b] of [['cats_wf',{module:'workflow'}],['cats_empty',{}],['cats_biaoge',{module:'biaoge'}]]) {
  const r = await call('/api/workflow/core/form/formmanage/getFormCategories', b);
  out['cat_'+k] = { status:r.status, code:r.json&&r.json.code, n: r.json&&r.json.data&&r.json.data.formCategories&&r.json.data.formCategories.length, names: (r.json&&r.json.data&&r.json.data.formCategories||[]).map(c=>c.name), msg:r.json&&r.json.msg };
}
return out;

async function postForm(path, params){const r=await fetch(path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'},body:new URLSearchParams(params)}); const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){} return {status:r.status, len:t.length, code:j&&j.code, msg:j&&j.msg, text:t.slice(0,200), json:j};}
async function postJson(path, body){const r=await fetch(path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json;charset=UTF-8'},body:JSON.stringify(body)}); const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){} return {status:r.status,len:t.length,code:j&&j.code,msg:j&&j.msg,text:t.slice(0,200),json:j};}
const fid='3505780230795930291';
const out={};
out.previewMeta=(()=>{const d=JSON.parse(null||'{}'); return null;})();
const variants=[
 ['fl_old_formId_module', {formId:fid,module:'workflow'}],
 ['fl_old_formId_module_layout', {formId:fid,module:'workflow',layoutMultiId:'111536379812515' }],
 ['fl_old_formId_only', {formId:fid}],
 ['fl_old_formId_module_wf', {formId:fid,module:'workflow',wfSymbol:'workflow'}],
];
out.fl={};
for(const [k,p] of variants){ const r=await postForm('/api/workflow/core/form/old/findFieldLayoutList',p); out.fl[k]={status:r.status,code:r.code,msg:r.msg,len:r.len}; }
// json variant
const rj=await postJson('/api/workflow/core/form/old/findFieldLayoutList',{formId:fid,module:'workflow'});
out.fl_json={status:rj.status,code:rj.code,msg:rj.msg,len:rj.len};
// template query old
const t=await postForm('/api/form/datasources/queryDataTemplateById',{templateId:'7965598198590324124'});
out.templateOld={status:t.status,code:t.code,msg:t.msg,len:t.len};
const t2=await postForm('/api/formdatareport/biaoge/queryDateDetailsByDetails',{templateId:'7965598198590324124',detailsLevel:'1'});
out.templateDetails={status:t2.status,code:t2.code,msg:t2.msg,len:t2.len};
// new template for comparison
const t3=await postJson('/api/form/datasources/queryDataSourcesByTemplateId/7965598198590324124',{templateId:'7965598198590324124'});
out.templateNew={status:t3.status,code:t3.code,msg:t3.msg,len:t3.len};
return out;

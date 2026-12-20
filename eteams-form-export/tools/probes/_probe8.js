async function call(path, body) {
  const r = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: {'Content-Type':'application/json;charset=UTF-8'}, body: JSON.stringify(body) });
  const t = await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){}
  return {status:r.status, len:t.length, json:j, text:t.slice(0,300)};
}
const fid='1344219734573752334', lmid='1344219734573752336';
const base = {wfSymbol:'workflow',type:'edit',module:'workflow',layoutMultiId:lmid,entrance:'',workflowId:'',listType:'',formId:fid,fixedStartNode:'',isDefault:true};
const payload1 = {formId:fid,module:'workflow',layoutId:'',layoutMultiId:lmid,customParam:base,designerParam:{onlyLayout:false,convert:false},form:{id:fid}};
const r1 = await call('/api/workflow/core/form/builder/getFormLayout?formId='+fid, payload1);
const out = {r1:{status:r1.status,len:r1.len,code:r1.json&&r1.json.code,msg:r1.json&&r1.json.msg,dataKeys:r1.json&&r1.json.data&&Object.keys(r1.json.data),preview:JSON.stringify(r1.json).slice(0,800)}};
if (r1.json && r1.json.data) {
  const d=r1.json.data; const fl=d.formLayout; const flm=d.formLayoutMultiple;
  out.r1.detail = {formKeys:d.form&&Object.keys(d.form).slice(0,20), formId:d.form&&d.form.id, formModule:d.form&&d.form.module, flKeys:fl&&Object.keys(fl).slice(0,40), flId:fl&&fl.id, flMultipleId:fl&&fl.multipleLayoutId, pageLayoutsLen:fl&&fl.pageLayouts&&fl.pageLayouts.length, flmKeys:flm&&Object.keys(flm).slice(0,30), flmId:flm&&flm.id, flmDefault:flm&&flm.isDefault};
}
return out;

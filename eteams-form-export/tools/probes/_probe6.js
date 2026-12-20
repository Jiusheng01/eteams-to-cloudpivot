async function call(path, body) {
  const r = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: {'Content-Type':'application/json;charset=UTF-8'}, body: JSON.stringify(body) });
  const t = await r.text();
  let j=null; try{j=JSON.parse(t)}catch(e){}
  return {status:r.status, len:t.length, json:j, text:t.slice(0,300)};
}
const fid = '1344219734573752334';
const out = {};
const init = {wfSymbol:'workflow',type:'edit',module:'workflow',layoutMultiId:'',entrance:'',workflowId:'',listType:'',formId:fid,fixedStartNode:'',otherParams:{needStartNodeLayoutId:true}};
out.baseNew = await call('/api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner', init);
// old findPreviewFrom without layoutMultiId (form-urlencoded)
const body = new URLSearchParams({formId:fid, module:'workflow'});
const r = await fetch('/api/workflow/core/form/old/findPreviewFrom', {method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'},body});
const t = await r.text();
out.oldPreview = {status:r.status, len:t.length, preview:t.slice(0,600)};
function sum(x){ if(!x.json) return x; return {status:x.status,len:x.len,code:x.json.code,msg:x.json.msg,dataKeys:x.json.data&&typeof x.json.data==='object'?Object.keys(x.json.data):null,preview:JSON.stringify(x.json).slice(0,1500)}; }
return {baseNew:sum(out.baseNew), oldPreview:out.oldPreview};

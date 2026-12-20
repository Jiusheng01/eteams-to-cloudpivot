async function pj(path, body){try{const r=await fetch(path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json;charset=UTF-8'},body:JSON.stringify(body)});const t=await r.text();let j=null;try{j=JSON.parse(t)}catch(e){}return {status:r.status,code:j&&j.code,msg:j&&j.msg,len:t.length,data:j&&j.data,preview:t.slice(0,150)};}catch(e){return {err:String(e)}}}
const out={};
for(const [p,fid,mod] of [
 ['/api/formdatareport/form/core/checkNewForm','865702571818156033','biaoge'],
 ['/api/biaoge/form/core/checkNewForm','865702571818156033','biaoge'],
 ['/api/formdatareport/form/core/checkNewForm','7962678682880711187','biaoge'],
 ['/api/workflow/core/form/core/checkNewForm','1343495096316158014','workflow'],
 ['/api/workflow/core/form/core/checkNewForm','845897756186648578','workflow'],
]){ const r=await pj(p,{formId:fid,module:mod}); out[p+'|'+fid]=r; }
return out;

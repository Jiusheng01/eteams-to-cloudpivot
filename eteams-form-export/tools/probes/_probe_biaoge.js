async function post(path, body){try{const r=await fetch(path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json;charset=UTF-8'},body:JSON.stringify(body)}); const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){} const d=j&&j.data; const pd=d&&d.pageDatas; return {status:r.status,code:j&&j.code,total:pd&&pd.totalCount,n:pd&&pd.result&&pd.result.length,msg:j&&j.msg,keys:d&&typeof d==='object'?Object.keys(d):null,preview:!pd?t.slice(0,150):undefined};}catch(e){return {err:String(e)}}}
const out={};
out.wf_biaoge_empty=await post('/api/workflow/core/form/formmanage/getFormPage',{pageNo:1,pageSize:10,module:'biaoge',formSearchEntity:{}});
out.fr_formmanage=await post('/api/formdatareport/form/formmanage/getFormPage',{pageNo:1,pageSize:10,module:'biaoge',formSearchEntity:{}});
out.fr_formmanage2=await post('/api/formdatareport/form/formmanage/getFormPage',{pageNo:1,pageSize:10,module:'biaoge',formSearchEntity:{isDelete:0,moduleType:'BIAOGE'}});
out.fr_form_page=await post('/api/formdatareport/reportform/queryMyForms',{pageNo:1,pageSize:10});
out.wf_module_ebuilder=await post('/api/workflow/core/form/formmanage/getFormPage',{pageNo:1,pageSize:10,module:'ebuilder',formSearchEntity:{}});
out.wf_entity_moduleType_empty=await post('/api/workflow/core/form/formmanage/getFormPage',{pageNo:1,pageSize:100,module:'workflow',formSearchEntity:{moduleType:''}});
return out;

async function pj(path, body){try{const r=await fetch(path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json;charset=UTF-8'},body:JSON.stringify(body)});const t=await r.text();let j=null;try{j=JSON.parse(t)}catch(e){}return {status:r.status,code:j&&j.code,msg:j&&j.msg,len:t.length,data:j&&j.data,text:t.slice(0,200)};}catch(e){return {err:String(e)}}}
async function pf(path, params){try{const r=await fetch(path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'},body:new URLSearchParams(params)});const t=await r.text();let j=null;try{j=JSON.parse(t)}catch(e){}return {status:r.status,code:j&&j.code,msg:j&&j.msg,len:t.length,data:j&&j.data,text:t.slice(0,200)};}catch(e){return {err:String(e)}}}
const fid='865702571818156033', oldfid='7962678682880711187';
const out={};
for(const p of ['/api/formdatareport/form/builder/checkNewForm','/api/formdatareport/form/checkNewForm','/api/formdatareport/form/old/checkNewForm','/api/workflow/core/form/builder/checkNewForm']){
  const r=await pj(p,{formId:fid,module:'biaoge'}); out[p]={status:r.status,code:r.code,msg:r.msg,len:r.len,data:r.data,preview:r.text.slice(0,120)};
}
const pv=await pf('/api/formdatareport/form/old/findPreviewFrom',{formId:oldfid,module:'biaoge'});
out.oldPreviewNoLayout={status:pv.status,code:pv.code,msg:pv.msg,len:pv.len,formName:pv.data&&pv.data.form&&pv.data.form.name,multipleLayoutId:pv.data&&pv.data.formLayout&&pv.data.formLayout.multipleLayoutId};
const pv2=await pf('/api/formdatareport/form/old/findPreviewFrom',{formId:fid,module:'biaoge'});
out.newPreviewOldApi={status:pv2.status,code:pv2.code,msg:pv2.msg,len:pv2.len,formName:pv2.data&&pv2.data.form&&pv2.data.form.name,multipleLayoutId:pv2.data&&pv2.data.formLayout&&pv2.data.formLayout.multipleLayoutId};
const gl=await pj('/api/formdatareport/form/builder/getFormLayout?formId='+fid,{formId:fid,module:'biaoge',layoutId:'',customParam:{module:'biaoge',formId:fid},designerParam:{onlyLayout:false,convert:false},form:{id:fid}});
out.newLayout={status:gl.status,code:gl.code,msg:gl.msg,len:gl.len,dataKeys:gl.data&&Object.keys(gl.data),flKeys:gl.data&&gl.data.formLayout&&Object.keys(gl.data.formLayout),pages:gl.data&&gl.data.formLayout&&gl.data.formLayout.pageLayouts&&gl.data.formLayout.pageLayouts.length,preview:gl.text.slice(0,200)};
return out;

const SINK='http://127.0.0.1:8767';
async function save(name,text){const r=await fetch(SINK+'/save?name='+encodeURIComponent(name),{method:'POST',headers:{'Content-Type':'text/plain'},body:text}); if(!r.ok) throw new Error('save '+name);}
const fid='3505780230795930291';
const baseInfo=JSON.parse(await (await fetch(SINK+'/get?path=probe/baseinfo/'+fid+'.json')).text());
const lmid=baseInfo.data.defaultLayoutId;
const r=await fetch('/api/workflow/core/form/old/findPreviewFrom',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'},body:new URLSearchParams({formId:fid,module:'workflow',layoutMultiId:lmid})});
const t=await r.text(); await save('probe/sample_old_'+fid+'_preview.json',t);
const r2=await fetch('/api/workflow/core/form/old/findFieldLayoutList',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'},body:new URLSearchParams({formId:fid,module:'workflow'})});
const t2=await r2.text(); await save('probe/sample_old_'+fid+'_fields.json',t2);
return {previewLen:t.length, fieldsLen:t2.length, previewStatus:r.status, fieldsStatus:r2.status};

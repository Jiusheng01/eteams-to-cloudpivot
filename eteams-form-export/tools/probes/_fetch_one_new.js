const SINK='http://127.0.0.1:8767';
async function save(name,text){const r=await fetch(SINK+'/save?name='+encodeURIComponent(name),{method:'POST',headers:{'Content-Type':'text/plain'},body:text}); if(!r.ok) throw new Error('save '+name);}
const fid='1343495096316158014';
const baseInfo=JSON.parse(await (await fetch(SINK+'/get?path=probe/baseinfo/'+fid+'.json')).text());
const lmid=baseInfo.data.defaultLayoutId;
const cp={wfSymbol:'workflow',type:'edit',module:'workflow',layoutMultiId:lmid,entrance:'',workflowId:'',listType:'',formId:fid,fixedStartNode:'',isDefault:true};
const payload={formId:fid,module:'workflow',layoutId:'',layoutMultiId:lmid,customParam:cp,designerParam:{onlyLayout:false,convert:false},form:{id:fid}};
const r=await fetch('/api/workflow/core/form/builder/getFormLayout?formId='+fid,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json;charset=UTF-8'},body:JSON.stringify(payload)});
const t=await r.text();
await save('probe/sample_new_'+fid+'_layout.json', t);
return {len:t.length, status:r.status};

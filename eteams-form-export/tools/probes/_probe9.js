const SINK='http://127.0.0.1:8767';
async function call(path, body, formEncoded) {
  const opts={method:'POST',credentials:'same-origin',headers:{}};
  if(formEncoded){opts.headers['Content-Type']='application/x-www-form-urlencoded;charset=UTF-8';opts.body=new URLSearchParams(body).toString();}
  else{opts.headers['Content-Type']='application/json;charset=UTF-8';opts.body=JSON.stringify(body);}
  const r=await fetch(path,opts); const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){}
  return {status:r.status,len:t.length,json:j,text:t};
}
const cat=JSON.parse(await (await fetch(SINK+'/get?path=catalog/form_page_all_empty_entity.json')).text()).data.pageDatas.result;
const bi={};
for(const it of cat){ bi[it.id]=JSON.parse(await (await fetch(SINK+'/get?path=probe/baseinfo/'+it.id+'.json')).text()); }
const newIds=cat.filter(it=>bi[it.id].data.newDesigner===true).slice(0,6).map(it=>it.id);
const oldIds=cat.filter(it=>bi[it.id].data.newDesigner===false).slice(0,3).map(it=>it.id);
const out={newForms:[],oldForms:[]};
for(const fid of newIds){
  const lmid=bi[fid].data.defaultLayoutId;
  const cp={wfSymbol:'workflow',type:'edit',module:'workflow',layoutMultiId:lmid,entrance:'',workflowId:'',listType:'',formId:fid,fixedStartNode:'',isDefault:true};
  const payload={formId:fid,module:'workflow',layoutId:'',layoutMultiId:lmid,customParam:cp,designerParam:{onlyLayout:false,convert:false},form:{id:fid}};
  const r=await call('/api/workflow/core/form/builder/getFormLayout?formId='+fid,payload);
  const d=r.json&&r.json.data;
  const pages=d&&d.formLayout&&d.formLayout.pageLayouts||[];
  let comps=0; pages.forEach(p=>comps+=(p.comps||[]).length);
  out.newForms.push({fid, name:bi[fid].data&&cat.find(x=>x.id===fid).name, code:r.json&&r.json.code, len:r.len, pages:pages.length, comps, pageKeys:pages[0]&&Object.keys(pages[0]), sampleComp: comps?JSON.stringify(pages[0].comps[0]).slice(0,500):null, dataKeys:d&&Object.keys(d)});
}
for(const fid of oldIds){
  const lmid=bi[fid].data.defaultLayoutId;
  const r=await call('/api/workflow/core/form/old/findPreviewFrom',{formId:fid,module:'workflow',layoutMultiId:lmid},true);
  const d=r.json&&r.json.data;
  let keys=null; try{keys=d&&d.formLayout&&d.formLayout.layoutDetail?Object.keys(JSON.parse(d.formLayout.layoutDetail)).slice(0,20):null;}catch(e){}
  out.oldForms.push({fid,name:cat.find(x=>x.id===fid).name, code:r.json&&r.json.code, len:r.len, topKeys:d&&Object.keys(d), formName:d&&d.form&&d.form.name, layoutDetailLen:d&&d.formLayout&&d.formLayout.layoutDetail&&d.formLayout.layoutDetail.length, layoutKeys:keys, preview:r.text.slice(0,300)});
}
return out;

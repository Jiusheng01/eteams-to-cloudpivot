const SINK = 'http://127.0.0.1:8767';
async function save(name, text) {
  const r = await fetch(SINK + '/save?name=' + encodeURIComponent(name), { method: 'POST', headers: {'Content-Type':'text/plain'}, body: text });
  if (!r.ok) throw new Error('save failed ' + name);
}
async function call(path, body) {
  const r = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: {'Content-Type':'application/json;charset=UTF-8'}, body: JSON.stringify(body) });
  return await r.text();
}
const tAll = await call('/api/workflow/core/form/formmanage/getFormPage', { pageNo:1, pageSize:200, module:'workflow', formSearchEntity:{} });
await save('catalog/form_page_all_empty_entity.json', tAll);
const tDel = await call('/api/workflow/core/form/formmanage/getFormPage', { pageNo:1, pageSize:200, module:'workflow', formSearchEntity:{isDelete:1,orderData:'',moduleType:'WORKFLOW',menuCode:'',permissionSetCode:''} });
await save('catalog/form_page_deleted.json', tDel);
const ja = JSON.parse(tAll), jd = JSON.parse(tDel);
const a = ja.data.pageDatas.result, d = jd.data.pageDatas.result;
const active = a.filter(x=>!x.delete);
const del = a.filter(x=>x.delete);
return {
  allTotal: ja.data.pageDatas.totalCount, allN: a.length,
  delTotal: jd.data.pageDatas.totalCount, delN: d.length,
  allDeleteTrue: a.filter(x=>x.delete===true).length,
  activeN: active.length,
  newLayoutAll: a.filter(x=>x.newLayout===true).length,
  newLayoutActive: active.filter(x=>x.newLayout===true).length,
  modules: [...new Set(a.map(x=>x.module))],
  sampleNew: a.filter(x=>x.newLayout===true).slice(0,10).map(x=>({id:x.id,name:x.name,delete:x.delete,status:x.status,module:x.module,sourceId:x.sourceId})),
  delSample: d.slice(0,10).map(x=>({id:x.id,name:x.name,delete:x.delete,newLayout:x.newLayout,status:x.status}))
};

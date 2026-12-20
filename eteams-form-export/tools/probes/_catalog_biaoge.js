const SINK='http://127.0.0.1:8767';
async function save(name,text){const r=await fetch(SINK+'/save?name='+encodeURIComponent(name),{method:'POST',headers:{'Content-Type':'text/plain'},body:text}); if(!r.ok) throw new Error('save '+name);}
async function call(path, body) {
  const r = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: {'Content-Type':'application/json;charset=UTF-8'}, body: JSON.stringify(body) });
  const t = await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){}
  return {status:r.status,text:t,json:j};
}
const out={};
const base={pageNo:1,pageSize:20,module:'biaoge',formSearchEntity:{isDelete:0,orderData:'',moduleType:'BIAOGE',menuCode:'',permissionSetCode:''}};
// test empty entity to get all including deleted
let r=await call('/api/formdatareport/form/formmanage/getFormPage',{pageNo:1,pageSize:200,module:'biaoge',formSearchEntity:{}});
await save('catalog/biaoge_form_page_all_empty_entity.json',r.text);
const pd=r.json&&r.json.data&&r.json.data.pageDatas;
out.all={status:r.status,code:r.json&&r.json.code,total:pd&&pd.totalCount,n:pd&&pd.result&&pd.result.length,msg:r.json&&r.json.msg};
if(pd&&pd.result&&pd.result.length){
  const items=pd.result;
  out.delCount=items.filter(x=>x.delete).length;
  out.newLayout=items.filter(x=>x.newLayout).length;
  out.activeNewLayout=items.filter(x=>!x.delete&&x.newLayout).length;
  out.modules=[...new Set(items.map(x=>x.module))];
  out.sampleKeys=Object.keys(items[0]);
  out.sample=items.slice(0,3).map(x=>({id:x.id,name:x.name,delete:x.delete,newLayout:x.newLayout,status:x.status,module:x.module,sourceId:x.sourceId}));
}
// categories
let c=await call('/api/formdatareport/form/formmanage/getFormCategories',{module:'biaoge'});
out.cats={status:c.status,code:c.json&&c.json.code,n:c.json&&c.json.data&&c.json.data.formCategories&&c.json.data.formCategories.length,msg:c.json&&c.json.msg};
if(c.json&&c.json.data&&c.json.data.formCategories){await save('catalog/biaoge_form_categories.json',c.text); out.cats.names=c.json.data.formCategories.map(x=>x.name);}
// detail test
let d=await call('/api/formdatareport/form/formmanage/getForm',{module:'biaoge',form:{id:(pd&&pd.result&&pd.result[0]&&pd.result[0].id)||''}});
out.detail={status:d.status,code:d.json&&d.json.code,msg:d.json&&d.json.msg,dataKeys:d.json&&d.json.data&&Object.keys(d.json.data),preview:d.text.slice(0,300)};
return out;

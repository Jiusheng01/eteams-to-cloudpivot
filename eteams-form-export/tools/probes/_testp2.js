const ctrl = new AbortController();
setTimeout(()=>ctrl.abort(), 8000);
try {
  const r = await fetch('https://weapp.eteams.cn/api/workflow/core/form/formmanage/getFormPage', {method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json;charset=UTF-8'},body:JSON.stringify({pageNo:2,pageSize:20,module:'workflow',formSearchEntity:{isDelete:0,orderData:'',moduleType:'WORKFLOW',menuCode:'',permissionSetCode:''}}),signal:ctrl.signal});
  const t = await r.text();
  return {status:r.status, len:t.length, head:t.slice(0,100)};
} catch(e) { return {error:String(e)}; }

async function call(path, method, body) {
  const opts = { method: method || 'GET', credentials: 'same-origin', headers: {} };
  if (body) { opts.headers['Content-Type'] = 'application/json;charset=UTF-8'; opts.body = JSON.stringify(body); }
  const r = await fetch(path, opts);
  const t = await r.text();
  let j = null; try { j = JSON.parse(t); } catch(e) {}
  return { status: r.status, len: t.length, json: j, text: t.slice(0, 300) };
}
const out = {};
out.categories = await call('/api/workflow/core/form/getFormCategories', 'POST', { module: 'workflow' });
out.formDetail = await call('/api/workflow/core/form/formmanage/getForm', 'POST', { id: '1344219734573752334', module: 'workflow' });
out.page100 = await call('/api/workflow/core/form/formmanage/getFormPage', 'POST', { pageNo: 1, pageSize: 100, module: 'workflow', formSearchEntity: { isDelete: 0, orderData: '', moduleType: 'WORKFLOW', menuCode: '', permissionSetCode: '' } });
function summarize(x){ if(!x||!x.json) return x; const d=x.json.data; if(d&&d.pageDatas) return {status:x.status, total:d.pageDatas.totalCount, pages:d.pageDatas.totalPages, size:d.pageDatas.pageSize, n:d.pageDatas.result.length, keys:Object.keys(d)}; return {status:x.status, len:x.len, dataKeys: d&&typeof d==='object'?Object.keys(d):null, preview: JSON.stringify(x.json).slice(0,1200)}; }
out.summary = { categories: summarize(out.categories), formDetail: summarize(out.formDetail), page100: summarize(out.page100) };
return out.summary;

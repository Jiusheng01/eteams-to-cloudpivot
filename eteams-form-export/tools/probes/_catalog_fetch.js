const SINK = 'http://127.0.0.1:8767';
async function save(name, text) {
  const r = await fetch(SINK + '/save?name=' + encodeURIComponent(name), { method: 'POST', headers: {'Content-Type':'text/plain'}, body: text });
  if (!r.ok) throw new Error('save failed ' + name);
}
async function call(path, body) {
  const r = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: {'Content-Type':'application/json;charset=UTF-8'}, body: JSON.stringify(body) });
  return await r.text();
}
const out = { pages20: [], size100: null, categories: null };
for (let p = 1; p <= 4; p++) {
  const t = await call('/api/workflow/core/form/formmanage/getFormPage', { pageNo: p, pageSize: 20, module: 'workflow', formSearchEntity: { isDelete: 0, orderData: '', moduleType: 'WORKFLOW', menuCode: '', permissionSetCode: '' } });
  await save('catalog/form_page_p' + p + '_size20.json', t);
  const j = JSON.parse(t); out.pages20.push({ page: p, total: j.data.pageDatas.totalCount, n: j.data.pageDatas.result.length });
}
const t100 = await call('/api/workflow/core/form/formmanage/getFormPage', { pageNo: 1, pageSize: 100, module: 'workflow', formSearchEntity: { isDelete: 0, orderData: '', moduleType: 'WORKFLOW', menuCode: '', permissionSetCode: '' } });
await save('catalog/form_page_size100.json', t100);
const j100 = JSON.parse(t100);
const cats = await call('/api/workflow/core/form/formmanage/getFormCategories', { module: 'workflow' });
await save('catalog/form_categories.json', cats);
const jc = JSON.parse(cats);
return { pages20: out.pages20, size100: { total: j100.data.pageDatas.totalCount, n: j100.data.pageDatas.result.length }, categories: JSON.stringify(jc).slice(0, 2500) };

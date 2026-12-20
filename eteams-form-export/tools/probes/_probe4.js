async function call(path, method, body) {
  const opts = { method: method || 'GET', credentials: 'same-origin', headers: {} };
  if (body) { opts.headers['Content-Type'] = 'application/json;charset=UTF-8'; opts.body = JSON.stringify(body); }
  const r = await fetch(path, opts);
  const t = await r.text();
  let j = null; try { j = JSON.parse(t); } catch(e) {}
  return { status: r.status, len: t.length, json: j, text: t.slice(0, 200) };
}
const out = {};
out.getForm = await call('/api/workflow/core/form/formmanage/getForm', 'POST', { module: 'workflow', form: { id: '1344219734573752334' } });
const paths = [
  ['/api/workflow/core/form/getFormCategories', {module:'workflow'}],
  ['/api/form/getFormCategories', {module:'workflow'}],
  ['/api/workflow/form/getFormCategories', {module:'workflow'}],
  ['/api/workflow/core/form/category/getFormCategories', {module:'workflow'}],
  ['/api/workflow/core/form/formmanage/getFormCategories', {module:'workflow'}],
];
out.cats = {};
for (const [p,b] of paths) { const r = await call(p,'POST',b); out.cats[p] = {status:r.status, len:r.len, preview: r.json ? JSON.stringify(r.json).slice(0,300) : r.text}; }
function summarize(x){ if(!x.json) return x; const d=x.json.data; return {status:x.status, code:x.json.code, len:x.len, dataKeys: d&&typeof d==='object'?Object.keys(d):null, preview: JSON.stringify(x.json).slice(0,2500)}; }
return { getForm: summarize(out.getForm), cats: out.cats };

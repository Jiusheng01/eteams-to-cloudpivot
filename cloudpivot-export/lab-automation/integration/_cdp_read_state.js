const origin=location.origin; const token=localStorage.getItem('token')||''; const H={Authorization:'Bearer '+token, Accept:'application/json'};
const calls = [
  ['app', '/api/api/app/apppackage/get?appCode=cplab_exp_01'],
  ['trees', '/api/api/app/apppackage/trees?appCode=cplab_exp_01&expandAll=true'],
  ['exits', '/api/api/app/apppackage/bizmodels/exits?appCode=cplab_exp_01'],
  ['models', '/api/api/app/bizmodels/get_all?schemaCode=lab_b1_missing'],
  ['properties', '/api/api/app/bizproperty/list?schemaCode=lab_b1_missing&formCode=lab_b1_missing&sortType='],
  ['sheets', '/api/api/app/bizsheet/list?schemaCode=lab_b1_missing']
];
const out = {capturedAt: new Date().toISOString(), href: location.href, calls: {}};
for (const [name, url] of calls) {
  try { const resp = await fetch(origin+url, {method:'GET', credentials:'include', headers:H, signal:AbortSignal.timeout(30000)}); const text = await resp.text(); let body; try { body = JSON.parse(text); } catch(e) { body = {nonJson: text.slice(0,1000)}; } out.calls[name] = {url, status: resp.status, body}; }
  catch(e) { out.calls[name] = {url, error: String(e)}; }
}
return out;
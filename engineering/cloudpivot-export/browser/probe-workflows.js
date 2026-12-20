(async () => {
  const origin = location.origin;
  const token = localStorage.getItem('token') || '';
  const H = { Authorization: 'Bearer ' + token, Accept: 'application/json' };
  const SAVE = 'http://127.0.0.1:8766/save?path=';
  const save = async (p, obj) => {
    const r = await fetch(SAVE + encodeURIComponent(p), { method: 'POST', body: JSON.stringify(obj) });
    return r.json();
  };
  const apps = ['wef_845897756186648578', 'wef_3506237032297961613', 'wef_3155597513032468371'];
  const out = [];
  for (const app of apps) {
    const list = await (await fetch(origin + '/api/api/workflow/list?schemaCode=' + app, { headers: H })).json();
    for (const w of list.data || []) {
      const code = w.workflowCode;
      const r = await fetch(origin + '/api/api/workflow/get_draft?workflowCode=' + encodeURIComponent(code), { headers: H });
      const j = await r.json();
      const tag = app + '__' + code;
      await save('workflow/' + tag + '.get_draft.json', { appCode: app, workflowCode: code, httpStatus: r.status, response: j });
      // published
      let pub = null;
      try {
        const r2 = await fetch(origin + '/api/api/workflow/get_published?workflowCode=' + encodeURIComponent(code), { headers: H });
        const t2 = await r2.text();
        pub = { httpStatus: r2.status, len: t2.length, head: t2.slice(0, 200) };
        try { await save('workflow/' + tag + '.get_published.json', { appCode: app, workflowCode: code, httpStatus: r2.status, response: JSON.parse(t2) }); } catch (e) {}
      } catch (e) { pub = { err: String(e) }; }
      out.push({ app, code, errcode: j.errcode, dataLen: JSON.stringify(j.data || null).length, activities: (j.data && j.data.activities || []).length, pub });
    }
  }
  return out;
})()

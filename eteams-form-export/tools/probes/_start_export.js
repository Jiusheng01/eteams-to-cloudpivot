const code = await (await fetch('http://127.0.0.1:8767/get?path=tools/form_exporter.js')).text();
(new Function(code))();
const exp = window.__eteamsFormExporter.make({ root: '', concurrency: 2, gap: 0, timeout: 20000 });
window.__formExp = exp;
return await exp.start();

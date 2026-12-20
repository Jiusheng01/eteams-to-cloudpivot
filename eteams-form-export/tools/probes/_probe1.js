const out = {};
out.href = location.href;
out.title = document.title;
out.bodyText = (document.body.innerText || '').slice(0, 3000);
out.resources = performance.getEntriesByType('resource').filter(r => r.initiatorType === 'xmlhttprequest' || r.initiatorType === 'fetch').map(r => r.name).slice(-80);
out.frames = Array.from(document.querySelectorAll('iframe')).map(f => f.src);
return out;

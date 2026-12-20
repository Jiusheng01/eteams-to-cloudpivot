const out={href:location.href,title:document.title};
out.scripts=Array.from(document.querySelectorAll('script[src]')).map(s=>s.src);
out.frames=Array.from(document.querySelectorAll('iframe')).map(f=>f.src);
out.body=(document.body.innerText||'').slice(0,1500);
return out;

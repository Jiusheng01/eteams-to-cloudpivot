const exp = window.__formExp;
if (!exp) return {no:true};
const s = exp.state();
return {running:s.running, phase:s.phase, total:s.total, done:s.done.length, skipped:s.skipped.length, failed:s.failed.length, current:s.current, error:s.error, updatedAt:s.updatedAt};

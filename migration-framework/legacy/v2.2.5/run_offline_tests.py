#!/usr/bin/env python3
"""Offline test driver for the v2.2.5 legacy audit (no network).

Workaround: the host sandbox turns os.mkdir(path, 0o700) into an ACL-restricted
directory that the confined token cannot write inside. tempfile.mkdtemp() uses
0o700. We monkeypatch os.mkdir to ignore the numeric mode (Windows normally
ignores it) so tempfile can work. Test sources are NOT modified.
"""
import io, json, os, sys, time, unittest
from pathlib import Path
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
SKILL = HERE / 'eteams-to-cloudpivot'
TMP = HERE / '_tmp_run'
TMP.mkdir(parents=True, exist_ok=True)
os.environ['TEMP'] = os.environ['TMP'] = os.environ['TMPDIR'] = str(TMP)
_orig_mkdir = os.mkdir
def _mkdir_ignore_mode(path, mode=0o777, *args, **kwargs):
    return _orig_mkdir(path, *args, **kwargs)
os.mkdir = _mkdir_ignore_mode

sys.path.insert(0, str(SKILL))
os.chdir(SKILL)
import tempfile
tempfile.tempdir = str(TMP)

class RecordingResult(unittest.TextTestResult):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.records = []
        self._cur = None
    def startTest(self, test):
        super().startTest(test)
        self._cur = {'id': str(test.id()), 'outcome': 'running'}
        self._t0 = time.perf_counter()
        self.records.append(self._cur)
    def _finish(self, test, outcome, detail=''):
        if self._cur is not None:
            self._cur['outcome'] = outcome
            self._cur['seconds'] = round(time.perf_counter() - self._t0, 4)
            if detail: self._cur['detail'] = detail[:1200]
    def addSuccess(self, test):
        super().addSuccess(test); self._finish(test, 'passed')
    def addFailure(self, test, err):
        super().addFailure(test, err); self._finish(test, 'failed', self._exc_info_to_string(err, test))
    def addError(self, test, err):
        super().addError(test, err); self._finish(test, 'error', self._exc_info_to_string(err, test))
    def addSkip(self, test, reason):
        super().addSkip(test, reason); self._finish(test, 'skipped', reason)
    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err); self._finish(test, 'expected_failure')
    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test); self._finish(test, 'unexpected_success')

loader = unittest.defaultTestLoader
suite = loader.discover(str(SKILL / 'tests'), pattern='test_*.py', top_level_dir=str(SKILL / 'tests'))
stream = io.StringIO()
runner = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=RecordingResult)
t0=time.perf_counter()
result = runner.run(suite)
elapsed=round(time.perf_counter()-t0, 3)

import ast
defs = {}
for p in sorted((SKILL/'tests').glob('test_*.py')):
    tree=ast.parse(p.read_text(encoding='utf-8'))
    names=[n.name for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_')]
    defs[p.name]=names

out = {
  'generatedAt': datetime.now(timezone.utc).isoformat(),
  'command': 'python -m unittest discover -s tests -v (via driver)',
  'cwd': str(SKILL),
  'python': sys.version.split()[0],
  'pythonExecutable': sys.executable,
  'testsRun': result.testsRun,
  'failures': len(result.failures), 'errors': len(result.errors), 'skipped': len(result.skipped),
  'expectedFailures': len(result.expectedFailures), 'unexpectedSuccesses': len(result.unexpectedSuccesses),
  'allPassed': result.wasSuccessful(),
  'elapsedSeconds': elapsed,
  'staticTestMethodCount': sum(len(v) for v in defs.values()),
  'staticTestMethodCounts': {k: len(v) for k,v in defs.items()},
  'testMethodNames': defs,
  'testRecords': result.records,
  'hostWorkaround': 'os.mkdir mode ignored for tempfile because sandbox ACL makes 0o700 dirs unwritable by confined token; test sources unmodified',
  'rawLog': stream.getvalue(),
}
(HERE/'V2_2_5_PYTHON_TEST_RESULTS.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
(HERE/'V2_2_5_PYTHON_TEST_LOG.txt').write_text(stream.getvalue(), encoding='utf-8')
print(json.dumps({k:out[k] for k in ['testsRun','failures','errors','skipped','expectedFailures','unexpectedSuccesses','allPassed','elapsedSeconds','staticTestMethodCount']}, ensure_ascii=False))
if not result.wasSuccessful():
    print(stream.getvalue()[-8000:])
sys.exit(0 if result.wasSuccessful() else 1)

#!/usr/bin/env python3
"""验收审计：检查子智能体交付物存在性、JSON 合法性、验证等级枚举、敏感信息扫描。只读。"""
import json, os, re, sys, datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

REQUIRED = {
    'agents/01-controls': ['control-registry.json', 'control-property-registry.json', 'control-defaults.json', 'designer-version-diff.json', 'control-evidence-index.json', 'report.md'],
    'agents/02-form-logic': ['formula-registry.json', 'formula-function-registry.json', 'formula-field-mapping.json', 'form-event-registry.json', 'field-linkage-registry.json', 'validation-rule-registry.json', 'report.md'],
    'agents/03-relations': ['relation-type-registry.json', 'relation-property-registry.json', 'subtable-schema.json', 'external-detail-schema.json', 'datasource-template-registry.json', 'dependency-graph.json', 'unresolved-dependencies.json', 'report.md'],
    'agents/04-workflows': ['workflow-schema.json', 'workflow-node-registry.json', 'workflow-edge-schema.json', 'workflow-condition-schema.json', 'workflow-participant-registry.json', 'workflow-permission-schema.json', 'workflow-action-registry.json', 'workflow-form-mapping.json', 'report.md'],
    'agents/05-platform': ['platform-feature-catalog.json', 'application-schema.json', 'view-schema.json', 'automation-schema.json', 'print-template-schema.json', 'permission-reference-schema.json', 'report.md'],
    'agents/06-automation': ['api-registry.json', 'source-ir-schema.json', 'source-ir-examples', 'collector', 'validators', 'tests', 'usage.md', 'report.md'],
}
LEVELS = {'static_verified', 'api_verified', 'sample_verified', 'cross_sample_verified', 'inferred', 'needs_dependency', 'not_verified'}
SENSITIVE = [
    ('cookie_header', re.compile(r'(?i)\b(cookie|set-cookie)\s*[:=]\s*[^\s,;]{8,}')),
    ('bearer_token', re.compile(r'(?i)bearer\s+[A-Za-z0-9._\-]{16,}')),
    ('jwt', re.compile(r'eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{6,}')),
    ('password_field', re.compile(r'(?i)("?(password|passwd|pwd)"?\s*[:=]\s*")[^"]{3,}"')),
    ('token_field', re.compile(r'(?i)"?(accessToken|refreshToken|sessionId|jsessionid|authorization)"?\s*[:=]\s*"[^"]{8,}"')),
]

def walk_files(path):
    if os.path.isfile(path): yield path; return
    for dp, dn, fn in os.walk(path):
        dn[:] = [d for d in dn if d not in ('node_modules', '__pycache__', '.git')]
        for f in fn: yield os.path.join(dp, f)

def main():
    report = {'generatedAt': datetime.datetime.now().isoformat(timespec='seconds'), 'modules': {}, 'problems': [], 'sensitiveHits': []}
    for mod, reqs in REQUIRED.items():
        d = os.path.join(BASE, mod)
        entry = {'dir': mod, 'present': os.path.isdir(d), 'missing': [], 'files': [], 'jsonErrors': [], 'levels': {}}
        for r in reqs:
            p = os.path.join(d, r)
            if not os.path.exists(p):
                entry['missing'].append(r)
            elif os.path.basename(p).endswith('.json'):
                try:
                    j = json.load(open(p, encoding='utf-8'))
                    entry['files'].append({'name': r, 'bytes': os.path.getsize(p), 'topKeys': list(j.keys())[:15] if isinstance(j, dict) else 'list:' + str(len(j))})
                    # 统计验证等级
                    def scan(o):
                        if isinstance(o, dict):
                            for k, v in o.items():
                                if k in ('verificationLevel', 'verification_level') and isinstance(v, str):
                                    entry['levels'][v] = entry['levels'].get(v, 0) + 1
                                scan(v)
                        elif isinstance(o, list):
                            for x in o: scan(x)
                    scan(j)
                except Exception as e:
                    entry['jsonErrors'].append({'name': r, 'error': str(e)[:200]})
        if os.path.isdir(d):
            entry['fileCount'] = sum(1 for _ in walk_files(d))
            entry['totalBytes'] = sum(os.path.getsize(p) for p in walk_files(d))
        report['modules'][mod] = entry
        if entry['missing']: report['problems'].append(f"{mod} missing: " + ', '.join(entry['missing']))
        if entry['jsonErrors']: report['problems'].append(f"{mod} json errors: {entry['jsonErrors']}")
        bad = {k: v for k, v in entry['levels'].items() if k not in LEVELS}
        if bad: report['problems'].append(f"{mod} unknown verification levels: {bad}")

    # 敏感信息扫描（仅扫描交付目录与报告/JSON，不扫原始证据大目录）
    scan_roots = [os.path.join(BASE, 'agents'), os.path.join(BASE, 'knowledge-base'), os.path.join(BASE, 'reports')]
    hits = 0
    for root in scan_roots:
        for p in walk_files(root):
            if not p.endswith(('.json', '.md', '.txt', '.py', '.js', '.mjs', '.csv')): continue
            if os.path.basename(p) == 'deliverable-audit.json': continue
            if os.path.getsize(p) > 6 * 1024 * 1024: continue
            try: t = open(p, encoding='utf-8', errors='ignore').read()
            except Exception: continue
            for name, rx in SENSITIVE:
                for m in rx.finditer(t):
                    hits += 1
                    if len(report['sensitiveHits']) < 50:
                        report['sensitiveHits'].append({'file': os.path.relpath(p, BASE).replace('\\', '/'), 'type': name, 'excerpt': m.group(0)[:40]})
                    break
    report['sensitiveHitCount'] = hits
    if hits: report['problems'].append(f'sensitive pattern hits: {hits}')
    os.makedirs(os.path.join(BASE, 'reports'), exist_ok=True)
    json.dump(report, open(os.path.join(BASE, 'reports/deliverable-audit.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(json.dumps({'problems': report['problems'], 'sensitiveHitCount': hits,
                      'modules': {k: {'missing': v['missing'], 'files': len(v['files']), 'levels': v.get('levels')} for k, v in report['modules'].items()}}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()

"""Reject unsafe base packages and inspect migration inputs without writing an app."""
import argparse
import json
import re
import hashlib
from pathlib import Path

from migration_rules import active
from native_defaults import native_rules, native_length_checks, native_query, empty_print, equivalent_draft

# Deliberately conservative: do not silently clear an active business configuration.
HAZARDS = {
    'processTemplateMetadas', 'bizButtonModels', 'bizDataRuleModels', 'businessRule',
    'businessRuleDecisionModels', 'businessRuleSource', 'businessRuleEnable',
    'draftActionsJson', 'publishedActionsJson', 'draftHtmlJson', 'publishedHtmlJson',
    'printTemplateJson', 'permissionGroups', 'roles', 'departments',
    'queryConditions', 'queryCondition', 'queryFilters', 'filterConditions', 'queryFilter',
    'filterFormula', 'dataLinkage', 'onChange', 'verifyFormula', 'shortTextStitch',
    'mappings', 'readonlyCondition', 'displayFormula', 'aiAutoFill'
}


def walk(value, path=()):
    if isinstance(value, dict):
        for key, child in value.items():
            yield path + (key,), child
            yield from walk(child, path + (key,))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, path + (index,))
    elif isinstance(value, str) and value.startswith(('{', '[')):
        try:
            child = json.loads(value)
        except ValueError:
            return
        yield from walk(child, path + ('<json>',))


def scan_hazards(obj, prefix=()):
    return [{'kind': 'base_active_configuration', 'path': '/'.join(map(str, p)), 'key': p[-1]}
            for p, value in walk(obj, prefix) if p[-1] in HAZARDS and active(value)]



def visibility_scope(manifest):
    permissions = manifest.get('permissions')
    scope = permissions if isinstance(permissions, dict) else manifest
    return {k: scope.get(k) for k in ('visibleType', 'mobileVisibleType')}


def native_empty_member(path, obj, code):
    """Recognize empty native 8.6.51 envelopes, not arbitrary active metadata."""
    if path == 'dependencies/platform/environment/environment.json':
        return obj == {'recordList': [], 'schemaVersion': '1.0'}
    if path == f'meta/report/{code}.report.json':
        if not isinstance(obj, dict):
            return False
        return (set(obj) == {'id', 'reportIEModel', 'reportImportExportModels', 'schemaVersion', 'type'}
                and isinstance(obj['id'], str) and bool(re.fullmatch(r'[a-f0-9]{32}', obj['id']))
                and obj['schemaVersion'] == '1.0' and obj['type'] == 'Report'
                and not active(obj['reportIEModel']) and not active(obj['reportImportExportModels']))
    return False


BUILTIN_NATIVE_DIGEST = "5fbe98b29acfa20bc895b187006534b00dfa4b021ceeb92723de7568ca33f9f2"


def package_digest(base):
    digest = hashlib.sha256()
    for path, data in sorted(base.items()):
        digest.update(path.encode("utf-8")); digest.update(b"\0")
        digest.update(data); digest.update(b"\0")
    return digest.hexdigest()


def is_approved_builtin_base(base):
    """Only trust the exact bundled archive, not a similarly named user ZIP."""
    return package_digest(base) == BUILTIN_NATIVE_DIGEST


def base_checks(base):
    manifest = json.loads(base['manifest.json'])
    if is_approved_builtin_base(base):
        # Validate the expected 8.6.51 package envelope before allowing the
        # bundled control library. Business-specific samples are retained in
        # assets, but app_package() strips them from derived applications.
        code = manifest.get("code")
        required = {f"meta/{kind}/{code}.{kind}.json" for kind in ("dm", "form", "view")}
        if not manifest.get("code") or not required.issubset(base) or f"meta/workflow/{code}.workflow.json" not in base:
            return [{"kind": "builtin_base_envelope_invalid", "path": "manifest/version"}]
        return []
    old = manifest['code']
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}', old):
        raise ValueError('基包应用编码不合法')
    expected = {f'meta/{k}/{old}.{k}.json' for k in ('dm', 'form', 'view')}
    workflow_paths = [p for p in base if p.endswith('.workflow.json') and p.startswith('meta/')]
    if len(workflow_paths) != 1 or workflow_paths[0].rsplit('/', 1)[-1] != old + '.workflow.json':
        raise ValueError('需要一个与应用编码一致的原生工作流成员')
    expected.add(workflow_paths[0])
    missing = expected - set(base)
    if missing:
        raise ValueError(f'基包缺少必要原生成员: {sorted(missing)}')
    dm = json.loads(base[f'meta/dm/{old}.dm.json'])
    form = json.loads(base[f'meta/form/{old}.form.json'])
    workflow = json.loads(base[workflow_paths[0]])
    issues = []
    permissions = manifest.get('permissions')
    if permissions is not None and (not isinstance(permissions, dict) or not isinstance(permissions.get('appPackage'), dict)):
        issues.append({'kind': 'base_permission_structure_unknown', 'path': 'manifest/permissions'})
    if len(manifest['bizModels']) != 1 or manifest['bizModels'][0]['code'] != old or len(dm['bizSchema']) != 1 or dm['bizSchema'][0]['code'] != old:
        issues.append({'kind': 'base_not_single_model', 'path': 'manifest/dm'})
    sheets = [s for s in form['bizSheets'] if s.get('formType') == 'DEFAULT_SHEET']
    if len(sheets) != 1 or form['bizSheets'][0] not in sheets or not sheets[0].get('published') or (sheets[0].get('existDraft') and (not native_rules(dm,old) or not equivalent_draft(sheets[0],dm))) or any(s.get('published') for s in form['bizSheets'] if s not in sheets):
        issues.append({'kind': 'base_form_not_clean_published', 'path': 'form/bizSheets'})
    if workflow.get('processTemplateMetadas') != []:
        issues.append({'kind': 'base_workflow_not_empty', 'path': 'workflow/processTemplateMetadas'})
    old_fields = {p['code'] for p in dm['bizSchema'][0]['properties'] if not p.get('defaultProperty')}
    for path, data in base.items():
        if path.endswith('.json'):
            doc = json.loads(data)
            safe_paths=set()
            if path.endswith('.dm.json'):
                if native_rules(dm,old):
                    safe_paths.update({path+'/businessRule',path+'/bizSchema/0/businessRuleEnable'})
                if native_length_checks(dm,old):
                    safe_paths.add(path+'/bizDataRuleModels')
            elif path.endswith('.form.json') and empty_print(form,old):
                safe_paths.add(path+'/bizSheets/0/printTemplateJson')
            elif path.endswith('.view.json'):
                for i,q in enumerate(doc.get('bizQuery', [])):
                    if native_query(q,old):
                        safe_paths.add(path+f'/bizQuery/{i}/queryConditions')
            issues.extend(i for i in scan_hazards(doc, (path,)) if i['path'] not in safe_paths)
            if path.endswith('.view.json'):
                for query in doc.get('bizQuery', []):
                    retained = {k: v for k, v in query.items() if k != 'queryColumns'}
                    for key_path, value in walk(retained):
                        if isinstance(value, str) and value in old_fields:
                            issues.append({'kind': 'base_view_old_field_reference', 'path': path + '/' + '/'.join(map(str, key_path))})
            if path not in expected | {'manifest.json'} and not native_empty_member(path, doc, old):
                obj = json.loads(data)
                # Unknown metadata files are acceptable only if structurally empty.
                if isinstance(obj, dict):
                    nonempty = any(active(v) for v in obj.values())
                else:
                    nonempty = active(obj)
                if nonempty:
                    issues.append({'kind': 'base_unknown_nonempty_member', 'path': path})
        elif path not in {'version.md', 'README.md'}:
            issues.append({'kind': 'base_unknown_member', 'path': path})
    return issues


def require_clean_base(base):
    issues = base_checks(base)
    if issues:
        raise ValueError('基包存在未清理配置，禁止生成（请重新导出干净测试模板）：' + json.dumps(issues, ensure_ascii=False))


def main():
    from pack_chain import read_package, read_wef
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--base', type=Path, required=True)
    args = parser.parse_args()
    form, nodes = read_wef(args.source)
    base = read_package(args.base)
    issues = base_checks(base)
    print(json.dumps({'source': form['name'], 'controls': len(nodes), 'baseBlockers': issues,
                      'scope': '仅已知原生结构检查；权限、业务行为和导入需现场验收'}, ensure_ascii=False, indent=2))
    return 2 if issues else 0


if __name__ == '__main__':
    raise SystemExit(main())

# -*- coding: utf-8 -*-
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kb_common import *

inv = load('migration-framework/knowledge-base/platforms/cloudpivot/FEATURE_INVENTORY.json')
et = load('migration-framework/knowledge-base/platforms/eteams/FEATURE_INVENTORY.json')
fs = inv['features']; S = inv['summary']

dirs = [
 ('api','API_INDEX.json','API 只读注册表（73）与 18 个 discovery operation；含 16 个 writeEndpointsExcluded、10 failedProbes。'),
 ('controls','CONTROLS_INDEX.json','50 注册控件，含 51 schema / 1163 实例 / 188 属性名独立复算；目录 47，registry 补 3 (14,203,300)。'),
 ('properties','PROPERTIES_INDEX.json','188 个属性名的出现次数、controlTypes、dataTypes、categories；按 controlType 汇总。'),
 ('layouts','LAYOUTS_INDEX.json','表单布局 draftViewJson、24 栅格、地址池 7 行、Batch1 draftViewJson 样例。'),
 ('relations','RELATIONS_INDEX.json','关联控件 80/81/82/90 (125 属性)、子表 201 / 统计 300、泛微四类外部明细缺口。'),
 ('formulas','FORMULAS_INDEX.json','公式控件 89 的 formulaConfig 样本 ABS(8)、公式/校验/联动字段摘要。'),
 ('workflows','WORKFLOWS_INDEX.json','地址池 5 节点/4 连线/0 条件分支；泛微 66 流程统计；workflow API 清单。'),
 ('permissions','PERMISSIONS_INDEX.json','流程节点字段权限、发起范围、管理员、listPermissions (not_exposed)。'),
 ('views','VIEWS_INDEX.json','PC/APP 视图列数、11 查询动作、条件/排序/自定义按钮、listPermissions。'),
 ('rules','RULES_INDEX.json','业务规则 7 条系统默认、数据规则 8 条 CHECK_RULE、计算规则 needs_dependency。'),
 ('actions','ACTIONS_INDEX.json','动作流 not_verified (未发现不等于不存在)、平台 AI 编排 static_verified、定时任务 not_verified。'),
 ('zip-format','ZIP_FORMAT.json','Batch1 after-batch1.zip 10 条目/SHA-256；ZIP vs API 表示差异；draft vs published。'),
 ('experiments','EXPERIMENTS_INDEX.json','27 个实验批次全部 designed_not_authorized/executed=false；NEXT_EXECUTION_PLAN 52 操作/planSha256。'),
 ('compatibility','COMPATIBILITY_INDEX.json','泛微到云枢 workflow 映射表、四类外部明细、wfSymbol 全空等兼容性边界。'),
 ('known-issues','KNOWN_ISSUES.json','19 条已知问题与证据缺口 (severity + evidence + relatedFeatures)。'),
]

for d, jf, desc in dirs:
    md = '# ' + d + ' — ' + desc + '\n\n适用版本：云枢 8.6.51 · 生成时间 ' + NOW + '\n\n'
    md += '- 机器可读索引: [' + jf + '](' + jf + ')\n'
    md += '- 说明: 本目录数据均来自本地只读证据，未进行平台或网络写入。\n'
    md += '- 未知字段: not_confirmed（表示证据未覆盖，不表示不存在）。\n'
    md += '- 验证词表: static_verified / sample_verified / save_verified / export_verified / import_verified / runtime_verified / needs_dependency / not_verified。\n'
    if d == 'api':
        ad = json.load(open(rp('api/API_INDEX.json'), encoding='utf-8')); md += '\n注册 API 总数: ' + str(ad['summary'].get('totalApis')) + '；byPlatform ' + json.dumps(ad['summary'].get('byPlatform'), ensure_ascii=False) + '；byCallStatus ' + json.dumps(ad['summary'].get('byCallStatus'), ensure_ascii=False) + '\n'
    if d == 'controls':
        md += '\n复算: 51 schema / 1163 属性实例 / 188 属性名 / 目录 47 补 3 (14,203,300) / 未注册 Label(0) 有 9 个属性。\n'
        md += '\nsave_verified 控件: 14,19,201,250,251,300。needs_dependency: 254。其余 sample_verified。\n'
    if d == 'properties':
        md += '\n完整 1163 条实例请看 cloudpivot-export/lab-automation/agents/01-controls/control-property-matrix.json。\n'
    if d == 'layouts':
        md += '\n地址池: 12 控件，7 行，24 栅格；Batch1 draftViewJson 为 5 个单控件行。\n'
    if d == 'relations':
        md += '\n125 关联属性实例 = 80(39)+81(37)+82(18)+90(31)。条件/映射/过滤无非空样本；外部明细不能用 201 冒充。\n'
    if d == 'formulas':
        md += '\n公式控件 89 仅 all_001 样本 formulaType=EXPRESSION, formula=ABS(8)，运行时未验证；非空表达式样本 0。\n'
    if d == 'workflows':
        md += '\n地址池 address_pool: 5 节点/4 连线/0 条件分支；泛微 66 流程 (启用60/停用6)，339 节点，301 连线，34 条件连线。\n'
    if d == 'permissions':
        md += '\n字段权限 11 字段；发起权限 1 部门；workflowAdmin=0；listPermissions not_exposed -> not_verified。\n'
    if d == 'views':
        md += '\n地址池 PC 10 列 / APP 1 列；各 11 queryActions；conditions=0, sorts=null, customButtons=0。\n'
    if d == 'rules':
        md += '\n业务规则 7 条系统默认；数据规则 8 条 CHECK_RULE / checkType=4 / maxLength=200。\n'
    if d == 'actions':
        md += '\n地址池范围未发现独立动作流；平台级存在性无法确认。未发送通知、未真实审批。\n'
    if d == 'zip-format':
        md += '\nBatch1 after-batch1.zip: 14541 bytes, SHA-256 7eb1cf0a1413967dc0b8addd80f43d77a6c7390174db8cbef1801da8b86fbdbe, 10 条目。\n'
    if d == 'experiments':
        md += '\n所有批次 status=designed_not_authorized, executed=false。NEXT_EXECUTION_PLAN planSha256=a765d2cf75fef0da978b415de9f488c58b2126149e71f3be14bf09f71f34fe83。\n'
    if d == 'known-issues':
        md += '\n优先: 草稿 vs 发布、ApprovalInfo 254、listPermissions not_exposed、动作流无法确认、workflow/update body 未确认。\n'
    write_text(d + '/README.md', md)

# FEATURE_INVENTORY.md
L = []
L.append('# 奥哲云枢 8.6.51 — FEATURE INVENTORY')
L.append('')
L.append('> 生成时间: ' + NOW + ' · applicableVersion: 8.6.51 · 机器可读: [FEATURE_INVENTORY.json](FEATURE_INVENTORY.json)')
L.append('')
L.append('## 版本依据')
L.append('- cloudpivot-export/batch1-result/verification-report.md: 奥哲云枢 8.6.51（ZIP version.md = 8.6.51）')
L.append('- cloudpivot-export/research/phase3/completeness-report.md: 奥哲云枢 8.6.51')
L.append('- 所有条目标 applicableVersion: 8.6.51；未引用其他版本能力。')
L.append('')
L.append('## 计数与验证分布')
L.append('- feature 总数: ' + str(S['totalFeatures']) + ' = 50 control + ' + str(S['capabilityFeatures']) + ' capability')
L.append('- byCategory: ' + json.dumps(S['byCategory'], ensure_ascii=False))
L.append('')
L.append('| verificationStatus | count |')
L.append('|---|---:|')
for st in ['static_verified','sample_verified','save_verified','export_verified','import_verified','runtime_verified','needs_dependency','not_verified']:
    L.append('| ' + st + ' | ' + str(S['byVerificationStatus'].get(st,0)) + ' |')
L.append('')
L.append('import_verified=0, runtime_verified=0。Batch1 的 save_verified / export_verified 仅适用特定草稿对象 lab_b1_missing (published=false)。')
L.append('')
L.append('### 类别 x 状态')
L.append('| category | total | static | sample | save | export | needs_dependency | not_verified |')
L.append('|---|---:|---:|---:|---:|---:|---:|---:|')
for cat,cnt in S['byCategory'].items():
    cs = S['byCategoryStatus'][cat]
    L.append('| ' + cat + ' | ' + str(cnt) + ' | ' + str(cs.get('static_verified',0)) + ' | ' + str(cs.get('sample_verified',0)) + ' | ' + str(cs.get('save_verified',0)) + ' | ' + str(cs.get('export_verified',0)) + ' | ' + str(cs.get('needs_dependency',0)) + ' | ' + str(cs.get('not_verified',0)) + ' |')
L.append('')
L.append('## 独立复算')
L.append('从 control_schemas.json 复算: 51 schema; schema.properties 合计 1163; 不同属性名 188; catalog 47; registry 50 (补 14,203,300); 未注册 Label(0) 9 属性。matrix 1163 行与 schema 一致。')
L.append('')
L.append('## 控件 features (50)')
L.append('| featureId | control name | status |')
L.append('|---|---|---|')
for f in fs:
    if f['featureClass'] == 'control':
        L.append('| ' + f['featureId'] + ' | ' + f['featureName'].split('（')[0] + ' | ' + f['verificationStatus'] + ' |')
L.append('')
L.append('## 能力 features')
for cat in ['form','data-model','relation','workflow','view','rule','action','permission','zip']:
    cc = [f for f in fs if f['featureClass']=='capability' and f['category']==cat]
    L.append('### ' + cat + ' (' + str(len(cc)) + ')')
    L.append('| featureId | featureName | status |')
    L.append('|---|---|---|')
    for f in cc:
        L.append('| ' + f['featureId'] + ' | ' + f['featureName'].replace('|','/') + ' | ' + f['verificationStatus'] + ' |')
    L.append('')
L.append('## 重要未确认项')
L.append('- 表单 published=false; publishedAttributesJson/publishedViewJson 为空; runtime_verified=0')
L.append('- import_verified=0: apppackage/import 未调用')
L.append('- ApprovalInfo(254) 创建失败 -> needs_dependency')
L.append('- listPermissions 未暴露; manifest.permissions=null -> not_verified')
L.append('- 动作流未发现不等于不存在 -> not_verified')
L.append('- workflow/update body、frontEndEvents、计算规则 write API、scheduler 结构未确认')
L.append('- 关联 conditions/mappings/searchFormula/sheetFiters 无非空样本; 四类 eteams 外部明细无云枢等价证据')
L.append('')
L.append('## 字段约定')
L.append('必需字段: ' + ', '.join(['featureId','featureName','category','designer','configurationEntry','relatedApis','configurationSchema','defaults','dependencies','constraints','creationMethod','updateMethod','saveValidation','publishValidation','runtimeBehavior','zipRepresentation','importBehavior','verificationStatus','evidence','correspondingTests']))
L.append('未知写字符串 not_confirmed；evidence 为 {path,pointer?,note?} 且 path 相对工作区根、生成时验证存在；correspondingTests 可为数组或 not_confirmed。')
write_text('platforms/cloudpivot/FEATURE_INVENTORY.md', '\n'.join(L) + '\n')

write_text('platforms/cloudpivot/README.md', '# platforms/cloudpivot\n\n- [FEATURE_INVENTORY.json](FEATURE_INVENTORY.json): ' + str(S['totalFeatures']) + ' 个云枢 feature（50 control + ' + str(S['capabilityFeatures']) + ' capability）\n- [FEATURE_INVENTORY.md](FEATURE_INVENTORY.md): 可读摘要\n\n适用版本 8.6.51。\n')
write_text('platforms/eteams/README.md', '# platforms/eteams\n\n- [FEATURE_INVENTORY.json](FEATURE_INVENTORY.json): ' + str(et['summary']['capabilityFeatures']) + ' capability features + ' + str(et['summary']['platformFeatureChecks']) + ' platformFeatureChecks\n- 验证词表为 eteams 源端词表 (api_verified/sample_verified/cross_sample_verified/static_verified)。\n- eteams 版本号证据未记录 -> applicableVersion=not_confirmed。\n')

sections = [
 {'id':'cloudpivot-feature-inventory','path':'platforms/cloudpivot/FEATURE_INVENTORY.json','readme':'platforms/cloudpivot/FEATURE_INVENTORY.md','summary':'115 cloudpivot features, 8.6.51'},
 {'id':'eteams-feature-inventory','path':'platforms/eteams/FEATURE_INVENTORY.json','readme':'platforms/eteams/README.md','summary':'26 eteams capability features + 20 platform feature checks'},
]
for d,jf,desc in dirs:
    sections.append({'id':d,'path':d+'/'+jf,'readme':d+'/README.md','summary':desc})

idx = {
 'schemaVersion':'1.0.0','generatedAt':NOW,
 'title':'奥哲云枢 8.6.51 × 泛微 e-teams — 迁移知识库总索引',
 'applicableVersion': VERSION,
 'versionBasis': ['cloudpivot-export/batch1-result/verification-report.md: 奥哲云枢 8.6.51（ZIP version.md = 8.6.51）','cloudpivot-export/research/phase3/completeness-report.md: 奥哲云枢 8.6.51'],
 'scope':'机器可读知识库：基于本地只读证据（前端JS/schema、真实只读 API 回包、原生 ZIP、Batch1 草稿保存回读、experiment designs）生成。无平台/网络写入。',
 'writeBoundary':'独占写域 migration-framework/knowledge-base/；不修改其它文件；不进行平台/网络写入。',
 'canonicalCounts': {
   'cloudpivotFeatures': S['totalFeatures'], 'cloudpivotFeatureVerification': S['byVerificationStatus'],
   'cloudpivotControlsRegistered':50, 'cloudpivotSchemas':51, 'cloudpivotPropertyInstances':1163,
   'cloudpivotDistinctPropertyNames':188, 'cloudpivotCatalogEntries':47, 'cloudpivotRegistrySupplement':3,
   'eteamsCapabilityFeatures': et['summary']['capabilityFeatures'], 'eteamsPlatformFeatureChecks': et['summary']['platformFeatureChecks'],
   'experimentBatches': 27, 'experimentBatchesExecuted':0
 },
 'sections': sections,
 'verificationPolicy': {
   'allowedStatuses': ['static_verified','sample_verified','save_verified','export_verified','import_verified','runtime_verified','needs_dependency','not_verified'],
   'rule':'每条只给当前证据能支持的最高适用状态；不得由静态/sample/save 推导 runtime；本轮无 import_verified、无 runtime_verified。',
   'not_confirmed':'未知/未取得证据的字段一律写字符串 not_confirmed，含义为证据中未发现，不表示平台不存在。'
 },
 'keyUnconfirmed': [
   '表单 published=false（draft 不是 publish/runtime）',
   'apppackage/import 未调用 → import_verified=0',
   'ApprovalInfo(254) bizproperty/create 失败 → needs_dependency',
   'listPermissions 未暴露 → not_verified',
   '动作流地址池未发现，平台级存在性无法确认 → not_verified',
   'workflow/update 请求体未确认 → needs_dependency',
   'frontEndEvents / 计算规则 write API / scheduler 结构未确认',
   '关联条件、映射、searchFormula、sheetFiters/defaultSort 无非空样本',
   '四类 eteams 外部明细无云枢等价证据'
 ],
 'sourceEntryPoints': ['AGENTS.md','TASKS.json','PROGRESS.json','EVIDENCE_INDEX.json','VALIDATION_MATRIX.json','CHANGELOG.md',
   'cloudpivot-export/lab-automation/integration/BATCH_EXPERIMENT_MASTER_PLAN.json',
   'cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN.json',
   'cloudpivot-export/research/phase3/completeness-report.md',
   'eteams-research/SOURCE_CAPABILITY_MATRIX.json'],
 'howToUse': ['先读 INDEX canonicalCounts；再按 sections 对应 path 读取 JSON。','按 featureId 查询 FEATURE_INVENTORY.json 的 features；evidence.path 相对工作区根。','所有 evidence path 生成时已校验存在。']
}
dump('INDEX.json', idx)

root = ['# 迁移知识库 — 索引','','> 奥哲云枢 8.6.51 · 生成 ' + NOW,'','## 快速入口','']
root.append('- [INDEX.json](INDEX.json) — 机器可读总索引')
root.append('- [platforms/cloudpivot/FEATURE_INVENTORY.json](platforms/cloudpivot/FEATURE_INVENTORY.json) — 云枢功能清单 (' + str(S['totalFeatures']) + ' features)')
root.append('- [platforms/cloudpivot/FEATURE_INVENTORY.md](platforms/cloudpivot/FEATURE_INVENTORY.md) — 可读版')
root.append('- [platforms/eteams/FEATURE_INVENTORY.json](platforms/eteams/FEATURE_INVENTORY.json) — 泛微源端清单')
root.append('')
root.append('## 知识域')
root.append('| 目录 | 机器可读 | 内容 |')
root.append('|---|---|---|')
for d,jf,desc in dirs:
    root.append('| ' + d + ' | [' + jf + '](' + d + '/' + jf + ') | ' + desc.replace('|','/') + ' |')
root.append('')
root.append('## 计数口径')
root.append('- 云枢 features: ' + str(S['totalFeatures']) + ' = 50 控件 + ' + str(S['capabilityFeatures']) + ' 能力')
root.append('- 验证分布: ' + json.dumps(S['byVerificationStatus'], ensure_ascii=False))
root.append('- 独立复算: 50 注册控件 / 51 schema / 1163 属性实例 / 188 不同属性名（control_schemas.json 直接复算，含未注册 Label(0) 9 属性）')
root.append('- import_verified=0, runtime_verified=0')
root.append('- 27 个源实验批次全部 designed_not_authorized, executed=false')
root.append('')
root.append('## 边界')
root.append('- 仅本地只读证据；未调用平台写接口、未联网、未发布。')
root.append('- not_confirmed 表示证据缺失，不表示平台不存在。')
write_text('README.md', '\n'.join(root) + '\n')
print('docs written')

import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..', '..', '..');
const lab = path.resolve(here, '..');
const now = new Date().toISOString();

async function statGroup(rel, base = root) {
  const abs = path.resolve(base, rel);
  let files = [];
  async function walk(d) {
    for (const e of await fs.readdir(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) await walk(p); else if (e.isFile()) files.push(p);
    }
  }
  try { await walk(abs); } catch (e) { return { path: abs, exists: false, error: String(e) }; }
  let bytes = 0; for (const f of files) bytes += (await fs.stat(f)).size;
  return { path: abs, exists: true, fileCount: files.length, bytes };
}

async function sha(rel, base = root) {
  const b = await fs.readFile(path.resolve(base, rel));
  return crypto.createHash('sha256').update(b).digest('hex');
}

const groups = [
  ['B1-INPUTS', 'cloudpivot-export/batch1-result/inputs'],
  ['B1-RESULT', 'cloudpivot-export/batch1-result'],
  ['B1-RAW', 'cloudpivot-export/batch1'],
  ['P2-RESEARCH', 'cloudpivot-export/research/phase2'],
  ['P3-RESEARCH', 'cloudpivot-export/research/phase3'],
  ['NATIVE-ALL001', 'cloudpivot-export/research/source/all_001-8473a9be800d45e9bb7a9fc868599b56'],
  ['CDP-RAW', 'cloudpivot-export/collected/raw'],
  ['TOOLS', 'cloudpivot-export/tools'],
  ['ETEAMS-FORMS', 'eteams-form-export'],
  ['ETEAMS-CONTRACT', 'C:/Users/imac/Desktop/泛微/eteams-7962678682880711187'],
  ['ETEAMS-DEPENDENCY', 'C:/Users/imac/Desktop/泛微/eteams-dependency-7962678682880711187'],
  ['ETEAMS-WORKFLOWS', 'C:/Users/imac/Desktop/泛微/eteams-workflow-export']
];
const groupIndex = [];
for (const [id, rel] of groups) groupIndex.push({ id, path: rel, ...(await statGroup(rel)) });

const keyFiles = [
  ['E-B1-README','cloudpivot-export/batch1-result/README.md','Batch1交付范围与写入边界'],
  ['E-B1-VERIFY-MD','cloudpivot-export/batch1-result/verification-report.md','Batch1 39项自动检查与未发布缺口'],
  ['E-B1-VERIFY-JSON','cloudpivot-export/batch1-result/batch1/round2/verification.json','Batch1机器可读验证记录'],
  ['E-B1-ZIP','cloudpivot-export/batch1-result/after-batch1.zip','Batch1草稿态原生ZIP导出样本'],
  ['E-B1-PLAN2','cloudpivot-export/batch1-result/batch2-plan.md','既有Batch2高影响属性差分计划'],
  ['E-CATALOG','cloudpivot-export/batch1-result/inputs/control_catalog.json','控件目录输入'],
  ['E-SCHEMAS','cloudpivot-export/batch1-result/inputs/control_schemas.json','控件属性schema'],
  ['E-DEFAULTS','cloudpivot-export/batch1-result/inputs/control_defaults.json','控件默认配置'],
  ['E-JS-MAIN','cloudpivot-export/batch1-result/frontend-source/main.af392519.js','前端控件注册与API主包'],
  ['E-JS-26569','cloudpivot-export/batch1-result/frontend-source/hits/26569.226b218c.js','表单设计器校验源码'],
  ['E-JS-20156','cloudpivot-export/batch1-result/frontend-source/hits/20156.091644cf.js','SheetStatistic挂载源码'],
  ['E-CREATE-MATRIX','cloudpivot-export/batch1-result/analysis/control-creation-matrix.json','50控件创建方式矩阵'],
  ['E-CLASSIFICATION','cloudpivot-export/batch1-result/analysis/schema-property-classification.json','1163属性分类与差分范围'],
  ['E-P3-COMPLETENESS','cloudpivot-export/research/phase3/completeness-report.md','地址池应用第三阶段只读采集报告'],
  ['E-P3-DM','cloudpivot-export/research/phase3/data-model-full.json','地址池数据模型样本'],
  ['E-P3-FORM','cloudpivot-export/research/phase3/form-full.json','地址池表单样本'],
  ['E-P3-VIEW','cloudpivot-export/research/phase3/view-full.json','地址池视图样本'],
  ['E-P3-WF','cloudpivot-export/research/phase3/workflow-full.json','地址池流程样本'],
  ['E-P3-BR','cloudpivot-export/research/phase3/business-rules-full.json','地址池业务规则样本'],
  ['E-P3-DR','cloudpivot-export/research/phase3/data-rules-full.json','地址池数据规则样本'],
  ['E-P3-ACTION','cloudpivot-export/research/phase3/actionflow-research.json','动作流负向检索证据'],
  ['E-P3-ZIPCOMP','cloudpivot-export/research/phase3/zip-api-comparison.json','ZIP/API差异比较'],
  ['E-ETEAMS-WFLIST','C:/Users/imac/Desktop/泛微/eteams-workflow-export/workflow-list.json','泛微66流程清单（外部原始资料）'],
  ['E-ETEAMS-WFREADME','eteams-workflow-export/README.md','泛微流程导出器说明（工作区副本）'],
  ['E-ETEAMS-CONTRACT-REPORT','C:/Users/imac/Desktop/泛微/eteams-7962678682880711187/completeness-report.md','泛微合同台账采集完整性报告'],
  ['E-ETEAMS-DEP-REPORT','C:/Users/imac/Desktop/泛微/eteams-dependency-7962678682880711187/completeness-report.md','泛微合同台账13表单依赖报告']
];
const sources = [];
for (const [id, rel, role] of keyFiles) {
  try { const st = await fs.stat(path.resolve(root, rel)); sources.push({ id, path: rel, role, bytes: st.size, sha256: await sha(rel), exists: true }); }
  catch (e) { sources.push({ id, path: rel, role, exists: false, error: String(e) }); }
}

const index = {
  schemaVersion: '1.0.0',
  updatedAt: now,
  project: '奥哲云枢8.6.51全功能研究与自动化迁移工程',
  policy: {
    readOnlyRound: true,
    originalEvidenceImmutable: true,
    credentialsExcluded: true,
    note: '索引只登记证据位置/哈希/适用边界，不复制凭据；已有原始证据不修改。外部泛微证据仅登记位置，不复制到工作区。'
  },
  evidenceGroups: groupIndex,
  keyEvidence: sources,
  validationAnchors: [
    { id:'VA-01', claim:'Batch1 39/39自动检查通过仅覆盖特定草稿表单、保存回读与ZIP导出', status:'save_verified+export_verified(scope-limited)', source:'E-B1-VERIFY-JSON' },
    { id:'VA-02', claim:'Batch1 表单 published=false；publishedAttributesJson/View为空；运行时未验证', status:'not_verified', source:'E-B1-VERIFY-MD' },
    { id:'VA-03', claim:'地址池应用第三阶段45只读GET+1只读ZIP导出，无写接口', status:'sample_verified', source:'E-P3-COMPLETENESS' },
    { id:'VA-04', claim:'地址池动作流未发现不等同于平台不存在', status:'needs_dependency', source:'E-P3-ACTION' },
    { id:'VA-05', claim:'Chrome DevTools MCP list_pages 本次只读验收返回 REQUEST_TIMEOUT', status:'not_verified', source:'本次工具调用记录（无文件）' }
  ],
  knownGaps: [
    '没有已记录的 import_verified 或 runtime_verified 结论可当作本轮已通过。',
    'Chrome DevTools MCP 当前不可用于本轮采集；本轮不做浏览器/API操作。',
    'Batch1表单未发布，published状态和运行时渲染/校验未验证。',
    '泛微66流程及13表单依赖实际原始资料在桌面，不在工作区；证据索引以外部只读路径登记。'
  ]
};
const inventory = { schemaVersion:'1.0.0', generatedAt: now, groups: groupIndex, sourceCount: sources.length, keyEvidenceWithHash: sources.filter(x=>x.sha256).length };
if (process.argv.includes('--print')) { console.log(JSON.stringify({ index, inventory })); } else {
  await fs.writeFile(path.join(lab, 'EVIDENCE_INDEX.json'), JSON.stringify(index, null, 2) + '\n', 'utf8');
  await fs.writeFile(path.join(here, 'source-inventory.json'), JSON.stringify(inventory, null, 2) + '\n', 'utf8');
  console.log(JSON.stringify({groups: groupIndex.map(g=>({id:g.id,fileCount:g.fileCount,bytes:g.bytes})), keyCount: sources.length, missing:sources.filter(x=>!x.exists).map(x=>x.path)}, null, 2));
}
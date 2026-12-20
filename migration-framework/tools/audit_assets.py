#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3 接管资产审计：只读扫描、SHA-256 指纹、重复检测、类别/信任标注、归档对照。

Outputs (under migration-framework/research/):
  ASSET_INVENTORY.json  -- single source of truth
  ASSET_INVENTORY.md    -- human-readable summary derived from the JSON

The script only reads evidence outside migration-framework. Scratch/cache writes
(7z extraction for hashing) stay under migration-framework/research/_work/.
No network calls are made by this script. No raw evidence content is copied
into the inventory; only paths, hashes, sizes, mtimes and audit notes.
"""
from __future__ import annotations
import argparse, collections, datetime as dt, hashlib, json, os, re, stat, sys, zipfile
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]
FRAMEWORK = WORKSPACE / 'migration-framework'
RESEARCH = FRAMEWORK / 'research'
SCRATCH = RESEARCH / '_work'
DESKTOP = Path('C:/Users/imac/Desktop')
MIGROOT = Path('D:/奥哲迁移')
TZ = dt.timezone(dt.timedelta(hours=8))
NOW = lambda: dt.datetime.now(TZ).isoformat(timespec='seconds')

CATEGORIES = ['原始采集','标准化','前端静态','API证据','已验证配置','候选配置','实验失败证据','迁移脚本','回归测试','公司专用','通用知识','废弃']
TRUST_LEVELS = {
 'T1_primary_evidence': '直接采集/原始响应/原始导出/原始二进制；只证明存在与内容，不自动等于结论成立',
 'T2_derived_reproducible': '可复算派生、哈希清单或经限定范围自动检查的产物；验证范围以 notes 为准',
 'T3_tooling_or_reference': '脚本、测试、通用参考资料；可执行不等于已在本轮重新验证其输出',
 'T4_self_reported_or_plan': '自报报告、索引说明、未授权/未执行的设计或计划；不得当作已验证事实',
 'T5_deprecated_or_scratch': '旧工作副本、临时探查脚本、临时文件、被替代快照；不作为结论依据',
 'T6_company_specific': '公司专用/业务敏感资产；仅登记元数据与哈希，不复制内容到通用交付',
}
EXCLUDED_TOP = {'migration-framework'}
EXTERNAL_DESKTOP_TOP_EXT = {'.xlsx','.docx','.pdf','.drawio','.png','.js','.html','.txt','.zip','.7z'}
SENSITIVE_NAME_RE = re.compile(r'(?i)(token|cookie|credential|secret|password|passwd|\.env$|login|user-info)')

def sha256_file(path, limit=None):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            chunk = f.read(1024*1024)
            if not chunk: break
            h.update(chunk)
    return h.hexdigest()

def mtime_iso(st):
    return dt.datetime.fromtimestamp(st.st_mtime, TZ).isoformat(timespec='seconds')

def classify_lab(lr, ext, fn, key):
    lk = lr.lower(); fnl = fn.lower()
    if lr.startswith('integration/'):
        rel = lr[len('integration/'):]
        if rel.startswith('live-state/') or rel.startswith('next-execution/'):
            return 'API证据','T1_primary_evidence','只读实时快照/API证据（执行前状态）'
        if fn.startswith('_cdp_') or fn == 'build_evidence_index.mjs':
            return '迁移脚本','T3_tooling_or_reference','只读采集/索引构建脚本'
        if fn in ('validate_deliverables.py','check_next_plan.py'):
            return '回归测试','T3_tooling_or_reference','本地验证/门禁检查脚本'
        if 'PLAN' in fn or 'VALIDATION' in fn or 'source-inventory' in fn:
            if ext == '.md': return '候选配置','T4_self_reported_or_plan','待授权计划/说明，未执行'
            return '候选配置','T4_self_reported_or_plan','设计态计划/校验记录，未授权未执行'
        if fn == 'WF0_CHUNK_ADDENDUM.md':
            return 'API证据','T4_self_reported_or_plan','只读 chunk 的补充说明（设计态，不是 save_verified）'
        if ext == '.md': return '通用知识','T4_self_reported_or_plan','说明/总结文档'
        return '候选配置','T4_self_reported_or_plan','集成设计产物'
    if lr.startswith('reports/'): return '通用知识','T4_self_reported_or_plan','阶段总结/自报报告'
    if lr.startswith('evidence/'): return 'API证据','T1_primary_evidence','接管轮证据'
    if lr.startswith('knowledge-base/'): return '通用知识','T3_tooling_or_reference','知识库文档/副本'
    if lr.startswith('shared/'): return '通用知识','T3_tooling_or_reference','共享说明/研究简报'
    if lr.startswith('tools/'): return '迁移脚本','T3_tooling_or_reference','框架工具脚本'
    if lr.startswith('agents/'):
        parts = lr.split('/'); agent = parts[1] if len(parts)>1 else ''
        if any(p in ('_work','_tmp') for p in parts):
            if ext == '.js': return '前端静态','T1_primary_evidence','静态/抓取 JS 草稿片段'
            return '废弃','T5_deprecated_or_scratch','临时探查/中间工作文件，非交付结论'
        if fnl == '_selftest_state.py' or 'selftest' in fnl or 'self-test' in fnl:
            return '回归测试','T3_tooling_or_reference','执行器自测/自测报告（自报，本轮未重跑）'
        if fn.startswith('_') and ext in ('.py','.txt','.json'):
            return '废弃','T5_deprecated_or_scratch','临时探查脚本/占位草稿'
        if any(p in ('tests','collector','validators','scripts','tools') for p in parts):
            if ext in ('.py','.mjs','.js') and any(p in ('tests',) for p in parts):
                return '回归测试','T3_tooling_or_reference','离线测试脚本/结果'
            if ext in ('.py','.mjs','.js'):
                return '迁移脚本','T3_tooling_or_reference','采集/执行/校验工具代码'
            if ext == '.json': return '标准化','T2_derived_reproducible','工具登记表/校验登记'
            if ext == '.md': return '通用知识','T4_self_reported_or_plan','模块说明/自报报告'
        if fn.endswith('.md'): return '通用知识','T4_self_reported_or_plan','模块自报报告/说明'
        if ext == '.js': return '前端静态','T1_primary_evidence','前端静态 chunk/片段'
        if ext == '.py': return '迁移脚本','T3_tooling_or_reference','工具/分析脚本'
        if agent == '01-controls' and fn.startswith('control-'):
            return '前端静态','T2_derived_reproducible','由前端 JS/Schema/Defaults 推导的控件注册表'
        if 'experiment-plan' in fn or 'candidate' in fn or 'acceptance' in fn or 'request-bodies' in fn or 'unified-relation' in fn:
            return '候选配置','T4_self_reported_or_plan','实验/候选设计，未授权未执行'
        if agent == '06-automation' and ('source-ir' in fn or '/source-ir-examples/' in lr):
            return '标准化','T2_derived_reproducible','Source IR schema/示例'
        if ext == '.json': return '标准化','T2_derived_reproducible','结构化知识库/候选配置库（非已验证配置）'
        if ext == '.csv': return '标准化','T2_derived_reproducible','结构化表格'
        return '通用知识','T4_self_reported_or_plan','模块附属资料'
    return '通用知识','T4_self_reported_or_plan','lab-automation 附属资料'

def classify(key, ext, fn):
    k = key
    # ---------- external: desktop ----------
    if k.startswith('@desktop/泛微/'):
        rel = k[len('@desktop/泛微/'):]
        if rel.startswith('eteams-workflow-export/tools/'): return '迁移脚本','T3_tooling_or_reference','泛微流程导出工具（桌面原始归档内）'
        if rel.startswith('eteams-workflow-export/workflows/'): return '原始采集','T1_primary_evidence','泛微流程原始采集（桌面）'
        if rel.startswith('eteams-workflow-export/'):
            if ext == '.md': return '通用知识','T4_self_reported_or_plan','流程导出完整性报告/说明（自报）'
            if ext == '.json': return '标准化','T2_derived_reproducible','流程清单/依赖映射等派生索引'
            return '原始采集','T1_primary_evidence','泛微流程导出归档'
        if ext == '.zip': return '原始采集','T1_primary_evidence','泛微原始采集压缩包（桌面归档，只读）'
        return '原始采集','T1_primary_evidence','泛微源端原始响应/表单配置（公司专用原始证据）'
    if k.startswith('@desktop/cloudpivot-address-pool-research/'):
        rel = k[len('@desktop/cloudpivot-address-pool-research/'):]
        if rel.startswith('cloudpivot-config-exporter/'):
            if ext in ('.py','.js','.mjs','.json'): return '迁移脚本','T3_tooling_or_reference','早期云枢配置导出器代码/扩展'
            if ext == '.md': return '通用知识','T4_self_reported_or_plan','导出器说明'
            return '迁移脚本','T3_tooling_or_reference','导出器资源'
        if ext == '.md': return '通用知识','T4_self_reported_or_plan','地址池早期研究说明（自报）'
        return 'API证据','T2_derived_reproducible','地址池早期只读研究输出（桌面副本，早于 phase3）'
    if k.startswith('@desktop/表单/') or k == '@desktop/表单.7z':
        return '公司专用','T6_company_specific','公司表单字段业务文档/归档；仅元数据哈希，不复制内容'
    if k.startswith('@desktop/'):
        if ext == '.js': return '迁移脚本','T3_tooling_or_reference','桌面导出/前端脚本'
        if ext == '.html': return '前端静态','T3_tooling_or_reference','前端模板/静态页面'
        if fn == 'cloudpivot-address-pool-research.zip': return 'API证据','T1_primary_evidence','地址池早期研究打包副本（归档）'
        if ext == '.txt': return '通用知识','T4_self_reported_or_plan','桌面便签/说明（内容未采信）'
        return '公司专用','T6_company_specific','公司业务文档/模板；仅元数据哈希，不复制内容'
    # ---------- external: D:/奥哲迁移 ----------
    if k.startswith('@migration/'):
        rel = k[len('@migration/'):]
        if rel == '自动化.7z': return '原始采集','T1_primary_evidence','工作区归档快照（仅元数据/成员哈希对照；不解压入交付）'
        if rel.startswith('地址池迁移/'): return '公司专用','T6_company_specific','地址池历史业务数据；仅元数据哈希，不读取/复制内容'
        if rel.startswith('合同台账/'): return '公司专用','T6_company_specific','合同台账老版表单配置/压缩包（公司专用）'
        if ext == '.zip': return '公司专用','T6_company_specific','地址池相关申请 ZIP（公司专用归档；仅元数据）'
        if ext == '.json': return '公司专用','T6_company_specific','地址池/老编号老版表单配置（公司专用候选源）'
        return '公司专用','T6_company_specific','迁移根目录相关归档'
    # ---------- workspace root files ----------
    if '/' not in k:
        if fn == '_probe_py_root.txt': return '废弃','T5_deprecated_or_scratch','临时探针占位文本'
        if ext == '.zip':
            if fn == 'batch1.zip': return '废弃','T5_deprecated_or_scratch','首轮/旧打包快照，已被 batch1-result 取代'
            return '原始采集','T1_primary_evidence','顶层打包快照/导出包（归档；成员哈希已对照）'
        if ext == '.md': return '通用知识','T4_self_reported_or_plan','项目规范/变更记录/自报摘要'
        if ext == '.json': return '通用知识','T4_self_reported_or_plan','项目级索引/台账/校验矩阵'
        return '通用知识','T4_self_reported_or_plan','根目录文件'
    if k.startswith('.workbuddy/'): return '废弃','T5_deprecated_or_scratch','工具记忆/草稿，不属于迁移资产'
    # ---------- workspace evidence dirs ----------
    if k.startswith('eteams-workflow-export/'):
        if ext == '.md': return '通用知识','T4_self_reported_or_plan','流程导出 README（工作区内仅脚本；原始 JSON 在桌面泛微）'
        return '迁移脚本','T3_tooling_or_reference','泛微流程采集/导出脚本（原始工作区仅 4 文件）'
    if k.startswith('eteams-form-export/'):
        sub = k.split('/')[1]
        if sub == 'raw': return '原始采集','T1_primary_evidence','泛微表单原始响应/页面资产（可变外部证据快照）'
        if sub == 'normalized': return '标准化','T2_derived_reproducible','泛微表单标准化结果（由 raw 派生）'
        if sub == 'evidence':
            if '/frontend/' in k: return '前端静态','T1_primary_evidence','泛微设计器前端静态证据'
            return 'API证据','T1_primary_evidence','泛微源端证据'
        if sub in ('catalog','dependencies','workflow-mapping'): return '标准化','T2_derived_reproducible','泛微目录/依赖/映射派生索引'
        if sub == 'logs': return 'API证据','T1_primary_evidence','采集调用日志/运行记录'
        if sub == 'reports': return '通用知识','T4_self_reported_or_plan','泛微导出阶段自报报告'
        if sub == 'tools': return '迁移脚本','T3_tooling_or_reference','泛微采集/探针工具脚本'
        return '原始采集','T1_primary_evidence','泛微表单导出资产'
    if k.startswith('cloudpivot-export/'):
        rest = k[len('cloudpivot-export/'):]
        if rest == 'batch1-result.zip': return '已验证配置','T2_derived_reproducible','batch1-result 交付包的旧打包副本（归档）'
        if rest == 'batch1.zip': return '废弃','T5_deprecated_or_scratch','首轮旧打包快照'
        if rest.startswith('batch1/'):
            return '废弃','T5_deprecated_or_scratch','首轮工作副本，被 batch1-result 取代；仍参与哈希去重，内容以最终包为准'
        if rest.startswith('batch1-result/'):
            rel = rest[len('batch1-result/'):]
            if rel.startswith('frontend-source/') or rel.startswith('inputs/'):
                return '前端静态','T1_primary_evidence','8.6.51 管理端前端源码/原始控件 Schema 输入'
            if rel.startswith('tools/'):
                return '迁移脚本','T3_tooling_or_reference','Batch1 静态分析脚本'
            if rel.startswith('analysis/'):
                if ext in ('.json','.csv'):
                    if any(t in fn for t in ('readback-raw','successful-properties','existing-properties-audit')):
                        return 'API证据','T1_primary_evidence','Batch1 回读/实测属性证据（原始响应摘录）'
                    return '前端静态','T2_derived_reproducible','前端静态分析矩阵/证据摘录（派生）'
                return '通用知识','T4_self_reported_or_plan','Batch1 分析/计划说明'
            if rel.startswith('batch1/round1-responses/') or rel in ('batch1/batch1-failure-summary.json','batch1/batch1-stop-report.md'):
                return '实验失败证据','T1_primary_evidence','Batch1 首轮失败/中止现场证据（如 APPROVAL_INFO 未知类型）'
            if rel.startswith('batch1/round2/') or rel.startswith('batch1/round2-responses/'):
                if fn in ('verification.json','verification-report.md','after-batch1.zip'):
                    return '已验证配置','T2_derived_reproducible','Batch1 第二轮限定范围：草稿保存回读与导出通过；不代表发布/导入/运行时'
                return 'API证据','T1_primary_evidence','Batch1 第二轮请求/响应/回读证据（公司实验应用草稿）'
            if rel == 'after-batch1.zip': return '已验证配置','T2_derived_reproducible','Batch1 第二轮草稿态原生 ZIP（仅 draft；published 为空）'
            if rel == 'verification-report.md': return '已验证配置','T2_derived_reproducible','Batch1 自动检查报告：39/39（草稿保存/导出范围）'
            if rel == 'batch2-plan.md': return '候选配置','T4_self_reported_or_plan','Batch2 批量差分计划，仅计划未执行'
            if rel == 'README.md': return '通用知识','T4_self_reported_or_plan','Batch1 交付包说明（自报摘要）'
            return '通用知识','T4_self_reported_or_plan','Batch1 交付说明'
        if rest.startswith('tools/probe/'):
            return '前端静态','T1_primary_evidence','管理端前端 JS chunk/静态探测缓存'
        if rest.startswith('tools/'):
            return '迁移脚本','T3_tooling_or_reference','云枢采集/分析/导出工具脚本'
        if rest.startswith('collected/'):
            return 'API证据','T1_primary_evidence','云枢只读采集原始响应/原生 ZIP 解包'
        if rest.startswith('research/'):
            if '/source/' in rest: return '原始采集','T1_primary_evidence','all_001 源端原生导出样本（解包）'
            return 'API证据','T2_derived_reproducible','地址池/平台只读研究派生输出（phase2/phase3）'
        if rest.startswith('lab-automation/'):
            return classify_lab(rest[len('lab-automation/'):], ext, fn, key)
        return '通用知识','T4_self_reported_or_plan','cloudpivot-export 附属资料'
    if k.startswith('eteams-research/'):
        rest = k[len('eteams-research/'):]
        if rest.startswith('evidence/api-calls/') or rest.startswith('evidence/probe/'):
            return 'API证据','T1_primary_evidence','泛微只读 API 探测原始响应'
        if rest.startswith('evidence/hashes/'): return '标准化','T2_derived_reproducible','基线哈希清单'
        if rest.startswith('evidence/'): return 'API证据','T1_primary_evidence','泛微只读证据'
        if rest.startswith('logs/'): return 'API证据','T1_primary_evidence','泛微 API 调用日志（脱敏摘要；仅元数据哈希）'
        if rest.startswith('tools/'): return '迁移脚本','T3_tooling_or_reference','源端研究/复核/构建工具'
        if rest.startswith('tests/'): return '回归测试','T3_tooling_or_reference','源端研究离线测试与自报结果'
        if rest.startswith('reports/'):
            if ext == '.md': return '通用知识','T4_self_reported_or_plan','独立复核笔记'
            return '回归测试','T2_derived_reproducible','基线/交付物复核输出'
        if rest.startswith('knowledge-base/'):
            if '/samples/' in rest: return '公司专用','T6_company_specific','真实公司配置样本（知识库 samples；公司专用）'
            if '/registries/' in rest: return '标准化','T2_derived_reproducible','知识库机器可读注册表副本'
            return '通用知识','T3_tooling_or_reference','源端知识库规范文档'
        if rest.startswith('source-ir/'):
            if '/examples/' in rest: return '公司专用','T6_company_specific','真实表单/流程 Source IR 示例（公司专用）'
            return '标准化','T2_derived_reproducible','Source IR Schema'
        if rest.startswith('agents/'):
            parts = rest.split('/'); agent = parts[1] if len(parts)>1 else ''
            tail = '/'.join(parts[2:])
            if any(p in ('_work','_api','_tmp','_scripts','_vendor') for p in parts):
                if ext == '.js': return '前端静态','T1_primary_evidence','代理前端 chunk/静态探查副本（含 vendor）'
                return '废弃','T5_deprecated_or_scratch','代理临时探查/工作草稿，不作为交付结论'
            if fn.startswith('_') and ext in ('.py','.json'): return '废弃','T5_deprecated_or_scratch','代理临时探针/中间输出'
            if agent == '06-automation':
                if tail.startswith('tests/') or '/tests/' in '/'+tail: return '回归测试','T3_tooling_or_reference','源端自动化离线测试/结果（自报 12/12，本轮未重跑）'
                if tail.startswith('collector/') or tail.startswith('validators/'): return '迁移脚本','T3_tooling_or_reference','只读采集器/校验器代码'
                if ext == '.py': return '迁移脚本','T3_tooling_or_reference','源端自动化工具代码'
                if tail.startswith('source-ir-examples/') or 'source-ir' in fn: return '标准化','T2_derived_reproducible','Source IR 示例/schema（派生）'
                if ext == '.json': return '标准化','T2_derived_reproducible','API 注册表/校验 schema 等登记产物'
                if ext == '.md': return '通用知识','T4_self_reported_or_plan','自动化模块说明/自报报告'
            if fn.endswith('.md'): return '通用知识','T4_self_reported_or_plan','源端研究模块报告/说明'
            if ext == '.js': return '前端静态','T1_primary_evidence','前端静态 chunk/片段'
            if ext == '.py': return '迁移脚本','T3_tooling_or_reference','分析/探针脚本'
            if ext in ('.json','.csv'): return '标准化','T2_derived_reproducible','源端研究派生注册表/映射（非目标端已验证配置）'
            return '通用知识','T4_self_reported_or_plan','源端研究附属资料'
        if ext == '.md': return '通用知识','T4_self_reported_or_plan','源端研究根文档/自报汇总'
        if ext == '.json': return '标准化','T2_derived_reproducible','源端研究根索引/登记表'
        if ext == '.zip': return '通用知识','T3_tooling_or_reference','知识库打包副本（归档）'
        if ext == '.py': return '迁移脚本','T3_tooling_or_reference','研究工具'
        return '通用知识','T4_self_reported_or_plan','源端研究附属资料'
    return '通用知识','T4_self_reported_or_plan','未细分资产'

OVERRIDES = {
 'cloudpivot-export/batch1-result/after-batch1.zip': 'Batch1 第二轮草稿态原生 ZIP；SHA-256 与 verification.json#zip 一致；仅 draftAttributesJson/draftViewJson 有值，published 为空；export_verified 仅限草稿导出，不等于 import_verified/runtime_verified',
 'cloudpivot-export/batch1-result/batch1/round2/after-batch1.zip': 'Batch1 第二轮草稿态原生 ZIP（与顶层副本同哈希）；仅 draft，未发布、未重导入、未运行',
 'cloudpivot-export/batch1-result/batch1/round2/verification.json': '39 项自动检查均 true、failedChecks=[]；作用域仅 Batch1 第二轮 2 次写入后的草稿回读与 ZIP 对比、基线 16 应用零差异',
 'cloudpivot-export/batch1-result/batch1/round2/verification-report.md': '自报/记录：39/39 自动检查通过，仅 2 次配置写入+1 次只读导出；published=false，无 import/runtime 验证',
 'cloudpivot-export/batch1-result/verification-report.md': '顶层副本：39/39 自动检查通过，仅草稿保存回读/导出范围；未发布、未重导入、未运行',
 'cloudpivot-export/batch1-result/README.md': '交付包说明（自报摘要）；与 verification.json 核对一致；不能外推为发布/导入/运行时成功',
 'cloudpivot-export/batch1-result/batch2-plan.md': 'Batch2 批量差分计划：仅计划、未调用写接口；480 项差分目标只是设计范围',
 'cloudpivot-export/batch1-result/batch1/round2/batch2-plan.md': 'Batch2 计划副本：仅计划、未执行；待确认发布策略与辅助模型',
 'cloudpivot-export/batch1-result/batch1/batch1-failure-summary.json': 'Batch1 首轮失败/中止证据（APPROVAL_INFO 等未通过项），不是成功验证记录',
 'cloudpivot-export/batch1-result/batch1/batch1-stop-report.md': 'Batch1 首轮中止报告：失败后保留现场，不重试',
 'cloudpivot-export/batch1-result/batch1/round1-responses/07-prop-create-lab_f_appinfo.json': 'Batch1 首轮失败原始响应：APPROVAL_INFO(254) 未知类型；实验失败证据',
 'cloudpivot-export/batch1-result/batch1/round1-responses/99-state-after-failure.json': 'Batch1 首轮中止后的现场只读回读（实验失败证据）',
 'cloudpivot-export/lab-automation/integration/BATCH_EXPERIMENT_MASTER_PLAN.json': '统一批量实验清单（第一版汇总）：27 来源批次、status=designed_not_authorized、executed=false；原始估算 23–45 写/22–27 导出含重叠与阻塞，不能相加为授权次数',
 'cloudpivot-export/lab-automation/integration/BATCH_EXPERIMENT_MASTER_PLAN.md': '统一批量实验清单说明（designed_not_authorized, executed=false；未获批量授权）',
 'cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN.json': '第二轮精确授权清单：52 个配置写操作（5 模型创建+29 属性创建+16 表单草稿保存+1 流程创建+1 流程更新）+1 只读导出；status=designed_not_authorized，executed=false；未授权未执行',
 'cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN.md': '第二轮精确授权清单说明；52 配置写+1 只读导出；未授权未执行',
 'cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN_VALIDATION.json': 'validationOnly=true：仅内存中假授权做结构 preflight；operationCount=52、errors=[]、conflicts=[]；不代表已授权或已执行',
 'cloudpivot-export/lab-automation/integration/MASTER_PLAN_VALIDATION.json': '第一版统一计划本地 validatePlan/dry-run 记录；仅静态校验，不代表平台执行',
 'cloudpivot-export/lab-automation/reports/ROUND_SUMMARY.md': '接管轮自报总结：41 交付文件、Batch1 27/27 自测等为自报；与本审计重算一致项见 EXISTING_CAPABILITY_AUDIT.md',
 'cloudpivot-export/lab-automation/reports/NEXT_EXECUTION_PREP_SUMMARY.md': '第二轮准备自报总结：15 次只读 GET（5 次初始 401、10 成功）、0 写；52 配置写计划未执行',
 'eteams-research/FINAL_REPORT.md': '源端最终验收自报：157 启用/23 删除、66 流程、339 节点/301 连线/34 条件连线、12/12 离线测试等；本审计仅独立复算部分计数，其余保留为自报',
 'eteams-research/reports/lead-audit-notes.md': '源端主智能体独立复核笔记：AUD-01 43 vs 46 控件、AUD-02 老版 7 个 SubTableControl 漏收、AUD-03 条件连线 34 而非 35',
 'eteams-research/reports/baseline-verification.json': '基线复核输出：180 表单/157 启用/23 删除/115 新/42 老/2655 字段/1215 raw/66 流程；其中 raw=1215/11,641,985 字节与流程 339 节点/301 连线/34 条件连线已由本审计重算一致',
 'eteams-research/tests/RESULTS.json': '自报离线测试 12/12；本审计未重跑（不在 v2.2.5 审计范围），仅登记为自报',
 'eteams-research/tests/RESULTS.md': '自报离线测试 12/12 摘要；本轮未重跑',
 'eteams-research/API_REGISTRY.json': '源端 API 注册表（自报 52 端点）；只读研究产物，未在本轮重新调用平台',
 'eteams-research/SOURCE_CAPABILITY_MATRIX.json': '源端功能目录矩阵：api_verified/static_verified/sample_verified/not_verified 属源端研究口径，不可当作目标端验证',
 'cloudpivot-export/lab-automation/integration/source-inventory.json': '来源资产清点快照（设计输入）；以本 ASSET_INVENTORY.json 为最终入口',
 'eteams-workflow-export/README.md': '工作区 eteams-workflow-export 仅 4 个脚本/说明文件、无 workflows/*.json；66 个流程 JSON 位于桌面泛微/eteams-workflow-export/workflows',
 'eteams-form-export/raw': '可变外部采集目录：本清单是扫描时刻快照；数量变化不代表最终完整度',
}
for _k in list(OVERRIDES):
    pass


def version_for(key, ext):
    if key.startswith('cloudpivot-export'): return 'cloudpivot-8.6.51'
    if key.startswith('eteams-form-export'): return 'eteams-v6-api'
    if key.startswith('eteams-workflow-export'): return 'eteams-workflow-export'
    if key.startswith('eteams-research'): return 'eteams-source-research-v1'
    if key.startswith('@desktop/泛微'): return 'eteams-desktop-archive-2026-12-18'
    if key.startswith('@desktop/cloudpivot-address-pool-research'): return 'cloudpivot-address-pool-research-early'
    if key.startswith('@desktop/'): return 'desktop-company-assets'
    if key.startswith('@migration/'): return 'migration-root-2026-12'
    if key.startswith('.workbuddy/'): return 'n/a'
    if key.startswith('cloudpivot-export/lab-automation/integration/'): return 'lab-plan-2026-12-18'
    if '/' not in key: return 'project-2026-12-18'
    return 'unversioned'


def collect_candidates():
    items = []
    def add_file(p, key, scope):
        try:
            st = os.lstat(p)
        except OSError:
            return
        if not stat.S_ISREG(st.st_mode):
            return
        items.append((p, key, scope))
    def walk_dir(base, key_prefix, scope):
        for dp, dns, fns in os.walk(base, followlinks=False):
            dns[:] = sorted(d for d in dns if not os.path.islink(os.path.join(dp, d)))
            for fn in sorted(fns):
                p = Path(dp) / fn
                try:
                    rel = p.relative_to(base).as_posix()
                except ValueError:
                    continue
                add_file(p, key_prefix + rel, scope)
    for entry in sorted(WORKSPACE.iterdir(), key=lambda x: x.name):
        if entry.name in EXCLUDED_TOP:
            continue
        if entry.is_symlink():
            continue
        if entry.is_file():
            add_file(entry, entry.name, 'workspace')
        elif entry.is_dir():
            walk_dir(entry, entry.name + '/', 'workspace')
    if MIGROOT.exists():
        for entry in sorted(MIGROOT.iterdir(), key=lambda x: x.name):
            if entry.is_dir():
                if entry.name in ('自动化',):
                    continue
                if entry.name in ('地址池迁移','合同台账'):
                    walk_dir(entry, '@migration/' + entry.name + '/', 'external-migration')
            elif entry.is_file():
                add_file(entry, '@migration/' + entry.name, 'external-migration')
    for d in ('泛微','cloudpivot-address-pool-research','表单'):
        base = DESKTOP / d
        if base.is_dir():
            walk_dir(base, '@desktop/' + d + '/', 'external-desktop')
    for entry in sorted(DESKTOP.iterdir(), key=lambda x: x.name):
        if not entry.is_file() or entry.is_symlink():
            continue
        ext = entry.suffix.lower()
        if ext in EXTERNAL_DESKTOP_TOP_EXT:
            add_file(entry, '@desktop/' + entry.name, 'external-desktop')
    return items


def build_inventory():
    items = collect_candidates()
    records = []
    errors = []
    for abs_path, key, scope in items:
        try:
            st = os.lstat(abs_path)
            ext = abs_path.suffix.lower()
            fn = abs_path.name
            cat, trust, rule_note = classify(key, ext, fn)
            note = OVERRIDES.get(key, rule_note)
            if SENSITIVE_NAME_RE.search(fn):
                note = note + '；文件名命中敏感模式：仅登记元数据/哈希，未读取内容，不复制'
            rec = {
                'assetId': None,
                'path': abs_path.resolve().as_posix(),
                'sha256': sha256_file(abs_path),
                'size': st.st_size,
                'mtime': mtime_iso(st),
                'category': cat,
                'version': version_for(key, ext),
                'trustLevel': trust,
                'notes': note,
                'duplicateGroup': None,
                'sourceScope': scope,
                '_key': key,
            }
            records.append(rec)
        except Exception as e:
            errors.append({'path': str(abs_path), 'error': repr(e)})
    records.sort(key=lambda r: r['path'])
    for i, r in enumerate(records, 1):
        r['assetId'] = 'A-%05d' % i

    by_sha = collections.defaultdict(list)
    for r in records:
        by_sha[r['sha256']].append(r)
    dup_groups = []
    for sha in sorted(by_sha, key=lambda s: (by_sha[s][0]['size'], s)):
        members = by_sha[sha]
        if len(members) > 1:
            gid = 'DUP-%04d' % (len(dup_groups) + 1)
            for r in members:
                r['duplicateGroup'] = gid
                r['duplicateCount'] = len(members)
                r['notes'] = r['notes'] + '；字节级重复 %d 份（%s，按 SHA-256）' % (len(members), gid)
            dup_groups.append({'duplicateGroup': gid, 'basis': 'sha256_exact', 'sha256': sha, 'size': members[0]['size'], 'count': len(members), 'paths': [r['path'] for r in members]})

    sem = collections.defaultdict(list)
    for r in records:
        if Path(r['path']).suffix.lower() != '.json' or r['size'] > 8 * 1024 * 1024:
            continue
        try:
            with open(r['path'], 'r', encoding='utf-8-sig') as f:
                obj = json.load(f)
            canon = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
            nh = hashlib.sha256(canon).hexdigest()
            sem[nh].append(r)
            r['normalizedContentSha256'] = nh
        except Exception:
            pass
    sem_groups = []
    for h in sorted(sem, key=lambda h: (len(sem[h]), h)):
        members = sem[h]
        if len(members) > 1 and len({m['sha256'] for m in members}) > 1:
            gid = 'JSON-NORM-%04d' % (len(sem_groups) + 1)
            for m in members:
                m['semanticDuplicateGroup'] = gid
            sem_groups.append({'semanticDuplicateGroup': gid, 'basis': 'json_canonical_sorted_keys', 'normalizedSha256': h, 'count': len(members), 'paths': [m['path'] for m in members]})

    inv_shas = {r['sha256'] for r in records}
    archives = []
    for r in records:
        ext = Path(r['path']).suffix.lower()
        if ext not in ('.zip', '.7z'):
            continue
        try:
            if ext == '.zip':
                a = analyze_zip(r, records, inv_shas)
            else:
                a = analyze_7z(r, records, inv_shas)
            archives.append(a)
        except Exception as e:
            archives.append({'path': r['path'], 'format': ext.lstrip('.'), 'sha256': r['sha256'], 'size': r['size'], 'error': repr(e)})

    by_cat = collections.Counter(r['category'] for r in records)
    by_trust = collections.Counter(r['trustLevel'] for r in records)
    by_scope = collections.Counter(r['sourceScope'] for r in records)
    bytes_by_cat = collections.Counter()
    for r in records:
        bytes_by_cat[r['category']] += r['size']
    by_bucket = collections.defaultdict(lambda: {'files': 0, 'bytes': 0})
    for r in records:
        k = r['_key']
        if k.startswith('@desktop/'):
            b = 'desktop/' + k.split('/')[1]
        elif k.startswith('@migration/'):
            b = 'migration-root/' + k.split('/')[1]
        elif '/' in k:
            b = k.split('/')[0]
        else:
            b = '<workspace-root-files>'
        by_bucket[b]['files'] += 1
        by_bucket[b]['bytes'] += r['size']
    dup_file_count = sum(g['count'] for g in dup_groups)
    redundant_bytes = sum(g['size'] * (g['count'] - 1) for g in dup_groups)
    total_bytes = sum(r['size'] for r in records)
    inv = {
        'schemaVersion': '1.0.0',
        'inventoryId': 'v3-takeover-asset-inventory-2026-12-18',
        'generatedAt': NOW(),
        'generatedBy': 'migration-framework/tools/audit_assets.py',
        'authority': '本文件是 v3 接管资产审计的唯一可信入口；其他报告中的计数/类别若与本文件冲突，以本文件扫描时刻的文件哈希与复核证据为准',
        'scope': {
            'workspaceRoot': WORKSPACE.as_posix(),
            'workspaceIncluded': ['cloudpivot-export/**','eteams-form-export/**','eteams-workflow-export/**','eteams-research/**','.workbuddy/**','workspace root-level files (including *.zip snapshots)'],
            'workspaceExcluded': ['migration-framework/** (本次审计自身写域/在制交付，不纳入旧资产盘点；v2.2.5 legacy 清单见 migration-framework/legacy/v2.2.5/V2_2_5_FILE_MANIFEST.json)'],
            'externalIncluded': [
                'D:/奥哲迁移/自动化.7z', 'D:/奥哲迁移/地址池迁移/**', 'D:/奥哲迁移/合同台账/**', 'D:/奥哲迁移 root-level zip/json',
                'C:/Users/imac/Desktop/泛微/**', 'C:/Users/imac/Desktop/cloudpivot-address-pool-research/**', 'C:/Users/imac/Desktop/表单/**',
                'C:/Users/imac/Desktop root-level files with extensions ' + ','.join(sorted(EXTERNAL_DESKTOP_TOP_EXT)),
            ],
            'externalExcluded': ['C:/Users/imac/Desktop/云枢/** (binary installer/runtime distribution, not migration research asset)', 'Desktop .lnk shortcuts, .jpg/.msi/.winmd/desktop.ini'],
            'readOnlyBoundary': '所有被扫描目录只读；仅向 migration-framework/research、migration-framework/legacy、migration-framework/tools/audit_assets.py、migration-framework/tests/regression/legacy*.py 写入；未调用平台/网络 API 写操作。',
            'sensitiveContent': '本清单不复制任何原始响应/业务数据/凭据内容；公司专用与敏感文件名仅保留元数据与哈希。文件名命中敏感模式（token/cookie/credential/secret/password/passwd/.env/login/user-info）的记录已在 notes 标注，未读取其内容。',
        },
        'methodology': {
            'hash': 'SHA-256 over raw file bytes (1 MiB chunks)',
            'size': 'st_size bytes at scan time',
            'mtime': 'filesystem mtime in Asia/Shanghai (+08:00), seconds precision',
            'duplicateExact': 'same SHA-256 => duplicateGroup DUP-nnnn (includes zero-byte and cross-scope duplicates)',
            'duplicateSemantic': 'JSON files parsed and re-serialized canonically (sort_keys, compact separators); equal canonical SHA-256 with different raw bytes => semanticDuplicateGroup JSON-NORM-nnnn',
            'archiveComparison': 'zip members hashed via zipfile; 7z extracted only to research/_work scratch for hashing (never to deliverables); archives compared to current inventory by SHA-256 and to sibling extracted dirs by relative path',
            'categoryNote': 'category 是资产用途/证据形态的审计归类，不是验证状态；trustLevel 是证据可信分级，不是平台验证结论',
            'versionNote': 'version 为来源系统/资料版本标识；未知/未声明用 unversioned；不可把它当作已证明的运行时版本',
            'mutableEvidenceWarning': 'eteams-form-export/raw 曾被外部采集器持续写入；本清单是扫描时刻快照，后续变化须重新运行 audit_assets.py 生成新版本，不覆盖原始证据',
        },
        'controlledVocabularies': {'categories': CATEGORIES, 'trustLevels': TRUST_LEVELS},
        'summary': {
            'totalFiles': len(records),
            'totalBytes': total_bytes,
            'totalMiB': round(total_bytes / 1048576, 2),
            'uniqueSha256': len(by_sha),
            'exactDuplicateGroups': len(dup_groups),
            'filesInExactDuplicateGroups': dup_file_count,
            'redundantFilesBeyondFirst': sum(g['count'] - 1 for g in dup_groups),
            'redundantBytes': redundant_bytes,
            'jsonSemanticDuplicateGroups': len(sem_groups),
            'archivesAnalyzed': len(archives),
            'hashErrors': len(errors),
            'byCategory': {c: {'files': by_cat.get(c, 0), 'bytes': bytes_by_cat.get(c, 0)} for c in CATEGORIES},
            'byTrustLevel': {t: by_trust.get(t, 0) for t in TRUST_LEVELS},
            'bySourceScope': dict(by_scope),
            'byRootBucket': dict(sorted(by_bucket.items(), key=lambda kv: -kv[1]['files'])),
        },
        'duplicateGroups': dup_groups,
        'semanticDuplicateGroups': sem_groups,
        'archiveAnalysis': archives,
        'scanErrors': errors,
        'assets': [{k: v for k, v in r.items() if not k.startswith('_')} for r in records],
    }
    return inv


def _path_matches_dir(members, dirpath, records):
    base = dirpath.resolve().as_posix().rstrip('/') + '/'
    relmap = {r['path'][len(base):]: r['sha256'] for r in records if r['path'].startswith(base)}
    names = [m['name'] for m in members if m.get('name')]
    if not names or not relmap:
        return None
    cands = [dirpath.name + '/', dirpath.stem + '/']
    strip = ''
    for c in cands:
        if names and all(n.startswith(c) for n in names):
            strip = c; break
    same = changed = only_arch = 0
    changed_sample = []
    only_sample = []
    archrel = {}
    for m in members:
        nm = m['name']
        nm2 = nm[len(strip):] if strip and nm.startswith(strip) else nm
        if nm2.endswith('/'): continue
        archrel[nm2] = m.get('sha256')
        if nm2 not in relmap:
            only_arch += 1
            if len(only_sample) < 15: only_sample.append(nm2)
        elif m.get('sha256') == relmap[nm2]:
            same += 1
        else:
            changed += 1
            if len(changed_sample) < 15: changed_sample.append(nm2)
    not_arch = [k for k in relmap if k not in archrel]
    return {
        'siblingDir': dirpath.resolve().as_posix(),
        'siblingFileCount': len(relmap),
        'samePathSameHash': same,
        'samePathDifferentHash': changed,
        'onlyInArchive': only_arch,
        'notInArchive': len(not_arch),
        'changedPathsSample': changed_sample,
        'onlyInArchiveSample': only_sample,
    }


def analyze_zip(r, records, inv_shas):
    p = Path(r['path'])
    out = {'path': r['path'], 'format': 'zip', 'sha256': r['sha256'], 'size': r['size'], 'mtime': r['mtime']}
    members = []
    encrypted = 0; read_errors = 0
    with zipfile.ZipFile(p) as z:
        infos = z.infolist()
        out['entryCount'] = len(infos)
        out['fileEntryCount'] = sum(1 for i in infos if not i.is_dir())
        out['directoryEntryCount'] = sum(1 for i in infos if i.is_dir())
        out['uncompressedBytes'] = sum(i.file_size for i in infos if not i.is_dir())
        for i in infos:
            if i.is_dir(): continue
            if i.flag_bits & 0x1:
                encrypted += 1; continue
            try:
                with z.open(i) as f:
                    h = hashlib.sha256(); n = 0
                    while True:
                        b = f.read(1024*1024)
                        if not b: break
                        h.update(b); n += len(b)
                members.append({'name': i.filename, 'size': n, 'sha256': h.hexdigest()})
            except Exception:
                read_errors += 1
        try:
            out['crcCheck'] = 'ok' if z.testzip() is None else 'failed'
        except Exception as e:
            out['crcCheck'] = 'error:' + type(e).__name__
    out['encryptedFileEntries'] = encrypted
    out['unreadableFileEntries'] = read_errors
    _finish_archive(out, members, r, records, inv_shas, p)
    return out


def analyze_7z(r, records, inv_shas):
    p = Path(r['path'])
    out = {'path': r['path'], 'format': '7z', 'sha256': r['sha256'], 'size': r['size'], 'mtime': r['mtime']}
    if str(SCRATCH / 'pydeps') not in sys.path:
        sys.path.insert(0, str(SCRATCH / 'pydeps'))
    import py7zr
    with py7zr.SevenZipFile(p, 'r') as z:
        infos = z.list()
        out['entryCount'] = len(infos)
        out['fileEntryCount'] = sum(1 for i in infos if not i.is_directory)
        out['directoryEntryCount'] = sum(1 for i in infos if i.is_directory)
        out['uncompressedBytes'] = sum(i.uncompressed for i in infos if not i.is_directory)
        out['encrypted'] = bool(z.needs_password())
        out['crcCheck'] = 'not_checked'
    if out.get('encrypted'):
        out['note'] = 'encrypted 7z: listing only, contents not read'
        return out
    cache_map = {'表单.7z': '7z_form', '自动化.7z': '7z_auto'}
    cache = SCRATCH / cache_map.get(p.name, '7z_' + r['sha256'][:12])
    if not cache.exists() or not any(cache.rglob('*')):
        cache.mkdir(parents=True, exist_ok=True)
        with py7zr.SevenZipFile(p, 'r') as z:
            z.extractall(path=cache)
    members = []
    for f in sorted(cache.rglob('*')):
        if f.is_file():
            rel = f.relative_to(cache).as_posix()
            members.append({'name': rel, 'size': f.stat().st_size, 'sha256': sha256_file(f)})
    out['extractedToScratchForHashing'] = cache.as_posix()
    _finish_archive(out, members, r, records, inv_shas, p)
    if p.name == '自动化.7z':
        cur = {x['_key']: x['sha256'] for x in records if x.get('sourceScope') == 'workspace'}
        arch = {m['name']: m['sha256'] for m in members}
        same = sum(1 for k in arch if k in cur and cur[k] == arch[k])
        changed = [k for k in arch if k in cur and cur[k] != arch[k]]
        only_arch = [k for k in arch if k not in cur]
        not_arch = [k for k in cur if k not in arch]
        out['comparisonWithCurrentWorkspace'] = {
            'currentWorkspaceFileCount': len(cur),
            'archiveFileCount': len(arch),
            'sameRelativePathSameHash': same,
            'sameRelativePathDifferentHash': len(changed),
            'onlyInArchive': len(only_arch),
            'onlyInCurrentWorkspace': len(not_arch),
            'changedPathsSample': sorted(changed)[:25],
            'onlyInArchiveSample': sorted(only_arch)[:25],
            'onlyInCurrentWorkspaceSample': sorted(not_arch)[:25],
            'interpretation': '自动化.7z is a snapshot; different hash on same path = changed after archive; onlyInArchive = not present at snapshot/current scan path; no content copied',
        }
    return out


def _finish_archive(out, members, r, records, inv_shas, p):
    hashes = [m['sha256'] for m in members]
    c = collections.Counter(hashes)
    out['membersHashed'] = len(members)
    out['uniqueMemberSha256'] = len(c)
    out['duplicateMemberFilesBeyondFirst'] = sum(v - 1 for v in c.values() if v > 1)
    out['memberHashesMatchingCurrentInventoryFiles'] = sum(1 for h in hashes if h in inv_shas)
    out['memberUniqueHashesMatchingInventory'] = len({h for h in hashes if h in inv_shas})
    out['membersBytes'] = sum(m['size'] for m in members)
    sibling = p.with_suffix('')
    if sibling.is_dir():
        cmp = _path_matches_dir(members, sibling, records)
        if cmp: out['comparisonWithSiblingDirectory'] = cmp
    out['note'] = out.get('note','') or '归档成员逐一计算 SHA-256 用于去重/对照；未把归档内容复制到通用交付'


def write_markdown(inv, outpath):
    s = inv['summary']
    L = []
    L.append('# v3 接管资产清单（人类可读摘要）')
    L.append('')
    L.append('- 生成时间：' + inv['generatedAt'])
    L.append('- 唯一可信入口：[ASSET_INVENTORY.json](./ASSET_INVENTORY.json)；本文件只是它的派生摘要，不独立维护计数。')
    L.append('- 生成器：migration-framework/tools/audit_assets.py；可重复运行：python migration-framework/tools/audit_assets.py')
    L.append('- 扫描边界：工作区旧证据目录/根文件（不含在制 migration-framework 自身）、D:/奥哲迁移 相关归档与目录、桌面 泛微/地址池 research/表单/相关根文件；只读。')
    L.append('')
    L.append('## 1. 总量')
    L.append('')
    L.append('| 指标 | 数值 |')
    L.append('| --- | ---: |')
    L.append('| 登记文件数 | %d |' % s['totalFiles'])
    L.append('| 总字节 | %d (%.2f MiB) |' % (s['totalBytes'], s['totalMiB']))
    L.append('| 不同 SHA-256 | %d |' % s['uniqueSha256'])
    L.append('| 字节级重复组（>1 份） | %d |' % s['exactDuplicateGroups'])
    L.append('| 位于重复组的文件数 | %d |' % s['filesInExactDuplicateGroups'])
    L.append('| 重复冗余份数（可去重份数） | %d |' % s['redundantFilesBeyondFirst'])
    L.append('| 重复冗余字节 | %d |' % s['redundantBytes'])
    L.append('| JSON 规范化后语义重复组 | %d |' % s['jsonSemanticDuplicateGroups'])
    L.append('| 已分析归档数（zip/7z） | %d |' % s['archivesAnalyzed'])
    L.append('| 哈希错误 | %d |' % s['hashErrors'])
    L.append('')
    L.append('> 重复组按原始字节 SHA-256 精确分组；JSON 另做 canonical（sorted keys/compact）比较，仅在不同原始字节但内容等价时记 JSON-NORM 组。重复不等于可删除：原始证据不可变，重复仅用于去重与溯源。')
    L.append('')
    L.append('## 2. 类别分布（category）')
    L.append('')
    L.append('| 类别 | 文件数 | 字节 |')
    L.append('| --- | ---: | ---: |')
    for c in CATEGORIES:
        v = s['byCategory'][c]
        L.append('| %s | %d | %d |' % (c, v['files'], v['bytes']))
    L.append('')
    L.append('## 3. 信任分级分布（trustLevel）')
    L.append('')
    L.append('| 级别 | 含义 | 文件数 |')
    L.append('| --- | --- | ---: |')
    for t, d in TRUST_LEVELS.items():
        L.append('| %s | %s | %d |' % (t, d, s['byTrustLevel'].get(t, 0)))
    L.append('')
    L.append('> category 表示资产用途/证据形态；trustLevel 表示证据可信层级；二者都不是平台验证状态。只有 Batch1 草稿保存回读/导出有范围受限的自动检查；published=false，无 import_verified、无 runtime_verified。')
    L.append('')
    L.append('## 4. 根桶分布')
    L.append('')
    L.append('| 根桶 | 文件数 | 字节 |')
    L.append('| --- | ---: | ---: |')
    for b, v in s['byRootBucket'].items():
        L.append('| %s | %d | %d |' % (b, v['files'], v['bytes']))
    L.append('')
    L.append('## 5. 重点资产指纹（用于复核）')
    L.append('')
    L.append('| 资产 | SHA-256 | 大小 | 说明 |')
    L.append('| --- | --- | ---: | --- |')
    wanted = [
        'cloudpivot-export/batch1-result/after-batch1.zip',
        'cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN.json',
        'cloudpivot-export/lab-automation/integration/BATCH_EXPERIMENT_MASTER_PLAN.json',
        'cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN_VALIDATION.json',
        'eteams-research/reports/baseline-verification.json',
        'eteams-research/FINAL_REPORT.md',
    ]
    by_abs = {a['path']: a for a in inv['assets']}
    for w in wanted:
        a = by_abs.get((WORKSPACE / w).as_posix())
        if a:
            L.append('| %s | %s | %d | %s |' % (w, a['sha256'], a['size'], a['notes'][:140].replace('|','/')))
    L.append('')
    L.append('- v2.2.5 源码包：见 migration-framework/legacy/v2.2.5/V2_2_5_FILE_MANIFEST.json 与 V2_2_5_TEST_RESULTS.json（zip SHA-256 c9b53333efb6abca2b0d9e6c64c746ac4a7c2612040bc5cd2091ae9f5bc1ecd8；57 文件）。')
    L.append('- D:/奥哲迁移/自动化.7z：见下节 archiveAnalysis。')
    L.append('')
    L.append('## 6. 归档对照（归档成员哈希只用于对照，不在通用交付复制内容）')
    L.append('')
    L.append('| 归档 | 格式 | 条目/文件 | 成员字节 | 成员哈希匹配清单(份) | 唯一成员哈希匹配 | 同路径同哈希 | 同路径不同哈希 | 仅归档有 | 仅目录有 | 加密/不可读 |')
    L.append('| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |')
    for a in inv['archiveAnalysis']:
        if 'error' in a:
            L.append('| %s | %s | - | - | - | - | - | - | - | - | %s |' % (a['path'].split('/')[-1], a.get('format'), a['error'][:80]))
            continue
        cmp = a.get('comparisonWithSiblingDirectory') or a.get('comparisonWithCurrentWorkspace') or {}
        same = cmp.get('samePathSameHash', cmp.get('sameRelativePathSameHash', '-'))
        diff = cmp.get('samePathDifferentHash', cmp.get('sameRelativePathDifferentHash', '-'))
        onlya = cmp.get('onlyInArchive', '-')
        onlyd = cmp.get('notInArchive', cmp.get('onlyInCurrentWorkspace', '-'))
        err = a.get('encryptedFileEntries', a.get('unreadableFileEntries', 0)) if a.get('format') == 'zip' else a.get('encrypted', False)
        L.append('| %s | %s | %s / %s | %s | %s | %s | %s | %s | %s | %s | %s |' % (
            a['path'], a.get('format'), a.get('entryCount','-'), a.get('fileEntryCount','-'), a.get('uncompressedBytes','-'),
            a.get('memberHashesMatchingCurrentInventoryFiles','-'), a.get('memberUniqueHashesMatchingInventory','-'), same, diff, onlya, onlyd, err))
    L.append('')
    for a in inv['archiveAnalysis']:
        if a['path'].endswith('自动化.7z') and 'comparisonWithCurrentWorkspace' in a:
            c = a['comparisonWithCurrentWorkspace']
            L.append('### 自动化.7z 快照差异')
            L.append('')
            L.append('- 归档成员文件 %d，当前工作区（不含 migration-framework）%d；同相对路径同哈希 %d，同路径不同哈希 %d，仅归档有 %d，仅当前有 %d。' % (c['archiveFileCount'], c['currentWorkspaceFileCount'], c['sameRelativePathSameHash'], c['sameRelativePathDifferentHash'], c['onlyInArchive'], c['onlyInCurrentWorkspace']))
            L.append('- 仅归档样例：' + ', '.join(c['onlyInArchiveSample'][:12]))
            L.append('- 仅当前样例：' + ', '.join(c['onlyInCurrentWorkspaceSample'][:12]))
            L.append('- 同路径哈希变化样例：' + ', '.join(c['changedPathsSample'][:12]))
            L.append('- 结论：该 7z 是历史快照，不能覆盖当前原始证据；仅作只读对照，不作为当前清单的替代入口。')
            L.append('')
    L.append('## 7. 最大重复组（Top 15）')
    L.append('')
    L.append('| 组 | 份数 | 字节/份 | 代表路径（首项） |')
    L.append('| --- | ---: | ---: | --- |')
    for g in sorted(inv['duplicateGroups'], key=lambda g: (-g['count'], -g['size']))[:15]:
        L.append('| %s | %d | %d | %s |' % (g['duplicateGroup'], g['count'], g['size'], g['paths'][0]))
    L.append('')
    L.append('完整逐文件记录（path, sha256, size, mtime, category, version, trustLevel, notes, duplicateGroup 等）见 [ASSET_INVENTORY.json](./ASSET_INVENTORY.json)。')
    L.append('')
    outpath.write_text('\n'.join(L), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser(description='v3 takeover asset inventory (read-only scan)')
    ap.add_argument('--json', default=str(RESEARCH / 'ASSET_INVENTORY.json'))
    ap.add_argument('--md', default=str(RESEARCH / 'ASSET_INVENTORY.md'))
    ap.add_argument('--quiet', action='store_true')
    args = ap.parse_args()
    inv = build_inventory()
    outj = Path(args.json); outj.parent.mkdir(parents=True, exist_ok=True)
    outj.write_text(json.dumps(inv, ensure_ascii=False, indent=1), encoding='utf-8')
    write_markdown(inv, Path(args.md))
    if not args.quiet:
        print(json.dumps(inv['summary'], ensure_ascii=False, indent=1)[:6000])
    return 0

if __name__ == '__main__':
    raise SystemExit(main())

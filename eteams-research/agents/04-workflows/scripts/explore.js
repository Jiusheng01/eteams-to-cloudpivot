// Exploratory aggregator: reads all 66 workflow exports and dumps structural facts.
const fs = require('fs');
const path = require('path');
const ROOT = 'C:/Users/imac/Desktop/泛微/eteams-workflow-export';
const OUT = path.join(__dirname, '_explore');
if (!fs.existsSync(OUT)) fs.mkdirSync(OUT, { recursive: true });

const list = JSON.parse(fs.readFileSync(path.join(ROOT, 'workflow-list.json'), 'utf8'));
const WFs = list.workflows.map(w => JSON.parse(fs.readFileSync(path.join(ROOT, w.detailFile), 'utf8')));
console.error('loaded', WFs.length);

function inc(m, k) { m[k] = (m[k] || 0) + 1; }
function samp(m, k, v, max = 3) { if (!m[k]) m[k] = []; if (m[k].length < max && !m[k].includes(v)) m[k].push(v); }
function typeOf(v) { return v === null ? 'null' : Array.isArray(v) ? 'array' : typeof v; }

const R = {};

// ---------- basic ----------
const basic = { baseSetKeys: {}, baseSetDataKeys: {}, baseSetItemDefs: {}, baseSetLayoutLabels: {}, versionsKeys: {}, judgeHasHistory: {}, refInfoKeys: {}, orgControl: {}, relateFormKeys: {}, errors: [] };
const baseSetItemDefs = {}; // item -> {itemType, options, values:{}, sample}
for (const w of WFs) {
  for (const k of Object.keys(w.basic)) {
    const r = w.basic[k];
    if (!r || !r.present) inc(basic.errors, 'missing:' + k);
    else if (!r.ok) inc(basic.errors, 'notok:' + k);
  }
  const bs = w.basic.baseSet && w.basic.baseSet.response && w.basic.baseSet.response.data;
  if (bs) {
    for (const k of Object.keys(bs)) inc(basic.baseSetKeys, k);
    for (const k of Object.keys(bs.data || {})) { inc(basic.baseSetDataKeys, k + ':' + typeOf(bs.data[k])); if (!Array.isArray(bs.data[k]) && typeof bs.data[k] !== 'object') samp(basic.baseSetDataKeys, 'VAL_' + k, JSON.stringify(bs.data[k]), 8); }
    for (const k of Object.keys(bs.items || {})) {
      const it = bs.items[k];
      baseSetItemDefs[k] = baseSetItemDefs[k] || { itemTypes: {}, options: null, visible: {}, disable: {}, required: {} };
      inc(baseSetItemDefs[k].itemTypes, it.itemType);
      if (it.options && !baseSetItemDefs[k].options) baseSetItemDefs[k].options = it.options.map(o => (typeof o === 'object' ? { id: o.id, content: o.content } : o));
      inc(baseSetItemDefs[k].visible, String(it.visible));
    }
    for (const row of (bs.layout || [])) for (const cell of row) { basic.baseSetLayoutLabels[cell.id] = cell.label + ' -> ' + (cell.items || []).join(','); }
  }
  const v = w.basic.versions && w.basic.versions.response && w.basic.versions.response.data;
  if (Array.isArray(v)) { for (const x of v) for (const k of Object.keys(x)) inc(basic.versionsKeys, k); } else inc(basic.versionsKeys, 'nonArray:' + typeOf(v));
  const j = w.basic.judgeHasHistory && w.basic.judgeHasHistory.response;
  samp(basic.judgeHasHistory, 'val', JSON.stringify(j && j.data), 5);
  const ri = w.basic.refInfo && w.basic.refInfo.response && w.basic.refInfo.response.data;
  if (ri) for (const k of Object.keys(ri)) inc(basic.refInfoKeys, k + ':' + JSON.stringify(ri[k]).slice(0, 20));
  const oc = w.basic.orgControl && w.basic.orgControl.response && w.basic.orgControl.response.data;
  if (oc) for (const k of Object.keys(oc)) samp(basic.orgControl, k, JSON.stringify(oc[k]), 5);
  const rf = w.basic.relateForm && w.basic.relateForm.response;
  samp(basic.relateFormKeys, 'code', JSON.stringify({ code: rf && rf.code, data: rf && rf.data, msg: rf && rf.msg }).slice(0, 120), 4);
}
basic.baseSetItemDefs = baseSetItemDefs;
R.basic = basic;

// ---------- nodeSet ----------
const nodeSet = { items: {}, dataKeysByNodeType: {}, groups: {}, layoutLabels: {}, customParams: {}, errorCounts: {} };
const nsItems = {};
for (const w of WFs) for (const n of w.nodes) {
  const r = n.config.nodeSet;
  if (!r || !r.ok || !r.response || !r.response.data) { inc(nodeSet.errorCounts, 'nodeSet:' + (r && r.ok)); continue; }
  const d = r.response.data;
  for (const [k, it] of Object.entries(d.items || {})) {
    nsItems[k] = nsItems[k] || { itemTypes: {}, options: null, nodeTypes: {}, values: {} };
    inc(nsItems[k].itemTypes, it.itemType);
    inc(nsItems[k].nodeTypes, String(n.nodeType));
    if (it.options && !nsItems[k].options) nsItems[k].options = it.options.map(o => (typeof o === 'object' ? { id: o.id, content: o.content } : o));
    const dv = d.data ? d.data[k] : undefined;
    if (dv !== undefined) {
      if (typeof dv === 'object' && dv !== null && !Array.isArray(dv)) { for (const kk of Object.keys(dv)) samp(nsItems[k].values, 'KEY:' + kk, JSON.stringify(dv[kk]).slice(0, 60), 6); }
      else if (Array.isArray(dv)) { samp(nsItems[k].values, 'ARRAY', JSON.stringify(dv).slice(0, 120), 4); }
      else samp(nsItems[k].values, 'VAL', JSON.stringify(dv), 12);
      if (nsItems[k].values && typeof dv === 'boolean') inc(nsItems[k].values, 'bool:' + dv);
    }
  }
  if (d.data) for (const k of Object.keys(d.data)) inc(nodeSet.dataKeysByNodeType, n.nodeType + '|' + k);
  for (const g of (d.groups || [])) inc(nodeSet.groups, g.id + ':' + g.title);
  for (const row of (d.layout || [])) for (const cell of row) nodeSet.layoutLabels[cell.id] = cell.label + ' -> ' + (cell.items || []).join(',');
  for (const k of Object.keys(d.customParameters || {})) samp(nodeSet.customParams, k, JSON.stringify(d.customParameters[k]), 4);
}
nodeSet.items = nsItems;
R.nodeSet = nodeSet;

// ---------- nodeMenu ----------
const menu = { dataKeys: {}, menutypes: {}, menuKeys: {}, errorCounts: {}, counts: {} };
for (const w of WFs) for (const n of w.nodes) {
  const r = n.config.nodeMenu;
  if (!r || !r.ok || !r.response || !r.response.data) { inc(menu.errorCounts, 'menu:' + (r && r.ok)); continue; }
  const d = r.response.data;
  for (const k of Object.keys(d)) inc(menu.dataKeys, k + ':' + typeOf(d[k]));
  const all = [];
  for (const key of ['moremenu', 'menu', 'defaultMenu', 'items', 'list']) if (Array.isArray(d[key])) all.push(...d[key].map(x => [key, x]));
  for (const [src, m] of all) {
    const mt = m.menutype || m.menuType || '?';
    inc(menu.menutypes, mt + '|' + (m.defaultName || ''));
    inc(menu.counts, src);
    for (const k of Object.keys(m)) inc(menu.menuKeys, k);
  }
  // other arrays
  for (const k of Object.keys(d)) if (Array.isArray(d[k]) && !['moremenu', 'menu', 'defaultMenu', 'items', 'list'].includes(k)) inc(menu.counts, 'OTHER:' + k);
}
R.menu = menu;

// ---------- nodeLayout ----------
const layout = { dataKeys: {}, itemDefs: {}, errorCounts: {}, vals: {} };
for (const w of WFs) for (const n of w.nodes) {
  const r = n.config.nodeLayout;
  if (!r || !r.ok || !r.response || !r.response.data) { inc(layout.errorCounts, 'layout:' + (r && r.ok)); continue; }
  const d = r.response.data;
  for (const k of Object.keys(d)) {
    const v = d[k];
    if (k === 'displayLayoutForm' || k === 'permission' || (v && typeof v === 'object' && !Array.isArray(v))) continue;
    inc(layout.dataKeys, k + ':' + typeOf(v));
    if (typeof v !== 'object' || v === null) samp(layout.vals, k, JSON.stringify(v), 8);
  }
  for (const [k, it] of Object.entries((d.displayLayoutForm && d.displayLayoutForm.items) || {})) {
    layout.itemDefs[k] = layout.itemDefs[k] || { itemTypes: {}, options: null };
    inc(layout.itemDefs[k].itemTypes, it.itemType || '?');
    if (it.options && !layout.itemDefs[k].options) layout.itemDefs[k].options = it.options.map(o => typeof o === 'object' ? { id: o.id, content: o.content } : o);
  }
}
R.layout = layout;

// ---------- nodeItems ----------
const nitems = { keys: {}, itemTypes: {}, errorCounts: {}, counts: {}, sampleItemKeys: {} };
for (const w of WFs) for (const n of w.nodes) {
  const r = n.config.nodeItems;
  if (!r || !r.ok || !r.response) { inc(nitems.errorCounts, 'nodeItems:' + (r && r.ok)); continue; }
  const d = r.response.data;
  if (Array.isArray(d)) { inc(nitems.counts, 'len:' + d.length); for (const it of d) { inc(nitems.itemTypes, it.itemType || '?'); for (const k of Object.keys(it)) inc(nitems.keys, k); } }
  else inc(nitems.counts, 'type:' + typeOf(d));
}
R.nodeItems = nitems;

// ---------- nodeLinks ----------
const nlinks = { topKeys: {}, rowKeys: {}, errorCounts: {}, counts: {} };
for (const w of WFs) for (const n of w.nodes) {
  const r = n.config.nodeLinks;
  if (!r || !r.ok || !r.response || !r.response.data) { inc(nlinks.errorCounts, 'nodeLinks:' + (r && r.ok)); continue; }
  const d = r.response.data;
  for (const k of Object.keys(d)) inc(nlinks.topKeys, k + ':' + typeOf(d[k]));
  if (Array.isArray(d.data)) { inc(nlinks.counts, 'rows:' + d.data.length); for (const row of d.data) for (const k of Object.keys(row)) inc(nlinks.rowKeys, k); }
}
R.nodeLinks = nlinks;

// ---------- nodeFlowFields ----------
const nff = { fieldTypes: {}, keys: {}, errorCounts: {}, counts: {} };
for (const w of WFs) for (const n of w.nodes) {
  const r = n.config.nodeFlowFields;
  if (!r || !r.ok || !r.response || !Array.isArray(r.response.data)) { inc(nff.errorCounts, 'nff:' + (r && r.ok)); continue; }
  inc(nff.counts, 'len:' + r.response.data.length);
  for (const f of r.response.data) { inc(nff.fieldTypes, f.fieldType); for (const k of Object.keys(f)) inc(nff.keys, k); }
}
R.nodeFlowFields = nff;

// ---------- fieldPermission ----------
const fp = { keys: {}, errorCounts: {}, counts: {}, initKeys: {}, boolCombos: {}, dataKeyTypes: {} };
for (const w of WFs) for (const n of w.nodes) {
  const r = n.fieldPermission;
  if (!r || !r.present || !r.ok || !r.response || !r.response.data) { inc(fp.errorCounts, 'fp:' + JSON.stringify({ p: r && r.present, ok: r && r.ok })); continue; }
  inc(fp.counts, 'ok');
  const d = r.response.data;
  for (const k of Object.keys(d)) { inc(fp.keys, k); if (Array.isArray(d[k])) { const ln = d[k].length; inc(fp.dataKeyTypes, k + ':len=' + ln); } else inc(fp.dataKeyTypes, k + ':' + typeOf(d[k])); }
  for (const row of (d.initPermissionDetails || [])) {
    for (const k of Object.keys(row)) inc(fp.initKeys, k);
    inc(fp.boolCombos, `R=${row.fieldRead} W=${row.fieldWrite} del=${row.delete} req=${row.required} dis=${row.disableEdit}`);
  }
}
R.fieldPermission = fp;

// ---------- links ----------
const lk = { rawKeys: {}, linkSetKeys: {}, linkSetDataKeys: {}, linkMoreKeys: {}, condSetKeys: {}, condListKeys: {}, errorCounts: {}, condRowKeys: {}, defaults: {} };
for (const w of WFs) for (const l of w.links) {
  for (const k of Object.keys(l.raw || {})) inc(lk.rawKeys, k);
  for (const k of ['isDefault', 'isReject', 'hasCondition', 'hasAddAction']) samp(lk.defaults, k, String(l.raw[k]), 4);
  const cfg = l.config || {};
  for (const key of ['linkSet', 'linkMore', 'conditionSet', 'conditionList']) {
    const r = cfg[key];
    if (!r || !r.present || !r.ok || !r.response) { inc(lk.errorCounts, key + ':' + JSON.stringify({ p: r && r.present, ok: r && r.ok, code: r && r.response && r.response.code })); continue; }
    const d = r.response.data;
    if (key === 'linkSet') { for (const k of Object.keys(d)) inc(lk.linkSetKeys, k); for (const k of Object.keys(d.data || {})) inc(lk.linkSetDataKeys, k + ':' + JSON.stringify(d.data[k]).slice(0, 30)); }
    if (key === 'linkMore') { for (const k of Object.keys(d)) inc(lk.linkMoreKeys, k); }
    if (key === 'conditionSet' && d) { for (const k of Object.keys(d)) inc(lk.condSetKeys, k + ':' + typeOf(d[k])); samp(lk.defaults, 'condSet.relation', String(d.relation), 4); }
    if (key === 'conditionList' && d) { for (const k of Object.keys(d)) inc(lk.condListKeys, k); for (const row of (d.data || [])) for (const k of Object.keys(row)) inc(lk.condRowKeys, k); }
  }
}
R.links = lk;

// ---------- operator rules ----------
const op = { ruleKeys: {}, groupTypes: {}, bigTypes: {}, groupTypeIds: {}, ruleCount: 0, detailTypes: {}, keysSeen: {}, errors: 0, extraKeys: {} };
for (const w of WFs) for (const n of w.nodes) for (const g of (n.operatorGroups || [])) {
  const r = g.detail;
  if (!r || !r.ok || !r.response || !Array.isArray(r.response.data)) { op.errors++; continue; }
  for (const row of r.response.data) {
    op.ruleCount++;
    for (const k of Object.keys(row)) inc(op.ruleKeys, k);
    inc(op.groupTypes, `${row.groupType}|${row.groupTypeId}|big=${row.bigTypeId}`);
    inc(op.bigTypes, String(row.bigTypeId));
    // nested structures
    for (const k of ['hrmBrowserDataDtos', 'hrmOperators', 'condition', 'levelObj', 'coOperator', 'excludeSet', 'coOperatorDto', 'extendData', 'customSql', 'customActionName']) {
      const v = row[k];
      if (v !== undefined && v !== null && v !== '' && !(Array.isArray(v) && v.length === 0)) {
        samp(op.keysSeen, k, JSON.stringify(v).slice(0, 100), 8);
      }
    }
  }
}
R.operator = op;

fs.writeFileSync(path.join(OUT, '_agg.json'), JSON.stringify(R, null, 1));
console.log('done');

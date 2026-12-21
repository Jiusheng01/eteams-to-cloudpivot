/*
 * 泛微 eteams 审批流程只读批量采集器（浏览器端）
 * ------------------------------------------------------------------
 * 设计原则：
 *  - 仅在已登录的 eteams 页面上下文中运行，复用浏览器现有会话（不读取/不导出 Cookie、Token）。
 *  - 只调用只读接口（GET 与查询类 POST），绝不调用 save/update/delete/publish 类接口。
 *  - 每一步原始响应都原样写入本地采集服务（127.0.0.1:8766），不做删改，便于复核。
 *  - 每个流程写入 <root>/<workflowId>/ 目录，带 _meta.json 与 _structure.json；可断点续跑。
 *  - 支持通过 window.__eteamsWfExporter 注入，用 start([{id,name},...]) 异步批量执行。
 */
(function (global) {
  'use strict';

  var DEFAULTS = {
    sink: 'http://127.0.0.1:8766', // 本地采集服务
    root: 'batch',                 // 写入 raw/batch 下
    timeout: 20000,                // 单请求超时(ms)
    gap: 0                         // 请求间隔(ms)，默认 0 避免后台标签页定时器节流
  };

  function sleep(ms) {
    return new Promise(function (r) { setTimeout(r, ms); });
  }
  function enc(o) {
    return Object.keys(o).map(function (k) {
      return encodeURIComponent(k) + '=' + encodeURIComponent(o[k] == null ? '' : o[k]);
    }).join('&');
  }
  function safe(s) {
    return String(s == null ? '' : s).replace(/[^0-9A-Za-z_\-]/g, '_');
  }
  function now() { return new Date().toISOString(); }

  function make(opts) {
    var cfg = Object.assign({}, DEFAULTS, opts || {});
    var sink = String(cfg.sink).replace(/\/+$/, '');
    var origin = global.location.origin;

    var state = {
      running: false, total: 0, done: [], failed: [], skipped: [],
      current: null, phase: 'idle', startedAt: null, finishedAt: null, updatedAt: null
    };

    async function saveFile(rel, text) {
      if (cfg.storage) return cfg.storage.save(rel, text);
      var url = sink + '/save?name=' + encodeURIComponent(cfg.root + '/' + rel);
      var last = '';
      for (var i = 0; i < 3; i++) {
        try {
          var r = await global.fetch(url, {
            method: 'POST', headers: { 'Content-Type': 'text/plain' }, body: text
          });
          if (r.ok) return true;
          last = 'HTTP ' + r.status;
        } catch (e) { last = String(e && e.message || e); }
        await sleep(200);
      }
      throw new Error('sink save failed (' + last + '): ' + rel);
    }

    async function readFile(rel) {
      if (cfg.storage) return cfg.storage.read(rel);
      try {
        var r = await global.fetch(sink + '/get?path=' + encodeURIComponent(cfg.root + '/' + rel), { cache: 'no-store' });
        if (r.ok) return await r.text();
      } catch (e) { }
      return null;
    }

    async function request(method, path, body, kind) {
      var last = null;
      for (var attempt = 0; attempt < 2; attempt++) {
        var ctrl = new AbortController();
        var timer = setTimeout(function () { ctrl.abort(); }, cfg.timeout);
        try {
          var init = { method: method, credentials: 'same-origin', signal: ctrl.signal, headers: {} };
          if (body !== undefined && body !== null) {
            if (kind === 'form') {
              init.headers['Content-Type'] = 'application/x-www-form-urlencoded; charset=UTF-8';
              init.body = body;
            } else {
              init.headers['Content-Type'] = 'application/json;charset=UTF-8';
              init.body = JSON.stringify(body);
            }
          }
          var r = await global.fetch(origin + path, init);
          var t = await r.text();
          clearTimeout(timer);
          return { ok: r.ok, status: r.status, text: t };
        } catch (e) {
          clearTimeout(timer);
          last = e;
          await sleep(250);
        }
      }
      return { ok: false, status: 0, text: '', error: String(last && last.message || last) };
    }

    async function processWorkflow(item) {
      var id = String(item.id);
      var name = item.name || '';
      var existing = await readFile(id + '/_meta.json');
      if (existing) {
        try {
          var old = JSON.parse(existing);
          if (old && old.status === 'complete') { state.skipped.push(id); return; }
        } catch (e) { }
      }

      var t0 = Date.now();
      var errors = [];
      var warnings = [];
      var files = [];

      function configId(value, field) {
        if (cfg.validateResponses && typeof value === 'number' && !Number.isSafeInteger(value)) {
          warnings.push(field + ': unsafe numeric ID');
          return '';
        }
        return value ? String(value) : '';
      }

      async function call(tag, method, path, body, kind) {
        var r = await request(method, path, body, kind);
        var text = r.text || JSON.stringify({ __collector_error: r.error || ('HTTP ' + r.status), __status: r.status });
        await saveFile(id + '/' + tag + '.json', text);
        files.push(tag + '.json');
        if (!r.ok) errors.push({ tag: tag, status: r.status, error: r.error || '' });
        else if (cfg.validateResponses) {
          var value = jparse({ text: text });
          if (!value || value.fail === true || value.status === false || value.data?.exception ||
              (typeof value.code === 'number' && value.code !== 200)) {
            errors.push({ tag: tag, status: r.status, error: 'invalid or failed API response' });
          }
        }
        if (cfg.gap > 0) await sleep(cfg.gap);
        return { ok: r.ok, status: r.status, text: text };
      }
      function jparse(res) {
        try {
          var j = JSON.parse(res.text);
          return j && typeof j === 'object' ? j : null;
        } catch (e) { return null; }
      }

      // 1) 流程图 XML（节点、连线、条件键、模板等）
      var xmlRes = await call('xml', 'POST', '/api/bs/workflow/pathdef/chart/getXml',
        enc({ workflowId: id, keepTitle: 'undefined', showType: '0' }), 'form');
      var xmlJson = jparse(xmlRes);
      var xmlText = xmlJson && xmlJson.data && xmlJson.data.xml ? xmlJson.data.xml : '';
      var nodes = [], links = [];
      if (xmlText) {
        try {
          var doc = new DOMParser().parseFromString(xmlText, 'text/xml');
          var cells = doc.getElementsByTagName('mxCell');
          for (var i = 0; i < cells.length; i++) {
            var el = cells[i];
            var attrs = {};
            for (var a = 0; a < el.attributes.length; a++) {
              attrs[el.attributes[a].name] = el.attributes[a].value;
            }
            if (attrs.edge === '1') {
              links.push({
                linkId: attrs.linkId || '',
                linkName: attrs.value || attrs.linkNameInputValue || '',
                source: String(attrs.source || '').replace(/^node_/, ''),
                target: String(attrs.target || '').replace(/^node_/, ''),
                hasCondition: attrs.hasCondition === '1',
                isDefault: attrs.isDefault === '1',
                isReject: attrs.isReject === '1',
                orderId: attrs.orderId || '',
                conditionKey: attrs.linkConditionInfo || '',
                raw: attrs
              });
            } else if (attrs.vertex === '1' && attrs.nodeId) {
              nodes.push({
                nodeId: attrs.nodeId,
                nodeName: attrs.value || '',
                nodeType: String(attrs.nodeType == null ? '' : attrs.nodeType),
                nodeAttribute: String(attrs.nodeAttribute || attrs.nodeAttriBute || ''),
                operatorNameStr: attrs.operatorNameStr || '',
                hasAddAction: attrs.hasAddAction === '1',
                raw: attrs
              });
            }
          }
        } catch (e) {
          warnings.push('xml parse failed: ' + String(e && e.message || e));
        }
      } else {
        warnings.push('xml missing in getXml response');
      }
      if (cfg.validateResponses && !nodes.length) {
        errors.push({ tag: 'xml', status: xmlRes.status, error: 'no workflow nodes in chart response' });
      }

      await saveFile(id + '/_structure.json', JSON.stringify({
        workflowId: id, workflowName: name, parsedAt: now(), nodes: nodes, links: links
      }, null, 2));
      files.push('_structure.json');

      // 2) 流程基础设置 / 版本 / 引用 / 权限控制 / 关联表单
      await call('baseSet', 'GET', '/api/bs/workflow/pathdef/baseSet/getEditForm?belongType=1&workflowId=' + encodeURIComponent(id));
      await call('versions', 'GET', '/api/bs/workflow/pathdef/quickBuild/getAllVersionInfo?workflowId=' + encodeURIComponent(id));
      await call('judgeHistory', 'GET', '/api/bs/workflow/pathdef/baseSet/judgeHasHistory?' + enc({ workflowId: id, includeAllVersion: 'true' }));
      await call('refInfo', 'GET', '/api/bs/workflow/pathdef/publicFlow/workflowRefInfo?workflowId=' + encodeURIComponent(id));
      await call('orgControl', 'GET', '/api/bs/workflow/pathdef/orgControl/getConfig?workflowId=' + encodeURIComponent(id));
      await call('relateForm', 'GET', '/api/bs/workflow/pathdef/baseSet/getRelateForm?workflowId=' + encodeURIComponent(id));

      // 3) 逐节点配置
      for (var ni = 0; ni < nodes.length; ni++) {
        var n = nodes[ni];
        var nid = String(n.nodeId);
        var nf = safe(nid);

        var nsRes = await call('nodeSet_' + nf, 'GET', '/api/bs/workflow/pathdef/nodeBase/getNodeSetForm?' + enc({
          workflowId: id, nodeId: nid, nodeType: n.nodeType || '', nodeAttr: n.nodeAttribute || '', nodeName: n.nodeName || ''
        }));
        var nsJson = jparse(nsRes);
        var nsData = nsJson && nsJson.data ? (nsJson.data.data || nsJson.data) : null;

        await call('nodeMenu_' + nf, 'GET', '/api/bs/workflow/pathdef/nodeMenu/getWfpNodeMenuInfo?' + enc({
          workflowId: id, nodeId: nid, isMobile: 'false'
        }));
        await call('nodeLayout_' + nf, 'GET', '/api/bs/workflow/pathdef/nodeLayout/getDisplayLayoutForm?' + enc({
          workflowId: id, nodeId: nid
        }));
        await call('nodeItems_' + nf, 'GET', '/api/bs/workflow/pathdef/nodeOperator/getNodeItems?' + enc({
          workflowId: id, nodeId: nid
        }));
        await call('nodeLinks_' + nf, 'GET', '/api/bs/workflow/pathdef/nodeLink/getWfpNodeLinkTable?' + enc({
          workflowId: id, nodeId: nid
        }));
        await call('nodeFlowFields_' + nf, 'GET', '/api/bs/workflow/pathdef/nodeOperator/getFlowFields?' + enc({
          workflowId: id, nodeId: nid, type: '1'
        }));

        // 节点字段权限（derived from node set form）
        var fp = nsData && nsData.fieldPermission ? nsData.fieldPermission : null;
        var permissionId = configId(fp && fp.permissionid, 'node ' + nid + ' permissionid');
        var permissionFormId = configId(fp && fp.formid, 'node ' + nid + ' formid');
        if (permissionId && (permissionFormId || !cfg.validateResponses)) {
          await call('fieldPerm_' + nf, 'GET', '/api/workflow/core/bridgeform/getFieldPermissionViewDataById?' + enc({
            workflowId: id, formId: permissionFormId || id, permissionId: permissionId, nodeFormRelateId: nid
          }));
        } else if (permissionId) {
          warnings.push('node ' + nid + ': fieldPermission.formid absent or invalid');
        } else if (n.nodeType !== '0' && n.nodeType !== '3') {
          warnings.push('node ' + nid + ': fieldPermission.permissionid absent');
        }

        // 审批人操作组：合并节点表单 operator 列表与 getGroupList 返回
        var gids = {};
        if (nsData && Array.isArray(nsData.operator)) {
          nsData.operator.forEach(function (o) {
            var gid = configId(o && o.id, 'node ' + nid + ' operator group');
            if (gid) gids[gid] = true;
          });
        }
        var glRes = await call('opGroups_' + nf, 'GET', '/api/bs/workflow/pathdef/nodeOperator/getGroupList?' + enc({
          workflowId: id, nodeId: nid
        }));
        var glJson = jparse(glRes);
        if (glJson && Array.isArray(glJson.data)) {
          glJson.data.forEach(function (g) {
            var gid = configId(g && g.id, 'node ' + nid + ' group list');
            if (gid) gids[gid] = true;
          });
        }
        var gidList = Object.keys(gids);
        for (var gi = 0; gi < gidList.length; gi++) {
          var gid = gidList[gi];
          await call('opGroup_' + nf + '_' + safe(gid), 'GET', '/api/bs/workflow/pathdef/nodeOperator/getOperatorGroupList?' + enc({
            workflowId: id, nodeId: nid, paramGroupId: gid, sourceType: '1', refWorkflowId: ''
          }));
        }
      }

      // 4) 逐连线配置 + 出口条件
      for (var li = 0; li < links.length; li++) {
        var lk = links[li];
        var lid = String(lk.linkId || '');
        if (!lid) {
          if (cfg.validateResponses) warnings.push('chart link missing linkId');
          continue;
        }
        var lf = safe(lid);

        var lsRes = await call('linkSet_' + lf, 'GET', '/api/bs/workflow/pathdef/nodeLink/getLinkSetForm?' + enc({
          workflowId: id, linkId: lid
        }));
        await call('linkMore_' + lf, 'GET', '/api/bs/workflow/pathdef/nodeLink/getLinkMoreSetForm?' + enc({
          workflowId: id, linkId: lid
        }));

        var lsJson = jparse(lsRes);
        var lsData = lsJson && lsJson.data ? (lsJson.data.data || lsJson.data) : null;
        var ck = '';
        if (lsData && lsData.conditionKey && lsData.conditionKey.conditionKey) {
          ck = configId(lsData.conditionKey.conditionKey, 'link ' + lid + ' conditionKey');
        }
        if (!ck && lk.conditionKey) ck = String(lk.conditionKey);
        if (!ck && xmlJson && xmlJson.data && xmlJson.data.linkCondition && xmlJson.data.linkCondition[lid]) {
          ck = configId(xmlJson.data.linkCondition[lid].conditionKey, 'link ' + lid + ' chart conditionKey');
        }
        if (cfg.validateResponses && lk.hasCondition && (!ck || ck === '0')) {
          warnings.push('conditional link ' + lid + ': conditionKey absent');
        }

        if (ck && ck !== '0') {
          var cname = (item.name || '') + ' ' + (lk.linkName || '出口');
          var csBody = {
            source: 2, sourceId: lid, workflowId: id, conditionName: cname,
            needFormfield: true, readOnly: false
          };
          var csRes = await call('condSet_' + lf, 'POST', '/api/workflow/pathdef/rule/condition/getConditionSet', csBody);
          var csJson = jparse(csRes);
          var csData = csJson && csJson.data ? csJson.data : null;
          var mapId = csData && csData.mapBaseId ? csData.mapBaseId : ck;
          if (cfg.validateResponses && !configId(mapId, 'link ' + lid + ' mapBaseId')) continue;
          var rel = csData && csData.relation != null ? csData.relation : 2;
          await call('condList_' + lf, 'POST', '/api/workflow/pathdef/rule/condition/getConditionList',
            Object.assign({}, csBody, { mapBaseId: mapId, conditionKey: ck, relation: rel }));
        }
      }

      var meta = {
        workflowId: id,
        workflowName: name,
        status: errors.length ? 'partial' : 'complete',
        startedAt: t0 ? new Date(t0).toISOString() : now(),
        finishedAt: now(),
        elapsedMs: Date.now() - t0,
        counts: {
          nodes: nodes.length,
          links: links.length,
          files: files.length,
          errors: errors.length,
          warnings: warnings.length
        },
        errors: errors,
        warnings: warnings,
        files: files
      };
      await saveFile(id + '/_meta.json', JSON.stringify(meta, null, 2));
      if (errors.length) state.failed.push({ id: id, name: name, errors: errors.length });
      else state.done.push(id);
    }

    async function saveProgress() {
      state.updatedAt = now();
      await saveFile('_progress.json', JSON.stringify(state, null, 2));
    }

    async function runLoop(items) {
      await saveProgress();
      for (var i = 0; i < items.length; i++) {
        var item = items[i];
        state.current = { id: String(item.id), name: item.name || '' };
        state.phase = 'workflow';
        try {
          await processWorkflow(item);
        } catch (e) {
          var msg = String(e && e.message || e);
          state.failed.push({ id: String(item.id), name: item.name || '', error: msg });
          try {
            await saveFile(String(item.id) + '/_meta.json', JSON.stringify({
              workflowId: String(item.id), workflowName: item.name || '',
              status: 'error', error: msg, finishedAt: now()
            }, null, 2));
          } catch (e2) { }
        }
        await saveProgress();
      }
      state.current = null;
      state.phase = 'finished';
      state.running = false;
      state.finishedAt = now();
      await saveProgress();
    }

    async function start(items) {
      if (state.running) return { started: false, error: 'already running', state: state };
      state = {
        running: true, total: items.length, done: [], failed: [], skipped: [],
        current: null, phase: 'starting', startedAt: now(), finishedAt: null, updatedAt: now()
      };
      runLoop(items).catch(async function (e) {
        state.running = false;
        state.error = String(e && e.message || e);
        state.finishedAt = now();
        try { await saveProgress(); } catch (e2) { }
      });
      return { started: true, total: items.length };
    }

    async function runOne(id, name) {
      state.current = { id: String(id), name: name || '' };
      await processWorkflow({ id: id, name: name || '' });
      await saveProgress();
      return state;
    }

    return {
      start: start,
      runOne: runOne,
      state: function () { return state; },
      config: cfg
    };
  }

  global.__eteamsWfExporter = { make: make };
})(window);

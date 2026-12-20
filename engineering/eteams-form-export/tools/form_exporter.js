/*
 * 泛微 eteams 全量表单配置只读批量采集器（浏览器端）
 * ------------------------------------------------------------------
 * 在已登录的 weapp.eteams.cn 页面内运行，复用同源登录态，不读取/不导出 Cookie、Token。
 * 仅调用只读查询接口（POST/GET 查询类），绝不调用 save/update/delete/publish 类接口。
 * 所有原始响应原样写入本地 sink（127.0.0.1:8767），支持断点续跑、重试、并发控制与完整性元数据。
 */
(function (global) {
  'use strict';

  var DEFAULTS = {
    sink: 'http://127.0.0.1:8767',
    concurrency: 3,
    timeout: 30000,
    gap: 20,
    retries: 3
  };

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  function now() { return new Date().toISOString(); }
  function safe(s) { return String(s == null ? '' : s).replace(/[^0-9A-Za-z_\-]/g, '_'); }
  function jparse(t) { try { var j = JSON.parse(t); return j && typeof j === 'object' ? j : null; } catch (e) { return null; } }

  function collectTemplateIds(root, out) {
    out = out || {};
    (function walk(n) {
      if (!n || typeof n !== 'object') return;
      if (Array.isArray(n)) { n.forEach(walk); return; }
      Object.keys(n).forEach(function (k) {
        var v = n[k];
        if ((k === 'templateId' || k === 'dataTemplateId') && v != null && v !== '' && v !== '0') {
          var s = String(v);
          if (/^\d+$/.test(s)) out[s] = true;
        }
        if (v && typeof v === 'object') walk(v);
      });
    })(root);
    return Object.keys(out);
  }

  function make(opts) {
    var cfg = Object.assign({}, DEFAULTS, opts || {});
    var sink = String(cfg.sink).replace(/\/+$/, '');
    var origin = global.location.origin;
    var state = {
      running: false, phase: 'idle', total: 0, done: [], failed: [], skipped: [],
      current: [], startedAt: null, updatedAt: null, finishedAt: null, error: null
    };
    var dictDone = {};

    async function save(rel, text) {
      var url = sink + '/save?name=' + encodeURIComponent(rel);
      var last = '';
      for (var i = 0; i < 3; i++) {
        try {
          var r = await global.fetch(url, { method: 'POST', headers: { 'Content-Type': 'text/plain' }, body: text });
          if (r.ok) return true;
          last = 'HTTP ' + r.status;
        } catch (e) { last = String(e && e.message || e); }
        await sleep(250);
      }
      throw new Error('sink save failed (' + last + '): ' + rel);
    }
    async function read(rel) {
      try {
        var r = await global.fetch(sink + '/get?path=' + encodeURIComponent(rel), { cache: 'no-store' });
        if (r.ok) return await r.text();
      } catch (e) { }
      return null;
    }
    async function log(line) {
      try {
        await global.fetch(sink + '/append?name=' + encodeURIComponent('logs/collection.log'), {
          method: 'POST', headers: { 'Content-Type': 'text/plain' }, body: '[' + now() + '] ' + line
        });
      } catch (e) { }
    }

    async function request(method, path, body, kind) {
      var last = null;
      for (var attempt = 0; attempt < cfg.retries; attempt++) {
        var ctrl = new AbortController();
        var timer = setTimeout(function () { ctrl.abort(); }, cfg.timeout);
        try {
          var init = { method: method, credentials: 'same-origin', signal: ctrl.signal, headers: {} };
          if (body !== undefined && body !== null) {
            if (kind === 'form') {
              init.headers['Content-Type'] = 'application/x-www-form-urlencoded;charset=UTF-8';
              init.body = new URLSearchParams(body).toString();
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
          await sleep(300 * (attempt + 1));
        }
      }
      return { ok: false, status: 0, text: '', error: String(last && last.message || last) };
    }

    async function callForm(meta, dir, file, method, path, body, kind) {
      var r = await request(method, path, body, kind);
      var text = r.text || JSON.stringify({ __collector_error: r.error || ('HTTP ' + r.status), __status: r.status });
      await save(dir + '/' + file, text);
      var rec = {
        file: file, method: method, path: path,
        body: body === undefined ? null : body,
        status: r.status, ok: !!r.ok, bytes: text.length
      };
      meta.requests.push(rec);
      meta.files.push(file);
      if (!r.ok) {
        var errMsg = r.error || ('HTTP ' + r.status);
        var j = jparse(text);
        if (j && j.msg) errMsg += ' | ' + j.msg;
        meta.errors.push({ file: file, path: path, status: r.status, error: errMsg });
      } else {
        var jj = jparse(text);
        if (jj && jj.code !== undefined && jj.code !== 200 && jj.status === false) {
          meta.warnings.push({ file: file, path: path, code: jj.code, msg: jj.msg || '' });
        }
      }
      if (cfg.gap > 0) await sleep(cfg.gap);
      return { ok: r.ok, status: r.status, text: text, json: jparse(text) };
    }

    function isEnvelopeOk(j) {
      return !!(j && j.code === 200 && j.status === true);
    }

    async function collectDictionaries(module, apiModule) {
      if (dictDone[module]) return;
      dictDone[module] = true;
      var ddir = 'dictionaries/' + module;
      var meta = { requests: [], files: [], errors: [], warnings: [] };
      await callForm(meta, ddir, 'formComponent.json', 'POST', '/api/form/local/formComponent', { needLayoutComponent: true }, 'json');
      await callForm(meta, ddir, 'allFields.json', 'POST', '/api/' + apiModule + '/form/field/manage/list/all/fields', { customParam: { needAllComponents: true }, module: 'form' }, 'json');
      await callForm(meta, ddir, 'businessSystemFields.json', 'POST', '/api/' + apiModule + '/business/listBusinessField', { module: module, browserParam: { module: module }, scenario: 'FORM_FIELD_QB_CODE' }, 'json');
      await callForm(meta, ddir, 'designerComponentList.json', 'GET', '/api/ebuilder/coms/component/list?pageId=&module=' + encodeURIComponent(module === 'workflow' ? 'WORKFLOW' : 'FORMDATAREPORT') + '&returnCompTmpl=1', undefined, 'json');
      await save('dictionaries/' + module + '/_meta.json', JSON.stringify(meta, null, 2));
      await log('dictionaries ' + module + ' done, errors=' + meta.errors.length);
    }

    async function collectTemplates(meta, dir, templateIds, module) {
      for (var i = 0; i < templateIds.length; i++) {
        var tid = templateIds[i];
        var base = 'templates/' + tid + '.';
        var r1 = await callForm(meta, dir, base + 'queryDataSourcesByTemplateId.json', 'POST', '/api/form/datasources/queryDataSourcesByTemplateId/' + tid, { templateId: tid }, 'json');
        if (!r1.ok || !isEnvelopeOk(r1.json)) {
          // fallback to legacy template API only when new API did not return a valid payload
          await callForm(meta, dir, base + 'queryDataTemplateById.json', 'POST', '/api/form/datasources/queryDataTemplateById', { templateId: tid }, 'json');
        }
        await callForm(meta, dir, base + 'queryDateDetailsByDetails.json', 'POST', '/api/formdatareport/biaoge/queryDateDetailsByDetails', { templateId: tid, detailsLevel: '1' }, 'json');
      }
    }

    async function processForm(item) {
      var module = item.module;
      var apiModule = module === 'workflow' ? 'workflow/core' : 'formdatareport';
      var id = String(item.id);
      var dir = 'forms/' + module + '/' + id;
      var existing = await read(dir + '/_meta.json');
      if (existing) {
        var old = jparse(existing);
        if (old && old.status === 'complete') {
          state.skipped.push(module + '/' + id);
          return;
        }
      }
      var t0 = Date.now();
      var meta = {
        formId: id, formName: item.name || '', module: module, apiModule: apiModule,
        designer: null, layoutMultiId: null,
        status: 'running', startedAt: now(), finishedAt: null, elapsedMs: 0,
        requests: [], files: [], errors: [], warnings: [], stats: {}
      };

      // 1) form detail
      var detail = await callForm(meta, dir, 'detail.json', 'POST', '/api/' + apiModule + '/form/formmanage/getForm', { module: module, form: { id: id } }, 'json');

      // 2) authoritative designer type
      var chk = await callForm(meta, dir, 'checkNewForm.json', 'POST', '/api/' + apiModule + '/form/core/checkNewForm', { formId: id, module: module }, 'json');
      var newForm = !!(chk.json && chk.json.data && chk.json.data.newForm === true);
      meta.designer = newForm ? 'new' : 'old';

      var layoutMultiId = '';
      if (module === 'workflow') {
        var init = { wfSymbol: 'workflow', type: 'edit', module: 'workflow', layoutMultiId: '', entrance: '', workflowId: '', listType: '', formId: id, fixedStartNode: '', otherParams: { needStartNodeLayoutId: true } };
        var base = await callForm(meta, dir, 'baseInfo.json', 'POST', '/api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner', init, 'json');
        if (base.json && base.json.data) {
          layoutMultiId = base.json.data.defaultLayoutId || '';
          if (base.json.data.newDesigner !== undefined && base.json.data.newDesigner !== newForm) {
            meta.warnings.push({ kind: 'designer_flag_mismatch', baseInfo: base.json.data.newDesigner, checkNewForm: newForm });
          }
        }
      }
      meta.layoutMultiId = layoutMultiId || null;

      var templateIds = [];
      if (newForm) {
        var layoutPath, payload;
        if (module === 'workflow') {
          var cp = { wfSymbol: 'workflow', type: 'edit', module: 'workflow', layoutMultiId: layoutMultiId || '', entrance: '', workflowId: '', listType: '', formId: id, fixedStartNode: '', isDefault: true };
          payload = { formId: id, module: 'workflow', layoutId: '', layoutMultiId: layoutMultiId || '', customParam: cp, designerParam: { onlyLayout: false, convert: false }, form: { id: id } };
          layoutPath = '/api/workflow/core/form/builder/getFormLayout?formId=' + encodeURIComponent(id);
        } else {
          payload = { formId: id, module: 'biaoge', layoutId: '', customParam: { module: 'biaoge', formId: id, isDefault: true }, designerParam: { onlyLayout: false, convert: false }, form: { id: id } };
          layoutPath = '/api/formdatareport/form/builder/getFormLayout?formId=' + encodeURIComponent(id);
        }
        var layout = await callForm(meta, dir, 'layout.json', 'POST', layoutPath, payload, 'json');
        var ld = layout.json && layout.json.data;
        if (!ld || !ld.formLayout) {
          meta.errors.push({ file: 'layout.json', error: 'missing data.formLayout' });
        } else {
          if (String(ld.form && ld.form.id) !== id) meta.errors.push({ file: 'layout.json', error: 'form id mismatch: ' + (ld.form && ld.form.id) });
          var lmid = (ld.formLayoutMultiple && ld.formLayoutMultiple.id) || (ld.formLayout && ld.formLayout.multipleLayoutId) || '';
          if (!meta.layoutMultiId) meta.layoutMultiId = lmid || null;
          templateIds = collectTemplateIds(ld.formLayout);
        }
      } else {
        var previewParams = { formId: id, module: module };
        if (module === 'workflow' && layoutMultiId) previewParams.layoutMultiId = layoutMultiId;
        var preview = await callForm(meta, dir, 'preview.json', 'POST', '/api/' + apiModule + '/form/old/findPreviewFrom', previewParams, 'form');
        var pd = preview.json && (preview.json.data || preview.json);
        if (!pd || !pd.formLayout || !pd.formLayout.layoutDetail) {
          meta.errors.push({ file: 'preview.json', error: 'missing formLayout.layoutDetail' });
        } else {
          if (!meta.layoutMultiId) meta.layoutMultiId = pd.formLayout.multipleLayoutId || null;
          var detailObj = null;
          try { detailObj = JSON.parse(pd.formLayout.layoutDetail); } catch (e) {
            meta.errors.push({ file: 'preview.json', error: 'layoutDetail parse failed: ' + String(e && e.message || e) });
          }
          templateIds = collectTemplateIds(detailObj || {});
        }
        await callForm(meta, dir, 'fields.json', 'POST', '/api/' + apiModule + '/form/old/findFieldLayoutList', { formId: id, module: module }, 'json');
      }

      // 3) referenced data source templates
      meta.stats.templateCount = templateIds.length;
      if (templateIds.length) {
        await collectTemplates(meta, dir, templateIds, module);
        meta.stats.templateIds = templateIds;
      }

      meta.finishedAt = now();
      meta.elapsedMs = Date.now() - t0;
      meta.status = meta.errors.length ? 'partial' : 'complete';
      await save(dir + '/_meta.json', JSON.stringify(meta, null, 2));
      if (meta.errors.length) state.failed.push({ key: module + '/' + id, name: item.name || '', errors: meta.errors.length });
      else state.done.push(module + '/' + id);
    }

    async function saveProgress() {
      state.updatedAt = now();
      await save('_progress.json', JSON.stringify(state, null, 2));
    }

    async function runCatalog() {
      var meta = { requests: [], files: [], errors: [], warnings: [] };
      // workflow
      for (var p = 1; p <= 4; p++) {
        await callForm(meta, 'catalog', 'workflow_page_p' + p + '_size20.json', 'POST', '/api/workflow/core/form/formmanage/getFormPage',
          { pageNo: p, pageSize: 20, module: 'workflow', formSearchEntity: { isDelete: 0, orderData: '', moduleType: 'WORKFLOW', menuCode: '', permissionSetCode: '' } }, 'json');
      }
      await callForm(meta, 'catalog', 'workflow_forms_all.json', 'POST', '/api/workflow/core/form/formmanage/getFormPage',
        { pageNo: 1, pageSize: 200, module: 'workflow', formSearchEntity: {} }, 'json');
      await callForm(meta, 'catalog', 'workflow_forms_deleted.json', 'POST', '/api/workflow/core/form/formmanage/getFormPage',
        { pageNo: 1, pageSize: 200, module: 'workflow', formSearchEntity: { isDelete: 1, orderData: '', moduleType: 'WORKFLOW', menuCode: '', permissionSetCode: '' } }, 'json');
      await callForm(meta, 'catalog', 'workflow_form_categories.json', 'POST', '/api/workflow/core/form/formmanage/getFormCategories', { module: 'workflow' }, 'json');
      // biaoge
      for (var q = 1; q <= 5; q++) {
        await callForm(meta, 'catalog', 'biaoge_page_p' + q + '_size20.json', 'POST', '/api/formdatareport/form/formmanage/getFormPage',
          { pageNo: q, pageSize: 20, module: 'biaoge', formSearchEntity: { isDelete: 0, orderData: '', moduleType: 'BIAOGE', menuCode: '', permissionSetCode: '' } }, 'json');
      }
      await callForm(meta, 'catalog', 'biaoge_forms_all.json', 'POST', '/api/formdatareport/form/formmanage/getFormPage',
        { pageNo: 1, pageSize: 200, module: 'biaoge', formSearchEntity: {} }, 'json');
      await callForm(meta, 'catalog', 'biaoge_forms_deleted.json', 'POST', '/api/formdatareport/form/formmanage/getFormPage',
        { pageNo: 1, pageSize: 200, module: 'biaoge', formSearchEntity: { isDelete: 1, orderData: '', moduleType: 'BIAOGE', menuCode: '', permissionSetCode: '' } }, 'json');
      await callForm(meta, 'catalog', 'biaoge_form_categories.json', 'POST', '/api/formdatareport/form/formmanage/getFormCategories', { module: 'biaoge' }, 'json');
      await save('catalog/_catalog_meta.json', JSON.stringify(meta, null, 2));
      await log('catalog done, errors=' + meta.errors.length);
    }

    async function start() {
      if (state.running) return { started: false, error: 'already running' };
      state = { running: true, phase: 'catalog', total: 0, done: [], failed: [], skipped: [], current: [], startedAt: now(), updatedAt: now(), finishedAt: null, error: null };
      (async function () {
        try {
          await runCatalog();
          // build work list from saved catalog
          var wfText = await read('catalog/workflow_forms_all.json');
          var bgText = await read('catalog/biaoge_forms_all.json');
          var wf = jparse(wfText), bg = jparse(bgText);
          var items = [];
          ((wf && wf.data && wf.data.pageDatas && wf.data.pageDatas.result) || []).forEach(function (x) {
            items.push({ id: String(x.id), name: x.name, module: 'workflow', deleted: !!x.delete });
          });
          ((bg && bg.data && bg.data.pageDatas && bg.data.pageDatas.result) || []).forEach(function (x) {
            items.push({ id: String(x.id), name: x.name, module: 'biaoge', deleted: !!x.delete });
          });
          state.total = items.length;
          state.phase = 'collecting';
          await log('work list built: ' + items.length + ' forms');
          await saveProgress();
          await collectDictionaries('workflow', 'workflow/core');
          await collectDictionaries('biaoge', 'formdatareport');

          var idx = 0;
          async function worker() {
            while (idx < items.length) {
              var my = idx++;
              var item = items[my];
              var key = item.module + '/' + item.id;
              state.current.push(key);
              try {
                await processForm(item);
              } catch (e) {
                var msg = String(e && e.message || e);
                state.failed.push({ key: key, name: item.name || '', error: msg });
                try {
                  await save('forms/' + item.module + '/' + item.id + '/_meta.json', JSON.stringify({
                    formId: item.id, formName: item.name, module: item.module, status: 'error', error: msg, finishedAt: now()
                  }, null, 2));
                } catch (e2) { }
                await log('ERROR ' + key + ' ' + msg);
              }
              state.current = state.current.filter(function (k) { return k !== key; });
              if (state.done.length + state.failed.length + state.skipped.length >= 1 && ((state.done.length + state.failed.length + state.skipped.length) % 5 === 0)) {
                await log('progress ' + (state.done.length + state.failed.length + state.skipped.length) + '/' + items.length + ' done=' + state.done.length + ' skipped=' + state.skipped.length + ' failed=' + state.failed.length);
              }
              await saveProgress();
            }
          }
          var workers = [];
          for (var w = 0; w < Math.max(1, cfg.concurrency); w++) workers.push(worker());
          await Promise.all(workers);
          state.phase = 'finished';
          state.running = false;
          state.finishedAt = now();
          await saveProgress();
          await log('finished: total=' + state.total + ' done=' + state.done.length + ' skipped=' + state.skipped.length + ' failed=' + state.failed.length);
        } catch (e) {
          state.running = false;
          state.error = String(e && e.message || e);
          state.phase = 'error';
          state.finishedAt = now();
          try { await saveProgress(); } catch (e2) { }
          try { await log('FATAL ' + state.error); } catch (e3) { }
        }
      })();
      return { started: true, config: cfg };
    }

    return {
      start: start,
      state: function () { return state; },
      config: cfg
    };
  }

  global.__eteamsFormExporter = { make: make };
})(window);

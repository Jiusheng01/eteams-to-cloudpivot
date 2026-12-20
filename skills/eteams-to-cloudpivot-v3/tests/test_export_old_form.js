const vm=require('node:vm'), assert=require('node:assert/strict'), fs=require('node:fs');
const source=fs.readFileSync(__dirname+'/../scripts/export_old_form.js','utf8');
async function test(module,{cancel=false,mismatch=false,includeLayout=false,defaultMode='unsupported'}={}) {
 const origin='https://weapp.eteams.cn',formId='1000000000000000001',layoutId='1000000000000000002',versionId='1000000000000000003',templateId='1000000000000000004';
 const apiModule=module==='workflow'?'workflow/core':'formdatareport';
 const iframe=origin+'/formapp/freeform/edit/'+formId+'/'+module+'?apiModule='+apiModule+((module==='workflow'||includeLayout)?'&layoutMultiId='+layoutId:'');
 const href=module==='workflow'?origin+'/sp/workflow/formdesigner?formId='+formId:origin+'/sp/formreport/designer/business/'+formId;
 let blob,downloaded,prompts=0;const calls=[],alerts=[];
 const needsDiscovery=module==='biaoge'&&!includeLayout;
 class TestURL extends URL { static createObjectURL(b){blob=b;return 'blob:mock'} static revokeObjectURL(){} }
 await vm.runInNewContext(source,{
 URL:TestURL,URLSearchParams,Blob,location:{origin,href},
 document:{querySelector:()=>({getAttribute:()=>iframe,contentWindow:{location:{href:iframe}}}),createElement:()=>({click(){downloaded=this.download},remove(){}}),body:{appendChild(){}}},
 prompt:()=>{prompts++;return cancel?null:layoutId},alert:s=>alerts.push(s),setTimeout:()=>{},
 fetch:async(url,opts)=>{
 calls.push(url);let data;
 if(url.endsWith('/findPreviewFrom')){
 assert.equal(url,origin+'/api/'+apiModule+'/form/old/findPreviewFrom');assert.equal(opts.body.get('formId'),formId);assert.equal(opts.body.get('module'),module);
 const isDiscovery=!opts.body.has('layoutMultiId');
 if(isDiscovery&&defaultMode==='unsupported')return {ok:false,status:400};
 if(!isDiscovery)assert.equal(opts.body.get('layoutMultiId'),layoutId);
 const returnedId=mismatch&&!isDiscovery?'123':layoutId;
 data={formId,form:{id:formId,module,name:'测试'},formLayout:{id:versionId,formId,name:'测试',multipleLayoutId:returnedId,layoutDetail:JSON.stringify({templateId}),formLayoutMultiple:{id:returnedId,form:{id:formId},isDefault:!(isDiscovery&&defaultMode==='nondefault'),terminalType:'PC',versionId}}};
 }else if(url.endsWith('/findFieldLayoutList')){
 assert.equal(url,origin+'/api/'+apiModule+'/form/old/findFieldLayoutList');assert.deepEqual(JSON.parse(opts.body),{formId,module});data={formId,fieldLayoutList:[]};
 }else if(url.endsWith('/queryDataTemplateById'))data={templateId,formDataTemplate:{dropDownLevel:'1'}};
 else if(url.endsWith('/queryDateDetailsByDetails'))data={templateId,templateDetailsList:[]};
 else throw Error('Unexpected endpoint '+url);
 return {ok:true,text:async()=>JSON.stringify(data)};
 }});
 const fallback=needsDiscovery&&defaultMode!=='default';
 assert.equal(prompts,fallback?1:0);
 if(cancel){assert.equal(calls.length,1);assert.equal(blob,undefined);return}
 if(mismatch){assert.match(alerts[0],/不一致/);assert.equal(blob,undefined);return}
 assert.equal(calls.length,4+(fallback?1:0));assert.equal(downloaded,'测试_老版表单配置.json');
 const result=JSON.parse(await blob.text());
 assert.equal(result.module,module);assert.equal(result.formId,formId);assert.equal(result.layoutMultiId,layoutId);assert.equal(result.activeLayoutId,versionId);assert.equal(result.issues.length,0);assert.equal(Object.keys(result.templates)[0],templateId);
 assert.equal(result.layoutIdSource,needsDiscovery?(fallback?'manual_observed_request':'server_default_layout'):'iframe_url');
}
(async()=>{await test('workflow');await test('biaoge');await test('biaoge',{includeLayout:true});await test('biaoge',{cancel:true});await test('biaoge',{mismatch:true});await test('biaoge',{defaultMode:'default'});await test('biaoge',{defaultMode:'nondefault'});console.log('7 offline mock cases passed')})().catch(e=>{console.error(e);process.exitCode=1});

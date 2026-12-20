const vm=require('node:vm'),fs=require('fs'),assert=require('node:assert/strict'),path=require('node:path');
const source=fs.readFileSync(__dirname+'/../scripts/export_old_form.js','utf8');
const wrapData=data=>JSON.stringify({code:200,status:true,data,fail:false});
const formId="1000000000000000001",pageId="1000000000000000002",mid="1000000000000000003";
const data={form:{id:formId,module:"biaoge",name:"测试"},formLayoutMultiple:{id:mid,isDefault:true,terminalType:"PC"},formLayout:{id:pageId,multipleLayoutId:mid,
pageLayouts:[{pageId,module:"FORMDATAREPORT",terminalType:"PC",comps:[{config:{templateId:"1000000000000000011"}},{config:{templateId:"1000000000000000012"}}]}]}};
const layout=wrapData(data);
const raw=n=>wrapData(n===7?{data:[]}:[]);
const origin='https://weapp.eteams.cn',href=origin+'/sp/formreport/designer/business/'+formId;
const wrap=data=>JSON.stringify({code:200,status:true,data,fail:false});
async function test(mode='normal') {
 let blob,download;const calls=[],alerts=[],ids=[];
 class TestURL extends URL{static createObjectURL(b){blob=b;return 'blob:mock'}static revokeObjectURL(){}}
 await vm.runInNewContext(source,{
 URL:TestURL,URLSearchParams,Blob,location:{origin,href},document:{querySelector:()=>null,body:{appendChild(){}},createElement:()=>({click(){download=this.download},remove(){}})},alert:x=>alerts.push(x),setTimeout:()=>{},
 fetch:async(url,o)=>{
 const u=new URL(url),b=o.body?JSON.parse(o.body):null;calls.push(u.pathname);let r;
 if(u.pathname.endsWith('/getFormLayout')){
 assert.equal(u.pathname,'/api/formdatareport/form/builder/getFormLayout');assert.equal(u.searchParams.get('formId'),formId);
 assert.deepEqual(b,{formId,module:'biaoge',layoutId:'',customParam:{},designerParam:{onlyLayout:false,convert:false},form:{id:formId}});
 r=mode==='wrong_module'?wrap({...data,form:{...data.form,module:'workflow'}}):mode==='nondefault'?wrap({...data,formLayoutMultiple:{...data.formLayoutMultiple,isDefault:false}}):layout;
 }else if(u.pathname.includes('/queryDataSourcesByTemplateId/')){
 const id=u.pathname.split('/').pop();assert.equal(b.templateId,id);ids.push(id);
 r=JSON.stringify({formDataTemplate:{id,dropDownLevel:'1',hasRelate:false,detailsList:[{templateId:id,name:'测试',valueKey:'1',hasSubs:false}]}});
 }else if(u.pathname.endsWith('/formComponent')){assert.deepEqual(b,{needLayoutComponent:true});r=raw(7)}
 else if(u.pathname.endsWith('/component/list')){assert.equal(o.method,'GET');assert.equal(u.searchParams.get('module'),'FORMDATAREPORT');assert.equal(u.searchParams.get('pageId'),data.formLayout.id);r=wrap([])}
 else if(u.pathname.endsWith('/all/fields')){assert.deepEqual(b,{customParam:{needAllComponents:true},module:'form'});r=raw(6)}
 else if(u.pathname.endsWith('/listBusinessField')){assert.equal(u.pathname,'/api/formdatareport/business/listBusinessField');assert.deepEqual(b,{module:'biaoge',browserParam:{module:'biaoge'},scenario:'FORM_FIELD_QB_CODE'});r=wrap([{name:'上报id',valueKey:'reportId'}])}
 else throw Error('unexpected '+url);
 return {ok:true,text:async()=>r};
 }});
 if(mode!=='normal'){assert.equal(blob,undefined);assert.equal(calls.length,1);assert.match(alerts[0],/导出停止/);return}
 assert.equal(calls.length,7);assert.equal(ids.length,2);const result=JSON.parse(await blob.text());assert.equal(result.module,'biaoge');assert.equal(result.exportSchemaVersion,6);assert.equal(result.componentCount,2);assert.equal(result.baseInfo,null);assert.equal(result.layout,layout);assert.equal(result.layoutIdSource,'business_server_default_layout');assert.equal(result.issues.length,0);assert.match(download,/_新版表单配置.json$/);
}
(async()=>{await test();await test('wrong_module');await test('nondefault');console.log('3 business mock cases passed')})().catch(e=>{console.error(e);process.exitCode=1});

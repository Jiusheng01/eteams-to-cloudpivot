const vm=require('node:vm'),fs=require('fs'),assert=require('node:assert/strict'),path=require('path');
const source=fs.readFileSync(__dirname+'/../scripts/export_old_form.js','utf8');
const wrapData=data=>JSON.stringify({code:200,status:true,data,fail:false});
const formId="1000000000000000001",workflowId="1000000000000000002",layoutMultiId="1000000000000000003",pageId="1000000000000000004";
const data={form:{id:formId,module:"workflow",name:"测试",describe:"测试"},formLayoutMultiple:{id:layoutMultiId,isDefault:true},
 formLayout:{id:pageId,multipleLayoutId:layoutMultiId,pageLayouts:[{pageId,module:"WORKFLOW",comps:[{config:{templateId:"1000000000000000011"}},{config:{templateId:"1000000000000000012"}},{config:{templateId:"1000000000000000011"}}]}]}};
const layoutRaw=wrapData(data);
const read=n=>wrapData(n===7?{data:[]}:[]);
const origin='https://weapp.eteams.cn';
const href=origin+'/sp/workflow/formdesigner?wfSymbol=workflow&type=edit&module=workflow&wfSdkModule=workflow&formId='+formId+'&workflowId='+workflowId+'&entrance=wfpath&isDefault=true&fixedStartNode=1';
const templateIds=['1000000000000000011','1000000000000000012'];
const wrap=data=>JSON.stringify({code:200,status:true,data,fail:false});
const init={workflowName:data.form.name,workflowDesc:data.form.describe,workflowType:'-1',workflowTypeName:'其它',fieldFilterConfig:{'111':['FlowPageSysFieldReqName']},defaultLayoutId:layoutMultiId,dynamicDefaultLayout:false,defaultLayout:true,newDesigner:true,sysFieldNewMode:true,subcompanySupport:false};
async function test({mode='normal',hrefOverride=href}={}) {
let blob,downloaded;const calls=[],alerts=[],queried=[];
class TestURL extends URL {static createObjectURL(x){blob=x;return 'blob:mock'}static revokeObjectURL(){}}
await vm.runInNewContext(source,{
URL:TestURL,URLSearchParams,Blob,location:{origin,href:hrefOverride},
document:{querySelector:()=>null,body:{appendChild(){}},createElement:()=>({click(){downloaded=this.download},remove(){}})},
alert:x=>alerts.push(x),setTimeout:()=>{},
fetch:async(url,opts)=>{
 let raw; const u=new URL(url);const body=opts.body?JSON.parse(opts.body):null;calls.push([u.pathname,opts.method]);
 if(u.pathname.endsWith('getBaseInfoForFormDesigner')){
 assert.deepEqual(body,{wfSymbol:'workflow',type:'edit',module:'workflow',layoutMultiId:'',entrance:'wfpath',workflowId,listType:'',formId,fixedStartNode:'1',otherParams:{needStartNodeLayoutId:true}});
 raw=wrap({...init,...(mode==='old'?{newDesigner:false}:mode==='dynamic'?{dynamicDefaultLayout:true}:{})});
 }else if(u.pathname.endsWith('getFormLayout')){
 assert.equal(u.searchParams.get('formId'),formId);assert.equal(body.layoutMultiId,layoutMultiId);assert.equal(body.formId,formId);assert.equal(body.customParam.workflowId,workflowId);assert.equal(body.customParam.isDefault,true);assert.deepEqual(body.customParam.fieldFilterConfig,init.fieldFilterConfig);
 raw=mode==='wrong_form'?wrap({...data,form:{...data.form,id:'123'}}):layoutRaw;
 }else if(u.pathname.includes('queryDataSourcesByTemplateId/')){
 const id=u.pathname.split('/').pop();assert.equal(body.templateId,id);queried.push(id);
 if(mode==='template_fail'&&id===templateIds[0])return {ok:false,status:400};
 raw=JSON.stringify({formDataTemplate:{id,dropDownLevel:'1',hasRelate:false,detailsList:[{templateId:id,id:'1',valueKey:'1',name:'mock',hasSubs:false}]}});
 }else if(u.pathname.endsWith('/formComponent')){assert.deepEqual(body,{needLayoutComponent:true});raw=read(7)}
 else if(u.pathname.endsWith('/component/list')){assert.equal(opts.method,'GET');assert.equal(u.searchParams.get('pageId'),pageId);assert.equal(u.searchParams.get('module'),'WORKFLOW');raw=read(5)}
 else if(u.pathname.endsWith('/all/fields')){assert.deepEqual(body,{customParam:{needAllComponents:true},module:'form'});raw=read(6)}
 else if(u.pathname.endsWith('/listBusinessField')){assert.deepEqual(body,{module:'workflow',browserParam:{module:'workflow'},scenario:'FORM_FIELD_QB_CODE'});raw=wrap([{name:'流程ID',valueKey:'REQUEST_ID'}])}
 else throw Error('unexpected '+url);
 return {ok:true,text:async()=>raw};
}});
 if(['old','dynamic','wrong_form','unknown'].includes(mode)){assert.equal(blob,undefined);assert.match(alerts[0],/导出停止/);return;}
 assert.equal(calls.length,8);assert.deepEqual(queried.sort(),templateIds.sort());
 const b=JSON.parse(await blob.text());assert.equal(b.source,'eteams-new-form');assert.equal(b.componentCount,3);assert.equal(b.layout,layoutRaw);assert.equal(b.formId,formId);assert.equal(b.activeLayoutId,pageId);assert.equal(Object.keys(b.dictionaries).length,4);
 assert.equal(Object.keys(b.templates).length,mode==='template_fail'?1:2);assert.equal(b.issues.length,mode==='template_fail'?1:0);assert.match(downloaded,/_新版表单配置.json$/); 
}
(async()=>{await test();await test({mode:'template_fail'});await test({mode:'old'});await test({mode:'dynamic'});await test({mode:'wrong_form'});await test({mode:'unknown',hrefOverride:origin+'/sp/unknown'});console.log('6 new mock cases passed')})().catch(e=>{console.error(e);process.exitCode=1});

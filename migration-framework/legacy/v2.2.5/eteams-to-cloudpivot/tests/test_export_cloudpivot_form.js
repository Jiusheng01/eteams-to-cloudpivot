const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../scripts/export_cloudpivot_form.js'),'utf8');
const registry=JSON.parse(fs.readFileSync(path.join(__dirname,'../schemas/cloudpivot-control-schema-8.6.51.json'),'utf8'));
async function run(mode){
 let blob,alerts=[],name;
 class TestURL extends URL {static createObjectURL(b){blob=b;return 'blob:test'}static revokeObjectURL(){}}
 const s='demo',controls={f:{key:'f',type:1,options:{span:24}}},layout=[['f']];
 const sheet={code:s,schemaCode:s,name:'demo',draftAttributesJson:JSON.stringify(controls),draftViewJson:JSON.stringify(layout)};
 const root={$options:{name:'root'},$children:[],$store:{state:{Apps:{models:[{id:'demo-id',code:s,appCode:s,type:'BizModel'}]},['app/'+s+'/form-design/'+s+'/data-item']:{items:[{code:'f',schemaCode:s,type:0,isSystem:false}]}}}};
 const d={$parent:root,$options:{name:'form-design'},$store:root.$store,$children:[],$data:{formData:sheet,formDataBeta:sheet,controls,layout,isLoading:mode==='loading'}};
 const p={$options:{name:'control-panel'},$parent:d,$children:[],$data:{groups:[{name:'基础',type:'base',controls:[{name:'单行文本',type:1,dataItemType:0}]}]}};
 root.$children=[d];d.$children=[p];
 vm.runInNewContext(code,{URL:TestURL,Blob,location:{origin:'https://cloudpivot.example.invalid',hash:'#/apps/model/demo/demo/form-design/demo'},
 document:{querySelector:()=>({__vue__:root}),querySelectorAll:()=>[],body:{appendChild(){}},createElement:()=>({click(){name=this.download},remove(){}})},
 alert:v=>alerts.push(v),console:{info(){}},setTimeout:()=>{},fetch:()=>{throw Error('network not allowed')}});
 if(mode==='loading'){assert.equal(blob,undefined);assert.match(alerts[0],/导出停止/);return}
 const b=JSON.parse(await blob.text());assert.deepEqual(b.controlSchemas,registry);assert.equal(b.summary.defaultOptionsCount,51);
 assert.equal(b.controlDefaults['1'].options.maxLength,200);assert.equal(b.summary.fieldCount,1);
 assert.equal(b.summary.modelFound,true);assert.match(name,/_V3\.1\.json$/);
}
(async()=>{await run('normal');await run('loading');console.log('2 CloudPivot exporter tests passed')})().catch(e=>{console.error(e);process.exitCode=1});

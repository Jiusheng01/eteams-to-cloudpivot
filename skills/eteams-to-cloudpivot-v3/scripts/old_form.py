"""Inspect eteams old-form API bundles; never treat an old DataTable as external WEF SubTable."""
import argparse
import json
from pathlib import Path
from collections import Counter
from migration_rules import mapping_info

ALIASES = {
    'Text':'Text','TextArea':'TextArea','Select':'Select','RadioBox':'RadioBox','CheckBox':'CheckBox',
    'Number':'Number','NumberComponent':'Number','Money':'Number','DateComponent':'Date','Date':'Date',
    'Time':'Time','TimeComponent':'Time','FileComponent':'File','Image':'Image','Phone':'Phone','Mobile':'Phone','SignatureComponent':'Sign',
    'Employee':'Employee','Department':'Department','FormComponent':'FormData','Sign':'Sign',
    'Paragraph':'Paragraph','DivideLine':'DivideLine',
}
# Only observed aliases are confirmed on an old sample. Other known WEF types
# remain candidates until an old export proves their semantics.
OBSERVED = {'Text','TextArea','Select','Money','DateComponent','FileComponent','Employee','FormComponent'}

def obj(raw):
    return json.loads(raw) if isinstance(raw,str) else raw

def flag(raw):
    if raw is True or raw == 'true': return True
    if raw is False or raw == 'false': return False
    return None

def ident(raw):
    if isinstance(raw,bool) or not isinstance(raw,(str,int)): raise ValueError('无效 ID')
    return str(raw)

def inspect_old(bundle):
    if bundle.get('source') != 'eteams-old-form': raise ValueError('不是老版配置导出包')
    preview, fields = obj(bundle['preview']),obj(bundle['fields'])
    fid=ident(bundle['formId']); form=preview['formLayout']
    if ident(preview['formId']) != fid or ident(fields['formId']) != fid or ident(form['multipleLayoutId']) != ident(bundle['layoutMultiId']):
        raise ValueError('表单或布局 ID 不一致')
    lid=ident(form['id'])
    root=obj(form['layoutDetail'])
    issues=list(bundle.get('issues',[]))
    records={}; other_layout_records=[]
    if 'activeLayoutId' in bundle and ident(bundle['activeLayoutId']) != lid:
        raise ValueError('导出记录的当前布局版本 ID 不一致')
    for r in fields['fieldLayoutList']:
        if ident(r['layoutId']) != lid:
            other_layout_records.append({'fieldId':ident(r['fieldId']),'layoutId':ident(r['layoutId'])})
            continue
        k=ident(r['fieldId'])
        if k in records: raise ValueError('字段列表 ID 重复: '+k)
        records[k]=r
    seen=set(); mapped=[]; counts=Counter(); templates=bundle.get('templates',{})
    def pending(kind, **extra): issues.append({'kind':kind, **extra})
    def verify(n, fieldid, record_type, parent_record):
        if fieldid in seen: raise ValueError('布局字段 ID 重复: '+fieldid)
        seen.add(fieldid)
        r=records.get(fieldid)
        if r is None:
            pending('field_record_missing',fieldId=fieldid); return None
        if ident(r['layoutId']) != lid or r['fieldType'] != record_type or ident(r['parentId']) != parent_record or obj(r['layoutDetail']) != n:
            pending('field_record_mismatch',fieldId=fieldid)
        return ident(r['id'])
    def choices(n, fieldid):
        tid=n.get('templateId')
        if tid:
            try:
                t=templates[str(tid)]
                d=obj(t['definition']); raw=obj(t['details'])
                if str(d['templateId'])!=str(tid) or str(raw['templateId'])!=str(tid):
                    raise ValueError('模板ID不符')
                rows=raw['templateDetailsList']
                if any(str(x['templateId'])!=str(tid) for x in rows):
                    raise ValueError('选项模板ID不符')
                if str(d['formDataTemplate'].get('dropDownLevel'))!='1' or any(flag(x.get('hasSubs')) for x in rows):
                    pending('multilevel_options_unverified',fieldId=fieldid,templateId=tid)
                rows=[x for x in rows if flag(x.get('isDelete')) is not True and flag(x.get('archive')) is not True]
                return [{'label':x['name'],'value':ident(x['valueKey']),'default':flag(x.get('defOption')),
                         'order':x.get('order')} for x in sorted(rows,key=lambda x:int(x['order']))]
            except (KeyError,TypeError,ValueError):
                pending('missing_or_invalid_template',fieldId=fieldid,templateId=tid); return []
        out=[]
        for x in n.get('options',[]):
            v=x.get('valueKey') or x.get('selectionId')
            if v is None:
                pending('option_value_missing',fieldId=fieldid,label=x.get('name')); continue
            out.append({'label':x['name'],'value':ident(v),'default':flag(x.get('defOption')),'order':x.get('order')})
        return out
    def visit(n,parent_record,path):
        typ=n.get('componentKey'); counts[typ]+=1
        children=n.get('layoutDetail',[])
        if not isinstance(children,list): raise ValueError('layoutDetail 必须为数组')
        item={'sourceType':typ,'title':n.get('title'),'path':path}
        if n.get('jsCode'): pending('custom_code_excluded',path=path)
        if typ=='ColumnPanel':
            size=int(n['size'])
            item.update(kind='column_panel',declaredColumns=size,children=[visit(x,parent_record,path+[i]) for i,x in enumerate(children)])
            if size>1:
                if len(children)==size and all(x.get('componentKey')=='ColumnPanel' for x in children):
                    item['spanCandidate']=[(i+1)*24//size-i*24//size for i in range(size)]
                else: pending('column_count_unverified',path=path)
            return item
        if typ=='DataTable':
            subid=ident(n['subFormId']); rec=verify(n,subid,'subform',parent_record)
            item.update(kind='editable_detail_table_candidate',fieldId=subid,target={'formControlType':201,'propertyType':'CHILD_TABLE'},
                        defaultRows=n.get('defaultRows'),columnWidths=n.get('thArray'),
                        required=flag(n.get('required')),children=[visit(x,rec,path+[i]) for i,x in enumerate(children)])
            pending('editable_detail_table_target_unverified',fieldId=subid,detail='不能套用 WEF 外部只读子表生成规则')
            return item
        if children:
            pending('unknown_layout_structure',path=path,sourceType=typ)
            item.update(kind='unknown_layout',children=[visit(x,parent_record,path+[i]) for i,x in enumerate(children)])
            return item
        if typ == 'Paragraph' and not n.get('fieldId'):
            pending('display_only_no_id', path=path)
            item.update(kind='field', fieldId=None, normalizedType=typ, candidateCode=None)
            return item
        if 'fieldId' not in n: raise ValueError(f'缺少字段 ID，控件 {typ} 路径 {path}')
        fieldid=ident(n['fieldId'])
        record_type = {'Paragraph':'panel','DividingLine':'panel','SubTableControl':'panel','DateInterval':'complex'}.get(typ,'field')
        verify(n,fieldid,record_type,parent_record)
        norm=ALIASES.get(typ,typ); c={'type':norm}
        if typ in ('Employee','Department','FormComponent'):
            single=flag(n.get('isSingle'))
            if typ in ('Employee','Department'):
                # In the legacy organisation picker the checkbox labelled
                # 是否单选 uses isUnique. It is not a uniqueness constraint.
                legacy=flag(n.get('isUnique'))
                if single is None:
                    single=legacy
                elif legacy is not None and single != legacy:
                    raise ValueError('人员或部门选择模式冲突: '+fieldid)
            if single is not None: c['isSingle']=single
            else: pending('old_selection_mode_unverified',fieldId=fieldid,sourceRelateMultiple=flag(n.get('relateMultiple')),detail='relateMultiple 不是已验证的单多选标志，需核对实际设计器或用户确认')
        mapinfo=mapping_info(c)
        if norm=='FormData': mapinfo={'status':'target_binding_required','target':None}
        item.update(kind='field',fieldId=fieldid,normalizedType=norm,mapping=mapinfo,
                    candidateCode='f_'+fieldid,codeStatus='generated_candidate_not_source_dataKey',
                    required=flag(n.get('required')),readOnly=flag(n.get('isReadOnly')),
                    hideTitle=flag(n.get('isHideTitle')),multiple=None if c.get('isSingle') is None else not c['isSingle'],sourceRelateMultiple=flag(n.get('relateMultiple')),
                    maxLength=n.get('maxlen'),format=n.get('format'),currency=n.get('typeShort'),
                    describe=n.get('describe'),
                    templateId=n.get('templateId'),options=choices(n,fieldid) if norm in ('Select','SelectMultiple','RadioBox','CheckBox') else [],
                    dependencies={k:n[k] for k in ('relateField','sformId','formName','filterParams','filterQueryParams','condition','express','customcheck') if n.get(k)})
        if typ not in OBSERVED: pending('old_component_semantics_unverified',fieldId=fieldid,sourceType=typ)
        if typ=='Money': pending('money_format_unverified',fieldId=fieldid)
        if item['dependencies']: pending('dependency_binding_unverified',fieldId=fieldid,keys=list(item['dependencies']))
        mapped.append(item)
        return item
    tree=visit(root,lid,[])
    for fieldid in sorted(records.keys()-seen): pending('record_not_in_layout',fieldId=fieldid)
    if len({x['candidateCode'] for x in mapped})!=len(mapped): raise ValueError('候选编码重复')
    name = form.get('name') or (preview.get('form') or {}).get('name')
    if not name:
        name = 'form_' + fid
        pending('form_name_missing')
    return {'source':name,'sourceFormat':'eteams-old-form','formId':fid,'layoutId':lid,
            'module':bundle.get('module') or preview.get('form',{}).get('module'),
            'layout':tree,'counts':dict(counts),'fields':mapped,'fieldRecordCount':len(records),
            'allFieldRecordCount':len(fields['fieldLayoutList']),'otherLayoutRecords':other_layout_records,
            'validatedFieldRecords':len(seen & records.keys())-sum(i['kind']=='field_record_mismatch' for i in issues),
            'pending':issues,'runtime':'unverified','packaging':'candidate_pack_supported_runtime_unverified'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path)
    args=p.parse_args(); print(json.dumps(inspect_old(json.loads(args.source.read_text(encoding='utf-8-sig'))),ensure_ascii=False,indent=2))
if __name__=='__main__':main()


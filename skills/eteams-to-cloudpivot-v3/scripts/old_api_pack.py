"""Adapt verified old API configuration to the shared migration planner, without fabricating a WEF."""
from old_form import inspect_old, obj, flag
from migration_rules import active

ALIASES = {'DividingLine':'DivideLine','ImageComponent':'Image','CustomerComponent':'Customer',
           'Workflow':'FormData','DateInterval':'DateRange','ContactComponent':'Text','Email':'Text'}

def read_old(bundle):
    report = inspect_old(bundle)
    raw = obj(obj(bundle['preview'])['formLayout']['layoutDetail'])
    pending = list(report['pending'])
    pending.append({'kind':'old_field_codes_generated','detail':'f_<fieldId> 是目标候选编码，原字段 ID 不丢失；非已核实源库编码'})
    controls = {}
    def issue(kind, item, **detail):
        pending.append({'kind':kind,'path':item['path'],'fieldId':item.get('fieldId'),**detail})
    def field(item, n):
        typ = ALIASES.get(item['sourceType'], item['normalizedType'])
        if item['sourceType'] == 'Money':
            issue('money_semantics_unverified', item)
        if n.get('dataRule'):
            issue('data_rule_unverified', item)
        if item['sourceType'] == 'Monitor':
            typ = {'number':'Number','date':'Date'}.get(n.get('monitorType'),'Text')
        label = item['title'] or n.get('name') or item['sourceType']
        c = {'type':typ,'dataKey':item['candidateCode'],'fieldId':item['fieldId'],'title':label}
        if item['sourceType'] == 'Money':
            unit = str(n.get('typeShort') or '').upper()
            if unit in ('RMB','CNY') or (not unit and n.get('type') == '人民币'):
                c['currencyLabel'] = '人民币'
            elif unit.isascii() and unit.isalpha() and len(unit) == 3:
                c['currencyLabel'] = unit
        if typ in ('Paragraph','DivideLine'):
            c['content'] = n.get('content') or ''
            return c
        for key, value in [('required',item['required']),('readOnly',item['readOnly']),
                           ('isHideTitle',item['hideTitle']),('isHide',flag(n.get('isHide'))),
                           ('unique',flag(n.get('unique'))),('isUnique',flag(n.get('isUnique'))),
                           ('isDelimiter',flag(n.get('isDelimiter'))),('isDefault',flag(n.get('isDefault')))]:
            if value is not None: c[key]=value
        if typ in ('Employee','Department'):
            c.pop('isUnique', None)
        if flag(n.get('isReadonly')) is not None:
            if 'readOnly' in c and c['readOnly'] != flag(n['isReadonly']):
                issue('old_readonly_flags_conflict',item)
            else: c['readOnly']=flag(n['isReadonly'])
        if item['multiple'] is not None and typ in ('Employee','Department','FormData'):
            c['isSingle']=not item['multiple']
        if item['maxLength'] not in (None,''):
            try: c['maxLen']=int(item['maxLength'])
            except (ValueError,TypeError): issue('old_length_unverified',item)
        for key in ('placeholder','format','sformId','formName','describe'):
            if n.get(key): c[key]=n[key]
        if typ in ('Select','SelectMultiple','RadioBox','CheckBox'):
            c['hasTemplate']=bool(item['templateId'])
            c['options']=[{'name':x['label'],'valueKey':x['value'],'defOption':x['default']} for x in item['options']]
        # Preserve only metadata of unresolved legacy business configuration, not scripts or defaults.
        ignored={'componentKey','fieldId','tempId','formId','title','name','order','index','required','isReadOnly','isReadonly',
                 'isHideTitle','isHide','unique','isUnique','isDelimiter','isDefault','maxlen','placeholder','format','sformId','formName',
                 'relateMultiple','isSingle','describe','templateId','options','layoutDetail','language','position','size','titleLayout','isMust'}
        unresolved=[k for k,v in n.items() if k not in ignored and active(v) and v!='false']
        if unresolved: issue('old_source_properties_unverified',item,keys=sorted(unresolved))
        if typ == 'DateRange': issue('old_date_interval_split_candidate',item)
        if item['sourceType'] == 'SubTableControl':
            issue('old_external_table_binding_unverified',item)
            c['type']='Paragraph'; c['content']=label+'（关联展示明细待绑定）'
        return c
    def node(item,n,parent):
        key='old_'+'_'.join(map(str,item['path'])) if item['path'] else 'old_root'
        kind=item['kind']; children=item.get('children',[])
        if kind=='column_panel':
            size=item['declaredColumns']
            typ='MultiColumn' if size>1 and len(children)==size else 'InternalContainer'
            c={'type':typ,'size':size}
        elif kind=='unknown_layout':
            c={'type':'Collapse' if item['sourceType']=='Fold' else 'Container','title':item['title'] or item['sourceType']}
        elif kind=='editable_detail_table_candidate':
            c={'type':'OldEditableDetail','dataKey':'f_'+item['fieldId'],'fieldId':item['fieldId'],
               'title':item['title'] or '明细表','isHideTitle':not item['title'],'required':item.get('required'),
               'defaultRows':item.get('defaultRows'),'columnWidths':item.get('columnWidths'),'columns':[]}
            for sub,r in zip(children,n.get('layoutDetail',[])):
                if sub['kind']!='field':
                    raise ValueError('旧版明细表包含非字段结构，不能静默丢列: '+str(sub['path']))
                adapted=field(sub,r)
                if adapted['type'] in ('Paragraph','DivideLine','DateRange'):
                    issue('old_detail_column_substitution',sub)
                    adapted['type']='Text'
                c['columns'].append(adapted)
            issue('old_table_rules_unverified',item,keys=sorted(k for k,v in n.items() if k not in ('layoutDetail','title','defaultRows','thArray','subFormId') and active(v)))
            children=[]
        else:
            c=field(item,n)
        c['flow']={'nodeId':key,'parent':parent,'nodes':[],'linkedNodes':{}}
        controls[key]=c
        for sub,r in zip(children,n.get('layoutDetail',[])):
            c['flow']['nodes'].append(node(sub,r,key))
        return key
    node(report['layout'],raw,'ROOT')
    return {'name':report['source'],'formId':report['formId'],'_sourceFormat':'eteams-old-form',
            '_apiPending':pending,'pageLayouts':[{'terminalType':'PC'}]},controls

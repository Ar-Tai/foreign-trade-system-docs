"""Offline quote simulation and shipment preflight, never an authorization service."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from scripts.research_tools import money, number, quote

SCOPE='offline_simulation_not_business_authorization'
MAX_INPUT_BYTES=1024*1024

def object_fields(value,required,optional=(),label='input'):
    if not isinstance(value,dict):raise ValueError(f'{label}: expected object')
    missing=set(required)-value.keys()
    unknown=value.keys()-set(required)-set(optional)
    if missing:raise ValueError(f'{label}: missing required fields')
    if unknown:raise ValueError(f'{label}: unknown fields')

def text_id(value,label):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,95}',value):
        raise ValueError(f'{label}: invalid identifier')
    return value

def decimal_input(value,label,maximum='1000000000000'):
    if not isinstance(value,str) or not re.fullmatch(r'(?:0|[1-9][0-9]{0,12})(?:\.[0-9]{1,6})?',value):
        raise ValueError(f'{label}: use a nonnegative decimal string with up to 6 fractional digits')
    result=number(value)
    if result>number(maximum):raise ValueError(f'{label}: exceeds supported range')
    return result

def iso_date(value,label):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',value):
        raise ValueError(f'{label}: use YYYY-MM-DD')
    try:return date.fromisoformat(value)
    except ValueError:raise ValueError(f'{label}: invalid date') from None

def unique_pairs(pairs):
    out={}
    for key,value in pairs:
        if key in out:raise ValueError('Duplicate JSON key')
        out[key]=value
    return out

def read_input(path):
    with path.open('rb') as stream:body=stream.read(MAX_INPUT_BYTES+1)
    if len(body)>MAX_INPUT_BYTES:raise ValueError('Input file exceeds 1 MiB')
    try:
        data=json.loads(body.decode('utf-8-sig'),object_pairs_hook=unique_pairs,
            parse_constant=lambda value:(_ for _ in ()).throw(ValueError('Non-finite JSON value')))
    except (UnicodeError,json.JSONDecodeError,RecursionError):raise ValueError('Input must be valid, bounded UTF-8 JSON') from None
    stack=[(data,0)]
    while stack:
        item,depth=stack.pop()
        if depth>32:raise ValueError('JSON nesting exceeds 32 levels')
        children=item.values() if isinstance(item,dict) else item if isinstance(item,list) else ()
        stack.extend((child,depth+1) for child in children)
    return data

def quote_report(data):
    with localcontext() as context:
        context.prec=50
        return _quote_report(data)

def _quote_report(data):
    required={'version','data_kind','currency','quantity','unit_variable_cost','fixed_cost',
              'logistics_cost','sales_fee_rate','target_contribution_rate','scenarios'}
    object_fields(data,required)
    if data['version']!='1':raise ValueError('Unsupported input version')
    if data['data_kind'] not in ('fictional','user_supplied_unverified'):raise ValueError('Invalid data kind')
    if data['currency'] not in ('USD','CNY'):raise ValueError('Only USD/CNY with two decimal places supported')
    q=decimal_input(data['quantity'],'quantity','1000000000')
    if q<=0:raise ValueError('Quantity must be positive')
    u=decimal_input(data['unit_variable_cost'],'unit_variable_cost')
    fixed=decimal_input(data['fixed_cost'],'fixed_cost')
    logistics=decimal_input(data['logistics_cost'],'logistics_cost')
    fee=decimal_input(data['sales_fee_rate'],'sales_fee_rate','1')
    target=decimal_input(data['target_contribution_rate'],'target_contribution_rate','1')
    base=quote(q,u,fixed,logistics,fee,target)
    if base['revenue']<=0:raise ValueError('A positive rounded revenue is required')
    scenarios=data['scenarios']
    if not isinstance(scenarios,list) or len(scenarios)>20:raise ValueError('At most 20 scenarios allowed')
    seen=set(); results=[]
    for s in scenarios:
        object_fields(s,{'id'},{'unit_variable_cost','fixed_cost','logistics_cost','sales_fee_rate','selling_unit_price'},'scenario')
        sid=text_id(s['id'],'scenario.id')
        if sid in seen:raise ValueError('Duplicate scenario ID')
        seen.add(sid)
        values={k:decimal_input(s.get(k,data[k]),k,'1' if k=='sales_fee_rate' else '1000000000000')
                for k in ('unit_variable_cost','fixed_cost','logistics_cost','sales_fee_rate')}
        price=decimal_input(s['selling_unit_price'],'selling_unit_price') if 'selling_unit_price' in s else base['unit_price']
        if price<=0 or price!=money(price):raise ValueError('Selling price must be positive with at most two decimal places')
        if values['sales_fee_rate']>=1:raise ValueError('Scenario fee rate must be below 1')
        cost=money(q*values['unit_variable_cost']+values['fixed_cost']+values['logistics_cost'])
        revenue=money(q*price)
        if revenue<=0:raise ValueError('Scenario rounded revenue must be positive')
        expense=money(revenue*values['sales_fee_rate'])
        contribution=money(revenue-cost-expense)
        results.append({'id':sid,'unit_price':str(price),'base_cost':str(cost),'revenue':str(revenue),
            'sales_fee':str(expense),'contribution':str(contribution),
            'contribution_rate':str((contribution/revenue).quantize(Decimal('.000001'))),
            'target_met':contribution>=revenue*target})
    return {'scope':SCOPE,'data_kind':data['data_kind'],'currency':data['currency'],
        'quantity':str(q),
        'base':{k:str(v) for k,v in base.items()},
        'target_contribution_rate':str(target),'scenarios':results,
        'limitations':['No tax, FX or live price lookup','Inputs and evidence are not independently verified',
                       'Contribution is not company net profit','No quote is sent or order changed']}

def shipment_report(data,as_of):
    object_fields(data,{'version','data_kind','order_id','revision','order_status','unit','ordered','dispatched',
        'requested','reserved_for_order','stock','evidence'})
    if data['version']!='1':raise ValueError('Unsupported input version')
    if data['data_kind'] not in ('fictional','user_supplied_unverified'):raise ValueError('Invalid data kind')
    order=text_id(data['order_id'],'order_id');revision=text_id(data['revision'],'revision')
    text_id(data['unit'],'unit')
    if data['order_status'] not in ('draft','confirmed','cancelled','completed'):raise ValueError('Unknown order status')
    quantities={k:decimal_input(data[k],k,'1000000000') for k in ('ordered','dispatched','requested','reserved_for_order')}
    object_fields(data['stock'],{'on_hand','reserved','blocked'},label='stock')
    stock={k:decimal_input(v,'stock.'+k,'1000000000') for k,v in data['stock'].items()}
    if quantities['ordered']<=0 or quantities['requested']<=0:raise ValueError('Order and dispatch quantities must be positive')
    evidence=data['evidence'];names=('contract','quality','compliance','payment','documents')
    object_fields(evidence,names,label='evidence')
    reasons=[]
    def block(code,message):reasons.append({'code':code,'message':message})
    if data['order_status']!='confirmed':block('ORDER_NOT_CONFIRMED','订单不是已确认状态')
    if quantities['dispatched']+quantities['requested']>quantities['ordered']:block('OVER_SHIPMENT','累计发运将超过订单数量')
    if stock['reserved']+stock['blocked']>stock['on_hand']:block('INVALID_STOCK','预留与冻结合计超过实存')
    if quantities['reserved_for_order']>stock['reserved']:block('INVALID_ORDER_RESERVATION','本订单预留超过库存总预留')
    if quantities['requested']>quantities['reserved_for_order']:block('INSUFFICIENT_RESERVATION','本订单预留不足')
    if quantities['requested']>stock['on_hand']-stock['blocked']:block('INSUFFICIENT_UNBLOCKED_STOCK','非冻结实存不足')
    for name in names:
        e=evidence[name]
        object_fields(e,{'status','reference','reviewed_on','valid_until','order_revision'},label='evidence.'+name)
        if e['status'] not in ('approved','pending','rejected'):raise ValueError('Unknown evidence status')
        if e['status']!='approved':block(name.upper()+'_NOT_APPROVED',name+' 未批准')
        if e['reference'] is None or e['reference']=='':block(name.upper()+'_MISSING_REFERENCE',name+' 缺证据编号')
        else:text_id(e['reference'],name+'.reference')
        reviewed=None if e['reviewed_on'] in (None,'') else iso_date(e['reviewed_on'],name+'.reviewed_on')
        expires=None if e['valid_until'] in (None,'') else iso_date(e['valid_until'],name+'.valid_until')
        if reviewed is None or expires is None:block(name.upper()+'_MISSING_DATE',name+' 缺复核日或有效期')
        elif reviewed>expires:raise ValueError('Evidence dates reversed')
        elif reviewed>as_of or expires<as_of:block(name.upper()+'_OUTSIDE_VALIDITY',name+' 不在指定核查日有效范围内')
        if e['order_revision'] not in (None,''):text_id(e['order_revision'],name+'.order_revision')
        if e['order_revision']!=revision:block(name.upper()+'_STALE_REVISION',name+' 未覆盖当前订单版本')
    return {'scope':SCOPE,'data_kind':data['data_kind'],'order_id':order,'revision':revision,'as_of':as_of.isoformat(),
        'status':'blocked' if reasons else 'ready_for_human_review','reasons':reasons,
        'requested_quantity':str(quantities['requested']),'unit':data['unit'],
        'limitations':['Self-reported evidence is not verified','No approval, inventory reservation or dispatch is executed',
                       'Concurrency and tenant authorization require a real application','Date validity is an internal review policy, not a legal certificate expiry rule']}

def main(argv=None):
    parser=argparse.ArgumentParser(description='离线经营辅助工具，不执行真实报价、付款或出运。')
    parser.add_argument('command',choices=('quote','shipment-check'))
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--as-of',help='出运核查必填 YYYY-MM-DD，不自动使用系统日期')
    parser.add_argument('--output',type=Path,help='可选报告路径；拒绝覆盖既有文件')
    args=parser.parse_args(argv)
    try:
        data=read_input(args.input)
        if args.command=='quote':
            if args.as_of:raise ValueError('--as-of is only used by shipment-check')
            result=quote_report(data)
        else:
            result=shipment_report(data,iso_date(args.as_of,'--as-of'))
        canonical=json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')
        result['input_sha256']=hashlib.sha256(canonical).hexdigest()
        result['input_sha256_kind']='canonical_json_utf8_not_a_signature'
        rendered=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
        if args.output:
            args.output.parent.mkdir(parents=True,exist_ok=True)
            with args.output.open('x',encoding='utf-8',newline='\n') as stream:stream.write(rendered)
        print(rendered,end='')
        return 1 if result.get('status')=='blocked' else 0
    except (ValueError,OSError) as e:
        message=str(e) if isinstance(e,ValueError) else 'File access failed or output already exists'
        print(json.dumps({'status':'invalid_input_or_output','message':message},ensure_ascii=False),file=sys.stderr)
        return 2

if __name__=='__main__':sys.exit(main())

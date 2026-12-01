"""Offline research arithmetic and validation; not a trading or tax application."""
from __future__ import annotations
import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP, localcontext
from pathlib import Path
from urllib.parse import urlsplit

def number(value):
    try:
        result=Decimal(str(value))
    except (InvalidOperation,ValueError,TypeError):
        raise ValueError('Invalid decimal number') from None
    if not result.is_finite(): raise ValueError('Non-finite number')
    return result

def money(value):
    return number(value).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)

def growth(current,previous):
    if current is None or previous is None:return None
    current,previous=number(current),number(previous)
    if current<0 or previous<0:raise ValueError('Negative trade value')
    return None if previous==0 else current/previous-1

def share(part,total):
    if part is None or total is None:return None
    part,total=number(part),number(total)
    if part<0 or total<0 or part>total:raise ValueError('Invalid share inputs')
    return None if total==0 else part/total

def quote(quantity,unit_cost,fixed,logistics,fee_rate,target_rate):
    q,u,f,l,fee,target=map(number,(quantity,unit_cost,fixed,logistics,fee_rate,target_rate))
    if q<=0 or min(u,f,l,fee,target)<0 or fee+target>=1:
        raise ValueError('Invalid quantity, cost or rate')
    with localcontext() as context:
        context.prec=50
        base=money(q*u+f+l)
        price=(base/(1-fee-target)/q).quantize(Decimal('0.01'),rounding=ROUND_CEILING)
        revenue=money(q*price)
        expense=money(revenue*fee)
        contribution=money(revenue-base-expense)
        # Actual rounded fees can push a theoretical minimum below the target.
        if revenue>0 and contribution<revenue*target:
            safe_revenue=(base+Decimal('0.005'))/(1-fee-target)+Decimal('0.005')
            price=(safe_revenue/q).quantize(Decimal('0.01'),rounding=ROUND_CEILING)
            revenue=money(q*price)
            expense=money(revenue*fee)
            contribution=money(revenue-base-expense)
        return dict(base_cost=base,unit_price=price,revenue=revenue,
            sales_fee=expense,contribution=contribution)

def weighted_score(scores,weights,blocking_reasons=()):
    if blocking_reasons:return {'status':'blocked','score':None}
    if set(scores)!=set(weights):raise ValueError('Mismatched criteria')
    w={k:number(v) for k,v in weights.items()}
    if sum(w.values())!=100 or any(v<0 for v in w.values()):raise ValueError('Weights must sum to 100')
    if any(v is None for v in scores.values()):raise ValueError('Missing evidence score')
    s={k:number(v) for k,v in scores.items()}
    if any(v<0 or v>5 for v in s.values()):raise ValueError('Score outside 0..5')
    return {'status':'scored','score':sum(s[k]*w[k]/5 for k in w)}

def load(root,path):
    return json.loads((root/path).read_text(encoding='utf-8'))

def validate_research(root):
    from scripts.fetch_trade_data import normalize
    sources=load(root,'data/research/sources.json')['sources']
    by_id={s['id']:s for s in sources}
    assert len(by_id)==len(sources)==25,'source count or duplicate ID'
    for s in sources:
        parsed=urlsplit(s['url'])
        assert parsed.scheme=='https' and parsed.hostname and not parsed.username and not parsed.password
        assert s['supports'] and s['limitations'] and s['review_trigger']
        date.fromisoformat(s['checked_on'])
        assert s['verification'] in {'official_page','official_pdf','official_indexed_excerpt'}
    macro=load(root,'data/research/macro-2025.json')
    assert macro['china']['source_id'] in by_id and macro['world']['source_id'] in by_id
    assert macro['china']['unit']=='亿元' and macro['china']['currency']=='CNY'
    for row in macro['china']['aggregate']+macro['china']['selected_exports']:
        assert number(row['value'])>=0
        number(row['yoy_pct'])
    for row in macro['china']['selected_partners']:
        assert number(row['exports'])>=0
        number(row['export_yoy_pct'])
    data=load(root,'data/research/comtrade-snapshot.json')
    assert data['source_id'] in by_id
    normalized=[]
    for req in data['requests']:
        raw=(root/'data/research'/req['raw_path']).resolve()
        assert raw.is_relative_to((root/'data/research').resolve()),'raw path escape'
        body=raw.read_bytes()
        assert hashlib.sha256(body).hexdigest()==req['sha256'],'source response checksum mismatch'
        rows,missing=normalize(json.loads(body),req['reporter_code'],req['year'],req['id'])
        assert len(rows)==req['record_count'] and missing==req['missing_keys']
        normalized.extend(rows)
    assert normalized==data['rows'],'normalized rows differ from captured source'
    keys={(x['reporter_code'],x['year'],x['hs_chapter'],x['partner_code']) for x in data['rows']}
    assert len(keys)==len(data['rows'])
    assert data['available_rows']==len(data['rows'])
    assert data['missing_rows']==data['planned_rows']-data['available_rows']
    assert data['coverage_status']==('complete' if data['missing_rows']==0 else 'partial')
    for reporter,year,chapter,_ in keys:
        pair={x['partner_code']:x['trade_value_usd'] for x in data['rows']
              if (x['reporter_code'],x['year'],x['hs_chapter'])==(reporter,year,chapter)}
        if 0 in pair and 156 in pair:share(pair[156],pair[0])
    sops=load(root,'data/operating-sops.json')['sops']
    assert len(sops)==len({s['id'] for s in sops})==18
    for sop in sops:
        assert sop['inputs'] and sop['outputs'] and sop['owner'] and sop['release_gate'] and sop['exception_handling']
        assert sop['status']=='designed_not_executed' and sop['actual_result'] is None
        assert all(s in by_id for s in sop['source_ids'])
        assert [x['sequence'] for x in sop['steps']]==list(range(1,len(sop['steps'])+1))
        assert all(x['action'] and x['evidence'] for x in sop['steps'])
        assert (root/'docs/12-playbooks'/sop['guide']).is_file()
    p=load(root,'examples/pricing-scenarios.json')
    assert p['data_kind']=='fictional_management_example'
    result=quote(p['quantity'],p['unit_variable_cost'],p['fixed_cost'],p['logistics_cost'],p['sales_fee_rate'],p['target_contribution_rate'])
    assert {k:str(v) for k,v in result.items()}==p['expected'],'pricing fixture mismatch'
    stress=money(result['revenue']-number(p['quantity'])*number(p['unit_variable_cost'])-number(p['fixed_cost'])-number(p['stress']['logistics_cost'])-result['sales_fee'])
    assert stress==number(p['stress']['expected_contribution'])
    return {'sources':len(sources),'fulltext_sources':sum(s['verification']!='official_indexed_excerpt' for s in sources),
        'operating_sops':len(sops),'sop_steps':sum(len(s['steps']) for s in sops),
        'comtrade_rows':len(data['rows']),'comtrade_coverage':data['coverage_status'],
        'missing_comtrade_rows':data['missing_rows'],'pricing_example':'passed_fictional',
        'live_legal_or_tax_clearance':'not_performed'}

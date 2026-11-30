"""Explicit, bounded public-data download. Never run this script automatically in CI."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import time
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

REPORTERS = {842: '美国', 826: '英国', 276: '德国', 250: '法国', 392: '日本', 36: '澳大利亚'}
CHAPTERS = {'39': '塑料及其制品', '61': '针织或钩编服装及衣着附件', '62': '非针织非钩编服装及衣着附件', '84': '机械器具及相关设备', '85': '电机电气设备及相关设备', '94': '家具及相关制品等'}
YEARS = (2023, 2024, 2025)
ENDPOINT = 'https://comtradeapi.un.org/public/v1/preview/C/A/HS'

def request_url(reporter, year):
    return ENDPOINT + '?' + urlencode({'period': year, 'reporterCode': reporter,
        'cmdCode': ','.join(CHAPTERS), 'flowCode': 'M', 'partnerCode': '0,156',
        'partner2Code': 0, 'customsCode': 'C00', 'motCode': 0, 'maxRecords': 500},safe=',')

def normalize(response, reporter, year, request_id):
    records = response.get('data') or []
    if response.get('error'): raise ValueError('API returned an error')
    if response.get('count') is not None and response['count'] != len(records):
        raise ValueError('Response count does not match data length')
    if len(records) >= 500: raise ValueError('Possible preview truncation')
    rows, keys = [], set()
    for r in records:
        key = (r['reporterCode'], str(r['period']), r['cmdCode'], r['partnerCode'])
        if key in keys: raise ValueError('Duplicate source row')
        keys.add(key)
        if (r['reporterCode'] != reporter or str(r['period']) != str(year)
            or r['cmdCode'] not in CHAPTERS or r['partnerCode'] not in {0,156}
            or r['flowCode'] != 'M' or r['classificationCode'] != 'H6'
            or r.get('partner2Code') != 0 or r.get('customsCode') != 'C00'
            or r.get('motCode') != 0 or r.get('aggrLevel') not in {None,2}):
            raise ValueError('Unexpected source dimensions')
        value = r.get('primaryValue')
        if (not isinstance(value,(int,float)) or isinstance(value,bool)
            or not math.isfinite(value) or value < 0):
            raise ValueError('Missing, invalid or negative trade value')
        rows.append({'reporter_code': reporter, 'reporter_name': REPORTERS[reporter],
            'year': year, 'hs_chapter': r['cmdCode'], 'partner_code': r['partnerCode'],
            'trade_value_usd': str(value), 'classification': 'H6',
            'is_reported': r.get('isReported'), 'is_aggregate': r.get('isAggregate'),
            'source_request_id': request_id})
    expected = {(reporter,str(year),c,p) for c in CHAPTERS for p in (0,156)}
    missing = [list(k) for k in sorted(expected - keys)]
    return rows, missing

def fetch(output, observed_date):
    output = output.resolve()
    if output.exists(): raise ValueError('Output exists; use a new snapshot filename')
    raw_dir = output.parent / (output.stem + '-raw')
    if raw_dir.exists(): raise ValueError('Raw snapshot directory exists; use a new filename')
    raw_dir.mkdir(parents=True)
    requests, rows = [], []
    rate_limited = False
    for reporter in REPORTERS:
        for year in YEARS:
            rid = f'CT-{reporter}-{year}'
            url = request_url(reporter, year)
            item = {'id': rid, 'url': url, 'reporter_code': reporter, 'year': year}
            if rate_limited:
                item.update(status='not_attempted_rate_limit',record_count=0)
                requests.append(item)
                continue
            for attempt in range(2):
                try:
                    req = Request(url, headers={'User-Agent': 'foreign-trade-system-docs/0.2 (public research)'})
                    with urlopen(req, timeout=40) as response: body = response.read(2_000_001)
                    if len(body) > 2_000_000: raise ValueError('Unexpected response size')
                    parsed = json.loads(body)
                    normalized, missing = normalize(parsed, reporter, year, rid)
                    raw_path = raw_dir / f'{rid}.json'
                    raw_path.write_bytes(body)
                    item.update(status='complete' if not missing else 'partial',
                        record_count=len(normalized), missing_keys=missing,
                        fetched_at_utc=datetime.now(timezone.utc).isoformat(),
                        raw_path=raw_path.relative_to(output.parent).as_posix(),
                        sha256=hashlib.sha256(body).hexdigest())
                    rows.extend(normalized)
                    break
                except (HTTPError, URLError, TimeoutError, ValueError, KeyError) as e:
                    if isinstance(e,(ValueError,KeyError)):
                        item.update(status='invalid_response',error_type=type(e).__name__,record_count=0)
                        break
                    if isinstance(e,HTTPError) and e.code == 429:
                        item.update(status='rate_limited',error_type='HTTP429',
                            retry_after=e.headers.get('Retry-After'),record_count=0)
                        rate_limited = True
                        break
                    if attempt == 0:
                        time.sleep(3)
                    else:
                        item.update(status='failed', error_type=type(e).__name__, record_count=0)
            requests.append(item)
            print(rid, item['status'], item['record_count'], flush=True)
            if not rate_limited: time.sleep(5)
    result = {'version': '0.2.0', 'source_id': 'SRC03', 'observed_date': observed_date,
        'currency': 'USD', 'frequency': 'annual', 'flow': 'imports', 'classification': 'H6',
        'expected_rows': len(REPORTERS)*len(YEARS)*len(CHAPTERS)*2,
        'reporters': {str(k):v for k,v in REPORTERS.items()}, 'chapters': CHAPTERS,
        'years': list(YEARS), 'requests': requests, 'rows': rows,
        'limitations': ['HS2 aggregate statistics, not SKU sales or prices',
            'World totals include China; do not add partner 0 and 156',
            'Missing is not zero; preserve source estimation/aggregation flags',
            'Statistical values follow reporter conventions and may be revised']}
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'rows':len(rows),'expected':result['expected_rows'],
        'complete_requests':sum(r['status']=='complete' for r in requests)}))

if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--observed-date',type=date.fromisoformat,required=True)
    args=p.parse_args()
    fetch(args.output,args.observed_date.isoformat())

"""Offline tests for research evidence, arithmetic and designed operating procedures."""
import copy
import json
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from decimal import Decimal
from pathlib import Path
from scripts.fetch_trade_data import normalize, request_url, fetch
from scripts.research_tools import growth, share, quote, weighted_score, validate_research
from scripts.build_research import generate_research

ROOT=Path(__file__).resolve().parents[1]

class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw=json.loads((ROOT/'data/research/pilot-raw/CT-842-2024.json').read_text(encoding='utf-8'))

    def test_research_evidence(self):
        r=validate_research(ROOT)
        self.assertEqual(r['sources'],25)
        self.assertEqual(r['sop_steps'],108)

    def test_generated_research_matches(self):
        for path,content in generate_research(ROOT).items():
            self.assertEqual((ROOT/path).read_text(encoding='utf-8'),content,path)

    def test_snapshot_missing_is_explicit(self):
        r=validate_research(ROOT)
        self.assertEqual(r['comtrade_coverage'],'partial')
        self.assertEqual(r['missing_comtrade_rows'],204)

    def test_growth(self):self.assertEqual(growth('120','100'),Decimal('.2'))
    def test_zero_growth_base(self):self.assertIsNone(growth('120','0'))
    def test_missing_growth(self):self.assertIsNone(growth(None,'100'))
    def test_invalid_growth(self):
        with self.assertRaises(ValueError):growth('-1','100')
    def test_nonfinite_growth(self):
        with self.assertRaises(ValueError):growth('NaN','100')
    def test_share(self):self.assertEqual(share('20','80'),Decimal('.25'))
    def test_invalid_share(self):
        with self.assertRaises(ValueError):share('101','100')
    def test_zero_share_base(self):self.assertIsNone(share('0','0'))
    def test_quote(self):
        self.assertEqual(quote(1000,'7.60',800,1200,'.03','.20')['contribution'],Decimal('2495.90'))
    def test_invalid_quote_denominator(self):
        with self.assertRaises(ValueError):quote(1000,7,800,1200,'.3','.7')
    def test_invalid_quote_quantity(self):
        with self.assertRaises(ValueError):quote(0,7,800,1200,'.03','.2')
    def test_negative_quote_cost(self):
        with self.assertRaises(ValueError):quote(100,-7,800,1200,'.03','.2')
    def test_score(self):
        self.assertEqual(weighted_score({'a':4,'b':3},{'a':50,'b':50})['score'],70)
    def test_score_blocked(self):
        self.assertEqual(weighted_score({'a':5},{'a':100},['compliance unresolved'])['status'],'blocked')
    def test_score_missing_evidence(self):
        with self.assertRaises(ValueError):weighted_score({'a':None},{'a':100})
    def test_score_invalid_weights(self):
        with self.assertRaises(ValueError):weighted_score({'a':5},{'a':99})
    def test_normalize_actual_response(self):
        rows,missing=normalize(self.raw,842,2024,'sample')
        self.assertEqual(len(rows),12)
        self.assertEqual(missing,[])
    def test_duplicate_response_rejected(self):
        d=copy.deepcopy(self.raw);d['data'].append(d['data'][0])
        d['count']=len(d['data'])
        with self.assertRaises(ValueError):normalize(d,842,2024,'sample')
    def test_wrong_classification_rejected(self):
        d=copy.deepcopy(self.raw);d['data'][0]['classificationCode']='H5'
        with self.assertRaises(ValueError):normalize(d,842,2024,'sample')
    def test_missing_rows_reported(self):
        d=copy.deepcopy(self.raw);d['data'].pop()
        d['count']=len(d['data'])
        rows,missing=normalize(d,842,2024,'sample')
        self.assertEqual(len(rows),11);self.assertEqual(len(missing),1)
    def test_preview_cap_rejected(self):
        with self.assertRaises(ValueError):normalize({'data':[{}]*500},842,2024,'sample')
    def test_source_url_no_credentials(self):
        u=request_url(842,2024)
        self.assertTrue(u.startswith('https://comtradeapi.un.org/public/'))
        self.assertNotIn('key=',u)

    def test_count_mismatch_rejected(self):
        d=copy.deepcopy(self.raw);d['count']=1
        with self.assertRaises(ValueError):normalize(d,842,2024,'sample')

    def test_nonfinite_source_rejected(self):
        d=copy.deepcopy(self.raw);d['data'][0]['primaryValue']=float('nan')
        with self.assertRaises(ValueError):normalize(d,842,2024,'sample')

    def test_wrong_partner_rejected(self):
        d=copy.deepcopy(self.raw);d['data'][0]['partnerCode']=999
        with self.assertRaises(ValueError):normalize(d,842,2024,'sample')

    def test_rate_limit_stops_entire_batch(self):
        error=HTTPError('https://comtradeapi.un.org/',429,'Too Many Requests',{'Retry-After':'60'},None)
        with TemporaryDirectory() as tmp, patch('scripts.fetch_trade_data.urlopen',side_effect=error) as call, patch('scripts.fetch_trade_data.time.sleep') as sleep:
            output=Path(tmp)/'attempt.json'
            fetch(output,'2026-11-30')
            result=json.loads(output.read_text(encoding='utf-8'))
            self.assertEqual(call.call_count,1)
            self.assertFalse(sleep.called)
            self.assertEqual(result['rows'],[])
            self.assertEqual(result['requests'][0]['status'],'rate_limited')
            self.assertEqual(result['requests'][0]['retry_after'],'60')
            self.assertTrue(all(x['status']=='not_attempted_rate_limit' for x in result['requests'][1:]))

    def test_fetch_does_not_overwrite_existing_snapshot(self):
        with TemporaryDirectory() as tmp, patch('scripts.fetch_trade_data.urlopen') as call:
            output=Path(tmp)/'snapshot.json';output.write_text('keep',encoding='utf-8')
            with self.assertRaises(ValueError):fetch(output,'2026-11-30')
            self.assertEqual(output.read_text(encoding='utf-8'),'keep')
            self.assertFalse(call.called)

if __name__=='__main__':unittest.main()

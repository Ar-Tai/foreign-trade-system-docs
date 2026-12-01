"""Offline CLI/guard regression tests; not real order or compliance acceptance."""
import contextlib
import copy
import io
import json
import subprocess
import sys
import unittest
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from scripts.operations import (MAX_INPUT_BYTES, main, quote_report, shipment_report, read_input)
from scripts.research_tools import quote

ROOT=Path(__file__).resolve().parents[1]
DAY=date(2026,11,30)

class OperationTests(unittest.TestCase):
    def setUp(self):
        self.quote=json.loads((ROOT/'examples/quote-input.json').read_text(encoding='utf-8'))
        self.shipment=json.loads((ROOT/'examples/shipment-check.json').read_text(encoding='utf-8'))

    def codes(self,data=None,day=DAY):
        return {r['code'] for r in shipment_report(data or self.shipment,day)['reasons']}

    def test_baseline_and_stress(self):
        r=quote_report(self.quote)
        self.assertEqual(r['base']['unit_price'],'12.47')
        self.assertEqual(r['base']['contribution'],'2495.90')
        self.assertEqual(r['scenarios'][0]['contribution'],'2135.90')
        self.assertFalse(r['scenarios'][0]['target_met'])
        self.assertTrue(r['scenarios'][3]['target_met'])
        self.assertEqual(r['scope'],'offline_simulation_not_business_authorization')

    def test_invalid_quote_fields(self):
        for key,value in [('quantity','0'),('quantity',True),('quantity',1000),('unit_variable_cost','NaN'),
                          ('fixed_cost','-1'),('logistics_cost','1e3'),('currency',[]),
                          ('data_kind',{}),('version',1),('quantity','1000000001'),
                          ('sales_fee_rate','1.1'),('fixed_cost','1.0000001')]:
            with self.subTest(key=key,value=value):
                data=copy.deepcopy(self.quote);data[key]=value
                with self.assertRaises(ValueError):quote_report(data)

    def test_unknown_and_missing_quote_fields(self):
        for action in ('unknown','missing'):
            data=copy.deepcopy(self.quote)
            if action=='unknown':data['typo']='1'
            else:del data['quantity']
            with self.assertRaises(ValueError):quote_report(data)

    def test_invalid_fee_target_sum(self):
        self.quote['sales_fee_rate']='0.8'
        with self.assertRaises(ValueError):quote_report(self.quote)

    def test_zero_rounded_revenue_rejected(self):
        self.quote.update(unit_variable_cost='0',fixed_cost='0',logistics_cost='0')
        with self.assertRaises(ValueError):quote_report(self.quote)

    def test_rounding_fee_target_regression(self):
        # Theoretical price 0.02 produces fee 0.01 and zero contribution.
        r=quote('1','0.01','0','0','0.25','0.25')
        self.assertGreaterEqual(r['contribution'],r['revenue']*Decimal('.25'))

    def test_rounding_target_grid(self):
        for quantity in ('0.001','0.7','1','3','1000'):
            for unit in ('0.01','0.02','7.60'):
                for fee in ('0','0.03','0.25','0.499999'):
                    for target in ('0','0.2','0.5'):
                        r=quote(quantity,unit,'0.01','0',fee,target)
                        self.assertGreaterEqual(r['contribution'],r['revenue']*Decimal(target))

    def test_large_values_and_high_target(self):
        self.quote.update(quantity='1000000000',unit_variable_cost='1000000000000',
                          sales_fee_rate='0',target_contribution_rate='0.999999',scenarios=[{'id':'same'}])
        r=quote_report(self.quote)
        self.assertEqual(r['scenarios'][0]['revenue'],r['base']['revenue'])
        self.assertTrue(r['scenarios'][0]['target_met'])

    def test_price_beyond_input_cap_uses_computed_baseline(self):
        self.quote.update(quantity='0.000001',fixed_cost='1000000000000',scenarios=[{'id':'same'}])
        self.assertTrue(quote_report(self.quote)['scenarios'][0]['target_met'])

    def test_decimal_context_not_modified(self):
        with localcontext() as context:
            context.prec=9
            quote_report(self.quote)
            self.assertEqual(context.prec,9)

    def test_invalid_scenarios(self):
        for scenarios in ([{'id':'same'},{'id':'same'}], [{'id':'bad','selling_unit_price':'0'}],
                          [{'id':'bad','selling_unit_price':'12.001'}],
                          [{'id':'bad','sales_fee_rate':'1'}], [{'id':[]}],
                          [{'id':'bad','unsupported':'1'}], [{}], {}, [{}]*21):
            with self.subTest(scenarios=scenarios):
                self.quote['scenarios']=scenarios
                with self.assertRaises(ValueError):quote_report(self.quote)

    def test_report_is_non_mutating(self):
        before=copy.deepcopy(self.shipment);quote_before=copy.deepcopy(self.quote)
        shipment_report(self.shipment,DAY);quote_report(self.quote)
        self.assertEqual(self.shipment,before);self.assertEqual(self.quote,quote_before)

    def test_shipment_ready_is_not_approved(self):
        r=shipment_report(self.shipment,DAY)
        self.assertEqual(r['status'],'ready_for_human_review')
        self.assertEqual(r['reasons'],[])

    def test_multiple_blocks_accumulate(self):
        d=json.loads((ROOT/'examples/shipment-blocked.json').read_text(encoding='utf-8'))
        codes=self.codes(d,date(2026,12,1))
        self.assertTrue({'OVER_SHIPMENT','INSUFFICIENT_RESERVATION','PAYMENT_NOT_APPROVED',
                         'COMPLIANCE_STALE_REVISION','QUALITY_OUTSIDE_VALIDITY'}<=codes)

    def test_order_status_guard(self):
        for status in ('draft','cancelled','completed'):
            self.shipment['order_status']=status
            self.assertIn('ORDER_NOT_CONFIRMED',self.codes())

    def test_stock_guards(self):
        for field,value,code in [('reserved_for_order','701','INVALID_ORDER_RESERVATION'),
                                 ('reserved_for_order','599','INSUFFICIENT_RESERVATION'),
                                 ('dispatched','401','OVER_SHIPMENT')]:
            with self.subTest(field=field):
                d=copy.deepcopy(self.shipment);d[field]=value
                self.assertIn(code,self.codes(d))
        self.shipment['stock']['blocked']='301'
        self.assertIn('INVALID_STOCK',self.codes())
        self.assertIn('INSUFFICIENT_UNBLOCKED_STOCK',self.codes())

    def test_all_five_evidence_guards(self):
        for name in self.shipment['evidence']:
            for field,value,suffix in [('status','pending','NOT_APPROVED'),('status','rejected','NOT_APPROVED'),
                                       ('reference',None,'MISSING_REFERENCE'),('reviewed_on',None,'MISSING_DATE'),
                                       ('valid_until','','MISSING_DATE'),('order_revision','R1','STALE_REVISION')]:
                d=copy.deepcopy(self.shipment);d['evidence'][name][field]=value
                with self.subTest(name=name,field=field):
                    self.assertIn(name.upper()+'_'+suffix,self.codes(d))

    def test_evidence_date_boundaries(self):
        self.assertEqual(self.codes(day=date(2026,12,31)),set())
        self.assertIn('QUALITY_OUTSIDE_VALIDITY',self.codes(day=date(2027,1,1)))
        self.assertIn('QUALITY_OUTSIDE_VALIDITY',self.codes(day=date(2026,11,29)))

    def test_invalid_evidence_fields(self):
        for field,value in [('status',[]),('reference',False),('reviewed_on',False),('reviewed_on','2026-02-30'),
                           ('valid_until',0),('order_revision',{}),('valid_until','2026-11-29')]:
            d=copy.deepcopy(self.shipment);d['evidence']['quality'][field]=value
            with self.subTest(field=field,value=value):
                with self.assertRaises(ValueError):shipment_report(d,DAY)

    def test_invalid_shipment_shape(self):
        for field,value in [('stock',[]),('evidence',{}),('order_status',{}),('requested','0'),
                           ('order_id','../invalid'),('unit',False),('ordered','-1')]:
            d=copy.deepcopy(self.shipment);d[field]=value
            with self.subTest(field=field):
                with self.assertRaises(ValueError):shipment_report(d,DAY)

    def test_read_input_rejects_duplicate_nonfinite_and_bad_encoding(self):
        bodies=[b'{"a":1,"a":2}',b'{"x":NaN}',b'{"x":Infinity}',b'\xff',b'{',
                b'['*1500+b']'*1500,b' '*(MAX_INPUT_BYTES+1)]
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'input.json'
            for body in bodies:
                p.write_bytes(body)
                with self.assertRaises(ValueError):read_input(p)

    def test_cli_output_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            output=Path(tmp)/'report.json'
            args=['quote','--input',str(ROOT/'examples/quote-input.json'),'--output',str(output)]
            with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(args),0)
                before=output.read_bytes()
                report=json.loads(before)
                self.assertEqual(len(report['input_sha256']),64)
                self.assertEqual(report['input_sha256_kind'],'canonical_json_utf8_not_a_signature')
                self.assertEqual(main(args),2)
                self.assertEqual(before,output.read_bytes())
            self.assertNotIn('Traceback',err.getvalue())

    def test_cli_missing_date_is_input_error(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(['shipment-check','--input',str(ROOT/'examples/shipment-check.json')]),2)
        self.assertEqual(json.loads(err.getvalue())['status'],'invalid_input_or_output')

    def test_cli_blocked_exit_code(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code=main(['shipment-check','--input',str(ROOT/'examples/shipment-blocked.json'),'--as-of','2026-12-01'])
        self.assertEqual(code,1)
        self.assertEqual(json.loads(out.getvalue())['status'],'blocked')

    def test_cli_script_runs_outside_repository(self):
        with TemporaryDirectory() as tmp:
            result=subprocess.run([sys.executable,str(ROOT/'scripts/operations.py'),'quote','--input',
                str(ROOT/'examples/quote-input.json')],cwd=tmp,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)['currency'],'USD')

if __name__=='__main__':unittest.main()

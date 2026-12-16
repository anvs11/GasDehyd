import unittest
from fastapi.testclient import TestClient
from app import app

class SweepTest(unittest.TestCase):
    def setUp(self): self.client=TestClient(app)
    def run_sweep(self, **kw):
        data=dict(case={}, x='q', y='outlet_point_c', start=3, end=5, points=3)
        data.update(kw);r=self.client.post('/api/sweep',json=data)
        self.assertEqual(r.status_code,200,r.text);return r.json()
    def test_direct_agrees_with_api(self):
        r=self.run_sweep()
        for point in r['rows']:
            p=self.client.post('/api/calculate',json={'q':point['x']}).json()['plant']
            self.assertAlmostEqual(point['y'],p['outlet_point_c'],10)
    def test_design_flow(self):
        r=self.run_sweep(case={'mode':'design','rich_min':96},y='lean_flow_kg_h')
        self.assertTrue(all(p['status']=='ok' for p in r['rows']))
        self.assertGreater(r['rows'][-1]['y'],r['rows'][0]['y'])
    def test_unreachable_not_plot_diagnostic(self):
        r=self.run_sweep(case={'mode':'design'},x='target',start=-10,end=-9,points=2)
        self.assertTrue(all(p['status']=='unreachable' and p['y'] is None for p in r['rows']))
    def test_integer_trays(self):
        r=self.run_sweep(x='trays_a',start=1,end=4,points=2)
        self.assertEqual([p['x'] for p in r['rows']],[1,2,3,4])
    def test_invalid_point_and_warning(self):
        r=self.run_sweep(case={'topology':'parallel','gas_min':60,'gas_max':70,'capacity_a':3.5,'capacity_b':2},x='gas_split',start=50,end=80,points=4)
        self.assertEqual([p['status'] for p in r['rows']],['invalid','ok','ok','invalid'])
        r=self.run_sweep(start=5,end=6,points=2)
        self.assertEqual(r['rows'][-1]['status'],'warning');self.assertIsNotNone(r['rows'][-1]['y'])
    def test_scope_and_proportional(self):
        r=self.run_sweep(case={'topology':'parallel'},x='gas_split',y='lean_flow_kg_h',scope='b',start=50,end=65,points=2,proportional=True)
        self.assertAlmostEqual(r['rows'][-1]['y'],3.5)
    def test_zero_flow_undefined(self):
        r=self.run_sweep(x='circulation',y='rich_pct',start=0,end=10,points=2)
        self.assertEqual(r['rows'][0]['status'],'undefined');self.assertIsNone(r['rows'][0]['y'])
    def test_reject_invalid_spec(self):
        base=dict(case={},x='q',y='outlet_point_c',start=1,end=5,points=3)
        for extra in [dict(x='__dict__'),dict(points=102),dict(start=6),dict(scope='b'),dict(y='load_pct'),dict(proportional=True),dict(case={'mode':'design'},x='circulation'),dict(x='trays_a',start=1.5),dict(case={'mode':'design','concentration_search':True},x='lean_pct',start=96,end=98)]:
            self.assertEqual(self.client.post('/api/sweep',json={**base,**extra}).status_code,422,extra)
    def test_catalog(self):
        r=self.client.get('/api/sweep/catalog').json();self.assertIn('gas_split',r['x']);self.assertIn('net_heat_kw',r['y'])

    def test_dual_axis_one_calculation_per_point(self):
        from unittest.mock import patch
        from app import calculate
        with patch('app.calculate', wraps=calculate) as mock:
            r=self.run_sweep(y2='net_heat_kw')
            self.assertEqual(mock.call_count,3)
        other=self.run_sweep(y='net_heat_kw')
        self.assertEqual(r['rows2'],other['rows'])
        self.assertEqual(r['rows'],self.run_sweep()['rows'])
        self.assertEqual(r['y2_label'],'Тепло регенерации, кВт')
    def test_dual_axis_undefined_is_independent(self):
        r=self.run_sweep(x='circulation',y='outlet_point_c',y2='rich_pct',start=0,end=10,points=2)
        self.assertIsNotNone(r['rows'][0]['y'])
        self.assertIsNone(r['rows2'][0]['y'])
        self.assertEqual(r['rows2'][0]['status'],'undefined')
    def test_dual_axis_unreachable(self):
        r=self.run_sweep(case={'mode':'design'},x='target',y2='net_heat_kw',start=-10,end=-9,points=2)
        self.assertEqual(r['rows'],r['rows2'])
        self.assertTrue(all(p['y'] is None for p in r['rows2']))
    def test_dual_axis_scope_and_same_key_rejected(self):
        base=dict(case={},x='q',y='outlet_point_c',start=1,end=5,points=3)
        for extra in [dict(y2='outlet_point_c'),dict(y2='load_pct'),dict(y2='net_heat_kw',scope='a'),dict(y2='__dict__')]:
            self.assertEqual(self.client.post('/api/sweep',json={**base,**extra}).status_code,422)
    def test_scenario_schema_validation(self):
        r=self.client.post('/api/scenario/validate',json={'topology':'parallel','gas_split':65.3,'deg_split':61})
        self.assertEqual(r.status_code,200);self.assertEqual(r.json()['gas_split'],65.3);self.assertEqual(r.json()['trays_a'],10)
        for extra in [dict(lean_pct=10),dict(trays_a=3.5),dict(q=0),dict(unknown=1)]:
            self.assertEqual(self.client.post('/api/scenario/validate',json=extra).status_code,422)

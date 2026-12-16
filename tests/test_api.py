import unittest
from fastapi.testclient import TestClient
from app import app, Case, to_plant
from model.plant import solve_plant

class ApiTest(unittest.TestCase):
    def setUp(self): self.client=TestClient(app)
    def calc(self, **kw):
        r=self.client.post('/api/calculate',json=kw)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()
    def test_default_matches_kernel(self):
        p=self.calc()['plant']; ref=solve_plant(to_plant(Case()))
        self.assertAlmostEqual(p['outlet_point_c'],ref.outlet_point_c,10)
        self.assertAlmostEqual(p['water_kg_h'],ref.water_kg_h,10)
        self.assertEqual(len(p['lines'][0]['absorber']['stages']),10)
    def test_parallel_arbitrary_split(self):
        r=self.calc(topology='parallel',gas_split=65.3,deg_split=61,capacity_a=3.5,capacity_b=2,gas_min=60,gas_max=70)
        self.assertAlmostEqual(r['plant']['lines'][0]['gas_flow_std_m3_day'],3265000)
        self.assertAlmostEqual(r['plant']['lines'][1]['lean_flow_kg_h'],3900)
        self.assertEqual(len(r['plant']['lines']),2)
        self.assertAlmostEqual(r['nominal_window_pct'][0],60)
        self.assertAlmostEqual(r['nominal_window_pct'][1],70)
    def test_reserve_a_and_b(self):
        for k,i in [('reserve_a',0),('reserve_b',1)]:
            with self.subTest(k=k):
                p=self.calc(topology=k)['plant']; self.assertTrue(p['lines'][i]['active']);self.assertFalse(p['lines'][1-i]['active']);self.assertEqual(p['lines'][1-i]['lean_flow_kg_h'],0);self.assertFalse(p['capacity_ok'])
    def test_design_success(self):
        d=self.calc(mode='design',rich_min=96)
        self.assertEqual(d['design']['status'],'ok');self.assertTrue(d['plant']['target_met']);self.assertTrue(d['plant']['rich_ok'])
    def test_design_unreachable(self):
        d=self.calc(mode='design',target=-10)
        self.assertEqual(d['design']['status'],'unreachable')
    def test_search_concentration(self):
        d=self.calc(mode='design',concentration_search=True,rich_min=96,objective='min_heat')
        self.assertEqual(d['design']['status'],'ok');self.assertEqual(len(d['design']['concentration_candidates']),8)
    def test_invalid_share(self):
        r=self.client.post('/api/calculate',json={'topology':'parallel','gas_split':65,'gas_max':60});self.assertEqual(r.status_code,422)
    def test_invalid_payload(self):
        for d in [{'q':0},{'trays_a':1.5},{'lean_pct':99},{'unrecognised':1},{'inlet_point':45}]:
            self.assertEqual(self.client.post('/api/calculate',json=d).status_code,422,d)
    def test_zero_flow(self):
        p=self.calc(circulation=0)['plant'];self.assertEqual(p['water_kg_h'],0);self.assertAlmostEqual(p['inlet_point_c'],p['outlet_point_c'],10)
    def test_docs_static(self):
        self.assertIn('GasDehyd',self.client.get('/').text)
        self.assertEqual(self.client.get('/static/flowsheet.js').status_code,200)
        self.assertIn('MEGlobal',self.client.get('/api/methodology').json()['sources'])

if __name__=='__main__': unittest.main()

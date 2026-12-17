import unittest
from dataclasses import replace
from itertools import product
import numpy as np
from model.absorber import AbsorberInput, solve_absorber, ModelError, _solve_fractions
from model.thermodynamics import water_content_g_m3
from model.regenerator import solve_regenerator, sensible_enthalpy_kj_kg

class AbsorberTests(unittest.TestCase):
    def setUp(self):
        self.a = AbsorberInput(contact_temp_c=35)
        self.r = solve_absorber(self.a)
    def test_reference_case(self):
        self.assertAlmostEqual(self.r.outlet_point_c,-.5343626333,places=7)
        self.assertAlmostEqual(self.r.water_kg_h,114.3868130755,places=7)
        self.assertAlmostEqual(self.r.rich_pct,96.8916868725,places=7)
    def test_stage_balances_and_boundaries(self):
        r=self.r; stages=r.stages
        self.assertEqual(len(stages),self.a.trays)
        self.assertAlmostEqual(stages[0].lean_in_pct,self.a.lean_pct)
        self.assertAlmostEqual(stages[-1].gas_in_w,r.inlet_w)
        self.assertAlmostEqual(stages[0].gas_out_w,r.outlet_w)
        for s in stages:
            self.assertGreaterEqual(s.gas_out_w+1e-10,s.equilibrium_w)
            self.assertGreaterEqual(s.gas_in_w,s.gas_out_w)
            self.assertAlmostEqual((s.gas_in_w-s.gas_out_w)*self.a.q_std_m3_day/24000,s.water_kg_h,places=8)
            self.assertAlmostEqual(s.solution_out_kg_h-s.solution_in_kg_h,s.water_kg_h,places=8)
            self.assertAlmostEqual(s.lean_in_pct*s.solution_in_kg_h,s.rich_out_pct*s.solution_out_kg_h,places=7)
            self.assertAlmostEqual(s.gas_out_w,(1-self.a.efficiency)*s.gas_in_w+self.a.efficiency*s.equilibrium_w,places=8)
        for s,t in zip(stages,stages[1:]):
            self.assertAlmostEqual(s.gas_in_w,t.gas_out_w,places=10)
            self.assertAlmostEqual(s.rich_out_pct,t.lean_in_pct,places=10)
        self.assertAlmostEqual(sum(s.water_kg_h for s in stages),r.water_kg_h,places=8)
    def test_no_transfer(self):
        for kwargs in ({'lean_flow_kg_h':0},{'trays':0},{'efficiency':0}):
            r=solve_absorber(replace(self.a,**kwargs))
            self.assertEqual(r.water_kg_h,0)
            self.assertEqual(r.inlet_point_c,r.outlet_point_c)
    def test_no_transfer_keeps_inlet_guard(self):
        for kwargs in ({'lean_flow_kg_h':0},{'trays':0},{'efficiency':0}):
            with self.assertRaises(ModelError):
                solve_absorber(replace(self.a,gas_temp_c=45,contact_temp_c=35,inlet_point_c=40,**kwargs))
            r=solve_absorber(replace(self.a,**kwargs))
            self.assertEqual(r.status,'no_transfer')
            self.assertEqual(r.outlet_point_c,r.inlet_point_c)
    def test_equilibrium_stage(self):
        r=solve_absorber(replace(self.a,trays=1,efficiency=1))
        self.assertAlmostEqual(r.outlet_w,r.stages[0].equilibrium_w,places=10)
    def test_kremser_linear_limit(self):
        for A,n in product([.2,.7,1.,2.,10.],[1,3,10]):
            d=_solve_fractions(n,1.,lambda s:s/A)
            expected=1/(n+1) if A==1 else (A-1)/(A**(n+1)-1)
            self.assertAlmostEqual(1-float(np.sum(d)),expected,places=8)
    def test_monotonicity(self):
        r=self.r
        for kw in ({'lean_flow_kg_h':20000},{'trays':20},{'efficiency':.4}):
            self.assertLess(solve_absorber(replace(self.a,**kw)).outlet_w,r.outlet_w)
        self.assertGreater(solve_absorber(replace(self.a,q_std_m3_day=10e6)).outlet_w,r.outlet_w)
        self.assertGreater(solve_absorber(replace(self.a,lean_pct=96)).outlet_w,r.outlet_w)
    def test_scale_invariance(self):
        r=solve_absorber(replace(self.a,q_std_m3_day=2*self.a.q_std_m3_day,lean_flow_kg_h=2*self.a.lean_flow_kg_h))
        self.assertAlmostEqual(r.outlet_w,self.r.outlet_w,places=10)
        self.assertAlmostEqual(r.water_kg_h,2*self.r.water_kg_h,places=8)
    def test_inlet_not_saturated(self):
        r=solve_absorber(replace(self.a,inlet_point_c=15))
        self.assertLess(r.water_kg_h,self.r.water_kg_h)
        self.assertAlmostEqual(r.inlet_w,water_content_g_m3(15,5e6))
    def test_invalid_regimes(self):
        for kw in ({'lean_pct':99},{'trays':1.5},{'inlet_point_c':31},{'inlet_point_c':-20},{'contact_temp_c':20},{'q_std_m3_day':0},{'efficiency':float('nan')}):
            with self.assertRaises(ModelError): solve_absorber(replace(self.a,**kw))
    def test_correlation_domain(self):
        with self.assertRaisesRegex(ModelError,'ниже 50'):
            solve_absorber(AbsorberInput(q_std_m3_day=10e6,lean_flow_kg_h=100,contact_temp_c=30))
    def test_heat_and_regeneration(self):
        r=solve_regenerator([self.r],rich_temp_c=35)
        self.assertAlmostEqual(r.water_kg_h,self.r.water_kg_h)
        self.assertAlmostEqual(r.rich_flow_kg_h-r.lean_flow_kg_h,r.water_kg_h,places=8)
        self.assertAlmostEqual(r.lean_pct,98.)
        self.assertAlmostEqual(r.rich_pct,self.r.rich_pct)
        self.assertAlmostEqual(r.net_heat_kw,r.gross_sensible_kw-r.recovered_kw+r.evaporation_kw)
        self.assertGreater(solve_regenerator([self.r],recovery_fraction=0).net_heat_kw,r.net_heat_kw)
    def test_cp_reference(self):
        self.assertAlmostEqual(sensible_enthalpy_kj_kg(100,30,40),4.1868*(.53375+.00081244*35)*10)
    def test_shared_regenerator(self):
        r2=solve_absorber(replace(self.a,q_std_m3_day=2e6,lean_flow_kg_h=4000))
        r=solve_regenerator([self.r,r2]); self.assertAlmostEqual(r.water_kg_h,self.r.water_kg_h+r2.water_kg_h)
        self.assertAlmostEqual(r.lean_pct,98)
        with self.assertRaises(ModelError): solve_regenerator([self.r,solve_absorber(replace(self.a,lean_pct=97))])
    def test_zero_regenerator(self):
        r=solve_regenerator([solve_absorber(replace(self.a,lean_flow_kg_h=0))]); self.assertEqual(r.net_heat_kw,0); self.assertIsNone(r.rich_pct)

if __name__=='__main__': unittest.main()

import unittest
from dataclasses import replace
from model.absorber import ModelError, AbsorberInput, solve_absorber
from model.plant import single_line, parallel_lines, reserve_line, solve_plant
from model.solver import design_plant
from model.thermodynamics import point_from_content

class PlantTests(unittest.TestCase):
    def test_single_equals_p2(self):
        p=single_line(); r=solve_plant(p); a=solve_absorber(p.feed)
        self.assertAlmostEqual(r.outlet_w,a.outlet_w,12)
        self.assertAlmostEqual(r.water_kg_h,a.water_kg_h,9)
    def test_parallel_symmetric(self):
        a=solve_plant(single_line()); b=solve_plant(parallel_lines())
        self.assertAlmostEqual(a.outlet_point_c,b.outlet_point_c,10)
        self.assertAlmostEqual(a.water_kg_h,b.water_kg_h,8)
        self.assertAlmostEqual(a.regenerator.net_heat_kw,b.regenerator.net_heat_kw,8)
        self.assertTrue(b.capacity_ok)
        for l in b.lines: self.assertAlmostEqual(l.load_pct,100)
    def test_unequal_mixing(self):
        p=parallel_lines(gas_split=.7,deg_split=.3); r=solve_plant(p)
        a,b=[l.absorber for l in r.lines]
        expected=.7*a.outlet_w+.3*b.outlet_w
        self.assertAlmostEqual(r.outlet_w,expected,12)
        self.assertAlmostEqual(r.outlet_point_c,point_from_content(expected,5e6),10)
        self.assertNotAlmostEqual(r.outlet_point_c,.7*a.outlet_point_c+.3*b.outlet_point_c,5)
        self.assertAlmostEqual(r.water_kg_h,a.water_kg_h+b.water_kg_h,9)
        self.assertAlmostEqual(r.regenerator.rich_pct,100*r.regenerator.pure_deg_kg_h/r.regenerator.rich_flow_kg_h,10)
        self.assertLess(r.balance_error_kg_h,1e-7); self.assertLess(r.deg_balance_error_kg_h,1e-7)
        self.assertFalse(r.capacity_ok)
    def test_reserve_both(self):
        for tag in ('А-101','А-102'):
            r=solve_plant(reserve_line(parallel_lines(),tag))
            active=[l for l in r.lines if l.active]; off=[l for l in r.lines if not l.active]
            self.assertEqual(active[0].tag,tag); self.assertEqual(active[0].load_pct,200)
            self.assertIsNone(off[0].absorber); self.assertEqual(off[0].lean_flow_kg_h,0)
            self.assertFalse(r.capacity_ok)
            self.assertAlmostEqual(r.outlet_w,solve_plant(single_line()).outlet_w,12)
    def test_reserve_at_half_load(self):
        r=solve_plant(reserve_line(parallel_lines(AbsorberInput(q_std_m3_day=2.5e6,contact_temp_c=35)), 'А-102'))
        self.assertTrue(r.capacity_ok)
    def test_bypass_no_solvent(self):
        r=solve_plant(parallel_lines(deg_split=0))
        self.assertEqual(r.lines[0].absorber.water_kg_h,0)
        self.assertAlmostEqual(r.lines[0].absorber.outlet_w,r.inlet_w,12)
    def test_rich_limit_not_assumed_without_deg(self):
        r=solve_plant(parallel_lines(deg_split=0,rich_min_pct=96))
        self.assertFalse(r.rich_ok)
        self.assertTrue(any('без подачи ДЭГ' in w for w in r.warnings))
        p=reserve_line(parallel_lines(rich_min_pct=96),'А-101')
        self.assertTrue(solve_plant(p).rich_ok)
    def test_no_circulation(self):
        r=solve_plant(parallel_lines(AbsorberInput(lean_flow_kg_h=0,contact_temp_c=35)))
        self.assertEqual(r.water_kg_h,0); self.assertAlmostEqual(r.outlet_point_c,30,10)
        self.assertEqual(r.regenerator.net_heat_kw,0)
    def test_regenerator_capacity(self):
        r=solve_plant(single_line(regenerator_capacity_kg_h=5000))
        self.assertFalse(r.capacity_ok)
    def test_invalid_splits(self):
        for a,b in ((1.2,.5),(.5,-1),(0,.5),(float('nan'),.5)):
            with self.assertRaises(ModelError): solve_plant(parallel_lines(gas_split=a,deg_split=b))
        p=parallel_lines()
        for line in (replace(p.lines[0],active=False),replace(p.lines[0],gas_fraction=.4),replace(p.lines[0],trays=-1)):
            with self.assertRaises(ModelError): solve_plant(replace(p,lines=(line,p.lines[1])))
    def test_different_trays(self):
        p=parallel_lines(); p=replace(p,lines=(replace(p.lines[0],trays=5),p.lines[1]))
        a,b=solve_plant(p).lines; self.assertGreater(a.absorber.outlet_w,b.absorber.outlet_w)

class DesignTests(unittest.TestCase):
    def test_inverse_fixed(self):
        p=single_line(); d=design_plant(p)
        self.assertEqual(d.status,'ok'); self.assertTrue(d.plant.target_met)
        self.assertAlmostEqual(d.plant.outlet_point_c,p.target_point_c,places=2)
        lower=replace(p,feed=replace(p.feed,lean_flow_kg_h=d.plant.lean_flow_kg_h-.11))
        self.assertFalse(solve_plant(lower).target_met)
    def test_inverse_parallel(self):
        a=design_plant(single_line()); b=design_plant(parallel_lines())
        self.assertEqual(b.status,'ok'); self.assertAlmostEqual(a.plant.lean_flow_kg_h,b.plant.lean_flow_kg_h,7)
    def test_equilibrium_and_stage_limits(self):
        for target,word in ((-10,'равновесного'),(-1,'числе тарелок')):
            d=design_plant(single_line(target_point_c=target))
            self.assertEqual(d.status,'unreachable'); self.assertIn(word,d.message)
    def test_max_flow(self):
        d=design_plant(single_line(),max_flow_kg_h=200)
        self.assertEqual(d.status,'unreachable')
    def test_min_flow(self):
        d=design_plant(single_line(),min_flow_kg_h=2000)
        self.assertEqual(d.status,'ok'); self.assertEqual(d.plant.lean_flow_kg_h,2000)
    def test_rich_limit(self):
        p=single_line(rich_min_pct=96)
        d=design_plant(p); self.assertEqual(d.status,'ok'); self.assertTrue(d.plant.rich_ok)
        self.assertGreaterEqual(d.plant.lines[0].absorber.rich_pct,96-1e-8)
        self.assertGreater(d.plant.lean_flow_kg_h,design_plant(single_line()).plant.lean_flow_kg_h)
        self.assertFalse(solve_plant(replace(p,feed=replace(p.feed,lean_flow_kg_h=1000))).rich_ok)
    def test_concentration_grid(self):
        p=single_line(); d=design_plant(p,concentrations=[96,97,98]); self.assertEqual(d.status,'ok')
        self.assertEqual(d.plant.lean_pct,98); self.assertEqual(len(d.candidate_statuses),3)
        h=design_plant(p,concentrations=[96,97,98],objective='min_heat'); self.assertEqual(h.status,'ok')
        self.assertLessEqual(h.plant.regenerator.net_heat_kw,d.plant.regenerator.net_heat_kw+1e-9)
    def test_capacity_design(self):
        d=design_plant(reserve_line(parallel_lines(),'А-101')); self.assertEqual(d.status,'capacity_exceeded')
        d=design_plant(single_line(regenerator_capacity_kg_h=200)); self.assertEqual(d.status,'unreachable')
    def test_already_dry(self):
        d=design_plant(single_line(target_point_c=35)); self.assertEqual(d.status,'ok'); self.assertEqual(d.plant.lean_flow_kg_h,0)
    def test_unsupported_not_unreachable(self):
        p=single_line(AbsorberInput(inlet_point_c=-20,contact_temp_c=35),target_point_c=-25)
        # A drying-only model cannot treat humidification as a valid design.
        d=design_plant(p); self.assertNotEqual(d.status,'ok')
    def test_invalid_bounds(self):
        with self.assertRaises(ModelError): design_plant(single_line(),max_flow_kg_h=-1)

if __name__=='__main__': unittest.main()

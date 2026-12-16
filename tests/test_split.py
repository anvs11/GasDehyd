import unittest
from dataclasses import replace
from model.absorber import ModelError, AbsorberInput
from model.plant import (SplitLimits, parallel_lines, nominal_gas_split_interval,
                         solve_plant, reserve_line)
from model.solver import design_plant


class SplitTests(unittest.TestCase):
    def test_custom_independent_fraction_and_balance(self):
        p=parallel_lines(gas_split=.65,deg_split=.61,capacity_a=3.5e6,capacity_b=2e6,
                         split_limits=SplitLimits((.6,.7),(.55,.65)))
        r=solve_plant(p)
        self.assertAlmostEqual(r.lines[0].gas_flow_std_m3_day,3.25e6)
        self.assertAlmostEqual(r.lines[1].gas_flow_std_m3_day,1.75e6)
        self.assertAlmostEqual(r.lines[0].lean_flow_kg_h,6100)
        self.assertAlmostEqual(r.lines[1].lean_flow_kg_h,3900)
        self.assertTrue(r.capacity_ok)
        self.assertLess(r.balance_error_kg_h,1e-7)
        self.assertLess(r.deg_balance_error_kg_h,1e-7)

    def test_proportional(self):
        p=parallel_lines(gas_split=.653,deg_split=None)
        self.assertEqual(p.lines[0].deg_fraction,.653)
        self.assertAlmostEqual(p.lines[1].deg_fraction,.347)
        self.assertAlmostEqual(solve_plant(p).outlet_point_c,solve_plant(parallel_lines()).outlet_point_c,9)

    def test_limit_enforced_in_both_solvers(self):
        for p in (parallel_lines(gas_split=.65,split_limits=SplitLimits(gas=(.3,.6))),
                  parallel_lines(deg_split=.65,split_limits=SplitLimits(deg=(.3,.6)))):
            for fn in (solve_plant,design_plant):
                with self.assertRaises(ModelError): fn(p)

    def test_invalid_bounds(self):
        for bounds in ((.8,.2),(-.1,.5),(.2,1.1),(float('nan'),1),(.1,)):
            p=parallel_lines(split_limits=SplitLimits(gas=bounds))
            with self.assertRaises(ModelError): solve_plant(p)
            with self.assertRaises(ModelError): nominal_gas_split_interval(p)

    def test_nominal_window(self):
        p=parallel_lines(capacity_a=3.5e6,capacity_b=2e6,split_limits=SplitLimits(gas=(.55,.65)))
        a,b=nominal_gas_split_interval(p)
        self.assertAlmostEqual(a,.6); self.assertAlmostEqual(b,.65)
        self.assertEqual(nominal_gas_split_interval(parallel_lines()),(.5,.5))
        self.assertIsNone(nominal_gas_split_interval(parallel_lines(capacity_a=2e6,capacity_b=2e6)))
        self.assertIsNone(nominal_gas_split_interval(parallel_lines(split_limits=SplitLimits(gas=(.6,.7)))))

    def test_overload_warns_not_clips(self):
        r=solve_plant(parallel_lines(gas_split=.65,deg_split=.61))
        self.assertFalse(r.capacity_ok)
        self.assertAlmostEqual(r.lines[0].load_pct,130)
        self.assertTrue(r.warnings)

    def test_endpoints_and_conflicting_splits(self):
        for gas in (0.,1.):
            r=solve_plant(parallel_lines(gas_split=gas,deg_split=None))
            self.assertEqual(sum(l.active for l in r.lines),1)
            off=next(l for l in r.lines if not l.active)
            self.assertEqual(off.lean_flow_kg_h,0)
            self.assertIsNone(off.absorber)
        with self.assertRaises(ModelError): solve_plant(parallel_lines(gas_split=0,deg_split=.1))

    def test_reserve_bypasses_normal_bounds_only(self):
        p=parallel_lines(split_limits=SplitLimits((.4,.6),(.4,.6)))
        r=solve_plant(reserve_line(p,'А-102'))
        self.assertFalse(r.capacity_ok)
        self.assertEqual(r.lines[1].gas_fraction,1)
        self.assertEqual(r.lines[0].deg_fraction,0)

    def test_custom_inverse(self):
        p=parallel_lines(gas_split=.65,deg_split=.61,capacity_a=3.5e6,capacity_b=2e6,
                         split_limits=SplitLimits((.6,.7),(.55,.65)),rich_min_pct=96)
        d=design_plant(p)
        self.assertEqual(d.status,'ok')
        self.assertTrue(d.plant.target_met and d.plant.rich_ok and d.plant.capacity_ok)
        self.assertAlmostEqual(d.plant.lines[0].gas_fraction,.65)
        self.assertAlmostEqual(d.plant.lines[0].deg_fraction,.61)

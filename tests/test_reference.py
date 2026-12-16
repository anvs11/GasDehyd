import unittest
from model.thermodynamics import (saturation_pressure, frost_or_dew_point,
    equilibrium_point, water_content_g_m3, point_from_content)
from model.mass_balance import (removed_water_kg_h, rich_concentration_pct,
    minimum_lean_flow_kg_h, mix_gas_content)

class ReferenceTests(unittest.TestCase):
    def test_lecture_water_pressure(self):
        self.assertAlmostEqual(saturation_pressure(30)/1000, 4.24, delta=.01)
        self.assertAlmostEqual(saturation_pressure(-10)/1000, .26, delta=.002)
    def test_lecture_moisture(self):
        self.assertAlmostEqual(water_content_g_m3(30,5e6), .64, delta=.005)
        self.assertAlmostEqual(water_content_g_m3(-10,5e6), .04, delta=.002)
    def test_meglobal(self):
        self.assertAlmostEqual(equilibrium_point(98,30), -7.3331, places=4)
        self.assertLess(equilibrium_point(98,30),equilibrium_point(96,30))
    def test_inversion(self):
        for t in [-70,-10,0,.01,5,30,50]:
            self.assertAlmostEqual(frost_or_dew_point(saturation_pressure(t)),t,delta=.00001)
            self.assertAlmostEqual(point_from_content(water_content_g_m3(t,5e6),5e6),t,delta=.00001)
    def test_lecture_mass_balance(self):
        self.assertAlmostEqual(removed_water_kg_h(5e6,.64,.04),125)
    def test_exact_balance(self):
        l=minimum_lean_flow_kg_h(125,99,96)
        self.assertAlmostEqual(l,4000)
        self.assertAlmostEqual(rich_concentration_pct(l,99,125),96)
    def test_mixing(self):
        self.assertAlmostEqual(mix_gas_content([(3e6,.2),(2e6,.4)]),.28)
        self.assertAlmostEqual(mix_gas_content([(5e6,.2),(0,.9)]),.2)
    def test_reject_invalid(self):
        for func,args in [(equilibrium_point,(100,30)),(equilibrium_point,(98,51)),(water_content_g_m3,(30,1)),(removed_water_kg_h,(1,.1,.2)),(minimum_lean_flow_kg_h,(1,96,98)),(mix_gas_content,([(0,1)],))]:
            with self.assertRaises(ValueError): func(*args)

if __name__ == '__main__': unittest.main()

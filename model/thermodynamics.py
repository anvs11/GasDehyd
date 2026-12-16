"""GasDehyd: verified reference correlations; ideal gas approximation."""
from math import exp, isfinite

R = 8.314462618  # J/(mol K)
M_WATER = 18.01528  # g/mol
STD_T = 293.15  # K
STD_P = 101325.0  # Pa
W_FACTOR = STD_P / (R * STD_T) * M_WATER  # g/m3 dry gas per mol/mol
# MEGlobal DEG Product Guide, 2024, Fig. 10, p. 20. Mass % DEG.
DEG_COEFFS = {50: (-3.1257, 1.00710), 60: (-5.0603, .97853),
              70: (-7.1426, .96426), 80: (-10.127, .95719),
              90: (-16.857, .93572), 95: (-22.731, .82862),
              98: (-31.334, .80003), 99: (-35.064, .69450),
              99.5: (-41.845, .62866)}


def saturation_pressure(t_c: float) -> float:
    """Pa; stable condensed phase: ice below triple point, liquid above.
    IAPWS SR1-86(1992) eq. 1; Wagner et al. (2011) eq. 4, table 3.
    Restricted to the engineering range -80 to 165 C.
    """
    if not isfinite(t_c) or not -80 <= t_c <= 165:
        raise ValueError('Temperature outside -80..165 C')
    t = t_c + 273.15
    if t < 273.16:
        theta = t / 273.16
        return 611.657 * exp(sum(a * theta**b for a, b in
            [(-21.2144006, .00333333333), (27.3203819, 1.20666667),
             (-6.10598130, 1.70333333)]) / theta)
    tau = 1 - t / 647.096
    return 22.064e6 * exp(647.096 / t * sum(a * tau**b for a,b in
        [(-7.85951783, 1), (1.84408259, 1.5), (-11.7866497, 3),
         (22.6807411, 3.5), (-15.9618719, 4), (1.80122502, 7.5)]))


def frost_or_dew_point(partial_pressure_pa: float) -> float:
    """Invert reference saturation pressure. Raises if outside supported range."""
    if not isfinite(partial_pressure_pa) or not saturation_pressure(-80) <= partial_pressure_pa <= saturation_pressure(165):
        raise ValueError('Partial pressure outside inversion domain')
    lo, hi = -80., 165.
    for _ in range(60):
        mid = (lo + hi) / 2
        if saturation_pressure(mid) < partial_pressure_pa:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def equilibrium_point(deg_pct: float, contact_c: float) -> float:
    """MEGlobal Fig. 10; interpolate A and B. Not high-pressure VLE.
    Working contact range 10..50 C; 50..99.5 wt% table coverage;
    actual lean DEG operation limited separately to 96..98 wt%.
    """
    if not isfinite(contact_c) or not 10 <= contact_c <= 50:
        raise ValueError('Contact temperature outside 10..50 C')
    if not isfinite(deg_pct) or not 50 <= deg_pct <= 99.5:
        raise ValueError('DEG concentration outside correlation coverage')
    keys = sorted(DEG_COEFFS)
    if deg_pct in DEG_COEFFS:
        a, b = DEG_COEFFS[deg_pct]
    else:
        lo, hi = next((lo, hi) for lo, hi in zip(keys, keys[1:]) if lo < deg_pct < hi)
        f = (deg_pct-lo)/(hi-lo)
        a, b = [v + f*(w-v) for v,w in zip(DEG_COEFFS[lo], DEG_COEFFS[hi])]
    return a + b*contact_c


def dry_ratio(partial_pressure_pa: float, total_pressure_pa: float) -> float:
    """Y = mol water/mol dry gas, P absolute in Pa."""
    if not all(map(isfinite, (partial_pressure_pa, total_pressure_pa))) or not 0 <= partial_pressure_pa < total_pressure_pa:
        raise ValueError('Require 0 <= partial pressure < absolute pressure')
    return partial_pressure_pa / (total_pressure_pa-partial_pressure_pa)


def water_content_g_m3(point_c: float, pressure_pa: float) -> float:
    """Grams water per dry standard m3 (20 C, 101325 Pa)."""
    return W_FACTOR * dry_ratio(saturation_pressure(point_c), pressure_pa)


def point_from_content(w_g_m3: float, pressure_pa: float) -> float:
    if not isfinite(w_g_m3) or w_g_m3 <= 0 or not isfinite(pressure_pa) or pressure_pa <= 0:
        raise ValueError('Positive water content and absolute pressure required')
    y_ratio = w_g_m3 / W_FACTOR
    return frost_or_dew_point(pressure_pa * y_ratio/(1+y_ratio))

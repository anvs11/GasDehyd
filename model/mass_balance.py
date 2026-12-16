"""Water and DEG balances; steady state, no glycol losses."""
from math import isfinite


def removed_water_kg_h(q_dry_std_m3_day, w_in, w_out):
    if not all(map(isfinite,(q_dry_std_m3_day,w_in,w_out))) or q_dry_std_m3_day < 0 or not 0 <= w_out <= w_in:
        raise ValueError('Invalid flow or moisture contents')
    return q_dry_std_m3_day*(w_in-w_out)/24000


def rich_concentration_pct(lean_flow_kg_h, lean_pct, water_kg_h):
    if not all(map(isfinite,(lean_flow_kg_h,lean_pct,water_kg_h))) or lean_flow_kg_h <= 0 or not 0 < lean_pct <= 100 or water_kg_h < 0:
        raise ValueError('Invalid glycol or water flow')
    return lean_flow_kg_h*lean_pct/(lean_flow_kg_h+water_kg_h)


def minimum_lean_flow_kg_h(water_kg_h, lean_pct, rich_limit_pct):
    """Minimum from allowable rich concentration, not VLE minimum."""
    if not all(map(isfinite,(water_kg_h,lean_pct,rich_limit_pct))) or water_kg_h < 0 or not 0 < rich_limit_pct < lean_pct <= 100:
        raise ValueError('Invalid water load or concentration limits')
    return water_kg_h*rich_limit_pct/(lean_pct-rich_limit_pct)


def mix_gas_content(streams):
    """Flow-weighted W on common dry standard basis; no condensation assumed."""
    streams = list(streams)
    if not streams or any(not all(map(isfinite,(q,w))) or q<0 or w<0 for q,w in streams):
        raise ValueError('Invalid streams')
    q_total = sum(q for q,w in streams)
    if q_total <= 0:
        raise ValueError('No gas flow')
    return sum(q*w for q,w in streams)/q_total

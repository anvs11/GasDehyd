"""Steady state regeneration water balance and indicative sensible/latent heat."""
from dataclasses import dataclass
from math import isfinite
from .absorber import AbsorberResult, ModelError

# MEGlobal 2024 Fig. 8, p.18; cp in Btu/(lb °F), T in °C.
CP_COEFFS={10:(.97005,.00013337),30:(.88588,.00059290),50:(.76730,.0011530),70:(.67050,.0011569),90:(.58960,.00087088),100:(.53375,.00081244)}
BTU_TO_KJ_KG_K=4.1868  # IT Btu

def cp_coeffs(c):
    if not isfinite(c) or not 10<=c<=100: raise ModelError('Концентрация за пределами таблицы теплоёмкости.')
    if c in CP_COEFFS: return CP_COEFFS[c]
    lo,hi=next((lo,hi) for lo,hi in zip(sorted(CP_COEFFS),sorted(CP_COEFFS)[1:]) if lo<c<hi)
    f=(c-lo)/(hi-lo)
    return tuple(x+f*(y-x) for x,y in zip(CP_COEFFS[lo],CP_COEFFS[hi]))

def sensible_enthalpy_kj_kg(c,t_in,t_out):
    """Integral cp dT; hold cp(150 C) constant above chart coverage."""
    if not all(map(isfinite,(t_in,t_out))) or not 10<=t_in<=t_out<=165:
        raise ModelError('Неподдерживаемые температуры нагрева.')
    a,b=cp_coeffs(c)
    lo,hi=min(t_in,150),min(t_out,150)
    return BTU_TO_KJ_KG_K*(a*(hi-lo)+b*(hi**2-lo**2)/2+(a+150*b)*max(0,t_out-max(150,t_in)))

@dataclass(frozen=True)
class RegeneratorResult:
    water_kg_h: float
    pure_deg_kg_h: float
    rich_flow_kg_h: float
    rich_pct: float | None
    lean_flow_kg_h: float
    lean_pct: float | None
    gross_sensible_kw: float
    recovered_kw: float
    evaporation_kw: float
    net_heat_kw: float
    warnings: tuple[str,...]


def solve_regenerator(results, rich_temp_c=30., regeneration_temp_c=160., recovery_fraction=.6, latent_kj_kg=2257.):
    results=tuple(results)
    if not results or not all(map(isfinite,(rich_temp_c,regeneration_temp_c,recovery_fraction,latent_kj_kg))) or not 10<=rich_temp_c<=50 or not 150<=regeneration_temp_c<=165 or not 0<=recovery_fraction<=.9 or latent_kj_kg<=0:
        raise ModelError('Некорректные параметры приближённой модели регенерации.')
    active=[r for r in results if r.lean_flow_kg_h>0]
    if active and any(abs(r.lean_pct-active[0].lean_pct)>1e-9 for r in active):
        raise ModelError('Общий регенератор требует одинаковой концентрации тощего ДЭГ на всех линиях.')
    lean=sum(r.lean_flow_kg_h for r in results)
    deg=sum(r.lean_flow_kg_h*r.lean_pct/100 for r in results)
    water=sum(r.water_kg_h for r in results)
    rich=lean+water
    cr=100*deg/rich if rich else None
    cl=100*deg/lean if lean else None
    sensible=rich*sensible_enthalpy_kj_kg(cr,rich_temp_c,regeneration_temp_c)/3600 if rich else 0.
    recovered=recovery_fraction*sensible
    evaporation=water*latent_kj_kg/3600
    warnings=['Тепловая оценка: без теплот смешения, потерь, флегмы и паров ДЭГ; концентрация тощего раствора задана, а не рассчитана по VLE десорбера.','Доля рекуперации задана от чувствительного тепла; это не расчёт теплообменника. Теплота испарения — приближение для воды около 100 °C.']
    if regeneration_temp_c>150: warnings.append('Выше 150 °C теплоёмкость принята постоянной по последней точке графика MEGlobal; это допущение.')
    return RegeneratorResult(water,deg,rich,cr,lean,cl,sensible,recovered,evaporation,sensible-recovered+evaporation,tuple(warnings))

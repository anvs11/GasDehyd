"""Isothermal counter-current DEG absorber; water-only mass transfer."""
from dataclasses import dataclass
from math import isfinite
import numpy as np
from scipy.optimize import root, least_squares
from .thermodynamics import equilibrium_point, water_content_g_m3, point_from_content

class ModelError(ValueError):
    """Invalid or unsupported physical regime."""

class CorrelationDomainError(ModelError):
    """Converged rich concentration outside the DEG equilibrium table."""

@dataclass(frozen=True)
class AbsorberInput:
    q_std_m3_day: float = 5e6
    pressure_mpa: float = 5.
    gas_temp_c: float = 30.
    inlet_point_c: float | None = None  # None = saturated
    contact_temp_c: float = 30.
    lean_pct: float = 98.
    lean_flow_kg_h: float = 10000.
    trays: int = 10
    efficiency: float = .30

@dataclass(frozen=True)
class Stage:
    number: int  # top to bottom
    gas_in_w: float
    gas_out_w: float
    equilibrium_w: float
    lean_in_pct: float
    rich_out_pct: float
    solution_in_kg_h: float
    solution_out_kg_h: float
    water_kg_h: float

@dataclass(frozen=True)
class AbsorberResult:
    q_std_m3_day: float
    pressure_mpa: float
    inlet_point_c: float
    outlet_point_c: float
    equilibrium_point_c: float
    inlet_w: float
    outlet_w: float
    water_kg_h: float
    lean_flow_kg_h: float
    lean_pct: float
    rich_flow_kg_h: float
    rich_pct: float | None
    removal_pct: float
    depression_c: float
    stages: tuple[Stage, ...]
    balance_error_kg_h: float
    max_stage_error_kg_h: float
    status: str
    warnings: tuple[str, ...]


def _solve_fractions(n, efficiency, equilibrium):
    """d_j = removed fraction of available water, numbered top to bottom.
    equilibrium(cumulative fraction) returns normalized local equilibrium.
    Nonphysical trial values are allowed only during numerical iteration.
    """
    def residual(d):
        cum = np.cumsum(d)
        below = cum[-1] - cum
        return d - efficiency * (1 - below - np.array([equilibrium(s) for s in cum]))
    # Start with uniform uptake, then try the constrained residual solver.
    x0 = np.full(n, min(.5, efficiency*n/2)/n)
    sol = root(residual, x0, method='hybr', options={'xtol': 1e-10})
    d = sol.x
    if not (np.all(np.isfinite(d)) and np.max(np.abs(residual(d))) <= 1e-9 and np.min(d) >= -1e-9 and np.sum(d) <= 1+1e-9):
        sol = least_squares(residual, x0, bounds=(0, 1), ftol=1e-13, xtol=1e-13, gtol=1e-13, max_nfev=1000)
        d = sol.x
    if not (np.all(np.isfinite(d)) and np.max(np.abs(residual(d))) <= 1e-8 and np.min(d) >= -1e-8 and np.sum(d) <= 1+1e-8):
        raise ModelError('Ступенчатый расчёт не сошёлся к физическому решению.')
    return np.maximum(d, 0.)


def solve_absorber(a: AbsorberInput) -> AbsorberResult:
    numeric = (a.q_std_m3_day, a.pressure_mpa, a.gas_temp_c, a.contact_temp_c, a.lean_pct, a.lean_flow_kg_h, a.efficiency)
    if not all(map(isfinite, numeric)) or not 0 < a.q_std_m3_day <= 100e6 or not .1 <= a.pressure_mpa <= 15 or not 10 <= a.gas_temp_c <= 50 or not 10 <= a.contact_temp_c <= 50 or not 96 <= a.lean_pct <= 98 or not 0 <= a.lean_flow_kg_h <= 1e6 or not 0 <= a.efficiency <= 1 or type(a.trays) is not int or not 0 <= a.trays <= 40:
        raise ModelError('Исходные данные вне учебного диапазона модели (см. FORMULAS.md).')
    point = a.gas_temp_c if a.inlet_point_c is None else a.inlet_point_c
    if not isfinite(point) or not -80 <= point <= a.gas_temp_c:
        raise ModelError('Входная ТТР должна быть не выше температуры газа и не ниже −80 °C.')
    p = a.pressure_mpa*1e6
    w_in = water_content_g_m3(point, p)
    eq_point = equilibrium_point(a.lean_pct, a.contact_temp_c)
    w_eq = water_content_g_m3(eq_point, p)
    warnings = []
    if a.contact_temp_c < a.gas_temp_c+5:
        warnings.append('Не соблюдён ориентир лекции: температура тощего гликоля на 5–10 °C выше температуры газа; риск конденсации углеводородов не рассчитывается.')
    L = a.lean_flow_kg_h
    if L == 0 or a.trays == 0 or a.efficiency == 0:
        return AbsorberResult(a.q_std_m3_day,a.pressure_mpa,point,point,eq_point,w_in,w_in,0.,L,a.lean_pct,L,a.lean_pct if L else None,0.,0.,(),0.,0.,'no_transfer',tuple(warnings))
    if point > a.contact_temp_c + 1e-9:
        raise ModelError('ТТР входа выше температуры контакта: возможна конденсация, не описанная моделью.')
    if w_in < w_eq - 1e-12:
        raise ModelError('Газ суше равновесия над тощим ДЭГ: возможно увлажнение. Этот режим пока не поддерживается.')
    scale_w = max(0.,w_in-w_eq)
    scale_m = a.q_std_m3_day*scale_w/24000
    deg = L*a.lean_pct/100
    def concentration(s):
        return 100*deg/(L+scale_m*s)
    def equilibrium(s):
        # Clip only numerical trials; reject any converged out-of-domain profile.
        c = concentration(max(0.,s))
        return (water_content_g_m3(equilibrium_point(max(50.,c),a.contact_temp_c),p)-w_eq)/scale_w
    d = _solve_fractions(a.trays,a.efficiency,equilibrium) if scale_w > 1e-12 else np.zeros(a.trays)
    cumulative = np.cumsum(d)
    total = float(cumulative[-1]); water = scale_m*total
    if concentration(total) < 50-1e-8:
        raise CorrelationDomainError('Концентрация насыщенного ДЭГ ниже 50 %: за пределами равновесной корреляции.')
    stages=[]; errors=[]
    for i,di in enumerate(d):
        s = float(cumulative[i]); prev = s-float(di)
        c_in=concentration(prev); c_out=concentration(s)
        w_g_in=w_in-scale_w*(total-s)
        w_g_out=w_g_in-scale_w*float(di)
        we=water_content_g_m3(equilibrium_point(max(50.,c_out),a.contact_temp_c),p)
        dm=scale_m*float(di)
        err=abs(dm-a.efficiency*(w_g_in-we)*a.q_std_m3_day/24000)
        errors.append(err)
        if w_g_out < we-1e-9 or w_g_out > w_g_in+1e-9:
            raise ModelError('Нарушена физичность профиля абсорбера.')
        stages.append(Stage(i+1,w_g_in,w_g_out,we,c_in,c_out,L+scale_m*prev,L+scale_m*s,dm))
    w_out=stages[0].gas_out_w
    point_out=point_from_content(w_out,p)
    mass_error=abs(a.q_std_m3_day*(w_in-w_out)/24000-water)
    max_err=max(errors)
    if max(mass_error,max_err)>max(1e-8,scale_m*2e-8):
        raise ModelError('Невязка материального баланса или уравнения ступени выше допуска.')
    rich=concentration(total)
    if rich<90:
        warnings.append('Сильно разбавленный раствор (<90 % ДЭГ); проверьте применимость режима и регенерацию.')
    return AbsorberResult(a.q_std_m3_day,a.pressure_mpa,point,point_out,eq_point,w_in,w_out,water,L,a.lean_pct,L+water,rich,100*(w_in-w_out)/w_in,point-point_out,tuple(stages),mass_error,max_err,'ok',tuple(warnings))

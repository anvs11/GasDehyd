"""Bounded inverse design, fixed topology and fixed gas/solution fractions."""
from dataclasses import dataclass, replace
from math import isfinite
from .absorber import ModelError, CorrelationDomainError
from .plant import PlantInput, PlantResult, solve_plant, validate_plant
from .thermodynamics import equilibrium_point, water_content_g_m3, point_from_content

@dataclass(frozen=True)
class DesignResult:
    status: str  # ok / capacity_exceeded / unreachable / unsupported
    message: str
    plant: PlantResult | None
    equilibrium_limit_c: float | None
    finite_stage_limit_c: float | None
    evaluations: int
    flow_tolerance_kg_h: float
    concentration_candidates: tuple[float,...] = ()
    candidate_statuses: tuple[str,...] = ()


def design_fixed_concentration(p: PlantInput, max_flow_kg_h=50000., min_flow_kg_h=0., flow_tolerance_kg_h=.1) -> DesignResult:
    """Minimum feasible total solution flow at a fixed concentration/split.
    Assumes monotone drying vs circulation in the supported DEG domain.
    Bounds are explicit, not mechanical equipment design ratings.
    """
    validate_plant(p)
    if not all(map(isfinite,(max_flow_kg_h,min_flow_kg_h,flow_tolerance_kg_h))) or not 0<=min_flow_kg_h<=max_flow_kg_h<=1e6 or not 0<flow_tolerance_kg_h<=100:
        raise ModelError('Некорректные границы поиска расхода ДЭГ.')
    f=p.feed; count=0; eq_limit=stage_limit=None
    def evaluate(flow):
        nonlocal count
        count+=1
        return solve_plant(replace(p,feed=replace(f,lean_flow_kg_h=flow)))
    def result(status,message,r=None):
        return DesignResult(status,message,r,eq_limit,stage_limit,count,flow_tolerance_kg_h)
    # Zero-flow reference validates gas state and distinguishes an already compliant feed.
    baseline=evaluate(0.)
    pin=f.pressure_mpa*1e6; w0=baseline.inlet_w
    eq=water_content_g_m3(equilibrium_point(f.lean_pct,f.contact_temp_c),pin)
    ideal=stage=0.
    for l in p.lines:
        transfer=l.deg_fraction>0 and l.trays>0 and l.efficiency>0
        ideal+=l.gas_fraction*(min(w0,eq) if transfer else w0)
        stage+=l.gas_fraction*(min(w0,eq)+(w0-min(w0,eq))*(1-l.efficiency)**l.trays if transfer else w0)
    eq_limit=point_from_content(ideal,pin); stage_limit=point_from_content(stage,pin)
    if not baseline.capacity_ok:
        return result('capacity_exceeded','Расход газа превышает заданную проектную производительность линии.',baseline)
    if baseline.target_met and min_flow_kg_h==0:
        return result('ok','Входной газ уже соответствует целевой ТТР; циркуляция не требуется.',baseline)
    if p.target_point_c<eq_limit-1e-7:
        return result('unreachable','Цель ниже равновесного предела при заданной концентрации ДЭГ.',baseline)
    if p.target_point_c<stage_limit-1e-7:
        return result('unreachable','Цель ниже предела при заданных числе тарелок и КПД даже без разбавления ДЭГ.',baseline)
    if p.regenerator_capacity_kg_h is not None:
        max_flow_kg_h=min(max_flow_kg_h,p.regenerator_capacity_kg_h)
    if min_flow_kg_h>max_flow_kg_h:
        return result('capacity_exceeded','Минимальный заданный расход выше проектного предела регенератора.',baseline)
    try:
        high=evaluate(max_flow_kg_h)
    except ModelError as e:
        return result('unsupported',f'Верхняя граница не рассчитана: {e}')
    if not high.target_met or not high.rich_ok:
        return result('unreachable','При максимально допустимой циркуляции не достигнута целевая ТТР или нижний предел концентрации насыщенного ДЭГ.',high)
    lo,hi=min_flow_kg_h,max_flow_kg_h
    # Invalid low concentrations are outside correlation coverage, not physical predictions.
    try:
        low=baseline if lo==0 else evaluate(lo)
    except CorrelationDomainError:
        low=None
    except ModelError as e:
        return result('unsupported',f'Нижняя граница не рассчитана: {e}',high)
    if low is not None and low.target_met and low.rich_ok:
        return result('ok','Цель достигнута на нижней заданной границе циркуляции.',low)
    while hi-lo>flow_tolerance_kg_h:
        mid=(lo+hi)/2
        try:
            trial=evaluate(mid)
        except CorrelationDomainError:
            lo=mid; continue
        except ModelError as e:
            return result('unsupported',f'Поиск не подтверждён: {e}',high)
        if trial.target_met and trial.rich_ok:
            hi=mid; high=trial
        else:
            lo=mid
    return result('ok','Найдена минимальная циркуляция в заданных границах с указанным допуском.',high)


def design_plant(p: PlantInput, *, concentrations=None, objective='min_flow', max_flow_kg_h=50000., min_flow_kg_h=0., flow_tolerance_kg_h=.1) -> DesignResult:
    """Optionally compare a finite, explicit grid of lean concentrations.
    min_heat compares heat at minimum circulation for each concentration,
    not a full continuous multi-variable energy optimization.
    """
    if objective not in ('min_flow','min_heat'):
        raise ModelError('Неизвестный критерий проектного подбора.')
    cs=(p.feed.lean_pct,) if concentrations is None else tuple(sorted(set(concentrations)))
    if not 1<=len(cs)<=41 or any(not isfinite(c) or not 96<=c<=98 or (p.rich_min_pct is not None and c<=p.rich_min_pct) for c in cs):
        raise ModelError('Задайте 1–41 концентрацию в диапазоне 96–98%, выше нижнего предела насыщенного раствора.')
    rs=[design_fixed_concentration(replace(p,feed=replace(p.feed,lean_pct=c)),max_flow_kg_h,min_flow_kg_h,flow_tolerance_kg_h) for c in cs]
    valid=[r for r in rs if r.status=='ok' and r.plant is not None]
    if valid:
        best=min(valid,key=lambda r:(r.plant.lean_flow_kg_h if objective=='min_flow' else r.plant.regenerator.net_heat_kw,r.plant.lean_pct))
        if len(cs)>1:
            best=replace(best,message=best.message+' Выбран лучший из рассчитанных вариантов концентрации по '+('минимуму циркуляции.' if objective=='min_flow' else 'минимуму оценочной тепловой нагрузки при минимальной циркуляции.'))
        if any(r.status=='unsupported' for r in rs):
            best=replace(best,message=best.message+' Некоторые кандидаты не подтверждены численно; глобальный минимум не гарантирован.')
    else:
        candidates=[r for r in rs if r.plant is not None]
        best=min(candidates,key=lambda r:r.plant.outlet_point_c) if candidates else rs[0]
        if any(r.status=='unsupported' for r in rs):
            best=replace(best,status='unsupported',message='Не все кандидаты удалось проверить; достижимость не доказана. '+best.message)
    return replace(best,evaluations=sum(r.evaluations for r in rs),concentration_candidates=cs,candidate_statuses=tuple(r.status for r in rs))

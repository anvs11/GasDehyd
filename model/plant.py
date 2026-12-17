"""Steady-state network: common feed, parallel absorbers, common regeneration.
All flow fractions are on dry standard gas / lean solution mass bases.
"""
from dataclasses import dataclass, replace
from math import isfinite, isclose
from .absorber import AbsorberInput, AbsorberResult, ModelError, solve_absorber
from .mass_balance import mix_gas_content
from .thermodynamics import point_from_content
from .regenerator import RegeneratorResult, solve_regenerator

@dataclass(frozen=True)
class LineInput:
    tag: str
    gas_fraction: float
    deg_fraction: float
    trays: int = 10
    efficiency: float = .30
    capacity_std_m3_day: float = 2.5e6
    active: bool = True

@dataclass(frozen=True)
class SplitLimits:
    """User-selected share limits for A-101, on a 0..1 basis.
    A-102 always receives the complement; limits are for normal parallel mode.
    """
    gas: tuple[float, float] = (0., 1.)
    deg: tuple[float, float] = (0., 1.)

@dataclass(frozen=True)
class PlantInput:
    feed: AbsorberInput = AbsorberInput(contact_temp_c=35.)
    lines: tuple[LineInput, ...] = (LineInput('А-101',1.,1.,capacity_std_m3_day=5e6),)
    regeneration_temp_c: float = 160.
    recovery_fraction: float = .6
    target_point_c: float = 5.
    regenerator_capacity_kg_h: float | None = None  # optional nominal lean circulation
    rich_min_pct: float | None = None  # optional per-line operating limit
    split_limits: SplitLimits | None = None  # normal two-line operation only

@dataclass(frozen=True)
class LineResult:
    tag: str
    active: bool
    gas_fraction: float
    deg_fraction: float
    gas_flow_std_m3_day: float
    lean_flow_kg_h: float
    capacity_std_m3_day: float
    load_pct: float
    absorber: AbsorberResult | None

@dataclass(frozen=True)
class PlantResult:
    q_std_m3_day: float
    pressure_mpa: float
    inlet_point_c: float
    outlet_point_c: float
    inlet_w: float
    outlet_w: float
    water_kg_h: float
    removal_pct: float
    depression_c: float
    target_point_c: float
    target_met: bool
    capacity_ok: bool
    rich_ok: bool
    lean_flow_kg_h: float
    lean_pct: float
    lines: tuple[LineResult, ...]
    regenerator: RegeneratorResult
    balance_error_kg_h: float
    deg_balance_error_kg_h: float
    warnings: tuple[str, ...]


def single_line(feed: AbsorberInput = AbsorberInput(contact_temp_c=35.), **kwargs) -> PlantInput:
    return PlantInput(feed, (LineInput('А-101',1.,1.,feed.trays,feed.efficiency,5e6),), **kwargs)


def parallel_lines(feed: AbsorberInput = AbsorberInput(contact_temp_c=35.), gas_split=.5, deg_split=.5, *,
                   capacity_a=2.5e6, capacity_b=2.5e6, split_limits=None, **kwargs) -> PlantInput:
    """Independent A-101 gas and DEG shares; A-102 gets the complement.

    Pass deg_split=None to allocate DEG proportionally to gas. Capacity
    exceedance is diagnosed, not silently clipped. Explicit share limits are
    enforced by validate_plant before every calculation.
    """
    if deg_split is None:
        deg_split = gas_split
    return PlantInput(feed, (
        LineInput('А-101',gas_split,deg_split,feed.trays,feed.efficiency,capacity_a,
                  active=not (gas_split==0 and deg_split==0)),
        LineInput('А-102',1-gas_split,1-deg_split,feed.trays,feed.efficiency,capacity_b,
                  active=not (gas_split==1 and deg_split==1)),
    ), split_limits=split_limits, **kwargs)


def _check_split_limits(limits: SplitLimits):
    for name,bounds in (('газа',limits.gas),('ДЭГ',limits.deg)):
        if len(bounds)!=2 or not all(map(isfinite,bounds)) or not 0<=bounds[0]<=bounds[1]<=1:
            raise ModelError(f'Некорректные границы доли {name}: требуется 0 ≤ минимум ≤ максимум ≤ 1.')


def nominal_gas_split_interval(p: PlantInput) -> tuple[float,float] | None:
    """A-101 share window from nominal gas capacities and explicit gas limits.

    None means no allocation fits these constraints. Not a hydraulic check,
    not a solvent feasibility check; deliberately independent of current split.
    """
    if len(p.lines)!=2:
        raise ModelError('Диапазон распределения доступен для двух линий.')
    q=p.feed.q_std_m3_day
    a,b=(l.capacity_std_m3_day for l in p.lines)
    if not all(map(isfinite,(q,a,b))) or min(q,a,b)<=0:
        raise ModelError('Расход газа и проектные мощности должны быть положительными.')
    lo,hi=max(0.,1-b/q),min(1.,a/q)
    if p.split_limits is not None:
        _check_split_limits(p.split_limits)
        lo=max(lo,p.split_limits.gas[0]); hi=min(hi,p.split_limits.gas[1])
    if lo>hi+1e-12:
        return None
    if lo>hi:
        lo=hi=(lo+hi)/2
    return lo,hi


def reserve_line(plant: PlantInput, working_tag: str) -> PlantInput:
    """Switch off the other branch. No implicit capacity increase."""
    if len(plant.lines)!=2 or working_tag not in [l.tag for l in plant.lines]:
        raise ModelError('Для отключения нужна двухлинейная схема и существующая рабочая линия.')
    return replace(plant,split_limits=None,lines=tuple(replace(l,active=l.tag==working_tag,gas_fraction=float(l.tag==working_tag),deg_fraction=float(l.tag==working_tag)) for l in plant.lines))


def validate_plant(p: PlantInput):
    f=p.feed
    if not 1<=len(p.lines)<=2 or len({l.tag for l in p.lines})!=len(p.lines):
        raise ModelError('Требуются одна или две линии с уникальными обозначениями.')
    if not isfinite(p.target_point_c) or not -80<=p.target_point_c<=50:
        raise ModelError('Целевая ТТР вне диапазона −80…50 °C.')
    if not isfinite(f.q_std_m3_day) or not 0<f.q_std_m3_day<=100e6 or not isfinite(f.lean_flow_kg_h) or not 0<=f.lean_flow_kg_h<=1e6:
        raise ModelError('Некорректный суммарный расход газа или раствора.')
    if p.regenerator_capacity_kg_h is not None and (not isfinite(p.regenerator_capacity_kg_h) or p.regenerator_capacity_kg_h<=0):
        raise ModelError('Проектная циркуляция регенератора должна быть положительной.')
    if p.rich_min_pct is not None and (not isfinite(p.rich_min_pct) or not 50<=p.rich_min_pct<f.lean_pct):
        raise ModelError('Нижняя допустимая концентрация насыщенного ДЭГ должна быть от 50% до концентрации тощего раствора (не включая её).')
    for l in p.lines:
        if not l.tag or not all(map(isfinite,(l.gas_fraction,l.deg_fraction,l.efficiency,l.capacity_std_m3_day))) or not 0<=l.gas_fraction<=1 or not 0<=l.deg_fraction<=1 or l.capacity_std_m3_day<=0 or type(l.trays) is not int or not 0<=l.trays<=40 or not 0<=l.efficiency<=1:
            raise ModelError('Некорректные параметры линии '+l.tag)
        if not l.active and (l.gas_fraction or l.deg_fraction):
            raise ModelError('Отключённая линия не может получать газ или ДЭГ.')
        if l.gas_fraction==0 and l.deg_fraction>0:
            raise ModelError('Циркуляция ДЭГ через линию без газа не моделируется.')
    if p.split_limits is not None:
        if len(p.lines)!=2:
            raise ModelError('Ограничения долей предназначены для двух параллельных линий.')
        _check_split_limits(p.split_limits)
        for name,share,bounds in (('газа',p.lines[0].gas_fraction,p.split_limits.gas),
                                  ('ДЭГ',p.lines[0].deg_fraction,p.split_limits.deg)):
            if not bounds[0]-1e-12<=share<=bounds[1]+1e-12:
                raise ModelError(f'Доля {name} линии {p.lines[0].tag} вне заданного диапазона {bounds[0]*100:g}–{bounds[1]*100:g}%.')
    for attr in ('gas_fraction','deg_fraction'):
        if not isclose(sum(getattr(l,attr) for l in p.lines),1.,rel_tol=0,abs_tol=1e-10):
            raise ModelError('Сумма долей газа и ДЭГ по каждой группе должна равняться 1.')


def solve_plant(p: PlantInput) -> PlantResult:
    validate_plant(p)
    f=p.feed; lines=[]; results=[]; warnings=[]; capacity_ok=True
    for l in p.lines:
        q=f.q_std_m3_day*l.gas_fraction; L=f.lean_flow_kg_h*l.deg_fraction
        load=100*q/l.capacity_std_m3_day
        if load>100+1e-8:
            capacity_ok=False
            warnings.append(f'{l.tag}: нагрузка {load:.1f}% выше заданной проектной пропускной способности. Гидравлика/захлёбывание не рассчитаны.')
        r=None
        if q>0:
            try:
                r=solve_absorber(replace(f,q_std_m3_day=q,lean_flow_kg_h=L,trays=l.trays,efficiency=l.efficiency))
            except ModelError as e:
                raise type(e)(f'{l.tag}: {e}') from e
            results.append(r)
            warnings.extend(f'{l.tag}: {w}' for w in r.warnings)
        lines.append(LineResult(l.tag,l.active and q>0,l.gas_fraction,l.deg_fraction,q,L,l.capacity_std_m3_day,load,r))
    w_in=results[0].inlet_w; point_in=results[0].inlet_point_c
    w_out=mix_gas_content((r.q_std_m3_day,r.outlet_w) for r in results)
    point_out=point_from_content(w_out,f.pressure_mpa*1e6)
    water=sum(r.water_kg_h for r in results)
    reg=solve_regenerator(results,rich_temp_c=f.contact_temp_c,regeneration_temp_c=p.regeneration_temp_c,recovery_fraction=p.recovery_fraction)
    if p.regenerator_capacity_kg_h is not None and f.lean_flow_kg_h>p.regenerator_capacity_kg_h+1e-8:
        capacity_ok=False
        warnings.append('Р-101: превышена заданная проектная циркуляция общего регенератора.')
    rich_ok=True
    if p.rich_min_pct is not None:
        for l in lines:
            if l.gas_flow_std_m3_day<=0:
                continue
            pct=l.absorber.rich_pct if l.absorber else None
            if pct is None:
                rich_ok=False
                warnings.append(f'{l.tag}: предел насыщенного ДЭГ {p.rich_min_pct:g}% не проверяется: линия с газом работает без подачи ДЭГ.')
            elif pct<p.rich_min_pct-1e-8:
                rich_ok=False
                warnings.append(f'{l.tag}: концентрация насыщенного ДЭГ ниже заданного предела {p.rich_min_pct:g}%.')
    target_met=point_out<=p.target_point_c+1e-7
    if not target_met: warnings.append('Требуемая ТТР не достигнута при заданном режиме.')
    water_error=abs(f.q_std_m3_day*(w_in-w_out)/24000-water)
    deg_error=abs(reg.pure_deg_kg_h-f.lean_flow_kg_h*f.lean_pct/100)
    if max(water_error,deg_error)>max(1e-7,1e-9*max(water,f.lean_flow_kg_h)):
        raise ModelError('Нарушен общий материальный баланс установки.')
    return PlantResult(f.q_std_m3_day,f.pressure_mpa,point_in,point_out,w_in,w_out,water,100*(w_in-w_out)/w_in,point_in-point_out,p.target_point_c,target_met,capacity_ok,rich_ok,f.lean_flow_kg_h,f.lean_pct,tuple(lines),reg,water_error,deg_error,tuple(warnings))

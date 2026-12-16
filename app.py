"""Local web API; all displayed process results come from the P3.1 model."""
from dataclasses import asdict, replace
from pathlib import Path
from typing import Literal
from math import isfinite
from pydantic import ValidationError
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict
from model.absorber import AbsorberInput, ModelError
from model.plant import single_line, parallel_lines, reserve_line, SplitLimits, solve_plant, nominal_gas_split_interval
from model.solver import design_plant

ROOT = Path(__file__).resolve().parent
app = FastAPI(title='GasDehyd', version='0.5.1')

class Case(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    topology: Literal['single','parallel','reserve_a','reserve_b'] = 'single'
    mode: Literal['direct','design'] = 'direct'
    q: float = Field(5, gt=0, le=100)
    pressure: float = Field(5, ge=.1, le=15)
    gas_temp: float = Field(30, ge=10, le=50)
    inlet_point: float | None = Field(None, ge=-80, le=50)
    contact_temp: float = Field(35, ge=10, le=50)
    lean_pct: float = Field(98, ge=96, le=98)
    circulation: float = Field(10, ge=0, le=1000)
    target: float = Field(5, ge=-80, le=50)
    gas_split: float = Field(50, ge=0, le=100)
    deg_split: float = Field(50, ge=0, le=100)
    gas_min: float = Field(0, ge=0, le=100)
    gas_max: float = Field(100, ge=0, le=100)
    deg_min: float = Field(0, ge=0, le=100)
    deg_max: float = Field(100, ge=0, le=100)
    capacity_a: float = Field(2.5, gt=0, le=100)
    capacity_b: float = Field(2.5, gt=0, le=100)
    capacity_single: float = Field(5, gt=0, le=100)
    trays_a: int = Field(10, ge=0, le=40, strict=True)
    trays_b: int = Field(10, ge=0, le=40, strict=True)
    efficiency_a: float = Field(30, ge=0, le=100)
    efficiency_b: float = Field(30, ge=0, le=100)
    regen_temp: float = Field(160, ge=150, le=165)
    recovery: float = Field(60, ge=0, le=90)
    regen_capacity: float | None = Field(None, gt=0, le=1000)
    rich_min: float | None = Field(None, ge=50, lt=98)
    max_flow: float = Field(50, ge=0, le=1000)
    concentration_search: bool = False
    objective: Literal['min_flow','min_heat'] = 'min_flow'


def to_plant(c: Case):
    f = AbsorberInput(c.q*1e6,c.pressure,c.gas_temp,c.inlet_point,c.contact_temp,c.lean_pct,c.circulation*1000,c.trays_a,c.efficiency_a/100)
    kw = dict(regeneration_temp_c=c.regen_temp,recovery_fraction=c.recovery/100,target_point_c=c.target,regenerator_capacity_kg_h=None if c.regen_capacity is None else c.regen_capacity*1000,rich_min_pct=c.rich_min)
    if c.topology == 'single':
        p=single_line(f,**kw)
        return replace(p,lines=(replace(p.lines[0],capacity_std_m3_day=c.capacity_single*1e6),))
    limits=SplitLimits((c.gas_min/100,c.gas_max/100),(c.deg_min/100,c.deg_max/100)) if c.topology=='parallel' else None
    p=parallel_lines(f,c.gas_split/100,c.deg_split/100,capacity_a=c.capacity_a*1e6,capacity_b=c.capacity_b*1e6,split_limits=limits,**kw)
    p=replace(p,lines=(p.lines[0],replace(p.lines[1],trays=c.trays_b,efficiency=c.efficiency_b/100)))
    if c.topology.startswith('reserve'):
        p=reserve_line(p,'А-101' if c.topology=='reserve_a' else 'А-102')
    return p

@app.post('/api/calculate')
def calculate(c: Case):
    try:
        p=to_plant(c)
        window=nominal_gas_split_interval(p) if c.topology=='parallel' else None
        if c.mode=='design':
            cs=[96+i*.25 for i in range(9) if c.rich_min is None or 96+i*.25>c.rich_min] if c.concentration_search else None
            d=design_plant(p,concentrations=cs,objective=c.objective,max_flow_kg_h=c.max_flow*1000)
            result=d.plant
            design=asdict(d); design.pop('plant')
        else:
            result=solve_plant(p); design=None
        return {'input':c.model_dump(),'plant':asdict(result) if result is not None else None,'design':design,'nominal_window_pct':None if window is None else [x*100 for x in window]}
    except (ModelError, ValueError) as e:
        raise HTTPException(422,detail=str(e)) from e

# Controlled sensitivity analysis: every sample goes through the same calculation API.
# Labels and domains are server-side, not free-form Python expressions.
SWEEP_X = {
    'q': ('Расход газа, млн ст. м³/сут', .001, 100, 'all'),
    'pressure': ('Давление абс., МПа', .1, 15, 'all'),
    'gas_temp': ('Температура газа, °C', 10, 50, 'all'),
    'contact_temp': ('Температура контакта, °C', 10, 50, 'all'),
    'inlet_point': ('ТТР входа, °C', -80, 50, 'all'),
    'lean_pct': ('Тощий ДЭГ, масс. %', 96, 98, 'all'),
    'circulation': ('Циркуляция ДЭГ, т/ч', 0, 1000, 'direct'),
    'target': ('Целевая ТТР, °C', -80, 50, 'all'),
    'gas_split': ('Доля газа А-101, %', 0, 100, 'parallel'),
    'deg_split': ('Доля ДЭГ А-101, %', 0, 100, 'parallel'),
    'trays_a': ('Число тарелок А-101', 0, 40, 'all'),
    'trays_b': ('Число тарелок А-102', 0, 40, 'two'),
    'efficiency_a': ('КПД тарелок А-101, %', 0, 100, 'all'),
    'efficiency_b': ('КПД тарелок А-102, %', 0, 100, 'two'),
    'regen_temp': ('Температура регенерации, °C', 150, 165, 'all'),
    'recovery': ('Рекуперация, %', 0, 90, 'all'),
    'rich_min': ('Минимум насыщенного ДЭГ, %', 50, 97.99, 'all'),
    'max_flow': ('Макс. циркуляция поиска, т/ч', 0, 1000, 'design'),
}
# Scope-specific output fields. Scale converts the model's internal kg/h to t/h.
SWEEP_Y = {
    'outlet_point_c': ('ТТР выхода, °C', 'outlet_point_c', 1, 'both'),
    'inlet_point_c': ('ТТР входа, °C', 'inlet_point_c', 1, 'both'),
    'depression_c': ('Депрессия ТТР, °C', 'depression_c', 1, 'plant'),
    'outlet_w': ('Влажность выхода, г/ст. м³', 'outlet_w', 1, 'both'),
    'inlet_w': ('Влажность входа, г/ст. м³', 'inlet_w', 1, 'both'),
    'water_kg_h': ('Съём воды, кг/ч', 'water_kg_h', 1, 'both'),
    'removal_pct': ('Степень удаления воды, %', 'removal_pct', 1, 'plant'),
    'lean_flow_kg_h': ('Циркуляция ДЭГ, т/ч', 'lean_flow_kg_h', .001, 'both'),
    'lean_pct': ('Тощий ДЭГ, масс. %', 'lean_pct', 1, 'both'),
    'rich_pct': ('Насыщенный ДЭГ, масс. %', 'regenerator.rich_pct', 1, 'both'),
    'net_heat_kw': ('Тепло регенерации, кВт', 'regenerator.net_heat_kw', 1, 'plant'),
    'load_pct': ('Загрузка колонны, %', 'load_pct', 1, 'line'),
    'equilibrium_point_c': ('Равновесная ТТР, °C', 'equilibrium_point_c', 1, 'line'),
}

class Sweep(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    case: Case
    x: str
    y: str
    y2: str | None = None
    scope: Literal['plant','a','b'] = 'plant'
    start: float
    end: float
    points: int = Field(21, ge=2, le=101, strict=True)
    proportional: bool = False

@app.get('/api/sweep/catalog')
def sweep_catalog():
    return {'x': {k:dict(label=v[0], min=v[1], max=v[2], mode=v[3], integer=k.startswith('trays_')) for k,v in SWEEP_X.items()},
            'y': {k:dict(label=v[0], scope=v[3]) for k,v in SWEEP_Y.items()}}

@app.post('/api/sweep')
def sweep(s: Sweep):
    if s.x not in SWEEP_X or s.y not in SWEEP_Y or (s.y2 is not None and (s.y2 not in SWEEP_Y or s.y2==s.y)):
        raise HTTPException(422, 'Неизвестный параметр оси.')
    _,lo,hi,mode=SWEEP_X[s.x]
    c=s.case
    if (mode in ('direct','design') and c.mode!=mode or mode=='parallel' and c.topology!='parallel' or mode=='two' and c.topology=='single' or s.x=='lean_pct' and c.mode=='design' and c.concentration_search or s.x in ('trays_a','efficiency_a') and c.topology=='reserve_b' or s.x in ('trays_b','efficiency_b') and c.topology=='reserve_a'):
        raise HTTPException(422, 'Параметр не управляется в выбранном режиме или относится к отключённой колонне.')
    if s.scope=='b' and c.topology=='single':
        raise HTTPException(422, 'В конфигурации нет А-102.')
    for key in [s.y]+([s.y2] if s.y2 else []):
        scope=SWEEP_Y[key][3]
        if scope=='plant' and s.scope!='plant' or scope=='line' and s.scope=='plant':
            raise HTTPException(422, 'Показатель недоступен для выбранного объекта.')
    if not lo<=s.start<s.end<=hi:
        raise HTTPException(422, f'Диапазон оси X должен возрастать и находиться в пределах {lo:g}…{hi:g}.')
    if s.x.startswith('trays_'):
        if not s.start.is_integer() or not s.end.is_integer():
            raise HTTPException(422, 'Границы числа тарелок должны быть целыми.')
        # Sample each integer, no duplicate or fractional trays.
        values=list(range(int(s.start),int(s.end)+1))
    else:
        values=[s.start+(s.end-s.start)*i/(s.points-1) for i in range(s.points)]
        values[-1]=s.end
    if s.proportional and (s.x!='gas_split' or c.topology!='parallel'):
        raise HTTPException(422, 'Пропорциональное изменение ДЭГ применимо только к доле газа.')
    rows=[]
    rows2=[]
    def extract(p, key):
        _,path,scale,_=SWEEP_Y[key]
        if s.scope=='plant':
            obj=p
            for part in path.split('.'): obj=obj.get(part) if isinstance(obj,dict) else None
        else:
            line=p['lines'][0 if s.scope=='a' else 1]
            absorber=line['absorber']
            obj=None if not line['active'] else line.get(path) if path in ('load_pct','lean_flow_kg_h') else absorber.get('rich_pct' if key=='rich_pct' else path) if absorber else None
        return obj*scale if obj is not None and isfinite(obj) else None
    for x in values:
        row={'x':x,'y':None,'status':'ok','message':'','target_met':None,'capacity_ok':None,'rich_ok':None}
        row2=None
        try:
            data=c.model_dump();data[s.x]=x
            if s.proportional: data['deg_split']=x
            result=calculate(Case.model_validate(data));p=result['plant'];d=result['design']
            if d and d['status']!='ok':
                row.update(status=d['status'],message=d['message'])
            elif p is None:
                row.update(status='unsupported',message='Нет расчётного режима.')
            else:
                row.update(target_met=p['target_met'],capacity_ok=p['capacity_ok'],rich_ok=p['rich_ok'])
                if not all((p['target_met'],p['capacity_ok'],p['rich_ok'])):
                    row.update(status='warning',message='; '.join(k for k,ok in [('ТТР не достигнута',p['target_met']),('Превышена номинальная мощность',p['capacity_ok']),('Нарушен предел насыщенного ДЭГ',p['rich_ok'])] if not ok))
                row2=row.copy()
                for dest,key in [(row,s.y)]+([(row2,s.y2)] if s.y2 else []):
                    dest['y']=extract(p,key)
                    if dest['y'] is None:
                        dest.update(status='undefined',message='Показатель не определён для этого режима.')
        except ValidationError as e:
            row.update(status='invalid',message='; '.join(f"{v['loc'][-1]}: {v['msg']}" for v in e.errors()))
        except HTTPException as e:
            row.update(status='invalid',message=str(e.detail))
        rows.append(row)
        if s.y2: rows2.append(row2 if row2 is not None else row.copy())
    return {'spec':s.model_dump(),'x_label':SWEEP_X[s.x][0],'y_label':SWEEP_Y[s.y][0],'rows':rows, **({'y2_label':SWEEP_Y[s.y2][0],'rows2':rows2} if s.y2 else {})}

@app.post('/api/scenario/validate')
def validate_scenario(c: Case):
    # Schema validation only: physical feasibility is checked per calculation.
    return c.model_dump()

@app.get('/api/methodology')
def methodology():
    return {name:(ROOT/'docs'/file).read_text(encoding='utf-8') for name,file in [('sources','SOURCES.md'),('formulas','FORMULAS.md')]}

@app.get('/')
def index():
    return FileResponse(ROOT/'frontend'/'index.html')

app.mount('/static',StaticFiles(directory=ROOT/'frontend'),name='static')

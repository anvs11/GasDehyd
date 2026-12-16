"""Local web API; all displayed process results come from the P3.1 model."""
from dataclasses import asdict, replace
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict
from model.absorber import AbsorberInput, ModelError
from model.plant import single_line, parallel_lines, reserve_line, SplitLimits, solve_plant, nominal_gas_split_interval
from model.solver import design_plant

ROOT = Path(__file__).resolve().parent
app = FastAPI(title='GasDehyd', version='0.4.0')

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

@app.get('/api/methodology')
def methodology():
    return {name:(ROOT/'docs'/file).read_text(encoding='utf-8') for name,file in [('sources','SOURCES.md'),('formulas','FORMULAS.md')]}

@app.get('/')
def index():
    return FileResponse(ROOT/'frontend'/'index.html')

app.mount('/static',StaticFiles(directory=ROOT/'frontend'),name='static')

"""Reference mode; prints results and exports real stage profile to CSV."""
import argparse
import csv
from dataclasses import asdict
from pathlib import Path
from model.absorber import AbsorberInput, solve_absorber, ModelError
from model.regenerator import solve_regenerator

def main():
    p=argparse.ArgumentParser(description='GasDehyd P2 — учебная модель ДЭГ')
    p.add_argument('--gas',type=float,default=5,help='млн сух. ст. м³/сут')
    p.add_argument('--pressure',type=float,default=5,help='МПа абс.')
    p.add_argument('--temperature',type=float,default=30,help='°C входного газа')
    p.add_argument('--contact',type=float,default=35,help='°C контакта')
    p.add_argument('--inlet-point',type=float,default=None,help='°C, по умолчанию насыщенный газ')
    p.add_argument('--deg',type=float,default=98,help='мас. % тощего ДЭГ')
    p.add_argument('--circulation',type=float,default=10,help='т/ч раствора')
    p.add_argument('--trays',type=int,default=10)
    p.add_argument('--efficiency',type=float,default=30,help='% КПД')
    p.add_argument('--recovery',type=float,default=60,help='% рекуперации от чувствительного тепла')
    p.add_argument('--regeneration',type=float,default=160,help='°C')
    p.add_argument('--csv',type=Path,default=Path('stage_profile.csv'))
    v=p.parse_args()
    try:
        a=solve_absorber(AbsorberInput(v.gas*1e6,v.pressure,v.temperature,v.inlet_point,v.contact,v.deg,v.circulation*1000,v.trays,v.efficiency/100))
        r=solve_regenerator([a],v.contact,v.regeneration,v.recovery/100)
    except (ValueError,ModelError) as e:
        p.error(str(e))
    print(f'ТТР: {a.inlet_point_c:+.3f} → {a.outlet_point_c:+.3f} °C (ниже тройной точки — иней)')
    print(f'Равновесный предел: {a.equilibrium_point_c:+.3f} °C')
    print(f'Влагосодержание: {a.inlet_w:.6f} → {a.outlet_w:.6f} г/ст. м³ сухого газа')
    print(f'Съём воды: {a.water_kg_h:.3f} кг/ч; удаление: {a.removal_pct:.3f} %')
    print(f'Расход раствора: {a.lean_flow_kg_h:.3f} → {a.rich_flow_kg_h:.3f} кг/ч')
    print(f'ДЭГ: {a.lean_pct:.3f} → {a.rich_pct:.3f} %' if a.rich_pct is not None else 'ДЭГ не циркулирует')
    print(f'Оценка тепла регенерации: {r.net_heat_kw:.2f} кВт')
    print(f'Невязка воды: {a.balance_error_kg_h:.3e} кг/ч; ступени: {a.max_stage_error_kg_h:.3e} кг/ч')
    for w in a.warnings+r.warnings: print('ВНИМАНИЕ:',w)
    if a.stages:
        with v.csv.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=asdict(a.stages[0]).keys()); writer.writeheader(); writer.writerows(map(asdict,a.stages))
        print('Профиль тарелок:',v.csv.resolve())
    else: print('Профиль отсутствует: нет массопереноса.')

if __name__=='__main__': main()

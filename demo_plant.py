"""Reproducible P3 demonstrations (no GUI yet)."""
import argparse
import sys
from dataclasses import replace
from model.absorber import AbsorberInput, ModelError
from model.plant import (single_line, parallel_lines, reserve_line, solve_plant,
                         SplitLimits, nominal_gas_split_interval)
from model.solver import design_plant


def main():
    p=parallel_lines()
    print('ПРЯМОЙ РАСЧЁТ: 5 млн ст.м³/сут, 10 т/ч ДЭГ, 98%, 5 МПа, 30/35 °C')
    for name,case in [('Одна колонна',single_line()),('50/50 газ и ДЭГ',p),('70/30 газ, 50/50 ДЭГ',parallel_lines(gas_split=.7)),('А-102 отключена',reserve_line(p,'А-101'))]:
        r=solve_plant(case)
        print(f'{name}: ТТР={r.outlet_point_c:.3f} °C, вода={r.water_kg_h:.3f} кг/ч, Qтепл={r.regenerator.net_heat_kw:.2f} кВт, нагрузка в норме={r.capacity_ok}')
        for l in r.lines:
            print(f'  {l.tag}: нагрузка={l.load_pct:.1f}%, ТТР={l.absorber.outlet_point_c:.3f} °C' if l.absorber else f'  {l.tag}: отключена')
    print('\nОБРАТНЫЙ РАСЧЁТ: одна колонна, цель +5 °C')
    for name,case in [('Без доп. ограничения',single_line()),('Насыщенный ДЭГ не ниже 96%',single_line(rich_min_pct=96)),('Цель -10 °C',single_line(target_point_c=-10))]:
        d=design_plant(case)
        print(f'{name}: {d.status}; {d.message}')
        if d.plant:
            r=d.plant; rich=r.regenerator.rich_pct
            print(f'  L={r.lean_flow_kg_h:.3f} кг/ч; ТТР={r.outlet_point_c:.3f} °C; Cнас={rich:.4f}%' if rich is not None else f'  L={r.lean_flow_kg_h:.3f} кг/ч; ТТР={r.outlet_point_c:.3f} °C; циркуляции нет')
        print(f'  Пределы: равновесие={d.equilibrium_limit_c:.3f} °C; конечное число тарелок={d.finite_stage_limit_c:.3f} °C')

def custom_main():
    parser=argparse.ArgumentParser(description='Произвольное распределение газа и ДЭГ между двумя абсорберами. Доли задаются для А-101 в процентах.')
    parser.add_argument('--gas-split',type=float,default=50,help='Доля газа А-101, %%')
    parser.add_argument('--deg-split',type=float,default=None,help='Доля ДЭГ А-101, %% (по умолчанию пропорциональна газу)')
    parser.add_argument('--gas-min',type=float,default=0,help='Минимальная доля газа А-101, %%')
    parser.add_argument('--gas-max',type=float,default=100,help='Максимальная доля газа А-101, %%')
    parser.add_argument('--deg-min',type=float,default=0,help='Минимальная доля ДЭГ А-101, %%')
    parser.add_argument('--deg-max',type=float,default=100,help='Максимальная доля ДЭГ А-101, %%')
    parser.add_argument('--gas',type=float,default=5,help='Суммарный расход газа, млн ст.м³/сут')
    parser.add_argument('--circulation',type=float,default=10,help='Суммарный расход ДЭГ, т/ч (прямой расчёт)')
    parser.add_argument('--capacity-a',type=float,default=2.5,help='Номинальная мощность А-101, млн ст.м³/сут')
    parser.add_argument('--capacity-b',type=float,default=2.5,help='Номинальная мощность А-102, млн ст.м³/сут')
    parser.add_argument('--target',type=float,default=5,help='Целевая ТТР, °C')
    parser.add_argument('--rich-min',type=float,default=None,help='Минимальная концентрация насыщенного ДЭГ, %% (необязательно)')
    parser.add_argument('--design',action='store_true',help='Подобрать суммарную циркуляцию при заданных долях')
    parser.add_argument('--reserve',choices=['A101','A102'],help='Оставить указанную линию в работе; обычные границы долей не применяются')
    args=parser.parse_args()
    feed=AbsorberInput(q_std_m3_day=args.gas*1e6, lean_flow_kg_h=args.circulation*1000,contact_temp_c=35.)
    p=parallel_lines(feed,gas_split=args.gas_split/100,deg_split=None if args.deg_split is None else args.deg_split/100,
                     capacity_a=args.capacity_a*1e6,capacity_b=args.capacity_b*1e6,
                     split_limits=SplitLimits((args.gas_min/100,args.gas_max/100),(args.deg_min/100,args.deg_max/100)),
                     target_point_c=args.target,rich_min_pct=args.rich_min)
    try:
        if args.reserve:
            p=reserve_line(p,'А-101' if args.reserve=='A101' else 'А-102')
        else:
            window=nominal_gas_split_interval(p)
            if window is None:
                print('Нет распределения газа, удовлетворяющего заданным номинальным мощностям и границам долей.')
            else:
                print(f'Номинальный диапазон доли газа А-101: {100*window[0]:.2f}–{100*window[1]:.2f}% (без проверки гидравлики и ДЭГ).')
        if args.design:
            d=design_plant(p)
            print(f'Проектный подбор: {d.status}; {d.message}')
            r=d.plant
            if r is None:
                return 1
        else:
            r=solve_plant(p)
        for l in r.lines:
            print(f'{l.tag}: газ {100*l.gas_fraction:g}%, ДЭГ {100*l.deg_fraction:g}%; '
                  f'Q={l.gas_flow_std_m3_day/1e6:.3f} млн ст.м³/сут; L={l.lean_flow_kg_h/1000:.3f} т/ч; '
                  f'нагрузка={l.load_pct:.1f}%; '+(f'ТТР={l.absorber.outlet_point_c:.3f} °C' if l.absorber else 'отключена'))
        print(f'Суммарно: ТТР={r.outlet_point_c:.3f} °C; L={r.lean_flow_kg_h/1000:.3f} т/ч; '
              f'вода={r.water_kg_h:.3f} кг/ч; Qтепл={r.regenerator.net_heat_kw:.2f} кВт')
        for warning in r.warnings:
            print('ПРЕДУПРЕЖДЕНИЕ:',warning)
        return int(args.design and d.status!='ok')
    except ModelError as e:
        print(f'Ошибка входных данных/модели: {e}',file=sys.stderr)
        return 2


if __name__=='__main__':
    if len(sys.argv)>1:
        sys.exit(custom_main())
    main()

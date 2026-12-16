from itertools import product
from collections import Counter
from model.absorber import AbsorberInput, solve_absorber, ModelError

def main():
    ok=0; rejected=Counter()
    for q,L,n,e,c,t in product([1e6,5e6,10e6],[100,1000,10000,30000],[1,10,20],[.25,.4,1],[96,98],[30,35]):
        try:
            solve_absorber(AbsorberInput(q_std_m3_day=q,lean_flow_kg_h=L,trays=n,efficiency=e,lean_pct=c,contact_temp_c=t)); ok+=1
        except ModelError as ex: rejected[str(ex)]+=1
    print('Рассчитано:',ok,'; отклонено:',sum(rejected.values()))
    for reason,count in rejected.items(): print(count,reason)
    assert ok==420 and sum(rejected.values())==12 and all('ниже 50' in r for r in rejected)
if __name__=='__main__': main()

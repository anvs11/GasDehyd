from itertools import product
from collections import Counter
from model.plant import parallel_lines
from model.solver import design_plant
from model.absorber import AbsorberInput

if __name__=='__main__':
    out=Counter()
    for q,c,gs,ds,t in product([2.5e6,5e6],[96,98],[.3,.5,.7],[.3,.5,.7],[0,5]):
        p=parallel_lines(AbsorberInput(q_std_m3_day=q,lean_pct=c,contact_temp_c=35),gs,ds,target_point_c=t)
        r=design_plant(p); out[r.status]+=1
        if r.status=='ok':
            assert r.plant.target_met and r.plant.capacity_ok and r.plant.rich_ok
            assert r.plant.balance_error_kg_h<1e-7
    print(dict(out))

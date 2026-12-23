"""Controlled duplicate injection against known clean totals."""
import argparse,json
from pathlib import Path
import numpy as np
from engine import demo,run

from engine import totals,clean
from copy import deepcopy
def benchmark():
    clean_rows=[dict(order_id=str(i),product=['A','B','C'][i%3],quantity=1+i%4,price=10+i%6,day=1+i//12) for i in range(180)]
    truth=sum(totals(clean_rows,'revenue').values());rows=[]
    for seed in range(5):
        rng=np.random.default_rng(seed);chosen=rng.choice(len(clean_rows),size=18,replace=False)
        dirty=deepcopy(clean_rows)+[deepcopy(clean_rows[int(i)]) for i in chosen]
        result=run(dict(records=dirty,metric='revenue',tolerance=.12,budget=8))
        raw=sum(totals(dirty,'revenue').values());canonical=result['metrics']['Canonical total']
        assert canonical==truth and result['metrics']['Duplicate rows']==18
        rows.append(dict(seed=seed,raw_error=abs(raw-truth),canonical_error=abs(canonical-truth),status=result['status']))
    return {'dataset':'synthetic controlled corruption','clean_total':truth,'runs':rows,'limitations':'Duplicate-only recovery experiment; conflicting records require abstention/review, not imputation.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=Path('benchmark-results.json'));a=p.parse_args()
    result=benchmark();a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print(json.dumps(result,indent=2,allow_nan=False))
if __name__=='__main__':main()

"""DataTrust: bounded, evidence-first analytics with independent SQL checks."""
import math, sqlite3
from collections import Counter, defaultdict
from copy import deepcopy
import numpy as np

TITLE="DataTrust AI"
def demo():
    rng=np.random.default_rng(43)
    records=[]
    for i in range(240):
        product=['Atlas','Beacon','Cedar'][i%3]
        records.append(dict(order_id=f'O{i:04}',product=product,quantity=int(rng.integers(1,8)),price=round(float(rng.uniform(8,30)),2),day=1+i//12))
    records.extend(deepcopy(records[:30])); records[44]['price']=None; records[66]['quantity']=-2
    records[9]['price']=450
    return {'records':records,'metric':'revenue','tolerance':0.12,'budget':8}

def checked(case):
    if not isinstance(case,dict):raise ValueError('Expected JSON object')
    records=case.get('records')
    if not isinstance(records,list) or not 6<=len(records)<=20000:raise ValueError('Use 6–20,000 records')
    if case.get('metric') not in ('revenue','units','orders'): raise ValueError('Choose revenue, units or orders')
    tol=case.get('tolerance',.12)
    if type(tol) not in (int,float) or not math.isfinite(tol) or not 0<=tol<=1:raise ValueError('Tolerance must be 0 to 1')
    for r in records:
        if not isinstance(r,dict) or not all(k in r for k in ('order_id','product','quantity','price','day')):raise ValueError('Each row needs order_id, product, quantity, price, day')
        if any(not isinstance(r[k],str) or not r[k].strip() or len(r[k])>120 for k in ('order_id','product')):raise ValueError('Invalid identifier')
    return records,tol

def valid_num(x):return type(x) in (int,float) and math.isfinite(x) and x>0 and x<=1e9
def clean(rows):
    invalid=[]; duplicates=[]; conflicts=[]; seen={}; kept=[]
    for i,r in enumerate(rows):
        if not all(valid_num(r[k]) for k in ('quantity','price','day')):invalid.append(i);continue
        ident=r['order_id']
        if ident in seen:
            if r==seen[ident]:duplicates.append(i)
            else:conflicts.append(ident)
            continue
        seen[ident]=r;kept.append(dict(r))
    contested=set(conflicts)
    kept=[r for r in kept if r['order_id'] not in contested]
    if not kept:raise ValueError('No valid uncontested records')
    return kept,{'invalid':invalid,'duplicates':duplicates,'conflicts':sorted(contested)}
def amount(r,metric):
    return r['quantity']*r['price'] if metric=='revenue' else r['quantity'] if metric=='units' else 1
def totals(rows,metric):
    sums=defaultdict(float)
    for r in rows:sums[r['product']]+=amount(r,metric)
    return dict(sorted(sums.items(),key=lambda kv:(-kv[1],kv[0])))
def sql_totals(rows,metric):
    expr={'revenue':'SUM(q*p)','units':'SUM(q)','orders':'COUNT(*)'}[metric]
    with sqlite3.connect(':memory:') as con:
        con.execute('CREATE TABLE records(id TEXT, product TEXT, q REAL, p REAL, day REAL)')
        con.executemany('INSERT INTO records VALUES (?,?,?,?,?)',[(r['order_id'],r['product'],r['quantity'],r['price'],r['day']) for r in rows])
        return dict(con.execute(f'SELECT product,{expr} FROM records GROUP BY product ORDER BY 2 DESC,1'))
def winner(d):return next(iter(d)) if d else None
def anomaly(rows):
    by=defaultdict(list)
    for r in rows:by[r['product']].append(r['price'])
    bounds={}
    for product,values in by.items():
        if len(values)<5:continue
        med=float(np.median(values));mad=float(np.median(np.abs(np.asarray(values)-med)))
        bounds[product]=(med,max(3.5*1.4826*mad,med*.5,1e-6))
    flagged=[i for i,r in enumerate(rows) if r['product'] in bounds and abs(r['price']-bounds[r['product']][0])>bounds[r['product']][1]]
    return flagged
def run(case):
    rows,tol=checked(case);metric=case['metric']; trace=[]
    budget=case.get('budget',8)
    if type(budget)!=int or not 3<=budget<=10:raise ValueError('Budget must be integer 3–10')
    def step(tool,reason,fn):
        if len(trace)>=budget:return None
        data=fn();trace.append({'tool':tool,'reason':reason,'status':'complete'});return data
    raw=[r for r in rows if all(valid_num(r[k]) for k in ('quantity','price','day'))]
    base=step('profile','Establish observed totals before repairs',lambda:totals(raw,metric))
    kept,audit=step('repair','Exclude invalid rows and deduplicate by order ID',lambda:clean(rows))
    verified=step('reconcile','Compare independent SQLite aggregation with Python',lambda:sql_totals(kept,metric))
    canonical=totals(kept,metric);reconciled=all(math.isclose(v,verified.get(k,math.inf),rel_tol=1e-10) for k,v in canonical.items()) and set(verified)==set(canonical)
    suspects=step('anomaly_scan','Robust per-product price screening',lambda:anomaly(kept))
    scenarios={'Observed valid rows':base,'Deduplicated':canonical}
    if suspects is not None and suspects:
        candidate=[r for i,r in enumerate(kept) if i not in suspects]
        result=step('stress_test','Recompute ranking excluding suspect prices (not an automatic repair)',lambda:totals(candidate,metric))
        if result:scenarios['Exclude price anomalies']=result
    if len(trace)<budget:
        # Leave one day out assesses temporal sensitivity, not a causal experiment.
        def day_scenarios():
            return {f'Without day {d}':totals([r for r in kept if r['day']!=d],metric) for d in sorted({r['day'] for r in kept})[:30]}
        more=step('temporal_probe','Test sensitivity to omission of individual days',day_scenarios)
        scenarios.update({k:v for k,v in more.items() if v})
    top=winner(canonical);stability=sum(winner(v)==top for v in scenarios.values())/len(scenarios)
    delta=abs(sum(base.values())-sum(canonical.values()))/max(abs(sum(canonical.values())),1e-12)
    complete=suspects is not None and (not suspects or 'Exclude price anomalies' in scenarios) and any(k.startswith('Without day') for k in scenarios)
    status='Verified' if complete and reconciled and stability>=1-tol and delta<=tol and not audit['conflicts'] and len(audit['invalid'])/len(rows)<=tol else 'Needs review'
    comparison=[{'scenario':k,'winner':winner(v),'total':round(sum(v.values()),2),'canonical_winner_value':round(v.get(top,0),2)} for k,v in scenarios.items()]
    return {'status':status,'metrics':{'Canonical total':round(sum(canonical.values()),2),'Decision stability %':round(100*stability,2),'Invalid rows':len(audit['invalid']),'Duplicate rows':len(audit['duplicates']),'SQL reconciliation':'PASS' if reconciled else 'FAIL'},'summary':f'{top} leads the deduplicated ranking. {status}: ranking sensitivity is {1-stability:.1%}; total changed {delta:.1%}.','trace':trace,'tables':{'Product ranking':[{'product':k,'value':round(v,2)} for k,v in canonical.items()],'Scenario reconciliation':comparison,'Quality findings':[{'type':k,'count':len(v),'examples':str(v[:8])} for k,v in audit.items()]+[{'type':'price anomalies','count':len(suspects or []),'examples':str((suspects or [])[:8])}]},'chart':{'title':'Verified product ranking','labels':list(canonical),'values':list(canonical.values())},'limitations':['Synthetic demonstration; uploaded data are not independently verified.','Stress scenarios quantify sensitivity, not probability or causal effects.','Duplicate order IDs assume one line per order; conflicting valid orders are quarantined entirely.','No live LLM or GPU needed; tool selection uses a bounded deterministic policy.']}

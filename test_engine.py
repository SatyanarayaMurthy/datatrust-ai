import unittest,math
from engine import demo,run,clean,totals,sql_totals
class DomainTests(unittest.TestCase):
 def test_demo_reconciliation(self):
  r=run(demo());self.assertEqual(r['metrics']['SQL reconciliation'],'PASS');self.assertGreater(r['metrics']['Duplicate rows'],0);self.assertEqual(r['status'],'Needs review');self.assertGreater(len(r['trace']),3)
 def test_sql_crosscheck(self):
  c=demo();r,_=clean(c['records'])
  for m in ['revenue','orders','units']:
   a,b=totals(r,m),sql_totals(r,m);self.assertEqual(set(a),set(b));self.assertTrue(all(math.isclose(a[k],b[k]) for k in a))
 def test_budget_abstains(self):
  c=demo();c['budget']=3;r=run(c);self.assertEqual(len(r['trace']),3);self.assertEqual(r['status'],'Needs review')
 def test_clean_simple(self):
  rows=[dict(order_id=str(i),product='A' if i<5 else 'B',quantity=2,price=3,day=1+i%2) for i in range(6)]
  c=dict(records=rows,metric='revenue',tolerance=0.12,budget=8);r=run(c);self.assertEqual(r['metrics']['Canonical total'],36);self.assertEqual(r['status'],'Verified')
 def test_invalid(self):
  for change in [{'records':[]},{'metric':'bad'},{'tolerance':float('nan')},{'budget':True}]:
   with self.assertRaises(ValueError):run(dict(demo(),**change))

 def test_conflict_quarantine(self):
  c=demo(); rows=c['records'][:12]; altered=dict(rows[0],price=99); kept,audit=clean(rows+[altered])
  self.assertIn(rows[0]['order_id'],audit['conflicts']);self.assertNotIn(rows[0]['order_id'],[r['order_id'] for r in kept])
 def test_many_invalid_requires_review(self):
  rows=[dict(order_id=str(i),product='A',quantity=2,price=3,day=1+i%2) for i in range(6)]
  rows+= [dict(order_id='bad'+str(i),product='A',quantity=None,price=3,day=1) for i in range(3)]
  self.assertEqual(run(dict(records=rows,metric='orders',tolerance=.1,budget=8))['status'],'Needs review')

import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'toolkit'))
import da,lineage_sql,enterprise
class EnterpriseTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.m,_=da.sample()
 def test_sql_alias_join(self):
  r=lineage_sql.extract(self.m,'sat_patient','SELECT h.hk AS hk, p.birth_year AS birth_year, p.region AS region, p.patient_id AS load_ts, p.patient_id AS record_source FROM hub_patient AS h JOIN silver_patient AS p ON h.patient_id = p.patient_id WHERE p.birth_year > 1900')
  self.assertEqual(set(r['inputs']),{'hub_patient','silver_patient'});self.assertIn(('hub_patient.hk','sat_patient.hk','VALUE'),{(e['source'],e['target'],e['kind']) for e in r['column_edges']});self.assertIn(('silver_patient.birth_year','sat_patient.hk','CONTROL'),{(e['source'],e['target'],e['kind']) for e in r['column_edges']})
 def test_cte_star(self):
  r=lineage_sql.extract(self.m,'bronze_patient','WITH base AS (SELECT patient_id, birth_year, region FROM src_patient) SELECT * FROM base');self.assertEqual(r['status'],'EXTRACTED');self.assertEqual(len(r['column_edges']),3)
 def test_ambiguous_unresolved(self):
  r=lineage_sql.extract(self.m,'bronze_patient','SELECT patient_id, birth_year, region FROM src_patient a JOIN silver_patient b ON a.patient_id=b.patient_id');self.assertEqual(r['status'],'REVIEW_REQUIRED');self.assertTrue(any('Ambiguous' in d for d in r['diagnostics']));self.assertFalse(any(e['kind']=='VALUE' and e['target'].endswith('.patient_id') for e in r['column_edges']))
 def test_unsupported(self):
  r=lineage_sql.extract(self.m,'bronze_patient','SELECT * FROM src_patient UNION SELECT * FROM silver_patient');self.assertEqual(r['status'],'REVIEW_REQUIRED');self.assertEqual(r['column_edges'],[])
 def test_no_mutation_audit(self):
  before=copy.deepcopy(self.m);r=lineage_sql.audit(self.m);self.assertEqual(before,self.m);self.assertTrue(any(x['status']=='EXTRACTED' for x in r['reports']))
 def test_repo_sql_sources(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/'models').mkdir();(root/'models/bronze_patient.sql').write_text('SELECT * FROM src_patient');(root/'models/other.sql').write_text('SELECT 1');src,diag=lineage_sql.collect_sources(root,self.m,sql_dir='models');self.assertIn('bronze_patient',src);self.assertTrue(diag);r=lineage_sql.audit(self.m,src,diag);self.assertEqual(next(x for x in r['reports'] if x['target']=='bronze_patient')['source'],'models/bronze_patient.sql');self.assertEqual(r['status'],'REVIEW_REQUIRED')
 def test_snapshot_redaction(self):
  m=copy.deepcopy(self.m);m['tables'][0]['private_note']='secret';s=enterprise.snapshot(m,'claims');self.assertNotIn('secret',json.dumps(s));self.assertTrue(all(not t['sql'] for t in s['tables']));self.assertNotIn('evidence',s)
 def test_federation_bridge_and_collision(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);m=enterprise.snapshot(self.m,'a');n=enterprise.snapshot(self.m,'b');(root/'a.json').write_text(json.dumps(m));(root/'b.json').write_text(json.dumps(n));man={'snapshots':['a.json','b.json'],'bridges':[{'source':'a__report_claim_line','target':'b__src_patient','reason':'test explicit contract','columns':{}}]};f=enterprise.federate(root,man);self.assertEqual(len(f['tables']),42);self.assertIn('a__report_claim_line',da.trace(f,'b__dim_patient','upstream','table')['nodes']);self.assertRaises(ValueError,enterprise.federate,root,{'snapshots':['a.json','a.json']});man['bridges'].append({'source':'b__report_claim_line','target':'a__src_patient','reason':'cycle'});self.assertRaisesRegex(ValueError,'cycle',enterprise.federate,root,man)
 def test_runtime_dedup_unknown_and_fail(self):
  e={'eventType':'COMPLETE','eventTime':'2026-01-01T00:00:00Z','run':{'runId':'r1'},'job':{'namespace':'demo','name':'j'},'inputs':[{'namespace':'n','name':'h'}],'outputs':[{'namespace':'n','name':'s','facets':{'columnLineage':{'fields':{'hk':{'inputFields':[{'namespace':'n','name':'h','field':'hk'}]}}}}}]};f=copy.deepcopy(e);f['eventType']='FAIL';f['run']['runId']='r2';r=enterprise.observe(self.m,[e,e,f],{'n::h':'hub_patient','n::s':'sat_patient'});self.assertEqual(r['event_count'],2);self.assertEqual(len(r['runs']),2);self.assertEqual(r['table_edges'][0]['runs'],['r1']);self.assertEqual(r['column_edges'][0]['kind'],'UNKNOWN');self.assertEqual(r['table_edges'][0]['status'],'OBSERVED_DECLARED')
 def test_runtime_no_facet_no_column(self):
  e={'eventType':'COMPLETE','eventTime':'2026-01-01T00:00:00Z','run':{'runId':'r'},'job':{'namespace':'demo','name':'j'},'inputs':[{'namespace':'n','name':'h'}],'outputs':[{'namespace':'n','name':'s'}]};r=enterprise.observe(self.m,[e],{'n::h':'hub_patient','n::s':'sat_patient'});self.assertEqual(r['column_edges'],[]);self.assertEqual(len(r['table_edges']),1)
if __name__=='__main__':unittest.main()

"""Browser checks plus measured 3,000-node fixture (embedded HTML, Chromium)."""
import os,time,json
from pathlib import Path
from playwright.sync_api import sync_playwright
base=Path(__file__).resolve().parents[1]/'generated'
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or None,args=['--no-sandbox']);p=b.new_page(viewport={'width':1680,'height':1050});p.set_default_timeout(5000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
 def open_view(name):p.goto('about:blank');p.set_content((base/name/'index.html').read_text());p.wait_for_timeout(180)
 def search(q):p.locator('[aria-label="Search graph"]').fill(q);p.get_by_role('button',name='Find',exact=True).click();p.wait_for_timeout(100)
 def shot(name):
  if os.environ.get('FORGE_SCREENSHOTS'):p.screenshot(path=str(Path(os.environ['FORGE_SCREENSHOTS'])/name),full_page=True)
 open_view('demo');p.get_by_role('button',name='Collapse all layers').click();assert p.locator('[data-group]').count()==6;assert p.locator('.forge-table').count()==6;assert int(p.locator('.dag-edge').first.get_attribute('data-count'))>=1;shot('DataForgeAI_V3_Collapsed.png')
 p.get_by_role('button',name='Expand group Raw Vault',exact=True).click();assert p.locator('[data-table="hub_patient"]').count()==1;search('sat_patient.hk');assert p.locator('[data-column="hub_patient.hk"]').count()==1
 p.get_by_role('button',name='Architecture overview').click();p.get_by_role('combobox',name='Lineage source').select_option('sql');search('sat_patient.hk');assert p.locator('[data-kind="VALUE"][data-source="hub_patient.hk"][data-target="sat_patient.hk"]').count()==1;shot('DataForgeAI_V3_SQL_Lineage.png');p.get_by_role('button',name='SQL lineage audit',exact=True).click();assert p.get_by_text('Independent SQL lineage extraction').count()==1
 open_view('enterprise');p.get_by_role('combobox',name='Group by').select_option('project');assert p.locator('[data-table="claims__report_claim_line"]').count()==1;p.get_by_role('button',name='Collapse all layers').click();assert p.locator('[data-group]').count()==2;assert p.locator('.dag-edge').count()==1;shot('DataForgeAI_V3_Federated.png');p.get_by_role('button',name='Expand all layers').click();search('claims__sat_patient.hk');p.get_by_role('combobox',name='Lineage source').select_option('runtime');assert p.locator('[data-kind="VALUE"][data-source="claims__hub_patient.hk"][data-target="claims__sat_patient.hk"]').count()==1;assert 'OBSERVED_DECLARED' in p.locator('.graph-detail').inner_text();shot('DataForgeAI_V3_Runtime.png');p.get_by_role('button',name='Runtime lineage',exact=True).click();assert p.get_by_text('Runtime lineage observations').count()==1
 t=time.perf_counter();open_view('benchmark');elapsed=time.perf_counter()-t;assert p.locator('.forge-compact').count()==1;overview_dom=p.locator('.dag-svg *').count();assert overview_dom<100;search('dataset_02999');p.get_by_role('button',name='+',exact=True).click();# set to readable zoom using UI repeated
 for _ in range(35):
  if p.locator('.forge-table').count()>0:break
  p.get_by_role('button',name='+',exact=True).click();p.wait_for_timeout(20)
 p.wait_for_timeout(150);count=p.locator('.forge-table').count();assert 0<count<3000,(count,errors);p.get_by_role('checkbox',name='Trace only').check();p.wait_for_timeout(150);assert p.locator('.forge-table').count()==6;shot('DataForgeAI_V3_Scale_Trace.png')
 assert not errors,errors
 print(json.dumps({'fixture_datasets':3000,'fixture_edges':2500,'initial_render_seconds_including_180ms_wait':round(elapsed,3),'compact_overview_svg_descendants':overview_dom,'virtualized_visible_table_cards_at_zoom':count,'focused_trace_cards':6,'status':'PASS'},indent=2));b.close()

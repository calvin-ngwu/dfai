from pathlib import Path
from playwright.sync_api import sync_playwright
import os
p=Path(os.environ.get('FORGE_HTML',Path(__file__).resolve().parents[1]/'generated/demo/index.html'))
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or None,args=['--no-sandbox']); page=b.new_page(viewport={'width':1680,'height':1150},device_scale_factor=1); errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.set_content(p.read_text());page.wait_for_timeout(150)
 assert not errors,errors
 assert page.locator('.forge-table').count()==21
 assert page.locator('.forge-column').count()==0
 assert page.locator('.dag-edge[data-kind="TABLE"]').count()==27
 assert page.locator('[data-table="hub_patient"]').evaluate('(e)=>e.getBBox().x') < page.locator('[data-table="sat_patient"]').evaluate('(e)=>e.getBBox().x')
 if os.environ.get('FORGE_SCREENSHOTS'): page.screenshot(path=str(Path(os.environ['FORGE_SCREENSHOTS'])/'DataForgeAI_Architecture.png'),full_page=True)
 page.locator('input[aria-label="Search graph"]').fill('sat_patient');page.get_by_role('button',name='Find',exact=True).click();assert 'Table trace: sat_patient' in page.locator('.graph-status').inner_text()
 page.get_by_role('button',name='Expand columns',exact=True).click();assert page.locator('[data-column="sat_patient.hk"]').count()==1
 # click column directly, rather than changing tabs
 page.locator('[data-column="sat_patient.hk"]').click();assert 'Column trace: sat_patient.hk' in page.locator('.graph-status').inner_text();assert page.locator('[data-column="hub_patient.hk"]').count()==1
 assert page.locator('[data-kind="VALUE"][data-source="hub_patient.hk"][data-target="sat_patient.hk"]').count()==1
 # Verify exact source/target endpoints and no unrelated card crossings for all visible column paths
 result=page.evaluate('''()=>{let issues=[];for(let e of document.querySelectorAll('.dag-edge[data-kind="VALUE"],.dag-edge[data-kind="CONTROL"]')){let a=document.querySelector(`[data-column="${e.dataset.source}"] rect`),b=document.querySelector(`[data-column="${e.dataset.target}"] rect`);if(!a||!b){issues.push('missing row');continue}let start=e.getPointAtLength(0),end=e.getPointAtLength(e.getTotalLength()),aa=a.getBBox(),bb=b.getBBox();if(Math.abs(start.y-(aa.y+13))>1||Math.abs(end.y-(bb.y+13))>1)issues.push('incorrect row port');for(let card of document.querySelectorAll('.forge-table > rect')){let t=card.parentNode.dataset.table;if(t===e.dataset.source.split('.')[0]||t===e.dataset.target.split('.')[0])continue;let r=card.getBBox();for(let i=0;i<=200;i++){let p=e.getPointAtLength(e.getTotalLength()*i/200);if(p.x>r.x+1&&p.x<r.x+r.width-1&&p.y>r.y+1&&p.y<r.y+r.height-1){issues.push('crossing '+t);break}}}}return issues}''');assert not result,result
 page.get_by_role('button',name='Fit',exact=True).click()
 if os.environ.get('FORGE_SCREENSHOTS'): page.screenshot(path=str(Path(os.environ['FORGE_SCREENSHOTS'])/'DataForgeAI_Unified_Column_Lineage.png'),full_page=True)
 page.get_by_role('checkbox',name='Trace only').check();assert page.locator('.forge-table').count()<21;page.get_by_role('checkbox',name='Trace only').uncheck();page.get_by_role('checkbox',name='Control lineage').uncheck();assert page.locator('.dag-edge[data-kind="CONTROL"]').count()==0
 page.get_by_role('checkbox',name='Table context').uncheck();assert page.locator('.dag-edge[data-kind="TABLE"]').count()==0
 page.get_by_role('combobox',name='Trace direction').select_option('upstream');page.get_by_role('combobox',name='Trace depth').select_option('1');assert page.locator('[data-column="hub_patient.hk"]').count()==1
 page.get_by_role('button',name='Select parent table').click();assert 'Table trace: sat_patient' in page.locator('.graph-status').inner_text()
 page.get_by_role('button',name='Architecture overview').click();assert page.locator('.forge-column').count()==0
 page.get_by_role('checkbox',name='Group layers').uncheck();assert page.locator('.forge-table').count()==21
 page.get_by_role('button',name='Data model',exact=True).click();assert page.get_by_text('Physical data catalog',exact=True).count()==1
 assert not errors,errors
 print('PASS: overview, 21 table nodes, dependency ranks, table focus, expandable rows, direct column selection, exact column ports, no sampled unrelated node intersections, filters, parent selection, overview reset, DAG toggle, catalog, no browser errors.');b.close()

"""Lifecycle browser checks on the standalone demo (and optional local server)."""
import os,json
from pathlib import Path
from playwright.sync_api import sync_playwright
base=Path(__file__).resolve().parents[1]/'generated'/'lifecycle-demo'/'index.html'
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or None,args=['--no-sandbox']);p=b.new_page(viewport={'width':1680,'height':1150});p.set_default_timeout(7000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)));p.on('dialog',lambda d:(errors.append(d.message),d.dismiss()))
 if os.environ.get('FORGE_URL'):p.goto(os.environ['FORGE_URL'])
 else:p.set_content(base.read_text())
 p.wait_for_timeout(200);assert not errors,errors
 life=p.evaluate('()=>({state:life.state,meta:life.meta})');s=life['state'];h=s['baselines']['v1.0'];latest=s['latest'];w=s['workspaces']['REQ-043']['head'];assert p.locator('.forge-table').count()==22
 p.get_by_role('combobox',name='Architecture revision').select_option(w);p.wait_for_timeout(200);assert p.evaluate('()=>lifeCurrent')==w
 p.get_by_role('combobox',name='Compare base revision').select_option(h);p.wait_for_timeout(200);assert p.evaluate('()=>lifeDiff.status.dim_patient')=='MODIFIED';assert p.evaluate('()=>lifeDiff.status.dim_provider')=='MODIFIED';assert p.evaluate('()=>lifeDiff.status.report_patient_region')=='ADDED';assert p.locator('[data-table="dim_patient"] > rect').get_attribute('stroke')=='#b17816'
 p.get_by_role('checkbox',name='Emphasize changed tables').check();assert p.locator('[data-table="src_patient"]').get_attribute('opacity')=='.22' or p.locator('[data-table="src_patient"]').get_attribute('opacity')=='0.22'
 if os.environ.get('FORGE_SCREENSHOTS'):p.screenshot(path=str(Path(os.environ['FORGE_SCREENSHOTS'])/'DataForgeAI_V4_Comparison.png'),full_page=True)
 p.get_by_role('button',name='Changes',exact=True).click();assert p.get_by_text('Semantic architecture changes',exact=True).count()==1;assert p.get_by_text('UPDATE · tables/dim_patient/description',exact=True).count()==1;assert p.get_by_text('ADD · tables/dim_patient/columns/region_normalized',exact=True).count()==1
 p.get_by_role('button',name='History',exact=True).click();assert p.get_by_text('Architecture revision history',exact=True).count()==1
 p.get_by_role('button',name='Requirements',exact=True).click();assert p.get_by_text('Requirement workspaces',exact=True).count()==1
 p.get_by_role('button',name='Latest approved',exact=True).click();p.wait_for_timeout(200);assert p.evaluate('()=>lifeCurrent')==latest
 p.get_by_role('button',name='Synchronization',exact=True).click();assert p.get_by_text('MISSING',exact=True).count()==1;assert p.get_by_text('UNKNOWN',exact=True).count()>0
 if os.environ.get('FORGE_SCREENSHOTS'):p.screenshot(path=str(Path(os.environ['FORGE_SCREENSHOTS'])/'DataForgeAI_V4_Synchronization.png'),full_page=True)
 p.get_by_role('button',name='Architecture',exact=True).click();p.locator('[aria-label="Search graph"]').fill('sat_patient.hk');p.get_by_role('button',name='Find',exact=True).click();assert p.locator('[data-column="hub_patient.hk"]').count()==1
 p.get_by_role('combobox',name='Architecture revision').select_option(h);p.wait_for_timeout(200);assert p.evaluate('()=>lifeCurrent')==h;assert p.locator('[data-column="hub_patient.hk"]').count()==1
 assert not errors,errors;print('PASS: revision selection, historical graph, comparison overlays, change emphasis, history, requirements, environment drift, and persistent column trace.');b.close()

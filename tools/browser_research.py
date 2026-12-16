"""P5.1 browser acceptance through an in-process bridge and real FastAPI TestClient.
Requires optional playwright and Chromium. No real network request is made. Storage is simulated because about:blank has no origin.
"""
import os
import sys
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from app import app
client=TestClient(app)

def main():
    with sync_playwright() as pw:
        opts={'args':['--no-sandbox']}
        if os.getenv('CHROMIUM_PATH'): opts['executable_path']=os.environ['CHROMIUM_PATH']
        browser=pw.chromium.launch(**opts)
        page=browser.new_page(viewport={'width':1600,'height':1000})
        errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
        def api(path,opts):
            res=client.request(opts.get('method','GET'),path,content=opts.get('body'),headers=opts.get('headers',{}))
            return {'ok':res.is_success,'body':res.json()}
        f=ROOT/'frontend';h=(f/'index.html').read_text(encoding='utf-8')
        h=h.replace('<link rel="stylesheet" href="/static/styles.css">','<style>'+(f/'styles.css').read_text(encoding='utf-8')+'</style>')
        for name in ['app','flowsheet','analysis']:
            h=h.replace(f'<script defer src="/static/{name}.js"></script>','')
        script='window.fetch=async (p,o={})=>{let r=await localApi(p,o);return {ok:r.ok,json:async()=>r.body}};'
        def load(page, saved=None):
            page.expose_function('localApi',api)
            storage='window.mockStore='+json.dumps(saved or {},ensure_ascii=False)+';Object.defineProperty(window,"localStorage",{value:{getItem:k=>mockStore[k]??null,setItem:(k,v)=>{mockStore[k]=v}}});'
            page.set_content(h.replace('</body>','<script>'+storage+script+'</script>'+''.join('<script>'+(f/(name+'.js')).read_text(encoding='utf-8')+'</script>' for name in ['flowsheet','app','analysis'])+'</body>'))
            page.wait_for_selector('#calc-banner[data-state=success]')
        load(page)
        page.click('[data-tab=analysis]');page.wait_for_function("document.querySelector('#sweep-x').options.length>0")
        page.click('#scenario-create');page.fill('#scenario-name','ДЭГ 98%');page.click('#scenario-submit');page.wait_for_selector('#scenario-dialog',state='hidden')
        page.locator('#scenario-list .scenario-row').nth(1).get_by_text('Копия',exact=True).click()
        page.fill('#scenario-name','ДЭГ 96%');page.fill('#scenario-editor input[name=lean_pct]','96');page.click('#scenario-submit');page.wait_for_selector('#scenario-dialog',state='hidden')
        assert page.locator('#scenario-list input:checked').count()==2
        assert page.locator('#scenario-list .scenario-row').count()==3
        # Editing the live case must not change the stored scenarios or their curves.
        page.uncheck('#auto');page.fill('#lean_pct','97');page.fill('#q','0')
        page.select_option('#sweep-x','q');page.select_option('#sweep-y','outlet_point_c');page.select_option('#sweep-y2','net_heat_kw')
        page.fill('#sweep-start','1');page.fill('#sweep-end','5');page.fill('#sweep-count','5');page.click('#sweep-run')
        page.wait_for_function("document.querySelectorAll('#sweep-svg-image circle').length===20")
        assert 'Y1 · ТТР выхода' in page.locator('#sweep-svg-image').text_content()
        assert 'Y2 · Тепло регенерации' in page.locator('#sweep-svg-image').text_content()
        assert page.locator('#sweep-legend button').count()==4
        assert page.evaluate('activeChart().curves.map(c=>c.spec.case.lean_pct)')==[98,98,96,96]
        if os.getenv('GASDEHYD_SHOTS'):
            shots=Path(os.environ['GASDEHYD_SHOTS']);shots.mkdir(parents=True,exist_ok=True)
            page.evaluate('window.scrollTo(0,0)');page.screenshot(path=str(shots/'dual.png'),full_page=True)
        # X zoom, Y zoom, restore. SVG paths are clipped, data is not changed.
        page.click('#zoom-in');assert page.locator('#sweep-svg-image circle').count()<20
        page.click('#zoom-y-in');assert page.evaluate('activeChart().view.ys.net_heat_kw[1] > activeChart().view.ys.net_heat_kw[0]')
        page.click('#zoom-reset');assert page.locator('#sweep-svg-image circle').count()==20
        # A third Y or a different X is rejected without clearing the current chart.
        page.select_option('#sweep-y','water_kg_h');page.select_option('#sweep-y2','');page.click('#sweep-add');page.wait_for_selector('#sweep-status[data-state=error]');assert page.locator('#sweep-legend button').count()==4
        page.select_option('#sweep-x','pressure');page.click('#sweep-add');page.wait_for_selector('#sweep-status[data-state=error]');assert 'Ось X' in page.locator('#sweep-status').inner_text()
        page.click('#chart-new');page.select_option('#sweep-x','pressure');page.select_option('#sweep-y','water_kg_h');page.select_option('#sweep-y2','');page.fill('#sweep-start','3');page.fill('#sweep-end','5');page.fill('#sweep-count','3');page.click('#sweep-run');page.wait_for_function("document.querySelectorAll('#sweep-svg-image circle').length===6")
        assert page.locator('#other-charts svg').count()==1
        page.locator('#other-charts [data-activate]').click();assert page.locator('#sweep-svg-image circle').count()==20
        assert page.locator('#other-charts svg circle').count()==6
        if os.getenv('GASDEHYD_SHOTS'):
            page.evaluate('window.scrollTo(0,0)');page.screenshot(path=str(shots/'workspace.png'),full_page=True)
        for key in ['csv','svg','png','save']:
            with page.expect_download() as info: page.click('#sweep-'+key)
            item=info.value;assert item.path().stat().st_size>100
            if key=='save':
                d=json.loads(item.path().read_text());assert len(d['charts'])==2 and len(d['charts'][0]['curves'])==4
                page.click('#sweep-clear');page.locator('#sweep-file').set_input_files(str(item.path()));page.wait_for_function("document.querySelectorAll('#sweep-svg-image circle').length===20");assert page.locator('#other-charts svg').count()==1
        with page.expect_download() as info: page.click('#scenario-export')
        item=info.value;assert len(json.loads(item.path().read_text())['scenarios'])==2
        page.locator('#scenario-file').set_input_files(str(item.path()));page.wait_for_function("document.querySelectorAll('#scenario-list .scenario-row').length===5")
        page.locator('#scenario-list .scenario-row').nth(4).get_by_text('Удалить',exact=True).click();page.locator('#scenario-list .scenario-row').nth(3).get_by_text('Удалить',exact=True).click()
        # Restored scenarios use localStorage and can be reopened after reload.
        saved=page.evaluate('mockStore');page.close();page=browser.new_page(viewport={'width':1600,'height':1000});page.on('pageerror',lambda e: errors.append(str(e)));load(page,saved);page.click('[data-tab=analysis]');page.wait_for_function("document.querySelectorAll('#scenario-list .scenario-row').length===3")
        assert 'ДЭГ 96%' in page.locator('#scenario-list').inner_text()
        assert not errors,errors
        browser.close();print('P5.1 browser acceptance: passed (in-process bridge, actual FastAPI TestClient, simulated storage).')
if __name__=='__main__':main()

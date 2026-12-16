"""Optional browser smoke with real FastAPI TestClient via an in-process bridge.
Install requirements-dev.txt and playwright; use CHROMIUM_PATH or playwright install chromium.
No external network; browser navigation not required. This is not a real HTTP E2E test.
"""
import os
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from app import app
client=TestClient(app)

def api(path,opts):
    res=client.request(opts.get('method','GET'),path,content=opts.get('body'),headers=opts.get('headers',{}))
    return {'ok':res.is_success,'body':res.json()}

def main():
    f=ROOT/'frontend'; h=(f/'index.html').read_text(encoding='utf-8')
    h=h.replace('<link rel="stylesheet" href="/static/styles.css">','<style>'+(f/'styles.css').read_text(encoding='utf-8')+'</style>').replace('<script defer src="/static/app.js"></script>','').replace('<script defer src="/static/flowsheet.js"></script>','')
    h=h.replace('</body>','<script>window.fetch=async (p,o={})=>{let r=await localApi(p,o);return {ok:r.ok,json:async()=>r.body}};</script><script>'+(f/'flowsheet.js').read_text(encoding='utf-8')+'</script><script>'+(f/'app.js').read_text(encoding='utf-8')+'</script></body>')
    shots=Path(os.environ['GASDEHYD_SHOTS']) if 'GASDEHYD_SHOTS' in os.environ else None
    if shots: shots.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        opts={'args':['--no-sandbox']}; exe=os.environ.get('CHROMIUM_PATH')
        if exe: opts['executable_path']=exe
        browser=pw.chromium.launch(**opts); page=browser.new_page(viewport={'width':1600,'height':1000},color_scheme='light'); errors=[];page.on('pageerror',lambda e: errors.append(str(e)));page.expose_function('localApi',api);page.set_content(h)
        def wait(): page.wait_for_function("document.querySelector('#status').textContent.startsWith('Расчёт актуален')")
        wait();assert page.locator('.metric').count()==8;assert '-0,53' in page.locator('#metrics').inner_text() or '−0,53' in page.locator('#metrics').inner_text()
        if shots: page.screenshot(path=str(shots/'p4_light.png'),full_page=True)
        page.select_option('select[name=topology]','parallel');wait();assert page.locator('[data-device=A2]').count()==1
        page.fill('#capacity_a','3.5');page.fill('#capacity_b','2');page.fill('#gas_split','65.3');page.fill('#deg_split','61');wait();assert '60,0–70,0' in page.locator('#nominal').inner_text();assert '65,3 / 34,7' in page.locator('#gas-share').inner_text()
        page.locator('[data-device=A2]').click();assert 'А-102' in page.locator('#detail').inner_text()
        if shots: page.screenshot(path=str(shots/'p4_parallel.png'),full_page=True)
        page.select_option('#theme','dark');assert page.locator('html').get_attribute('data-theme')=='dark'
        if shots: page.screenshot(path=str(shots/'p4_dark.png'),full_page=True)
        page.select_option('select[name=topology]','reserve_a');wait();assert 'Отключён' in page.locator('[data-device=A2]').text_content();assert 'Превышение' in page.locator('#warnings').inner_text()
        page.select_option('select[name=topology]','single');wait();page.select_option('select[name=mode]','design');wait();assert 'Подбор успешен' in page.locator('#design-note').inner_text()
        page.fill('#target','-10');page.wait_for_function("document.querySelector('#status').textContent==='Подбор завершён с ограничениями'");assert 'Цель недостижима' in page.locator('#design-note').inner_text()
        page.select_option('select[name=mode]','direct');wait();page.fill('#q','0');page.wait_for_selector('#error:visible');assert page.locator('#stale').is_visible();page.fill('#q','5');wait();assert not page.locator('#stale').is_visible()
        page.click('[data-tab=profile]');assert page.locator('.profile-plot').count()==3
        if shots: page.screenshot(path=str(shots/'p4_profile.png'),full_page=True)
        page.click('[data-tab=streams]');assert 'G-04' in page.locator('#streams').inner_text();page.click('[data-tab=method]');assert page.locator('.source-list a').count()>=6
        assert not errors,errors
        browser.close();print('Browser smoke: passed (real API via in-process bridge; not live HTTP navigation).')
if __name__=='__main__':main()

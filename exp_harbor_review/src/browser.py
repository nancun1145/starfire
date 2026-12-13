"""Playwright headless QA helpers. Run the HTTP server from the repository root."""
import os, json, time, shutil, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
X=Path(__file__).resolve().parents[1]
S=X/"shots"
R=X/"records"
BASE=os.getenv("HARBOR_ROOT","http://127.0.0.1:8765")
def save(file,obj):
    (R/file).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
def launch(p):
    return p.chromium.launch(executable_path=shutil.which('chromium'),headless=True,
        args=['--no-sandbox','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader','--disable-dev-shm-usage','--disable-background-timer-throttling'])
def setup(b,log,w=1280):
    pg=b.new_page(viewport=dict(width=w,height=w*9//16),device_scale_factor=1)
    pg.on('console',lambda m:log.append([m.type,m.text[:400]]) if m.type in ('error','warning') else None)
    pg.on('pageerror',lambda e:log.append(['error',str(e)[:400]]))
    pg.on('response',lambda r:log.append(['http',r.status,r.url]) if r.status>=400 else None)
    pg.on('requestfailed',lambda r:log.append(['request',r.url,r.failure]))
    return pg
if __name__=='__main__':
    out={}
    with sync_playwright() as p:
        b=launch(p)
        for key,url,api in [('lab','/exp_ai_pipeline/poc_ai_pipeline_t6_t7.html','__AI_LAB__'),('proxy','/exp_concept_proxy/poc_concept_proxy.html?layer=l3&hud=0','__proxyExp')]:
            rec=out[key]=dict(url=url,log=[],browser=b.version)
            page=setup(b,rec['log'])
            try:
                page.goto(BASE+url,timeout=90000)
                page.wait_for_function(f'window.{api}?.isReady()',timeout=90000)
                rec['isReady']=True
                if key=='lab':
                    for n in (1,3):
                        page.evaluate(f'__AI_LAB__.setTab({n});__AI_LAB__.setPaused(true)')
                        page.wait_for_timeout(1200)
                        rec[str(n)]=page.evaluate('__AI_LAB__.getLayoutAudit()')
                        page.screenshot(path=S/f'lab{n}.png')
                else:
                    page.evaluate('__proxyExp.setCaptureFreeze(true);__proxyExp.setSimTime(6);__proxyExp.renderNow()')
                    rec.update(page.evaluate('({actors:__proxyExp.getL3ActorAudit(),reflection:__proxyExp.getReflectStats(),state:__proxyExp.getState()})'))
                    page.screenshot(path=S/'proxy.png')
            except Exception as e:
                rec['exception']=str(e)
                page.screenshot(path=S/f'{key}-error.png')
            print(key,rec.get('isReady'),rec.get('exception'),rec['log'][:3],flush=True)
            save('baseline.json',out)
            page.close()
        b.close()

"""Capture at ONE device pixel per CSS pixel, no browser zoom."""
from look import *
from PIL import Image,ImageChops
def shot(pg,file):
    pg.screenshot(path=S/file,animations='disabled')
def shots():
    log=[];runs=[]
    with sync_playwright() as p:
        b=launch(p)
        pg=open_demo(b,log)
        for width in [1280,1920,1344]:
            pg.set_viewport_size(dict(width=width,height=width*9//16))
            if width==1280:
                shot(pg,'pair-new.png')
                pg.click('#old')
                shot(pg,'pair-old.png')
                pg.click('#new')
                pg.click('#handover')
                shot(pg,'interface.png')
                pg.mouse.wheel(0,180)
                pg.click('#full')
            wh=pg.evaluate('()=>[...Object.values(document.getElementById("game").getBoundingClientRect().toJSON()),devicePixelRatio]')
            assert wh[:4]==[0,0,width,width*9//16],wh
            runs.append(wh)
            for k in ('new','old'):
                for t,name in [(2.25,'carry'),(4.6,'reach'),(5.36,'transfer'),(6.1,'after')]:
                    pg.evaluate('([k,t])=>harbor.set(k,"job",t,"normal")',[k,t])
                    shot(pg,f'{k}-{width}-{name}.png')
                if width!=1344:continue
                for m,t,v,name in [('still',0,'normal','still'),('job',4.6,'leak','leak'),('job',4.6,'debug','trace'),('job',0,'normal','arrival'),('job',7.5,'normal','empty')]:
                    pg.evaluate('args=>harbor.set(...args)',[k,m,t,v])
                    shot(pg,f'{k}-{name}.png')
                if k=='new':
                    pg.evaluate('harbor.set("new","cut",0,"normal")')
                    shot(pg,'l2.png')
            print(width,wh,flush=True)
        pg.keyboard.press('Escape')
        pg.click('#cut')
        pg.wait_for_timeout(300); cut=pg.evaluate('harbor.snapshot()')
        pg.click('#play');pg.keyboard.press('ArrowRight')
        pg.click('#old');pg.click('#job')
        pg.wait_for_timeout(250);job=pg.evaluate('harbor.snapshot()')
        pg.click('#play'); pg.click('#handover')
        pg.select_option('#variant','debug')
        pg.mouse.wheel(0,360); check=pg.evaluate('({state:harbor.snapshot(),storage:Object.keys(localStorage),network:performance.getEntriesByType("resource").filter(r=>r.name.startsWith("http")).map(r=>r.name)})')
        b.close()
    save('screen.json',dict(log=log,sizes=runs,cut=cut,job=job,afterWheel=check))
    for k in ['new','old']:
        rect=(195,478,521,671) if k=='new' else (760,406,1074,650)
        for typ,src in [('before','1344-reach'),('inflight','1344-transfer'),('landed','1344-after'),('unmasked','leak')]:
            im=Image.open(S/f'{k}-{src}.png').crop(rect)
            im.resize((im.width*3,im.height*3),Image.Resampling.NEAREST).save(S/f'{k}-3x-{typ}.png')
        a=Image.open(S/f'{k}-1344-reach.png');b=Image.open(S/f'{k}-leak.png')
        ImageChops.difference(a,b).save(S/f'{k}-mask-diff.png')
    print(log)
if __name__=='__main__':shots()

"""Compare otherwise identical real framebuffers. Run separately from the interactive code and prior to compression."""
from look import *
from PIL import Image,ImageDraw
import base64,io,numpy as np
def frame(pg,k,t,view='normal',layer='all'):
    b64=pg.evaluate('''([k,t,v,l])=>{harbor.render(k,'job',t,v,l)
      return document.getElementById('game').toDataURL().split(',')[1]}''',[k,t,view,layer])
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(b64))).convert('RGB'))
def describe(a,b):
    delta=np.max(abs(a.astype(int)-b),axis=2)
    y,x=np.where(delta>4)
    return dict(changed=int((delta>0).sum()),gt4=len(y),gt16=int((delta>16).sum()),box=[int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)] if len(x) else None)
def run():
    out=dict(log=[],states={})
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=shutil.which('chromium'),args=['--no-sandbox','--disable-gpu','--disable-dev-shm-usage'])
        pg=open_demo(b,out['log'])
        for k in ['new','old']:
            d=out['states'][k]={}
            plate=frame(pg,k,0,layer='plate')
            for t in (5.0,5.2,5.36,5.5,5.67,6.1,8.0):
                withBox=frame(pg,k,t);without=frame(pg,k,t,layer='nobox')
                d[str(t)]=describe(withBox,without)
                if t==6.1:
                    diff=np.abs(withBox.astype(int)-without).astype('uint8')
                    Image.fromarray(diff).save(S/f'{k}-box-diff.png')
                    Image.fromarray(without).save(S/f'{k}-nobox.png')
                    no=frame(pg,k,t,'leak'); no2=frame(pg,k,t,'leak','nobox')
                    d['unmaskedBox']=describe(no,no2)
                    first=frame(pg,k,t,'raw');first2=frame(pg,k,t,'raw','nobox')
                    d['initialBillboardBox']=describe(first,first2)
            d['occlusion']=describe(frame(pg,k,4.6),frame(pg,k,4.6,'leak'))
            # A true C3 minus C2 pixel comparison. No editing or re-encoding of the plates.
            rect=(183,460,540,680) if k=='new' else (803,160,1343,750)
            for t in [0,4.6,6.1]:
                u=frame(pg,k,t); v=frame(pg,k,t,'raw')
                delta=np.abs(u.astype(int)-v).astype('uint8')
                x,y,xx,yy=rect
                d[f'fix{t}']=describe(u,v)
                Image.fromarray(delta).save(S/f'{k}-fix-diff-{t}.png')
                delta[y:yy,x:xx]=0
                d[f'fix{t}']['unexpected']=int((delta>0).any(-1).sum())
            print(k,d,flush=True)
            save('ablation.json',out)
        b.close()
if __name__=='__main__':run()

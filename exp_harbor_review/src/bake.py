from scene import *
from browser import launch,setup,sync_playwright
import base64,time
B64=lambda f:base64.b64encode(f.read_bytes()).decode()
def bake(sfx,first=False):
    planData=read(R/f'geometry{sfx}.json')
    if sfx:
        for k,vals in read(D/'fix.json').items():G[k].update(vals)
    log=[];stats=dict(messages=log,sets={})
    with sync_playwright() as p:
        b=launch(p);page=setup(b,log);page.add_script_tag(content=(X/'src/ship.js').read_text())
        page.evaluate('s=>loadShip(s)','data:model/gltf-binary;base64,'+B64(T/'hero_ship_lod.glb'))
        page.evaluate("s=>packageTexture(s)",'data:image/webp;base64,'+B64(A/'l3_dock_porters_8f.webp'))
        stats['gl']=page.evaluate('renderInfo')
        print(stats['gl'],flush=True)
        for k,g in G.items():
            tic=time.monotonic()
            q=planData[k];cam=q['camera'];rect=[200,460,268,212] if k=='new' else [800,160,538,590]
            d=np.array(q['direction']);r=np.array([d[1],-d[0]])
            wl,_=hull();local=wl[:,0,None]*d+wl[:,1,None]*r
            centers=[dockpos(k,min(i/24,3.8)) for i in range(93)]
            sheets=[];bounds=[]
            for start in range(0,len(centers),16):
                seg=centers[start:start+16]
                request=dict(c=cam,dir=d.tolist(),rect=rect,centers=[x.tolist() for x in seg],metres=M['LOA'],draft=M['draftM'])
                buf=base64.b64decode(page.evaluate('d=>bake(d)',request))
                folder=X/'cache';folder.mkdir(exist_ok=True)
                file=folder/f'{k}{sfx}-{start}.webp'
                file.write_bytes(buf)
                im=Image.open(file)
                w,h=rect[2:]
                for i in range(len(seg)):
                    x,y=i%4*w,i//4*h
                    box=im.crop((x,y,x+w,y+h)).getchannel('A').getbbox()
                    if not box or min(box[:2])<=0 or box[2]>=w or box[3]>=h: raise ValueError([file,i,box])
                    bounds.append([box[0]+rect[0],box[1]+rect[1],box[2]+rect[0],box[3]+rect[1]])
                sheets.append(file.name)
            metrics=dict(seconds=round(time.monotonic()-tic,3),rect=rect,sheets=sheets,bounds=bounds,
               contact=[proj(cam,u+local).round(2).tolist() for u in centers])
            if sfx:
                # 11 intervals ending exactly on the bench. Solve the initial vertical speed for g=9.81.
                dur=11/24; z0=1.60 if first else 1.90; vz=(g['dropZ']+.18-z0+4.905*dur*dur)/dur
                boxes=[]
                for j in range(12):
                    t=j/24; loc=np.array(q['edge'])+np.array(q['normal'])*(.45+(.71 if first else 1.05)*j/11)
                    boxes.append([*loc,z0+vz*t-4.905*t*t])
                small=[320,560,65,70] if k=='new' else [852,460,120,150]
                request.update(rect=small,centers=[q['center']]*12,boxes=boxes)
                buf=base64.b64decode(page.evaluate('d=>bake(d)',request))
                file=folder/f'{k}-crate.webp';file.write_bytes(buf)
                metrics.update(boxes=boxes,boxFile=file.name,boxRect=small)
            write(folder/f'{k}{sfx}.json',metrics)
            stats['sets'][k]={k:v for k,v in metrics.items() if k!='contact'}
            print(k,metrics['seconds'],bounds[0],bounds[-1],flush=True)
            write(R/f'bake{sfx}.json',stats)
        b.close()
if __name__=='__main__': bake(sys.argv[1] if len(sys.argv)>1 else '', '--first' in sys.argv)

"""Recompute C0 and C1 directly from immutable files. No import of legacy QA."""
from pathlib import Path
import json,hashlib,math,csv,subprocess,sys,platform
import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageDraw, ImageFont
X=Path(__file__).resolve().parents[1]; ROOT=X.parent
N=ROOT/'exp_ai_pipeline/exp1_l2_to_l3'; T=N.parent/'exp3_t7_ship'
E=ROOT/'assets/scenes_e'; O=E/'bronze_land_cinema_exp/l3_river_clean'; I=E/'bronze_land_l3_river'
P=ROOT/'exp_concept_proxy/assets/l3'; A=O.parent/'actors'
S=X/'shots'; R=X/'records'; D=X/'data'
read=lambda f:json.loads(f.read_text())
def write(f,data): f.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def arr(f,mode=None):
    im=Image.open(f)
    return np.array(im.convert(mode) if mode else im)
def decode():
    m=read(N/'exp1_metrics.json'); d=m['depthMeters']
    ids=arr(N/'l3_object_id.png','L'); raw=arr(N/'l3_depth_3d.png')
    assert raw.max()>255
    z=d['min']*(d['max']/d['min'])**(1-raw.astype(float)/65535)
    z[ids==0]=np.nan
    return m,ids,z
def c0():
    m,ids,z=decode();meta=read(P/'l3_proxy_meta.json'); paths=read(P/'l3_walk_paths_3d.json')
    clean=arr(O/'water_mask.webp','RGB')[:,:,0]; old=arr(P/'l3_water_mask_3d.webp','RGB')[:,:,0]; water=arr(N/'l3_water_mask_3d.png')
    normal=arr(N/'l3_normal_3d.png','RGB')
    w=read(N/'l3_wireframe_edges.json')
    wire={k:len(v) for k,v in w.items()}
    uv=[[round(t['u']*1344),round(t['v']*756)] for t in paths['routes']['bridge']['pts']]
    bad=[(x,y,int(ids[y,x])) for x,y in uv]
    def sample(x,y):return dict(x=x,y=y,cleanR=int(clean[y,x]),oldR=int(old[y,x]),newL=int(water[y,x]),newID=int(ids[y,x]),depth=round(z[y,x],3) if ids[y,x] else None,normal=normal[y,x].tolist())
    anchors=[sample(*pt) for pt in [(1032,586),(1048,602),(342,645),(372,650),(406,655),(395,608),(450,635),(500,621),(830,522),(880,564),(600,647),(256,650),(248,625),(347,581)]]
    # Is depth an optical-axis distance or a radial distance? Test inside the known water plane.
    y,x=np.where(ndi.binary_erosion((ids==2)&(water>=128),iterations=3)); f=1344*35/36; p=math.radians(4.6)
    Z=17.5/(math.sin(p)+(y-377.5)/f*math.cos(p))
    diag=dict(axisMedianAE=float(np.median(abs(Z-z[y,x]))),rayMedianAE=float(np.median(abs(Z*np.sqrt(1+((x-671.5)**2+(y-377.5)**2)/f**2)-z[y,x]))))
    t=read(T/'exp3_metrics.json')
    at={f.name:dict(size=Image.open(f).size,mode=Image.open(f).mode,alphaCount=int((arr(f,'RGBA')[:,:,3]>128).sum())) for f in T.glob('ship_l3_8dir*')}
    o=dict(camera=m['cam_l3'],oldCamera=meta['camera'],depth=m['depthMeters'],waterTest=diag,wireSegments=wire,ship3=t['recommendedPlacement']['l3_river_clean']['mooredShip'],atlases=at,samples=anchors,wrongBridgeUV=bad,skyCount=sum(int(v==0) for x,y,v in bad),waterCount={k:int((v>=128).sum()) for k,v in [('oldClean',clean),('oldProxy',old),('new',water)]},ids={str(i):int((ids==i).sum()) for i in np.unique(ids)})
    write(R/'C0.json',o)
    print(o['waterCount'],diag,anchors[:2],o['skyCount'])
    ff=[O.parent/"props/props_meta.json",O.parent/"props/prop_l3_dock_occluder.webp",*N.glob('*'),*P.glob('*.json'),P/'l3_water_mask_3d.webp',O/'base.webp',O/'water_mask.webp',O/'clean_meta.json',I/'base.webp',*T.glob('ship_l3*'),T/'hero_ship_lod.glb',T/'exp3_metrics.json',*A.glob('l3*'),*A.glob('walkers*'),N.parent/'tools/run_exp1_l2_to_l3.py',N.parent/'tools/verify_ai_pipeline.py',N.parent/'js/t7_kuwahara_gl.js',N.parent/'poc_ai_pipeline_t6_t7.html',P.parents[1]/'poc_concept_proxy.html',P.parents[1]/'tools/fit_proxy_l3.py',N.parent/'tools/run_exp3_t7_ship.py']+[ROOT/'docs'/f for f in ('CONCEPT_FIRST_3D_PROXY_REPORT.md','AI_PIPELINE_T6_T7_REPORT.md','HANDOFF_PHASE3_AND_ENGINE_V2.md')]
    git=lambda *args:subprocess.check_output(['git','-C',str(ROOT),*args],text=True).strip()
    write(R/'inputs.json',dict(repo='nancun1145/starfire',branch='exp/ai-pipeline-t6-t7',head=git('rev-parse','HEAD'),files=[dict(path=str(f.relative_to(ROOT)),bytes=f.stat().st_size,sha256=sha(f),gitBlob=git('rev-parse','HEAD:'+str(f.relative_to(ROOT)))) for f in sorted(ff)]))
def region_metric(im,dx=0):
    # nearest Sobel-p88 edge, chessboard. Use log-decoded depth, do not silently fall back to screen splits.
    _,ids,z=decode()
    y,x=np.indices(ids.shape)
    def proj(X,Y,Z):
        a=math.radians(-5.5);p=math.radians(4.6)
        X+=6;Y-=50;Z-=17.5
        A=math.cos(a)*X+math.sin(a)*Y;B=-math.sin(a)*X+math.cos(a)*Y
        k=1344*35/36/(B*math.cos(p)-Z*math.sin(p))
        return 671.5+k*A,377.5-k*(math.cos(p)*Z+math.sin(p)*B)
    sy=min(proj(-11.8,105.2,3.1)[1],proj(5.6,100.2,5.5)[1])
    fg=(ids==7)&(z<63)&(y>int(sy-65));tower=(ids==7)&(z>115)&(x>700)
    bridge=(ids==9)|((ids==7)&~fg&~tower&(z<=115)&(x<=int(proj(19.8,105.2,8.4)[0]+35)))
    masks=dict(rail=ids==9,bridge=bridge,jettyStalls=fg,tower=tower,temple=ids==8,citadel=ids==5,all=ids>=3)
    g=arr(im,'L').astype(float)
    norm=np.hypot(*[ndi.sobel(g,k,mode='mirror') for k in (0,1)])
    dist=ndi.distance_transform_cdt(norm<np.percentile(norm,88),metric='chessboard')
    result={}
    for k,m in masks.items():
        yy,xx=np.where(m&~ndi.binary_erosion(m,np.ones((3,3)),border_value=1))
        ok=xx+dx<1344
        ds=dist[yy[ok],xx[ok]+dx].clip(0,32)
        result[k]=dict(med=float(np.median(ds)),n=len(ds),offscreen=int((~ok).sum()),mean=round(float(ds.mean()),3))
    return result
def c1():
    for line in (R/'lock.sha256').read_text().splitlines():
        h,p=line.split();assert sha(X/p)==h
    a=read(D/'first.json'); lim=a['limits']; rep={}
    for (k,i,x,y),(u,v) in zip(read(D/'key.json'),read(D/'repeat.json'),strict=True):
        rep.setdefault(k,{})[a['keys'][i]]=dict(second=[x+u,y+v],error=round(math.dist(a[k][i],[x+u,y+v]),2))
    write(R/'repeat.json',rep)
    print('repeat',[(k,max(v['error'] for v in r.values())) for k,r in rep.items()])
    cases={}
    for name,art,f,dx in [('current','new',N/'l3_coherent_nb3.png',0),('query48','new',N/'l3_coherent_nb3.png',48),('panorama','l2',N/'l2_full_s2.webp',0),('independent','historic',I/'base.webp',0)]:
        legacy=region_metric(f,dx)
        rows=[]
        out=Image.open(f).convert('RGB'); dr=ImageDraw.Draw(out);font=ImageFont.truetype('DejaVuSans-Bold.ttf',14)
        for i,key in enumerate(a['keys']):
            x,y=a['proxy'][i];x+=dx;q=a[art][i]
            err=round(math.dist([x,y],q),2) if q else None
            good=bool(q and err<=(lim['contactPx'] if key=='J' else lim['scenePx']) and max(rep[art][key]['error'],rep['proxy'][key]['error'])<=lim['repeatPx'])
            rows.append(dict(id=key,reference=[x,y],actual=q,delta=[q[0]-x,q[1]-y] if q else None,px=err,accepted=good))
            if q:
                dr.line([(x,y),tuple(q)],'#ff845c',2)
                dr.ellipse((q[0]-4,q[1]-4,q[0]+4,q[1]+4),fill='#fee493',outline='#22180b',width=1)
            dr.rectangle((x-6,y-6,x+6,y+6),outline='#48f1ff',width=2)
            dr.text((x-7,y-27),key,font=font,fill='white',stroke_width=2,stroke_fill='#172128')
        out.save(S/(name+'.png'))
        worst=max(r['px'] for r in rows if r['px'] is not None)
        old=max(v['med'] for v in legacy.values())
        # Inspect braziers against the common L2 roles, not a candidate's own strings.
        # Occlusion notes stay separate, since the high shot can see feet hidden by the low parapet.
        bowls=a[art][5:9]
        order=bool(all(bowls) and all(bowls[i][0]<bowls[i+1][0] for i in range(3))
                   and a['order'][art][:4]==a['order']['l2'][:4])
        case=dict(regression=legacy,worstMedian=old,oldPass=old<=5,landmarks=rows,order=a['order'][art],orderMatch=order,missing=[r['id'] for r in rows if r['actual'] is None],worst=[r for r in rows if r['px']==worst],scene=order and all(r['accepted'] for r in rows if r['id']!='J'),local=rows[9]['accepted'])
        cases[name]=case
        print(name,old,[v['med'] for v in legacy.values()],case['worst'],case['scene'],case['local'],[r['id'] for r in rows if not r['accepted']])
    write(R/'C1.json',cases)
    with (R/'landmarks.csv').open('w',encoding='utf-8-sig',newline='') as file:
        w=csv.writer(file); w.writerow(['case','id','ref','actual','delta','distance','ok'])
        for k,v in cases.items():
            for r in v['landmarks']:w.writerow([k,*r.values()])
if __name__=='__main__':
    c0();c1()

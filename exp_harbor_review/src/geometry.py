"""Scale test, before loading game sprites. Run from any directory."""
from scene import *
from scipy.spatial import ConvexHull
def calc(k,suffix=''):
    g=G[k]; cam,pt,n,d,start,stop,h=plan(k,g); z=M['quayZ']
    waterline,verts=hull()
    image=Image.open(N/'l3_coherent_nb3.png' if k=='new' else O/'base.webp').convert('RGB')
    front=postpolys(g)
    blocker=poly_mask([g['deck'],g['fascia'],*front]); standing=poly_mask([g['deck'],g['land']])
    painted=wet(g)
    if k=="old" and suffix:
        x,y,w,mh=read(O.parent/'props/props_meta.json')['ship']['dockOccluder']['sceneRect']
        area=np.s_[y:y+mh,x:x+w]
        blocker[area]=arr(O.parent/'props/prop_l3_dock_occluder.webp','RGBA')[:,:,3]>=128
        painted[area]=~blocker[area]
    inherited=arr(N/'l3_water_mask_3d.png') if k=='new' else arr(P/'l3_water_mask_3d.webp','RGB')[:,:,0]
    wm=inherited>=128
    roi=poly_mask([[[175,560],[520,560],[520,700],[175,700]] if k=='new' else [[810,520],[1260,520],[1260,742],[810,742]]])
    waterTest=dict(n=int(roi.sum()),paintWaterProxyDry=int((roi&painted&~wm).sum()),proxyWaterPaintDry=int((roi&wm&~painted).sum()),iou=round((roi&wm&painted).sum()/(roi&(wm|painted)).sum(),4))
    right=np.array([d[1],-d[0]])
    # Local planar clearance from the painted end line along the outward normal.
    deckOffset=max((xy(cam,*uv,z)-pt)@n for uv in g['deck'])
    path3=[]
    for t in np.arange(0,10.001,1/24):
        a=foot(k,t); b=proj(cam,a,z);head=proj(cam,a,z+M['personM'])
        height=b[1]-head[1]
        x,y=np.round(b).astype(int)
        path3.append(dict(s=round(t,4),xy=np.round(b,2).tolist(),worldXY=world(cam,a).round(4).tolist(),h=round(height,3),inside=bool(standing[y,x])))
    posts=[];clear=[]
    for i,(x,y,top,base,r) in enumerate(g['posts']):
        foot3=xy(cam,x,y,z)
        pred=proj(cam,foot3);l=np.clip((foot3-start)@(stop-start)/np.linalg.norm(stop-start)**2,0,1)
        gap=np.linalg.norm(foot3-start-l*(stop-start))
        clear.append(gap)
        pz=cam['h']*(1-(math.tan(cam['p'])+(y-377.5)/cam['f'])/(math.tan(cam['p'])+(base-377.5)/cam['f']))
        posts.append(dict(x=x,near=i in g['order'],contactY=base if i in g['order'] else None,expectedY=round(pred[1],2),errorY=round(base-pred[1],2) if i in g['order'] else None,impliedZ=round(pz,3) if i in g['order'] else None,workerCenterMin=round(gap,3)))
    hulls=[]
    for frame in range(0,93,2):
        t=frame/24;ctr=dockpos(k,t)
        wl=ctr+waterline[:,0,None]*d+waterline[:,1,None]*right
        pixels=proj(cam,wl)
        poly=poly_mask([pixels]);vis=poly&~blocker
        # Full hull envelope at quay height and below, with pile radii in metres.
        cut=verts[verts[:,1]<=z+.12]
        uv=ctr+cut[:,0,None]*d+cut[:,2,None]*right
        clearance=float(((uv-pt)@n).min()-deckOffset)
        sep=[]
        for x,y,top,base,r in g['posts']:
            pos=xy(cam,x,y,z);rad=r*pos[1]/cam['f']
            sep.append(round(float(np.linalg.norm(uv-pos,axis=1).min()-rad),3))
        # Sample actual hull contour nearest 12 evenly spaced points along the perimeter.
        steps=np.linalg.norm(np.roll(wl,-1,axis=0)-wl,axis=1); samples=[]
        for dist in np.arange(12)*steps.sum()/12:
            idx=np.searchsorted(steps.cumsum(),dist,side='right'); f=(dist-steps[:idx].sum())/steps[idx]
            sample=wl[idx]*(1-f)+wl[(idx+1)%len(wl)]*f
            px=proj(cam,sample); x,y=np.round(px).astype(int)
            samples.append([*np.round(px,2),'occluded' if blocker[y,x] else 'water' if painted[y,x] else 'dry',int(inherited[y,x])])
        hulls.append(dict(t=round(t,4),center=proj(cam,ctr).round(3).tolist(),bounds=[pixels.min(0).round(2).tolist(), pixels.max(0).round(2).tolist()],dry=int((vis&~painted).sum()),proxyDryVisible=int((vis&~wm).sum()),blocked=int((poly&blocker).sum()),visible=int(vis.sum()),hullGap=round(clearance,4),pileGap=min(sep),samples=samples))
    overlay=ImageDraw.Draw(image,'RGBA')
    for p in [g['water'],*g['wetBeyond']]:overlay.polygon(path(p),fill=(43,201,243,37))
    for p in [g['deck'],g['land']]:overlay.polygon(path(p),fill=(197,204,100,70),outline='#ebd389',width=2)
    for i,p in enumerate(front):overlay.polygon(path(p),fill=(251,97,79,150) if i in g['order'] else (156,117,240,150))
    overlay.line(path(g['end']),fill='#fff',width=2)
    overlay.line(path([r['xy'] for r in path3]),fill='#f9f1bd',width=2)
    for t in (0,3.81):
        ctr=dockpos(k,t)
        wl=ctr+waterline[:,0,None]*d+waterline[:,1,None]*right
        p=proj(cam,wl);color='#e88c64' if not t else '#7bfeeb'
        overlay.line(path(p)+path(p[:1]),fill=color,width=2)
        if t:
            top=proj(cam,wl,1)
            overlay.line(path(top)+path(top[:1]),fill=color,width=1)
            for i in range(0,len(p),5):overlay.line(path([p[i],top[i]]),color,1)
            overlay.line(path([proj(cam,ctr),proj(cam,ctr,5.83)]),color,2)
    for t in (0,2.2,4.5):
        b=foot(k,t); x,y=proj(cam,b,z); H=y-proj(cam,b,z+1.74)[1]
        col='#fff0bc' if t else '#ffa579'
        overlay.ellipse((x-H*.08,y-H,x+H*.08,y-H*.84),fill=col)
        for pts in [[(0,.85),(0,.42)],[(-.12,.64),(0,.77),(.12,.64)],[(-.11,0),(0,.45),(.11,0)]]:
            overlay.line(path([[x+H*i,y-H*j] for i,j in pts]),col,round(H*.07))
    image.save(S/f'{k}-scale{suffix}.png')
    diff=Image.open(N/'l3_coherent_nb3.png' if k=='new' else O/'base.webp').convert('RGB')
    ar=np.array(diff);ar[roi&painted&~wm]=[26,207,231];ar[roi&~painted&wm]=[254,93,55]
    Image.fromarray(ar).save(S/f'{k}-water{suffix}.png')
    heights=[r['h'] for r in path3]
    w=dict(camera=cam,edge=pt.tolist(),normal=n.tolist(),direction=d.tolist(),start=start.tolist(),end=stop.tolist(),center=h.tolist(),centerWorld=world(cam,h).tolist(),reach=round(np.linalg.norm(stop-(pt+(.45 if suffix else .35)*n)),4),carrierLength=round(np.linalg.norm(stop-start),4),heights=[min(heights),max(heights)],water=waterTest,posts=posts,minWorkerPost=round(min(clear),3),feetOff=sum(not p['inside'] for p in path3),hullGap=min(p['hullGap'] for p in hulls),pileGap=min(p['pileGap'] for p in hulls),dryWorst=max(p['dry'] for p in hulls),proxyDryWorst=max(p['proxyDryVisible'] for p in hulls))
    print(k,{a:b for a,b in w.items() if a not in ('camera','edge','normal','direction','start','end','center','posts')})
    write(R/f'{k}-contacts{suffix}.json',dict(plan=w,carrier=path3,ship=hulls))
    return w
if __name__=='__main__':
    suffix=sys.argv[1] if len(sys.argv)>1 else ''
    if suffix:
        fix=read(D/'fix.json')
        for k in G:G[k].update(fix.get(k,{}))
    result={k:calc(k,suffix) for k in G}
    write(R/f'geometry{suffix}.json',result)

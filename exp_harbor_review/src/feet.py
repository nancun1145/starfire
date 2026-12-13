"""Independently read contact pixels from alpha, separating the two sandals when possible."""
from static import *
from collections import Counter
def inside(x,y,poly):
    hit=False
    for (a,b),(c,d) in zip(poly,poly[1:]+poly[:1]):
        if (b>y)!=(d>y) and x<(c-a)*(y-b)/(d-b)+a: hit=not hit
    return hit
def feet(k,states):
    source=arr(A/'l3_dock_porters_8f.webp','RGBA')[:,:,3]
    first=read(D/'first.json');g=read(D/'surfaces.json')[k]
    meta=read(A/'l3_dock_porters_8f.json')
    # At frames 1/4 legs cross, 6/7 idle they touch. Never count a single opaque cluster twice.
    split=[85,None,86,85,None,86,None,None]
    stamps=[]; allfeet=[]; steps=[]; traces=[]
    img=Image.open(S/(k+'-still.png')).convert('RGB');dr=ImageDraw.Draw(img)
    for f,s in enumerate(states):
        u,v=s['foot'];sf=s['h']/meta['variants'][1]['charHeightPx']
        i=s['frame'];alpha=source[160:,i*160:i*160+160]
        toes=[]
        for x0,x1 in ([(40,split[i]),(split[i],135)] if split[i] else [(40,135)]):
            ys,xs=np.where(alpha[135:,x0:x1]>96)
            # Pixel-centre basis relative to sprite anchor. Count the lowermost visible support.
            ys+=135;xs+=x0
            pos=float(np.median(xs[ys==ys.max()]))+.5
            x=u+s['face']*(pos-80)*sf
            dy=(ys.max()+.5-150)*sf; y=v+dy
            on=inside(x,y,g['deck']) or inside(x,y,g['land'])
            toes.append(dict(x=round(x,2),y=round(y,2),dy=round(dy,2),supported=bool(abs(dy)<=first['limits']['footPx']),inDeck=on))
            if f%3==0:dr.ellipse((x-1,y-1,x+1,y+1),fill='#ff5945' if not on else '#66f7d7' if abs(dy)<=2 else '#feb850')
        stamps.append(dict(frame=f,time=round(f/24,4),sprite=i,merged=len(toes)<2,feet=toes))
        allfeet+=toes
        if f and 0<s['phase']<1 and s['frame']==states[f-1]['frame']:
            steps.append(math.dist(s['foot'],states[f-1]['foot']))
        if k=='new':
            # Conservative complete actor bounds, including source crate even on the clipped return.
            yy,xx=np.where(alpha>96);xx=u+(xx-80)*s['face']*sf;yy=v+(yy-150)*sf
            traces.append([id for x0,y0,x1,y1,id in g['static'] if xx.max()>=x0 and yy.max()>=y0 and xx.min()<=x1 and yy.min()<=y1])
    img.save(S/(k+'-feet.png'))
    water=read(R/f'{k}-contacts-fix.json')['ship']
    samples=[p for a in water for p in a['samples']]
    counts=Counter(p[2] for p in samples)
    test=dict(frames=len(states),merged=sum(r['merged'] for r in stamps),maxSupportYError=max(min(abs(v['dy']) for v in r['feet']) for r in stamps),
        anySupportOutside=sum(any(v['supported'] and not v['inDeck'] for v in r['feet']) for r in stamps),
        noSupport=sum(not any(v['supported'] and v['inDeck'] for v in r['feet']) for r in stamps),
        swingOff=sum((not v['supported']) and (not v['inDeck']) for v in allfeet),
        heldFrameMaxPxPerStep=round(max(steps),2),heldFrameMedian=round(float(np.median(steps)),2),
        staticBoxHits=Counter(j for i in traces for j in i),waterPoints=counts,
        visibleProxyDry=sum(p[2]=='water' and p[3]<128 for p in samples), localDocked=water[-1],
        minH=min(s['h'] for s in states),maxH=max(s['h'] for s in states),minCrateH=min(s['crateH'] for s in states))
    write(R/f'{k}-feet.json',dict(summary=test,stamps=stamps))
    print(k,{a:b for a,b in test.items() if a!='localDocked'})
if __name__=='__main__':
    rec=read(R/'video.json')
    for k in ('new','old'):
        if k+'-job' in rec['runs']:feet(k,rec['runs'][k+'-job']['states'])

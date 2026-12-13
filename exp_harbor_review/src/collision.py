"""Separated axis test against the real mesh. Exclude the outermost 2 mm to distinguish flush contact at rest."""
from scene import *
v,idx=mesh();v[:,1]-=M['draftM'];meshTriangles=v[idx]
def indices_at(c):
    half=np.array([.20,.18,.27])-.002
    possible=((meshTriangles.max(1)>c-half)&(meshTriangles.min(1)<c+half)).all(1)
    tg=meshTriangles[possible]-c
    edge=tg-np.roll(tg,1,axis=1)
    axes=[np.cross(edge[:,0],edge[:,1])]+[np.cross(edge[:,i],ax) for ax in np.eye(3) for i in range(3)]
    ok=np.ones(len(tg),bool)
    for axis in axes:
        dot=np.einsum('ijk,ik->ij',tg,axis)
        r=abs(axis)@half
        ok&=(dot.max(1)>=-r)&(dot.min(1)<=r)
    return np.where(possible)[0][ok]
def collision():
    d={}
    for k,side in (('new',1),('old',-1)):
        plan=read(R/'geometry-fix.json')[k]
        boxes=read(X/f'cache/{k}-fix.json')['boxes']; traces=[]
        for j,(x,y,z) in enumerate(boxes):
            uv=np.array([x,y])-np.array(plan['center'])
            c=np.array([uv@plan['direction'],z,uv@plan['normal']*side])
            hits=indices_at(c)
            traces.append(dict(index=j,at=round(5.2+j/24,4),center=c.round(5).tolist(),triangles=len(hits),faces=hits.tolist()))
        d[k]=traces
        print(k,[r['triangles'] for r in traces])
    write(R/'collision.json',d)
    fine={}
    for k,side in (('new',1),('old',-1)):
        # Check the physical path between the 24 Hz display poses at eight times their sampling density.
        dur=11/24;z=.47+.18
        first=read(X/f'cache/{k}-fix.json')['boxes'][0][2]
        vz=(z-first+4.905*dur*dur)/dur
        dist=1.05 if first==1.90 else .71
        times=np.linspace(0,dur,89)
        fine[k]=[len(indices_at(np.array([-2.3,first+vz*t-4.905*t*t,side*(-1.20+dist*t/dur)]))) for t in times]
    write(R/'collision-fine.json',fine)
    print('extra samples',[(k,len(v),sum(x>0 for x in v)) for k,v in fine.items()])
if __name__=='__main__':collision()

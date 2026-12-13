"""Local coordinates in metres, X = camera right, Y = horizontal view, Z up."""
from static import *
import struct
from PIL import ImageOps
G=read(D/'surfaces.json')
a=read(D/'first.json')
M=a['physical']
mm=read(N/'exp1_metrics.json')['cam_l3']; om=read(P/'l3_proxy_meta.json')['camera']
def camera(key):
    if key=='new': return dict(f=mm['lens_mm']*1344/mm['sensor_w'],h=mm['cam_loc'][2],p=mm['pitch_down_rad'],pos=mm['cam_loc'],yaw=mm['yaw_rad'])
    return dict(f=om['fPx'],h=om['camPos'][2],p=math.radians(om['pitchDownDeg']),pos=om['camPos'],yaw=math.radians(om['yawDeg']))
def xy(cam,u,v,z=0):
    c,s=math.cos(cam['p']),math.sin(cam['p']); k=(377.5-v)/cam['f']
    dep=(cam['h']-z)/(s-k*c)
    return np.array([(u-671.5)*dep/cam['f'],(c+k*s)*dep])
def proj(cam,pt,z=0):
    x,y=np.asarray(pt).T; c,s=math.cos(cam['p']),math.sin(cam['p'])
    dz=z-cam['h']; scale=cam['f']/(c*y-s*dz)
    return np.stack((671.5+scale*x,377.5-scale*(s*y+c*dz)),axis=-1)
def world(cam,pt):
    t=cam['yaw'];c,s=math.cos(t),math.sin(t)
    return np.array(cam['pos'][:2])+np.array(pt)@np.array([[c,s],[-s,c]])
def plan(k,g):
    cam=camera(k); z=M['quayZ']
    e0,e1=[xy(cam,*p,z) for p in g['end']]
    pt=e0*(1-g['berth'])+e1*g['berth']
    d=e1-e0; d/=np.linalg.norm(d)
    if k=='new': d*=-1
    n=np.array([-d[1],d[0]])*(1 if k=='old' else -1)
    start=xy(cam,*g['start'],z)
    stop=pt-0.36*n
    # 1.40 m envelope + 0.10 m fender. Keep a clear loading station off the mast.
    center=pt+(1.50+g.get('gap',0))*n+g['along']*d
    return cam,pt,n,d,start,stop,center
def mesh():
    buf=(T/'hero_ship_lod.glb').read_bytes()
    size=struct.unpack_from('<I',buf,12)[0]
    gltf=json.loads(buf[20:20+size]);offset=size+28
    def get(idx,dtype,w):
        acc=gltf['accessors'][idx]; view=gltf['bufferViews'][acc['bufferView']]
        return np.frombuffer(buf,dtype,acc['count']*w,offset+view['byteOffset']).reshape(-1,w)
    vert=get(0,'<f4',3).astype(float)*M['LOA']; tri=get(3,'<u2',1).reshape(-1,3)
    return vert,tri
def hull():
    v,tri=mesh();v[:,1]-=M['draftM']
    # Actual intersections of edges with Z=0. Use a convex envelope for the water contact test.
    from scipy.spatial import ConvexHull
    e=np.vstack((tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]));a,b=v[e[:,0]],v[e[:,1]]
    mask=(a[:,1]*b[:,1]<0);a=a[mask];b=b[mask]
    pts=(a+(b-a)*(a[:,1]/(a[:,1]-b[:,1]))[:,None])[:,[0,2]]
    return pts[ConvexHull(pts).vertices],v
def path(arr):
    return [tuple(np.round(p).astype(int)) for p in arr]
def poly_mask(polys):
    im=Image.new('L',(1344,756));dr=ImageDraw.Draw(im)
    for poly in polys:dr.polygon(path(poly),fill=255)
    return np.asarray(im)>127
def postpolys(g):
    out=[]
    for x,y,t,b,r in g['posts']:
        out.append([[x-r,t+2],[x-r*.55,t],[x+r*.55,t],[x+r,t+2],[x+r,b-1],[x,b+1],[x-r,b-1]])
    return out
def wet(g):
    return poly_mask([g['water'],*g['wetBeyond']]) & ~poly_mask([g['deck'],g['fascia'],*postpolys(g)])
def dockpos(k,t):
    cam,pt,n,d,u,v,h=plan(k,G[k])
    u=max(0,1-t/3.8)
    return h+(1.35*n-1.60*d)*u*u
def foot(k,t):
    cam,pt,n,d,u,v,h=plan(k,G[k])
    return u+(v-u)*min(t/4.45,1,max((9.95-t)/4.2,0))
def section(k,t):
    g=G[k];cam,pt,n,d,u,v,h=plan(k,g)
    h=dockpos(k,t); waterline,verts=hull()
    right=np.array([d[1],-d[0]])
    poly=h+waterline[:,0,None]*d+waterline[:,1,None]*right
    return proj(cam,poly)
if __name__=='__main__' and '--inspect' in sys.argv:
    for k,g in G.items():
        cam,pt,n,d,u,v,h=plan(k,g)
        print(k,'d/n',d,n,'d[m]',np.linalg.norm(u-v),'berth',pt,'stop',proj(cam,v,1.17),'center',proj(cam,h))
        for t in (0,1,2,3.8):
            q=section(k,t);mask=poly_mask([q]);print(t,q.min(0),q.max(0),mask.sum(),'dry',(mask&~wet(g)).sum(),'fascia',(mask&poly_mask([g['deck'],g['fascia'],*postpolys(g)])).sum())
        for t in (0,1,2,3,4.45):
            b=foot(k,t);print('foot',proj(cam,b,1.17).round(1), 'height',round(proj(cam,b,1.17)[1]-proj(cam,b,2.91)[1],2))

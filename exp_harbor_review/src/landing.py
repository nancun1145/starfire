"""Probe the T7 cargo receiving surface at the chosen loading bench."""
from scene import *
v,idx=mesh();v[:,1]-=M['draftM']
a,b,c=v[idx[:,0]],v[idx[:,1]],v[idx[:,2]]
def cross(a,b):return a[:,0]*b[:,2]-a[:,2]*b[:,0]
den=cross(b-a,c-a)
def height(x,y):
    delta=[x,0,y]-a
    i=cross(delta,c-a)/np.where(den==0,1,den)
    j=cross(b-a,delta)/np.where(den==0,1,den)
    ok=(abs(den)>1.e-9)&(i>=0)&(j>=0)&(i+j<=1)
    return np.round(np.unique((a[:,1]+i*(b-a)[:,1]+j*(c-a)[:,1])[ok]),3)
if __name__=='__main__':
    for x in np.arange(-2.8,2.91,.1):
        print(round(x,2),' '.join(str(round(float(max(height(x,y),default=-1)),2)) for y in [-.8,-.56,-.35,.35,.56,.8]))

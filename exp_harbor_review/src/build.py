"""Bundle a standalone, network-free HTML. No project file reference at runtime."""
from scene import *
import base64,copy
def data_url(f):
    return 'data:image/'+f.suffix[1:]+';base64,'+base64.b64encode(f.read_bytes()).decode()
def build(fixed):
    files=dict(oldMask=O.parent/'props/prop_l3_dock_occluder.webp',new=N/'l3_coherent_nb3.png',old=O/'base.webp',l2=N/'l2_full_s2.webp',man=A/'l3_dock_porters_8f.webp')
    payload=dict(maskRect=read(O.parent/'props/props_meta.json')['ship']['dockOccluder']['sceneRect'],actors=read(A/'l3_dock_porters_8f.json'),fixed=fixed,sets={})
    for suffix,label in ([('','raw'),('-fix','fixed')] if fixed else [('','raw')]):
        g=copy.deepcopy(G)
        if suffix:
            for k,vals in read(D/'fix.json').items():g[k].update(vals)
        group=payload['sets'][label]={}
        for k in g:
            metrics=read(X/f'cache/{k}{suffix}.json')
            group[k]=dict(g=g[k],plan=read(R/f'geometry{suffix}.json')[k],poles=postpolys(g[k]),**metrics)
            if 'boxFile' in metrics:files[metrics['boxFile']]=X/'cache'/metrics['boxFile']
            for f in metrics['sheets']:files[f]=X/'cache'/f
    payload['images']={k:data_url(f) for k,f in files.items()}
    source=(X/'src/page.html').read_text().replace('PAYLOAD_HERE',json.dumps(payload,separators=(',',':'))).replace('JS_HERE',(X/'src/runtime.js').read_text())
    (X/'Harbor.html').write_text(source)
    print('bundled',len(source))
if __name__=='__main__':build('--fixed' in sys.argv)

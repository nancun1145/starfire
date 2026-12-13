"""Non-scoring diagnostic probes. Independent of alpha clipping and runtime masks."""
from scene import *
from landing import height
from collections import Counter
new=read(R/'geometry-fix.json')['new']
def annotate():
    im=Image.open(N/'l3_coherent_nb3.png').convert('RGB')
    draw=ImageDraw.Draw(im,'RGBA');font=ImageFont.truetype('DejaVuSans-Bold.ttf',12)
    for x0,y0,x1,y1,n in G['new']['static']:
        c='#fa8871' if n in ('01','03','04','05','10','17') else '#6bded6' if n in ('08','11','18') else '#ffe287'
        draw.rectangle((x0,y0,x1,y1),outline=c,width=2)
        off={'03':(-6,-30),'04':(0,16),'05':(-10,-21),'06':(-15,18),'07':(20,20),'08':(65,24),'09':(30,-30),'10':(0,-24),'11':(120,-20),'17':(32,-21),'18':(-5,-26)}
        dx,dy=off.get(n,(0,-22));x=x0+dx+11;y=(y0 if dy<0 else y1)+dy+2
        draw.line([(x,y),(max(x0,min(x,x1)),y0 if dy<0 else y1)],c,1)
        draw.rounded_rectangle([x-12,y-9,x+12,y+10],radius=4,fill=(13,22,24,235),outline=c)
        draw.text((x,y),n,font=font,anchor='mm',fill=c)
    im.save(S/'baked.png')
    out={}
    for k in G:
        facts=read(R/f'{k}-contacts-fix.json')
        im=Image.open(S/f'{k}-1344-reach.png').convert('RGB')
        draw=ImageDraw.Draw(im,'RGBA')
        for a,b,c,m in facts['ship'][-1]['samples']:
            color='#fc8b73' if c=='occluded' else '#f9d567' if m<128 else '#67fff3'
            draw.ellipse([a-3,b-3,a+3,b+3],fill=color,outline='#17201a')
        im.save(S/f'{k}-waterline.png')
        # Re-read source colours at landmarks, not the masks that create the image.
        still=arr(S/f'{k}-still.png','RGB').astype(int)
        leak=arr(S/f'{k}-leak.png','RGB').astype(int)
        normal=arr(S/f'{k}-1344-reach.png','RGB').astype(int)
        pts=([(342,604,'near'),(342,618,'near'),(372,617,'near'),(406,633,'near'),(389,594,'far'),(422,599,'far'),(463,607,'far'),(353,611,'plank'),(383,606,'plank'),(283,630,'river')] if k=='new' else [(969,559,'near'),(967,583,'near'),(970,628,'near'),(824,626,'near'),(779,509,'far'),(657,507,'far'),(932,583,'plank'),(995,602,'plank'),(1040,632,'river')])
        def contrast(a,b):return int(np.abs(a-b).max())
        probes=[]
        for x,y,part in pts:
            p=np.s_[y-1:y+2,x-1:x+2]
            probes.append(dict(x=x,y=y,type=part,unmasked=contrast(still[p],leak[p]),final=contrast(still[p],normal[p])))
        # Two independent measurements from the task cameras. Heights use each plane's true perspective.
        cam=camera(k);heights={}
        for z in ([1.17,1.45,1.82,2.90] if k=='new' else [1.17]):
            vals=[]
            for u,v in G[k]['deck']:
                pos=xy(cam,u,v,z)
                vals.append(round(float((v-proj(cam,pos,z+1.74)[1])*720/756),3))
            heights[str(z)]=[min(vals),max(vals)]
        samples=[]
        for axial in (-2.50,-2.30,-2.10):
            for trans in (-.42,-.15,.12):
                y=trans*(1 if k=='new' else -1)
                samples.append([axial,y,float(max(height(axial,y)))])
        # Check points in the hand-to-bench arc against vertical hits on the LOD, without a rigid-body solver.
        cache=read(X/f'cache/{k}-fix.json')
        support=[]
        for j,box in enumerate(cache['boxes']):
            y=(-1.20+1.05*j/11)*(1 if k=='new' else -1)
            diffs=[box[2]-.18-max(height(xx,y+dy),default=-5) for xx in (-2.50,-2.30,-2.10) for dy in (-.27,0,.27)]
            support.append(round(float(min(diffs)),4))
        out[k]=dict(probes=probes,deck720=heights,bench=samples,clearanceAt9Samples=support)
    write(R/'crosscheck.json',out)
    for k,v in out.items():print(k,v)
if __name__=='__main__':annotate()

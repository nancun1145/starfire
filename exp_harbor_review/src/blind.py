"""Reorder and jitter unlabelled QA inspection windows. No ID processing."""
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import json, random
X=Path(__file__).resolve().parents[1]; ROOT=X.parent
N=ROOT/'exp_ai_pipeline/exp1_l2_to_l3'
d=json.loads((X/'data/first.json').read_text())
rng=random.Random(19758)
files=dict(proxy=N/'l3_whitebox_clay.png',new=N/'l3_coherent_nb3.png',l2=N/'l2_full_s2.webp',historic=ROOT/'assets/scenes_e/bronze_land_l3_river/base.webp')
rows=[(k,i,c) for k in files for i,c in enumerate(d[k]) if c]
rng.shuffle(rows)
board=Image.new('RGB',(6*200,8*154),'#161819');draw=ImageDraw.Draw(board)
out=[]
for n,(k,i,(x,y)) in enumerate(rows):
    a=x+rng.randint(-12,12); b=y+rng.randint(-9,9)
    img=Image.open(N/'l3_uvproj_preview.png' if k=='proxy' and i in (7,8) else files[k])
    patch=img.crop((a-48,b-32,a+48,b+32)).resize((192,128))
    u,v=200*(n%6)+100,154*(n//6)+74
    board.paste(patch,(u-96,v-64))
    for j in range(-4,5):
        col='#84d6d6' if j else '#fc5'
        draw.line([u+20*j,v-64,u+20*j,v-58],col,2)
        draw.line([u+20*j,v+64,u+20*j,v+58],col,2)
        if abs(j)<4:
            draw.line([u-96,v+20*j,u-89,v+20*j],col,2)
            draw.line([u+96,v+20*j,u+89,v+20*j],col,2)
    draw.text((u-8,v+64),str(n),fill='#fff')
    out.append([k,i,a,b])
board.save(X/'shots/blind.png')
(X/'data/key.json').write_text(json.dumps(out))

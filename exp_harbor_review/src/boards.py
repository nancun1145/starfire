"""Frame references from the actual encoded movies. No post effects."""
from static import *
import subprocess
font='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
def label(board,pos,text,size=16):
    ImageDraw.Draw(board).text(pos,text,font=ImageFont.truetype(font,size,index=2),fill='#e8d8b5')
def video(k,mode):
    file=X/f'movies/final/{k}-{mode}.mp4'
    req=[0,35,36,107,108,143] if mode=='cut' else [0,54,107,115,121,125,129,132,136,146,184,239]
    cmd=['ffmpeg','-v','error','-threads','1','-i',str(file),'-vf','select='+ '+'.join('eq(n\\,'+str(i)+')' for i in req),'-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
    raw=subprocess.check_output(cmd);a=np.frombuffer(raw,np.uint8).reshape(len(req),756,1344,3)
    return list(zip(req,[Image.fromarray(c) for c in a]))
def boards():
    for mode in ('cut','job'):
        m=6 if mode=='cut' else 12
        w=480;h=270 if mode=='cut' else 240
        board=Image.new('RGB',((w+16)*3+10,((h+36)*2*m//3)+10),'#19221f')
        for k,idx,name in [('new',0,'35 mm  新版'),('old',1,'29 mm  旧清底')]:
            for i,(n,im) in enumerate(video(k,mode)):
                x=(w+16)*(i%3)+12; y=(h+36)*((idx*m+i)//3)+4
                label(board,(x,y),f'{name}      {n/24:.2f} s     #{n:03d}',15)
                if mode=='job':
                    box=(180,457,632,683) if k=='new' else (352,249,1344,745)
                    im=im.crop(box)
                board.paste(im.resize((w,h),Image.Resampling.LANCZOS),(x,y+29))
        board.save(S/f'film-{mode}.png')
    b=Image.new('RGB',(1512,756),'#18221f')
    for row,k,name in [(0,'new','新版'),(1,'old','旧清底')]:
        for i,(file,caption) in enumerate([('1344-transfer','交接中  5.36 s'),('1344-after','落定后  6.10 s'),('box-diff','同帧有箱减无箱  ·  原差值')]):
            im=Image.open(S/f'{k}-{file}.png')
            x=(358 if k=='new' else 942); y=598 if k=='new' else 555
            rect=(x-60,y-42,x+60,y+42)
            label(b,(12+i*500,row*376+4),name+'     '+caption,17)
            b.paste(im.crop(rect).resize((480,336),Image.Resampling.NEAREST),(12+i*500,row*376+35))
    b.save(S/'proof.png')
    # All comparison panels use the same coordinate window for a given test.
    b=Image.new('RGB',(1508,460),'#18221f')
    for j,(file,tag) in enumerate([('current','正确图  /  2 px'),('query48','查询右移 48  /  2 px'),('panorama','换成 L2  /  3 px'),('independent','旧独立 L3  /  9 px')]):
        image=Image.open(S/f'{file}.png')
        x=j*376+10
        label(b,(x,7),tag,19)
        b.paste(image.crop((220,256,585,450)),(x,44))
        b.paste(image.crop((220,530,585,724)),(x,248))
    b.save(S/'counter.png')
    b=Image.new('RGB',(1490,504),'#18221f')
    for j,(file,tag) in enumerate([('new-leak','关闭遮挡  /  船盖住桩'),('new-1344-reach','恢复前后序  /  船在桩后'),('new-trace','局部标注  /  红为近桩，紫为后桩')]):
        image=Image.open(S/f'{file}.png')
        x=j*494+10
        label(b,(x,6),tag,20)
        b.paste(image.crop((273,523,433,673)).resize((480,450),Image.Resampling.NEAREST),(x,42))
    b.save(S/'order.png')
if __name__=='__main__':boards()

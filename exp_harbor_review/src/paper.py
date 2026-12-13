"""Typeset the two Chinese Markdown files locally. Content stays in the delivery folder."""
from browser import *
import subprocess,re,html
styles="""
@page{size:A4;margin:17mm 16mm 17mm}
body{margin:0;color:#192e2d;background:#fff;font-family:"Noto Sans CJK SC",sans-serif;font-size:10.2pt;line-height:1.62}
p{margin:0 0 3mm;text-align:justify} h1,h2{font-family:"Noto Serif CJK SC",serif;margin:0 0 5mm;line-height:1.3;font-weight:700}
h1{font-size:21pt} h2{font-size:17pt;color:#254944}
h2:after,h1:after{display:block;content:"";height:.5mm;width:20mm;background:#ba8246;margin-top:3mm}
strong{color:#143f37}a{color:#22665e;text-decoration:none;border-bottom:1px solid #9bbbb4}
figure{margin:3mm 0 4mm;break-inside:avoid;text-align:center}
figure img{max-width:100%;max-height:91mm;display:block;margin:auto}figcaption{font-size:8.3pt;color:#6c736e;line-height:1.45;margin-top:1.5mm}
table{width:100%;border-collapse:collapse;line-height:1.47;font-size:9.1pt;margin:2.5mm 0 4mm;break-inside:avoid}
tr{break-inside:avoid}thead{background:#234842;color:#fff}
td,th{text-align:left;padding:1.4mm 1.8mm;border-bottom:.2mm solid #ccdbd6}tbody tr:nth-child(2n){background:#f0f5f3}
ol,ul{padding-left:6mm;margin:1mm 0 4mm}li{margin:0 0 1.5mm}
code{font:9pt monospace;overflow-wrap:anywhere}
section{break-before:page}section:first-child{break-before:auto}
.small{font-size:9.4pt}.small figure img{max-height:72mm}
"""
def compile_pages(name):
    md=(X/f'{name}.md').read_text()
    if name=='REPORT':parts=re.split(r'(?m)(?=^## )',md)
    else:parts=re.split(r'(?m)(?=^## (?:状态分层|坐标与接触约定))',md)
    full='<!doctype html><html lang="zh-CN"><meta charset=utf-8><link rel=icon href="data:,"><style>'+styles+'</style><body>'
    for i,part in enumerate(parts):
        frag=subprocess.run(['pandoc','--from=markdown+pipe_tables','--to=html5','--wrap=none'],input=part,capture_output=True,check=True,text=True).stdout
        frag=re.sub('<colgroup>.*?</colgroup>', '', frag,flags=re.S)
        cls='small' if (name=='REPORT' and i in [1,3,4,6]) or (name!='REPORT' and i==1) else ''
        full+=f'<section class="{cls}">'+frag+'</section>'
    return full+'</body></html>'
def paper(name):
    source=compile_pages(name)
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=shutil.which('chromium'),args=['--no-sandbox','--disable-gpu'])
        pg=b.new_page()
        pg.route('**/paper.html',lambda r:r.fulfill(status=200,content_type='text/html;charset=UTF-8',body=source))
        pg.goto(BASE+'/exp_harbor_review/paper.html')
        pg.emulate_media(media='print')
        pg.evaluate('''async ()=>{await document.fonts.ready;await Promise.all([...document.images].map(i=>i.decode()))}''')
        # Remove temporary local HTTP links from print. The Markdown edition retains the relative links.
        pg.evaluate("""()=>{for(const el of document.links)if(el.href.includes('127.0.0.1'))el.setAttribute('href','#')}""")
        pg.evaluate("""()=>document.querySelectorAll('a[href="#"]').forEach(a=>a.removeAttribute('href'))""")
        heights=pg.evaluate("""()=>{
          document.body.style.width='178mm'
          const measured=[]
          for(const section of document.querySelectorAll('section')){
            section.style.display='flow-root'
            for(let step=0;step<12&&section.offsetHeight>974;step++){
              const f=0.97
              for(const el of [section,...section.querySelectorAll('td,th,figcaption,code')])el.style.fontSize=(parseFloat(getComputedStyle(el).fontSize)*f)+'px'
              for(const im of section.querySelectorAll('img'))im.style.maxHeight=(parseFloat(getComputedStyle(im).maxHeight)*f)+'px'
            }
            measured.push([section.offsetHeight,getComputedStyle(section).fontSize])
          }
          return measured
        }""")
        print(name,heights)
        pg.evaluate("document.body.style.width=''")
        style='width:100%;font:9px sans-serif;letter-spacing:1px;margin:0 16mm;color:#647a73;display:flex;justify-content:space-between'
        pg.pdf(path=X/f'{name}.pdf',prefer_css_page_size=True,print_background=True,display_header_footer=True,
               header_template=f'<div style="{style}"><span>STARFIRE　/　C   ·   HARBOR</span><span>BRONZE　/　S2</span></div>',
               footer_template=f'<div style="{style}"><span>bfa48f3　 /　 2026.12.13</span><span><span class="pageNumber"></span>　 /　 <span class="totalPages"></span></span></div>')
        b.close()
if __name__=='__main__':
    for n in ('REPORT','HANDOFF_D'):paper(n)

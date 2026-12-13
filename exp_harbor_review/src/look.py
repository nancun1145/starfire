from browser import *
def open_demo(b,log,width=1344):
    page=setup(b,log,width)
    page.goto(BASE+'/exp_harbor_review/Harbor.html')
    page.wait_for_function('window.harbor?.ready')
    return page
if __name__=='__main__':
    import base64
    log=[]
    with sync_playwright() as p:
        b=launch(p)
        pg=open_demo(b,log)
        for k in ['new','old']:
            for t in (0,2.2,4.6,5.15,5.6,7.5):
                buf=pg.evaluate('([k,t])=>{harbor.render(k,"job",t,"raw");return game.toDataURL().split(",")[1]}',[k,t])
                (S/f'{k}-raw-{t}.png').write_bytes(base64.b64decode(buf))
        b.close()
    print(log)

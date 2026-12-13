"""Review each completed MP4 three times at rate 1. Measure player drops independently of file frame counts."""
from browser import *
def repeat(sizes=(1280,1920), keys=('new','old'), modes=('cut','job'), dest='final-playback.json'):
    rec=dict(log=[],passes=[])
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=shutil.which('chromium'),args=['--no-sandbox','--disable-gpu','--disable-dev-shm-usage','--autoplay-policy=no-user-gesture-required'])
        page=setup(b,rec['log'])
        page.route("**/player.html", lambda r:r.fulfill(status=200,content_type='text/html',body='<link rel=icon href=data:,>'))
        page.goto(BASE+'/exp_harbor_review/player.html')
        page.set_content('<link rel="icon" href="data:,"><body style="margin:0;background:black"><video muted playsinline style="width:100vw;height:100vh;display:block"></video></body>')
        rec["browser"]=b.version
        for width in sizes:
            page.set_viewport_size(dict(width=width,height=width*9//16))
            for k in keys:
                for mode in modes:
                    for trial in (1,2,3):
                        src=f'{BASE}/exp_harbor_review/movies/final/{k}-{mode}.mp4?review={trial}&width={width}'
                        result=page.evaluate("""async url=>{
                          const old=document.querySelector('video'),v=old.cloneNode()
                          old.replaceWith(v);v.muted=true;v.playbackRate=1
                          const frames=[]
                          v.src=url
                          const end=new Promise((resolve,reject)=>{v.onended=resolve;v.onerror=()=>reject(Error('play '+v.error.message))})
                          const see=(t,m)=>{frames.push([Math.round(t),m.mediaTime,m.presentedFrames]);if(!v.ended)v.requestVideoFrameCallback(see)}
                          v.requestVideoFrameCallback(see)
                          await v.play();const t0=performance.now()
                          await end
                          const q=v.getVideoPlaybackQuality(),ms=performance.now()-t0
                          return {rate:v.playbackRate,rect:[v.clientWidth,v.clientHeight],duration:v.duration,wallMs:Math.round(ms),total:q.totalVideoFrames,dropped:q.droppedVideoFrames,corrupt:q.corruptedVideoFrames,callbackCount:frames.length,frames}
                        }""",src)
                        result.update(movie=k+'-'+mode,trial=trial)
                        print({i:j for i,j in result.items() if i!='frames'},flush=True)
                        rec['passes'].append(result)
                        save(dest,rec)
        b.close()
if __name__=='__main__':
    if '--spot' in sys.argv:repeat((1280,),('new',),('cut',),'repeat-new-cut.json')
    else:repeat()

"""Stream unmodified RGBA canvas frames locally into FFmpeg. Record frame counts and pixel rigidity before compression."""
from browser import *
from http.server import HTTPServer,BaseHTTPRequestHandler
from threading import Thread
import numpy as np, hashlib, subprocess, zlib
from PIL import Image
MOV=X/'movies/final'
MOV.mkdir(parents=True,exist_ok=True)
W,H=1344,756
class Local(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self):
        if self.path!='/Harbor.html':return self.send_error(404)
        html=(X/'Harbor.html').read_bytes()
        self.send_response(200); self.send_header('Content-Type','text/html;charset=UTF-8');self.end_headers()
        self.wfile.write(html)
    def do_POST(self):
        serv=self.server
        n=int(self.headers['Content-Length'])
        if not (0<n<W*H*5) or self.path!='/frame/'+str(serv.i):
            return self.send_error(400)
        # Reconstruct exact RGBA bytes from lossless XOR deltas and check against Chromium's pre-transfer digest.
        delta=zlib.decompress(self.rfile.read(n))
        if len(delta)!=W*H*4:return self.send_error(400)
        serv.last^=np.frombuffer(delta,np.uint32)
        frame=serv.last.tobytes()
        if hashlib.sha256(frame).hexdigest()!=self.headers['X-Frame-SHA']:return self.send_error(400)
        serv.sink.stdin.write(frame)
        im=np.frombuffer(frame,np.uint32).reshape(H,W)
        if serv.mode=='job':
            x0,y0,x1,y1=serv.roi
            count=sum(np.count_nonzero(im[s]!=serv.ref[s]) for s in (np.s_[:y0,:],np.s_[y1:,:],np.s_[y0:y1,:x0],np.s_[y0:y1,x1:]))
            serv.out['changesOutside'].append(int(count))
        if serv.i in [0,36,54,107,108,111,120,124,126,129,136,150,190]:
            serv.out['rgbaDigests'][serv.i]=hashlib.sha256(frame).hexdigest()
        serv.i+=1
        self.send_response(200);self.send_header('Content-Length','2');self.end_headers()
        self.wfile.write(b'ok')
def record(target):
    service=HTTPServer(('127.0.0.1',0),Local)
    thread=Thread(target=service.serve_forever,daemon=True);thread.start()
    result=dict(runs={},log=[],canvas='Chromium software, Canvas2D',demoSha=hashlib.sha256((X/'Harbor.html').read_bytes()).hexdigest())
    if (R/'video.json').exists():
        previous=json.loads((R/'video.json').read_text())
        if previous.get('demoSha')==result['demoSha']:result=previous
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=shutil.which("chromium"),args=['--no-sandbox','--disable-gpu','--disable-dev-shm-usage'])
        pg=setup(b,result['log'],1344)
        pg.goto(f'http://127.0.0.1:{service.server_port}/Harbor.html')
        pg.wait_for_function('window.harbor?.ready')
        for k in ('new','old'):
            if k!=target.split('-')[0]:continue
            import base64,io
            buf=pg.evaluate("""k=>{harbor.render(k,'still',0,'normal');return document.getElementById('game').toDataURL().split(',')[1]}""",k)
            bg=np.array(Image.open(io.BytesIO(base64.b64decode(buf))).convert('RGBA'))
            service.ref=bg.view(np.uint32).reshape(H,W)
            service.roi=json.loads((X/'data/surfaces.json').read_text())[k]['roi']
            for mode,n in [('job',240),('cut',144)]:
                if k+'-'+mode!=target:continue
                tic=time.monotonic()
                service.i=0;service.mode=mode;service.last=np.zeros(W*H,np.uint32)
                name=k+'-'+mode
                file=MOV/(name+'.mp4')
                stats=service.out=result['runs'][name]=dict(changesOutside=[],roi=service.roi,rgbaDigests={})
                cmd=['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgba','-s','1344x756','-r','24','-i','pipe:0','-an','-c:v','libx264','-threads','2','-crf','14','-preset','veryfast','-pix_fmt','yuv420p','-movflags','+faststart',str(file)]
                service.sink=subprocess.Popen(cmd,stdin=subprocess.PIPE)
                stats['states']=pg.evaluate("""async ([k,m,n])=>{
                  const c=document.querySelector('#game').getContext('2d'),states=[]
                  const prev=new Uint32Array(1344*756)
                  for(let i=0;i<n;i++){
                    const st=harbor.render(k,m,i/24,'normal')
                    states.push(st)
                    const pixels=new Uint32Array(c.getImageData(0,0,1344,756).data.buffer)
                    const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',pixels))
                    const hex=Array.from(hash,b=>b.toString(16).padStart(2,'0')).join('')
                    for(let p=0;p<prev.length;p++){
                      const a=pixels[p];pixels[p]^=prev[p];prev[p]=a
                    }
                    const packed=new Blob([pixels]).stream().pipeThrough(new CompressionStream("deflate"))
                    const body=await new Response(packed).arrayBuffer()
                    const res=await fetch('/frame/'+i,{method:'POST',headers:{'X-Frame-SHA':hex},body})
                    if(!res.ok||await res.text()!=="ok")throw Error('transfer '+i)
                  }
                  return states
                }""",[k,mode,n])
                service.sink.stdin.close()
                assert service.sink.wait()==0
                probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_entries','stream=duration,r_frame_rate,nb_read_frames,width,height','-of','json',str(file)]))['streams'][0]
                stats.update(probe=probe,received=service.i,seconds=round(time.monotonic()-tic,2),sha256=hashlib.sha256(file.read_bytes()).hexdigest(),outsideMax=max(stats['changesOutside'],default=None))
                print(name,stats['seconds'],stats['outsideMax'],probe,flush=True)
                save('video.json',result)
                assert int(probe['nb_read_frames'])==service.i==n
        b.close()
    service.shutdown();service.server_close()
if __name__=='__main__':
    # Release the browser and the automation transport between videos.
    if len(sys.argv)>1:record(sys.argv[1])
    else:
        for name in ['new-job','new-cut','old-job','old-cut']:
            subprocess.run([sys.executable,__file__,name],check=True)

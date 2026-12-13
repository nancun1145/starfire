"""Non-destructive consistency checks for the archived experiment."""
from static import *
import base64, importlib.metadata, re, subprocess, platform, os
def check():
    git=lambda *s:subprocess.check_output(['git','-C',str(ROOT),*s],text=True).strip()
    base='bfa48f37605fdc0bfb2b61490c8955d09084d2de'
    assert git("rev-parse","HEAD")==base and not git("diff","--name-only","HEAD")
    manifest=read(R/'inputs.json')
    assert manifest['head']==base
    for info in manifest['files']:
        f=ROOT/info['path']
        assert info['sha256']==sha(f) and info['gitBlob']==git("hash-object",str(f))
    checkids=read(R/'C0.json'); assert checkids['skyCount']==8
    for line in (R/'lock.sha256').read_text().splitlines():
        h,name=line.split()
        assert sha(X/name)==h
    c=read(R/'C1.json')
    assert [d['worstMedian'] for d in c.values()]==[2,2,3,9]
    assert not any(d['scene'] for name,d in c.items() if name!='current')
    assert read(R/'baseline.json')['lab']['isReady'] and set(read(R/'baseline.json')['proxy']['state']['zoneStages'].values())=={2}
    assert not read(R/'screen.json')['log'] and not read(R/'ablation.json')['log']
    html=(X/'Harbor.html').read_text()
    data=json.loads(re.search(r'<script id="payload" type="application/json">(.*?)</script>',html).group(1))
    files=dict(new=N/'l3_coherent_nb3.png',old=O/'base.webp',l2=N/'l2_full_s2.webp',man=A/'l3_dock_porters_8f.webp',oldMask=O.parent/'props/prop_l3_dock_occluder.webp')
    for k,f in files.items():assert base64.b64decode(data['images'][k].split(',',1)[1])==f.read_bytes()
    assert data['fixed'] and len(data['images'])==31
    assert (X/'src/runtime.js').read_text() in html and 'localStorage' not in html
    for path in X.glob('*.md'):
        content=path.read_text()
        assert 'PLAYBACK_RESULT' not in content
        for name in re.findall(r'\]\(([^)]+)\)',content):
            if not name.startswith(('https://','http://')): assert (X/name).exists(),(path,name)
    for f,n in [('REPORT.pdf',8),('HANDOFF_D.pdf',3)]:
        raw=subprocess.check_output(['pdftotext',str(X/f),'-']).decode('utf-8')
        assert raw.count('\x0c')==n and '河港' in raw and '作业' in raw
    clips=read(R/'video.json')
    assert clips['demoSha']==sha(X/'Harbor.html')
    assert all(m[0]=='warning' for m in clips['log'])
    assert not any(read(R/'collision-fine.json')['new']+read(R/'collision-fine.json')['old'])
    for k,count in [('new',20),('old',293)]:
        assert read(R/'ablation.json')['states'][k]['6.1']['gt4']==count
        assert read(R/(k+'-feet.json'))['summary']['noSupport']==0
        assert clips['runs'][k+'-job']['outsideMax']==0
    videos=[]
    for f in (X/'movies').rglob('*.mp4'):
        final=f.parent.name=='final'
        rec=(clips if final else read(R/'C3b/video.json'))['runs'][f.stem]
        assert sha(f)==rec['sha256']
        n=int(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-count_frames','-show_entries','stream=nb_read_frames','-of','csv=p=0',str(f)]))
        assert n==rec['received']==(240 if 'job' in f.name else 144)
        videos.append([str(f.relative_to(X)),n])
    assert len(videos)==8
    play=read(R/'final-playback.json')
    assert len(play['passes'])==24 and not play['log']
    assert len(set((row['movie'],*row['rect'],row['trial']) for row in play['passes']))==24
    for item in play['passes']:
        assert item['rate']==1 and item['corrupt']==0 and item['total']==clips['runs'][item['movie']]['received']
    ims=list(S.rglob('*.png'))
    for file in ims:
        with Image.open(file) as im:im.verify()
    for width in (1280,1344,1920):
        for k in ('old','new'):
            for event in ('carry','reach','after','transfer'):
                assert Image.open(S/f'{k}-{width}-{event}.png').size==(width,width*9//16)
    write(R/'delivery-check.json',dict(base=base,verifiedInputs=len(manifest['files']),trackedChanges=git('diff','--name-only','HEAD').splitlines(),imagesVerified=len(ims),standaloneEmbeddedImages=len(data['images']),videos=videos,playbacks=len(play['passes']),dropped=sum(s['dropped'] for s in play['passes']),documentsChecked=True,linksChecked=True))
    print((R/'delivery-check.json').read_text())
if __name__=='__main__':
    version=lambda *args:subprocess.check_output(list(args),text=True).splitlines()[0]
    write(R/'environment.json',dict(cpu='AMD EPYC 9V74',cpuMax=Path('/sys/fs/cgroup/cpu.max').read_text().strip(),memoryBytes=int(Path('/sys/fs/cgroup/memory.max').read_text()),system=platform.platform(),python=sys.version,packages={name:importlib.metadata.version(name) for name in ('Pillow','numpy','scipy','playwright')},chromium=version('chromium','--version'),ffmpeg=version('ffmpeg','-version'),pandoc=version('pandoc','--version'),gl=read(R/'bake-fix.json')['gl']))
    check()

"use strict"
const $=s=>document.getElementById(s), ctx=$("game").getContext("2d",{alpha:false})
const data=JSON.parse($("payload").textContent), pics={}, meta=data.actors
$("payload").remove()
const add=(a,b,k=1)=>[a[0]+k*b[0],a[1]+k*b[1]], mix=(a,b,k)=>add(a,add(b,a,-1),k)
const ease=u=>u*u*(3-2*u)
let key="new",mode="still",variant=data.fixed?"normal":"raw",now=0,playing=false,last=0,ready=false
const length=()=>mode==="cut"?6:10
const snapshot=()=>({key,mode,variant,now,playing})
function project(c,[x,y],z){
  const cs=Math.cos(c.p),sn=Math.sin(c.p),scale=c.f/(cs*y-sn*(z-c.h))
  return [671.5+x*scale,377.5-scale*(sn*y+cs*(z-c.h))]
}
function polygon(poly){
  ctx.beginPath()
  for(let i=0;i<poly.length;i++)ctx[i?"lineTo":"moveTo"](...poly[i])
  ctx.closePath()
}
function mask(poly,im){
  ctx.save();polygon(poly);ctx.clip();ctx.drawImage(im,0,0);ctx.restore()
}
function oval(x,y,rx,ry,color,angle=0){
  ctx.fillStyle=color;ctx.beginPath();ctx.ellipse(x,y,rx,ry,angle,0,2*Math.PI);ctx.fill()
}
function body(o){
  const {foot:[x,y],face,frame:f,h,loaded}=o, s=h/meta.variants[1].charHeightPx
  ctx.save();ctx.translate(x,y);ctx.scale(face*s,s)
  ctx.translate(-meta.anchor[0],-meta.anchor[1])
  if(!loaded){
    // Keep the fingertips but omit the crate. No repaint of the plate or costume.
    const dy=[6,2,2,6,3,3,0,0][f]
    polygon([[45,0],[109,0],[109,48+dy],[89,48+dy],[89,64+dy],[100,70+dy],[107,73+dy],[108,81+dy],[103,81+dy],[94,77+dy],[94,88+dy],[149,99],[149,160],[45,160]])
    ctx.clip()
  }
  ctx.drawImage(pics.man,f*160,160,160,160,0,0,160,160);ctx.restore()
}
function cargo(o){
  // The box face uses the original sailor's idle frame. Its centre moves continuously from hand to rail.
  const [x,y]=o.cargo, w=o.crateW,h=o.crateH
  ctx.save();ctx.translate(x,y);ctx.scale(o.out,1)
  ctx.drawImage(pics.man,6*160+90,160+51,34,27,-w/2,-h/2,w,h)
  ctx.restore()
}
function measure(k,time,v){
  const set=data.sets[(v==="raw"||!data.fixed)?"raw":"fixed"][k]
  const q=set.plan,c=q.camera, t=Math.max(0,Math.min(10,time))
  const phase=Math.max(0,Math.min(t/4.45,1,(9.95-t)/4.2)),back=t>=5.75
  const xy=mix(q.start,q.end,phase), foot=project(c,xy,1.17)
  const h=foot[1]-project(c,xy,2.91)[1], out=k==="new"?-1:1,face=back?-out:out
  const moving=phase>0&&phase<1
  const frame=moving?meta.walkFrames[Math.floor((back?t-5.75:t)*meta.fps)%6]:meta.idleFrames[Math.floor(2*t)%2]
  const loaded=t<4.8
  const berth=project(c,q.edge,1.17)
  const hand=add(project(c,q.end,1.17),[out*27,-85],q.heights[0]/132)
  const j=Math.min(11,Math.max(0,Math.round((t-5.2)*24)))
  const release=set.boxes?project(c,set.boxes[0],set.boxes[0][2]):project(c,add(q.edge,q.normal,.35),1.48)
  const seat=project(c,add(q.edge,q.normal,.65+(set.g.gap||0)),.97)
  const cargo=t<4.8?add(foot,[out*27,-85+[6,2,2,6,3,3,0,0][frame]],h/132):
              t<5.2?mix(hand,release,ease((t-4.8)/.4)):set.boxes?project(c,set.boxes[j],set.boxes[j][2]):mix(release,seat,ease(Math.min(1,(t-5.2)/.38)))
  const shipFrame=Math.min(92,Math.round(t*24))
  const crateH=(loaded?h:q.heights[0])*.36/1.74
  return {foot,h,face,frame,j,out,loaded,cargo,berth,crateH,crateW:crateH*1.5,shipFrame,phase,back,set,xy}
}
function drawScene(k,time,v,layer="all"){
  const o=measure(k,time,v), set=o.set, g=set.g, im=pics[k], i=o.shipFrame
  ctx.drawImage(im,0,0)
  if(layer==="plate")return o
  const [x,y,w,h]=set.rect
  const contour=set.contact[i], useMask=v!=="leak"
  if(layer!=="person"){
    ctx.save()
    polygon(g.water);ctx.clip()
    polygon(contour)
    ctx.fillStyle="rgba(7,20,16,.46)";ctx.fill()
    ctx.strokeStyle="rgba(26,38,29,.42)";ctx.lineWidth=k==="new"?4:9;ctx.stroke()
    ctx.strokeStyle="rgba(255,226,155,.48)";ctx.lineWidth=k==="new"?.85:1.6;ctx.stroke()
    ctx.restore()
    ctx.drawImage(pics[set.sheets[i>>4]],(i%4)*w,((i>>2)%4)*h,w,h,x,y,w,h)
    if(!o.loaded&&time>=5.2&&layer!=="ship"&&layer!=="nobox"){
      if(set.boxes){
        const [bx,by,bw,bh]=set.boxRect
        ctx.drawImage(pics[set.boxFile],o.j%4*bw,(o.j>>2)*bh,bw,bh,bx,by,bw,bh)
      }else cargo(o)
    }
    if(useMask){
      if(k==="old"&&v!=="raw")ctx.drawImage(pics.oldLip,...data.maskRect)
      else for(const p of [g.deck,g.fascia,...set.poles])mask(p,im)
    }
  }
  if(layer!=="ship"){
    const [ax,ay]=o.foot
    ctx.save();polygon(g.deck);ctx.clip()
    oval(ax-o.h*.29,ay+o.h*.011,o.h*.43,o.h*.075,"rgba(38,21,12,.44)",-.045)
    oval(ax,ay,o.h*.20,o.h*.035,"rgba(34,17,9,.69)")
    ctx.restore()
    body(o)
    if(!o.loaded&&time<5.2&&layer!=="nobox")cargo(o)
    if(useMask)for(const j of g.order){
      if(k==="old"&&v!=="raw"&&j===3)continue
      mask(set.poles[j],im)
    }
  }
  if(v==="debug"){
    ctx.lineWidth=1.5
    for(const [p,c] of [[g.deck,"#ffdb84"],[contour,"#55e8e1"],...set.poles.map((p,i)=>[p,g.order.includes(i)?"#ff725c":"#b5a1ff"])]){
      polygon(p);ctx.strokeStyle=c;ctx.stroke()
    }
    ctx.beginPath();ctx.moveTo(...g.end[0]);ctx.lineTo(...g.end[1]);ctx.strokeStyle="white";ctx.stroke()
    for(const p of [o.foot,o.berth,o.cargo])oval(...p,2.4,2.4,"#ffe790")
  }
  return o
}
function render(k,m,t,v,layer="all",ui=false){
  const isPan=m==="cut"&&(t<1.5||t>=4.5)
  let o
  if(isPan)ctx.drawImage(pics.l2,0,0)
  else if(m==="still")ctx.drawImage(pics[k],0,0)
  else o=drawScene(k,m==="cut"?t+1.9:t,v,layer)
  if(ui){
    const d=$("detail").getContext("2d"),box=isPan?[288,392,720,360]:k==="new"?[215,482,370,185]:[397,315,910,455]
    d.drawImage($("game"),...box,0,0,640,320)
    $("seek").max=length();$("seek").value=t
    $("stamp").textContent=t.toFixed(2)+" / "+length().toFixed(0)+" s"
    $("status").textContent=isPan?"全景":m==="still"?"底图 · 动态层关闭":o.loaded?"持箱前行":o.back?"空手返回":"船边交接"
    $("title").textContent=isPan?"L2 · 六区成型":"L3 · "+(k==="new"?"新版河港":"旧清底河港")
    $("readout").innerHTML=o?"<small>脚点 ("+o.foot.map(Math.round).join(", ")+")　人高 "+o.h.toFixed(1)+" px<br>折算到 720p　"+(o.h*720/756).toFixed(1)+" px</small>":"<small>原图 1344 × 756　无天气、无重打光</small>"
  }
  if(!o)return null
  const {set,...rest}=o;return rest
}
function refresh(){
  if(!ready)return
  render(key,mode,now,variant,"all",true)
  for(const id of ["new","old","cut","job","still"])$(id).setAttribute("aria-pressed",String(id===key||id===mode))
  $("play").textContent=playing?"暂停":"播放";$("variant").value=variant
}
function tick(stamp){
  if(!playing)return
  now=Math.min(length(),now+(stamp-last)/1000);last=stamp
  if(now>=length())playing=false
  refresh();if(playing)requestAnimationFrame(tick)
}
function play(){
  if(!ready)return
  if(mode==="still")mode="job"
  if(now>=length())now=0
  if(!playing){last=performance.now();playing=true;requestAnimationFrame(tick)}
  refresh()
}
function seek(t){playing=false;now=Math.min(length(),Math.max(0,t));refresh()}
function select(m){mode=m;seek(0);if(m!=="still")play()}
function toggle(){if(playing)seek(now);else play()}
function full(){document.body.classList.toggle("full")}
for(const id of ["new","old"])$(id).onclick=()=>{key=id;refresh()}
for(const id of ["still","cut","job"])$(id).onclick=()=>select(id)
$("play").onclick=toggle;$("full").onclick=full
$("game").onclick=full;$("seek").oninput=e=>{if(mode==="still")mode="job";seek(+e.target.value)}
$("handover").onclick=()=>{mode="job";seek(5.08)}
$("variant").onchange=e=>{variant=e.target.value;if(mode==="still"){mode="job";seek(4.55)}refresh()}
document.onkeydown=e=>{
  if(e.key==="Escape")document.body.classList.remove("full")
  const act={KeyN:"new",KeyO:"old",KeyF:"full",Space:"play"}[e.code]
  if(act){e.preventDefault();$(act).click()}
  if(e.code==="ArrowRight"||e.code==="ArrowLeft"){
    e.preventDefault();if(mode==="still")mode="job";seek(now+(e.code==="ArrowLeft"?-1:1)/24)
  }
}
window.harbor={render,snapshot,measure,set(k,m,t,v){key=k;mode=m;variant=v;seek(t)},ready:false}
Promise.all(Object.entries(data.images).map(async([id,url])=>{
  const im=new Image();im.src=url;await im.decode();pics[id]=im
})).then(()=>{
  // Reuse the native old dock alpha, taking colour from the exact same untouched plate.
  const [x,y,w,h]=data.maskRect
  pics.oldLip=document.createElement("canvas");pics.oldLip.width=w;pics.oldLip.height=h
  const matte=pics.oldLip.getContext("2d")
  matte.drawImage(pics.oldMask,0,0);matte.globalCompositeOperation="source-in"
  matte.drawImage(pics.old,x,y,w,h,0,0,w,h)
  $("pan").src=pics.l2.src;$("busy").hidden=true
  ready=harbor.ready=true;refresh()
}).catch(e=>{$("busy").textContent="读取失败 "+e;console.error(e)})

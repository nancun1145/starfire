// Render the original T7 LOD in the actual L3 frusta. No runtime lighting or scene deformation.
async function loadShip(uri) {
  const raw=await (await fetch(uri)).arrayBuffer(), jSize=new DataView(raw).getUint32(12,true)
  const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(raw,20,jSize)))
  function bytes(i) {
    const v=doc.bufferViews[i]
    return new Uint8Array(raw,28+jSize+(v.byteOffset||0),v.byteLength)
  }
  const p=doc.meshes[0].primitives[0], canvas=document.createElement("canvas")
  const gl=canvas.getContext('webgl2',{alpha:true,preserveDrawingBuffer:true,antialias:true,premultipliedAlpha:true})
  if(!gl) throw Error("Missing WebGL2")
  const prog=gl.createProgram()
  function shader(type,source){
    const sh=gl.createShader(type)
    gl.shaderSource(sh,"#version 300 es\nprecision highp float;\n"+source)
    gl.compileShader(sh)
    if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh))
    gl.attachShader(prog,sh)
  }
  shader(gl.VERTEX_SHADER,`
    layout(location=0) in vec3 P;
    layout(location=1) in vec3 N;
    layout(location=2) in vec2 UV;
    out vec2 uv;
    out vec3 normal;
    out float z;
    uniform vec4 cam,rect,pose;
    uniform vec2 scale;
    void main(){
      vec2 dir=pose.zw; mat2 basis=mat2(dir,vec2(dir.y,-dir.x));
      vec2 xy=pose.xy+basis*P.xz*scale.x;
      z=P.y*scale.x-scale.y;
      float dz=z-cam.y,D=cam.z*xy.y-cam.w*dz;
      vec2 px=vec2(672,378)+cam.x*vec2(xy.x,-(cam.w*xy.y+cam.z*dz))/D;
      vec2 ndc=((px-rect.xy)/rect.zw*2.-1.)*vec2(1.,-1.);
      gl_Position=vec4(ndc*D,D-6.,D);
      normal=vec3(basis*N.xz,N.y);uv=UV;
    }`)
  shader(gl.FRAGMENT_SHADER,`
    in vec2 uv;
    in vec3 normal;
    in float z;
    uniform sampler2D albedo;
    out vec4 color;
    void main(){
      if(z<0.)discard;
      vec3 n=normalize(normal);
      vec3 key=normalize(vec3(.67,-.35,.68));
      float nl=max(dot(n,key),0.);
      vec3 ambient=vec3(.65,.66,.69)+vec3(.14,.14,.145)*max(0.,n.z);
      vec3 tex=texture(albedo,uv).rgb;
      color=vec4(tex*(ambient+nl*vec3(.62,.55,.41))*mix(.7,1.,smoothstep(0.,.18,z)),1.);
    }`)
  gl.linkProgram(prog)
  if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(prog))
  gl.useProgram(prog)
  const vessel=gl.createVertexArray()
  gl.bindVertexArray(vessel)
  for(const [i,att] of ['POSITION','NORMAL','TEXCOORD_0'].entries()){
    const ac=doc.accessors[p.attributes[att]]
    gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER,bytes(ac.bufferView),gl.STATIC_DRAW)
    gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,i===2?2:3,gl.FLOAT,false,0,0)
  }
  const indices=doc.accessors[p.indices]
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,gl.createBuffer())
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,bytes(indices.bufferView),gl.STATIC_DRAW)
  const texture=doc.materials[p.material].pbrMetallicRoughness.baseColorTexture.index
  const img=doc.images[doc.textures[texture].source]
  const bitmap=await createImageBitmap(new Blob([bytes(img.bufferView)],{type:img.mimeType}))
  const hullTex=gl.createTexture()
  gl.bindTexture(gl.TEXTURE_2D,hullTex)
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,bitmap)
  gl.generateMipmap(gl.TEXTURE_2D)
  gl.enable(gl.DEPTH_TEST)
  const loc=n=>gl.getUniformLocation(prog,n)
  const out=document.createElement('canvas'), ctx=out.getContext('2d',{willReadFrequently:true})
  const dbg=gl.getExtension('WEBGL_debug_renderer_info')
  window.renderInfo=[dbg&&gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL),indices.count/3,gl.getContextAttributes()]
  const parcel=gl.createVertexArray(),boxTex=gl.createTexture()
  gl.bindVertexArray(parcel)
  // Box length along hull = 40 cm, across = 54 cm. Top and sides reuse the atlas.
  const streams=[[],[],[]]
  for (let a=0;a<3;a++)for(const sign of [-1,1]){
    const b=a===0?2:0, h=3-a-b
    for(const [u,v] of [[0,0],[0,1],[1,1],[0,0],[1,1],[1,0]]){
      const p=[0,0,0],n=[0,0,0];p[a]=sign;n[a]=sign;p[b]=2*u-1;p[h]=1-2*v
      streams[0].push(p[0]*.20,p[1]*.18,p[2]*.27)
      streams[1].push(...n);streams[2].push(u,v)
    }
  }
  streams.forEach((s,i)=>{
    gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(s),gl.STATIC_DRAW)
    gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,i===2?2:3,gl.FLOAT,false,0,0)
  })
  window.packageTexture=async uri=>{
    const im=await createImageBitmap(await (await fetch(uri)).blob(),1051,212,32,23)
    gl.bindTexture(gl.TEXTURE_2D,boxTex)
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,im)
    gl.generateMipmap(gl.TEXTURE_2D)
  }
  window.bake=({c,dir,rect,centers,metres,draft,boxes})=>{
    const [x,y,w,h]=rect, cols=4,rows=Math.ceil(centers.length/cols)
    if(canvas.width!==w*2 || canvas.height!==h*2){canvas.width=w*2;canvas.height=h*2}
    out.width=cols*w;out.height=rows*h
    gl.viewport(0,0,w*2,h*2)
    gl.uniform4fv(loc("rect"),rect);gl.uniform2f(loc('scale'),metres,draft)
    gl.uniform4f(loc('cam'),c.f,c.h,Math.cos(c.p),Math.sin(c.p))
    ctx.imageSmoothingQuality='high'
    centers.forEach(([a,b],i)=>{
      gl.bindVertexArray(vessel);gl.bindTexture(gl.TEXTURE_2D,hullTex)
      gl.uniform2f(loc('scale'),metres,draft)
      gl.uniform4f(loc('pose'),a,b,...dir)
      gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
      if(boxes)gl.colorMask(false,false,false,false)
      gl.drawElements(gl.TRIANGLES,indices.count,indices.componentType,0)
      if(boxes){
        gl.colorMask(true,true,true,true)
        gl.bindVertexArray(parcel);gl.bindTexture(gl.TEXTURE_2D,boxTex)
        gl.uniform4f(loc('pose'),boxes[i][0],boxes[i][1],...dir)
        gl.uniform2f(loc('scale'),1,-boxes[i][2])
        gl.drawArrays(gl.TRIANGLES,0,36)
      }
      ctx.drawImage(canvas,i%cols*w,Math.floor(i/cols)*h,w,h)
    })
    if(gl.getError())throw Error('GL error')
    return out.toDataURL('image/webp',.94).split(',')[1]
  }
}

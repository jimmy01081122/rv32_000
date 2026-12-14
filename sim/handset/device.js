import * as T from 'three'

// The LCD canvas is the only source of screen pixels in both views.
export function handset(stage, lcd, key) {
  const renderer = new T.WebGLRenderer({alpha:true, antialias:true})
  const canvas = renderer.domElement
  canvas.setAttribute('aria-label','可拖曳旋轉的 RV32 裝置，機身下方有減一、歸零、加一按鍵')
  stage.append(canvas)
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  const scene = new T.Scene()
  const camera = new T.PerspectiveCamera(31,1,.1,60)
  const body = new T.Group()
  scene.add(body)
  scene.add(new T.HemisphereLight(0xfff9ed,0xc3d6f2,1.68))
  for (const [color, intensity, x,y,z] of [
    [0xfff7e5,2.08,-5,7,5], [0xb0dbff,2.6,6,3,-3], [0xffdfbf,0.55,4,-4,3]
  ]) {
    const light = new T.DirectionalLight(color,intensity)
    light.position.set(x,y,z)
    scene.add(light)
  }
  const plastic = (color,roughness=.52) => new T.MeshStandardMaterial({color,roughness})
  const put = (geometry, mat, x,y,z) => {
    const part = new T.Mesh(geometry,mat)
    part.position.set(x,y,z)
    body.add(part)
    return part
  }
  function slab(w,h,depth,r,mat,x,y,z,bevel=.02) {
    const a=w/2-bevel, b=h/2-bevel, c=Math.min(a,b,r-bevel)
    const path=new T.Shape()
    path.moveTo(-a+c,-b)
    path.lineTo(a-c,-b); path.quadraticCurveTo(a,-b,a,-b+c)
    path.lineTo(a,b-c); path.quadraticCurveTo(a,b,a-c,b)
    path.lineTo(-a+c,b); path.quadraticCurveTo(-a,b,-a,b-c)
    path.lineTo(-a,-b+c); path.quadraticCurveTo(-a,-b,-a+c,-b)
    const geo=new T.ExtrudeGeometry(path,{depth,bevelSegments:5,bevelSize:bevel,
      bevelThickness:bevel,curveSegments:12})
    return put(geo,mat,x,y,z-depth/2)
  }
  function label(text,x,y,z,w,h,color,back=false) {
    const c=document.createElement('canvas')
    c.height=96; c.width=Math.round(96*w/h)
    const ctx=c.getContext('2d')
    ctx.fillStyle=color
    ctx.font='bold 75px Arial, sans-serif'
    ctx.textBaseline='middle'; ctx.textAlign='center'
    ctx.fillText(text,c.width/2,50,c.width)
    const map=new T.CanvasTexture(c)
    map.colorSpace=T.SRGBColorSpace
    const mesh=put(new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({map,transparent:true,depthWrite:false}),x,y,z)
    if (back) mesh.rotation.y=Math.PI
    return mesh
  }
  const porcelain=plastic(0xe7e2d6), trim=plastic(0xa79f91), dark=plastic(0x1e2831)
  const inset=plastic(0x10161e), orange=plastic(0xff7132), muted=plastic(0x38434c)
  // Two moulded shells, a visible centre seam, and a recessed LCD bezel.
  slab(3.49,6.23,.19,.43,trim,0,0,-.164,.105)
  slab(3.53,6.25,.08,.42,dark,0,0,-.014,.018)
  slab(3.56,6.28,.19,.43,porcelain,0,0,.156,.104)
  slab(3.21,4.20,.019,.223,trim,0,.42,.354,.031)
  slab(3.155,4.145,.038,.201,inset,0,.42,.369,.033)
  slab(2.944,3.907,.012,.072,dark,0,.42,.42,.01)
  const screenTex=new T.CanvasTexture(lcd)
  screenTex.colorSpace=T.SRGBColorSpace
  screenTex.generateMipmaps=false
  screenTex.minFilter=screenTex.magFilter=T.NearestFilter
  put(new T.PlaneGeometry(2.88,3.84),new T.MeshBasicMaterial({map:screenTex}),0,.42,.442)

  // Receiver, status lamp, side rocker, ribs, screws and back cover.
  slab(.82,.092,.006,.045,trim,0,2.813,.36,.008)
  for (let i=-6;i<=6;i++) slab(.033,.057,.002,.016,inset,i*.056,2.813,.373,.002)
  slab(.105,.105,.01,.052,dark,1.22,2.81,.36,.006)
  const led = new T.MeshBasicMaterial({color:0x47ffc9})
  slab(.066,.066,.01,.033,led,1.22,2.81,.373,.003)
  label('RV32',-1.12,2.8,.362,.59,.18,'#3a4042')
  slab(.095,.76,.18,.044,muted,1.786,1.39,.058,.016)
  slab(.1,.43,.17,.045,orange,1.785,2.16,.052,.014)
  slab(2.94,3.5,.034,.24,plastic(0xb8b2a5),0,-.91,-.376,.02)
  for(let i=-4;i<=4;i++) slab(.09,.5,.02,.043,dark,i*.155,1.87,-.372,.005)
  for(const x of [-1.4,1.4]) for (const y of [-2.75,2.75]){
    slab(.105,.105,.012,.05,muted,x,y,-.364,.004)
    slab(.062,.015,.012,.006,inset,x,y,-.374,.002)
  }
  label('RV32   /   S2',0,-.52,-.422,1.55,.24,'#424647',true)
  label('MOBILE SYSTEM',0,-.82,-.422,1.55,.115,'#424647',true)
  for (let i=-4;i<=4;i++) slab(.095,.025,.01,.012,trim,i*.143,-2.91,.356,.002)
  const buttons=[]
  function button(code,x,size,color) {
    const y=-2.28,w=size,h=size
    slab(w+.095,h+.095,.022,h*.55,trim,x,y,.355,.015)
    slab(w+.049,h+.049,.036,h*.53,inset,x,y,.373,.014)
    const cap=slab(w,h,.091,h*.5,color,x,y,.437,.042)
    cap.userData={code,z:cap.position.z}
    const mark=label(['','+','−','C'][code],x,y,.537,w*.68,h*.68,code===1?'#261c16':'#f6f4e9')
    cap.attach(mark)
    buttons[code]=cap
  }
  button(2,-1.025,.708,muted)
  button(3,-.124,.59,muted)
  button(1,.958,.89,orange)
  let yaw=-.245, pitch=.07, down, moved=false
  const draw=()=>{
    body.rotation.set(pitch,yaw,0,'YXZ')
    renderer.render(scene,camera)
  }
  function resize() {
    const w=stage.clientWidth,h=stage.clientHeight
    if(!w || !h)return
    renderer.setSize(w,h,false)
    camera.aspect=w/h
    camera.position.z=Math.max(12.95,8.4/camera.aspect)
    camera.updateProjectionMatrix()
    draw()
  }
  new ResizeObserver(resize).observe(stage)
  resize()
  const pointer=new T.Vector2(), ray=new T.Raycaster()
  function hit(e) {
    const b=canvas.getBoundingClientRect()
    pointer.set(2*(e.clientX-b.left)/b.width-1,1-2*(e.clientY-b.top)/b.height)
    ray.setFromCamera(pointer,camera)
    return ray.intersectObject(body,true)[0]?.object
  }
  function keyAt(e) {
    const obj=hit(e)
    return obj?.userData.code || obj?.parent.userData.code
  }
  canvas.onpointerdown=e=>{
    if (!e.isPrimary || e.button!==0) return
    canvas.setPointerCapture(e.pointerId)
    down={x:e.clientX,y:e.clientY,pitch,yaw,code:keyAt(e)}
    moved=false
  }
  canvas.onpointermove=e=>{
    if(!down) {canvas.style.cursor=keyAt(e)?'pointer':'grab';return}
    const dx=e.clientX-down.x,dy=e.clientY-down.y
    if(Math.abs(dx)+Math.abs(dy)>5)moved=true
    if(moved){
      canvas.style.cursor='grabbing'
      yaw=down.yaw+dx*.01
      pitch=T.MathUtils.clamp(down.pitch+dy*.006,-.72,.72)
      draw()
    }
  }
  canvas.onpointerup=e=>{
    if(down && !moved && down.code && down.code===keyAt(e)) key(down.code)
    down=null
    canvas.style.cursor='grab'
  }
  canvas.onpointercancel=()=>{down=null}
  return {
    lcd(){screenTex.needsUpdate=true;draw()},
    face(){yaw=0;pitch=0;draw()},
    pause(on){led.color.set(on?0xff8e41:0x47ffc9); draw()},
    press(code){
      const cap=buttons[code]
      cap.position.z=cap.userData.z-.044
      draw()
      setTimeout(()=>{cap.position.z=cap.userData.z;draw()},145)
    }
  }
}

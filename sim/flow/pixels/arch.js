// The map follows one dynamic store and the later scanout of its pixel.
// Nodes are logical RTL boundaries. A highlighted route is not a net waveform.
const diagrams={
  chip:{
    nodes:{
      ic:[0,0,'I-Cache','8 KiB'], cpu:[0,1,'RV32 CPU','Core ↗'],
      bypass:[1,1,'影格旁路','D-Cache'], axi:[2,0,'AXI4','32 bit'],
      ram:[3,0,'外部 RAM','8 MiB'], lite:[0,2,'AXI4-Lite','MMIO'],
      ctrl:[1,2,'顯示控制','SUBMIT'], dma:[2,1,'顯示 DMA','8 beats'],
      fifo:[3,1,'像素 FIFO','120 words'], lcd:[3,2,'LCD','240 × 320']
    },
    links:[
      ['cpu','ic'],['ic','axi'],['cpu','bypass'],['bypass','axi'],
      ['axi','ram'],['cpu','lite'],['lite','ctrl'],['ctrl','dma',[2,2]],
      ['dma','axi'],['dma','fifo'],['fifo','lcd']
    ]
  },
  core:{
    nodes:{
      front:[0,0,'取指','Fetch'], dec:[1,0,'解碼','Decode'],
      rat:[2,0,'重新命名','RAT'], iq:[3,0,'發射佇列','Int IQ'],
      prf:[3,1,'暫存器','PRF / Fwd'], agu:[2,1,'位址計算','AGU'],
      sq:[1,1,'儲存佇列','SQ'], rob:[0,1,'重排序','ROB'],
      rsp:[0,2,'寫入回應','Response'], port:[1,2,'資料埠','LSU'],
      bus:[2,2,'AXI4','Bypass'], mem:[3,2,'外部 RAM','8 MiB']
    },
    links:[
      ['front','dec'],['dec','rat'],['rat','iq'],['iq','prf'],
      ['prf','agu'],['agu','sq'],['rob','sq'],['sq','port'],
      ['port','bus'],['bus','mem'],['port','rsp'],['rsp','rob'],
      ['rat','rob',[2,.5],[0,.5]]
    ]
  }
}
let mapMode=true, scope='chip', eventNo=0, focusNode='', zoom=1, mapTimer=0
function mapEvents(q,sub,burst,beat,scan,i){
  const instruction=decode(q.insn).asm
  const channel=q.mask===15?'整字':'半字'
  const source=h(q.bus), value=h(q.data), shade=h(beat.word>>>(16*(i%2))&65535,4)
  const entries=[]
  function event(t,label,desc,signal,chip,core,detail){
    entries.push({t,label,desc,signal,chip,core,detail})
  }
  event(q.fetch,'CPU 發出取指要求',q.hit?'指令快取命中，等待已鎖存的指令。':'指令快取未命中。此處只標示要求與回應，未量測補行的每一拍。',
    'PC '+h(q.pc),'cpu>ic','front',0)
  event(q.fill,'取得機器碼','前端接收有效回應，將指令放入 FIFO 的 '+q.slot+' 號槽位。',
    h(q.insn)+' · '+instruction,'ic>cpu','front>dec',0)
  event(q.alloc,'解碼、改名與派發','同拍取得兩個來源的實體編號與 ROB 標籤。派發前有 '+q.robCount+' 條較早的指令。',
    'P'+q.p1+' / P'+q.p2+' · ROB '+h(q.tag,4),'cpu','dec>rat>iq rat>rob',0)
  event(q.issue,'發射整數指令','整數發射佇列選出這條寫入指令。資料包含旁路選擇後的實際運算元。',
    h(q.base)+' · '+h(q.value),'cpu','iq>prf>agu',1)
  event(q.agu,'算出影格位址','AGU 算出有效位址。距送出請求還有 '+(q.req-q.agu)+' 拍，包含儲存佇列擷取與等待隊首授權的時間。',
    instruction+' → '+h(q.addr),'cpu','agu>sq',2)
  event(q.req,'授權儲存佇列寫入','ROB 隊首授權後，資料埠接受請求。影格位址走 D-Cache 的旁路。',
    'SQ '+q.sq+' · '+source,'cpu>bypass','rob>sq>port',2)
  // AW and W are independent, including simultaneous handshakes.
  if(q.aw===q.w){
    event(q.aw,'AXI4 同拍接受位址和資料',channel+'寫入，啟用的位元組由 WSTRB 指定。',
      source+' ← '+value+' · '+bits(q.mask,4),'bypass>axi>ram','port>bus>mem',3)
  }else{
    event(q.aw,'AXI4 接受寫入位址','AW 握手完成。資料握手在'+(q.w<q.aw?'之前':'之後')+'發生。',
      'AWADDR '+source,'bypass>axi>ram','port>bus>mem',3)
    event(q.w,'AXI4 接受寫入資料',channel+'寫入，啟用的位元組由 WSTRB 指定。',
      'WDATA '+value+' · WSTRB '+bits(q.mask,4),'bypass>axi>ram','port>bus>mem',3)
  }
  event(q.b,'寫入影格記憶體','記憶體模型在 B 回應握手時更新指定的位元組。顯示器尚未開始掃描。',
    'BRESP OKAY · '+source,'ram>axi>bypass','mem>bus>port',3)
  event(q.retire,'寫入指令退休','LSU 確認完成，ROB 釋放隊首。接下來會跳到另一條提交頁面的指令。',
    'ROB '+h(q.tag,4)+' · '+(q.retire-q.fetch)+' 拍','bypass>cpu','port>rsp>rob',3)
  event(sub.req,'CPU 要求提交第 0 頁','韌體完成繪圖後，另一條 sw 經由周邊橋接器送出要求。',
    h(sub.pc)+' · '+decode(sub.insn).asm,'cpu>lite',null,4)
  event(sub.dev,'顯示控制器啟用掃描','控制暫存器接收頁碼 0。影格內容仍留在外部 RAM。',
    'DISPLAY.SUBMIT '+h(sub.addr)+' ← 0','lite>ctrl',null,4)
  event(burst.grant,'DMA 取得匯流排使用權','顯示控制器為包含這個像素的 32 bytes 區段取得授權。',
    'Burst '+fmt((i>>4)+1)+' / 4,800','dma>axi',null,5)
  event(burst.ar,'AXI4 接受突發讀取','顯示 DMA 一次讀取 8 個 32 位元字，可容納 16 個像素。',
    'ARADDR '+h(BASE+(i>>4)*32)+' · ARLEN 7','axi>ram',null,5)
  event(beat.t,'色碼進入顯示 FIFO','外部 RAM 傳回第 '+((i>>1)%8+1)+' 拍資料，寫入 FIFO 的 '+((i>>1)%120)+' 號槽位。',
    'RDATA '+h(beat.word),'ram>axi>dma>fifo',null,5)
  event(scan.t,'掃描輸出所選像素','顯示控制器讀出'+(i%2?'高':'低')+'半字。此拍前 FIFO 有 '+scan.count+' 筆，距 DMA 讀回已過 '+fmt(scan.t-beat.t)+' 拍。',
    'pixel_valid = 1 · RGB565 '+shade,'fifo>lcd',null,6)
  return entries.sort((a,b)=>a.t-b.t)
}
function currentTrace(){
  const i=selected, q=row(stores,owners[i])
  return {q,items:mapEvents(q,record.submit,row(record.bursts,i>>4),
    row(record.beats,i>>1),row(record.pixels,i),i)}
}
function componentData(q,i){
  const a=decode(q.insn), b=i>>1, u=record.submit
  return {
    ic:(q.hit?'命中':'未命中')+' · '+(q.fill-q.fetch)+' 拍',
    cpu:a.asm+' · '+h(q.pc),bypass:'WSTRB '+bits(q.mask,4)+' · '+h(q.bus),
    axi:'AW '+fmt(q.aw)+' · W '+fmt(q.w)+' · B '+fmt(q.b),
    ram:'像素位址 '+h(BASE+2*i),lite:decode(u.insn).asm+' · '+h(u.addr),
    ctrl:'第 '+u.data+' 頁 · C '+fmt(u.dev),dma:'AR '+h(BASE+(i>>4)*32)+' · 8 拍',
    fifo:'槽位 '+(b%120)+' · '+h(record.beats.word[b]),
    lcd:'('+i%W+', '+Math.floor(i/W)+') · '+h(pixel(i),4),
    front:'PC '+h(q.pc)+' · '+h(q.insn),dec:a.asm,
    rat:a.rs1+' → P'+q.p1+' · '+a.rs2+' → P'+q.p2,
    iq:'派發至發射 '+(q.issue-q.alloc)+' 拍',prf:h(q.base)+' / '+h(q.value),
    agu:h(q.base)+' + '+a.imm+' = '+h(q.addr),
    sq:'槽位 '+q.sq+' · 授權 C '+fmt(q.authorize),rob:'標籤 '+h(q.tag,4)+' · 槽位 '+(q.tag&15),
    rsp:'完成 C '+fmt(q.ack),port:h(q.bus)+' · '+bits(q.mask,4),
    bus:'WDATA '+h(q.data),mem:'寫入 C '+fmt(q.b)
  }
}

function routeState(route){
  const hot=new Set(), direction=new Set()
  for(const part of route.split(' ')){
    const path=part.split('>')
    path.forEach((key,i)=>{
      hot.add(key)
      if(i) direction.add(path[i-1]+'>'+key)
    })
  }
  return {hot,direction}
}
// On narrow screens transpose the floorplan. Nodes stay upright. Wire ends
// intersect the visible card edges so direction remains readable when zoomed.
function layoutMap(model,route,portrait){
  const [width,height,nw,nh]=portrait?[336,408,92,65]:[784,330,150,68]
  const point=([col,r])=>portrait?[(r+.5)*112,(col+.5)*102]:[(col+.5)*196,(r+.5)*110]
  function clip([x,y],[nx,ny]){
    const k=1/Math.max(Math.abs(nx-x)/(nw/2+2),Math.abs(ny-y)/(nh/2+2))
    return [x+(nx-x)*k,y+(ny-y)*k]
  }
  const {hot,direction}=routeState(route)
  const wires=model.links.map(([a,b,...bends])=>{
    const reverse=direction.has(b+'>'+a), on=reverse||direction.has(a+'>'+b)
    const pts=[model.nodes[a],...bends,model.nodes[b]].map(point)
    if(reverse) pts.reverse()
    const start=clip(pts[0],pts[1]), end=clip(pts.at(-1),pts.at(-2))
    const path='M'+[start,...pts.slice(1,-1),end].map(p=>p.join(',')).join(' L')
    return {path,on}
  })
  const nodes=Object.entries(model.nodes).map(([id,location])=>{
    const [x,y]=point(location)
    return {id,x,y,name:location[2],sub:location[3],active:hot.has(id)}
  })
  return {width,height,nw,nh,nodes,wires}
}
function paintMap(event){
  const model=diagrams[scope], port=$('port'), plane=$('plane')
  const portrait=port.clientWidth<590
  const {width,height,nw,nh,nodes,wires}=layoutMap(model,event[scope],portrait)
  // Maintain readable node labels even on the narrowest phones.
  const size=Math.max(portrait?326:590,port.clientWidth)*zoom
  plane.style.width=size+'px'
  plane.style.height=Math.round(size*height/width)+'px'
  plane.style.setProperty('--node-font',Math.min(19,(portrait?12:14)*Math.max(.93,size/width))+'px')
  const current=document.activeElement?.dataset?.block
  const svg='<svg aria-hidden="true" viewBox="0 0 '+width+' '+height+'" preserveAspectRatio="none">'+
    '<defs><marker id="endMark" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path d="M0 0L6 3L0 6Z" fill="var(--mint)"/></marker></defs>'+
    wires.map(({path,on})=>'<path d="'+path+'" class="wire'+(on?' signal':'')+'"'+
      (on?' marker-end="url(#endMark)"':'')+'/>'+(on?'<circle class="packet" r="3.6"><animateMotion dur="1.25s" repeatCount="indefinite" path="'+path+'"/></circle>':'')).join('')+'</svg>'
  plane.innerHTML=svg
  for(const n of nodes){
    const el=document.createElement('button')
    el.dataset.block=n.id
    el.className='block'+(n.active?' hot':'')
    el.setAttribute('aria-pressed',n.id===focusNode)
    el.style.cssText='left:'+n.x*100/width+'%;top:'+n.y*100/height+'%;width:'+nw*100/width+'%;height:'+nh*100/height+'%'
    el.innerHTML=n.name+'<small>'+n.sub+'</small>'
    el.onclick=()=>{
      stopMap()
      if(n.id==='cpu') return setScope('core')
      focusNode=focusNode===n.id?'':n.id
      showMap()
    }
    plane.append(el)
    if(n.id===current) el.focus({preventScroll:true})
  }
}
function showMap(){
  const {q,items}=currentTrace()
  eventNo=Math.min(eventNo,items.length-1)
  const ev=items[eventNo]
  if(!ev.core && scope==='core'){scope='chip'; focusNode=''}
  $('whole').setAttribute('aria-pressed',scope==='chip')
  $('inside').setAttribute('aria-pressed',scope==='core')
  $('eventSeek').max=items.length-1
  $('eventSeek').value=eventNo
  $('mapPrev').disabled=eventNo===0
  $('mapNext').disabled=eventNo===items.length-1
  $('mapCounter').textContent='事件 '+(eventNo+1)+' / '+items.length
  $('eventStamp').textContent='C '+fmt(ev.t)
  $('inspect').textContent=ev.core?'對照 CPU 週期 →':'對照顯示步驟 →'
  $('fit').textContent=Math.round(zoom*100)+'%'
  $('smaller').disabled=zoom<=1
  $('bigger').disabled=zoom>=2
  $('openUnit').hidden=!unitBlocks[focusNode]
  paintMap(ev)
  const readout=focusNode?'<div class="readout"><small>元件紀錄 · '+diagrams[scope].nodes[focusNode][2]+
    '</small><code>'+componentData(q,selected)[focusNode]+'</code></div>':''
  $('mapSummary').innerHTML='<h2>'+ev.label+'</h2><p>'+ev.desc+'</p><div class="readout"><code>'+
    ev.signal+'</code><small>距取指 '+fmt(ev.t-q.fetch)+' 拍</small></div>'+readout
}
function stopMap(){
  clearInterval(mapTimer)
  mapTimer=0
  $('mapPlay').textContent='▶ 播放'
}
function setScope(level){
  pause()
  stopFrame()
  scope=level
  if(scope==='core'&&!currentTrace().items[eventNo].core) eventNo=0
  focusNode=''
  $('port').scrollTo(0,0)
  showMap()
}
function moveMap(index){
  pause()
  stopFrame()
  eventNo=index
  showMap()
}
function showArchitecture(){
  pause()
  stopFrame()
  const {q,items}=currentTrace()
  if(!mapMode){
    if(coreMode){
      eventNo=items.findLastIndex(e=>e.core&&e.t<=q.fetch+offset)
      scope='core'
    }else{
      eventNo=items.findLastIndex(e=>e.detail===stage)
      scope='chip'
    }
  }
  unitTabs('')
  mapMode=true
  coreMode=false
  $('coreTab').setAttribute('aria-pressed',false)
  $('displayTab').setAttribute('aria-pressed',false)
  $('mapTab').setAttribute('aria-pressed',true)
  $('core').hidden=true
  $('outputView').hidden=true
  $('mapPanel').hidden=false
  focusNode=''
  showMap()
}
function setupMap(){
  $('mapTab').onclick=showArchitecture
  $('whole').onclick=()=>setScope('chip')
  $('inside').onclick=()=>setScope('core')
  $('mapPrev').onclick=()=>moveMap(eventNo-1)
  $('mapNext').onclick=()=>moveMap(eventNo+1)
  $('eventSeek').oninput=e=>moveMap(Number(e.target.value))
  $('mapPlay').onclick=()=>{
    if(mapTimer) return stopMap()
    stopFrame()
    const last=Number($('eventSeek').max)
    if(eventNo===last) moveMap(0)
    $('mapPlay').textContent='Ⅱ 暫停'
    mapTimer=setInterval(()=>{
      eventNo++
      showMap()
      if(eventNo===last) stopMap()
    },1850)
  }
  $('inspect').onclick=()=>{
    const {q,items}=currentTrace(), ev=items[eventNo]
    offset=Math.min(q.retire,ev.t)-q.fetch
    stage=ev.detail
    selectView(!!ev.core)
  }
  function scale(value){
    const port=$('port'), x=port.scrollLeft+port.clientWidth/2, y=port.scrollTop+port.clientHeight/2
    const ratio=value/zoom
    zoom=value
    showMap()
    port.scrollTo(x*ratio-port.clientWidth/2,y*ratio-port.clientHeight/2)
  }
  $('bigger').onclick=()=>scale(Math.min(2,zoom+.25))
  $('smaller').onclick=()=>scale(Math.max(1,zoom-.25))
  $('fit').onclick=()=>{zoom=1;showMap();$('port').scrollTo(0,0)}
  window.addEventListener('resize',()=>{if(mapMode) showMap()})
}

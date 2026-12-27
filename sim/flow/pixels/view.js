'use strict'
const $ = id => document.getElementById(id)
const fmt = n => n.toLocaleString('en-US')
const hex = (n,w=8) => n.toString(16).toUpperCase().padStart(w,'0')
const h = (n,w) => '0x'+hex(n,w)
const bits = (n,w) => n.toString(2).padStart(w,'0')
const W=240, H=320, N=W*H, BASE=0x80100000
const samples=[['太陽',162,210],['電池',201,28],['數字',186,61],['左上角',0,0]]
const names=['機器碼','暫存器','位址','寫入','提交','搬移','像素']
const ctx=$('lcd').getContext('2d')
const screen=ctx.createImageData(W,H)
const owners=new Int32Array(N).fill(-1), hits=new Uint16Array(N)
let record,stores,selected=210*W+162,stage=0,timer=0,animation=0
function row(cols,i){
  return Object.fromEntries(Object.entries(cols).map(([key,arr])=>[key,arr[i]]))
}
function decode(op){
  const rs1='x'+(op>>>15&31), rs2='x'+(op>>>20&31)
  const imm=((op>>25)<<5)|(op>>>7&31)
  const mnemonic=(op>>>12&7)===2?'sw':'sh'
  return {rs1,rs2,imm,mnemonic,asm:mnemonic+' '+rs2+', '+imm+'('+rs1+')'}
}
function mapStore(index,put){
  const n=(stores.bus[index]-BASE)/2, mask=stores.mask[index], word=stores.data[index]
  if(mask&3) put(n,word&65535)
  if(mask&12) put(n+1,word>>>16)
}
function pixel(i){
  return record.beats.word[i>>1]>>>(16*(i%2))&65535
}
function components(v){
  return [v>>11,v>>5&63,v&31]
}
function rgb(v){
  return components(v).map((c,i)=>Math.round(255*c/(i===1?63:31)))
}
function put(i,v){
  const p=i*4
  screen.data[p]=Math.round(255*(v>>11)/31)
  screen.data[p+1]=Math.round(255*(v>>5&63)/63)
  screen.data[p+2]=Math.round(255*(v&31)/31)
  screen.data[p+3]=255
}
let isolated=false
function complete(){
  const pc=stores.pc[owners[selected]]
  let count=0
  for(let i=0;i<N;i++){
    const match=stores.pc[owners[i]]===pc
    if(match) count++
    put(i,isolated&&!match?0:pixel(i))
  }
  $('isolate').setAttribute('aria-pressed',isolated)
  $('isolate').textContent=isolated?fmt(count)+' 點 · 顯示全部':'只看這條指令寫出的像素'

  ctx.putImageData(screen,0,0)
}
function fields(v,labels,widths,colors,extra=''){
  const binary=bits(v,widths.reduce((a,b)=>a+b,0))
  let pos=0
  return '<div class="fields '+extra+'">'+widths.map((width,i)=>{
    const word=binary.slice(pos,pos+=width)
    return '<div style="--tone:'+colors[i]+'"><small>'+labels[i]+'</small><code>'+word+'</code></div>'
  }).join('')+'</div>'
}
function instruction(q){
  return fields(q.insn,['imm 11:5','rs2','rs1','funct3','imm 4:0','opcode'],[7,5,5,3,5,7],
    ['var(--amber)','var(--mint)','var(--blue)','var(--lilac)','var(--amber)','var(--lilac)'])
}
function lanes(word,mask,base=0){
  return '<div class="lanes">'+[0,1,2,3].map(j=>{
    const used=(mask>>j)&1
    return '<div class="'+(used?'active':'')+'"><small>+'+(base+j)+'</small>'+
      (used?hex(word>>>(8*j)&255,2):'—')+'</div>'
  }).join('')+'</div>'
}
function info(left,right,body,note){
  return '<div class="nav"><strong>'+left+'</strong><code>'+right+'</code></div>'+body+
    '<div class="explain">'+note+'</div>'
}
function render(){
  const i=selected, x=i%W, y=Math.floor(i/W), index=owners[i]
  const q=row(stores,index), u=record.submit, p=pixel(i), halves=i%2
  const a=decode(q.insn), full=q.mask===15, addr=BASE+2*i
  const j=i>>1, b=row(record.beats,j), burst=row(record.bursts,i>>4), lcd=row(record.pixels,i)
  const packed=h(p,4), offset=addr-q.addr, xy='('+x+', '+y+')'
  const [r,g,blue]=components(p), color='rgb('+rgb(p).join(',')+')'
  $('target').style.left=(x+.5)/W*100+'%'
  $('target').style.top=(y+.5)/H*100+'%'
  $('coord').textContent=xy
  $('rgb').textContent=packed
  $('color').style.background=color
  document.querySelectorAll('.sample').forEach((button,k)=>{
    button.setAttribute('aria-pressed',samples[k][1]+W*samples[k][2]===i)
  })
  document.querySelectorAll('.step').forEach((button,k)=>button.setAttribute('aria-current',k===stage))
  $('progress').textContent='步驟 '+(stage+1)+' / 7'
  $('prev').disabled=stage===0
  $('next').textContent=stage===6?'回到指令 ↺':'下一步 →'
  const show=(layer,t,title,desc,art,facts)=>{
    $('layer').textContent=layer
    $('time').textContent='C '+fmt(t)
    $('headline').textContent=title
    $('desc').textContent=desc
    $('art').innerHTML=art
    $('facts').innerHTML=facts.map(([k,v])=>'<div class="fact"><small>'+k+'</small><code>'+v+'</code></div>').join('')
  }
  if(mapMode) showMap()
  if(coreMode) drawCore()
  switch(stage){
    case 0:
      show('01 / RV32I · S-type',q.alloc,'從 32 個位元讀出指令',
        'CPU 將這條指令派發到重排序緩衝區。最低 7 位 0100011 代表寫入記憶體，funct3 的 '+(full?'010 指定整字寫入，一次涵蓋兩個像素。':'001 指定半字寫入，只更新一個像素。'),
        info(a.asm,h(q.insn),instruction(q),'由 bit 31 排到 bit 0。兩段 imm 合起來是位移 '+a.imm+'，rs1 是基底，rs2 是資料。'),
        [['程式位址 PC',h(q.pc)],['ROB 標籤',h(q.tag,4)],['小端序指令位元組',[0,8,16,24].map(k=>hex(q.insn>>>k&255,2)).join(' ')],['本像素寫入次數',hits[i]+' 次']])
      break
    case 1:
      show('02 / Issue',q.issue,'讀取指令的兩個運算元',
        '同一條指令會在繪圖迴圈中執行多次。這次讀到的 '+a.rs1+' 決定寫到哪裡，'+a.rs2+' 則提供要寫入的色碼。',
        info(a.asm,'PC '+h(q.pc),'<div class="nav" style="margin:14px 0"><code>'+a.rs1+' = '+h(q.base)+'</code><code>'+a.rs2+' = '+h(q.value)+'</code></div>',
          full?'整字共 32 位元，低半字和高半字各放一個 RGB565 色碼。':'半字只使用資料暫存器的低 16 位元。'),
        [['基底暫存器',a.rs1],['來源暫存器',a.rs2],['選取的色碼',packed],['影格寫入順序',fmt(index+1)+' / '+fmt(stores.pc.length)]])
      break
    case 2:
      show('03 / AGU → LSU',q.agu,'把有效位址對回座標',
        '位址產生單元把基底加上位移，得到這次寫入的起點。每列有 240 個像素，每個像素占 2 bytes。'+(offset?'選取的是整字內第二個像素，因此另加 2 bytes。':'選取的像素位於寫入起點。'),
        info(h(q.base)+' + '+a.imm,h(q.addr),'<div class="mono" style="margin:10px 0">'+h(BASE)+' + ('+y+' × 240 + '+x+') × 2</div>','第 0 頁的起始位址加上像素偏移，得到 '+h(addr)+'。座標從左上角 (0, 0) 開始。'),
        [['有效位址',h(q.addr)],['像素位址',h(addr)],['座標',xy],['LSU 交出請求','C '+fmt(q.req)]])
      break
    case 3:
      show('04 / AXI4 · RAM',q.b,'將色碼寫進影格記憶體',
        '影格區繞過 D-Cache。位址和資料各自握手，主機記憶體模型在 B 回應時更新啟用的位元組。此時顯示器尚未開始掃描。',
        info('WDATA '+h(q.data),'WSTRB '+bits(q.mask,4),lanes(q.data,q.mask),
          '依位址遞增，從 '+h(q.bus)+' 開始。'+(full?'四個位元組都寫入。':'破折號代表保留原值。')+' WSTRB 最低位控制 +0。'),
        [['AW 位址握手','C '+fmt(q.aw)],['W 資料握手','C '+fmt(q.w)],['B 寫入回應','00 · OKAY'],['指令退休','C '+fmt(q.retire)]])
      break
    case 4:
      show('05 / AXI4-Lite · MMIO',u.dev,'另一條 sw 啟動掃描',
        '韌體完成 '+fmt(stores.pc.length)+' 次影格寫入後，對 DISPLAY.SUBMIT 寫入頁碼 0。這是啟動後首次提交，顯示控制器立即啟用第 0 頁。',
        info(decode(u.insn).asm,h(u.insn),instruction(u),'x15 的值為 '+h(u.base)+'，加上 1284 得到顯示控制暫存器位址。x19 提供頁碼 0。'),
        [['提交指令 PC',h(u.pc)],['裝置位址',h(u.addr)],['寫入值',h(u.value)],['距本像素寫入',fmt(u.dev-q.b)+' 拍']])
      break
    case 5:
      show('06 / AXI4 · DMA',b.t,'顯示控制器從 RAM 取回資料',
        'DMA 每次要求連續 32 bytes，分成 8 拍，每拍讀回兩個像素。下方標示包含所選像素的那一拍，資料會先進入顯示 FIFO。',
        info('RDATA '+h(b.word),'第 '+(j%8+1)+' / 8 拍',
          '<div class="lanes">'+Array.from({length:8},(_,k)=>'<div class="'+(j%8===k?'active':'')+'">'+(k+1)+'</div>').join('')+'</div>',
          '本拍讀取 '+h((addr&~3)>>>0)+'。選取像素使用'+(halves?'高 16 位元。':'低 16 位元。')),
        [['突發起始位址',h((addr&~31)>>>0)],['AR 握手','C '+fmt(burst.ar)],['本幀突發序號',fmt((i>>4)+1)+' / 4,800'],['FIFO 寫入槽位',j%120]])
      break
    case 6:
      show('07 / FIFO → LCD',lcd.t,'輸出像素 '+xy,
        '顯示器按由左到右、由上到下的順序掃描。pixel_valid 有效時輸出 '+packed+'，這是本幀第 '+fmt(i+1)+' 個像素。',
        info('RGB565  '+packed,'<span style="display:inline-block;width:64px;height:20px;vertical-align:middle;border:1px solid #ffffff60;border-radius:5px;background:'+color+'"></span>',
          fields(p,['R · '+r+'/31','G · '+g+'/63','B · '+blue+'/31'],[5,6,5],['#ff9c96','#7ce5ab','#8ccaff'],'rgb'),
          '瀏覽器將各通道等比例展開為 8 位元，得到 '+color+'。'),
        [['FIFO 讀出槽位',j%120],['輸出前 FIFO',lcd.count+' / 120'],['DMA 讀回至輸出',fmt(lcd.t-b.t)+' 拍'],['RAM 寫入至輸出',((lcd.t-q.b)/100000).toFixed(4)+' ms']])
  }
}
function pause(){
  halt()
  stopMap()
  clearInterval(timer)
  timer=0
  $('play').textContent='▶ 播放'
}
function stopFrame(){
  if(!animation) return
  cancelAnimationFrame(animation)
  animation=0
  complete()
  $('target').hidden=false
  $('replay').textContent='▶ 重播整幀繪圖與掃描'
}
function jump(s,point=selected){
  pause()
  stopFrame()
  if(point!==selected){
    const n=owners[point]
    offset=unitMode?stores[unitTargets[unitMode]][n]-stores.fetch[n]:0
    eventNo=0
    focusNode=''
  }
  selected=point
  if(isolated) complete()
  stage=s
  render()
}
function replay(){
  if(animation) return stopFrame()
  pause()
  isolated=false
  complete()
  $('target').hidden=true
  const start=performance.now()
  let writing=true,done=0
  screen.data.fill(0)
  function draw(now){
    const elapsed=Math.max(0,now-start)
    if(elapsed>=5000 && writing){
      while(done<stores.addr.length) mapStore(done++,put)
      writing=false
      done=0
      screen.data.fill(0)
    }
    const size=writing?stores.addr.length:N
    const fraction=writing?elapsed/4600:(elapsed-5000)/3200
    const end=Math.min(size,Math.floor(size*fraction))
    while(done<end){
      if(writing) mapStore(done,put)
      else put(done,pixel(done))
      done++
    }
    ctx.putImageData(screen,0,0)
    $('replay').textContent='■ '+(writing?'CPU 繪圖':'LCD 掃描')+'　'+Math.floor(100*done/size)+'%'
    if(!writing && done===N) stopFrame()
    else animation=requestAnimationFrame(draw)
  }
  animation=requestAnimationFrame(draw)
}
async function init(){
  const bytes=Uint8Array.from(atob($('record').textContent),c=>c.charCodeAt(0))
  const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
  record=await new Response(stream).json()
  stores=record.stores
  for(const cols of [stores,record.beats,record.bursts,record.pixels]){
    for(const values of Object.values(cols)){
      for(let i=1;i<values.length;i++) values[i]+=values[i-1]
    }
  }
  const frame=new Uint16Array(N)
  for(let n=0;n<stores.addr.length;n++){
    mapStore(n,(i,v)=>{owners[i]=n;hits[i]++;frame[i]=v})
  }
  for(let i=0;i<N;i++){
    if(owners[i]<0 || frame[i]!==pixel(i)) throw Error('影格資料不一致')
  }
  $('hash').textContent=record.sha256
  $('crc').textContent=record.crc
  samples.forEach(([name,x,y])=>{
    const i=y*W+x, q=row(stores,owners[i]), button=document.createElement('button')
    button.className='sample'
    button.innerHTML='<span class="dot" style="background:rgb('+rgb(pixel(i)).join(',')+')"></span>'+name+
      '<strong>'+decode(q.insn).mnemonic+' '+hex(q.insn)+'</strong>'
    button.onclick=()=>jump(0,i)
    $('samples').append(button)
  })
  names.forEach((name,k)=>{
    const button=document.createElement('button')
    button.className='step'
    button.innerHTML='<b>0'+(k+1)+'</b>'+name
    button.onclick=()=>jump(k)
    $('steps').append(button)
  })
  $('lcd').onclick=e=>{
    const r=$('lcd').getBoundingClientRect()
    const x=Math.min(W-1,Math.max(0,Math.floor((e.clientX-r.left)*W/r.width)))
    const y=Math.min(H-1,Math.max(0,Math.floor((e.clientY-r.top)*H/r.height)))
    jump(stage,y*W+x)
  }
  $('lcd').onkeydown=e=>{
    const x=selected%W, y=Math.floor(selected/W)
    const keys={ArrowLeft:x?-1:0,ArrowRight:x<W-1?1:0,ArrowUp:y?-W:0,ArrowDown:y<H-1?W:0}
    if(e.key in keys){
      e.preventDefault()
      jump(stage,selected+keys[e.key])
    }
  }
  $('play').onclick=()=>{
    if(timer) return pause()
    stopFrame()
    if(stage===6) jump(0)
    $('play').textContent='Ⅱ 暫停'
    timer=setInterval(()=>{
      stage++
      render()
      if(stage===6) pause()
    },3300)
  }
  $('prev').onclick=()=>jump(stage-1)
  $('next').onclick=()=>jump((stage+1)%7)
  $('isolate').onclick=()=>{
    pause()
    stopFrame()
    isolated=!isolated
    complete()
  }
  $('replay').onclick=replay
  setupCore()
  setupUnits()
  complete()
  render()
  $('loading').hidden=true
  $('viewer').hidden=false
  setupMap()
  showArchitecture()
}

// A store is identified by the selected pixel's final writer, not just its PC.
const events=[
  ['取指','fetch'],['取回','fill'],['解碼改名','alloc'],['發射','issue'],
  ['算位址','agu'],['送寫入','req'],['退休','retire']
]
let coreMode=true, offset=0, playing=0
function halt(){
  clearInterval(playing)
  playing=0
  $('runCpu').textContent='▶ 播放'
}
function seek(delta){
  pause()
  stopFrame()
  offset=delta
  drawCore()
}
function selectView(core,unit=''){
  unitTabs(unit)
  pause()
  stopFrame()
  mapMode=false
  $('mapPanel').hidden=true
  $('mapTab').setAttribute('aria-pressed',false)
  coreMode=core
  $('coreTab').setAttribute('aria-pressed',core&&!unit)
  $('displayTab').setAttribute('aria-pressed',!core)
  $('core').hidden=!core
  $('outputView').hidden=core
  render()
}
function setupCore(){
  $('coreTab').onclick=()=>selectView(true)
  $('displayTab').onclick=()=>selectView(false)
  events.forEach(([label,key])=>{
    const button=document.createElement('button')
    button.className='cpuStep'
    button.onclick=()=>{
      const n=owners[selected]
      seek(stores[key][n]-stores.fetch[n])
    }
    button.textContent=label
    $('cpuSteps').append(button)
  })
  $('cycle').oninput=e=>seek(Number(e.target.value))
  $('back').onclick=()=>seek(offset-1)
  $('ahead').onclick=()=>{
    if(offset===Number($('cycle').max)){
      stage=4
      selectView(false)
    }else seek(offset+1)
  }
  $('runCpu').onclick=()=>{
    if(playing) return halt()
    stopFrame()
    if(offset===Number($('cycle').max)) seek(0)
    $('runCpu').textContent='Ⅱ 暫停'
    playing=setInterval(()=>{
      offset++
      drawCore()
      if(offset===Number($('cycle').max)) halt()
    },520)
  }
}
function renderOrder(q,t,older){
  const items=older.concat([[q.retire-q.alloc,0,q.pc,1]])
  const head=items.findIndex(([end])=>q.alloc+end>=t)
  const count=items.length-1-head
  const active=t>=q.alloc && (t>=q.head || count>0)
  const [end,delta,pc,store]=items[head]
  const tag=(delta+q.tag)&65535
  $('queueNote').textContent=t<q.alloc?'派發時將排在 '+older.length+' 條指令之後':
    count?'前方還有 '+count+' 條':t===q.retire?'本拍退休':'已無先行指令'
  const focus=$('slots').contains(document.activeElement)?document.activeElement.dataset.order:null
  const buttons=items.map(([until,d,addr],k)=>{
    const btn=document.createElement('button')
    const id=(q.tag+d)&65535, mine=k===older.length
    btn.className=mine?'mine':k<head?'past':''
    btn.dataset.order=k
    btn.setAttribute('aria-current',k===head&&active)
    btn.setAttribute('aria-label','槽 '+(id&15)+'，PC '+h(addr)+'，跳至退休週期 '+(q.alloc+until))
    btn.textContent=(mine?'★':'')+(id&15)
    btn.onclick=()=>seek(q.alloc+until-q.fetch)
    return btn
  })
  $('slots').replaceChildren(...buttons)
  if(focus!==null) buttons[focus]?.focus({preventScroll:true})
  $('headInfo').innerHTML=active?
    '隊首 '+(store?'store ':'')+'<code>'+h(tag,4)+' · PC '+h(pc)+'</code>　'+(t===q.alloc+end?'本拍退休':'於 C '+fmt(q.alloc+end)+' 退休'):
    '★ 為所選指令。格內是槽號，點選可跳至該指令退休。'
  return count
}
function drawCore(){
  const q=row(stores,owners[selected]), a=decode(q.insn)
  const span=q.retire-q.fetch
  offset=Math.max(0,Math.min(offset,span))
  const t=q.fetch+offset
  const older=record.older[q.history]
  const count=renderOrder(q,t,older)
  drawUnits(q,t)
  $('cpuOp').textContent=a.asm+' · '+h(q.pc)
  $('cpuTime').textContent='C '+fmt(t)
  $('elapsed').textContent='+'+offset+' / '+span+' 拍 · '+offset*10+' ns'
  $('cycle').max=span
  $('cycle').value=offset
  $('cycle').setAttribute('aria-valuetext','週期 '+t+'，距取指 '+offset+' 拍')
  $('back').disabled=offset===0
  $('ahead').textContent=t===q.retire?'接著看顯示 →':'下一拍 →'
  const bands=[
    ['前端',q.alloc-q.fetch,'blue'],
    ['派發到執行',q.agu-q.alloc,'mint'],
    ['位址到請求',q.req-q.agu,'amber'],
    ['寫入到退休',q.retire-q.req,'lilac']
  ]
  $('clockLabels').innerHTML=bands.map(([label,n,c])=>
    '<span style="--tone:var(--'+c+')">'+label+' <b>'+n+'</b> 拍</span>').join('')
  $('bands').innerHTML=bands.map(([,n,c])=>'<span style="flex:'+n+';--tone:var(--'+c+')"></span>').join('')
  Array.from($('cpuSteps').children).forEach((b,k)=>{
    const [label,key]=events[k]
    const current=t>=q[key] && (k===events.length-1||t<q[events[k+1][1]])
    b.setAttribute('aria-current',current)
    b.innerHTML='<b>+'+(q[key]-q.fetch)+'</b> '+label
  })
  const show=(title,desc,details)=>{
    $('event').textContent=title
    $('reason').textContent=desc
    $('signals').innerHTML=details.map(([key,value])=>
      '<div class="fact"><small>'+key+'</small><code>'+value+'</code></div>').join('')
  }
  const tag=h(q.tag,4)
  if(t<q.fill){
    show(t===q.fetch?'取指請求被接受':'等待快取補行',
      q.hit?'I-Cache 命中。SoC 先鎖存指令，下一拍交給前端。':
        'I-Cache 未命中。取指埠等待 32 bytes 的快取行填入，這次請求到回應相隔 '+(q.fill-q.fetch)+' 拍。',
      [['取指位址',h(q.pc)],['I-Cache',q.hit?'命中':'未命中'],['快取組 / 行內字序',(q.pc>>>5&127)+' / '+(q.pc>>>2&7)],['回應週期','C '+fmt(q.fill)]])
  }else if(t<q.alloc){
    show(t===q.fill?'指令進入前端佇列':'等候解碼與派發',
      '前端將回應與這次取指配對。指令從入列到派發相隔 '+(q.alloc-q.fill)+' 拍。若中途發生重導，舊路徑的指令就會被丟棄。',
      [['機器碼',h(q.insn)],['FIFO 槽號 / 派發前筆數',q.slot+' / '+q.iqCount],['取指到回應',(q.fill-q.fetch)+' 拍'],['派發週期','C '+fmt(q.alloc)]])
  }else if(t===q.alloc){
    show('解碼、重新命名與派發同拍完成',
      '解碼器辨識出 '+a.mnemonic+'。重新命名表把基底與資料來源對應到實體暫存器。這條指令沒有目的暫存器，派發時取得 ROB 標籤。',
      [[a.rs1+' 基底','P'+q.p1],[a.rs2+' 資料','P'+q.p2],['ROB 標籤',tag],['配置前 ROB',q.robCount+' / 16']])
  }else if(t<q.issue){
    show('已派發，尚未發射','這條指令已進入整數發射佇列。記錄顯示發射握手還沒完成，未細分仲裁和來源就緒狀態。',
      [['ROB 標籤',tag],['發射週期','C '+fmt(q.issue)],['基底','P'+q.p1],['資料','P'+q.p2]])
  }else if(t===q.issue){
    show('發射佇列交出兩個運算元','發射握手成功。這裡顯示經過旁路選擇後的值。執行單元接著用基底和位移計算寫入位址。',
      [[a.rs1+' → P'+q.p1,h(q.base)],[a.rs2+' → P'+q.p2,h(q.value)],['派發至發射',(q.issue-q.alloc)+' 拍'],['ROB 標籤',tag]])
  }else if(t<q.req){
    const at=t===q.agu
    show(at?'AGU 算出有效位址':count?'等待較早指令退休':'等待寫入請求握手',
      (at?'基底加上位移 '+a.imm+'，得到 '+h(q.addr)+'。':'')+
      (count?'前面還有 '+count+' 條指令。這筆寫入必須先等到 ROB 隊首，才能改變記憶體。':'寫入需具備有效位址、資料和隊首授權。')+
      '距請求握手還有 '+(q.req-t)+' 拍。',
      [['寫入位址',h(q.addr)],['資料',h(q.value)],['取得隊首','C '+fmt(q.head)],['寫入請求','C '+fmt(q.req)]])
  }else if(t<q.retire){
    const msg=t===q.req?'ROB 授權，LSU 送出請求':t===q.b?'記憶體回覆成功':
      t===q.aw&&t===q.w?'AXI4 同拍接受位址和資料':t===q.aw?'AXI4 接受位址':t===q.w?'AXI4 接受寫入資料':
      t>Math.max(q.aw,q.w)?'等候 B 通道回應':'等候 AXI4 握手'
    show(msg,t===q.req?'已在 ROB 隊首。儲存佇列的第 '+q.sq+' 號槽位獲得授權，資料埠同拍接受請求。':
      'AXI4 的位址與資料可以分開握手。兩者都被接受後，記憶體模型在 B 通道回覆時更新影格。',
      [['AW 位址握手','C '+fmt(q.aw)],['W 資料握手','C '+fmt(q.w)],['B 回應','C '+fmt(q.b)],['寫入遮罩',bits(q.mask,4)]])
  }else{
    show('指令退休，寫入已完成','LSU 確認寫入成功，ROB 釋放隊首。接下來，韌體還需要提交頁面，顯示控制器才會把色碼送到螢幕。',
      [['ROB 標籤',tag],['取指到退休',span+' 拍'],['寫入位址',h(q.addr)],['頁面提交','C '+fmt(record.submit.dev)]])
  }
}

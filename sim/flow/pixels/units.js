// Component views use only the two source mappings recorded at dispatch.
// No PRF-vs-forward selector, full RAT, or unrelated IQ slots were captured.
const unitTargets={rat:'issue',iq:'alloc',agu:'agu',alu:'issue'}
const unitBlocks={rat:'rat',prf:'rat',iq:'iq',rob:'iq',sq:'iq',agu:'agu'}
let unitMode='', labWriter=-1
function openUnit(name){
  const q=row(stores,owners[selected])
  offset=q[unitTargets[name]]-q.fetch
  selectView(true,name)
}
function unitTabs(name){
  unitMode=name
  $('unitTab').setAttribute('aria-pressed',!!name)
  $('units').hidden=!name
  $('cpuDetail').hidden=!!name
  $('orderPanel').hidden=!!name && name!=='iq'
  for(const k in unitTargets) $(k+'Panel').setAttribute('aria-pressed',name===k)
  $('sandboxALU').hidden=name!=='alu'
  $('liveUnit').hidden=name==='alu'
  // ALU exercises have no trace clock. The selected instruction stays visible.
  $('unitClock').hidden=name==='alu'
  $('cpuSteps').hidden=name==='alu'
  $('cpuTime').hidden=name==='alu'
}
function samePC(n,dir){
  for(let k=n+dir;k>=0&&k<stores.pc.length;k+=dir)
    if(stores.pc[k]===stores.pc[n]) return k
  return -1
}
function pathBox(label,value,state=''){
  return '<div class="'+state+'"><small>'+label+'</small><code>'+value+'</code></div>'
}
function busRow(left,middle,right,first='→',second='→'){
  const link=s=>'<i aria-hidden="true">'+s+'</i>'
  return '<div class="busRow">'+left+link(first)+middle+link(second)+right+'</div>'
}
function registerPath(n,q,t){
  const a=decode(q.insn)
  const phase=at=>t<at?'future':t===at?'now':''
  const source=(role,x,p,v)=>busRow(pathBox(role,t<q.fill?'待取回':x,phase(q.fill)),
    pathBox('RAT',t<q.alloc?'待派發':'P'+p,phase(q.alloc)),
    pathBox('旁路選擇後',t<q.issue?'待發射':h(v),phase(q.issue)))
  const snapshots=[samePC(n,-1),n,samePC(n,1)].map((k,i)=>{
    if(k<0) return ''
    return '<div class="traceRow '+(i===1?'selected':'')+'"><code>'+fmt(stores.alloc[k])+
      '</code><code>P'+stores.p1[k]+'</code><code>P'+stores.p2[k]+'</code></div>'
  }).join('')
  return source('基底',a.rs1,q.p1,q.base)+source('資料',a.rs2,q.p2,q.value)+
    '<div class="nav unitTitle"><strong>同一 PC 的派發紀錄</strong><small>前次、所選、下次</small></div>'+
    '<div class="traceRow"><small>派發週期</small><small>'+a.rs1+' 來源</small><small>'+a.rs2+' 來源</small></div>'+snapshots
}
const phaseNames=['派發至發射','執行','等候送出','請求至退休']
const tones=['blue','mint','amber','lilac']
function storeState(q,t){
  if(t<q.alloc) return '尚未派發'
  if(t===q.alloc) return '本拍派發'
  if(t<q.issue) return '等候發射'
  if(t===q.issue) return '本拍發射'
  if(t===q.agu) return '位址就緒'
  if(t<q.req) return t<q.head?'等待隊首':'等待請求'
  if(t===q.req) return '送出請求'
  if(t<q.retire) return t===q.b?'寫入回應':'等待回應'
  return t===q.retire?'本拍退休':'已退休'
}
// Draw overlapping frame stores in the selected instruction's time window.
// Intervals are half open. At the right boundary an event has just completed.
function windowStores(n,q){
  let left=n,right=n
  while(left>0 && stores.retire[left-1]>=q.fetch) left--
  while(right+1<stores.alloc.length && stores.alloc[right+1]<=q.retire) right++
  return Array.from({length:right-left+1},(_,j)=>left+j)
}
function queueChart(n,q,t){
  const pos=cycle=>100*(Math.min(q.retire,Math.max(q.fetch,cycle))-q.fetch)/(q.retire-q.fetch)
  const legend=phaseNames.map((s,j)=>'<span style="--tone:var(--'+tones[j]+')">'+s+'</span>').join('')
  const rows=windowStores(n,q).map(k=>{
    const entry=row(stores,k)
    const ends=[entry.alloc,entry.issue,entry.agu,entry.req,entry.retire]
    const parts=tones.map((tone,j)=>{
      const start=pos(ends[j]),width=pos(ends[j+1])-start
      return width>0?'<span style="background:var(--'+tone+');left:'+start+'%;width:'+width+'%"></span>':''
    })
    return '<div class="iqLine '+(k===n?'mine':'')+'"><code>'+(k===n?'★ ':'')+hex(entry.tag,4)+
      '</code><div class="iqChart">'+parts.join('')+'<b style="left:'+pos(t)+'%"></b></div><small>'+
      storeState(entry,t)+'</small></div>'
  })
  return '<div class="row unitLegend">'+legend+'</div><div class="nav"><small>ROB 標籤</small><small>所選指令取指至退休</small><small>本拍狀態</small></div>'+
    rows.join('')+'<div class="nav"><small>派發至發射 '+(q.issue-q.alloc)+' 拍</small>'+
    '<small>位址至請求 '+(q.req-q.agu)+' 拍</small></div>'
}
function addressPath(q,t){
  const a=decode(q.insn),u=record.submit
  const imm=a.imm
  const addr=(q.base+imm)>>>0
  const ready=t>=q.agu
  const live=busRow(pathBox(a.rs1+' 基底',t>=q.issue?h(q.base):'待發射'),
    pathBox('S 型位移',t>=q.fill?imm:'待取回'),
    pathBox('AGU 加法',ready?h(addr):'待執行',ready?'now':'future'),'+','=')
  return live+'<div class="opBox"><div class="nav"><strong>'+(!ready?'等待位址':addr===q.addr?'位址核對相符':'位址不符，實測值如下')+
    '</strong><code>'+(ready?h(q.addr):'C '+fmt(q.agu))+'</code></div><p>AGU 使用 '+a.rs1+
    ' 和符號延伸的立即數相加。'+a.rs2+' 提供寫入資料，走另一條路徑。</p></div>'+
    (t>=q.req?'<div class="nav"><code>WDATA '+h(q.data)+'</code><code>WSTRB '+bits(q.mask,4)+'</code></div>'+
    lanes(q.data,q.mask)+'<small>由 '+h(q.bus)+' 開始，破折號保留原 byte。</small>':
    '<small>到 C '+fmt(q.req)+'，才能從資料埠讀出實際的位元組遮罩。</small>')+
    '<div class="opBox"><div class="nav"><small>另一條指令 · 頁面提交</small><small>C '+fmt(u.agu)+'</small></div>'+
    '<code>'+h(u.base)+' + '+decode(u.insn).imm+' = '+h(u.addr)+'</code></div>'
}
function drawUnits(q,t){
  if(!unitMode) return
  const n=owners[selected]
  if(unitMode==='alu'){
    if(labWriter!==n) loadOperands()
    return
  }
  $('waitCase').hidden=unitMode!=='iq'
  const show=(title,status,body,note)=>{
    $('unitName').textContent=title
    $('unitStamp').textContent=status
    $('unitBody').innerHTML=body
    $('unitNote').textContent=note
  }
  if(unitMode==='rat'){
    show('兩個來源如何取得值',t<q.alloc?'等候派發':t<q.issue?'映射已記錄':'發射值已記錄',
      registerPath(n,q,t),'上方隨週期更新。下方比較同一條繪圖指令的不同次執行。實測值取自發射端，無法區分暫存器讀出或旁路轉送。')
  }else if(unitMode==='iq'){
    show('繪圖指令的重疊執行',storeState(q,t),queueChart(n,q,t),
      '依派發、發射與退休事件重建。只列時間窗內的影格寫入，白線為本拍。未擷取全部發射槽與仲裁原因。')
  }else{
    show('位址與資料分流',t>=q.agu?'AGU 實測與算式比對':'等待 AGU',addressPath(q,t),
      '上方跟隨所選像素，下方用另一筆實測的非零位移作對照。')
  }
}

// Educational integer ALU. The per-bit carry explanation uses a logical
// full-adder recurrence, independent of the netlist implementation.
function computeALU(a,b,op,bit){
  const sub=op==='SUB', arithmetic=sub||op==='ADD'
  const right=sub?~b>>>0:b
  let carry=Number(sub),cin=0,cout=0,result=0
  for(let i=0;i<32;i++){
    const x=a>>>i&1,y=right>>>i&1
    if(i===bit) cin=carry
    const z=arithmetic?x^y^carry:op==='AND'?x&y:op==='OR'?x|y:x^y
    carry=arithmetic?((x&y)|((x^y)&carry)):0
    if(i===bit) cout=carry
    result|=z<<i
  }
  return {result:result>>>0,cin,cout,right,arithmetic}
}
function updateALU(){
  const read=id=>{
    const raw=$(id).value.trim()
    const ok=/^(?:0x)?[a-f0-9]{1,8}$/i.test(raw)
    $(id).setAttribute('aria-invalid',!ok)
    return ok?parseInt(raw,16):null
  }
  const a=read('aluA'),b=read('aluB'),bit=Number($('bitIndex').value),op=$('aluOp').value
  $('bitNo').textContent='bit '+bit
  if(a===null||b===null){
    $('aluResult').textContent=''
    $('sliceInfo').textContent='請輸入 1 至 8 位十六進位數字，可加 0x。'
    return
  }
  const {result,cin,cout,right,arithmetic}=computeALU(a,b,op,bit)
  const binary=bits(result,32).match(/.{4}/g).map((group,i)=>{
    const v=[...group].map((digit,j)=>31-4*i-j===bit?'<mark>'+digit+'</mark>':digit)
    return '<code>'+v.join('')+'</code>'
  }).join('')
  const choices=[[op==='SUB'?'加減器 SUB':'加減器 ADD',arithmetic?result:(a+b)>>>0],['AND',a&b],['OR',a|b],['XOR',a^b]]
  const mux=choices.map(([label,word],i)=>{
    const active=arithmetic?i===0:label===op
    return pathBox((active?'✓ ':'')+label,h(word>>>0),active?'now':'future')
  }).join('')
  $('aluResult').innerHTML='<small>結果選擇器 MUX · 亮色為選中的輸入</small><div class="muxGrid">'+mux+'</div><div class="nav"><strong>'+h(result)+'</strong><small>低 32 位元 · bit 31 到 bit 0</small></div><div class="wordBits">'+binary+'</div>'
  const values=[['A',a>>>bit&1],[op==='SUB'?'~B':'B',right>>>bit&1],['進位入',arithmetic?cin:'—'],['輸出',result>>>bit&1],['進位出',arithmetic?cout:'—']]
  const explanation=op==='SUB'?'以 A + ~B + 1 計算，最低位進位入為 1。':op==='ADD'?
    '從最低位開始，A、B 和進位入三者相加，低位是輸出，高位傳給下一位。':
    '直接對 A 和 B 的同一個位元做 '+op+'，不使用進位。'
  $('sliceInfo').innerHTML='<div class="sliceGrid">'+values.map(([k,v])=>'<div class="sliceCell"><small>'+k+'</small><code>'+v+'</code></div>').join('')+
    '</div><p>'+explanation+' 這是邏輯試算，未量測內部閘級訊號。</p>'
}
function loadOperands(){
  labWriter=owners[selected]
  $('aluA').value=h(stores.base[labWriter])
  $('aluB').value=h(stores.value[labWriter])
  updateALU()
}
function setupUnits(){
  $('unitTab').onclick=()=>openUnit('rat')
  for(const name in unitTargets) $(name+'Panel').onclick=()=>openUnit(name)
  $('openUnit').onclick=()=>openUnit(unitBlocks[focusNode])
  $('waitCase').onclick=()=>{
    jump(0,253*W+73)
    openUnit('iq')
    seek(stores.alloc[owners[selected]]-stores.fetch[owners[selected]]+1)
  }
  $('loadValues').onclick=loadOperands
  $('carryExample').onclick=()=>{
    $('aluOp').value='ADD'
    $('aluA').value='0x0000000F'
    $('aluB').value='0x00000001'
    $('bitIndex').value=4
    updateALU()
  }
  for(const id of ['aluA','aluB','aluOp','bitIndex']) $(id).oninput=updateALU
}

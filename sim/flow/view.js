'use strict'
const $ = id => document.getElementById(id)
const d = JSON.parse($('trace').textContent)
const hex = (n,w=8) => n.toString(16).toUpperCase().padStart(w,'0')
const h = n => '0x'+hex(n)
const num = n => n.toLocaleString('en-US')
const esc = text => String(text).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const tabs = [...document.querySelectorAll('.tabs button')]
const colors = ['var(--blue)','var(--mint)','var(--violet)','var(--gold)']
const origin = d.lanes[0].key[0]
let mode=0, byte=0, index=0, timer=0, stages=[], labels=[]
$('hash').textContent = d.image
function add(name, sub, cycle, title, desc, facts, instruction=null) {
  stages.push({name,sub,cycle,title,desc,facts,instruction})
}
function overview(l,v) {
  labels=[['Linux','HOST',0],['A · 輸入','SOC A',1],['A · 傳送','SOC A',1],['B · 接收','SOC B',2],['回覆','B → A',3]]
  const pk=d.packets, data=pk.A, ack=pk.B
  const crc=p=>p.wire.split(' ').slice(-5,-1).reverse().join('')
  const line='41 20 E4 BD A0 0A'
  add('Bash','printf',null,'在終端送出「你」','主機上的 Bash 執行 printf。字母 A 指定發送端，空白分隔裝置名稱與文字，最後的換行代表送出。',[
    ['主機系統呼叫','write(1, …, '+d.host[0][2]+')'],['寫入結果',d.host[0][3]+' bytes'],['完整輸入',line],['追蹤中的位元組',v]])
  add('管線','pipe',null,'Linux 把資料交給模擬器','核心管理的管線連接兩個程序。左端寫入標準輸出，右端從標準輸入取走同一串資料。strace 核對了兩端的管線識別碼。',[
    ['系統呼叫','read(0, …, '+d.host[1][2]+')'],['讀取結果',d.host[1][3]+' bytes'],['管線資料',line]])
  add('模擬器','pair --chat',null,'將命令拆成按鍵事件','模擬器移除「A 」前綴，把三個 UTF-8 位元組和換行依序送入 A 的按鍵接腳。從下一個事件起使用 RTL 模擬週期。',[
    ['主機程式','pair.cpp · Board::type'],['目標','SoC A'],['按鍵序列','E4 BD A0 0A'],['目前位元組',v]])
  add('輸入佇列','INPUT',l.key[0],'按鍵送入 FIFO','模擬器把鍵碼和按下旗標寫入佇列。當 FIFO 非空且中斷已啟用時，控制器向核心提出機器模式外部中斷。',[
    ['key_valid / key_down','1 / 1'],['key_code',v],['入列前筆數',l.key[2]+' / 16'],['來源','INPUT → MEIP']])
  add('中斷入口','mtvec',d.trap[0],'CPU 保存返回位置','CPU 回應這批輸入的第一個中斷前，先等已派發的指令完成。核心保存下一條尚未派發的指令位址，重導到韌體的 trap_entry。',[
    ['mcause',h(d.trap[1])],['mepc',h(d.trap[2])],['mtvec',h(d.trap[3])],['程式','start.S · trap_entry']])
  add('指令快取','I-cache',d.burst[0],'從外部 RAM 補入指令','處理中斷期間，A 的指令快取未命中。觀測到 AXI4 接受同一條快取線的讀取要求。這筆流量用來取指，文字仍在輸入佇列。',[
    ['未命中週期',num(d.miss[0])],['取指位址',h(d.miss[1])],['ARADDR',h(d.burst[1])],['ARLEN',d.burst[2]+' · 8 × 4 bytes']])
  add('讀取鍵碼','INPUT.HEAD',l.head.r,'前景程式讀出事件','中斷處理程式先通知前景程式。bsp_key 讀到含有效位元、按下類型和鍵碼的整字，隨後另寫 INPUT.ACK 出列。',[
    ['裝置位址',h(l.head.addr)],['RDATA',h(l.head.value)],['低 8 位元',v]],l.head)
  add('儲存草稿','SRAM',l.draft.retire,'將文字寫入片上 SRAM','鍵盤處理程式透過單一 byte 寫入指令，把選取的鍵碼存進 draft 陣列。前景程式讀到換行後才會送出草稿。',[
    ['陣列位置','draft['+byte+']'],['有效位址',h(l.draft.addr)],['資料',v]],l.draft)
  add('組成訊息','transport_send',d.send,'韌體建立待確認訊息','收到換行後，transport_send 開始執行。訊息使用獨立序號，韌體在收到對端確認前保留內容，必要時可用原序號重送。',[
    ['首指令退休','transport_send'],['工作階段 / 序號','1 / 1'],['內文長度','3 bytes']])
  add('封包編碼','CRC-32',d.crcA,'將內容與標頭一起計算 CRC','A 開始執行 crc32。下方封包取自鏈路實測，抽取程式也獨立重算並核對 CRC。前後的 C0 用於標示封包邊界。',[
    ['首指令退休','crc32'],['CRC-32','0x'+crc(data)],['封包長度',data.tx.length+' bytes'],['選取的內文',v]])
  add('周邊寫入','COMM.TX',l.write.dev,'CPU 將 '+v+' 寫進通訊周邊','韌體對 COMM.TX 執行整字寫入。AXI4-Lite 從端已接受位址和資料，這一拍把低 8 位元放進 TX FIFO。點下方按鈕可追到指令內部。',[
    ['目標位址',h(l.write.addr)],['WDATA',h(l.write.value)],['入列前筆數',l.write.countBefore+' / 16']],l.write)
  add('傳送握手','TX → LINK',l.sent[0],'A 送出 '+v,'TX 有資料而且鏈路可接收，兩個條件在同一拍成立。模擬鏈路收下這個位元組，A 釋放一格 FIFO。',[
    ['valid / ready','1 / 1'],['link_tx_data',v],['封包位置',byte+12+' / '+data.tx.length],['出列前筆數',l.sent[2]+' / 16']])
  add('接收入列','LINK → RX',l.got[0],'B 的硬體收到 '+v,'位元組已進入接收端的 FIFO。前面的資料仍要依序處理，CPU 稍後才會讀到這個 byte。',[
    ['link_rx_data',v],['入列前筆數',l.got[2]+' / 16'],['鏈路耗時',l.got[0]-l.sent[0]+' 拍'],['到 R 通道回傳',l.read.r-l.got[0]+' 拍']])
  add('讀取隊首','RX_HEAD',l.read.r,'CPU 透過讀取通道取得 '+v,'B 執行 lw 讀取 COMM.RX_HEAD。最高位元 1 表示資料有效，低 8 位元是文字內容。這個讀取動作會保留隊首。',[
    ['裝置位址',h(l.read.addr)],['RDATA',h(l.read.value)],['入列至 R 通道回傳',(l.read.r-l.got[0])*10+' ns']],l.read)
  add('釋放一格','RX_ACK',l.pop.dev,'韌體確認取走一個位元組','B 寫入 1，讓本機接收佇列移除一筆。封包完整性尚待驗證，對端仍在等待整則訊息的 ACK。',[
    ['位址',h(l.pop.addr)],['寫入值',h(l.pop.value)]],l.pop)
  add('封包驗證','CRC-32',d.crcB,'B 開始驗證整個封包','接收端收齊封包，依序檢查長度、工作階段、CRC 和序號。通過後，應用程式才能取走「你」。',[
    ['首指令退休','crc32'],['封包 CRC','0x'+crc(data)],['內文','E4 BD A0']])
  add('輸出文字','UART',l.output,'B 的韌體輸出收件內容','B 逐 byte 寫入診斷 UART，主機核對整行，再把 UTF-8 原始資料寫到終端。這裡觀察的是選取位元組離開 UART 的時點。',[
    ['UART 資料',v],['完整收件','你'],['首鍵至輸出',num(l.output-origin)+' 拍']],l.uart)
  add('回傳確認','ACK · TX',ack.tx[0][0],'B 傳回 ACK','B 為這則訊息建立沒有內文的確認封包。這一拍送出起始分隔符。',[
    ['方向','B → A'],['長度',ack.tx.length+' bytes'],['序號',1]])
  add('確認抵達','ACK · RX',ack.rx.at(-1)[0],'A 收齊確認封包','最後一個分隔符進入 A 的接收佇列。韌體仍需讀完並驗證這份 ACK。',[
    ['link_rx_data','0xC0'],['封包 CRC','0x'+crc(ack)],['序號',1]])
  add('確認送達','UART · A',d.ack,'A 確認訊息已送達','A 的韌體以 UART 字元 A 回報確認。總時間從第一個按鍵進入 SoC 開始，包含編碼、兩端處理和回程，不含主機 Bash 執行時間。',[
    ['UART 資料','0x41 · A'],['模擬時間',((d.ack-origin)/100).toFixed(2)+' µs'],['總週期',num(d.ack-origin)]])
}
function micro(q,v,write) {
  const name=write?'A':'B', color=write?1:2
  labels=[['CPU '+name,'CORE',color],['資料埠','LSU',color],['完成','RETIRE',color]]
  const tag=hex(q.tag,4)
  add('重新命名','ROB',q.alloc,'配置重排序緩衝區','指令派發時取得一個 ROB 標籤。標籤的高 12 位是序號，低 4 位是槽位。後面各階段都以同一顆核心、這次配置與退休區間為準。',[
    ['ROB tag','0x'+tag],['序號 / 槽位',(q.tag>>4)+' / '+(q.tag&15)],['配置前佔用',q.count+' / 16']],q)
  add('發射','Issue',q.issue,'讀取執行所需的運算元','整數發射佇列選中這條指令。實體暫存器編號來自重新命名，列出的值為旁路選擇後的實際運算元。',[
    ['基底 · P'+q.phys[0],h(q.base)],write?['資料 · P'+q.phys[1],h(q.value)]:['目的暫存器','x'+(q.insn>>7&31)],['ROB tag','0x'+tag]],q)
  add('計算位址','AGU',q.agu,'位址產生單元算出 MMIO 位址','基底加上指令的位移量，得到周邊位址。這個區域會繞過 D-Cache，並等候 ROB 隊首授權。',[
    ['基底',h(q.base)],['位移',q.addr-q.base],['有效位址',h(q.addr)]],q)
  add('隊首授權','LSU',q.req,'LSU 將請求交給橋接器','資料埠 valid 和 ready 同時有效。這筆存取已由 ROB 隊首授權，橋接器鎖存請求後，用 AXI4-Lite 完成交易。',[
    ['隊首標籤','0x'+tag],['dmem_req_addr',h(q.addr)],['dmem_req_wen',write?1:0]],q)
  if(write){
    add('寫入握手','AW + W',q.aw,'位址與資料同拍被接受','這次 AW 與 W 通道恰好同拍握手，兩個通道各自有獨立的 valid 和 ready。四個 byte lane 全數啟用。',[
      ['AWADDR',h(q.addr)],['WDATA',h(q.value)],['WSTRB','1111']],q)
    add('放入佇列','TX FIFO',q.dev,'將資料推入傳送佇列','從端解碼及權限檢查通過，dev_commit 讓 TX FIFO 接受低 8 位元。',[
      ['dev_commit','1'],['dev_wdata[7:0]',v],['原有筆數',q.countBefore]],q)
    add('寫入回應','B channel',q.b,'AXI4-Lite 回報成功','橋接器收到從端 B 通道的 OKAY。此處的 B 是寫入回應通道名稱，仍在裝置 A 內部。',[
      ['BVALID / BREADY','1 / 1'],['BRESP','00 · OKAY']],q)
  }else{
    add('位址握手','AR',q.ar,'橋接器送出讀取位址','ARVALID 與 ARREADY 同拍有效。從端接受讀取位址，選出接收 FIFO。',[
      ['ARADDR',h(q.addr)],['ARVALID / ARREADY','1 / 1']],q)
    add('讀取隊首','RX FIFO',q.dev,'同一拍取得 FIFO 隊首','從端鎖存有效旗標和隊首 byte，FIFO 狀態保持不變。此動作與 AR 握手在同一拍發生。',[
      ['佇列筆數',q.countBefore],['選取的 byte',v]],q)
    add('讀取回應','R channel',q.r,'從端送回讀取結果','橋接器在 R 通道讀取資料和狀態，下一拍可交回 CPU。',[
      ['RDATA',h(q.value)],['RRESP','00 · OKAY']],q)
  }
  add('回到核心','Response',q.rsp,'橋接器回覆 LSU','橋接器完成這筆請求。'+(write?'成功的回應允許 store 退休。':'有效位元和接收資料一併送進核心。'),[
    ['rsp_valid / ready','1 / 1'],['rsp_error',0]],q)
  add('指令退休','Commit',q.retire,'ROB 完成這條指令',write?'這條寫入已完成。對端的收件確認須由韌體另外處理。':'這條讀取在退休時帶有完整結果。韌體接著寫入 RX_ACK 才釋放這個位置。',[
    ['ROB tag','0x'+tag],['派發至退休',q.retire-q.alloc+' 拍'],write?['資料',v]:['x'+(q.insn>>7&31),h(q.value)]],q)
}
function decode(q) {
  const names=mode===1?['imm ↑','rs2','rs1','funct3','imm ↓','opcode']:['imm','rs1','funct3','rd','opcode']
  const widths=mode===1?[7,5,5,3,5,7]:[12,5,3,5,7]
  let pos=0
  const bits=q.insn.toString(2).padStart(32,'0')
  return '<div><div class="microInfo"><code>'+esc(q.asm)+' · '+h(q.insn)+'</code><small class="mono">ROB '+hex(q.tag,4)+' · '+(q.retire-q.alloc)+' 拍</small></div><div class="bits">'+widths.map((width,i)=>{
    const value=bits.slice(pos,pos+=width)
    return '<div style="--tone:'+colors[i%4]+';flex:'+width+'"><small>'+names[i]+'</small>'+value+'</div>'
  }).join('')+'</div></div>'
}
function wire(back) {
  const p=back?d.packets.B:d.packets.A
  const words=p.wire.split(' ')
  $('direction').textContent=(back?'ACK · B → A':'DATA · A → B')+' · '+words.length+' bytes'
  const groups=[['起始',1],['類型',1],['工作階段',4],['序號',4],['長度',1],['UTF-8',back?0:3],['CRC-32',4],['結尾',1]]
  $('packet').innerHTML = groups.filter(g=>g[1]).map(([name,n],i)=>{
    const data=words.splice(0,n).map((w,k)=>name==='UTF-8'&&byte===k?'<mark>'+w+'</mark>':w)
    return '<div class="field" style="--tone:'+colors[name==='UTF-8'?3:name==='CRC-32'?2:i%2]+'"><small>'+name+'</small><code>'+data.join(' ')+'</code></div>'
  }).join('')
}
function fifo(t,selected) {
  const side=mode===1||(!mode && index<=11)?'A':'B'
  const queue=d.queues[side].filter(([c])=>c<=t).at(-1)?.[1] || []
  const cells=Array.from({length:16},(_,i)=>{
    const n=queue[i]
    return '<span'+(selected===n?' class="selected"':'')+'>'+(n===undefined?'·':hex(n,2))+'</span>'
  })
  return '<div class="between"><small>'+side+(side==='A'?' TX':' RX')+' FIFO · 此拍後，隊首在左</small><code>'+queue.length+' / 16</code></div><div class="fifo">'+cells.join('')+'</div>'
}
function render(focus=false) {
  const l=d.lanes[byte], v='0x'+hex(l.byte,2), q=mode===1?l.write:l.read
  stages=[]
  if (mode) micro(q,v,mode===1)
  else overview(l,v)
  const cols=mode?3:4, s=stages[index], row=Math.floor(index/cols)
  tabs.forEach((t,i)=>t.setAttribute('aria-pressed',mode===i))
  document.querySelectorAll('#bytes button').forEach((t,i)=>t.setAttribute('aria-pressed',i===byte))
  $('seek').max=stages.length-1
  $('seek').value=index
  $('prev').disabled=index===0
  $('next').disabled=index===stages.length-1
  $('step').textContent=String(index+1).padStart(2,'0')+' / '+stages.length
  $('map').className=mode?'micro':''
  $('map').innerHTML=labels.map(([name,short,color],r)=>{
    const reverse=r%2
    const cards=stages.slice(r*cols,(r+1)*cols).map((item,c)=>{
      const k=r*cols+c
      const svg=k===stages.length-1?'':'<svg aria-hidden="true" class="arrow '+(c===cols-1?'down':'')+'" viewBox="0 0 25 12" preserveAspectRatio="none"><path d="M0 6H23M18 2L23 6 18 10" fill="none" stroke="currentColor" stroke-width="1.5"/><circle cx="3" cy="6" r="3"/></svg>'
      return '<button data-id="'+k+'" aria-current="'+(k===index)+'" class="node '+(k<index?'done':'')+'" style="grid-column:'+(reverse?cols-c:c+1)+';grid-row:1"><span class="index">'+String(k+1).padStart(2,'0')+'</span>'+item.name+'<span class="sub">'+item.sub+'</span>'+svg+'</button>'
    })
    return '<div class="lane" style="--tone:'+colors[color]+'"><div class="lane-name">'+name+'<small>'+short+'</small></div><div class="track '+(reverse?'reverse':'')+'">'+cards.join('')+'</div></div>'
  }).join('')+(mode?decode(q):'')
  if(focus) $('map').querySelector('[aria-current=true]').focus({preventScroll:true})
  const t=s.cycle, inst=s.instruction
  const info=inst?'<div class="snippet"><small>'+esc(inst.src[0])+' · L'+inst.src[1]+'</small><code>'+esc(inst.src[2])+'</code><div class="mono">'+h(inst.pc)+' · '+esc(inst.asm)+'</div></div>':''
  const snapshot=mode || (index>=10 && index<=14) ? fifo(t,l.byte) : ''
  const facts=[...s.facts]
  if(t!==null) facts.push([mode?'距派發':'距首個按鍵',num(t-(mode?q.alloc:origin))+' 拍'])
  const btn=mode?'回到全系統 ↗':index===10?'拆解寫入指令 →':index===13?'拆解讀取指令 →':''
  $('detail').style.setProperty('--tone',colors[labels[row][2]])
  $('detail').innerHTML='<div class="between"><span id="location">'+labels[row][0]+' ／ '+s.name+'</span><span class="meter">'+(t===null?'HOST':'C '+num(t))+'</span></div><h2>'+s.title+'</h2><p>'+s.desc+'</p><div id="facts">'+facts.map(([a,b])=>'<div class="fact"><span>'+a+'</span><b>'+b+'</b></div>').join('')+'</div>'+snapshot+info+(btn?'<button class="outline">'+btn+'</button>':'')
  if(btn) $('detail').querySelector('button').onclick=()=>mode?jump(0,mode===1?10:13):jump(index===10?1:2,0)
  wire(!mode && index>=17)
}
function pause(){
  clearInterval(timer);timer=0
  $('play').textContent='▶ 播放'
  document.body.classList.remove('playing')
}
function jump(m,k,focus=false){
  pause()
  mode=m; index=k
  render(focus)
}
d.lanes.forEach((l,i)=>{
  const b=document.createElement('button')
  b.textContent=hex(l.byte,2)
  b.onclick=()=>{byte=i;jump(mode,index)}
  $('bytes').append(b)
})
tabs.forEach((btn,i)=>btn.onclick=()=>jump(i,0))
$('map').onclick=e=>{
  const b=e.target.closest('button')
  if(b) jump(mode,Number(b.dataset.id),true)
}
$('prev').onclick=()=>jump(mode,index-1)
$('next').onclick=()=>jump(mode,index+1)
$('seek').oninput=e=>jump(mode,Number(e.target.value))
$('play').onclick=()=>{
  if(timer) return pause()
  if(index===stages.length-1) jump(mode,0)
  document.body.classList.add('playing')
  $('play').textContent='Ⅱ 暫停'
  timer=setInterval(()=>{
    index++
    render()
    if(index===stages.length-1) pause()
  },2900)
}
document.addEventListener('keydown',e=>{
  if(e.target.matches('input')||e.altKey||e.metaKey||e.ctrlKey) return
  if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
    e.preventDefault()
    jump(mode,Math.min(stages.length-1,Math.max(0,index+(e.key==='ArrowLeft'?-1:1))),e.target.closest('#map'))
  }
})
render()

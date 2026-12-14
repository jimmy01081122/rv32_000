import {CounterMachine} from './machine.js'
import {handset} from './device.js'

const $ = id => document.getElementById(id)
const lcd=$('lcd'), ctx=lcd.getContext('2d'), screen=ctx.createImageData(240,320)
const bytes = str => Uint8Array.from(atob(str), c=>c.charCodeAt(0))
const binary=bytes(FIRMWARE)
const captures=CAPTURE.map(str=>{
  const packed=bytes(str), raw=new Uint8Array(153600)
  let k=0
  for(let i=0;i<packed.length;i+=3)
    for(let j=0;j<packed[i];j++){raw[k++]=packed[i+1];raw[k++]=packed[i+2]}
  if(k!==raw.length)throw Error('Invalid capture')
  return raw
})
const table=Uint32Array.from({length:256},(_,i)=>{
  for(let k=0;k<8;k++) i=i&1 ? (i>>>1)^0xedb88320 : i>>>1
  return i
})
let mode, machine, paused, hardware, last, frames, serial, timer, session, generation=0
const keys=[...document.querySelectorAll('.keys button')]
function report(msg) {
  $('error').hidden=!msg
  $('error').textContent=msg
}
function log(text,tag){
  const line=document.createElement('li')
  const num=document.createElement('span'),source=document.createElement('small')
  num.textContent='#'+String(++serial).padStart(3,'0')
  source.textContent=tag
  line.append(num,text,source)
  $('log').prepend(line)
  if($('log').children.length>3)$('log').lastChild.remove()
}
function transfer(rgb) {
  last=rgb.slice()
  let crc=-1
  for(let i=0,j=0;i<rgb.length;i+=2){
    const w=rgb[i]|rgb[i+1]<<8,r=w>>>11,g=w>>>5&63,b=w&31
    screen.data[j++]=r<<3|r>>2
    screen.data[j++]=g<<2|g>>4
    screen.data[j++]=b<<3|b>>2
    screen.data[j++]=255
    crc=(crc>>>8)^table[(crc^rgb[i])&255]
    crc=(crc>>>8)^table[(crc^rgb[i+1])&255]
  }
  ctx.putImageData(screen,0,0)
  hardware?.lcd()
  $('frames').textContent=String(++frames)
  $('crc').textContent=((~crc)>>>0).toString(16).toUpperCase().padStart(8,'0')
  $('save').disabled=false
}
const eventNames=['','加一','減一','歸零']
function queue(){ $('queue').textContent=mode==='fast'?'FIFO  '+machine.queue.length+' / 16':'' }
function run(){
  if(mode!=='fast'||paused)return
  const f=machine.frames
  machine.run()
  if(machine.frames!==f) {
    transfer(machine.pixels())
    log('影格已提交','PAGE '+machine.page)
  }
  queue()
}
function replay(){
  if(paused)return
  if(frames===captures.length){
    setPaused(true)
    $('status').textContent='重播完成'
    return
  }
  transfer(captures[frames])
  log(['開機畫面','加一','加一','減一','歸零'][frames-1],'DMA 0'+frames)
}
async function command(cmd, token=session){
  const resp=await fetch('/api/'+cmd,{method:'POST',headers:{'X-RV32-Session':token||'new'}})
  if(!resp.ok)throw Error('RTL 連線已結束，請重新啟動')
  return resp
}
let pending=Promise.resolve()
function send(cmd){
  const g=generation, token=session
  pending=pending.then(()=>g===generation && command(cmd,token)).catch(e=>{
    if(g===generation)report(e.message)
  })
}
async function poll(g) {
  try {
    const resp=await command('start')
    if(g!==generation)return
    const token=await resp.text()
    if(g!==generation)return
    session=token
    $('pause').disabled=false
    keys.forEach(b=>b.disabled=false)
    while(g===generation){
      const r=await command('frame?after='+frames)
      if(g!==generation)return
      if(r.status===200){
        const data=new Uint8Array(await r.arrayBuffer())
        if(g!==generation)return
        if(data.length!==153600)throw Error('影格長度錯誤')
        transfer(data)
        log('收到完整影格','RTL DMA')
      }
      await new Promise(done=>setTimeout(done,650))
    }
  }catch(e){
    if(g===generation){
      session=null
      $('pause').disabled=true
      keys.forEach(b=>b.disabled=true)
      $('status').textContent='連線中斷'
      report(e.message)
    }
  }
}
function key(code){
  if(mode==='replay'||(mode==='live'&&!session))return
  if(mode==='fast'&&!machine.key(code)){report('輸入佇列已滿，這次按鍵未送出。繼續執行後可再試。');return}
  if(mode==='live')send('key/'+code)
  hardware?.press(code)
  const b=keys.find(button=>Number(button.dataset.code)===code)
  b.classList.add('pushed')
  setTimeout(()=>b.classList.remove('pushed'),130)
  log(eventNames[code],paused?'QUEUED':'KEY 0'+code)
  queue()
}
function setPaused(on){
  paused=on
  document.body.classList.toggle('paused',paused)
  $('status').textContent=paused?'已暫停':mode==='replay'?'重播中':mode==='live'?'RTL 運行中':'運行中'
  $('pause').querySelector('use').setAttribute('href',paused?'#play':'#stop')
  $('pause').querySelector('span').textContent=paused?'繼續':'暫停'
  $('pause').setAttribute('aria-label',paused?'繼續':'暫停')
  hardware?.pause(on)
  report('')
  if(mode==='live'&&session)send(paused?'pause':'resume')
}
function start(next) {
  clearInterval(timer)
  if(session)command('stop').catch(()=>{})
  session=null
  generation++
  mode=next
  frames=serial=0
  last=null
  $('save').disabled=true
  $('log').replaceChildren()
  $('frames').textContent='0'
  $('crc').textContent='—'
  $('pause').disabled=mode==='live'
  ctx.fillStyle='#101d2d';ctx.fillRect(0,0,240,320)
  for(const m of ['fast','replay','live'])$(m).setAttribute('aria-pressed',m===mode)
  keys.forEach(b=>b.disabled=mode!=='fast')
  setPaused(false)
  if(mode==='fast'){
    $('mode').textContent='RV32IM 功能模擬執行裸機韌體。用方向鍵或機身按鍵調整數值，C 鍵歸零。'
    machine=new CounterMachine(binary,ADDRESS)
    log('載入裸機韌體','RV32IM')
    run()
    timer=setInterval(()=>{if(machine.queue.length)run()},1000/30)
  }else if(mode==='replay'){
    $('mode').textContent='重播 Verilator 實際掃描的五張影格。按鍵序列固定，可暫停查看每張畫面。'
    replay()
    timer=setInterval(replay,1500)
  }else{
    $('mode').textContent='逐週期執行 RTL，每張需數十秒。暫停取指時 DMA 仍會掃描。'
    log('等待首張影格','BOOT ROM')
    poll(generation)
  }
  queue()
}
function view(model){
  $('stage').hidden=!model
  $('panel').hidden=model
  $('center').hidden=!model
  $('model').setAttribute('aria-pressed',model)
  $('screen').setAttribute('aria-pressed',!model)
  $('hint').hidden=!model
  if(model)hardware?.lcd()
}
try{ hardware=handset($('stage'),lcd,key) }
catch(e){$('model').disabled=true;view(false);console.warn('WebGL unavailable. LCD mode.',e)}
$('screen').onclick=()=>view(false)
$('model').onclick=()=>view(true)
$('center').onclick=()=>hardware.face()
$('pause').onclick=()=>{
  if(mode==='replay'&&frames===captures.length&&paused)start(mode)
  else setPaused(!paused)
}
$('reset').onclick=()=>start(mode)
$('save').onclick=()=>{
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([last],{type:'application/octet-stream'}))
  a.download='rv32-'+$('crc').textContent+'.rgb565'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
for(const button of keys)button.onclick=()=>key(Number(button.dataset.code))
for(const m of ['fast','replay','live'])$(m).onclick=()=>{if(mode!==m)start(m)}
$('replay').hidden=!captures.length
if(location.pathname==='/' && (location.protocol==='http:'||location.protocol==='https:')){
  fetch('/api/info').then(r=>r.ok?r.text():'').then(s=>{$('live').hidden=s!=='rv32-s2'}).catch(()=>{})
}
addEventListener('keydown',e=>{
  if(e.repeat||e.ctrlKey||e.altKey||e.metaKey)return
  const code={ArrowRight:1,ArrowLeft:2,c:3,C:3,'+':1,'-':2}[e.key]
  if(code){e.preventDefault();key(code)}
})
start('fast')

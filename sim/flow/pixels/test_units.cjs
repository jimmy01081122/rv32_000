// Run without a browser using the same compressed trace and viewer functions.
const fs=require('node:fs')
const path=require('node:path')
const {gunzipSync}=require('node:zlib')
const read=name=>fs.readFileSync(path.join(__dirname,name))
const trace=JSON.parse(gunzipSync(read('frame.json.gz')))
for(const cols of [trace.stores,trace.beats,trace.bursts,trace.pixels]){
  for(const a of Object.values(cols)) for(let i=1;i<a.length;i++) a[i]+=a[i-1]
}
const source=['view.js','units.js'].map(read).join('\n')
const stub={getElementById:()=>({getContext:()=>({createImageData:()=>({})})})}
const run=new Function('document','input',source+'\n'+verifyUnits.toString()+'\nreturn verifyUnits(input)')
console.log('PASS',run(stub,trace))

function verifyUnits(data){
  record=data
  stores=data.stores
  function check(ok,detail){
    if(!ok) throw Error(detail)
  }
  function verifyWrite(q){
    const {imm,mnemonic}=decode(q.insn)
    const addr=(q.base+imm)>>>0
    const half=mnemonic==='sh'
    const shift=(addr%4)*8
    const mask=half?3<<(addr%4):15
    check(addr===q.addr && (addr&~3)>>>0===q.bus,'address '+q.tag)
    check(mask===q.mask,'byte enable '+q.tag)
    check(half?((q.data>>>shift)&65535)===(q.value&65535):q.data===q.value,'data '+q.tag)
  }
  const count=stores.pc.length
  let maxWait=0,maxRows=0
  const last=new Map()
  for(let i=0;i<count;i++){
    const q=row(stores,i)
    verifyWrite(q)
    if(i) check(stores.alloc[i-1]<q.alloc && stores.retire[i-1]<q.retire,'order '+i)
    check(q.fetch<q.alloc && q.alloc<q.issue && q.issue<q.agu && q.agu<q.req &&
      q.req<q.retire,'stages '+i)
    const prev=last.get(q.pc)??-1
    check(samePC(i,-1)===prev && (prev<0 || samePC(prev,1)===i),'RAT comparison '+i)
    last.set(q.pc,i)
    const rows=windowStores(i,q),lo=rows[0],hi=rows[rows.length-1]
    check(rows.includes(i) && rows.every((k,j)=>k===lo+j && stores.retire[k]>=q.fetch &&
      stores.alloc[k]<=q.retire),'window '+i)
    check((!lo || stores.retire[lo-1]<q.fetch) &&
      (hi===count-1 || stores.alloc[hi+1]>q.retire),'boundary '+i)
    maxWait=Math.max(maxWait,q.issue-q.alloc)
    maxRows=Math.max(maxRows,rows.length)
  }
  for(const i of last.values()) check(samePC(i,1)===-1,'last '+i)
  verifyWrite(data.submit)
  check(decode(data.submit.insn).imm===1284 && decode(0xfe002fa3).imm===-1,'S immediate')
  const operations={ADD:(a,b)=>a+b,SUB:(a,b)=>a-b,AND:(a,b)=>a&b,OR:(a,b)=>a|b,XOR:(a,b)=>a^b}
  let tests=0
  function verifyPair(a,b,bit){
    for(const [op,expected] of Object.entries(operations)){
      const val=computeALU(a,b,op,bit)
      check(val.result===(expected(a,b)>>>0),op+' result')
      // Check each carry against unsigned addition or absence of a borrow.
      const carry=width=>{
        const m=2**width,x=a%m,y=b%m
        return Number(op==='ADD'?x+y>=m:op==='SUB'&&x>=y)
      }
      check(val.cin===carry(bit) && val.cout===carry(bit+1),op+' carry '+bit)
      tests++
    }
  }
  const bounds=[0,1,15,0x7fffffff,0x80000000,0xffffffff]
  for(const a of bounds) for(const b of bounds)
    for(let bit=0;bit<32;bit++) verifyPair(a,b,bit)
  let seed=32
  const rand=()=>seed=(Math.imul(seed,1664525)+1013904223)>>>0
  for(let i=0;i<10000;i++) verifyPair(rand(),rand(),i%32)
  return {count,maxWait,maxRows,tests}
}

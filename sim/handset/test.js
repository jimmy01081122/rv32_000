import assert from 'node:assert/strict'
import fs from 'node:fs'
import {createHash} from 'node:crypto'
import {dir, map, image} from './assets.js'
import {CounterMachine} from './machine.js'

const capture=fs.readFileSync(dir+'/frames.rgb565')
const m=new CounterMachine(image,map)
assert.equal(capture.length,5*153600)
for(const [i,key] of [0,1,1,2,3].entries()) {
  if(key) assert(m.key(key))
  m.run()
  assert.equal(m.frames,i+1)
  assert.equal(m.page,i%2)
  const observed=capture.subarray(i*153600,(i+1)*153600)
  const diff=m.pixels().findIndex((b,j)=>b!==observed[j])
  assert.equal(diff,-1,'first differing byte '+diff+' in frame '+i)
  console.log('PASS frame',i,'retired',m.retired,'sha256',createHash('sha256').update(observed).digest('hex'))
  m.run()
  assert.equal(m.acks,2*i)
  assert.equal(m.queue.length,0)
}
const initial=Buffer.from(m.pixels())
m.key(2);m.run()
assert(!initial.equals(m.pixels()))
m.key(1);m.run()
assert(initial.equals(m.pixels()))
m.run()
for(let i=0;i<8;i++)assert(m.key(1))
assert(!m.key(1) && m.overflow)
while(m.queue.length) m.run()
assert.equal(m.acks,28)
for(let i=0;i<992;i++){m.key(1);m.run()}
assert(initial.equals(m.pixels()))
console.log('PASS FIFO limit, carry and wrap in both directions')

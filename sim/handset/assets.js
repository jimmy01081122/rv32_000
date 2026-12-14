import fs from 'node:fs'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
const here = path.dirname(fileURLToPath(import.meta.url))
export const dir = path.resolve(here, '../../build/soc/s2')
export const image = fs.readFileSync(path.join(dir,'counter.bin'))
export const map = Object.fromEntries([...fs.readFileSync(path.join(dir,'s1.h'),'utf8')
  .matchAll(/#define S1_(\w+) (0x[0-9a-f]+)/g)].map(([,name,addr]) => [name, Number(addr)]))

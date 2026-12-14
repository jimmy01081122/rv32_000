import {build} from 'esbuild'
import fs from 'node:fs'
import {dir, image, map} from './assets.js'

const read = name=>fs.readFileSync(name,'utf8')
const scan = dir + '/frames.rgb565'
const frames = fs.existsSync(scan) ? fs.readFileSync(scan) : Buffer.alloc(0)
const replay = []
if (frames.length === 5*153600) {
  for (let i=0; i<5; i++) {
    const input=frames.subarray(i*153600,(i+1)*153600), packed=[]
    for(let p=0;p<input.length;){
      let n=1
      while(n<255 && p+2*n<input.length && input.readUInt16LE(p+2*n)===input.readUInt16LE(p))n++
      packed.push(n,input[p],input[p+1])
      p+=2*n
    }
    replay.push(Buffer.from(packed).toString('base64'))
  }
} else console.warn('RTL capture unavailable or incomplete. Building without replay.')
const bundle=await build({
  entryPoints:['main.js'],bundle:true,minify:true,write:false,legalComments:'inline',
  define:{FIRMWARE:JSON.stringify(image.toString('base64')),ADDRESS:JSON.stringify(map),
          CAPTURE:JSON.stringify(replay)}
})
const html=read('index.html')
  .replace('/* STYLES */',()=>read('style.css'))
  .replace('/* SCRIPT */',()=>bundle.outputFiles[0].text.replaceAll('</script','<\\/script'))
  .replace('</body>',()=>'<script type="text/plain" id="three-license">'+read('node_modules/three/LICENSE')+'</script></body>')
fs.writeFileSync(dir+'/rv32-handset.html',html)
console.log('Built',dir+'/rv32-handset.html',replay.length,'RTL frames')

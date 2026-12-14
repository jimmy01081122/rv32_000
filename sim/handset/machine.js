// Instruction-level model for the freestanding counter image. No pipeline,
// cycle timing, interrupts or speculative accesses. Unknown operations fail.
export class CounterMachine {
  constructor(image, map) {
    this.reg = new Int32Array(32)
    this.map = map
    this.app = new DataView(image.buffer, image.byteOffset, image.length)
    this.stack = new DataView(new ArrayBuffer(map.SRAM_END - map.SRAM_BASE))
    this.ram = new DataView(new ArrayBuffer(map.FRAME_END - map.FRAME_BASE))
    this.pc = map.APP_BASE
    this.queue = []
    this.overflow = false
    this.page = -1
    this.retired = this.frames = this.acks = 0
  }

  key(code) {
    if (![1, 2, 3].includes(code)) throw Error('Unknown key')
    if (this.queue.length > 14) {
      this.overflow = true
      return false
    }
    this.queue.push(0x90000000 | code, 0xa0000000 | code)
    return true
  }

  read(a, width) {
    const m = this.map
    if (a % width) throw Error('Unaligned read')
    if (a >= m.APP_BASE && a < m.APP_END) {
      const off = a - m.APP_BASE
      return width === 4 ? this.app.getInt32(off, true) : this.app.getUint8(off)
    }
    if (a >= m.SRAM_BASE && a < m.SRAM_END && width === 4)
      return this.stack.getInt32(a - m.SRAM_BASE, true)
    if (width === 4) {
      if (a === m.INPUT_HEAD) return this.queue[0] || 0
      if (a === m.DISPLAY_STATUS) return this.page < 0 ? 0 : 1 | this.page << 1
    }
    throw Error('Unsupported load 0x' + a.toString(16))
  }

  write(a, value, width) {
    const m = this.map
    if (a % width) throw Error('Unaligned store')
    if (a >= m.FRAME_BASE && a < m.FRAME_END) {
      const off = a - m.FRAME_BASE
      if (Math.floor(off / 153600) === this.page) throw Error('Write to front page')
      if (width === 2) this.ram.setUint16(off, value, true)
      else this.ram.setUint32(off, value, true)
    } else if (a >= m.SRAM_BASE && a < m.SRAM_END && width === 4) {
      this.stack.setInt32(a - m.SRAM_BASE, value, true)
    } else if (width === 4 && a === m.INPUT_ACK && value === 1 && this.queue.length) {
      this.queue.shift()
      this.acks++
    } else if (width === 4 && a === m.DISPLAY_SUBMIT && (value === 0 || value === 1)
               && value !== this.page) {
      this.page = value
      this.frames++
    } else throw Error('Unsupported store 0x' + a.toString(16))
  }

  // Stop at a completed submission or a poll of an empty input FIFO.
  run() {
    const x = this.reg, map = this.map
    const frame = this.frames
    for (let n = 0; n < 2000000; n++) {
      const pc = this.pc, op = this.app.getUint32(pc - map.APP_BASE, true)
      const a = x[op >>> 15 & 31], b = x[op >>> 20 & 31]
      const rd = op >>> 7 & 31, f = op >>> 12 & 7, high = op >>> 25, imm = op >> 20
      let value, idle = false
      this.pc = (pc + 4) >>> 0
      switch (op & 127) {
        case 0x37: value = op & ~4095; break
        case 0x17: value = pc + (op & ~4095); break
        case 0x6f:
          value = this.pc
          this.pc = (pc + ((op >> 31 << 20) | (op & 0xff000) |
            (op >>> 9 & 2048) | (op >>> 20 & 2046))) >>> 0
          break
        case 0x67:
          if (f !== 0) throw Error('Unsupported jump')
          value = this.pc
          this.pc = ((a + imm) & ~1) >>> 0
          break
        case 0x63: {
          const take = [a === b, a !== b, null, null, a < b, a >= b,
            (a >>> 0) < (b >>> 0), (a >>> 0) >= (b >>> 0)][f]
          if (take === null) throw Error('Unsupported branch')
          if (take) this.pc = (pc + ((op >> 31 << 12) | (op << 4 & 2048) |
            (op >>> 20 & 2016) | (op >>> 7 & 30))) >>> 0
          break
        }
        case 3: {
          if (f !== 2 && f !== 4) throw Error('Unsupported load size')
          const addr = (a + imm) >>> 0
          value = this.read(addr, f === 2 ? 4 : 1)
          idle = addr === map.INPUT_HEAD && !value
          break
        }
        case 0x23:
          if (f !== 2 && f !== 1) throw Error('Unsupported store size')
          this.write((a + ((imm & ~31) | rd)) >>> 0, b, 1 << f)
          break
        case 0x13:
          if (f === 0) value = a + imm
          else if (f === 7) value = a & imm
          else if (f === 4) value = a ^ imm
          else if (f === 6) value = a | imm
          else if (f === 1 && !high) value = a << imm
          else if (f === 5 && !high) value = a >>> imm
          else if (f === 5 && high === 32) value = a >> imm
          break
        case 0x33:
          if (!high) value = [a+b, a<<b, +(a<b), +((a>>>0)<(b>>>0)), a^b, a>>>b, a|b, a&b][f]
          else if (high === 32 && f === 0) value = a - b
          else if (high === 32 && f === 5) value = a >> b
          else if (high === 1 && f === 0) value = Math.imul(a,b)
          else if (high === 1 && f === 4) value = b ? a / b : -1
          else if (high === 1 && f === 6) value = b ? a % b : a
          break
      }
      if (value !== undefined) {
        if (rd) x[rd] = value
      } else if (![0x23, 0x63].includes(op & 127)) {
        throw Error('Unsupported instruction 0x' + op.toString(16) + ' at ' + pc.toString(16))
      }
      this.retired++
      if (idle || frame !== this.frames) return
    }
    throw Error('Firmware did not reach a display or input boundary')
  }

  pixels() {
    if (this.page < 0) throw Error('No submitted frame')
    return new Uint8Array(this.ram.buffer, this.page * 153600, 153600)
  }
}

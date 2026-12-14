#include "Vrv32_axil_regs.h"
#include "s1.h"
#include <cassert>
#include <iostream>

static Vrv32_axil_regs d;
double sc_time_stamp() { return 0; }
static void tick() {
    d.eval();
    d.clk = 1; d.eval();
    d.clk = 0; d.eval();
}
static void reset() {
    d.rst = 1; tick();
    assert(!(d.arready || d.awready || d.wready || d.bvalid || d.rvalid || d.result_done));
    d.rst = 0; d.eval();
}
static void aw(unsigned addr) {
    assert(d.awready);
    d.awaddr = addr; d.awvalid = 1; tick();
    d.awvalid = 0; d.awaddr = ~addr;
}
static void w(unsigned data, unsigned mask) {
    assert(d.wready);
    d.wdata = data; d.wstrb = mask; d.wvalid = 1; tick();
    d.wvalid = 0; d.wdata = ~data; d.wstrb = 0;
}
static void write_reg(unsigned addr, unsigned data, unsigned mask, int order, int resp) {
    if (order == 0) { aw(addr); tick(); assert(!d.awready && !d.bvalid); w(data, mask); }
    if (order == 1) { w(data, mask); tick(); assert(!d.wready && !d.bvalid); aw(addr); }
    if (order == 2) { d.awaddr = addr; d.awvalid = 1; w(data, mask); d.awvalid = 0; }
    tick();
    for (int i = 0; i < 3; i++) {
        assert(d.bvalid && d.bresp == resp && !d.awready && !d.wready && !d.result_done);
        tick();
    }
    d.bready = 1; d.eval();
    assert(d.result_done == (!resp && addr == S1_TEST_RESULT && (data >> 31)));
    tick(); d.bready = 0;
    assert(!d.bvalid && !d.result_done);
}
static void read_reg(unsigned addr, unsigned value, int resp = 0) {
    assert(d.arready);
    d.arvalid = 1; d.araddr = addr; tick(); d.arvalid = 0; d.araddr = ~addr;
    for (int i = 0; i < 3; i++) {
        assert(d.rvalid && d.rresp == resp && d.rdata == value && !d.arready);
        tick();
    }
    d.rready = 1; tick(); d.rready = 0;
    assert(!d.rvalid);
}
int main() {
    reset();
    for (int stage = 0; stage < 5; stage++) {
        if (stage == 0 || stage == 2 || stage == 3) aw(S1_TEST_RESULT);
        if (stage == 1 || stage == 2 || stage == 3) w(~0u, 15);
        if (stage == 3) tick();
        if (stage == 4) { d.araddr = S1_TEST_ID; d.arvalid = 1; tick(); d.arvalid = 0; }
        reset();
        read_reg(S1_TEST_RESULT, 0);
    }
    for (unsigned i = 0; i < 4096; i++) {
        unsigned a = S1_MMIO_BASE + i;
        bool slot = i >= 0x200 && i < 0x300;
        int bad = slot ? 2 : 3;
        bool rw = a == S1_TEST_SCRATCH || a == S1_TEST_RESULT;
        read_reg(a, a == S1_TEST_ID ? S1_TEST_ID_RESET : 0, rw || a == S1_TEST_ID ? 0 : bad);
        for (unsigned m = 0; m < 16; m++)
            write_reg(a, 0x87abcdef, m, (i + m) % 3, rw && m == 15 ? 0 : bad);
        if (rw) read_reg(a, 0x87abcdef);
    }
    // Read and both write halves accepted together. R stalls the buffered
    // write, observes the old value, then releases exactly one B response.
    d.araddr = d.awaddr = S1_TEST_SCRATCH;
    d.wstrb = 15; d.wdata = 99;
    d.arvalid = d.awvalid = d.wvalid = 1; tick();
    d.arvalid = d.awvalid = d.wvalid = 0;
    tick(); assert(d.rvalid && !d.bvalid && d.rdata == 0x87abcdef);
    d.rready = 1; tick(); d.rready = 0; tick();
    assert(d.bvalid && d.bresp == 0);
    d.bready = 1; tick(); d.bready = 0;
    read_reg(S1_TEST_SCRATCH, 99);
    write_reg(S1_TEST_SCRATCH, 0x87abcdef, 15, 2, 0);
    read_reg(0x50000200, 0, 3);
    read_reg(S1_TEST_SCRATCH, 0x87abcdef);
    read_reg(S1_TEST_RESULT, 0x87abcdef);
    write_reg(S1_TEST_SCRATCH, 0, 7, 0, 2);
    read_reg(S1_TEST_SCRATCH, 0x87abcdef);
    std::cout << "PASS TEST 4096 reads, 65536 writes, split channels, stalls, 5 reset phases\n";
}

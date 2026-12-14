#include "Vrv32_s2_cache.h"
#include <cassert>
#include <cstdint>
#include <iostream>

double sc_time_stamp() { return 0; }

// The native port never offers another operation until the terminal beat.
struct Fixture {
    Vrv32_s2_cache c;
    void tick() {
        c.eval(); c.clk = 1; c.eval(); c.clk = 0; c.eval();
    }
    void reset() {
        c.rst = 1; tick(); c.rst = 0;
        c.req = c.grant = c.beat = c.invalidate = c.bus_error = 0;
    }
    void request(uint32_t addr, bool cacheable=true, unsigned mask=0, uint32_t data=0) {
        c.addr = addr; c.cacheable = cacheable;
        c.write_en = mask != 0; c.mask = mask; c.wdata = data;
        c.req = 1; c.eval();
    }
    void grant(bool line) {
        for (int stall = 0; stall < 3; stall++) {
            assert(c.bus_req && !c.hit && !c.done && !c.take);
            assert(c.bus_line == line && c.bus_addr == (line ? c.addr & ~31u : c.addr));
            tick();
        }
        c.grant = 1; c.eval(); assert(c.take && !c.done);
        tick();
        c.req = c.grant = 0;
        c.addr = c.wdata = c.mask = 0;
    }
    void fill(uint32_t addr, uint32_t base, int error=-1, int fence=-1) {
        request(addr);
        grant(true);
        for (int i=0; i<8; ++i) {
            c.bus_data = base+i;
            tick(); assert(!c.done && !c.bus_req);
            c.beat = 1; c.invalidate = i == fence; c.bus_error = i == error;
            c.eval();
            assert(c.done == (i==7));
            if (c.done) {
                assert(c.fault == (error!=-1));
                assert(c.rdata == (error!=-1 ? 0 : base + ((addr>>2)&7)));
            }
            tick();
            c.beat = c.bus_error = c.invalidate = 0;
        }
    }
    void hit(uint32_t addr, uint32_t val) {
        request(addr);
        assert(c.hit && c.take && c.done && !c.bus_req && !c.fault && c.rdata == val);
        tick(); c.req = 0;
    }
    void single(uint32_t addr, bool cacheable, unsigned mask, bool error) {
        request(addr, cacheable, mask, 0xdeadbeef);
        grant(false);
        c.bus_data = 42; c.bus_error = error;
        tick(); assert(!c.done);
        c.beat = 1; c.eval();
        assert(c.done && c.fault == error && c.rdata == (error ? 0 : 42));
        tick(); c.beat = c.bus_error = 0;
    }
};
int main() {
    Fixture f;
    f.reset();
    constexpr unsigned a=0x80000000, b=a+4096, c=b+4096;
    f.fill(a+4, 10);
    f.fill(b+28, 20);
    for (int i=0; i<8; ++i) f.hit(a+4*i, 10+i);
    f.fill(c+16, 30); // Evict b, last access was to a.
    f.hit(a,10); f.hit(c,30);
    f.fill(b, 0x12345678);
    f.single(b, true, 5, false);
    f.hit(b, 0x12ad56ef);
    f.single(b, true, 15, true);
    f.fill(b, 70);
    f.single(a+0x4000, true, 15, false);
    f.fill(a+0x4000, 80); // Store miss did not allocate.
    f.single(0x80100000, false, 0, false);
    f.single(0x80100000, false, 0, true);
    f.single(0x80100000, false, 15, false);
    f.c.invalidate = 1; f.tick(); f.c.invalidate = 0;
    f.fill(b, 0);
    for (int i=0; i<8; ++i) {
        f.fill(a+32+i*4, 100, i);
        f.fill(a+64+i*4, 200, -1, i);
    }
    f.fill(a+32, 88); f.fill(a+64, 99);
    f.c.invalidate = 1; f.tick(); f.c.invalidate = 0;
    f.fill(a+64, 110);
    f.request(c); f.grant(true); f.reset();
    f.fill(c, 120);
    std::cout << "PASS two-way LRU, all word offsets, masked write-through, no allocation, "
              << "bypass, R/B errors, in-flight invalidation and reset\n";
}

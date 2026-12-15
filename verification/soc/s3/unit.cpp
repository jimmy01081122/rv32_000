#include "Vrv32_s3_irq.h"
#include "s1.h"
#include <cassert>
#include <iostream>

double sc_time_stamp() { return 0; }

int main() {
    Vrv32_s3_irq d;
    auto tick = [&]() {
        d.eval(); d.clk = 1; d.eval(); d.clk = 0; d.eval();
        d.dev_commit = 0;
        d.frame_done = 0;
    };
    auto read = [&](unsigned addr) {
        d.dev_write = 0; d.dev_addr = addr; d.eval();
        assert(d.present && !d.fault);
        return d.value;
    };
    auto write = [&](unsigned addr, unsigned value, bool reject = false) {
        d.dev_write = 1; d.dev_addr = addr; d.dev_wdata = value; d.eval();
        assert(d.present && d.fault == reject);
        d.dev_commit = !reject;
        tick();
    };
    auto reset = [&]() {
        d.rst = 1; tick(); d.rst = 0;
        assert(!read(S1_TIMER_TIME_LO) && !read(S1_TIMER_TIME_HI));
        assert(read(S1_TIMER_CMP_LO) == ~0u && read(S1_TIMER_CMP_HI) == ~0u);
        assert(!read(S1_IRQ_ENABLE) && !read(S1_IRQ_PENDING));
        assert(!d.external_irq && !d.timer_irq);
    };
    reset();
    for (unsigned addr = S1_TIMER_BASE; addr < S1_IRQ_BASE + 256; ++addr) {
        for (unsigned wr = 0; wr < 2; ++wr) {
            d.dev_addr = addr; d.dev_write = wr; d.dev_wdata = 2; d.eval();
            bool timer = !(addr & 3) && addr <= S1_TIMER_CMP_HI;
            bool irq = addr == S1_IRQ_ENABLE || addr == (wr ? S1_IRQ_CLEAR : S1_IRQ_PENDING);
            assert(d.present && d.fault == !(timer || irq));
        }
    }
    write(S1_TIMER_CMP_LO, 0);
    write(S1_TIMER_CMP_HI, 1);
    write(S1_TIMER_TIME_LO, 0xfffffffe);
    tick();
    assert(read(S1_TIMER_TIME_LO) == ~0u && !d.timer_irq);
    tick();
    assert(!read(S1_TIMER_TIME_LO) && read(S1_TIMER_TIME_HI) == 1 && d.timer_irq);
    tick();
    assert(d.timer_irq);
    write(S1_TIMER_CMP_LO, ~0u);
    assert(!d.timer_irq);
    write(S1_TIMER_TIME_HI, ~0u);
    write(S1_TIMER_TIME_LO, ~0u);
    assert(d.timer_irq);
    tick();
    assert(!d.timer_irq && !read(S1_TIMER_TIME_HI) && !read(S1_TIMER_TIME_LO));

    d.key_pending = 1;
    d.frame_done = 1; tick();
    assert(read(S1_IRQ_PENDING) == 3 && !d.external_irq);
    write(S1_IRQ_ENABLE, 3);
    assert(d.external_irq);
    write(S1_IRQ_ENABLE, 8, true);
    write(S1_IRQ_CLEAR, 1, true);
    assert(read(S1_IRQ_ENABLE) == 3 && read(S1_IRQ_PENDING) == 3);
    d.key_pending = 0;
    d.frame_done = 1;
    write(S1_IRQ_CLEAR, 2);
    assert(d.external_irq && read(S1_IRQ_PENDING) == 2);
    // A valid command without commit has no side effect.
    d.dev_addr = S1_IRQ_CLEAR; d.dev_write = 1; d.dev_wdata = 2;
    tick();
    assert(d.external_irq);
    write(S1_IRQ_CLEAR, 2);
    assert(!d.external_irq);
    d.comm_pending = 1;
    assert(!d.external_irq && read(S1_IRQ_PENDING) == 4);
    write(S1_IRQ_ENABLE, 4);
    assert(d.external_irq);
    d.comm_pending = 0;
    write(S1_IRQ_ENABLE, 3);
    d.frame_done = 1;
    write(S1_TIMER_CMP_HI, 0);
    write(S1_TIMER_CMP_LO, 0);
    assert(d.timer_irq && d.external_irq);
    reset();
    std::cout << "PASS 1024 register checks, time carry/wrap, level masks, frame race and reset\n";
}

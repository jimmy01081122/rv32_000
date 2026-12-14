#include "Vrv32_s1_display.h"
#include "s1.h"
#include <cassert>
#include <iostream>

double sc_time_stamp() { return 0; }
int main() {
    Vrv32_s1_display d;
    auto tick = [&]() { d.eval(); d.clk = 1; d.eval(); d.clk = 0; d.eval(); };
    d.rst = 1; tick(); d.rst = 0;
    d.dev_write = 1; d.dev_addr = S1_DISPLAY_SUBMIT; d.dev_wdata = 2; d.eval();
    assert(d.present && d.fault);
    d.dev_wdata = 0; d.dev_commit = 1; d.eval(); assert(!d.fault);
    tick(); d.dev_commit = 0; d.eval(); assert(d.fault);
    d.dev_write = 0; d.dev_addr = S1_DISPLAY_STATUS;
    unsigned pixels = 0, beats = 0, n = 0;
    // First burst spans the entire first frame. The old page must remain
    // owned through the second frame. Inject RRESP on the third frame.
    for (unsigned c = 1; pixels < 4 * 76800; c++) {
        assert(c <= 13333334);
        unsigned frame = pixels / 76800;
        d.dev_write = d.dev_commit = c == 8 || c == 10000002;
        d.dev_addr = c == 8 ? S1_DISPLAY_SUBMIT :
                     c == 10000002 ? S1_DISPLAY_CLEAR : S1_DISPLAY_STATUS;
        d.dev_wdata = 1;
        d.dma_take = d.dma_req && c % 3;
        d.dma_valid = beats && c > 3400000 && c % 5;
        d.error = d.dma_valid && frame == 2 && beats == 5;
        d.data = 0x4321abcd;
        d.eval();
        assert(!d.fault);
        if (c == 6666668) assert(d.value == 11);
        if (c == 10000001) assert(d.value == 27);
        if (d.dma_take) {
            assert(!beats);
            assert(d.dma_addr == S1_FRAME_BASE + (frame ? 153600 : 0) + n*32);
            ++n; beats = 8;
        }
        if (d.dma_valid) --beats;
        if (d.pixel_valid) {
            assert(d.frame_start == (pixels % 76800 == 0));
            if (d.frame_start) {
                if (frame == 1) assert(d.value == 13); // active, pending, underrun
                if (frame == 2) assert(d.value == 27); // error before first pixel
                if (frame == 3) assert(d.value == 3); // sticky flags cleared
            }
            if (frame < 3) assert(d.pixel == 0);
            else assert(d.pixel == (pixels & 1 ? 0x4321 : 0xabcd));
            if (++pixels % 76800 == 0) {
                assert(c == (pixels * 3125u + 71) / 72);
                if (frame == 3) assert(n == 4800);
                n = 0;
            }
        }
        tick();
    }
    d.eval(); assert(d.value == 3);
    d.dev_addr = S1_DISPLAY_FRAMES; d.eval(); assert(d.value == 4);
    std::cout << "PASS display cadence, underrun, delayed switch, read fault, recovery\n";
}

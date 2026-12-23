// Use the handset ROM boot and AXI backpressure schedule. No keys in this run.
#include "../../tb/s1_host.h"

int main() {
    Vrv32_s1_soc d;
    Memory mem;
    auto rom = load("boot.bin"), img = load("counter.img");
    assert(rom.size() <= 8168 && img.size() >= 24 && img.size() <= 1048576 + 20);
    assert(word(img, 4) == S1_APP_BASE);
    rom.resize(8168);
    rom.insert(rom.end(), img.begin(), img.begin()+20);
    for (unsigned i = 0; i < 4; ++i) rom.push_back((img.size()-20) >> (8*i));
    std::copy(img.begin()+20, img.end(), mem.ram.begin());
    d.rst = d.rom_load = 1;
    for (unsigned i = 0; i < 2048; ++i) {
        d.rom_index = i; d.rom_word = word(rom, i*4); tick(d);
    }
    d.rst = d.rom_load = 0;
    d.tx_ready = 1;
    unsigned pixels = 0, submits = 0;
    while (pixels < 76800) {
        mem.step(d);
        assert(!d.trap && !d.result_done && cycles < 6000000);
        if (d.dev_commit && d.dev_write && d.dev_addr == S1_DISPLAY_SUBMIT) ++submits;
        if (d.pixel_valid) {
            assert(d.frame_start == (pixels == 0));
            ++pixels;
        }
        tick(d);
    }
    assert(submits == 1 && mem.bursts == 4800);
    std::cerr << "PASS first frame at " << cycles << " including ROM preload\n";
}

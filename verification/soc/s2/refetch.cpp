#include "../../../sim/tb/s1_host.h"

int main() {
    Vrv32_s1_soc d;
    Memory mem;
    auto rom = load("boot.bin"), img = load("refetch.img");
    rom.resize(8168);
    rom.insert(rom.end(), img.begin(), img.begin()+20);
    for (int j = 0; j < 4; ++j) rom.push_back((img.size()-20) >> (8*j));
    std::copy(img.begin()+20, img.end(), mem.ram.begin());
    d.rst = d.rom_load = 1;
    for (unsigned i = 0; i < 2048; ++i) {
        d.rom_index = i; d.rom_word = word(rom, i*4); tick(d);
    }
    d.rst = d.rom_load = 0;
    unsigned ihits = 0, dhits = 0, patch_reads = 0;
    while (cycles < 100000) {
        mem.step(d);
        assert(!d.trap);
        ihits += d.i_hit;
        dhits += d.d_hit;
        if (d.m_arvalid && d.m_arready && d.m_araddr == S1_APP_BASE + ((img.size()-21) & ~31u))
            patch_reads++;
        if (d.result_done) {
            std::cerr << "result " << std::hex << d.test_result << std::dec << " single " << mem.reads << " bursts " << mem.bursts << " writes " << mem.writes << " patch reads " << patch_reads << "\n";
            assert(d.test_result == 0x80000000 && mem.reads == 1 && mem.bursts == 0);
            // One D fill during ROM CRC, then one I fill on either side of FENCE.I.
            assert(patch_reads == 3 && ihits && dhits && mem.writes == 4);
            std::cout << "PASS CPU write-through, masked store, frame bypass and FENCE.I; "
                      << patch_reads << " reads of patch line\n";
            return 0;
        }
        tick(d);
    }
    return 1;
}

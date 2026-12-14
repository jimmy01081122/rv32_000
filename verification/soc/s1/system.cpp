#include "../../../sim/tb/s1_host.h"

int main(int argc, char **argv) {
    assert(argc == 2);
    std::string mode = argv[1], console;
    Vrv32_s1_soc d;
    Memory mem;
    bool keys = mode == "keys";
    Bytes app = load("hello.bin");
    unsigned expected = 0;
    Bytes rom;
    if (mode != "direct") {
        rom = load("boot.bin");
        assert(rom.size() <= 8192 - 24);
        rom.resize(8192 - 24);
        Bytes image = load(keys ? "keys.img" : "hello.img");
        rom.insert(rom.end(), image.begin(), image.begin() + 20);
        app.assign(image.begin() + 20, image.end());
        if (mode == "flip") { app.at(37) ^= 1; expected = 5; }
        if (mode == "truncated") { app.pop_back(); expected = 2; }
        if (mode == "entry") { rom.at(8180) ^= 2; expected = 4; }
        if (mode == "outside") { rom.at(8182) ^= 0x10; expected = 4; }
        if (mode == "range") { rom.at(8174) ^= 0x10; expected = 3; }
        if (mode == "magic") { rom.at(8168) ^= 1; expected = 1; }
        if (mode == "trap") { std::fill_n(rom.begin(), 4, 0); expected = 6; }
        for (unsigned j = 0; j < 4; j++) rom.push_back(app.size() >> (8*j));
    }
    std::copy(app.begin(), app.end(), mem.ram.begin());
    d.rst = 1; tick(d); tick(d);
    for (unsigned i = 0; i < rom.size()/4; ++i) {
        d.rom_load = 1; d.rom_index = i; d.rom_word = word(rom, i*4);
        tick(d);
    }
    d.rom_load = 0; d.rst = 0;
    unsigned traps = 0, reads = 0, writes = 0;
    unsigned pixels = 0, sp_writes = 0;
    bool entered = false, success = false, sent_down = false, sent_up = false;
    while (cycles < (keys ? 7000000 : 200000)) {
        d.pause_fetch = keys && pixels >= 50 && pixels < 2000;
        d.key_valid = keys && ((!sent_down && pixels == 100) || (!sent_up && pixels == 103));
        d.key_down = !sent_down;
        d.key_code = 42;
        if (d.key_valid) {
            if (d.key_down) sent_down = true;
            else sent_up = true;
        }
        d.tx_ready = cycles > 5000 && cycles % 5 == 1;
        mem.step(d);
        if (d.pause_fetch && pixels >= 100) {
            assert(!d.retire && !d.read_fire && !d.write_fire && mem.writes == 15);
        }
        if (d.tx_valid && d.tx_ready) console += char(d.tx_data);
        if (d.trap) traps++;
        if (d.sp_write) { assert(d.sp_data == S1_STACK_TOP); sp_writes++; }
        if (d.retire && d.retired_pc >= S1_APP_BASE) {
            if (!entered) {
                assert(d.retired_pc == S1_APP_BASE && !expected);
                assert(sp_writes == (mode == "direct" ? 1 : 2));
                entered = true;
            }
        } else if (entered && d.retire) {
            // Partial BTB tags once redirected APP + 0xa0 back into the ROM.
            assert(false && "unexpected retirement outside APP");
        }
        if (d.pixel_valid) {
            assert(keys && !traps);
            const unsigned page = pixels / 76800, pos = pixels % 76800;
            const unsigned x = pos % 240, y = pos / 240;
            const unsigned glyph[2][5] = {{7, 5, 5, 5, 7}, {2, 3, 2, 2, 7}};
            bool on = x < 3 && y < 5 && (glyph[page][y] & (1u << x));
            assert(d.frame_start == (pos == 0) && d.pixel == (on ? 0xffff : 0));
            if (++pixels == 153600) {
                assert(success && mem.bursts == 9600 && mem.writes == 30);
                std::cout << "PASS keys pixels=" << pixels << " bursts=" << mem.bursts
                          << " cycles=" << cycles << "\n";
                return 0;
            }
        }
        if (expected) assert(d.pc < S1_ROM_END);
        if (d.read_fire) {
            if (traps == 2) assert(d.dev_addr != S1_UART_STATUS);
            reads++;
        }
        if (d.write_fire) writes++;
        if (d.result_done) {
            std::cerr << mode << " cycles=" << cycles << " result=" << std::hex << d.test_result
                      << std::dec << " traps=" << traps << " AR=" << reads << " AW=" << writes
                      << " console=" << console << std::endl;
            if (expected) {
                assert(d.test_result == 0x80000100 + expected && console.empty());
                assert(writes == 1 && !reads && traps == (expected == 6));
                std::cout << "PASS reject " << mode << "\n";
                return 0;
            }
            assert(entered && d.test_result == 0x80000000);
            if (keys) {
                assert(!success && sent_down && sent_up && pixels >= 76800 && !traps);
                success = true;
                tick(d);
                continue;
            }
            assert(traps == 3);
            assert(console == "RV32 mobile SoC ready\n");
            assert(writes == console.size() + 3);
            std::cout << "PASS " << mode << "\n";
            return 0;
        }
        tick(d);
    }
    std::cerr << "timeout pc=" << std::hex << d.pc << " traps=" << traps << " tx=" << console << "\n";
    return 1;
}

// stdout is a sequence of complete little-endian RGB565 frames, no headers.
#include "../tb/s1_host.h"
#include <fcntl.h>
#include <unistd.h>

int main(int argc, char **argv) {
    const bool capture = argc == 2 && std::string(argv[1]) == "--capture";
    const bool bench = argc == 2 && std::string(argv[1]) == "--bench";
    unsigned fetch = 0, loads = 0, ihits = 0, dhits = 0;
    Vrv32_s1_soc d;
    Memory mem;
    auto rom = load("boot.bin"), img = load("counter.img");
    assert(rom.size() <= 8168 && img.size() >= 24 && img.size() <= 1048576 + 20);
    assert(word(img, 4) == S1_APP_BASE);
    rom.resize(8168);
    rom.insert(rom.end(), img.begin(), img.begin() + 20);
    for (unsigned j = 0; j < 4; j++) rom.push_back((img.size()-20) >> (8*j));
    std::copy(img.begin()+20, img.end(), mem.ram.begin());
    d.rst = d.rom_load = 1;
    for (unsigned i = 0; i < 2048; ++i) {
        d.rom_index = i; d.rom_word = word(rom, i*4); tick(d);
    }
    d.rom_load = d.rst = 0;
    d.tx_ready = 1;
    if (!capture) fcntl(0, F_SETFL, fcntl(0, F_GETFL) | O_NONBLOCK);
    const std::string script = "1123";
    unsigned frame = 0, pos = 0, release = 0, ack = 0, submits = 0;
    Bytes rgb(240 * 320 * 2);
    while ((!capture && !bench) || cycles < 24000000) {
        d.key_valid = 0;
        if (release) {
            d.key_valid = 1; d.key_down = 0; d.key_code = release;
            release = 0;
        } else {
            char cmd = 0;
            if (capture) {
                if (d.pixel_valid && pos == 100 && frame < script.size()) cmd = script[frame];
            } else if (!bench && !(cycles % 256)) {
                if (read(0, &cmd, 1) == 0) return 0;
            }
            if (cmd == 'p' || cmd == 'r') d.pause_fetch = cmd == 'p';
            if (cmd >= '1' && cmd <= '3') {
                d.key_valid = d.key_down = 1;
                release = d.key_code = cmd - '0';
            }
        }
        mem.step(d);
        fetch += d.i_access; loads += d.d_access;
        ihits += d.i_hit; dhits += d.d_hit;
        if (d.trap || d.result_done) {
            std::cerr << "trap or boot error pc=" << std::hex << d.retired_pc
                      << " result=" << d.test_result << "\n";
            return 1;
        }
        if (d.dev_commit && d.dev_write) {
            if (d.dev_addr == S1_INPUT_ACK) ack++;
            if (d.dev_addr == S1_DISPLAY_SUBMIT) {
                std::cerr << "submit " << ++submits << " at " << cycles
                          << " fetch=" << fetch << " i_hits=" << ihits
                          << " loads=" << loads << " d_hits=" << dhits
                          << " reads=" << mem.reads << " fills=" << mem.fills
                          << " writes=" << mem.writes << "\n";
                if (bench) return 0;
            }
        }
        if (d.pixel_valid) {
            assert(d.frame_start == (pos == 0));
            rgb.at(pos*2) = d.pixel;
            rgb.at(pos*2+1) = d.pixel >> 8;
            if (++pos == 76800) {
                std::cout.write(reinterpret_cast<char *>(rgb.data()), rgb.size()).flush();
                if (!std::cout) return 1;
                pos = 0;
                std::cerr << "frame " << ++frame << " at " << cycles << " bursts "
                          << mem.bursts << " ack " << ack << "\n";
                assert(mem.bursts == 4800 * frame);
                if (capture && frame == script.size()+1) {
                    assert(ack == script.size()*2 && submits == frame);
                    return 0;
                }
            }
        }
        tick(d);
    }
    std::cerr << "capture timeout at " << std::hex << d.pc << "\n";
    return 1;
}

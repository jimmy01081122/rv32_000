#include "Vhead_store_top.h"
#include "verilated.h"
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string>

static vluint64_t ticks;
double sc_time_stamp() { return ticks; }
static void check(bool ok, const char* msg) {
    if (!ok) throw std::runtime_error(msg);
}

struct Pins {
    Vhead_store_top t;
    unsigned writes = 0;
    Pins() {
        t.clk=0; t.rst=1; t.run=1; t.req_ready=1; t.rsp_valid=0; t.rsp_error=0;
        t.agu_valid=0; t.disp_valid=0; t.flush_valid=0; t.retire_valid=0;
        t.incomplete=0; t.agu_fp=0; t.agu_unsigned=0; t.agu_dst=0; t.rsp_data=0;
        tick(); tick(); t.rst=0;
    }
    void settle() { t.eval(); }
    void tick() {
        settle();
        if (!t.rst && t.req_valid && t.req_ready && t.req_write) ++writes;
        ++ticks; t.clk=1; settle(); ++ticks; t.clk=0; settle();
    }
    void allocate() {
        t.disp_seq=4095; t.disp_idx=7; t.disp_valid=1; tick(); t.disp_valid=0;
    }
    void capture(unsigned size=2, unsigned offset=0, bool fp=false) {
        t.agu_valid=1; t.agu_store=1; t.agu_seq=4095; t.agu_idx=7;
        t.retire_seq=4095; t.retire_idx=7; t.incomplete=1;
        t.agu_addr=0x2000+offset; t.agu_size=size; t.agu_fp=fp;
        t.agu_data=0x82f134ab; settle();
    }
    void payload(unsigned mask, uint32_t data) {
        check(t.req_valid && t.req_write && t.req_addr==0x2000 &&
              t.req_mask==mask && t.req_data==data, "store request payload");
    }
};

// The C control must wait for head completion. D holds ownership from capture,
// including when an unrelated younger load arrives during write backpressure.
static void timing(bool candidate, unsigned size, unsigned offset, bool fp, unsigned stalls,
                   bool fault, bool delay_retirement) {
    Pins p;
    auto &t=p.t;
    p.allocate(); t.req_ready=(stalls==0); p.capture(size,offset,fp);
    check(bool(t.req_valid)==candidate,"capture timing");
    check(!t.retire_ack && t.ready,"capture acknowledged retirement or stalled AGU");
    unsigned mask=(size==0?1:size==1?3:15)<<offset;
    uint32_t data=(size==0?0xabu:size==1?0x34abu:0x82f134abu)<<(8*offset);
    if (candidate) p.payload(mask,data);
    p.tick(); t.agu_valid=0; t.incomplete=0;
    t.retire_valid=!delay_retirement || !candidate; p.settle();
    if (stalls) {
        for (unsigned i=0;i<stalls;i++) {
            p.payload(mask,data); check(!t.retire_ack,"ack under backpressure");
            if (candidate) {
                t.agu_valid=1; t.agu_store=0; t.agu_seq=0; t.agu_idx=8;
                t.agu_addr=0x3000; t.agu_data=~t.agu_data; p.settle();
                p.payload(mask,data);
            }
            p.tick();
        }
        t.agu_valid=0; t.req_ready=1; p.settle();
    }
    if (!candidate || stalls) { p.payload(mask,data); p.tick(); }
    check(p.writes==1 && t.pending_store && t.pending_seq==4095 && !t.req_valid,
          "single write ownership");
    t.rsp_valid=1; t.rsp_error=fault; p.settle();
    check(t.rsp_ready && bool(t.retire_ack)==(!fault && bool(t.retire_valid)), "response ack");
    p.tick(); t.rsp_valid=0; t.rsp_error=0; t.retire_valid=1; p.settle();
    if (fault) {
        check(!t.retire_ack && t.cmp_valid && t.cmp_error && t.cmp_cause==7 &&
              t.cmp_tval==0x2000+offset && t.cmp_seq==4095,"precise store fault");
    } else if (candidate && delay_retirement) {
        check(t.retire_ack && !t.req_valid,"saved success missing");
    }
    p.tick(); p.tick();
    check(!t.retire_ack && !t.req_valid && !t.pending_valid && p.writes==1,"duplicate write or ack");
}

static void excluded(unsigned mode) {
    Pins p; auto &t=p.t;
    if (mode!=0) p.allocate();
    if (mode==9 || mode==10) {
        t.agu_valid=1; t.agu_store=0; t.agu_seq=4094; t.agu_idx=6; t.agu_size=2;
        t.agu_addr=0x4000; p.settle(); check(t.req_valid && !t.req_write,"older load missing"); p.tick(); t.agu_valid=0;
        if (mode==10) { t.rsp_valid=1; t.rsp_error=1; p.tick(); t.rsp_valid=0; }
    }
    p.capture();
    switch (mode) {
        case 1: t.agu_idx=5; break;
        case 2: t.retire_idx=5; break;
        case 3: t.retire_seq=0; break;
        case 4: t.flush_valid=1; t.flush_seq=4094; break;
        case 5: t.run=0; break;
        case 6: t.agu_addr=0x2002; break;
        case 7: t.agu_size=1; t.agu_addr=0x2001; break;
        case 8: t.incomplete=0; break;
        case 11: t.rst=1; break;
    }
    p.settle(); check(!t.req_valid && !t.retire_ack,"excluded capture issued");
    p.tick(); check(p.writes==0,"excluded capture wrote memory");
}

int main(int argc,char** argv) {
    Verilated::commandArgs(argc,argv);
    try {
        check(argc==2,"expected model");
        bool candidate=std::string(argv[1])=="candidate";
        for (unsigned size=0;size<=2;size++)
          for (unsigned offset=0;offset<4;offset+=(1u<<size))
            for (unsigned stalls : {0u,4u})
              for (bool fault : {false,true})
                for (bool delay : {false,true})
                  timing(candidate,size,offset,false,stalls,fault,delay);
        timing(candidate,2,0,true,3,false,false);
        for (unsigned i=0;i<12;i++) excluded(i);
        std::cout << "PASS 69 cases\n";
    } catch (const std::exception& e) { std::cerr<<"FAIL "<<e.what()<<"\n"; return 1; }
}

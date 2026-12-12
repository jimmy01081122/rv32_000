#include "Vincoming_top.h"
#include <iostream>
#include <stdexcept>
#include <string>

double sc_time_stamp() { return 0.0; }
static void edge(Vincoming_top& t) { t.clk=0; t.eval(); t.clk=1; t.eval(); t.clk=0; t.eval(); }
static void check(bool ok, const std::string& msg) { if (!ok) throw std::runtime_error(msg); }

int main() {
    for (int fp=0; fp<2; ++fp) {
        for (std::string mode : {"direct","other_bank","other_phys","no_dest","closed","old_seq","other_slot",
                                 "busy","fault","killed","competing_exception"}) {
            Vincoming_top t;
            t.rst=1; t.open_head=1; t.request=0; t.response=0; t.error=0; t.flush=0;
            t.fp=fp; t.no_dst=(mode=="no_dest"); t.load_tag=0x122; t.head_tag=t.load_tag;
            t.flush_tag=0x111; t.test_addr=0x80001000; t.word=0xffff8001;
            t.collision=0; t.other_bank=0; t.different_phys=0; t.misaligned=0; edge(t);
            t.rst=0; t.request=1; t.eval(); check(t.req_valid,mode+" request"); edge(t);
            if (mode=="competing_exception") {
                t.load_tag=0x133; t.misaligned=1; edge(t);
            }
            t.request=0; t.response=1; t.error=(mode=="fault"); t.flush=(mode=="killed");
            t.collision=(mode=="busy" || mode=="other_bank" || mode=="other_phys" || mode=="no_dest");
            t.other_bank=(mode=="other_bank"); t.different_phys=(mode=="other_phys");
            t.open_head=(mode!="closed");
            if (mode=="old_seq") t.head_tag^=16;
            if (mode=="other_slot") t.head_tag^=1;
            t.eval();
            bool direct=(mode=="direct" || mode=="other_bank" || mode=="other_phys" || mode=="no_dest");
            check(t.rsp_ready && t.incoming==direct,mode+" response decision");
            check(t.test_cmp==(direct || mode=="competing_exception"),mode+" completion arbitration");
            if (direct) check(!t.fault && t.value==t.word,mode+" data");
            if (mode=="competing_exception") check(t.fault,mode+" prior fault lost");
            edge(t); t.response=0; t.flush=0; t.eval();
            bool fallback=!direct && mode!="killed";
            check(t.test_cmp==fallback && t.buffered==(fallback && !t.error),mode+" buffered path");
            if (fallback) check(t.fault==t.error && (t.error || t.value==t.word),mode+" buffered data");
            edge(t); check(!t.test_cmp && !t.buffered,mode+" duplicate result");
            std::cout << (fp?"FP ":"INT ") << mode << " PASS\n";
        }
    }
}

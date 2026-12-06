// Passive observer on the frozen C model. A tick is the rising edge after low eval.
#pragma once
#include "core_roi_profile.h"
#include <cstdlib>
#include <stdexcept>

namespace ResponseEligibility {
using CoreRoi::bits;

struct Event {
    uint64_t edge;
    unsigned tag, head_tag, pc, insn, addr, raw, data, phys;
    bool writes, fp;
};

inline uint32_t load_value(uint32_t word, uint32_t address, uint32_t insn) {
    unsigned size = (insn >> 12) & 3;
    if (size == 2) return word;
    if (size > 2) throw std::runtime_error("unsupported load width");
    unsigned width = size == 0 ? 8 : 16;
    unsigned mask = (1u << width) - 1;
    unsigned value = (word >> (8*(address & 3))) & mask;
    bool negative = !(insn & (1u << 14)) && (value & (1u << (width-1)));
    return negative ? (value | ~mask) : value;
}

class Observer {
    std::map<std::string, uint64_t> counts, saved;
    std::string directory;
    std::ofstream samples;
    bool whole, pending = false, completing = false;
    Event expected{}, commit{};

    static bool collides(const uint32_t* bus, unsigned domain, unsigned phys) {
        return bits(bus,154,1) && bits(bus,137,1) &&
               bits(bus,135,2) == domain && bits(bus,129,6) == phys;
    }
    static void check(bool ok, const char* message, uint64_t edge) {
        if (!ok) throw std::runtime_error(std::string(message) + " at edge " + std::to_string(edge));
    }
    void record(const Event& e, const char* reason) {
        ++counts[reason];
        if (!whole && saved[reason]++ >= 4) return;
        samples << e.edge << ',' << reason << ',' << e.tag << ',' << e.head_tag << ',' << e.pc << ',' << e.insn
                << ',' << e.addr << ',' << e.raw << ',' << e.phys << '\n';
    }

public:
    explicit Observer(const char* out) : directory(out ? out : ""), whole(std::getenv("LOAD_EDGES_WHOLE") != nullptr) {
        if (directory.empty()) throw std::runtime_error("missing output directory");
        samples.exceptions(std::ios::badbit | std::ios::failbit);
        samples.open(directory+"/responses.csv");
        samples << "edge,class,tag,head_tag,pc,insn,addr,raw,phys\n";
    }

    template<class T> void sample(const T& t, bool roi, uint64_t edge) {
#define CORE(n) t.rv32_ooo_core__DOT__##n
#define LSU(n) CORE(u_lsu__DOT__##n)
#define ROB(n) CORE(u_rob__DOT__##n)
        const auto* bus = CORE(ld_cmp);
        const auto* head = ROB(head_entry);
        completing = pending;
        if (pending) {
            commit = expected;
            pending = false;
            check(edge == commit.edge+1 && ROB(retire_buffered_load) && bits(head,227,16) == commit.tag &&
                  bits(bus,154,1) && bits(bus,138,16) == commit.tag && !bits(bus,96,1) &&
                  bits(bus,97,32) == commit.data && bits(bus,137,1) == commit.writes,
                  "next-edge registered C completion", edge);
            if (commit.writes) {
                check(bits(bus,135,2) == (commit.fp ? 2u : 1u) && bits(bus,129,6) == commit.phys,
                      "next-edge destination", edge);
            }
        }
        if (!whole && !roi) return;
        ++counts["roi_cycles"];
        if (!(t.dmem_rsp_valid && t.dmem_rsp_ready)) return;
        ++counts["accepted_responses"];
        check(LSU(in_flight_valid), "response without owner", edge);
        if (LSU(in_flight_is_store)) { ++counts["store_response"]; return; }
        const auto* req = LSU(in_flight_load_req);
        unsigned tag = LSU(in_flight_rob_tag), insn = bits(req,337,32), pc = bits(req,369,32);
        unsigned head_tag = bits(head,227,16);
        bool fp = (insn & 127) == 7, writes = bits(req,241,1);
        Event e{edge, tag, head_tag, pc, insn, LSU(in_flight_addr), t.dmem_rsp_rdata, 0,
                bits(req,228,6), writes, fp};
        check((fp || (insn & 127) == 3) && tag == bits(req,284,16), "in-flight load identity", edge);
        const bool match = ROB(rob_head_valid) && tag == head_tag;
        const bool head_load_wait = match && !ROB(current_state) && bits(head,101,1) && !ROB(rob_head_completed)
                                    && !ROB(can_retire);
        if (head_load_wait) ++counts["matched_head_response"];
        if (t.rst || CORE(flush_valid) || LSU(kill_in_flight) || ROB(current_state)) record(e,"reset_recovery_flush_kill");
        else if (t.dmem_rsp_error) record(e,"error_response");
        else if (!match) record(e,"not_head");
        else if (!head_load_wait || bits(head,97,1) || bits(head,100,1)) record(e,"head_state_blocked");
        else {
            check(pc == bits(head,195,32) && insn == bits(head,163,32) &&
                  bits(head,135,20) == bits(req,222,20), "ROB/request metadata", edge);
            check(writes == (fp || ((insn >> 7) & 31) != 0), "architectural destination", edge);
            if (writes) check(bits(req,239,2) == (fp ? 2u : 1u), "physical bank", edge);
            unsigned domain = fp ? 2u : 1u;
            bool same_dest = writes && (collides(CORE(int_cmp),domain,e.phys) || collides(CORE(fp_cmp_q),domain,e.phys));
            if (bits(bus,154,1) || CORE(__Vcellinp__u_fp_prf__wr1_en) || CORE(__Vcellinp__u_int_prf__wr1_en))
                record(e,"lsu_completion_busy");
            else if (same_dest) record(e,"other_writer_same_destination");
            else {
                e.data = load_value(e.raw,e.addr,e.insn);
                record(e, writes ? (fp ? "eligible_fp" : "eligible_int") : "eligible_x0");
                expected = e;
                pending = true;
            }
        }
#undef ROB
#undef LSU
#undef CORE
    }

    template<class T> void finish(const T& t, bool retired, unsigned pc, unsigned insn) {
        if (!completing) return;
        const auto* tr = t.commit_trace;
        check(retired && !bits(tr,342,1) && pc == commit.pc && insn == commit.insn &&
              bits(tr,213,1) == (commit.writes && !commit.fp) && bits(tr,175,1) == commit.fp,
              "registered retirement identity", commit.edge+1);
        if (commit.writes)
            check(bits(tr,commit.fp ? 170 : 208,5) == ((insn>>7)&31) &&
                  bits(tr,commit.fp ? 138 : 176,32) == commit.data, "registered retirement value", commit.edge+1);
        ++counts["next_edge_confirmed"];
        completing = false;
    }
    void save() {
        if (pending || completing) throw std::runtime_error("unfinished response");
        std::ofstream out;
        out.exceptions(std::ios::badbit | std::ios::failbit);
        out.open(directory+"/counts.csv");
        out << "name,count\n";
        for (const auto& kv : counts) out << kv.first << ',' << kv.second << '\n';
        samples.close();
    }
};
}

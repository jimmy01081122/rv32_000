// Passive C-model edge observer. A tick names the rising edge after low-phase eval.
#pragma once
#include "core_roi_profile.h"
#include <algorithm>
#include <array>
#include <fstream>
#include <stdexcept>

namespace LoadEdges {
using CoreRoi::bits;
using Tick = int64_t;

struct Writer {
    Tick allocated = -1, ready = -1;
};
struct Dependency {
    int reg = 0;
    Tick allocated = -1;
};
struct Entry {
    uint32_t pc = 0, insn = 0;
    unsigned tag = 0;
    Tick dispatch = -1, issue = -1, wb = -1, response = -1, last_ready = -1;
    int dest = -1;
    unsigned pending = 0;
    bool load_input = false, fp_iq = false, forwarded = false;
    std::array<Dependency,3> deps{};
};

class Observer {
    std::array<Entry,16> rob{};
    // A valid record is the most recent load writer of this (domain,phys) pair.
    std::array<Writer,128> writers{};
    std::map<std::string,uint64_t> counts;
    std::map<std::string,unsigned> samples;
    std::ofstream examples;
    std::string directory;
    bool active = false, whole, intake_int = false, intake_fp = false, blocked_head = false;
    Tick now = 0;
    unsigned head_tag = 0;

    static bool load(uint32_t insn) { return (insn & 127) == 3 || (insn & 127) == 7; }
    void check(bool ok, const char* msg) const {
        if (!ok) throw std::runtime_error(std::string(msg) + " at edge " + std::to_string(now));
    }
    Entry& entry(unsigned tag) {
        Entry& e = rob[tag & 15];
        check(e.dispatch >= 0 && e.tag == tag, "unknown ROB generation");
        return e;
    }
    void count(const std::string& name, uint64_t add = 1) { counts[name] += add; }

    void allocate(const uint32_t* u, unsigned tag, bool fp) {
        Entry& e = rob[tag & 15];
        e = Entry{};
        e.pc = bits(u,273,32); e.insn = bits(u,241,32);
        e.dispatch = now; e.tag = tag; e.fp_iq = fp;
        check(bits(u,188,16) == tag, "dispatch tag");
        for (unsigned i = 0; i < (fp ? 3u : 2u); ++i) {
            unsigned low = 166 - 10*i;
            unsigned kind = bits(u,low+7,3);
            if (kind != 1 && kind != 2) continue;
            int reg = (kind-1)*64 + bits(u,low+1,6);
            const auto& w = writers[reg];
            if (w.allocated < 0) continue;
            e.load_input = true;
            if (w.ready >= 0 && w.ready < now) {
                e.last_ready = std::max(e.last_ready,w.ready);
            } else {
                e.deps[e.pending++] = {reg,w.allocated};
            }
        }
        if (bits(u,145,1)) {
            unsigned domain = bits(u,143,2);
            check(domain == 1 || domain == 2, "destination domain");
            e.dest = (domain-1)*64 + bits(u,132,6);
            writers[e.dest] = Writer{};
            if (load(e.insn)) writers[e.dest].allocated = now;
        }
    }
    bool sources_ready(const Entry& e, Tick& last) const {
        last = e.last_ready;
        for (unsigned i=0; i<e.pending; ++i) {
            const auto& dep = e.deps[i];
            const auto& w = writers[dep.reg];
            check(w.allocated == dep.allocated, "source remapped before issue");
            if (w.ready < 0) return false;
            last = std::max(last,w.ready);
        }
        return true;
    }
    void issue(const uint32_t* req) {
        auto& e = entry(bits(req,284,16));
        check(e.issue < 0 && e.pc == bits(req,369,32) && e.insn == bits(req,337,32), "EX0 capture");
        e.issue = now;
        if (e.load_input) {
            Tick last;
            check(sources_ready(e,last) && last >= 0 && last <= now, "issue before load result");
            e.last_ready = last;
        }
    }
    void example(const Entry& e, const std::string& kind) {
        if (samples[kind]++ < 4)
            examples << kind << ',' << e.tag << ',' << e.pc << ',' << e.insn << ',' << e.dispatch
                     << ',' << e.response << ',' << e.wb << ',' << e.last_ready << ',' << e.issue << ',' << now << '\n';
    }

public:
    explicit Observer(const char* path) : directory(path ? path : ""), whole(std::getenv("LOAD_EDGES_WHOLE") != nullptr) {
        if (!directory.empty()) {
            examples.exceptions(std::ios::badbit | std::ios::failbit);
            examples.open(directory + "/examples.csv");
            examples << "kind,tag,pc,insn,dispatch,load_response,load_wb,last_source_load_wb,issue,retire\n";
        }
    }
    template<class T> void sample(const T& t, bool roi, Tick tick) {
        if (directory.empty()) return;
        now = tick; active = roi || whole;
#define CORE(name) t.rv32_ooo_core__DOT__##name
#define LSU(name) t.rv32_ooo_core__DOT__u_lsu__DOT__##name
        if (active) count("roi_cycles");
        if (t.dmem_rsp_valid && t.dmem_rsp_ready && LSU(in_flight_valid) &&
            !LSU(in_flight_is_store) && !LSU(kill_in_flight) && !t.dmem_rsp_error)
            entry(LSU(in_flight_rob_tag)).response = now;

        const auto* bus = CORE(ld_cmp);
        if (bits(bus,154,1) && (LSU(fwd_reg_ack) || (LSU(rsp_buf_ack) && !LSU(rsp_buf_is_store) && !LSU(rsp_buf_error)))) {
            auto& e = entry(bits(bus,138,16));
            check(load(e.insn) && e.wb < 0, "load writeback identity");
            e.wb = now; e.forwarded = LSU(fwd_reg_ack);
            check(e.forwarded || (e.response >= 0 && e.response < now), "external load without response");
            if (e.dest >= 0) {
                check(bits(bus,137,1) && (bits(bus,135,2)-1)*64+bits(bus,129,6) == unsigned(e.dest)
                      && writers[e.dest].allocated == e.dispatch, "load destination mismatch");
                writers[e.dest].ready = now;
            }
        }
        if (CORE(rob_alloc_valid) && CORE(rob_alloc_ready) && !CORE(flush_valid))
            allocate(CORE(fp_disp_valid) ? CORE(fp_disp_uop) : CORE(int_disp_uop), CORE(rob_alloc_tag), CORE(fp_disp_valid));
        const auto* head = CORE(u_rob__DOT__head_entry);
        head_tag = bits(head,227,16);
        blocked_head = active && CORE(u_rob__DOT__rob_head_valid) && !CORE(u_rob__DOT__current_state) &&
                       !CORE(u_rob__DOT__can_retire) && !CORE(u_rob__DOT__rob_head_completed) &&
                       !(CORE(sq_retire_valid) && !CORE(sq_retire_ack));
        intake_int = !CORE(flush_valid) && CORE(ex0_in_ready);
        intake_fp = !CORE(flush_valid) && CORE(fp_ex0_in_ready);
#undef LSU
#undef CORE
    }
    template<class T> void finish(const T& t, bool retired, uint32_t pc, uint32_t insn) {
        if (directory.empty()) return;
#define CORE(name) t.rv32_ooo_core__DOT__##name
        if (intake_int && CORE(int_ex0_valid_q)) issue(CORE(int_ex0_req_q));
        if (intake_fp && CORE(fp_ex0_valid_q)) issue(CORE(fp_ex0_req_q));
#undef CORE
        if (blocked_head) {
            auto& e = entry(head_tag);
            if (load(e.insn)) count("head_load_wait");
            if (e.pending) {
                if (e.issue >= 0 && e.issue < now) count("head_dep_after_issue");
                else {
                    Tick last;
                    bool ready = e.issue == now || sources_ready(e,last);
                    if (e.issue == now) last=e.last_ready;
                    if (!ready) count("head_dep_before_wb");
                    else if (last == now) count("head_dep_wb_edge");
                    else count(e.issue == now ? "head_dep_issue_edge" : "head_dep_ready_wait");
                }
            }
        }
        if (!active || !retired) return;
        auto& e = entry(head_tag);
        check(pc == e.pc && insn == e.insn, "registered retirement");
        count("retired");
        if (load(insn)) {
            check(e.issue >= 0 && e.wb >= e.issue && now >= e.wb, "load lifetime");
            count("retired_loads");
            count(e.forwarded ? "forwarded_loads" : "external_loads");
            if (!e.forwarded) count("external_response_to_wb_cycles",e.wb-e.response);
            count("load_wb_to_retire_cycles",now-e.wb);
            if (now == e.wb) count("load_retired_on_wb");
            example(e,e.forwarded ? "forwarded_load" : "external_load");
        }
        if (e.load_input && e.issue >= 0) {
            count("load_consumers");
            if (!e.pending) {count("already_ready_at_dispatch"); return;}
            count("waiting_at_dispatch_including_wb_edge");
            auto gap = e.issue-e.last_ready;
            count("wb_to_issue_cycles",gap);
            count("issue_to_retire_cycles",now-e.issue);
            count(gap == 0 ? "gap_0" : gap == 1 ? "gap_1" : gap == 2 ? "gap_2" : "gap_3plus");
            count(e.fp_iq ? "fp_consumers" : "int_consumers");
            example(e,e.fp_iq ? "waiting_fp_consumer" : "waiting_int_consumer");
        }
    }
    void save() {
        if (directory.empty()) return;
        std::ofstream out;
        out.exceptions(std::ios::badbit | std::ios::failbit);
        out.open(directory + "/counts.csv");
        out << "name,count\n";
        for (const auto& row:counts) out << row.first << ',' << row.second << '\n';
        examples.close();
    }
};
}

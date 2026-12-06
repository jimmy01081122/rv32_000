// Directed controls perturb only the passive observer's view of one settled edge.
// Restore the model member before the simulator samples memory or raises the clock.
#pragma once
#include "eligibility.h"

template<class T>
void probe_edge(ResponseEligibility::Observer& observer, T& t, bool roi, uint64_t edge) {
    static const uint64_t target = std::stoull(std::getenv("PROBE_EDGE"));
    static const std::string mode = std::getenv("PROBE_MODE");
    if (edge != target) { observer.sample(t,roi,edge); return; }
    auto sample_as = [&](auto& signal, uint32_t value) {
        const auto original = signal;
        signal = value;
        observer.sample(t,roi,edge);
        signal = original;
    };
#define CORE(n) t.rv32_ooo_core__DOT__##n
    auto* head = CORE(u_rob__DOT__head_entry);
    if (mode == "other_sequence") sample_as(head[7],head[7] ^ (1u<<7));
    else if (mode == "head_exception") sample_as(head[3],head[3] | (1u<<1));
    else if (mode == "flush") sample_as(CORE(flush_valid),1);
    else if (mode == "killed") sample_as(CORE(u_lsu__DOT__kill_in_flight),1);
    else if (mode == "not_ready") sample_as(t.dmem_rsp_ready,0);
    else if (mode == "error") sample_as(t.dmem_rsp_error,1);
    else if (mode == "completion_busy") sample_as(CORE(ld_cmp)[4],1u<<26);
    else if (mode == "int_lane_busy") sample_as(CORE(__Vcellinp__u_int_prf__wr1_en),1);
    else if (mode == "fp_lane_busy") sample_as(CORE(__Vcellinp__u_fp_prf__wr1_en),1);
    else if (mode == "int_collision" || mode == "fp_collision" || mode == "independent_write") {
        unsigned phys = CoreRoi::bits(CORE(u_lsu__DOT__in_flight_load_req),228,6);
        unsigned domain = mode == "fp_collision" ? 2 : 1;
        if (mode == "independent_write") phys ^= 1;
        uint32_t control = (1u<<26) | (1u<<9) | (domain<<7) | (phys<<1);
        if (domain==2) sample_as(CORE(fp_cmp_q)[4],control);
        else sample_as(CORE(int_cmp)[4],control);
    } else throw std::runtime_error("unknown directed probe "+mode);
#undef CORE
}

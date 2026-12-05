"""Reconcile the 27 observer runs against the scored C baseline and two direct waveform controls."""
import argparse
import csv
import importlib.util
import json
from collections import Counter
from pathlib import Path
from statistics import mean

from controls import check_controls, csv_counts
from run import C_REVIEW, HERE, REF, ROOT, read, records, require, sha

RAW = ('counts.csv', 'examples.csv', 'dut.log', 'profile.json', 'memory.json')
WAITING = 'waiting_at_dispatch_including_wb_edge'
HEAD = ['head_dep_' + suffix for suffix in ('before_wb', 'wb_edge', 'ready_wait', 'issue_edge', 'after_issue')]


def review_case(out, row):
    folder = out/row['family']/row['name']
    counts = csv_counts(folder/'counts.csv')
    profile = read(folder/'profile.json')
    memory = read(folder/'memory.json')
    part = Counter(profile['cycle_partition'])
    phases = profile['load_head_wait_phases']
    retired = Counter(profile['retired_classes'])
    def check(ok, detail):
        require(ok, f"{row['name']}: {detail}")

    raw_hashes = {name:sha(folder/name) for name in RAW}
    for name, digest in [('dut.log',row['execution']['log_sha256']), ('profile.json',row['profile_sha256']),
                         ('memory.json',row['memory_audit_sha256'])]:
        check(raw_hashes[name] == digest, name)
    check(sha(REF/row['family']/row['name']/'input.elf') == row['elf_sha256'], 'scored ELF')
    check(row['passed'] and row['cycles'] == counts['roi_cycles'] == profile['cycles'] == sum(part.values()), 'ROI')
    check(memory['fixed_time'] and all(memory[k] == 10000 for k in
          ('core_period_ps','imem_response_ps','imem_interval_ps','dmem_response_ps')), 'memory timing')
    check(profile['trace_mismatches'] == profile['layout_mismatches'] == 0, 'retire layout')
    check(all(v >= 0 for v in counts.values()), 'negative count')
    check(counts['retired'] == part['retired_body']+part['retired_marker'], 'retired')
    check(counts['retired_loads'] == retired['int_load']+retired['fp_load']
          == counts['forwarded_loads'] + counts['external_loads'], 'load count')
    check(counts['head_load_wait'] == part['head_wait_int_load']+part['head_wait_fp_load']
          == sum(phases.values()), 'load head wait')
    check(counts['external_response_to_wb_cycles'] >= counts['external_loads'], 'response order')
    check(counts['load_retired_on_wb'] <= counts['retired_loads'], 'load same-edge retirement')
    check(counts[WAITING]+counts['already_ready_at_dispatch'] == counts['load_consumers'] <= counts['retired'], 'consumers')
    check(counts[WAITING] == counts['int_consumers']+counts['fp_consumers']
          == sum(counts[k] for k in ('gap_0','gap_1','gap_2','gap_3plus')), 'issue histogram')
    check(counts['wb_to_issue_cycles'] >= counts['gap_1']+2*counts['gap_2']+3*counts['gap_3plus'], 'issue edges')
    check(sum(counts[k] for k in HEAD) <= sum(v for k,v in part.items() if k.startswith('head_wait_')),
          'dependent head wait')
    with (folder/'examples.csv').open() as source:
        examples = list(csv.DictReader(source))
    sample_counts = Counter(e['kind'] for e in examples)
    for kind, key in [('external_load','external_loads'), ('forwarded_load','forwarded_loads'),
                      ('waiting_int_consumer','int_consumers'), ('waiting_fp_consumer','fp_consumers')]:
        check(sample_counts[kind] == min(counts[key], 4), kind)
    for e in examples:
        dispatch, response, wb, last, issue, retire = [int(e[k]) for k in
            ('dispatch','load_response','load_wb','last_source_load_wb','issue','retire')]
        check(0 <= dispatch <= issue <= retire, 'sample issue')
        if e['kind'] in ('forwarded_load','external_load'):
            check(issue <= wb <= retire and (e['kind'] != 'external_load' or issue <= response < wb), 'sample load')
        else:
            check(dispatch <= last <= issue, 'sample load consumer')
    return dict(name=row['name'], family=row['family'], elf_sha256=row['elf_sha256'], raw_sha256=raw_hashes,
                counts=dict(counts), load_head_phases=phases, cycle_partition=dict(part))


def family_summary(cases):
    total = Counter()
    fractions = []
    for case in cases:
        c = Counter(case['counts'])
        total.update(c)
        p = Counter(case['cycle_partition'])
        selected = {k:c[k] for k in [*HEAD, 'head_load_wait']}
        selected['head_dep_through_issue'] = sum(c[k] for k in HEAD[:-1])
        selected.update(case['load_head_phases'])
        selected.update({k:p[k] for k in ('store_ack_wait','rob_empty','recovery')})
        fractions.append({k:100*v/c['roi_cycles'] for k,v in selected.items()})
    pairs = dict(external_response_to_wb=('external_response_to_wb_cycles','external_loads'),
                 load_wb_to_retire=('load_wb_to_retire_cycles','retired_loads'),
                 consumer_wb_to_issue=('wb_to_issue_cycles',WAITING),
                 consumer_issue_to_retire=('issue_to_retire_cycles',WAITING))
    return dict(workloads=len(cases), totals=dict(total),
                equal_workload_mean_roi_pct={k:mean(r.get(k,0) for r in fractions)
                                             for k in sorted(set().union(*fractions))},
                pooled_mean_cycles={k:total[n]/total[d] for k,(n,d) in pairs.items()},
                pooled_waiting_consumer_gap_pct={k:100*total[k]/total[WAITING] for k in ('gap_0','gap_1','gap_2','gap_3plus')},
                pooled_load_retired_on_wb_pct=100*total['load_retired_on_wb']/total['retired_loads'])


def review(out):
    reference = read(C_REVIEW)
    contract = read(ROOT/'experiments/lsu-c-head-v1/manifest.json')
    for n,v in {**contract['candidate_rtl_files_sha256'], **contract['simulation_inputs_sha256']}.items():
        require(sha(ROOT/n) == v, n)
    receipt = read(out/'build.json')
    require(sha(out/'control') == receipt['control_sha256'] == reference['provenance']['normal_simulator_sha256'],
            'original C executable')
    require(sha(out/'observer') == receipt['observer_sha256'] and sha(out/'sim_main.cpp') == receipt['injected_sha256'],
            'instrumented harness')
    require(receipt['source_commit'] == reference['source_commit'], 'C source')
    for p in (ROOT/'sim/tb/sim_main.cpp', HERE/'run.py', HERE/'load_edges.h'):
        require(sha(p) == receipt['inputs'][str(p.relative_to(ROOT))], p)
    controls = check_controls(out/'controls')
    require(controls == read(out/'controls/review.json'), 'waveform control receipt')
    cases = [review_case(out,r) for r in records()]
    sizes = Counter(c['family'] for c in cases)
    require(sizes == {'fp32':8,'embench':19}, 'benchmark corpus')
    return dict(source_commit=receipt['source_commit'], core_period_ps=10000, memory_ps=10000,
                reference_sha256=sha(C_REVIEW), reference_measurement_sha256=sha(REF/'summary.json'),
                build_receipt_sha256=sha(out/'build.json'), waveform_controls=controls,
                families={k:family_summary([c for c in cases if c['family'] == k]) for k in sorted(sizes)},
                cases=cases)


def archive(out, destination, cases):
    spec = importlib.util.spec_from_file_location('checkpoint', ROOT/'experiments/lsu-d-head-store-v1/checkpoint.py')
    checkpoint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checkpoint)
    files = [out/name for name in ('control','observer','build.json','compiler.log','sim_main.cpp')]
    files.extend(p for p in (out/'controls').rglob('*') if p.is_file())
    files.extend(out/c['family']/c['name']/name for c in cases for name in RAW)
    require(not (destination/'observation.tar.gz').exists(), 'archive already exists')
    checkpoint.pack(out, destination, 'observation', files)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='raw observer run or extracted observation')
    parser.add_argument('--output', type=Path, required=True, help='output review JSON')
    parser.add_argument('--archive-dir', type=Path)
    args = parser.parse_args()
    result = review(args.out.resolve())
    if args.archive_dir:
        archive(args.out.resolve(), args.archive_dir, result['cases'])
    args.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')

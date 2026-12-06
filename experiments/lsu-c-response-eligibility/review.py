"""Review response-edge opportunities at the fixed C operating point and archive raw evidence."""
import argparse
import hashlib
import importlib.util
import json
import tarfile
from collections import Counter
from pathlib import Path
from statistics import geometric_mean, mean

from observe import C_REVIEW, HERE, MODEL, PREVIOUS, ROOT, read, records, require, sha
from run import REF
from controls import csv_counts
import wavecheck
import probes

PRIOR = ROOT/'docs/evidence/lsu-c-load-dependencies'
RAW = ('dut.log','memory.json','profile.json','counts.csv','responses.csv')
ELIGIBLE = ('eligible_int','eligible_fp','eligible_x0')
EXCLUDED = ('reset_recovery_flush_kill','error_response','not_head','head_state_blocked',
            'lsu_completion_busy','other_writer_same_destination')
OUTCOMES = (*ELIGIBLE,*EXCLUDED)


def provenance(out):
    c = read(C_REVIEW)
    manifest = read(HERE.parent/'lsu-c-head-v1/manifest.json')
    for path,digest in {**manifest['candidate_rtl_files_sha256'],**manifest['simulation_inputs_sha256']}.items():
        require(sha(ROOT/path) == digest, path)
    b = read(out/'build.json')
    require(b['source_commit'] == c['source_commit'] and
            sha(out/'control') == b['control_sha256'] == c['provenance']['normal_simulator_sha256'], 'C control')
    require(b['observer_sha256'] == sha(out/'observer') and b['injected_sha256'] == sha(out/'sim_main.cpp'), 'instrumentation')
    with tarfile.open(PRIOR/'observation.tar.gz','r:gz') as prior_archive:
        old = prior_archive.extractfile('build.json').read()
    require(hashlib.sha256(old).hexdigest() == read(PRIOR/'review.json')['build_receipt_sha256'],'previous C build')
    shared = json.loads(old)['inputs']
    model_inputs = {p for p in shared if p.startswith(str(MODEL.relative_to(ROOT))+'/')}
    source_inputs = {str(p.relative_to(ROOT)) for p in
                     (ROOT/'sim/tb/sim_main.cpp', HERE/'eligibility.h', HERE/'observe.py', PREVIOUS/'run.py')}
    require(set(b['inputs']) == model_inputs | source_inputs, 'model or harness inputs missing')
    for path,digest in b['inputs'].items():
        if path.startswith(str(MODEL.relative_to(ROOT))+'/'):
            require(shared[path] == digest,path)
        else:
            require(sha(ROOT/path) == digest,path)
    return c


def case_review(out, reference, prior):
    family,name=reference['family'],reference['name']
    folder=out/family/name
    def check(ok, detail):
        require(ok, f'{family}/{name}: {detail}')
    files={n:sha(folder/n) for n in RAW}
    for n,key in [('profile.json','profile_sha256'),('memory.json','memory_audit_sha256')]:
        check(files[n] == reference[key] == prior['raw_sha256'][n],n)
    check(files['dut.log'] == reference['execution']['log_sha256'] == prior['raw_sha256']['dut.log'],'stdout')
    check(sha(REF/family/name/'input.elf') == reference['elf_sha256'] == prior['elf_sha256'],'ELF')
    c=csv_counts(folder/'counts.csv')
    p=read(folder/'profile.json')
    m=read(folder/'memory.json')
    check(reference['passed'] and m['fixed_time'] and all(m[k]==10000 for k in
          ('core_period_ps','imem_response_ps','imem_interval_ps','dmem_response_ps')),'fixed-time service')
    check(p['trace_mismatches'] == p['layout_mismatches'] == 0 and
          p['cycles']==reference['cycles']==c['roi_cycles']==prior['counts']['roi_cycles'],'ROI')
    check(set(c) <= set(OUTCOMES) | {'accepted_responses','store_response','matched_head_response','next_edge_confirmed','roi_cycles'}
          and all(n>=0 for n in c.values()),'counter definitions')
    eligible=sum(c[k] for k in ELIGIBLE)
    own=p['load_head_wait_phases'].get('own_external_inflight',0)
    check(c['matched_head_response']==own==prior['load_head_phases'].get('own_external_inflight',0),'head in flight')
    check(eligible == c['next_edge_confirmed'] <= own <= c['roi_cycles'],'confirmed responses')
    check(sum(c[k] for k in OUTCOMES)+c['store_response']==c['accepted_responses']<=c['roi_cycles'],'response partition')
    samples=wavecheck.read_examples(folder)
    freq=Counter(r['class'] for r in samples)
    check(freq==Counter({k:min(4,c[k]) for k in OUTCOMES}), 'sample coverage')
    for r in samples:
        check((r['insn'] & 127) in (3,7),'load opcode')
        if r['class'] in ELIGIBLE:
            check(r['head_tag']==r['tag'],'full head tag')
            domain='eligible_fp' if r['insn'] & 127 == 7 else 'eligible_int' if (r['insn']>>7 & 31) else 'eligible_x0'
            check(domain==r['class'], 'destination class')
    return dict(family=family,name=name,elf_sha256=reference['elf_sha256'],raw_sha256=files,counts=dict(c),
                own_inflight_head_cycles=own,eligible=eligible,eligible_roi_pct=round(100*eligible/c['roi_cycles'],9))


def aggregate(cases,original):
    sums=Counter()
    for row in cases: sums.update(row['counts'])
    ratios=[r['eligible']/r['counts']['roi_cycles'] for r in cases]
    sensitivity=geometric_mean(1/(1-f) for f in ratios)
    eligible=sum(sums[k] for k in ELIGIBLE)
    load_responses=sums['accepted_responses']-sums['store_response']
    return dict(workloads=len(cases),totals=dict(sums),eligible=eligible,accepted_load_responses=load_responses,
                pooled_eligible_pct_of_accepted_load_responses=round(100*eligible/load_responses,9),
                equal_workload_mean_roi_pct=round(100*mean(ratios),9),
                equal_workload_roi_pct_by_destination={k:round(100*mean(r['counts'].get(k,0)/r['counts']['roi_cycles']
                                                        for r in cases),9) for k in ELIGIBLE},
                one_cycle_subtraction_ratio_to_C=round(sensitivity,9),
                one_cycle_subtraction_ratio_to_original=round(original*sensitivity,9))


def review(out):
    c=provenance(out)
    controls=wavecheck.verify(out)
    require(controls==read(out/'controls/review.json'),'directed waveforms')
    altered=probes.check(out)
    require(altered==read(out/'probes/review.json'),'guard controls')
    old={(r['family'],r['name']):r for r in read(PRIOR/'review.json')['cases']}
    cases=[case_review(out,row,old[row['family'],row['name']]) for row in records()]
    require(Counter(r['family'] for r in cases)=={'embench':19,'fp32':8},'corpus')
    return dict(source_commit=c['source_commit'],core_period_ps=10000,memory_ps=10000,
                build_receipt_sha256=sha(out/'build.json'),c_reference_sha256=sha(C_REVIEW),
                c_measurement_sha256=sha(REF/'summary.json'),prior_load_review_sha256=sha(PRIOR/'review.json'),
                controls=controls,guard_probes=altered,cases=cases,
                families={f:aggregate([r for r in cases if r['family']==f],c['relative_to_original'][f])
                          for f in ('embench','fp32')})


def archive(out, dest, cases):
    spec=importlib.util.spec_from_file_location('checkpoint', HERE.parent/'lsu-d-head-store-v1/checkpoint.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    files=[out/n for n in ('build.json','control','observer','sim_main.cpp')]
    files.extend(out/r['family']/r['name']/n for r in cases for n in RAW)
    for directory in ('controls','probes'):
        files.extend(p for p in (out/directory).rglob('*') if p.is_file())
    require(not (dest/'responses.tar.gz').exists(),'archive already exists')
    module.pack(out,dest,'responses',files)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--archive-dir',type=Path)
    args=parser.parse_args()
    report=review(args.out.resolve())
    if args.archive_dir: archive(args.out.resolve(),args.archive_dir,report['cases'])
    args.output.write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')

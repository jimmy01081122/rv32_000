"""Relink the passive response observer and replay the scored C workload commands."""
import argparse
import concurrent.futures
import json
import sys
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent/'lsu-c-load-dependencies'
sys.path.insert(0, str(PREVIOUS))
from run import C_REVIEW, MODEL, ROOT, measure, read, records, require, sha


def build(out):
    out.mkdir(parents=True, exist_ok=False)
    contract = read(HERE.parent/'lsu-c-head-v1/manifest.json')
    for name, digest in {**contract['candidate_rtl_files_sha256'], **contract['simulation_inputs_sha256']}.items():
        require(sha(ROOT/name) == digest, name)
    harness = ROOT/'sim/tb/sim_main.cpp'
    text = harness.read_text()
    hooks = [('include "core_roi_profile.h"', '#include "eligibility.h"', False),
             ('    CoreRoi::Profile core_roi;', '    ResponseEligibility::Observer responses(std::getenv("LOAD_EDGES_OUT"));', False),
             ('        // Sample memory requests from core', '        responses.sample(*top, fp_roi.active, cycles);', True),
             ('        if (retire_valid) {', '        responses.finish(*top, retire_valid, commit_pc, commit_insn);', True),
             ('    if (core_profile_out.is_open()) core_roi.write(core_profile_out);', '    responses.save();', True)]
    for anchor, addition, before in hooks:
        require(text.count(anchor) == 1, anchor)
        text = text.replace(anchor, addition+'\n'+anchor if before else anchor+'\n'+addition)
    injected = out/'sim_main.cpp'
    injected.write_text(text)
    common = [MODEL/n for n in ('sim_mem.o','verilated.o','verilated_vcd_c.o','Vrv32_ooo_core__ALL.a')]
    reference = read(C_REVIEW)
    require(subprocess.check_output(['g++','-dumpfullversion'], text=True).strip() == '11.4.0', 'compiler')
    subprocess.run(['g++',MODEL/'sim_main.o',*common,'-o',out/'control'],check=True)
    require(sha(out/'control') == sha(MODEL/'rv32_ooo_sim') == reference['provenance']['normal_simulator_sha256'],
            'scored C control differs')
    includes = ['/usr/share/verilator/include','/usr/share/verilator/include/vltstd',MODEL,HERE,ROOT/'sim/tb']
    subprocess.run(['g++','-std=c++14','-DVM_TRACE=1','-O2',*['-I'+str(p) for p in includes],'-c',injected,'-o',out/'observer.o'],check=True)
    subprocess.run(['g++',out/'observer.o',*common,'-o',out/'observer'],check=True)
    inputs = [*common,MODEL/'sim_main.o',MODEL/'Vrv32_ooo_core.h',harness,HERE/'eligibility.h',Path(__file__),PREVIOUS/'run.py']
    receipt = dict(source_commit=reference['source_commit'], control_sha256=sha(out/'control'),
                   observer_sha256=sha(out/'observer'), injected_sha256=sha(injected),
                   inputs={str(p.relative_to(ROOT)):sha(p) for p in inputs})
    (out/'build.json').write_text(json.dumps(receipt,indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['build','run'])
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--jobs',type=int,default=2)
    args = parser.parse_args()
    out = args.out.resolve()
    require(out.is_relative_to(ROOT/'build'), 'expected output under build')
    if args.phase == 'build':
        build(out)
    else:
        b = read(out/'build.json')
        require(sha(out/'observer') == b['observer_sha256'] and all(sha(ROOT/n)==h for n,h in b['inputs'].items()),
                'observer inputs differ')
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            list(pool.map(lambda r:measure(out,r),records()))

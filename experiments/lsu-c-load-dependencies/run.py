"""Relink a passive load observer to C and replay its frozen measurements."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
C = ROOT / 'build/experiments/lsu-c-head-v1'
MODEL = C / 'build-v1/sim-normal'
REF = C / 'measurement-10000ps-v1'
C_REVIEW = ROOT / 'docs/evidence/lsu-c-head-v1/review.json'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def require(ok, msg):
    if not ok:
        raise ValueError(str(msg))


def read(p):
    return json.loads(p.read_bytes())


def build(out):
    out.mkdir(parents=True, exist_ok=False)
    expected = read(C_REVIEW)['provenance']['normal_simulator_sha256']
    harness = ROOT / 'sim/tb/sim_main.cpp'
    contract = read(ROOT / 'experiments/lsu-c-head-v1/manifest.json')
    for name, digest in {**contract['candidate_rtl_files_sha256'], **contract['simulation_inputs_sha256']}.items():
        require(sha(ROOT/name) == digest, name)
    require(sha(MODEL/'rv32_ooo_sim') == expected, 'scored C binary')
    require(subprocess.check_output(['g++','-dumpfullversion'], text=True).strip() == '11.4.0', 'compiler')
    model_objs = [MODEL/n for n in ('sim_mem.o','verilated.o','verilated_vcd_c.o','Vrv32_ooo_core__ALL.a')]
    edits = {
        '#include "core_roi_profile.h"':'#include "core_roi_profile.h"\n#include "load_edges.h"',
        '    CoreRoi::Profile core_roi;':'    CoreRoi::Profile core_roi;\n    LoadEdges::Observer loads(std::getenv("LOAD_EDGES_OUT"));',
        '        // Sample memory requests from core':'        loads.sample(*top, fp_roi.active, cycles);\n        // Sample memory requests from core',
        '        if (retire_valid) {':'        loads.finish(*top, retire_valid, commit_pc, commit_insn);\n        if (retire_valid) {',
        '    if (core_profile_out.is_open()) core_roi.write(core_profile_out);':'    loads.save();\n    if (core_profile_out.is_open()) core_roi.write(core_profile_out);',
    }
    code = harness.read_text()
    for old, new in edits.items():
        require(code.count(old) == 1, old)
        code = code.replace(old, new)
    injected = out/'sim_main.cpp'
    injected.write_text(code)
    with (out/'compiler.log').open('w') as log:
        def run(cmd):
            subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT)
        run(['g++', MODEL/'sim_main.o', *model_objs, '-o',out/'control'])
        require(sha(out/'control') == expected, 'control relink differs from C')
        incs = ['/usr/share/verilator/include','/usr/share/verilator/include/vltstd',MODEL,HERE,ROOT/'sim/tb']
        run(['g++','-std=c++14','-DVM_TRACE=1','-O2',*['-I'+str(p) for p in incs],'-c',injected,'-o',out/'observer.o'])
        run(['g++',out/'observer.o',*model_objs,'-o',out/'observer'])
    receipt = dict(source_commit=read(C_REVIEW)['source_commit'], control_sha256=expected,
                   observer_sha256=sha(out/'observer'), injected_sha256=sha(injected),
                   inputs={str(p.relative_to(ROOT)):sha(p) for p in
                           [*model_objs, MODEL/'sim_main.o', MODEL/'Vrv32_ooo_core.h', harness, HERE/'load_edges.h', Path(__file__)]})
    (out/'build.json').write_text(json.dumps(receipt,indent=2)+'\n')


def records():
    require(sha(REF/'summary.json') == read(C_REVIEW)['measurement_sha256'], 'C measurement changed')
    result = read(REF/'summary.json')['records']
    require(len(result) == len({(r['family'],r['name']) for r in result}) == 27, 'partial corpus')
    return result


def measure(out, row):
    case = out/row['family']/row['name']
    case.mkdir(parents=True)
    ref = REF/row['family']/row['name']
    cmd = row['execution']['command'].copy()
    cmd[0] = str(out/'observer')
    elf = ref/'input.elf'
    require('+elf='+str(elf) in cmd and sha(elf) == row['elf_sha256'], 'different input ELF')
    for flag, file in (('+profile-core-roi=','profile.json'),('+memory-audit=','memory.json')):
        i, = [i for i,v in enumerate(cmd) if v.startswith(flag)]
        cmd[i] = flag+str(case/file)
    env = dict(os.environ,LOAD_EDGES_OUT=str(case))
    env.pop('LOAD_EDGES_WHOLE', None)
    with (case/'dut.log').open('w') as log:
        subprocess.run(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=1200)
    for file, digest in [('dut.log',row['execution']['log_sha256']),('profile.json',row['profile_sha256']),
                         ('memory.json',row['memory_audit_sha256'])]:
        require(sha(case/file) == sha(ref/file) == digest, str(case/file))
    print(row['family'],row['name'],'PASS',flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=('build','run'))
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--jobs',type=int,default=2)
    a = p.parse_args()
    out = a.out.resolve()
    require(out.is_relative_to(ROOT/'build'), 'output outside build')
    if a.phase == 'build':
        build(out)
    else:
        r=read(out/'build.json')
        require(sha(out/'observer') == r['observer_sha256'] and all(sha(ROOT/n)==v for n,v in r['inputs'].items()),'observer inputs')
        with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as workers:
            list(workers.map(lambda row: measure(out,row),records()))

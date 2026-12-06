"""Test observer guard decisions on one real edge at a time using an isolated harness."""
import json
import os
from pathlib import Path
import subprocess
import sys
from observe import HERE, MODEL, ROOT, require, sha
from wavecheck import read_examples, specs
from controls import csv_counts

# Input class is selected by a verified original-C waveform. None denotes a lost handshake.
CASES = {
    'other_sequence':('eligible_int','not_head'), 'head_exception':('eligible_int','head_state_blocked'),
    'flush':('eligible_int','reset_recovery_flush_kill'), 'killed':('eligible_fp','reset_recovery_flush_kill'),
    'not_ready':('eligible_int',None), 'error':('eligible_fp','error_response'),
    'completion_busy':('eligible_int','lsu_completion_busy'),'int_lane_busy':('eligible_int','lsu_completion_busy'),
    'fp_lane_busy':('eligible_fp','lsu_completion_busy'), 'int_collision':('eligible_int','other_writer_same_destination'),
    'fp_collision':('eligible_fp','other_writer_same_destination'), 'independent_write':('eligible_int','eligible_int')}


def check(out):
    directory=out/'probes'
    base=out/'controls/subwords-slow'
    rows=read_examples(base)
    result=[]
    for mode,(initial,expect) in CASES.items():
        source=next(r for r in rows if r['class']==initial)
        target=source['edge']
        folder=directory/mode
        expected=[]
        for row in rows:
            if row['edge']!=target: expected.append(row)
            elif expect:
                changed=dict(row)
                changed['class']=expect
                if mode=='other_sequence': changed['head_tag'] ^= 16
                expected.append(changed)
        require(read_examples(folder)==expected,mode+' edge decisions')
        counts=csv_counts(base/'counts.csv')
        counts[initial]-=1
        if expect: counts[expect]+=1
        if expect != initial: counts['next_edge_confirmed']-=1
        if mode in ('other_sequence','not_ready'): counts['matched_head_response']-=1
        if mode=='not_ready': counts['accepted_responses']-=1
        require(counts==csv_counts(folder/'counts.csv'),mode+' counters')
        require(sha(folder/'observer.log')==sha(base/'observer.log'),mode+' changed C stdout')
        result.append(dict(mode=mode,edge=target,original=initial,observed=expect))
    return result


def run(out):
    directory=out/'probes'
    directory.mkdir()
    code=(out/'sim_main.cpp').read_text()
    hook='responses.sample(*top, fp_roi.active, cycles);'
    require(code.count(hook)==1,'observer hook')
    source=directory/'probe.cpp'
    source.write_text(code.replace('#include "eligibility.h"','#include "probe.h"')
                          .replace(hook,'probe_edge(responses, *top, fp_roi.active, cycles);'))
    includes=['/usr/share/verilator/include','/usr/share/verilator/include/vltstd',MODEL,HERE,ROOT/'sim/tb']
    common=[MODEL/n for n in ('sim_mem.o','verilated.o','verilated_vcd_c.o','Vrv32_ooo_core__ALL.a')]
    exe=directory/'probe'
    subprocess.run(['g++','-std=c++14','-DVM_TRACE=1','-O2',*['-I'+str(p) for p in includes],source,*common,'-o',exe],check=True)
    base=out/'controls/subwords-slow'
    rows=read_examples(base)
    _,elf,delay,ready,_=next(s for s in specs(out) if s[0]=='subwords-slow')
    for mode,(initial,_) in CASES.items():
        target=next(r['edge'] for r in rows if r['class']==initial)
        folder=directory/mode
        folder.mkdir()
        args=['+elf='+str(elf),'+max-cycles=100000','+core-period-ps=10000','+imem-response-ps=10000',
              '+imem-interval-ps=10000',f'+dmem-response-ps={delay}',f'+dmem-ready-period={ready}']
        with (folder/'observer.log').open('w') as log:
            subprocess.run([exe,*args],cwd=folder,env=dict(os.environ,LOAD_EDGES_WHOLE='1',LOAD_EDGES_OUT=str(folder),
                           PROBE_EDGE=str(target),PROBE_MODE=mode),stdout=log,stderr=subprocess.STDOUT,check=True,timeout=90)
    (directory/'review.json').write_text(json.dumps(check(out),indent=2)+'\n')


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())

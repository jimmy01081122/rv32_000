"""Reconstruct directed eligibility from the original C VCD and compare every response edge."""
import argparse
from collections import Counter
import csv
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess

from observe import HERE, ROOT, require, sha
from run import C
from controls import csv_counts

TOP = 'TOP.rv32_ooo_core.'
SIGNALS = {k:'TOP.'+k for k in ['rst','clk','dmem_rsp_valid','dmem_rsp_ready','dmem_rsp_error','dmem_rsp_rdata','commit_trace']}
for path, names in [
    ('', ['flush_valid','ld_cmp']),
    ('u_lsu.', ['in_flight_valid','in_flight_is_store','in_flight_rob_tag','kill_in_flight','in_flight_addr','in_flight_load_req']),
    ('u_rob.', ['current_state','head_entry','rob_head_valid','rob_head_completed','can_retire']),
    ('u_int_prf.', ['wr0_en','wr1_en','wr2_en','wr0_addr','wr1_addr','wr2_addr']),
    ('u_fp_prf.', ['wr0_en','wr1_en','wr0_addr','wr1_addr'])]:
    for n in names:
        SIGNALS[path+n] = TOP+path+n


def frames(path):
    scope, symbols, values = [], {}, {}
    with gzip.open(path,'rt') as stream:
        for line in stream:
            fields = line.split()
            if not fields: continue
            if fields[0] == '$scope': scope.append(fields[2])
            elif fields[0] == '$upscope': scope.pop()
            elif fields[0] == '$var': symbols['.'.join([*scope, fields[4]])] = fields[3]
            elif fields[0] == '$enddefinitions': break
        ids = {k:symbols[v] for k,v in SIGNALS.items()}
        wanted = set(ids.values())
        started = False
        for line in stream:
            if line.startswith('#'):
                if started: yield {k:values[v] for k,v in ids.items()}
                started = True
            elif line[:1] in ('0','1') and line[1:].strip() in wanted:
                values[line[1:].strip()] = int(line[0])
            elif line.startswith('b'):
                num, ident = line[1:].split()
                if ident in wanted: values[ident] = int(num,2)
        if started: yield {k:values[v] for k,v in ids.items()}


def data(word, address, insn):
    funct = (insn >> 12) & 7
    width = {0:1,1:2,2:4,4:1,5:2}[funct]
    offset = address & 3
    raw = word.to_bytes(4,'little')[offset:offset+width]
    require(len(raw)==width,'aligned load data')
    return int.from_bytes(raw,'little',signed=funct in (0,1)) & 0xffffffff


def classify(lo, head_matches, head, insn, phys):
    if lo['flush_valid'] or lo['u_lsu.kill_in_flight'] or lo['u_rob.current_state']: return 'reset_recovery_flush_kill'
    if lo['dmem_rsp_error']: return 'error_response'
    if not head_matches: return 'not_head'
    if head >> 243 & 1 or head >> 97 & 1 or head >> 100 & 1 or not head >> 101 & 1 or lo['u_rob.can_retire']:
        return 'head_state_blocked'
    if lo['ld_cmp'] >> 154 or lo['u_int_prf.wr1_en'] or lo['u_fp_prf.wr1_en']: return 'lsu_completion_busy'
    bank = 'fp' if (insn & 127)==7 else 'int'
    if bank=='int' and not (insn>>7 & 31): return 'eligible_x0'
    for port in ((0,) if bank=='fp' else (0,2)):
        base = f'u_{bank}_prf.wr{port}'
        if lo[base+'_en'] and lo[base+'_addr']==phys: return 'other_writer_same_destination'
    return 'eligible_'+bank


def read_examples(folder):
    with (folder/'responses.csv').open() as stream:
        return [{k:v if k=='class' else int(v) for k,v in r.items()} for r in csv.DictReader(stream)]


def audit(folder):
    counts, rows = Counter(), []
    stream = (f for f in frames(folder/'control.vcd.gz') if not f['rst'])
    previous = None
    actual_traps = []
    for edge, lo in enumerate(stream):
        hi = next(stream)
        require(lo['clk']==0 and hi['clk']==1, 'clock phase')
        counts['roi_cycles'] += 1
        trace = hi['commit_trace']
        if trace>>342 & 1: actual_traps.append([edge,trace>>246 & 0xffffffff,trace>>37 & 0xffffffff, trace>>5 & 0xffffffff])
        if previous:
            pc, insn, tag, value, phys, kind = previous
            cmp = lo['ld_cmp']
            require(cmp>>154 and cmp>>138 & 65535 == tag and (cmp>>97 & 0xffffffff)==value,'buffered completion')
            require(trace>>343 and trace>>246 & 0xffffffff == pc and trace>>214 & 0xffffffff == insn,'next-edge commit')
            if kind=='eligible_x0':
                require(not (trace>>213 & 1 or trace>>175 & 1 or cmp>>137 & 1), 'x0 side effect')
            else:
                fp = kind=='eligible_fp'
                port = 'u_fp_prf.wr1_' if fp else 'u_int_prf.wr1_'
                require(lo[port+'en'] and lo[port+'addr']==phys and trace>>(175 if fp else 213)&1 and
                        trace>>(138 if fp else 176) & 0xffffffff == value,'next-edge PRF and commit')
            counts['next_edge_confirmed'] += 1
            previous = None
        if not (lo['dmem_rsp_valid'] and lo['dmem_rsp_ready']): continue
        counts['accepted_responses'] += 1
        require(lo['u_lsu.in_flight_valid'], 'owner')
        if lo['u_lsu.in_flight_is_store']:
            counts['store_response'] += 1
            continue
        head,req=lo['u_rob.head_entry'],lo['u_lsu.in_flight_load_req']
        tag, head_tag = req>>284 & 65535, head>>227 & 65535
        pc,insn,phys=req>>369 & 0xffffffff,req>>337 & 0xffffffff,req>>228 & 63
        require(tag == lo['u_lsu.in_flight_rob_tag'],'full transaction tag')
        match = lo['u_rob.rob_head_valid'] and tag==head_tag
        if match and not (lo['u_rob.current_state'] or lo['u_rob.rob_head_completed'] or lo['u_rob.can_retire']) and head>>101&1:
            counts['matched_head_response'] += 1
        cls = classify(lo, match, head, insn, phys)
        addr,raw=lo['u_lsu.in_flight_addr'],lo['dmem_rsp_rdata']
        counts[cls] += 1
        if cls.startswith('eligible_'):
            require(not trace>>342 and not trace>>343, 'observed C already retired on response')
            previous=(pc,insn,tag,data(raw,addr,insn),phys,cls)
        rows.append(dict(edge=edge,tag=tag,head_tag=head_tag,pc=pc,insn=insn,phys=phys,addr=addr,raw=raw,
                         **{'class':cls}))
    require(previous is None,'unconfirmed final edge')
    require(counts == csv_counts(folder/'counts.csv'), f'{folder.name}: VCD counter differences')
    require(rows == read_examples(folder), f'{folder.name}: VCD response records differ')
    return counts, rows, actual_traps


def specs(out):
    fixture = out/'controls/loads.elf'
    tests = ROOT/'build/tests'
    iface = C/'qualification-v1/interface'
    return [('subwords',fixture,10000,1,False),('subwords-slow',fixture,200000,3,False),
            ('lw-fault',iface/'lw.elf',10000,1,True),('flw-fault',iface/'flw.elf',40000,4,True),
            ('redirect',tests/'lsu_redirect_variable_lat.elf',40000,1,False)]


def capture(out, cc):
    directory=out/'controls'
    directory.mkdir()
    subprocess.run([cc,'-march=rv32imf_zicsr','-mabi=ilp32','-nostdlib','-nostartfiles','-Wl,--build-id=none',
                    '-T',ROOT/'software/linker/link.ld',HERE/'loads.S','-o',directory/'loads.elf'],check=True)
    for name,elf,delay,ready,fault in specs(out):
        folder=directory/name
        folder.mkdir()
        args=['+elf='+str(elf),'+max-cycles=100000','+core-period-ps=10000','+imem-response-ps=10000',
              '+imem-interval-ps=10000',f'+dmem-response-ps={delay}',f'+dmem-ready-period={ready}']
        if fault: args.append('+dmem-fault-load=0x80000124')
        for exe in ('control','observer'):
            with (folder/(exe+'.log')).open('w') as log:
                subprocess.run([out/exe,*args,*(['+vcd=control.vcd'] if exe=='control' else [])],cwd=folder,
                               env=dict(os.environ,LOAD_EDGES_OUT=str(folder),LOAD_EDGES_WHOLE='1'),stdout=log,
                               stderr=subprocess.STDOUT,check=True,timeout=90)
        raw=folder/'control.vcd'
        with raw.open('rb') as src, gzip.GzipFile(str(folder/'control.vcd.gz'),'wb',mtime=0) as dst:
            shutil.copyfileobj(src,dst)
        raw.unlink()


def verify(out):
    summary = []
    for name,elf,delay,ready,fault in specs(out):
        folder=out/'controls'/name
        original=(folder/'control.log').read_text()
        banner='[Simulator] VCD tracing enabled: control.vcd\n'
        require(original.count(banner)==1 and 'PASS (0)' in original and
                original.replace(banner,'')==(folder/'observer.log').read_text(), name+' stdout')
        counts,rows,traps=audit(folder)
        if fault:
            bad,=[r for r in rows if r['class']=='error_response']
            require(len(traps)==1 and traps[0][0]>bad['edge'] and traps[0][1:]==[bad['pc'],5,bad['addr']], 'precise fault')
        if name=='subwords-slow':
            require(all(counts[k] for k in ('eligible_int','eligible_fp','eligible_x0')), 'destination coverage')
            require({r['insn']>>12 & 7 for r in rows if r['class']=='eligible_int'} >= {0,1,4,5},'subword coverage')
        summary.append(dict(name=name,elf_sha256=sha(elf),dmem_ps=delay,request_ready_period=ready,
                            counts=dict(counts),precise_traps=traps,all_response_rows=len(rows),wave_sha256=sha(folder/'control.vcd.gz')))
    return summary


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cc',default='riscv-none-elf-gcc')
    a=p.parse_args()
    out=a.out.resolve()
    capture(out,a.cc)
    (out/'controls/review.json').write_text(json.dumps(verify(out),indent=2)+'\n')

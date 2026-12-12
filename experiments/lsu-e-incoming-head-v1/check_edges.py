"""Cross-check actual C and candidate PRF writes and commit edges on the original directed programs."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess
import shutil
import sys

ROOT = Path.cwd()
sys.path.insert(0,str(ROOT/'experiments/lsu-c-response-eligibility'))
from wavecheck import TOP, SIGNALS, frames, data, specs, require, sha
from run import C

def trace(folder, candidate):
    SIGNALS.update({k:TOP+'u_lsu.'+n for k,n in [('fwd','fwd_reg_valid'),('misalign','misalign_reg_valid'),('buffer','rsp_buf_valid')]})
    counts = Counter()
    if candidate: SIGNALS['direct'] = TOP+'incoming_head_load'
    else: SIGNALS.pop('direct',None)
    stream = (f for f in frames(folder/'core.vcd.gz') if not f['rst'])
    pending = None
    for edge,lo in enumerate(stream):
        hi=next(stream)
        require(lo['clk']==0 and hi['clk']==1,'clock')
        head=lo['u_rob.head_entry']
        tag=lo['u_lsu.in_flight_rob_tag']
        req=lo['u_lsu.in_flight_load_req']
        insn=req>>337 & 0xffffffff
        fire=lo['dmem_rsp_valid'] and lo['dmem_rsp_ready'] and lo['u_lsu.in_flight_valid'] and not lo['u_lsu.in_flight_is_store']
        live=fire and not (lo['dmem_rsp_error'] or lo['flush_valid'] or lo['u_lsu.kill_in_flight'] or lo['u_rob.current_state'])
        match=(head>>227 & 65535)==tag and lo['u_rob.rob_head_valid'] and (head>>101 & 1) and not (lo['u_rob.rob_head_completed'] or head>>97 & 1)
        fp=(insn & 127)==7
        writes=fp or bool(insn>>7 & 31)
        phys=req>>228 & 63
        bank='u_fp_prf.' if fp else 'u_int_prf.'
        collide=writes and any(lo[bank+f'wr{i}_en'] and lo[bank+f'wr{i}_addr']==phys for i in ((0,) if fp else (0,2)))
        eligible=live and match and not (collide or lo['fwd'] or lo['misalign'])
        direct=bool(lo.get('direct',False))
        require(direct==bool(candidate and eligible),f'direct decision at {edge}')
        if fire:
            counts['responses']+=1
            if lo['dmem_rsp_error']: counts['errors']+=1
            if lo['u_lsu.kill_in_flight']: counts['killed']+=1
        check=pending
        pending=None
        if eligible:
            check_now=(tag,req>>369 & 0xffffffff,insn,data(lo['dmem_rsp_rdata'],lo['u_lsu.in_flight_addr'],insn),phys,bank,writes)
            if candidate:
                require(check is None,'two retirements')
                check=check_now
            else:
                require(not hi['commit_trace']>>342,'C retired at response')
                pending=check_now
        if check:
            t,pc,i,val,p,b,w=check
            cmp=lo['ld_cmp']; tr=hi['commit_trace']; floating=b=='u_fp_prf.'
            require(cmp>>154 and cmp>>138 & 65535==t and cmp>>97 & 0xffffffff==val and
                    tr>>343 and not (tr>>342&1) and tr>>246 & 0xffffffff==pc and tr>>214 & 0xffffffff==i,'completion/commit')
            require(bool(lo[b+'wr1_en'])==w and (tr>>213 & 1)==(w and not floating) and (tr>>175 & 1)==floating,'destination enables')
            if w:
                require(lo[b+'wr1_addr']==p and tr>>(138 if floating else 176) & 0xffffffff==val,'PRF/architectural result')
            if direct: require(not hi['buffer'] and not hi['u_lsu.in_flight_valid'],'duplicate buffered response')
            counts['fp' if floating else 'int' if w else 'x0']+=1
    require(pending is None,'unfinished C event')
    return dict(counts)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--sim',type=Path,required=True)
    parser.add_argument('--fixture',type=Path,required=True,help='extracted parent response-eligibility archive')
    a=parser.parse_args()
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    result={}
    for name,elf,delay,ready,fault in specs(a.fixture.resolve()):
        result[name]={}
        for variant,sim in [('C',C/'build-v1/sim-normal/rv32_ooo_sim'),('E',a.sim.resolve())]:
            folder=out/name/variant;folder.mkdir(parents=True)
            args=[sim,'+elf='+str(elf),'+vcd=core.vcd','+max-cycles=100000','+core-period-ps=10000',
                  '+imem-response-ps=10000','+imem-interval-ps=10000',f'+dmem-response-ps={delay}',f'+dmem-ready-period={ready}']
            if fault:args.append('+dmem-fault-load=0x80000124')
            with (folder/'dut.log').open('w') as log:subprocess.run(args,cwd=folder,stdout=log,stderr=subprocess.STDOUT,check=True)
            log=(folder/'dut.log').read_text()
            require('PASS (0)' in log and log.count('TRAP encountered')==int(fault) and
                    (not fault or 'cause=0x5 tval=0x80000124' in log),'program/fault')
            raw=folder/'core.vcd'
            with raw.open('rb') as src,gzip.GzipFile(str(folder/'core.vcd.gz'),'wb',mtime=0) as dest:shutil.copyfileobj(src,dest)
            raw.unlink()
            counts=trace(folder,variant=='E')
            if name=='subwords-slow':require(all(counts.get(k,0)>0 for k in ('int','fp','x0')),'coverage')
            if fault:require(counts['errors']==1,'missing fault')
            if name=='redirect':require(counts['killed']>0,'missing kill')
            result[name][variant]=dict(counts=counts,elf=sha(elf),binary=sha(sim),wave=sha(folder/'core.vcd.gz'))
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()

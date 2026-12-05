"""Check the observer against the original C waveform and architectural register writes."""
from collections import Counter
import csv
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
from run import ROOT, require, sha

TOP = 'TOP.rv32_ooo_core.'
SIGNALS = {n:TOP+n for n in ('int_disp_valid','fp_disp_valid','int_disp_uop','fp_disp_uop','rob_alloc_tag',
           'int_issue_valid','int_issue_ready','int_issue_uop','fp_issue_valid','fp_issue_ready','fp_issue_uop',
           'flush_valid','ld_cmp','sq_retire_valid','sq_retire_ack')}
for sub, names in [('u_lsu', ('in_flight_valid','in_flight_is_store','kill_in_flight','in_flight_rob_tag','fwd_reg_ack')),
                   ('u_rob', ('head_entry','rob_head_valid','rob_head_completed','current_state','can_retire'))]:
    SIGNALS.update({n:TOP+sub+'.'+n for n in names})
SIGNALS.update({n:'TOP.'+n for n in ('clk','rst','commit_trace','dmem_rsp_valid','dmem_rsp_ready','dmem_rsp_error')})


def frames(path):
    scope, symbols, values = [], {}, {}
    with gzip.open(path,'rt') as wave:
        for line in wave:
            words = line.split()
            if not words: continue
            if words[0] == '$scope': scope.append(words[2])
            elif words[0] == '$upscope': scope.pop()
            elif words[0] == '$var': symbols['.'.join([*scope,words[4]])] = words[3]
            elif words[0] == '$enddefinitions': break
        ids = {name:symbols[v] for name,v in SIGNALS.items()}
        wanted = set(ids.values())
        started = False
        for line in wave:
            if line.startswith('#'):
                if started: yield {name:values[v] for name,v in ids.items()}
                started = True
            elif line[:1] in ('0','1') and line[1:].strip() in wanted:
                values[line[1:].strip()] = int(line[0])
            elif line.startswith('b'):
                value, code = line[1:].split()
                if code in wanted: values[code] = int(value,2)
        if started: yield {name:values[v] for name,v in ids.items()}


def csv_counts(path):
    with path.open() as src:
        return Counter({r['name']:int(r['count']) for r in csv.DictReader(src)})


def audit(wave, samples):
    stream = (f for f in frames(wave) if not f['rst'])
    current, architectural, retired = {}, {}, {}
    result = Counter()
    for tick, lo in enumerate(stream):
        hi = next(stream)
        require(lo['clk']==0 and hi['clk']==1,'edge ordering')
        result['roi_cycles'] += 1
        for unit in ('int','fp'):
            if lo[unit+'_disp_valid'] and not lo['flush_valid']:
                u = lo[unit+'_disp_uop']
                insn = u >> 241 & 0xffffffff
                # Architectural rs1/rs2/rs3, selected by decoded source domain.
                sources = []
                for offset, bit in zip((166,156,146)[:3 if unit=='fp' else 2],(15,20,27)):
                    domain = u >> (offset+7) & 7
                    if domain in (1,2): sources.append((domain,insn >> bit & 31))
                current[lo['rob_alloc_tag']] = dict(tag=lo['rob_alloc_tag'], pc=u >> 273 & 0xffffffff,
                    insn=insn, dispatch=tick, unit=unit, sources=sources, issue=-1, wb=-1, response=-1,
                    last_source_load_wb=-1, head_wait=[])
            if lo[unit+'_issue_valid'] and lo[unit+'_issue_ready'] and not lo['flush_valid']:
                u = lo[unit+'_issue_uop']
                record = current[u >> 188 & 65535]
                require(record['issue']==-1 and record['pc']==u>>273 & 0xffffffff,'IQ capture')
                record['issue'] = tick
        if lo['dmem_rsp_valid'] and lo['dmem_rsp_ready'] and lo['in_flight_valid'] and not (
                lo['in_flight_is_store'] or lo['kill_in_flight'] or lo['dmem_rsp_error']):
            current[lo['in_flight_rob_tag']]['response'] = tick
        cmp = lo['ld_cmp']
        if cmp >> 154:
            r = current[cmp >> 138 & 65535]
            if r['insn'] & 127 in (3,7):
                r.update(wb=tick, forwarded=lo['fwd_reg_ack'])
        head = lo['head_entry'] >> 227 & 65535
        if lo['rob_head_valid'] and not (lo['current_state'] or lo['can_retire'] or lo['rob_head_completed']
                                         or (lo['sq_retire_valid'] and not lo['sq_retire_ack'])):
            current[head]['head_wait'].append(tick)
        trace = hi['commit_trace']
        if not trace >> 343: continue
        e = current[head]
        require(trace >> 246 & 0xffffffff == e['pc'] and trace >> 214 & 0xffffffff == e['insn'],'commit identity')
        e['retire'] = tick
        result['retired'] += 1
        is_load = e['insn'] & 127 in (3,7)
        if is_load:
            require(0 <= e['issue'] <= e['wb'] <= tick,'load events')
            result['retired_loads'] += 1
            result['head_load_wait'] += len(e['head_wait'])
            result['load_retired_on_wb'] += (tick == e['wb'])
            result['load_wb_to_retire_cycles'] += tick-e['wb']
            if e['forwarded']: result['forwarded_loads'] += 1
            else:
                require(0 <= e['response'] < e['wb'],'external response')
                result['external_loads'] += 1
                result['external_response_to_wb_cycles'] += e['wb']-e['response']
        deps = [architectural[s] for s in e['sources'] if s in architectural]
        if deps and e['issue']>=0:
            result['load_consumers'] += 1
            last = max(deps)
            e['last_source_load_wb'] = last
            gap = e['issue']-last
            require(gap>=0,'architectural consumer issued before writeback')
            if last < e['dispatch']:
                result['already_ready_at_dispatch'] += 1
            else:
                result['waiting_at_dispatch_including_wb_edge'] += 1
                result[e['unit']+'_consumers'] += 1
                result['gap_'+(str(gap) if gap<3 else '3plus')] += 1
                result['wb_to_issue_cycles'] += gap
                result['issue_to_retire_cycles'] += tick-e['issue']
                for edge in e['head_wait']:
                    if edge>e['issue']: bucket='after_issue'
                    elif edge<last: bucket='before_wb'
                    elif edge==last: bucket='wb_edge'
                    elif edge==e['issue']: bucket='issue_edge'
                    else: bucket='ready_wait'
                    result['head_dep_'+bucket] += 1
        for domain, valid_bit, arch_bit in ((1,213,208),(2,175,170)):
            if (trace >> valid_bit) & 1:
                dest = domain, (trace >> arch_bit) & 31
                if is_load: architectural[dest] = e['wb']
                else: architectural.pop(dest,None)
        retired[tick] = e
    for sample in samples:
        e = retired[int(sample['retire'])]
        for name,key in [('tag','tag'),('pc','pc'),('insn','insn'),('dispatch','dispatch'),('load_response','response'),
                         ('load_wb','wb'),('last_source_load_wb','last_source_load_wb'),('issue','issue')]:
            require(int(sample[name]) == e[key], 'wave example differs: '+name)
    return +result


def controls(out):
    suite = out/'controls'
    suite.mkdir()
    for case, elf, service in [('fp','fp_basic',10000),('int-slow','lsu_redirect_variable_lat',40000)]:
        folder = suite/case
        folder.mkdir()
        path = ROOT/'build/tests'/(elf+'.elf')
        cmd = ['+elf='+str(path),'+max-cycles=1000000','+core-period-ps=10000','+imem-response-ps=10000',
               '+imem-interval-ps=10000',f'+dmem-response-ps={service}']
        for exe in ('control','observer'):
            extra = ['+vcd=control.vcd'] if exe=='control' else []
            with (folder/(exe+'.log')).open('w') as log:
                subprocess.run([out/exe,*cmd,*extra], cwd=folder,env=dict(os.environ,LOAD_EDGES_OUT=str(folder),
                               LOAD_EDGES_WHOLE='1'),stdout=log,stderr=subprocess.STDOUT,check=True)
        raw = folder/'control.vcd'
        wave = raw.with_suffix('.vcd.gz')
        with raw.open('rb') as src, gzip.GzipFile(str(wave),'wb',mtime=0) as dest:
            shutil.copyfileobj(src,dest)
        raw.unlink()
    (suite/'review.json').write_text(json.dumps(check_controls(suite),indent=2)+'\n')


def check_controls(suite):
    result = []
    for case, elf in [('fp','fp_basic'), ('int-slow','lsu_redirect_variable_lat')]:
        folder = suite/case
        path = ROOT/'build/tests'/(elf+'.elf')
        wave = folder/'control.vcd.gz'
        normal=(folder/'control.log').read_text().replace('[Simulator] VCD tracing enabled: control.vcd\n','')
        require(normal == (folder/'observer.log').read_text() and 'PASS (0)' in normal,'control program differs')
        with (folder/'examples.csv').open() as src: samples = list(csv.DictReader(src))
        observed = csv_counts(folder/'counts.csv')
        expected = audit(wave,samples)
        require(expected == observed, f'{case} counter differences: {expected-observed}, {observed-expected}')
        require(observed['waiting_at_dispatch_including_wb_edge'] > 0 and samples, 'vacuous control')
        change = [dict(s) for s in samples]
        change[0]['issue'] = int(change[0]['issue'])+1
        try: audit(wave,change)
        except ValueError as exc: require(str(exc)=='wave example differs: issue','unexpected negative control')
        else: raise ValueError('shifted edge accepted')
        result.append(dict(name=case,elf_sha256=sha(path),wave_sha256=sha(wave),retired=observed['retired'],
                           examples=len(samples),all_counters_match=True,shifted_issue_rejected=True))
    return result


if __name__=='__main__':
    import sys
    controls(Path(sys.argv[1]).resolve())

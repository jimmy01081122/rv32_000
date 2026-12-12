"""Re-score E against frozen C and original AP5B at the common 100 MHz point."""
import argparse
import csv
import gzip
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys

ROOT = Path.cwd()
sys.path.insert(0,str(ROOT/'scripts'))
from experiment_contract import load_experiment
from baseline_contract import sha
from experiment_provenance import review_provenance, measurement_command, retired_work
from measure_post_lsu_baseline import check_result
from check_edges import trace

def require(ok,message):
    if not ok: raise ValueError(message)

def read(p):
    return json.loads(p.read_bytes())

def crc_intervals(folder, reference):
    for name in ('dut.log', 'memory.json', 'profile.json'):
        require(sha(folder/name) == sha(reference/name), 'CRC32 replay '+name)
    counts = Counter()
    first = last = None
    with gzip.open(folder/'intervals.csv.gz', 'rt') as stream:
        reader = csv.reader(stream)
        fields = next(reader)
        require(fields == 'tick,period,xor,lui,addi,mul,srli,lw_retire'.split(','), 'trace fields')
        for row in reader:
            tick, period, *offsets = map(int, row)
            if first is None:
                first = tick
            require((last is None or last == tick) and period > 0 and len(offsets) == 6
                    and all(0 <= off < period for off in offsets), 'interval continuity')
            counts[(period, *offsets)] += 1
            last = tick + period
    patterns = [dict(zip(fields[1:], key), count=n) for key,n in counts.most_common()]
    require(patterns and patterns == read(folder/'patterns.json'), 'schedule histogram')
    return dict(first_issue=first, last_issue=last, intervals=sum(counts.values()), patterns=patterns)


def directed_checks(base, cdir, prov):
    modes = ('direct other_bank other_phys no_dest closed old_seq other_slot busy '
             'fault killed competing_exception').split()
    pins = (base/'pins.log').read_text().splitlines()
    require(pins == [f'{bank} {mode} PASS' for bank in ('INT','FP') for mode in modes], 'LSU pins')
    structure = (base/'structure.log').read_text()
    require('Found and expected 0 SCCs.' in structure and structure.count('found and reported 0 problems.') >= 2,
            'structural check')
    waves = read(base/'edges/summary.json')
    require(set(waves) == {'subwords', 'subwords-slow', 'lw-fault', 'flw-fault', 'redirect'}, 'directed scope')
    for case, pair in waves.items():
        require(pair['C']['elf'] == pair['E']['elf'], case+' ELF')
        for label, binary in [('C',sha(cdir.parent/'build-v1/sim-normal/rv32_ooo_sim')),
                              ('E',prov['assert_simulator_sha256'])]:
            folder = base/'edges'/case/label
            r = pair[label]
            require(binary == r['binary'] and sha(folder/'core.vcd.gz') == r['wave'], case+' identity')
            counts = trace(folder, label == 'E')
            require(counts == r['counts'], case+' count')
            if case == 'subwords-slow':
                require(all(counts[k] for k in ('int','fp','x0')), 'destination coverage')
            if case.endswith('fault'):
                require(counts['errors'] == 1, 'missing fault')
            if case == 'redirect':
                require(counts['killed'] > 0, 'missing redirect')
    return dict(pin_cases=len(pins), paired_waveforms=len(waves), flat_scc=0)


def review():
    exp='lsu-e-incoming-head-v1'
    live = ROOT/'experiments'/exp/'manifest.json'
    contract,baseline=load_experiment(live)
    # Preserve the exact measured bytes, including the stale D hypothesis text.
    manifest = ROOT/'docs/evidence'/exp/'measured-manifest.json'
    measured = read(manifest)
    require(dict(measured, hypothesis=contract['hypothesis']) == contract, 'manifest drift')
    base=ROOT/'build/experiments'/exp
    m=base/'measurement-10000ps-v1'
    s=read(m/'summary.json')
    require(s['passed'] and s['core_period_ps']==s['memory_ps']==10000 and s['experiment_manifest_sha256']==sha(manifest),'measurement contract')
    source=s['start']['commit']
    for stage in ('build-v1', 'qualification-v1', 'measurement-10000ps-v1'):
        run = read(base/stage/'summary.json')
        require(run['passed'] and run['start'] == run['end'] == {'commit': source, 'status': ''}
                and run['experiment_manifest_sha256'] == sha(manifest), stage + ' source')
    require(subprocess.check_output(['git','show',source+':'+str(live.relative_to(ROOT))])
            == manifest.read_bytes(), 'source manifest')
    for name,h in contract['candidate_rtl_files_sha256'].items():
        require(hashlib.sha256(subprocess.check_output(['git','show',source+':'+name])).hexdigest()==h,name)
    prov,sim=review_provenance(manifest,contract,s,base/'build-v1/summary.json',base/'qualification-v1/summary.json')
    cdir=ROOT/'build/experiments/lsu-c-head-v1/measurement-10000ps-v1'
    original=ROOT/baseline['measurement']['formal_evidence']
    require(sha(cdir/'summary.json')==read(ROOT/'docs/evidence/lsu-c-head-v1/review.json')['measurement_sha256'],'C reference')
    require(sha(original/'summary.json')==baseline['measurement']['formal_summary_sha256']==s['baseline_summary_sha256'],'original reference')
    controls = directed_checks(base, cdir, prov)
    runs=[s['records'],read(cdir/'summary.json')['records'],read(original/'summary.json')['records']]
    order=[(w['family'],w['name']) for w in baseline['workloads']]
    require(len(order)==27 and all([(r['family'],r['name']) for r in rs]==order for rs in runs),'corpus')
    rows=[];numeric=0;diagnosis={}
    for work,e,c,o in zip(baseline['workloads'],*runs):
        name=e['name'];sub=Path(e['family'])/name; folder=m/sub
        measurement_command(e,sim,folder,10000)
        log,pr,mem,elf=[folder/n for n in ('dut.log','profile.json','memory.json','input.elf')]
        require(e['passed'] and sha(pr)==e['profile_sha256'] and sha(mem)==e['memory_audit_sha256'] and
                sha(elf)==work['elf_sha256'] and sha(log)==e['execution']['log_sha256'],name)
        p=read(pr)
        checked=check_result(work,log.read_text(),read(mem),10000,10000,elf,p,require_reference_cycles=False)
        require(not checked['problems'] and checked['cycles']==e['cycles'],name)
        for other,record in [(cdir,c),(original,o)]:
            old=other/sub/'profile.json'
            require(sha(old)==record['profile_sha256'] and retired_work(p)==retired_work(read(old)),name+' retired work')
        if name in ('crc32','gemm','pid','nsichneu'):
            parent=read(cdir/sub/'profile.json')
            before,after=parent['cycle_partition'],p['cycle_partition']
            delta={k:after.get(k,0)-before.get(k,0) for k in sorted(set(before)|set(after))}
            require(sum(delta.values())==e['cycles']-c['cycles'],name+' cycle partition')
            old_pc={r['pc']:r['head_wait'] for r in parent['pcs']}
            shifts=[dict(pc=r['pc'],insn=r['insn'],delta=r['head_wait']-old_pc.get(r['pc'],0)) for r in p['pcs']]
            diagnosis[name]=dict(cycle_partition_delta={k:v for k,v in delta.items() if v},
                                 largest_pc_shifts=sorted(shifts,key=lambda r:-abs(r['delta']))[:5])
        if checked['numeric']:numeric+=checked['numeric']['checked_values']
        rows.append(dict(name=name,family=e['family'],group=work.get('group'),original=o['cycles'],C=c['cycles'],E=e['cycles']))
    require(numeric==3629,'FP32 numerical corpus')
    diagnosis['crc32']['schedule'] = {
        name: crc_intervals(base/'crc-full'/name,ref/'embench/crc32') for name,ref in [('C',cdir),('E',m)]}
    schedule = diagnosis['crc32']['schedule']
    with gzip.open(base/'crc-full/C/intervals.csv.gz','rt') as left, gzip.open(base/'crc-full/E/intervals.csv.gz','rt') as right:
        pairs = Counter((int(a['period']),int(b['period'])) for a,b in
                        zip(csv.DictReader(left),csv.DictReader(right),strict=True))
    inner = sum((b-a)*count for (a,b),count in pairs.items())
    require(inner == (schedule['E']['last_issue']-schedule['E']['first_issue'])
            - (schedule['C']['last_issue']-schedule['C']['first_issue']), 'CRC32 interval sum')
    crc, = [r for r in rows if r['name'] == 'crc32']
    diagnosis['crc32']['paired_periods'] = [dict(C=a,E=b,count=n) for (a,b),n in pairs.most_common()]
    diagnosis['crc32']['outside_intervals_delta'] = crc['E']-crc['C']-inner
    scores={key:{f:statistics.geometric_mean(r[key]/r['E'] for r in rows if r['family']==f)
                 for f in ('embench','fp32')} for key in ('C','original')}
    return dict(source_commit=source,period_ps=10000,memory_ps=10000,provenance=prov,controls=controls,numeric_values=numeric,
                per_pc_retired_work_matches=True,measurement_sha256=sha(m/'summary.json'),speedup=scores,records=rows,diagnosis=diagnosis)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();a.output.write_text(json.dumps(review(),indent=2)+'\n')

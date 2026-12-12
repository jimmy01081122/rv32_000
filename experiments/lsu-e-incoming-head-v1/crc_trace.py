"""Capture a short, paired CRC32 schedule and validate both complete replays."""
import argparse
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / 'experiments/lsu-c-load-dependencies'))
from run import require, sha

LOW = """
        using CoreRoi::bits;
        const bool capture = fp_roi.active && roi_tick < 1800;
        const bool intake = !top->rv32_ooo_core__DOT__flush_valid && top->rv32_ooo_core__DOT__ex0_in_ready;
        if (capture) {
            const auto* head = top->rv32_ooo_core__DOT__u_rob__DOT__head_entry;
            const auto* ld = top->rv32_ooo_core__DOT__ld_cmp;
            const auto* cmp = top->rv32_ooo_core__DOT__int_cmp;
            schedule << ++roi_tick << ',' << std::hex
                     << (top->rv32_ooo_core__DOT__u_rob__DOT__rob_head_valid ? bits(head,195,32) : 0) << ','
                     << bits(head,227,16) << ',' << (bits(ld,154,1) ? bits(ld,138,16) : 0) << ','
                     << (bits(cmp,154,1) ? top->rv32_ooo_core__DOT__int_cmp_pc : 0) << ','
                     << (bits(cmp,154,1) ? bits(cmp,138,16) : 0) << ',';
        }
"""
HIGH = r"""
        if (fp_roi.active) {
            const auto* req = top->rv32_ooo_core__DOT__int_ex0_req_q;
            bool issue = intake && top->rv32_ooo_core__DOT__int_ex0_valid_q;
            unsigned pc = issue ? bits(req,369,32) : 0;
            ++total;
            if (pc == 0x80000a9c) {
                if (last_load) {
                    intervals << last_load << ',' << total-last_load;
                    for (auto offset : offsets) intervals << ',' << offset;
                    intervals << '\n';
                }
                last_load = total;
                for (auto& offset : offsets) offset = 0;
            }
            if (last_load) {
                for (unsigned j=0; j<5; ++j)
                    if (pc == interest[j] && !offsets[j]) offsets[j] = total-last_load;
                if (retire_valid && commit_pc == 0x80000a9c && !offsets[5])
                    offsets[5] = total-last_load;
            }
            if (capture) schedule << (issue ? bits(req,369,32) : 0) << ',' << (issue ? bits(req,284,16) : 0)
                     << ',' << (retire_valid ? commit_pc : 0) << ',' << (retire_valid ? commit_insn : 0)
                     << std::dec << std::endl;
        }
"""


def replay(directory, experiment):
    directory.mkdir(parents=True)
    base = ROOT / 'build/experiments' / experiment
    model = base / 'build-v1/sim-normal'
    obj = [model/n for n in ('sim_mem.o','verilated.o','verilated_vcd_c.o','Vrv32_ooo_core__ALL.a')]
    sim = directory/'sim'
    subprocess.run(['g++',model/'sim_main.o',*obj,'-o',sim],check=True)
    require(sha(sim)==sha(model/'rv32_ooo_sim'),'control relink')
    src = (ROOT/'sim/tb/sim_main.cpp').read_text()
    for marker,code in [('    FpRoiProfile fp_roi;', """
    std::ofstream schedule("schedule.csv");
    schedule << "tick,head,head_tag,load_wb_tag,int_wb,int_wb_tag,issue,issue_tag,retire,insn" << std::endl;
    unsigned roi_tick = 0;
    unsigned total = 0, last_load = 0, offsets[6] = {};
    const unsigned interest[] = {0x80000aa8,0x800007f0,0x800007f4,0x800007f8,0x8000080c};
    std::ofstream intervals("intervals.csv");
    intervals << "tick,period,xor,lui,addi,mul,srli,lw_retire" << std::endl;
"""), ('        // Sample memory requests from core',LOW), ('        if (retire_valid) {',HIGH)]:
        require(src.count(marker)==1,marker)
        src=src.replace(marker,code+marker)
    harness=directory/'sim_main.cpp'
    harness.write_text(src)
    subprocess.run(['g++','-O2','-DVM_TRACE=1','-std=c++14','-I/usr/share/verilator/include',
                    '-I/usr/share/verilator/include/vltstd','-I'+str(model),'-I'+str(ROOT/'sim/tb'),
                    harness,*obj,'-o',sim],check=True)
    measurement=base/'measurement-10000ps-v1'
    rows=json.loads((measurement/'summary.json').read_bytes())['records']
    row,=[r for r in rows if r['name']=='crc32']
    cmd=row['execution']['command'].copy()
    cmd[0]=sim
    for prefix,name in [('+memory-audit=','memory.json'),('+profile-core-roi=','profile.json')]:
        idx,=[i for i,v in enumerate(cmd) if str(v).startswith(prefix)]
        cmd[idx]=prefix+str(directory/name)
    with (directory/'dut.log').open('w') as log:
        subprocess.run(cmd,cwd=directory,stdout=log,stderr=subprocess.STDOUT,check=True)
    raw = directory/'intervals.csv'
    with raw.open() as stream:
        reader = csv.reader(stream)
        fields = next(reader)
        patterns = Counter(tuple(map(int, row[1:])) for row in reader)
    with gzip.GzipFile(str(raw)+'.gz', 'wb', mtime=0) as zipped:
        zipped.write(raw.read_bytes())
    raw.unlink()
    summary = [dict(zip(fields[1:], key), count=n) for key,n in patterns.most_common()]
    (directory/'patterns.json').write_text(json.dumps(summary,indent=2)+'\n')
    for name in ['dut.log','profile.json','memory.json']:
        require(sha(directory/name)==sha(measurement/'embench/crc32'/name),name)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path)
    out=parser.parse_args().out.resolve()
    for label,experiment in [('C','lsu-c-head-v1'),('E','lsu-e-incoming-head-v1')]:
        replay(out/label,experiment)

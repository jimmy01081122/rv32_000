"""Archive the scored simulation and the pre/post reset repair databases separately."""
import argparse
from pathlib import Path
import sys

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT/'experiments/lsu-d-head-store-v1'))
from checkpoint import pack
from review_physical import RESULT


def functional(out):
    base = ROOT/'build/experiments/lsu-e-incoming-head-v1'
    files = [base / name for name in ('structure.log', 'pins.log', 'pins/Vincoming_top')]
    for stage in ('measurement-10000ps-v1', 'qualification-v1', 'edges', 'lowering', 'build-v1', 'crc-full'):
        for path in (base/stage).rglob('*'):
            if not path.is_file():
                continue
            if stage == 'build-v1' and path.name != 'rv32_ooo_sim' and path.suffix not in ('.log', '.dat', '.json'):
                continue
            if path.name != 'sim':
                files.append(path)
    pack(ROOT, out, 'functional', files)


def physical(base, out, stage):
    files = []
    stages = ('mapping-v1','grt','eco','guard') if stage == 'guard' else (stage,)
    for name in stages:
        folder = base/name
        files.extend(folder/p for p in ('run.json','job.json','make.log','constraint.sdc'))
    if stage == 'guard':
        files.extend([base/'grt/E.v', base/'mapping-v1'/RESULT/'1_2_yosys.v'])
        files.extend(p for p in (base/'response-paths-C').rglob('*') if p.is_file())
    else:
        files.extend([folder/'reset_guard.mk',folder/'reset_guard.tcl'])
    files.extend(folder/RESULT/('5_1_grt.'+ext) for ext in ('odb','sdc'))
    for sub in ('sta-global-route','response-paths-SS','reports'):
        files.extend(p for p in (folder/sub).rglob('*') if p.is_file())
    if stage == 'reset-guard':
        files.extend(p for p in (folder/'clock-boundary').rglob('*') if p.is_file())
    pack(base, out, stage, files)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['functional','guard','reset-guard'])
    parser.add_argument('--base',type=Path,default=ROOT/'build/experiments/lsu-e-incoming-head-v1')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if (args.out/(args.stage+'.tar.gz')).exists():
        parser.error('choose a fresh archive destination')
    if args.stage == 'functional':
        functional(args.out)
    else:
        physical(args.base,args.out,args.stage)

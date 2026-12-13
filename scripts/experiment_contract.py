"""Bind independent authorized LSU experiments to the immutable baseline."""
import json
from pathlib import Path
from baseline_contract import ROOT, MANIFEST, load, validate, sha

BASELINE_COMMIT='58a4159da0372b3286758be1e6c1b50f9f28cc27'
BASELINE_INPUTS_SHA256='ad56ddd224ec34bd78f9fdef542a6b06535581927db3af395988ba6cbafe4bad'
ALLOWED_RTL={'rtl/lsu/rv32_ooo_lsu.sv'}
EXPERIMENT_IDS={'lsu-a-v1','lsu-b-v1','lsu-ab-v1','lsu-load-arb-v1','lsu-rob-room-v1','lsu-c-head-v1','lsu-d-head-store-v1','lsu-e-incoming-head-v1','soc-fetch-recovery-v1','soc-mmio-order-v1'}
ROOM_RTL=ALLOWED_RTL | {'rtl/core/rv32_ooo_core.sv','rtl/rob/rv32_ooo_rob.sv'}
SIM_INPUTS=['scripts/build_sim.sh','sim/scripts/rv32_ooo_core.f','sim/tb/sim_main.cpp','sim/tb/sim_mem.cpp',
            *[str(p.relative_to(ROOT)) for p in sorted((ROOT/'sim/tb').glob('*.h'))]]
PHYSICAL_INPUTS=['physical/asap7/baseline/config.mk','physical/asap7/baseline/lower_processes.tcl',
                 'physical/asap7/baseline/eco.mk','physical/asap7/baseline/repair.tcl',
                 'physical/asap7/baseline/report.tcl','physical/asap7/baseline/timing_common.tcl',
                 'physical/asap7/toolchain.lock']


def reference_sha(name):
    # Minimal pinned sv2v images have no git. This hash-only inventory was
    # extracted from git show BASELINE_COMMIT, then anchored here by its SHA.
    path=ROOT/'experiments/lsu-a-v1/baseline-inputs.json'
    if sha(path)!=BASELINE_INPUTS_SHA256:raise ValueError('baseline input inventory changed')
    inventory=json.loads(path.read_text())
    if inventory['baseline_commit']!=BASELINE_COMMIT:raise ValueError('baseline inventory revision changed')
    return inventory['files_sha256'][name]


def validate_experiment(contract):
    if contract.get('experiment_id') not in EXPERIMENT_IDS or contract.get('baseline_commit')!=BASELINE_COMMIT:
        raise ValueError('unrecognized experiment or baseline commit')
    if contract.get('state')!='inputs_frozen':raise ValueError('candidate inputs not frozen')
    allowed=ROOM_RTL if contract['experiment_id']=='lsu-rob-room-v1' else ALLOWED_RTL
    if contract['experiment_id']=='lsu-c-head-v1':
        allowed=ROOM_RTL | {'rtl/pkg/rv32_ooo_types.sv'}
        parent=ROOT/'experiments/lsu-rob-room-v1/manifest.json'
        digest='18af0ee3cfbdc5fb85d76d07b305a7a85e31b891c2fcbef8740fb36e4c732cde'
        if (sha(parent)!=digest or contract.get('parent_manifest_sha256')!=digest
                or contract.get('parent_commit')!='c2d7239412d44578de8c2449a7b1462f8eaa9486'):
            raise ValueError('ROOM parent identity changed')
        parent_rtl=json.loads(parent.read_text())['candidate_rtl_files_sha256']
        changes={n for n,h in contract['candidate_rtl_files_sha256'].items() if parent_rtl.get(n)!=h}
        if changes!=allowed-{'rtl/core/rv32_ooo_core.sv'}:
            raise ValueError('candidate changes differ from the isolated C delta')
    if contract['experiment_id'] in ('lsu-d-head-store-v1','lsu-e-incoming-head-v1'):
        parent_commit = ('26cfe1710be11af292c4b5206e9e602aeca18e4a' if contract['experiment_id']=='lsu-e-incoming-head-v1'
                         else '1a140d7e95018fa5f940a24aebd18009e3365f15')
        allowed=ROOM_RTL | {'rtl/pkg/rv32_ooo_types.sv'}
        parent=ROOT/'experiments/lsu-c-head-v1/manifest.json'
        digest='d521158dbbc5c8b19772bed999cbd7d841765ca2fc281236141594e5ca4475eb'
        if (contract.get('parent_experiment')!='lsu-c-head-v1' or sha(parent)!=digest
                or contract.get('parent_manifest_sha256')!=digest
                or contract.get('parent_commit')!=parent_commit):
            raise ValueError('C parent identity changed')
        parent_rtl=json.loads(parent.read_text())['candidate_rtl_files_sha256']
        changes={n for n,h in contract['candidate_rtl_files_sha256'].items() if parent_rtl.get(n)!=h}
        if changes!=ROOM_RTL:
            raise ValueError('candidate changes differ from the isolated C-to-candidate delta')
    if contract['experiment_id']=='soc-fetch-recovery-v1':
        parent=ROOT/'experiments/lsu-e-incoming-head-v1/manifest.json'
        digest='937089b3f53b21ef7ab744f944c8fdd5a862049add347a16e7d1755d414a2ab3'
        if (contract.get('parent_experiment')!='lsu-e-incoming-head-v1' or sha(parent)!=digest
                or contract.get('parent_manifest_sha256')!=digest
                or contract.get('parent_commit')!='64f1abb3144b718cc187c9a8188f6e6059ca8b98'):
            raise ValueError('E parent identity changed')
        parent_rtl=json.loads(parent.read_text())['candidate_rtl_files_sha256']
        changes={n for n,h in contract['candidate_rtl_files_sha256'].items() if parent_rtl.get(n)!=h}
        if changes!={'rtl/frontend/rv32_ooo_frontend.sv','rtl/core/rv32_ooo_core.sv'}:
            raise ValueError('only frontend and core integration may change for fetch recovery')
        allowed=ROOM_RTL | {'rtl/pkg/rv32_ooo_types.sv','rtl/frontend/rv32_ooo_frontend.sv'}
    if contract['experiment_id']=='soc-mmio-order-v1':
        parent=ROOT/'experiments/soc-fetch-recovery-v1/manifest.json'
        digest='b4b4a1ef38c1655d86038a990c8867bf16a547410beb49b0a0ba79209fd7251d'
        if (contract.get('parent_experiment')!='soc-fetch-recovery-v1' or sha(parent)!=digest
                or contract.get('parent_manifest_sha256')!=digest
                or contract.get('parent_commit')!='070ef2fa9496070c0f43443484a0bcb0e75c0fdf'):
            raise ValueError('fetch recovery parent identity changed')
        parent_contract=json.loads(parent.read_text())
        parent_rtl=parent_contract['candidate_rtl_files_sha256']
        changes={n for n,h in contract['candidate_rtl_files_sha256'].items() if parent_rtl.get(n)!=h}
        if changes!=ALLOWED_RTL:
            raise ValueError('only the LSU may change for device ordering')
        allowed=set(parent_contract['allowed_rtl_changes'])
    if set(contract.get('allowed_rtl_changes',[]))!=allowed:
        raise ValueError('only the experiment-specific approved RTL scope is allowed')
    if (sha(MANIFEST)!=contract['baseline_manifest_sha256']
            or sha(MANIFEST)!=reference_sha(str(MANIFEST.relative_to(ROOT)))):
        raise ValueError('frozen baseline manifest changed')
    baseline=load();validate(baseline)
    if baseline['state']!='frozen':raise ValueError('baseline not frozen')
    expected=contract['candidate_rtl_files_sha256'];original=baseline['rtl_files_sha256']
    if set(expected)!=set(original):raise ValueError('RTL input file set changed')
    changed={name for name in expected if expected[name]!=original[name]}
    if changed!=allowed:raise ValueError('candidate changes differ from the approved RTL scope')
    for name,digest in expected.items():
        if sha(ROOT/name)!=digest:raise ValueError('live candidate RTL changed: '+name)
    for names,key in [(SIM_INPUTS,'simulation_inputs_sha256'),(PHYSICAL_INPUTS,'physical_inputs_sha256')]:
        wanted=contract[key]
        if set(wanted)!=set(names):raise ValueError('comparison input file set changed: '+key)
        for name,digest in wanted.items():
            if sha(ROOT/name)!=digest or reference_sha(name)!=digest:
                raise ValueError('baseline simulation/physical policy changed: '+name)
    memory=baseline['memory']
    if contract.get('memory_ps')!=10000 or any(memory[k]!=10000 for k in
            ['reference_core_period_ps','instruction_response_ps','instruction_initiation_interval_ps','data_response_ps']):
        raise ValueError('memory service must stay at the frozen 10000 ps')
    if contract.get('planning_targets')!=baseline['planning_targets']:
        raise ValueError('approved planning targets changed')
    return baseline


def load_experiment(path):
    path=Path(path).resolve()
    if not path.is_relative_to(ROOT/'experiments'):raise ValueError('experiment contract must be tracked under experiments/')
    contract=json.loads(path.read_text())
    if path!=ROOT/'experiments'/contract.get('experiment_id','')/'manifest.json':
        raise ValueError('experiment identity does not match its canonical path')
    return contract,validate_experiment(contract)

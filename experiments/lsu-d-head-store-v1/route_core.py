"""Build and repair a TT global route from the selected measured core and the frozen FPU."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from map_core import load_file

def read(path):
    return json.loads(path.read_bytes())

def require(condition, message):
    if not condition:
        raise ValueError(message)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", choices=("C", "D", "E"), default="D")
    parser.add_argument("stage", choices=["grt", "eco", "guard"])
    parser.add_argument("--from", dest="prior", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    sys.path[:0] = [str(root/"scripts"), str(root/"experiments/fpu-mapping-v1")]
    from baseline_contract import sha
    from experiment_contract import load_experiment
    from run_physical_job import execute, write_json
    from link_shared import REL, MODULE, modules, interface
    from compare_mapped import canonical_graph
    here = Path(__file__).resolve()
    experiment_id = {"C": "lsu-c-head-v1", "D": "lsu-d-head-store-v1", "E": "lsu-e-incoming-head-v1"}[args.candidate]
    base = root / "build/experiments" / experiment_id
    prior, out = args.prior.resolve(), args.out.resolve()
    require(prior.is_relative_to(base) and out.is_relative_to(base) and not out.exists(), "invalid stage directories")
    parent = read(prior/"run.json")
    expected = {"grt":"mapping","eco":"grt","guard":"eco"}
    require(parent["stage"]==expected[args.stage] and parent["returncode"]==0 and parent["flow_completed"]
            and parent["input_identities_unchanged"] and sha(prior/"make.log")==parent["log_sha256"],"predecessor failed")
    require(all(sha(Path(p))==h for p,h in parent["inputs"].items()), "input changed since preceding stage")
    manifest = root / "experiments" / experiment_id / "manifest.json"
    load_experiment(manifest)
    native = root/"experiments/lsu-b-validation-v2"
    policy = load_file(native/"physical.py")
    subprocess.run(["sha256sum","--quiet","--strict","-c",str(policy.MANIFEST)], check=True)
    require(subprocess.check_output(["git","-C","/orfs-source","rev-parse","HEAD"],text=True).strip()
            == "8359fde81991e6118b15b8a93fcde606b577794d","wrong ORFS commit")
    out.mkdir(parents=True)
    sdc = out/"constraint.sdc"
    sdc.write_text(policy.SDC)
    inputs = [here,manifest,prior/"run.json",sdc,policy.MANIFEST,native/"physical.py",
              *[p for p in (root/"physical/asap7/baseline").iterdir() if p.is_file()]]
    cmd = list(parent["command"])
    cmd = ["WORK_HOME="+str(out) if a.startswith("WORK_HOME=") else
           "RV32_SDC="+str(sdc) if a.startswith("RV32_SDC=") else a for a in cmd[:-1]]
    go = args.stage
    if go == "grt":
        archive = root/"docs/evidence/2026-10-27/fpu-mapping-repair/runs"
        ref = archive/"shared-linked-v1/link-manifest.json"
        require(sha(ref)=="5c21f821c3e876d7afb898c45709ce45b2eb561fbeba81f7111bd75b9426829c","shared FPU reference changed")
        unit = read(ref)
        refdir = archive/"shared-unit-v1"/REL
        fpfile = out/"unit.v"
        fpfile.write_bytes(gzip.decompress((refdir/"1_2_yosys.v.gz").read_bytes()))
        require(sha(fpfile)==unit["unit_netlist_sha256"],"shared FPU netlist changed")
        core_file = prior/REL/"1_2_yosys.v"
        mapped = modules(core_file)
        fp = modules(fpfile)[MODULE]
        live = read(prior/REL/"fp_mapped.rtlil.json")["modules"][MODULE]
        frozen = json.loads(gzip.decompress((refdir/"fp_mapped.rtlil.json.gz").read_bytes()))["modules"][MODULE]
        require(set(mapped)=={"rv32_ooo_core",MODULE} and interface(live)==interface(frozen)==unit["interface"]
                and canonical_graph(frozen)[1]==unit["shared_fpu_graph_sha256"]
                and hashlib.sha256(fp).hexdigest()==unit["shared_fpu_body_sha256"],"shared FPU interface or graph differs")
        netlist = out / (args.candidate + ".v")
        netlist.write_bytes(mapped["rv32_ooo_core"]+b"\n"+fp+b"\n")
        require(modules(netlist)=={"rv32_ooo_core":mapped["rv32_ooo_core"],MODULE:fp},"linked module body changed")
        inputs.extend([core_file, ref, netlist, fpfile])
        cfg = root/"physical/asap7/baseline/config.mk"
        cmd = ["DESIGN_CONFIG="+str(cfg) if a.startswith("DESIGN_CONFIG=") else
               "VERILOG_FILES="+str(netlist) if a.startswith("VERILOG_FILES=") else a for a in cmd]
        cmd.extend(["SYNTH_NETLIST_FILES="+str(netlist),"grt"])
    else:
        (out/REL).mkdir(parents=True)
        for ext in ("sdc","odb"):
            src = prior/REL/("5_1_grt."+ext)
            target = out/REL/("5_0_grt_input."+ext)
            os.link(src,target)
            inputs.append(target)
        if go=="eco":
            cmd[cmd.index("-f")+1] = str(root/"physical/asap7/baseline/eco.mk")
            cmd.extend(["SLEW_MARGIN=45","HOLD_SLACK_MARGIN=40","baseline-grt-eco"])
        else:
            model = subprocess.check_output(["git","show","1a140d7e95018fa5f940a24aebd18009e3365f15:docs/evidence/2026-10-29/lsu-b-complete-validation/runs/guard-buffer.json"])
            require(hashlib.sha256(model).hexdigest()=="8a0566985b9427b5a6621788a9e2d2f1e4e61ef4dee18bf419f500bf9752ea59","buffer model changed")
            cell = json.loads(model)["modules"]["BUFx2_ASAP7_75t_R"]
            require(not cell["cells"] and cell["ports"]["A"]["bits"]==cell["ports"]["Y"]["bits"],"guard is not an identity buffer")
            cmd[cmd.index("-f")+1] = str(native/"ready_guard.mk")
            cmd.append("ready-hold-guard")
            inputs.extend([native/"ready_guard.tcl",native/"ready_guard.mk"])
    hashes = {str(p):sha(p) for p in inputs}
    report = out/"run.json"
    write_json(report,dict(stage=go,source_commit=parent["source_commit"],inputs=hashes,command=cmd,passed=False))
    spec = out/"job.json"
    write_json(spec,dict(report=str(report),log=str(out/"make.log"),cwd=str(root),command=cmd,inputs=hashes))
    require(execute(spec)==0,"native stage failed: "+go)
    require(all((out/REL/("5_1_grt."+ext)).is_file() for ext in ("odb","sdc")),"missing output database/SDC")
    if go=="eco":
        require("RV32_GRT_FULL_ROUTE_COMPLETE" in (out/"make.log").read_text(),"full reroute incomplete")
    if go=="guard":
        audit = read(out/"reports/asap7/rv32_post_lsu_v1/base/ready_guard_connectivity.json")
        require(audit["passed"] and audit["all_other_cells_masters_pins_ports_unchanged"] and
                audit["final_cells"]==audit["original_cells"]+1 and audit["redirected_input_loads"]>0,"ready guard audit failed")
if __name__=="__main__":
    main()

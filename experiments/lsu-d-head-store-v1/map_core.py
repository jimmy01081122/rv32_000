"""Map the selected core with the project's accepted isolated-FPU synthesis constraints."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

def load_file(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", choices=("C", "D", "E"), default="D")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    sys.path.insert(0, str(root / "scripts"))
    from baseline_contract import sha
    from experiment_contract import load_experiment
    from run_physical_job import execute, write_json
    experiment_id = {"C": "lsu-c-head-v1", "D": "lsu-d-head-store-v1", "E": "lsu-e-incoming-head-v1"}[args.candidate]
    manifest = root / "experiments" / experiment_id / "manifest.json"
    experiment, _ = load_experiment(manifest)
    base = root / "build/experiments" / experiment_id
    out = args.out.resolve()
    if not out.is_relative_to(base) or out.exists():
        raise ValueError("fresh candidate build directory required")
    lowered = base / "lowering" / (args.candidate + ".v")
    proof = lowered.with_suffix(".lowering.json")
    data = json.loads(proof.read_text())
    if not (data["passed"] and data["rtl_files_sha256"] == experiment["candidate_rtl_files_sha256"]
            and data["lowered_rtl_sha256"] == sha(lowered) and data["experiment_manifest_sha256"] == sha(manifest)):
        raise ValueError("lowered candidate identity changed")
    flow = root / "experiments/fpu-mapping-v1/run_synthesis.py"
    policy = load_file(flow)
    platform = policy.PLATFORM_MANIFEST
    if subprocess.check_output(["git","-C","/orfs-source","rev-parse","HEAD"],text=True).strip() != "8359fde81991e6118b15b8a93fcde606b577794d":
        raise ValueError("wrong OpenROAD-flow-scripts commit")
    for repo in (root, "/orfs-source"):
        if subprocess.check_output(["git","-C",str(repo),"status","--porcelain"]):
            raise ValueError("dirty input repository " + str(repo))
    subprocess.run(["sha256sum","--quiet","--strict","-c",str(platform)],check=True)
    out.mkdir(parents=True)
    sdc = out / "constraint.sdc"
    sdc.write_text(policy.SDC)
    config = root / "physical/asap7/fpu-isolated/config.mk"
    tools = "/OpenROAD-flow-scripts/tools/install/"
    platforms = "/OpenROAD-flow-scripts/flow/platforms"
    command = ["make", "-f", "/orfs-source/flow/Makefile", "FLOW_HOME=/orfs-source/flow",
               "PLATFORM_DIR="+platforms+"/asap7", "PLATFORMS_DIR="+platforms,
               "OPENROAD_EXE="+tools+"OpenROAD/bin/openroad", "YOSYS_EXE="+tools+"yosys/bin/yosys",
               "RV32_ROOT="+str(root), "RV32_SDC="+str(sdc), "WORK_HOME="+str(out),
               "DESIGN_CONFIG="+str(config), "VERILOG_FILES="+str(lowered), "NUM_CORES=2",
               "GPL_RANDOM_SEED=", "CORNER=TC", "CORNERS=typical", "REPORT_CLOCK_SKEW=0",
               "OPT_POST_GRT_WNS=0", "ADDER_MAP_FILE=", "synth"]
    inputs = {str(p):sha(p) for p in [Path(__file__).resolve(),manifest,flow,platform,sdc,
              config,config.with_name("synth.tcl"),lowered,proof]}
    report = out / "run.json"
    write_json(report,dict(stage="mapping",source_commit=subprocess.check_output(
               ["git","rev-parse","HEAD"],text=True).strip(),inputs=inputs,command=command,passed=False))
    job = out / "job.json"
    write_json(job,dict(report=str(report),log=str(out/"make.log"),cwd=str(root),command=command,inputs=inputs))
    return execute(job)
if __name__=="__main__":
    raise SystemExit(main())

"""Apply the existing audited one-buffer guard to rst on E's post-guard database."""
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from run_physical_job import digest, execute, write_json

BASE = ROOT / "build/experiments/lsu-e-incoming-head-v1"
REL = Path("results/asap7/rv32_post_lsu_v1/base")


def main():
    prior, out = BASE / "guard", BASE / "reset-guard"
    parent = json.loads((prior / "run.json").read_bytes())
    if not (parent["stage"] == "guard" and parent["flow_completed"] and
            digest(prior / "make.log") == parent["log_sha256"] and
            all(digest(p) == sha for p, sha in parent["inputs"].items())):
        raise ValueError("invalid preceding route")
    odb = prior / REL / "5_1_grt.odb"
    sta = json.loads((prior / "sta-global-route/summary.json").read_bytes())
    if not sta["passed"] or sta["input_sha256"] != digest(odb):
        raise ValueError("pre-repair STA database mismatch")

    # Reuse the exact placement, complete reroute, and all-pin connectivity audit.
    template = ROOT / "experiments/lsu-b-validation-v2"
    tcl = (template / "ready_guard.tcl").read_text()
    if tcl.count("dmem_req_ready") != 2:
        raise ValueError("unexpected input guard template")
    (out / REL).mkdir(parents=True)
    driver = out / "reset_guard.tcl"
    driver.write_text(tcl.replace("dmem_req_ready", "rst").replace("rv32_ready_hold_guard", "rv32_reset_hold_guard")
                      .replace("ready_guard_", "reset_guard_"))
    makefile = out / "reset_guard.mk"
    makefile.write_text((template / "ready_guard.mk").read_text().replace(
        "$(RV32_ROOT)/experiments/lsu-b-validation-v2/ready_guard.tcl", str(driver)))
    sdc = out / "constraint.sdc"
    shutil.copyfile(prior / sdc.name, sdc)
    sources = [Path(__file__), prior / "run.json", prior / "sta-global-route/summary.json",
               driver, makefile, sdc, template / "ready_guard.tcl", template / "ready_guard.mk"]
    for ext in ("odb", "sdc"):
        target = out / REL / ("5_0_grt_input." + ext)
        target.hardlink_to(prior / REL / ("5_1_grt." + ext))
        sources.append(target)
    cmd = [arg.replace(str(prior)+"/constraint.sdc", str(sdc)).replace("WORK_HOME="+str(prior), "WORK_HOME="+str(out))
           for arg in parent["command"]]
    cmd[cmd.index("-f")+1] = str(makefile)
    inputs = {str(p):digest(p) for p in sources}
    report = out / "run.json"
    write_json(report, dict(stage="reset-guard", source_commit=parent["source_commit"], command=cmd, inputs=inputs))
    job = out / "job.json"
    write_json(job, dict(report=str(report), log=str(out / "make.log"), cwd=str(ROOT), command=cmd, inputs=inputs))
    if execute(job):
        raise RuntimeError("reset hold repair failed")
    audit = json.loads((out / "reports/asap7/rv32_post_lsu_v1/base/reset_guard_connectivity.json").read_bytes())
    if not (audit["passed"] and audit["all_other_cells_masters_pins_ports_unchanged"] and
            audit["final_cells"] == audit["original_cells"]+1 and audit["redirected_input_loads"] > 0):
        raise ValueError("reset connectivity audit failed")


if __name__ == "__main__":
    main()

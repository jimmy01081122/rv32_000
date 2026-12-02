"""Read mapped cells or restored global routes and report the five dmem output groups."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

def sha(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for chunk in iter(lambda:stream.read(1<<20), b""):
            h.update(chunk)
        return h.hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["mapped","global-route"])
    parser.add_argument("--stage",required=True,type=Path)
    args = parser.parse_args()
    root, stage = Path.cwd(), args.stage.resolve()
    source = Path(__file__).with_name("timing.tcl")
    odb = stage/"results/asap7/rv32_post_lsu_v1/base/5_1_grt.odb"
    netlist = stage/"D.v"
    original = (stage/"constraint.sdc").read_text()
    if original.count("-period 14000 ")!=1:
        raise ValueError("unexpected construction period")
    outputs = stage/("sta-"+args.mode)
    outputs.mkdir()
    sdc = outputs/"common.sdc"
    sdc.write_text(original.replace("-period 14000 ","-period 10000 "))
    model = netlist if args.mode=="mapped" else odb
    tool = Path("/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad")
    receipt = dict(mode=args.mode,period_ps=10000,input_sha256=sha(model),openroad_sha256=sha(tool),
                   common_sdc_sha256=sha(sdc),driver_sha256=sha(source),corners=[],passed=False)
    def save():
        (outputs/"summary.json").write_text(json.dumps(receipt,indent=2)+"\n")
    save()
    for corner in ("SS","TT","FF"):
        out = outputs/corner
        out.mkdir()
        env = dict(os.environ, RV32_ROOT=str(root),RV32_REPORT_DIR=str(out),RV32_PATH_MODE=args.mode,
                   RV32_NETLIST=str(netlist),RV32_SCREEN_SDC=str(sdc),RV32_ODB=str(odb),RV32_PERIODS_PS="10000",
                   RV32_CORNER=corner)
        with (out/"openroad.log").open("w") as log:
            proc=subprocess.run([str(tool),"-exit","-no_init","-threads","1",str(source)],env=env,stdout=log,stderr=subprocess.STDOUT)
        ok = proc.returncode==0 and all("slack" in (out/(n+".rpt")).read_text() for n in
              ("dmem_req_valid","dmem_req_wen","dmem_req_addr","dmem_req_byte_en","dmem_req_wdata"))
        receipt["corners"].append(dict(corner=corner,returncode=proc.returncode,passed=ok,
              file_hashes={p.name:sha(p) for p in sorted(out.iterdir()) if p.is_file()}))
        save()
        if not ok:raise RuntimeError("incomplete timing report "+corner)
    receipt["passed"] = sha(model)==receipt["input_sha256"]
    save()
    if not receipt["passed"]:raise RuntimeError("timing input changed")
if __name__=="__main__":
    main()

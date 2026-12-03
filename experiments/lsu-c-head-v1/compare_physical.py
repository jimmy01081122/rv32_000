"""Compare C and D on matched cells, clocks, tools, and fixed SS request endpoints."""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
D = HERE.with_name("lsu-d-head-store-v1")
sys.path.insert(0, str(D))
from review_physical import CORNERS, PORTS, check_trials, read, recorded_input, require, review, sha, worst_path

ENDS = {
    "C": ("int_ex0_req_q[71]$", dict(addr="dmem_req_addr[17]", wdata="dmem_req_wdata[11]",
                                     byte_en="dmem_req_byte_en[2]", valid="dmem_req_valid", wen="dmem_req_wen")),
    "D": ("int_ex0_req_q[190]$", dict(addr="dmem_req_addr[7]", wdata="dmem_req_wdata[27]",
                                      byte_en="dmem_req_byte_en[1]", valid="dmem_req_valid", wen="dmem_req_wen")),
}


def command(job, experiment, letter):
    root = job["cwd"]
    build = f"{root}/build/experiments/{experiment}"
    normalized = []
    for arg in job["command"]:
        if arg == "RV32_ROOT=" + root:
            normalized.append("RV32_ROOT=$ROOT")
        else:
            normalized.append(arg.replace(build + "/", "$BUILD/").replace(root + "/", "$ROOT/")
                              .replace(f"/{letter}.v", "/CORE.v"))
    return normalized


def check_flow(c, d):
    shared = {}
    for stage in ("mapping-v1", "grt", "eco", "guard"):
        jobs = [read(folder / stage / "job.json") for folder in (c, d)]
        for folder, job in zip((c, d), jobs):
            require(job["command"] == read(folder / stage / "run.json")["command"], stage + " receipt differs")
        require(command(jobs[0], HERE.name, "C") == command(jobs[1], D.name, "D"),
                stage + " construction command differs")
        require(sha(c / stage / "constraint.sdc") == sha(d / stage / "constraint.sdc"), stage + " constraints")
        # Shared construction scripts, tools/PDK lock and fixed FPU reference.
        inputs = []
        for job in jobs:
            files = {}
            for path, digest in job["inputs"].items():
                if path.startswith(job["cwd"] + "/"):
                    name = Path(path).relative_to(job["cwd"]).as_posix()
                    if (name.startswith(("physical/", "experiments/fpu-mapping-v1/", "experiments/lsu-b-validation-v2/",
                                         "docs/evidence/")) or name.endswith("/grt/unit.v")):
                        files["shared_fpu_unit.v" if name.endswith("/grt/unit.v") else name] = digest
            inputs.append(files)
        require(inputs[0] and inputs[0] == inputs[1], stage + " physical policy differs")
        shared.update(inputs[0])
    require("shared_fpu_unit.v" in shared, "missing frozen FPU")
    return shared


def output_pins(report, start):
    # Expanded paths contain a fanout and capacitance column on driving pins.
    rows = []
    for line in report.read_text().split("data arrival time")[0].splitlines():
        match = re.match(r"^\s*\d+\s+[\d.]+\s+[\d.]+\s+[\d.]+\s+([\d.]+)\s+([\^v])\s+(\S+)\s+\(", line)
        if match:
            time, edge, pin = match.groups()
            if rows or pin.startswith(start + "/Q"):
                rows.append((pin, edge, float(time)))
    require(rows, f"missing launch pin in {report}")
    return rows


def common_prefix(paths):
    common = []
    for row in zip(*paths):
        if len(set(row)) != 1:
            break
        common.append(row[0])
    if not common:
        return None
    return dict(launch=common[0][0], launch_arrival_ps=common[0][2], last_shared_pin=common[-1][0],
                last_shared_arrival_ps=common[-1][2], shared_delay_ps=round(common[-1][2] - common[0][2], 2))


def matched(folder, physical, candidate, reference):
    guard = folder / "guard"
    dest = guard / "matched-pairs-ss"
    hashes = {Path(p).name: h for h, p in
              (line.split() for line in (dest / "inputs.sha256").read_text().splitlines())}
    drivers = [HERE / "matched_ports.tcl", *(ROOT / "physical/asap7/baseline" / name
                                             for name in ("report.tcl", "timing_common.tcl"))]
    require(hashes == {"5_1_grt.odb": physical["guard_odb_sha256"], "openroad": physical["openroad_sha256"],
                       **{p.name: sha(p) for p in drivers}}, candidate + " matched inputs")
    # Reanalysis of the same routed DB must reproduce the independent global result.
    _, rerun = check_trials(dest, "SS", [10000])
    original = physical["corners"]["SS"]
    nominal = next(t for t in original["trials"] if t["period_ps"] == 10000)
    require(rerun == [nominal], candidate + " SS replay")
    start, ends = ENDS[reference]
    per_port, paths = {}, []
    for port in PORTS:
        report = dest / reference / ("dmem_req_" + port + ".rpt")
        require(report.read_text().count("Startpoint:") == 1, candidate + " ambiguous path " + port)
        path = worst_path(report)
        require(path["start"].startswith(start) and path["end"] == ends[port]
                and path["group"] == "reg2out", candidate + " matched path " + port)
        whole = original["request_ports_at_10000_ps"][port]
        require(path["slack_ps"] >= whole["slack_ps"] - 0.011, candidate + " group slack " + port)
        if candidate == reference:
            require(path == whole, candidate + " group minimum differs from the fixed path")
        pins = output_pins(report, path["start"])
        arrival = float(re.search(r"^\s*([\d.]+)\s+data arrival time\s*$", report.read_text(), re.M)[1])
        per_port[port] = dict(**path, launch_output_arrival_ps=pins[0][2], port_arrival_ps=arrival,
                              launch_output_to_port_ps=round(arrival - pins[0][2], 2),
                              cell_outputs_after_launch=len(pins) - 1)
        paths.append(pins)
    return per_port, common_prefix(paths)


def closed_period(physical):
    corners = [{t["period_ps"]: t["meets_timing"] for t in physical["corners"][c]["trials"]} for c in CORNERS]
    passing = sorted(p for p in corners[0] if all(c[p] for c in corners))
    if not passing:
        return None
    period = passing[0]
    require(all(period - 100 in c for c in corners) and not all(c[period - 100] for c in corners),
            "missing adjacent failing trial")
    return period


def compare(c, d):
    cp, dp = review(c, "C"), review(d, "D")
    require(dp == read(ROOT / "docs/evidence" / D.name / "physical/review.json"), "D archived review differs")
    require(cp["openroad_sha256"] == dp["openroad_sha256"], "analysis binary differs")
    shared = check_flow(c, d)
    reports = [read(f / "guard/sta-global-route/summary.json") for f in (c, d)]
    for key in ("driver_sha256", "common_sdc_sha256"):
        require(reports[0][key] == reports[1][key], "timing identity " + key)
    lowering = read(c / "lowering/C.lowering.json")
    manifest = ROOT / "experiments" / HERE.name / "manifest.json"
    require(lowering["passed"] and lowering["input_identities_unchanged"] and
            lowering["experiment_manifest_sha256"] == sha(manifest) and
            lowering["rtl_files_sha256"] == read(manifest)["candidate_rtl_files_sha256"] and
            sha(c / "lowering/C.v") == lowering["lowered_rtl_sha256"] ==
            recorded_input(read(c / "mapping-v1/run.json"), "lowering/C.v"), "C lowered RTL")
    pairs = {}
    for reference in ("C", "D"):
        cm, c_prefix = matched(c, cp, "C", reference)
        dm, d_prefix = matched(d, dp, "D", reference)
        ports = {}
        for port in PORTS:
            cport, dport = cm[port], dm[port]
            ports[port] = dict(C=cport, D=dport,
                               D_minus_C_slack_ps=round(dport["slack_ps"] - cport["slack_ps"], 2),
                               D_minus_C_data_delay_ps=round(dport["launch_output_to_port_ps"]
                                                            - cport["launch_output_to_port_ps"], 2))
        pairs[reference] = dict(ports=ports, shared_prefix={"C": c_prefix, "D": d_prefix})
    return dict(C=cp, D=dp, C_closed_period_ps=closed_period(cp), D_closed_period_ps=closed_period(dp),
                D_minus_C_area_um2=dp["standard_cell_area_um2"] - cp["standard_cell_area_um2"],
                D_over_C_area=dp["standard_cell_area_um2"] / cp["standard_cell_area_um2"],
                matched_SS_10000_ps_by_reference=pairs,
                shared_flow_inputs_sha256=shared)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--c", type=Path, required=True)
    ap.add_argument("--d", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    result = compare(args.c.resolve(), args.d.resolve())
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")

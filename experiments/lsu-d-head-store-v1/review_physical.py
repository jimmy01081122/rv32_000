"""Review archived global-route stages and all independently reported clock trials."""
import argparse
import json
import math
import re
from pathlib import Path

from timing import sha

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RESULT = Path("results/asap7/rv32_post_lsu_v1/base")
CORNERS = ("SS", "TT", "FF")
PORTS = ("addr", "wdata", "byte_en", "valid", "wen")


def read(path):
    return json.loads(path.read_bytes())


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def recorded_input(receipt, suffix):
    matches = [value for path, value in receipt["inputs"].items() if path.endswith("/" + suffix)]
    require(len(matches) == 1, suffix)
    return matches[0]


def worst_path(report):
    paths = []
    for block in report.read_text().split("Startpoint: ")[1:]:
        slack = re.search(r"^\s*(-?[\d.]+)\s+slack\b", block, re.M)
        if not slack:
            raise ValueError("missing slack in " + str(report))
        paths.append(dict(start=block.split()[0], end=re.search(r"^Endpoint: (\S+)", block, re.M)[1],
                          group=re.search(r"^Path Group: (\S+)", block, re.M)[1],
                          slack_ps=float(slack[1])))
    return min(paths, key=lambda path: path["slack_ps"])


def check_stages(base, source, candidate="D", *, compact_archive=False):
    stages = ("mapping-v1", "grt", "eco", "guard")
    expected_stages = ("mapping", "grt", "eco", "guard")
    receipts = {stage: read(base / stage / "run.json") for stage in stages}
    for stage, label in zip(stages, expected_stages):
        folder = base / stage
        r = receipts[stage]
        require(r["stage"] == label and r["source_commit"] == source and r["flow_completed"]
                and r["returncode"] == 0 and r["job_state"] == "finished" and r["input_identities_unchanged"]
                and not r["input_mismatches"] and r["log_sha256"] == sha(folder / "make.log"), stage)
        require(read(folder / "job.json")["inputs"] == r["inputs"], stage + " inputs")
        period = 5500 if label == "mapping" else 14000
        sdc = folder / "constraint.sdc"
        require(sha(sdc) == recorded_input(r, stage + "/constraint.sdc") and
                f"-period {period} " in sdc.read_text(), stage + " constraints")
    for prior, next_stage in zip(stages, stages[1:]):
        require(sha(base / prior / "run.json") == recorded_input(receipts[next_stage], prior + "/run.json"),
                next_stage + " predecessor")
    for prior, next_stage in (("grt", "eco"), ("eco", "guard")):
        for ext in ("odb", "sdc"):
            path = base / prior / RESULT / ("5_1_grt." + ext)
            expected = recorded_input(receipts[next_stage], "5_0_grt_input." + ext)
            if compact_archive and not path.exists():
                require(re.fullmatch("[0-9a-f]{64}", expected), next_stage + " input digest")
            else:
                require(sha(path) == expected, next_stage + " " + ext)
    require(sha(base / "mapping-v1" / RESULT / "1_2_yosys.v") ==
            recorded_input(receipts["grt"], "1_2_yosys.v"), "mapped core")
    linked = f"grt/{candidate}.v"
    require(sha(base / linked) == recorded_input(receipts["grt"], linked), "linked core")
    for stage, markers in (("eco", ("RV32_GRT_FULL_ROUTE_COMPLETE", "RV32_GRT_ECO_COMPLETE")),
                           ("guard", ("RV32_GUARD_FULL_ROUTE_COMPLETE", "RV32_GUARD_CONNECTIVITY_PASS",
                                      "RV32_GUARD_COMPLETE"))):
        log = (base / stage / "make.log").read_text()
        require(all(marker in log for marker in markers), stage + " completion")
    audit = read(base / "guard/reports/asap7/rv32_post_lsu_v1/base/ready_guard_connectivity.json")
    require(audit["passed"] and audit["all_other_cells_masters_pins_ports_unchanged"] and
            audit["final_cells"] == audit["original_cells"] + 1 and audit["redirected_input_loads"] > 0,
            "guard connectivity")
    return audit


def check_trials(folder, corner, periods):
    metrics = read(folder / "clock_trials.json")
    require(metrics["corner"] == corner and metrics["global_routes_restored"]
            and metrics["library_warning_cell_instances"] == metrics["macro_count"] == 0, str(folder))
    require([trial["period_ps"] for trial in metrics["trials"]] == periods, "unexpected clock trials")
    trials = []
    for trial in metrics["trials"]:
        period = trial["period_ps"]
        paths = {}
        for check in ("setup", "hold"):
            path = worst_path(folder / f"{check}_paths_{period}.rpt")
            require(abs(path["slack_ps"] - trial[check + "_slack_ps"]) <= 0.011, str(folder / check))
            paths[check + "_path"] = path
        clean = all(not (folder / f"{check}_{period}.rpt").read_text().strip()
                    for check in ("check_setup", "electrical"))
        passes = clean and min(trial["setup_slack_ps"], trial["hold_slack_ps"]) >= 0
        trials.append(dict(**trial, **paths, electrical_and_constraints_clean=clean, meets_timing=passes))
    return metrics, trials


def c_boundary_periods(timing):
    # Test the D comparison points and bracket C on the same 100 ps grid.
    worst = min(read(timing / c / "clock_trials.json")["trials"][0]["setup_slack_ps"] for c in CORNERS)
    upper = 100 * math.ceil((10000 - worst) / 100)
    return sorted({9800, 9900, upper - 100, upper} - {10000})


def review(base, candidate="D"):
    experiment = "lsu-c-head-v1" if candidate == "C" else HERE.name
    functional = read(REPO / "docs/evidence" / experiment / "review.json")
    audit = check_stages(base, functional["source_commit"], candidate)
    final = base / "guard"
    timing = final / "sta-global-route"
    grid = final / "clock-boundary"
    receipt = read(timing / "summary.json")
    odb = sha(final / RESULT / "5_1_grt.odb")
    require(receipt["passed"] and receipt["mode"] == "global-route" and receipt["period_ps"] == 10000 and
            receipt["input_sha256"] == odb and receipt["driver_sha256"] == sha(HERE / "timing.tcl") and
            receipt["common_sdc_sha256"] == sha(timing / "common.sdc"), "10 ns timing input")
    require([r["corner"] for r in receipt["corners"]] == list(CORNERS), "timing corners")
    grid_inputs = {Path(name).name: h for h, name in
                   (line.split() for line in (grid / "inputs.sha256").read_text().splitlines())}
    require(grid_inputs == {"5_1_grt.odb": odb, "openroad": receipt["openroad_sha256"],
                            **{name: sha(REPO / "physical/asap7/baseline" / name)
                               for name in ("report.tcl", "timing_common.tcl")}}, "clock-boundary inputs")
    corners = {}
    areas = set()
    for record in receipt["corners"]:
        corner = record["corner"]
        folder = timing / corner
        require(record["passed"] and record["returncode"] == 0 and
                {p.name: sha(p) for p in folder.iterdir()} == record["file_hashes"], corner + " reports")
        nominal, common = check_trials(folder, corner, [10000])
        periods = c_boundary_periods(timing) if candidate == "C" else [9800, 9900]
        sweep, boundary = check_trials(grid / corner, corner, periods)
        require(nominal["standard_cell_count"] == sweep["standard_cell_count"] == audit["final_cells"],
                corner + " cell count")
        areas.update([nominal["standard_cell_area_um2"], sweep["standard_cell_area_um2"]])
        ports = {}
        for port in PORTS:
            prefix = "dmem_req_" + port
            path = worst_path(folder / (prefix + ".rpt"))
            require(path["end"].split("[")[0] == prefix, corner + " " + prefix)
            ports[port] = path
        corners[corner] = dict(trials=boundary + common, request_ports_at_10000_ps=ports)
    require(len(areas) == 1, "inconsistent standard-cell area")
    original = read(REPO / "baselines/ap5b-post-lsu-v1/manifest.json")["physical"]["standard_cell_area_um2"]
    area, = areas
    return dict(source_commit=functional["source_commit"], guard_odb_sha256=odb,
                openroad_sha256=receipt["openroad_sha256"], guard_connectivity=audit,
                standard_cell_area_um2=area, original_standard_cell_area_um2=original,
                area_ratio=area / original, meets_area_target=area <= 1.10 * original, corners=corners)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", choices=("C", "D"), default="D")
    parser.add_argument("--base", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    experiment = "lsu-c-head-v1" if args.candidate == "C" else HERE.name
    base = args.base if args.base else Path("build/experiments") / experiment
    args.output.write_text(json.dumps(review(base, args.candidate), indent=2, allow_nan=False) + "\n")

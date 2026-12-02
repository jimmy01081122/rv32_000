"""Bind D's raw 27-case measurement to C, the original baseline and qualification."""
import argparse
import hashlib
import subprocess
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path.cwd().resolve()
sys.path.insert(0, str(ROOT / "scripts"))
from baseline_contract import sha
from experiment_contract import load_experiment
from experiment_provenance import measurement_command, retired_work, review_provenance
from measure_post_lsu_baseline import check_result

EXP = ROOT / "experiments" / "lsu-d-head-store-v1"
BASE = ROOT / "build/experiments" / EXP.name
C_REVIEW = ROOT / "docs/evidence/lsu-c-head-v1/review.json"
C_SHA = "d1183828aa45f587d0e301478524ad4be38fb711cfd594108e9afb4cabc3d9a1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text())


def score(rows, ref, period_ps):
    def ratio(subset):
        return statistics.geometric_mean((r[ref] / r["cycles"]) * (10000 / period_ps) for r in subset)
    dsp, ml = (ratio(r for r in rows if r["group"] == g) for g in ("dsp", "matrix_ml"))
    return dict(embench=ratio(r for r in rows if r["family"] == "embench"),
                fp32=math.sqrt(dsp * ml), dsp=dsp, matrix_ml=ml)


def review(period_ps=10000):
    manifest = EXP / "manifest.json"
    exp, baseline = load_experiment(manifest)
    measurement = BASE / f"measurement-{period_ps}ps-v1"
    build, qualification = (BASE / part / "summary.json" for part in ("build-v1", "qualification-v1"))
    report = read(measurement / "summary.json")
    require(report["passed"] and report["start"] == report["end"] == read(build)["start"] ==
            read(qualification)["start"] and not report["start"]["status"], "mixed source state")
    require(report["core_period_ps"] == period_ps and report["memory_ps"] == 10000, "clock or memory mismatch")
    provenance, executable = review_provenance(manifest, exp, report, build, qualification)
    for name, expected in {str(manifest.relative_to(ROOT)):sha(manifest), **exp["candidate_rtl_files_sha256"],
                           **exp["physical_inputs_sha256"], **exp["simulation_inputs_sha256"]}.items():
        source = subprocess.check_output(["git","show",report["start"]["commit"]+":"+name],cwd=ROOT)
        require(hashlib.sha256(source).hexdigest()==expected, "source commit differs " + name)
    pins = read(BASE / "pins/summary.json")
    require(pins["passed"] and pins["parent"]==exp["parent_commit"] and len(pins["records"])==8
            and all(sha(ROOT/name)==expected for name,expected in pins["inputs"].items()), "pin suite identity")
    for r in pins["records"]:
        log=BASE / "pins" / (r["name"]+".log")
        require(r["passed"] and sha(log)==r["execution"]["log_sha256"], "pin log changed")
        if r["name"].endswith("-timing"):
            require(log.read_text().strip()=="PASS 69 cases", "pin coverage")
        if "-reject-" in r["name"]:
            require(r["execution"]["returncode"]==1 and "FAIL capture timing" in log.read_text(), "pin negative control")
    parent = ROOT / "build/experiments/lsu-c-head-v1/measurement-10000ps-v1"
    original = ROOT / baseline["measurement"]["formal_evidence"]
    require(sha(C_REVIEW) == C_SHA and sha(parent / "summary.json") == read(C_REVIEW)["measurement_sha256"]
            and sha(original / "summary.json") == baseline["measurement"]["formal_summary_sha256"]
            == report["baseline_summary_sha256"], "reference evidence changed")
    prior = [read(path / "summary.json")["records"] for path in (parent, original)]
    rows, values = [], 0
    memory_audits = []
    for workload, current, c, orig in zip(baseline["workloads"], report["records"], *prior, strict=True):
        family, name = workload["family"], workload["name"]
        require(all((r["family"], r["name"]) == (family, name) and r["passed"] for r in (current, c, orig)), name)
        case = measurement / family / name
        elf, profile, audit, log = [case / f for f in ("input.elf", "profile.json", "memory.json", "dut.log")]
        measurement_command(current, executable, case, period_ps)
        require(sha(elf) == workload["elf_sha256"] and sha(profile) == current["profile_sha256"]
                and sha(log) == current["execution"]["log_sha256"] and sha(audit) == current["memory_audit_sha256"], name)
        counters = read(profile)
        memory = read(audit)
        memory_audits.append(memory)
        checked = check_result(workload, log.read_text(), memory, period_ps, 10000, elf, counters,
                               require_reference_cycles=False)
        require(not checked["problems"] and checked["cycles"] == current["cycles"], name)
        if checked["numeric"]:
            values += checked["numeric"]["checked_values"]
        for directory, record in ((original, orig), (parent, c)):
            earlier = directory / family / name / "profile.json"
            require(sha(earlier) == record["profile_sha256"], name)
            ref = read(earlier)
            require(retired_work(ref) == retired_work(counters) and ref["retired_classes"] == counters["retired_classes"]
                    and ref["cycles"] == record["cycles"], name)
        old, new = ref["cycle_partition"], counters["cycle_partition"]
        delta = {k: new.get(k,0)-old.get(k,0) for k in sorted(old.keys()|new.keys())}
        require(sum(delta.values())==current["cycles"]-c["cycles"], "unreconciled cycle counts " + name)
        rows.append(dict(family=family, name=name, group=workload.get("group"), cycles=current["cycles"],
                         c_cycles=c["cycles"], baseline_cycles=orig["cycles"], saved=c["cycles"]-current["cycles"],
                         cycle_partition_d_minus_c={k:v for k,v in delta.items() if v}))
    require(len(rows) == 27 and values == 3629, "incomplete workload or numerical checks")
    result = dict(passed=True, source_commit=report["start"]["commit"], core_period_ps=period_ps, memory_ps=10000,
                measurement_sha256=sha(measurement / "summary.json"), c_review_sha256=C_SHA, provenance=provenance,
                pin_cases_per_model=69, pin_negative_controls=2, numeric_values=values, per_pc_matches_c_and_baseline=True, relative_to_c=score(rows, "c_cycles", period_ps),
                relative_to_original=score(rows, "baseline_cycles", period_ps), records=rows)

    if period_ps != 10000:
        physical_file = Path(__file__).resolve().parents[2] / "docs/evidence" / EXP.name / "physical/review.json"
        physical = read(physical_file)
        require(physical["source_commit"] == result["source_commit"], "physical source mismatch")
        trials = {corner: {r["period_ps"]: r["meets_timing"] for r in entry["trials"]}
                  for corner, entry in physical["corners"].items()}
        require(set(trials) == {"SS", "TT", "FF"} and all(t[period_ps] for t in trials.values())
                and not all(t[period_ps - 100] for t in trials.values()), "clock lacks a measured grid boundary")
        elapsed = {}
        for port in ("imem", "dmem"):
            elapsed[port] = {
                "min_response_ps": min(m[port + "_min_response_ps"] for m in memory_audits),
                "max_response_ps": max(m[port + "_max_response_ps"] for m in memory_audits),
            }
        result.update(reference_period_ps=10000, physical_review_sha256=sha(physical_file),
                      standard_cell_area_ratio=physical["area_ratio"], observed_memory=elapsed)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--period-ps", type=int, choices=(9900, 10000), default=10000)
    args = parser.parse_args()
    result = review(args.period_ps)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(result["relative_to_c"], result["relative_to_original"])

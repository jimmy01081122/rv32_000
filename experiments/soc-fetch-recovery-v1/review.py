"""Compare native-core recovery runs with the archived E measurements."""
import json
import tarfile

from baseline_contract import ROOT, sha
from experiment_contract import load_experiment
from experiment_provenance import clean_success, measurement_command, review_provenance
from measure_post_lsu_baseline import check_result

NAME = "soc-fetch-recovery-v1"
EXPERIMENT = ROOT / "experiments" / NAME / "manifest.json"
RUN = ROOT / "build" / "experiments" / NAME
MEASUREMENT = RUN / "measurement-10000ps-v1"
E = ROOT / "docs/evidence/lsu-e-incoming-head-v1/functional.tar.gz"
E_RUN = "build/experiments/lsu-e-incoming-head-v1"


def review():
    experiment, baseline = load_experiment(EXPERIMENT)
    report = json.loads((MEASUREMENT / "summary.json").read_text())
    clean_success(report, "measurement")
    proof, simulator = review_provenance(EXPERIMENT, experiment, report,
                                        RUN / "build-v1/summary.json",
                                        RUN / "qualification-v1/summary.json")
    if any(json.loads((RUN / suite / "summary.json").read_text())["start"] != report["start"]
           for suite in ("build-v1", "qualification-v1")):
        raise ValueError("Build, qualification and measurement must use the same clean revision")
    if (report["experiment_id"] != NAME
            or report["baseline_summary_sha256"] != baseline["measurement"]["formal_summary_sha256"]
            or report["core_period_ps"] != 10000 or report["memory_ps"] != 10000
            or report["experiment_manifest_sha256"] != sha(EXPERIMENT)
            or report["result_checker_sha256"] != sha(ROOT / "scripts/measure_post_lsu_baseline.py")):
        raise ValueError("Changed measurement configuration")
    if sha(E) != "b2a54e3f999e4b62d2947b2482e7070c97efc360c04569460592c27796499f6c":
        raise ValueError("E archive changed")
    with tarfile.open(E) as archive:
        previous = json.load(archive.extractfile(f"{E_RUN}/measurement-10000ps-v1/summary.json"))
        old_tests = json.load(archive.extractfile(f"{E_RUN}/qualification-v1/summary.json"))
    clean_success(old_tests, "E qualification")
    tests = json.loads((RUN / "qualification-v1/summary.json").read_text())
    for case, old in zip(tests["records"][:18], old_tests["records"][:18], strict=True):
        if (case["name"], case["elf_sha256"]) != (old["name"], old["elf_sha256"]):
            raise ValueError("Directed ELF differs from E")
    clean_success(previous, "E measurement")
    results = []
    checked = 0
    for row, rec, old in zip(baseline["workloads"], report["records"], previous["records"], strict=True):
        path = MEASUREMENT / row["family"] / row["name"]
        measurement_command(rec, simulator, path, 10000)
        if any(r[k] != row[k] for r in (rec, old) for k in ("family", "name", "elf_sha256")):
            raise ValueError(f"Workload mismatch: {row['name']}")
        log, elf = path / "dut.log", path / "input.elf"
        audit, profile = path / "memory.json", path / "profile.json"
        if (not rec["passed"] or not old["passed"] or rec["execution"]["returncode"] != 0
                or sha(elf) != row["elf_sha256"] or sha(log) != rec["execution"]["log_sha256"]
                or not (sha(audit) == rec["memory_audit_sha256"] == old["memory_audit_sha256"])
                or not (sha(profile) == rec["profile_sha256"] == old["profile_sha256"])):
            raise ValueError(f"Raw evidence or E comparison failed: {row['name']}")
        result = check_result(row, log.read_text(), json.loads(audit.read_text()), 10000, 10000,
                              elf, json.loads(profile.read_text()), require_reference_cycles=False)
        if result["problems"] or not (result["cycles"] == rec["cycles"] == old["cycles"]):
            raise ValueError(f"Cycle or numerical mismatch: {row['name']}")
        if result["numeric"]:
            checked += result["numeric"]["checked_values"]
        results.append(dict(family=row["family"], name=row["name"], cycles=result["cycles"]))
    if len(results) != 27 or checked != 3629:
        raise ValueError("Incomplete workload or numerical coverage")
    return dict(scope="Native CPU regression, 10 ns core and memory. No physical timing claim.",
                commit=report["start"]["commit"], build_and_qualification=proof,
                measurement_sha256=sha(MEASUREMENT / "summary.json"),
                identical_to_E=["cycles", "profile.json", "memory.json"],
                checked_fp32_values=checked, workloads=results)


if __name__ == "__main__":
    print(json.dumps(review(), indent=2))

"""Revalidate native SoC CPU runs against a pinned parent archive."""
import json
import tarfile

from baseline_contract import ROOT, sha
from experiment_contract import load_experiment
from experiment_provenance import clean_success, measurement_command, review_provenance
from measure_post_lsu_baseline import check_result

REFERENCES = {
    "soc-fetch-recovery-v1": (
        "lsu-e-incoming-head-v1",
        "b2a54e3f999e4b62d2947b2482e7070c97efc360c04569460592c27796499f6c",
        "identical_to_E"),
    "soc-mmio-order-v1": (
        "soc-fetch-recovery-v1",
        "68443ce668f3a2647fafb8eeb7757a884c0c274cbd36dc16fdd2cbcb9f78b4c7",
        "identical_to_fetch_recovery"),
}


def review(name):
    parent, digest, key = REFERENCES[name]
    manifest = ROOT / "experiments" / name / "manifest.json"
    run = ROOT / "build" / "experiments" / name
    measurement = run / "measurement-10000ps-v1"
    parent_evidence = ROOT / "docs/evidence" / parent / "functional.tar.gz"
    parent_run = f"build/experiments/{parent}"
    experiment, baseline = load_experiment(manifest)
    if experiment["parent_experiment"] != parent:
        raise ValueError("Unexpected parent experiment")
    report = json.loads((measurement / "summary.json").read_text())
    clean_success(report, "measurement")
    proof, simulator = review_provenance(manifest, experiment, report,
                                        run / "build-v1/summary.json",
                                        run / "qualification-v1/summary.json")
    if any(json.loads((run / suite / "summary.json").read_text())["start"] != report["start"]
           for suite in ("build-v1", "qualification-v1")):
        raise ValueError("Build, qualification and measurement must use the same clean revision")
    if (report["experiment_id"] != name
            or report["baseline_summary_sha256"] != baseline["measurement"]["formal_summary_sha256"]
            or report["core_period_ps"] != 10000 or report["memory_ps"] != 10000
            or report["experiment_manifest_sha256"] != sha(manifest)
            or report["result_checker_sha256"] != sha(ROOT / "scripts/measure_post_lsu_baseline.py")):
        raise ValueError("Changed measurement configuration")
    if sha(parent_evidence) != digest:
        raise ValueError("Parent archive changed")
    with tarfile.open(parent_evidence) as archive:
        previous = json.load(archive.extractfile(f"{parent_run}/measurement-10000ps-v1/summary.json"))
        old_tests = json.load(archive.extractfile(f"{parent_run}/qualification-v1/summary.json"))
    clean_success(old_tests, "parent qualification")
    tests = json.loads((run / "qualification-v1/summary.json").read_text())
    for case, old in zip(tests["records"][:18], old_tests["records"][:18], strict=True):
        if (case["name"], case["elf_sha256"]) != (old["name"], old["elf_sha256"]):
            raise ValueError("Directed ELF differs from parent")
    clean_success(previous, "parent measurement")
    results = []
    checked = 0
    for row, rec, old in zip(baseline["workloads"], report["records"], previous["records"], strict=True):
        path = measurement / row["family"] / row["name"]
        measurement_command(rec, simulator, path, 10000)
        if any(r[k] != row[k] for r in (rec, old) for k in ("family", "name", "elf_sha256")):
            raise ValueError(f"Workload mismatch: {row['name']}")
        log, elf = path / "dut.log", path / "input.elf"
        audit, profile = path / "memory.json", path / "profile.json"
        if (not rec["passed"] or not old["passed"] or rec["execution"]["returncode"] != 0
                or sha(elf) != row["elf_sha256"] or sha(log) != rec["execution"]["log_sha256"]
                or not (sha(audit) == rec["memory_audit_sha256"] == old["memory_audit_sha256"])
                or not (sha(profile) == rec["profile_sha256"] == old["profile_sha256"])):
            raise ValueError(f"Raw evidence or parent comparison failed: {row['name']}")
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
                measurement_sha256=sha(measurement / "summary.json"),
                **{key: ["cycles", "profile.json", "memory.json"]},
                checked_fp32_values=checked, workloads=results)

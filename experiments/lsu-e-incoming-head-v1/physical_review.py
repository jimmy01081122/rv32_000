"""Review E before and after the physical-only reset hold repair."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FLOW = HERE.with_name('lsu-d-head-store-v1')
sys.path.insert(0, str(FLOW))
from review_physical import (CORNERS, RESULT, check_stages, check_trials, read,
                             recorded_input, require, sha, worst_path)

PERIODS = list(range(9400, 10000, 100))
ORIGINAL = read(ROOT/'baselines/ap5b-post-lsu-v1/manifest.json')['physical']['standard_cell_area_um2']


def repair(base, source, prior):
    folder = base/'reset-guard'
    r = read(folder/'run.json')
    require(r['stage'] == 'reset-guard' and r['source_commit'] == source and r['flow_completed']
            and r['job_state'] == 'finished' and r['returncode'] == 0 and r['input_identities_unchanged']
            and not r['input_mismatches'] and r['log_sha256'] == sha(folder/'make.log')
            and read(folder/'job.json')['inputs'] == r['inputs'], 'repair job')
    for path in [HERE/'reset_guard.py', base/'guard/run.json', base/'guard/sta-global-route/summary.json',
                 folder/'reset_guard.tcl', folder/'reset_guard.mk', folder/'constraint.sdc',
                 HERE.with_name('lsu-b-validation-v2')/'ready_guard.tcl',
                 HERE.with_name('lsu-b-validation-v2')/'ready_guard.mk']:
        require(sha(path) == recorded_input(r, path.name), path.name)
    for ext in ('odb', 'sdc'):
        require(sha(base/'guard'/RESULT/('5_1_grt.'+ext)) == recorded_input(r, '5_0_grt_input.'+ext), ext)
    require(sha(folder/'constraint.sdc') == sha(base/'guard/constraint.sdc'), 'changed constraints')
    log = (folder/'make.log').read_text()
    require(all('RV32_GUARD_'+m in log for m in ('FULL_ROUTE_COMPLETE', 'CONNECTIVITY_PASS', 'COMPLETE')),
            'missing repair stage')
    audit = read(folder/'reports/asap7/rv32_post_lsu_v1/base/reset_guard_connectivity.json')
    require(audit['passed'] and audit['all_other_cells_masters_pins_ports_unchanged']
            and audit['original_cells'] == prior['final_cells'] == audit['final_cells'] - 1
            and audit['master'] == 'BUFx2_ASAP7_75t_R' and audit['redirected_input_loads'] == 1,
            'reset topology')
    return audit


def responses(folder, nominal, parent=False):
    require(read(folder/'clock_trials.json') == nominal, 'response report SS operating point')
    paths = {}
    for name in ('rdata', 'valid', 'error'):
        port = 'dmem_rsp_'+name
        for group, prefix in [('integer_prf','u_int_prf.'), ('fp_prf','u_fp_prf.'), ('commit','u_rob.commit_trace')]:
            key = port+'_to_'+group
            report = folder/(key+'.rpt')
            if parent and name == 'rdata':
                require('No paths found.' in report.read_text() and 'Startpoint:' not in report.read_text(), key)
                paths[key] = None
            else:
                path = worst_path(report)
                require(path['start'].split('[')[0] == port and path['end'].startswith(prefix), key)
                paths[key] = path
    return paths


def stage(folder, audit, periods):
    sta = folder/'sta-global-route'
    grid = folder/'clock-boundary'
    receipt = read(sta/'summary.json')
    odb = sha(folder/RESULT/'5_1_grt.odb')
    require(receipt['passed'] and receipt['mode'] == 'global-route' and receipt['period_ps'] == 10000
            and receipt['input_sha256'] == odb and receipt['driver_sha256'] == sha(FLOW/'timing.tcl')
            and receipt['common_sdc_sha256'] == sha(sta/'common.sdc')
            and [r['corner'] for r in receipt['corners']] == list(CORNERS), 'STA receipt')
    if periods:
        inputs = {Path(name).name: h for h, name in
                  (line.split() for line in (grid/'inputs.sha256').read_text().splitlines())}
        require(inputs == {'5_1_grt.odb': odb, 'openroad': receipt['openroad_sha256'],
                           **{n: sha(ROOT/'physical/asap7/baseline'/n) for n in ('report.tcl','timing_common.tcl')}},
                'boundary inputs')
    trials = {}
    ss = read(sta/'SS/clock_trials.json')
    area = ss['standard_cell_area_um2']
    for record in receipt['corners']:
        corner = record['corner']
        f = sta/corner
        require(record['passed'] and record['returncode'] == 0
                and record['file_hashes'] == {p.name: sha(p) for p in f.iterdir()}, corner+' records')
        trials[corner] = []
        for directory, points in [(grid, periods), (sta, [10000])]:
            if points:
                metrics, rows = check_trials(directory/corner, corner, points)
                require(metrics['standard_cell_count'] == audit['final_cells']
                        and metrics['standard_cell_area_um2'] == area, corner+' area')
                trials[corner].extend(rows)
    passing = [p for i, p in enumerate(periods+[10000]) if all(trials[c][i]['meets_timing'] for c in CORNERS)]
    return dict(odb_sha256=odb, openroad_sha256=receipt['openroad_sha256'], common_sdc_sha256=sha(sta/'common.sdc'),
                connectivity=audit, standard_cell_area_um2=area, area_ratio=area/ORIGINAL,
                meets_area_target=area <= ORIGINAL*1.1, passing_periods_ps=passing, corners=trials,
                response_paths_SS=responses(folder/'response-paths-SS', ss))


def review(base, compact):
    evidence = ROOT/'docs/evidence'
    source = read(evidence/HERE.name/'review.json')['source_commit']
    prior = check_stages(base, source, 'E', compact_archive=compact)
    mapping = read(base/'mapping-v1/run.json')
    for name in ['E.v', 'E.lowering.json']:
        require(recorded_input(mapping, 'lowering/'+name) ==
                sha(ROOT/'build/experiments'/HERE.name/'lowering'/name), 'mapping '+name)
    for job in (mapping, read(base/'grt/run.json')):
        require(recorded_input(job, HERE.name+'/manifest.json') ==
                sha(evidence/HERE.name/'measured-manifest.json'), 'measured manifest')
    before = stage(base/'guard', prior, [])
    after = stage(base/'reset-guard', repair(base, source, prior), PERIODS)
    c = read(evidence/'lsu-c-head-v1/physical/comparison.json')['C']
    require(before['openroad_sha256'] == after['openroad_sha256'] == c['openroad_sha256']
            and before['common_sdc_sha256'] == after['common_sdc_sha256'], 'tool or constraint drift')
    ss, rows = check_trials(base/'response-paths-C', 'SS', [10000])
    require(ss['standard_cell_area_um2'] == c['standard_cell_area_um2']
            and rows[0] == c['corners']['SS']['trials'][-1], 'C operating point')
    return dict(source_commit=source, original_area_um2=ORIGINAL, C_response_paths_SS=responses(
        base/'response-paths-C', ss, parent=True), common_flow=before, reset_guard=after)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--compact-archive', action='store_true', help='Use receipts for omitted grt/eco intermediates')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = review(args.base, args.compact_archive)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')

"""Lightweight read-only audit of the first 192 frozen main outcomes.
Run from comparison: python verification/audit_resume.py. No search is invoked.
"""
import json
import hashlib
from collections import Counter
from fractions import Fraction
from pathlib import Path
from audit_m2 import ROOT, digest, schedule
from common.data_locations import relocate_metadata
from oracle import Oracle
from timetable_ai.core import load_directory


def main():
    run=ROOT/'../data-collected/05-results/algorithm-comparison/main-v1'
    saved=relocate_metadata(json.loads((run/'manifest.json').read_text(encoding='utf-8')))
    manifest=relocate_metadata(json.loads((ROOT/'experiments/manifest.json').read_text(encoding='utf-8')))
    freeze=relocate_metadata(json.loads((ROOT/'provenance/main-freeze-v1.json').read_text(encoding='utf-8')))
    assert digest(ROOT/'experiments/manifest.json')==freeze['manifest_file_sha256']
    assert {k:v for k,v in saved['manifest'].items() if k!='_manifest_dir'}==manifest
    assert hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()==saved['manifest_sha256']
    sums=relocate_metadata(json.loads((run/'source_snapshot/SHA256SUMS.json').read_text(encoding='utf-8')))
    for rel,sha in sums['files'].items():
        assert digest(run/'source_snapshot'/rel)==sha,rel
        assert digest(ROOT.parent/rel)==sha,('live differs',rel)
    combined=hashlib.sha256('\n'.join(f'{k}:{v}' for k,v in sorted(sums['files'].items())).encode()).hexdigest()
    assert combined==sums['combined_sha256']==freeze['source_combined_sha256']
    entries={(e['instance_id'],e['task_type']):e for e in manifest['instances']}
    filechecks=0
    for e in entries.values():
        inp=ROOT/e['input_path']
        hashes={p.name:digest(p) for p in inp.iterdir() if p.is_file() and p.suffix in ('.csv','.json')}
        if e.get('previous_path'):hashes['previous.csv']=digest(ROOT/e['previous_path'])
        assert hashes==e['file_sha256']
        assert hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()==e['dataset_hash']
        filechecks+=len(hashes)
    rows=[relocate_metadata(json.loads(line)) for p in sorted((run/'raw').glob('*.jsonl')) for line in p.read_text(encoding='utf-8').splitlines() if line.strip()]
    # Pin the resumed task's checkpoint even if coordinator appends later rows.
    rows=[r for r in rows if r['order_index']<192]
    ids=[r['job_id'] for r in rows]
    assert len(rows)==len(set(ids))==192
    assert set(ids)==set(saved['job_ids'][:192])
    finals=firsts=0
    for r in rows:
        e=entries[r['instance_id'],r['task_type']]
        assert r['dataset_hash']==e['dataset_hash'] and r['code_version']['source_snapshot_sha256']==combined
        assert r['code_version']['executed_from']=='source_snapshot'
        assert r['time_limit']==1 and r['memory_limit_mb']==128
        assert r['hard_time_limit']==2 and r['hard_memory_limit_bytes']==134217728
        assert r['sampled_rss_interval_s']==.01
        assert not(r['optimality_proven'] or r['infeasibility_proven'])
        assert r['status'] in ('TIMEOUT','FEASIBLE')
        assert r['solution_found']==(r['status']=='FEASIBLE')
        assert r['dataset_hash_verified'] and r['computed_input_hash']==e['dataset_hash']
        p=load_directory(ROOT/e['input_path'])
        old=schedule(ROOT/e['previous_path']) if e.get('previous_path') else None
        o=Oracle(p,old)
        if r['solution_found']:
            a=schedule(run/r['schedule_path'])
            assert o.valid(a)
            slots=[a[s.session_id] for s in p.sessions]
            assert tuple(Fraction(v) for v in r['objective_exact'])==o.cost(slots,final=True)
            late,pref,gap=o.utility_parts(slots)
            assert (late,pref,gap)==(r['late_periods'],r['preference_penalty'],r['student_gaps'])
            assert r['hard_violations']==0
            finals+=1
        else:
            assert not r['schedule_path']
        if r.get('first_schedule_path'):
            a=schedule(run/r['first_schedule_path'])
            assert o.valid(a)
            assert o.cost([a[s.session_id] for s in p.sessions],True)[-1]>=Fraction(r['objective_exact'][-1])
            firsts+=1
    print(json.dumps({'checkpoint_rows':len(rows),'missing_at_checkpoint':len(saved['job_ids'])-len(rows),
        'status':dict(Counter(r['status'] for r in rows)),'task':dict(Counter(r['task_type'] for r in rows)),
        'families':dict(Counter(r['family'] for r in rows)),'repeat':dict(Counter(r['repeat'] for r in rows)),
        'configurations':dict(Counter(r['configuration'] for r in rows)),
        'validated_final_schedules':finals,'validated_first_schedules':firsts,
        'frozen_source_files':len(sums['files']),'matched_input_file_hashes':filechecks,
        'matched_aggregate_hashes':len(entries),'manifest_sha256':digest(ROOT/'experiments/manifest.json'),
        'source_combined_sha256':combined},indent=2))


if __name__=='__main__':main()

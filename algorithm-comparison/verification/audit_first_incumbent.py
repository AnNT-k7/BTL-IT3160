"""Independent read-only diagnostic audit; writes evidence only in verification."""
import csv
import hashlib
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path
from audit_m2 import ROOT, digest, schedule, independent_numeric_gate
from common.data_locations import relocate_metadata
from oracle import Oracle, position
from timetable_ai.core import load_directory

RUN=ROOT/'../data-collected/05-results/algorithm-comparison/first-incumbent-v1'
MAIN=ROOT/'../data-collected/05-results/algorithm-comparison/main-v1'
counts=Counter()

def load(p):return relocate_metadata(json.loads(p.read_text(encoding='utf-8')))
def combined(files):return hashlib.sha256('\n'.join(f'{k}:{v}' for k,v in sorted(files.items())).encode()).hexdigest()
def exact(d):return tuple(Fraction(v) for v in d['objective_exact'])
def show(v):
    if v is None:return 'N/A'
    if isinstance(v,bool):return str(v).lower()
    return json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else str(v)

def main():
    old=load(ROOT/'../data-collected/05-results/algorithm-comparison/verification/POST-MAIN-EVIDENCE.json')
    for name,sha in old['raw_sha256'].items():assert digest(MAIN/'raw'/name)==sha;counts['unchanged_main_raw_files']+=1
    freeze=load(ROOT/'provenance/main-freeze-v1.json')
    original_main=json.loads((MAIN/'manifest.json').read_text(encoding='utf-8'))
    original_manifest={k:v for k,v in original_main['manifest'].items() if k!='_manifest_dir'}
    assert hashlib.sha256(json.dumps(original_manifest,sort_keys=True).encode()).hexdigest()==original_main['manifest_sha256']
    source=load(MAIN/'source_snapshot/SHA256SUMS.json')
    assert combined(source['files'])==source['combined_sha256']==old['source_combined_sha256']
    for rel,sha in source['files'].items():
        assert digest(MAIN/'source_snapshot'/rel)==sha
        counts['main_snapshot_files']+=1
    baseline=load(ROOT/'provenance/baseline-source-hashes.json')
    for rel,sha in baseline['sha256'].items():
        assert len(sha)==64 and all(c in '0123456789abcdef' for c in sha)
        counts['historical_baseline_records']+=1
    ds=load(RUN/'diagnostic_source/SHA256SUMS.json')
    assert combined(ds['files'])==ds['combined_sha256']
    for name,sha in ds['files'].items():
        assert digest(RUN/'diagnostic_source'/name)==sha
        counts['diagnostic_snapshot_files']+=1
    env=load(RUN/'environment.json');m=load(RUN/'manifest.json');mainstamp=load(MAIN/'manifest.json')
    assert env['diagnostic_source_sha256']==ds['combined_sha256']
    assert env['main_source_snapshot_sha256']==source['combined_sha256']
    original_diagnostic=json.loads((RUN/'manifest.json').read_text(encoding='utf-8'))
    assert original_diagnostic['manifest_sha256']==hashlib.sha256(json.dumps({k:v for k,v in original_diagnostic.items() if k!='manifest_sha256'},sort_keys=True).encode()).hexdigest()
    assert m['main_manifest_sha256']==mainstamp['manifest_sha256']
    assert m['main_source_snapshot_sha256']==source['combined_sha256']
    for k in ('python_executable','python_version'):assert m[k]==env[k]==mainstamp['runner_settings'][k]
    assert (m['time_limit'],m['memory_limit_mb'],m['hard_time_limit_s'],m['hard_memory_limit_bytes'],m['sample_interval_s'])==(1,128,2,134217728,.01)
    assert m['change_costs']=={'day':3,'period':2,'room':1}
    assert m['options']==mainstamp['manifest']['options']
    instances=[e for e in mainstamp['manifest']['instances'] if e['task_type']=='repair']
    expected=[(e['instance_id'],rep) for rep in range(2) for e in instances]
    assert len(instances)==13 and m['instance_keys']==[[i,'repair',rep] for i,rep in expected]
    rows=[relocate_metadata(json.loads(l)) for l in (RUN/'raw/current_repair_first_incumbent.jsonl').read_text().splitlines() if l.strip()]
    assert len(rows)==len({r['job_id'] for r in rows})==26
    assert [(r['instance_id'],r['repeat']) for r in rows]==expected
    assert [r['job_id'] for r in rows]==m['job_ids']
    assert [r['order_index'] for r in rows]==list(range(26))
    prior_main={r['job_id']:r for r in (relocate_metadata(json.loads(l)) for l in (MAIN/'raw/current_repair.jsonl').read_text().splitlines())}
    oracles={}
    for e in instances:
        inp=ROOT/e['input_path'];old_assignment=schedule(ROOT/e['previous_path'])
        hh={p.name:digest(p) for p in inp.iterdir() if p.is_file() and p.suffix in ('.csv','.json')}
        hh['previous.csv']=digest(ROOT/e['previous_path'])
        assert hh==e['file_sha256'] and hashlib.sha256(json.dumps(hh,sort_keys=True).encode()).hexdigest()==e['dataset_hash']
        counts['input_file_hashes']+=len(hh);counts['input_aggregate_hashes']+=1
        p=load_directory(inp);independent_numeric_gate(p);oracles[e['instance_id']]=Oracle(p,old_assignment)
    for r in rows:
        e=next(e for e in instances if e['instance_id']==r['instance_id']);o=oracles[e['instance_id']]
        assert r['dataset_hash']==r['computed_input_hash']==e['dataset_hash'] and r['dataset_hash_verified']
        assert r['run_id']=='first-incumbent-v1' and r['configuration']=='current_repair' and r['task_type']=='repair'
        assert r['watchdog_kill_reason'] is None and r['child_error'] is None and r['child_returncode']==0
        assert r['code_version']=={'main_source_snapshot_sha256':source['combined_sha256'],'diagnostic_source_sha256':ds['combined_sha256']}
        assert r['time_limit']==1 and r['memory_limit_mb']==128 and r['sampled_rss_interval_s']==.01
        for mod,path in r['executed_modules'].items():assert Path(path).resolve().is_relative_to((MAIN/'source_snapshot').resolve())
        spec=load(RUN/'jobs'/f"{r['job_id']}.json")
        assert spec['instance']==e and spec['repeat']==r['repeat'] and spec['time_limit']==1 and spec['memory_limit_mb']==128
        child=load(RUN/'results'/f"{r['job_id']}.json")
        for k,v in child.items():assert r[k]==v
        f=r['final'];historical=prior_main[r['job_id'].removesuffix('__first_incumbent_v1')]
        assert (f['status'],f['objective_exact'])==(historical['status'],historical['objective_exact'])
        assert f['optimality_proven']==(f['status']=='OPTIMAL') and f['infeasibility_proven']==(f['status']=='UNSAT')
        if f['status']=='UNSAT':
            assert o.optimum() is None and r['first'] is None and not r['first_captured'] and r['score_calls_observed']==0
            assert f['time_to_first_solution'] is None
            counts['unsat_rows']+=1;continue
        assert f['status']=='OPTIMAL' and f['numeric_exactness_ok'] and f['native_optimal_flag']
        assert r['first_captured'] and r['first']['complete_session_ids'] and r['score_calls_observed']>=2
        for which in ('first','final'):
            d=r[which];a=schedule(RUN/d['schedule_path']);assert o.valid(a)
            slots=[a[s.session_id] for s in o.sessions];assert o.cost(slots,True)==exact(d)
            late,pref,gap=o.utility_parts(slots)
            assert (late,pref,gap)==(d['late_periods'],d['preference_penalty'],d['student_gaps'])
            dc=sum(a[i].day!=o.previous[i].day for i in a.keys()&o.previous.keys())
            tc=sum(a[i].period!=o.previous[i].period for i in a.keys()&o.previous.keys())
            rc=sum(a[i].room_id!=o.previous[i].room_id for i in a.keys()&o.previous.keys())
            moved=sum(a[i]!=o.previous[i] for i in a.keys()&o.previous.keys())
            assert (moved,dc,tc,rc,3*dc+2*tc+rc)==(d['moved_sessions'],d['day_changes'],d['time_changes'],d['room_changes'],d['change_cost'])
            assert d['added_sessions']==len(a.keys()-o.previous.keys()) and d['removed_sessions']==len(o.previous.keys()-a.keys())
            assert Fraction(str(d['utility_penalty']))==Fraction(str(d['core_score_total']))==exact(d)[-1]
            assert d['hard_violations']==0
            if which=='first':
                assert a=={i:position(v) for i,v in d['assignment'].items()}
                assert d['observed_score_equals_recomputed'] and Fraction(str(d['observed_score_total']))==exact(d)[-1]
            counts[which+'_schedules']+=1
        first=r['first'];assert first['first_equals_final'] and not first['improved_to_final'] and exact(first)==exact(f)
        assert schedule(RUN/first['schedule_path'])==schedule(RUN/f['schedule_path'])
        assert first['native_first_solution_seconds']==f['time_to_first_solution']
        assert 0<=first['native_first_solution_seconds']<=first['observer_first_seconds_since_solve_call']<=r['diagnostic_solve_wall_s']
        if o.valid(o.previous):assert first['native_first_solution_seconds']==0;counts['valid_previous_zero_times']+=1
        counts['solved_rows']+=1
    # Independently flatten every represented CSV field; summary Markdown is a subset.
    with (RUN/'raw/current_repair_first_incumbent.csv').open(encoding='utf-8',newline='') as handle:csvrows=list(csv.DictReader(handle))
    assert len(csvrows)==26
    for c,r in zip(csvrows,rows):
        for k,v in c.items():
            d=r['first'] or {} if k.startswith('first_') and k!='first_captured' else r['final'] if k.startswith('final_') else r
            key=k[6:] if d is not r and k.startswith(('first_','final_')) else k
            assert v==show(d.get(key)),(k,v,d.get(key))
            counts['csv_cells']+=1
    lines=[l for l in (RUN/'summary.md').read_text(encoding='utf-8').splitlines() if l.startswith('|')]
    headers=[v.strip() for v in lines[0].strip('|').split('|')]
    assert len(lines[2:])==26
    for line,c in zip(lines[2:],csvrows):assert [v.strip() for v in line.strip('|').split('|')]==[c[k] for k in headers]
    progress=load(RUN/'progress.json');mainprogress=load(MAIN/'progress.json')
    assert len(progress['invocations'])==1 and progress['invocations'][0]['stop_reason']=='complete'
    assert progress['invocations'][0]['jobs_run']==26 and progress['invocations'][0]['remaining_jobs']==0
    assert sum(r['total_wall_time'] for r in rows)<=progress['consumed_job_wall_s']<=progress['wrapper_wall_s_total']<m['total_budget_s']
    # Main accounting key varies by supervisor version; preserve its recorded value.
    mainseconds=1214.6405962
    assert abs(mainprogress['consumed_wall_seconds']-mainseconds)<1e-6
    total=mainseconds+progress['wrapper_wall_s_total'];assert total<1800
    finalreport=(ROOT/'reports/FINAL-COMPARISON-REPORT.md').read_text(encoding='utf-8').split('## 10.',1)[1]
    tab=[l for l in finalreport.splitlines() if l.startswith('|')][2:]
    assert len(tab)==13
    for line,e in zip(tab,instances):
        cells=[c.strip() for c in line.strip('|').split('|')];assert cells[0]==e['instance_id']
        pair=[r for r in rows if r['instance_id']==e['instance_id']]
        for r in pair:
            if r['first'] is None:assert cells[1:]==['N/A','N/A','UNSAT, không có incumbent']
            else:
                d=r['first'];assert cells[1]=='('+','.join(d['objective_exact'])+')'
                assert cells[2]=='/'.join(str(d[k]) for k in ('day_changes','time_changes','room_changes'))
                assert cells[3]=='OPTIMAL, tuple bằng first'
        counts['final_report_task_rows']+=1
    evidence={'status':'PASS','counts':dict(counts),'rows':26,'status_counts':dict(Counter(r['final']['status'] for r in rows)),
        'manifest_sha256':m['manifest_sha256'],'diagnostic_source_sha256':ds['combined_sha256'],
        'raw_sha256':{p.name:digest(p) for p in (RUN/'raw').iterdir() if p.is_file()},
        'max_first_copy_measured_s':max(r['observer_first_call_overhead_s'] or 0 for r in rows),
        'max_native_first_s':max((r['first'] or {}).get('native_first_solution_seconds') or 0 for r in rows),
        'max_sampled_rss_bytes':max(r['sampled_process_rss_bytes'] for r in rows),
        'job_wall_s':progress['consumed_job_wall_s'],'wrapper_wall_s':progress['wrapper_wall_s_total'],'main_plus_diagnostic_wrapper_s':total}
    (ROOT/'../data-collected/05-results/algorithm-comparison/verification/FIRST-INCUMBENT-EVIDENCE.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(evidence,indent=2))

if __name__=='__main__':main()

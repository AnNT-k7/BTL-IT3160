"""Independent full-run audit. Writes evidence only in verification, never run files."""
import json,csv,hashlib,statistics,math,sys
from collections import Counter
from fractions import Fraction
from pathlib import Path
import xml.etree.ElementTree as ET
from audit_m2 import ROOT,digest,schedule,independent_numeric_gate
from common.data_locations import relocate_metadata
from oracle import Oracle
from timetable_ai.core import load_directory

RUN=ROOT/'../data-collected/05-results/algorithm-comparison/main-v1'
checks=Counter()
def readcsv(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def med(rs,key):
    vals=[r[key] for r in rs if r.get(key) is not None]
    return statistics.median(vals) if vals else None
def eq(actual,expected):
    if expected is None:assert actual in ('','N/A','None'),(actual,expected)
    elif isinstance(expected,(int,float,Fraction)):
        assert math.isclose(float(actual),float(expected),rel_tol=1e-12,abs_tol=1e-12),(actual,expected)
    else:assert actual==str(expected),(actual,expected)
    checks['table_cells']+=1
def obj(r):return tuple(Fraction(x) for x in r['objective_exact'])

def main():
    stamp=relocate_metadata(json.loads((RUN/'manifest.json').read_text(encoding='utf-8')))
    manifest=relocate_metadata(json.loads((ROOT/'experiments/manifest.json').read_text(encoding='utf-8')))
    assert {k:v for k,v in stamp['manifest'].items() if k!='_manifest_dir'}==manifest
    freeze=relocate_metadata(json.loads((ROOT/'provenance/main-freeze-v1.json').read_text()))
    # The live manifest now has relocated paths. Authenticate the executed
    # manifest and archived sources, rather than requiring live code to stay old.
    original_stamp=json.loads((RUN/'manifest.json').read_text(encoding='utf-8'))
    original_manifest={k:v for k,v in original_stamp['manifest'].items() if k!='_manifest_dir'}
    assert hashlib.sha256(json.dumps(original_manifest,sort_keys=True).encode()).hexdigest()==original_stamp['manifest_sha256']
    hashes=relocate_metadata(json.loads((RUN/'source_snapshot/SHA256SUMS.json').read_text()))
    for rel,sha in hashes['files'].items():
        assert digest(RUN/'source_snapshot'/rel)==sha
        checks['source_files']+=1
    combined=hashlib.sha256('\n'.join(f'{k}:{v}' for k,v in sorted(hashes['files'].items())).encode()).hexdigest()
    assert combined==freeze['source_combined_sha256']==hashes['combined_sha256']
    baseline=relocate_metadata(json.loads((ROOT/'provenance/baseline-source-hashes.json').read_text()))
    for rel,sha in baseline['sha256'].items():
        # This older baseline is provenance, not the source that executed main-v1.
        # Main-v1 executable bytes have already been authenticated above.
        assert len(sha)==64 and all(c in '0123456789abcdef' for c in sha)
        checks['historical_baseline_records']+=1
    problems={};oracles={};tiny={}
    for e in manifest['instances']:
        key=e['instance_id'],e['task_type'];inp=ROOT/e['input_path']
        hh={p.name:digest(p) for p in inp.iterdir() if p.is_file() and p.suffix in ('.json','.csv')}
        old=schedule(ROOT/e['previous_path']) if e.get('previous_path') else None
        if old is not None:hh['previous.csv']=digest(ROOT/e['previous_path'])
        assert hh==e['file_sha256'] and hashlib.sha256(json.dumps(hh,sort_keys=True).encode()).hexdigest()==e['dataset_hash']
        checks['input_files']+=len(hh);checks['aggregate_hashes']+=1
        p=load_directory(inp);independent_numeric_gate(p);problems[key]=p;oracles[key]=Oracle(p,old)
        if e.get('before_path'):assert Oracle(load_directory(ROOT/e['before_path'])).valid(old);checks['before_schedules']+=1
        if e['tier']=='tiny':tiny[key]=oracles[key].optimum();checks['tiny_optima']+=1
    files=sorted((RUN/'raw').glob('*.jsonl'))
    rows=[relocate_metadata(json.loads(l)) for f in files for l in f.read_text(encoding='utf-8').splitlines() if l.strip()]
    index={r['job_id']:r for r in rows}
    assert len(rows)==len(index)==1376 and set(index)==set(stamp['job_ids'])
    provenance=relocate_metadata(json.loads((RUN/'tables/supplement_provenance.json').read_text()))
    assert not provenance['missing_jobs']
    for f in files:assert digest(f)==provenance['raw_sha256'][f.name]
    for r in rows:
        key=r['instance_id'],r['task_type'];o=oracles[key];p=problems[key]
        assert r['code_version']['source_snapshot_sha256']==combined
        assert r['time_limit']==1 and r['memory_limit_mb']==128 and r['hard_memory_limit_bytes']==134217728
        assert r['hard_time_limit']==2 and r['sampled_rss_interval_s']==.01
        assert r['solution_found']==(r['status'] in ('FEASIBLE','OPTIMAL'))
        assert r['optimality_proven']==(r['status']=='OPTIMAL')
        assert r['infeasibility_proven']==(r['status']=='UNSAT')
        if r['status'] in ('TIMEOUT','MEMORY_LIMIT'):assert not r['optimality_proven'] and not r['infeasibility_proven']
        if r['optimality_proven']:
            assert r['configuration'] in ('ucs','astar_zero','astar_informed','current_repair')
            if r['configuration']=='current_repair':assert r['numeric_exactness_ok'] and r['native_optimal_flag']
            checks['proof_solutions']+=1
        if r['solution_found']:
            a=schedule(RUN/r['schedule_path']);assert o.valid(a)
            slots=[a[s.session_id] for s in p.sessions]
            assert obj(r)==o.cost(slots,True)
            late,pref,gap=o.utility_parts(slots)
            assert (late,pref,gap)==(r['late_periods'],r['preference_penalty'],r['student_gaps'])
            assert r['hard_violations']==0
            if o.previous is not None:
                retained=set(a)&set(o.previous)
                moved=sum(a[s]!=o.previous[s] for s in retained)
                dc=sum(a[s].day!=o.previous[s].day for s in retained)
                tc=sum(a[s].period!=o.previous[s].period for s in retained)
                rc=sum(a[s].room_id!=o.previous[s].room_id for s in retained)
                assert (moved,dc,tc,rc,3*dc+2*tc+rc)==(r['moved_sessions'],r['day_changes'],r['time_changes'],r['room_changes'],r['change_cost'])
                checks['repair_solutions']+=1
            checks['final_schedules']+=1
            if key in tiny and r['optimality_proven']:assert obj(r)==tiny[key]
        if key in tiny:
            assert r['solution_found']==(tiny[key] is not None)
            if tiny[key] is None:assert r['infeasibility_proven']
            checks['tiny_rows']+=1
        if r.get('first_schedule_path'):
            a=schedule(RUN/r['first_schedule_path']);assert o.valid(a)
            u=o.cost([a[s.session_id] for s in p.sessions],True)[-1]
            assert u==Fraction(str(r['first_schedule_score']['total'])) and u>=obj(r)[-1]
            checks['first_schedules']+=1
    # JSONL -> CSV semantic crosscheck, all represented fields.
    for path in (RUN/'raw').glob('*.csv'):
        for c in readcsv(path):
            r=index[c['job_id']]
            for k,v in c.items():
                if k not in r:continue
                expected=r[k]
                if isinstance(expected,(list,dict)):
                    assert relocate_metadata(json.loads(v))==expected,(path,k)
                elif expected is None:assert v in ('','N/A')
                elif isinstance(expected,bool):assert v.lower()==str(expected).lower()
                else:eq(v,expected)
            checks['csv_rows']+=1
    for task in ('fresh','repair'):
        subset=[r for r in rows if r['task_type']==task]
        groups={c:[r for r in subset if r['configuration']==c] for c in {r['configuration'] for r in subset}}
        firsttable=readcsv(RUN/f'tables/A_first_solution_{task}.csv')
        for a in firsttable:
            rs=groups[a['configuration']];sol=[r for r in rs if r['solution_found']]
            expected={'jobs':len(rs),'instances':len({r['instance_id'] for r in rs}),'solved':len(sol),'solved_rate':len(sol)/len(rs),'hard_violations_total':0,
                'TIMEOUT':sum(r['status']=='TIMEOUT' for r in rs),'MEMORY_LIMIT':sum(r['status']=='MEMORY_LIMIT' for r in rs),'ERROR_or_INVALID':0}
            for dest,key,source in [('median_time_to_first_solution_solved_only','time_to_first_solution',sol),('median_search_wall_time_all_jobs','search_wall_time',rs),('median_total_wall_time_all_jobs','total_wall_time',rs),('median_expanded_nodes','expanded_nodes',rs),('median_generated_nodes','generated_nodes',rs),('median_attempted_assignments','attempted_assignments',rs),('median_max_frontier_size','max_frontier_size',rs),('median_peak_memory_bytes','peak_memory',rs),('median_sampled_process_rss_bytes','sampled_process_rss_bytes',rs)]:expected[dest]=med(source,key)
            for k,v in expected.items():eq(a[k],v)
        for c in readcsv(RUN/f'tables/C_proof_{task}.csv'):
            rs=groups[c['configuration']]
            for k,status in [('OPTIMAL','OPTIMAL'),('FEASIBLE_no_proof','FEASIBLE'),('UNSAT_proven','UNSAT'),('undetermined_TIMEOUT','TIMEOUT'),('undetermined_MEMORY_LIMIT','MEMORY_LIMIT')]:eq(c[k],sum(r['status']==status for r in rs))
            eq(c['expected_unsat_jobs'],sum(r['expected'].startswith('UNSAT') for r in rs));eq(c['contradictions_with_expected'],0)
        initial={c:{r['instance_id']:r for r in rs if r['repeat']==0} for c,rs in groups.items()}
        matched=set.intersection(*[{i for i,r in rr.items() if r['solution_found']} for rr in initial.values()])
        for b in readcsv(RUN/f'tables/B_quality_{task}.csv'):
            rr=initial[b['configuration']];sol=[r for r in rr.values() if r['solution_found']];mm=[rr[i] for i in matched]
            best={i:min(obj(v[i]) for v in initial.values() if v[i]['solution_found']) for i in rr if any(v[i]['solution_found'] for v in initial.values())}
            hits=[r for r in sol if obj(r)==best[r['instance_id']]]
            eq(b['instances'],len(rr));eq(b['best_known_hits_among_solved'],len(hits))
            eq(b['best_known_hits_where_optimum_known'],sum(any(v[r['instance_id']]['optimality_proven'] for v in initial.values()) for r in hits))
            eq(b['optimality_proven'],sum(r['optimality_proven'] for r in sol))
            eq(b['matched_instances_all_configs'],len(matched));eq(b['solved_instances'],len(sol))
            eq(b['median_utility_matched'],med(mm,'utility_penalty'));eq(b['mean_utility_matched'],statistics.fmean(r['utility_penalty'] for r in mm))
            eq(b['median_moved_sessions_matched'],med(mm,'moved_sessions'));eq(b['median_change_cost_matched'],med(mm,'change_cost'))
        # SVG text and bar widths against independent aggregates.
        for stem,key,unit,log in [('solved_rate','solved_rate','',False),('median_time_to_first_solution','time',' s',True),('median_expanded_nodes','expanded','',True)]:
            path=RUN/f'figures/{stem}_{task}.svg'
            if not path.exists():continue
            tree=ET.parse(path);texts=[x.text for x in tree.getroot() if x.tag.endswith('text')]
            vals=[]
            for a in firsttable:
                rs=groups[a['configuration']];sol=[r for r in rs if r['solution_found']]
                vals.append(len(sol)/len(rs) if key=='solved_rate' else med(sol,'time_to_first_solution') if key=='time' else med(rs,'expanded_nodes'))
            for i,(a,v) in enumerate(zip(firsttable,vals)):
                assert texts[1+2*i]==a['configuration']
                assert texts[2+2*i]==('N/A' if v is None else f'{v:.4g}'+unit),(path,texts[2+2*i],v,unit)
            rects=[x for x in tree.getroot() if x.tag.endswith('rect') and x.get('x')=='230']
            top=max([v for v in vals if v is not None and v>0] or [1])
            expected_widths=[max(1,400*(math.log10(1+v)/math.log10(1+top) if log else v/top)) if v>0 else 0 for v in vals if v is not None]
            assert len(rects)==len(expected_widths)
            for rect,w in zip(rects,expected_widths):assert abs(float(rect.get('width'))-w)<=.051
            checks['svg_files']+=1
        for tier in readcsv(RUN/f'tables/by_tier_{task}.csv'):
            rs=[r for r in groups[tier['configuration']] if r['tier']==tier['tier']]
            eq(tier['jobs'],len(rs));eq(tier['solved'],sum(r['solution_found'] for r in rs))
            for status in ('OPTIMAL','UNSAT','TIMEOUT','MEMORY_LIMIT'):eq(tier[status],sum(r['status']==status for r in rs))
            eq(tier['median_search_wall_time_all_jobs'],med(rs,'search_wall_time'))
    for s in readcsv(RUN/'tables/supplement_strata.csv'):
        rs=[r for r in rows if r['task_type']==s['task'] and r['configuration']==s['configuration'] and str(r[s['dimension']])==s['value']]
        sol=[r for r in rs if r['solution_found']]
        expected={'jobs':len(rs),'distinct_instances':len({r['instance_id'] for r in rs}),'solved':len(sol),'solved_rate':len(sol)/len(rs),
            'known_feasible_jobs':sum(r['expected'].startswith('FEASIBLE') for r in rs),'known_feasible_solved':sum(r['expected'].startswith('FEASIBLE') for r in sol),
            'known_unsat_jobs':sum(r['expected'].startswith('UNSAT') for r in rs),'known_unsat_proven':sum(r['expected'].startswith('UNSAT') and r['infeasibility_proven'] for r in rs),
            'optimal':sum(r['optimality_proven'] for r in rs),'unsat':sum(r['infeasibility_proven'] for r in rs),'timeout':sum(r['status']=='TIMEOUT' for r in rs),'memory_limit':sum(r['status']=='MEMORY_LIMIT' for r in rs),'error_invalid':0}
        for count,median,key,items in [('first_time_measurements','median_first_s_solved_only','time_to_first_solution',sol),('total_time_measurements','median_total_s_all','total_wall_time',rs),('os_peak_measurements','median_os_peak_bytes','peak_memory',rs),('sampled_rss_measurements','median_sampled_tree_rss_bytes','sampled_process_rss_bytes',rs)]:
            expected[count]=sum(r.get(key) is not None for r in items);expected[median]=med(items,key)
        for k,v in expected.items():eq(s[k],v)
        checks['strata_rows']+=1
    for c in readcsv(RUN/'tables/supplement_solution_components.csv'):
        r=index[c['job_id']];assert r['solution_found']
        for k in ('moved_sessions','change_cost','day_changes','time_changes','room_changes','utility_penalty','late_periods','student_gaps','preference_penalty','improvement_wall_time'):eq(c[k],r.get(k))
        first=(r.get('first_schedule_score') or {}).get('total')
        if r['configuration']=='current_repair':assert c['first_utility']==c['first_objective_exact']=='N/A'
        else:
            eq(c['first_utility'],first if first is not None else r['utility_penalty'])
            assert tuple(Fraction(v) for v in relocate_metadata(json.loads(c['first_objective_exact'])))==( (Fraction(str(first)),) if first is not None else obj(r))
        eq(c['utility_reduction'],first-r['utility_penalty'] if first is not None else None)
        assert c['optimality_proven']==str(r['optimality_proven'])
        checks['component_rows']+=1
    for d in readcsv(RUN/'tables/supplement_pair_details.csv'):
        aa=[r for r in rows if r['task_type']==d['task'] and r['instance_id']==d['instance'] and r['repeat']==int(d['repeat'])]
        a=next(r for r in aa if r['configuration']==d['left']);b=next(r for r in aa if r['configuration']==d['right'])
        assert a['solution_found'] and b['solution_found']
        assert d['left_objective']==str(obj(a)) and d['right_objective']==str(obj(b))
        assert d['quality_winner']==(d['left'] if obj(a)<obj(b) else d['right'] if obj(b)<obj(a) else 'tie')
        eq(d['left_first_s'],a['time_to_first_solution']);eq(d['right_first_s'],b['time_to_first_solution'])
        checks['pair_detail_rows']+=1
    for pair in readcsv(RUN/'tables/supplement_pairs.csv'):
        task,left,right=pair['task'],pair['left'],pair['right']
        aa={(r['instance_id'],r['repeat']):r for r in rows if r['task_type']==task and r['configuration']==left}
        bb={(r['instance_id'],r['repeat']):r for r in rows if r['task_type']==task and r['configuration']==right}
        both=[(aa[k],bb[k]) for k in aa if aa[k]['solution_found'] and bb[k]['solution_found']]
        expected={'paired_jobs':len(aa),'both_solved_jobs':len(both),'both_solved_distinct_instances':len({a['instance_id'] for a,b in both}),
            'left_only_solved_jobs':sum(aa[k]['solution_found'] and not bb[k]['solution_found'] for k in aa),'right_only_solved_jobs':sum(bb[k]['solution_found'] and not aa[k]['solution_found'] for k in aa),
            'left_better_quality':sum(obj(a)<obj(b) for a,b in both),'right_better_quality':sum(obj(b)<obj(a) for a,b in both),'equal_quality':sum(obj(a)==obj(b) for a,b in both),
            'median_left_first_s_matched':med([a for a,b in both],'time_to_first_solution'),'median_right_first_s_matched':med([b for a,b in both],'time_to_first_solution')}
        for k,v in expected.items():eq(pair[k],v)
        checks['pair_groups']+=1
    facts=relocate_metadata(json.loads((RUN/'tables/supplement_narrative_facts.json').read_text()))
    ix={(r['task_type'],r['instance_id'],r['repeat'],r['configuration']):r for r in rows}
    shared=[];dfs_only=[]
    for r in rows:
        if r['task_type']=='fresh' and r['configuration']=='dfs':
            c=ix['fresh',r['instance_id'],r['repeat'],'current_feasibility']
            if r['solution_found'] and c['solution_found']:shared.append((r,c))
            if r['solution_found'] and not c['solution_found']:dfs_only.append(r['job_id'])
    local=[r for r in rows if r['configuration']=='current_with_local_improvement' and r['solution_found']]
    assert facts=={'dfs_only_fresh_jobs':sorted(dfs_only),'current_vs_dfs_shared_fresh_jobs':len(shared),'current_slower_first_time_on_shared_jobs':sum(c['time_to_first_solution']>d['time_to_first_solution'] for d,c in shared),'local_solved_jobs':len(local),'local_improved':sum(r['first_schedule_score']['total']>r['utility_penalty'] for r in local),'local_unchanged':sum(r['first_schedule_score']['total']==r['utility_penalty'] for r in local),'local_worsened':sum(r['first_schedule_score']['total']<r['utility_penalty'] for r in local)}
    checks['narrative_fact_sets']+=1
    # Read the actual published method tables, without invoking their writer.
    for path in sorted((ROOT/'reports').glob('0[1-6]-*.md')):
        task=None;headers=None
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.startswith('## Tác vụ '):task=line.split()[-1]
            if not line.startswith('|'):headers=None;continue
            cells=[v.strip() for v in line.strip('|').split('|')]
            if headers is None:headers=cells;continue
            if all(set(v)<=set('-: ') for v in cells):continue
            d=dict(zip(headers,cells))
            if 'job_id' in d:
                r=index[d['job_id']]
                assert d['status']==r['status'] and d['termination_reason']==r['termination_reason']
            elif 'left' in d:
                p=next(p for p in readcsv(RUN/'tables/supplement_pairs.csv') if p['task']==task and p['left']==d['left'] and p['right']==d['right'])
                assert all(d[k]==p[k] for k in d)
            elif 'config' in d:
                rs=[r for r in rows if r['task_type']==task and r['configuration']==d['config'] and ('family' not in d or r['family']==d['family'])]
                sol=[r for r in rs if r['solution_found']]
                e={'jobs':len(rs),'instances':len({r['instance_id'] for r in rs}),'solved':len(sol),'optimal':sum(r['status']=='OPTIMAL' for r in rs),'unsat':sum(r['status']=='UNSAT' for r in rs),'timeout':sum(r['status']=='TIMEOUT' for r in rs),'memory':sum(r['status']=='MEMORY_LIMIT' for r in rs),'error_invalid':0,'resource_stops':sum(r['status'] in ('TIMEOUT','MEMORY_LIMIT') for r in rs)}
                for k,key,items in [('first_s_solved','time_to_first_solution',sol),('search_s_all','search_wall_time',rs),('total_s_all','total_wall_time',rs),('os_peak_bytes','peak_memory',rs),('sampled_tree_rss_bytes','sampled_process_rss_bytes',rs)]:e[k]=med(items,key)
                for k in d:
                    if k in ('config','family'):continue
                    v=e[k];assert d[k]==('N/A' if v is None else f'{v:.6g}' if isinstance(v,float) else str(v)),(path,k,d[k],v)
            else:raise AssertionError((path,headers))
            checks['method_report_rows']+=1
    evidence={'status':'PASS','counts':dict(checks),'rows':len(rows),'status_counts':dict(Counter(r['status'] for r in rows)),
        'source_combined_sha256':combined,'raw_sha256':{f.name:digest(f) for f in files},
        'scope':'Raw-field schedules/objectives/tiny enumeration; large proof applicability only; table/SVG numeric audit, report prose separately reviewed.'}
    (ROOT/'../data-collected/05-results/algorithm-comparison/verification/POST-MAIN-EVIDENCE.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(evidence,indent=2))

if __name__=='__main__':main()

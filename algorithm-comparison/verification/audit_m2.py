"""Read-only catalog/numeric/evidence audit; no solver or benchmark invocation."""
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from fractions import Fraction

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from fixtures import build_fixtures
from oracle import Oracle, Position
from timetable_ai.core import load_directory
from common.objectives import float_arithmetic_exact
from common.data_locations import relocate_metadata

ROOT = Path(__file__).resolve().parents[1]


def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def schedule(path):
    return {r['session_id']:Position(r['day'],int(r['start_period']),r['room_id']) for r in rows(path)}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def independent_numeric_gate(p):
    # All quantities below are exact integers; this independently checks the
    # production gate's float-computed bound on the current accepted catalog.
    w = {k:Fraction.from_float(float(p.weights.get(k,1))) for k in ('late_periods','student_gaps','preference_penalty')}
    assert all(v >= 0 and v.denominator == 1 for v in w.values())
    maxpref = lambda t:max([0]+[v for (teacher,_,_),v in p.preferences.items() if teacher == t])
    late = sum(s.duration for s in p.sessions)
    pref = sum(s.duration*maxpref(s.teacher_id) for s in p.sessions)
    gaps = len({s.group_id for s in p.sessions})*len(p.days)*p.periods_per_day
    bound = w['late_periods']*late+w['preference_penalty']*pref+w['student_gaps']*gaps
    assert max(bound,6*len(p.sessions),len(p.sessions)) < 2**53
    assert float_arithmetic_exact(p)
    return int(bound)


def certificate(p,path):
    c=relocate_metadata(json.loads(path.read_text(encoding='utf-8')))
    if c['kind']=='teacher_time_cut':
        for cut in c['cuts']:
            teacher=cut['teacher_id']
            needed=sum(s.duration for s in p.sessions if s.teacher_id==teacher)
            available=sum(p.availability.get((teacher,d,t),False) for d in p.days for t in range(1,p.periods_per_day+1))
            assert needed==cut['required_periods'] and available==cut['available_periods'] and needed>available
    else:
        assert c['kind']=='room_time_cut'
        needed=sum(s.duration for s in p.sessions if s.room_type==c['room_type'])
        available=sum((r.room_id,d,t) not in p.room_unavailability for r in p.rooms if r.room_type==c['room_type']
                      for d in p.days for t in range(1,p.periods_per_day+1))
        assert needed==c['required_periods'] and available==c['available_room_periods'] and needed>available


def audit(catalog):
    entries=relocate_metadata(json.loads(catalog.read_text(encoding='utf-8')))['entries']
    result={'entries':len(entries),'tasks':dict(Counter(e['task_type'] for e in entries)),
            'file_hashes':0,'aggregate_hashes':0,'witnesses':0,'certificates':0,'handcrafted':0,'derived':0,'before_valid':0,'max_utility_bound':0}
    fixture_map=build_fixtures()
    for e in entries:
        folder=ROOT/e['input_path']
        hashes={p.name:digest(p) for p in folder.iterdir() if p.is_file() and p.suffix in ('.csv','.json')}
        if e.get('previous_path'):
            hashes['previous.csv']=digest(ROOT/e['previous_path'])
        assert hashes==e['file_sha256'],e['instance_id']
        result['file_hashes']+=len(hashes)
        assert hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()==e['dataset_hash']
        result['aggregate_hashes']+=1
        p=load_directory(folder)
        result['max_utility_bound']=max(result['max_utility_bound'],independent_numeric_gate(p))
        old=schedule(ROOT/e['previous_path']) if e.get('previous_path') else None
        oracle=Oracle(p,old)
        if e.get('before_path'):
            assert old is not None and Oracle(load_directory(ROOT/e['before_path'])).valid(old)
            result['before_valid']+=1
        witness=folder.parent/'witness.csv'
        if witness.exists():
            assert oracle.valid(schedule(witness)),e['instance_id']
            result['witnesses']+=1
        cert=ROOT/e['certificate_path'] if e.get('certificate_path') else folder/'certificate.json'
        if cert.exists():
            certificate(p,cert)
            result['certificates']+=1
        provenance=folder.parent/'provenance.json'
        if provenance.exists():
            meta=relocate_metadata(json.loads(provenance.read_text(encoding='utf-8')))
            if meta.get('origin')=='GENERATED_HANDCRAFTED':
                fp,fo,expected=fixture_map[meta['fixture_name']]
                assert p.sessions==fp.sessions and p.rooms==fp.rooms
                assert p.availability==fp.availability and p.preferences==fp.preferences
                assert p.room_unavailability==fp.room_unavailability and p.locked_sessions==fp.locked_sessions
                assert p.days==fp.days and p.periods_per_day==fp.periods_per_day and p.weights==fp.weights and p.late_periods==fp.late_periods
                assert old==({k:Position(v.day,v.period,v.room_id) for k,v in fo.items()} if fo else None)
                assert meta['fixture_source_sha256']==digest(ROOT/'verification/fixtures.py')
                optimum=oracle.optimum()
                assert (optimum is not None)==expected['feasible']
                if 'objective' in expected:assert optimum==expected['objective']
                result['handcrafted']+=1
            if e.get('scope')=='derived subset' or meta.get('origin')=='DERIVED_FROM_GENERATED_DEVELOPMENT':
                source=folder.parent.parent/meta['source_case']
                original=load_directory(source/'input')
                selected=meta.get('selected_session_ids',meta.get('selected_ids'))
                ids={s.session_id for s in p.sessions}
                assert ids==set(selected)
                assert p.sessions==[s for s in original.sessions if s.session_id in ids]
                assert p.rooms==original.rooms
                for name,sha in meta.get('source_hashes',{}).items():assert digest(source/'input'/name)==sha
                certrows=rows(source/'witness.csv')
                ordered=sorted(certrows,key=lambda r:(original.days.index(r['day']),int(r['start_period']),r['room_id'],r['session_id']))
                if e['tier']=='tiny':ordered=[r for r in ordered if r['day']==original.days[0] and int(r['start_period'])<=3]
                assert ids=={r['session_id'] for r in ordered[:len(ids)]}
                assert p.availability=={k:v for k,v in original.availability.items() if k[0] in {s.teacher_id for s in p.sessions} and k[1] in p.days and k[2]<=p.periods_per_day}
                result['derived']+=1
    return result,entries


if __name__=='__main__':
    main,entries=audit(ROOT/'../data-collected/04-algorithm-comparison/datasets/dataset-catalog.json')
    pilot,pentries=audit(ROOT/'../data-collected/04-algorithm-comparison/pilot-datasets-ready/dataset-catalog.json')
    assert main['entries']==86 and main['tasks']=={'fresh':73,'repair':13}
    assert pilot['entries']==7 and all(e['seed']==9991 for e in pentries)
    assert not ({e['dataset_hash'] for e in entries}&{e['dataset_hash'] for e in pentries})
    manifest=relocate_metadata(json.loads((ROOT/'provenance/pilot-manifest-v1.json').read_text(encoding='utf-8')))
    assert manifest['instances']==pentries and manifest['time_limit']==.5 and manifest['memory_limit_mb']==128
    evidence={'main_catalog':main,'pilot_catalog':pilot,'pilot_manifest_matches':True,'pilot_main_hashes_disjoint':True,
              'source_sha256':{name:digest(ROOT/name) for name in ('common/api.py','common/objectives.py',
                  'common/heuristics.py','common/state_space.py','common/search_engine.py','adapters/current_method.py',
                  'experiments/run_benchmarks.py','experiments/worker.py','verification/test_conformance.py',
                  'verification/oracle.py','verification/fixtures.py')},
              'catalog_sha256':digest(ROOT/'../data-collected/04-algorithm-comparison/datasets/dataset-catalog.json'),
              'pilot_manifest_sha256':digest(ROOT/'provenance/pilot-manifest-v1.json')}
    (ROOT/'../data-collected/05-results/algorithm-comparison/verification/M2-AUDIT.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(evidence,indent=2))

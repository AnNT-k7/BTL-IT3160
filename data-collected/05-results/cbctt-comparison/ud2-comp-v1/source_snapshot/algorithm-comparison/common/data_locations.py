"""Resolve paths in frozen metadata without changing the historical evidence."""
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[3]
DATA = WORKSPACE / 'data-collected'
PREFIXES = {
    'datasets': '04-algorithm-comparison/datasets',
    'pilot-datasets-ready': '04-algorithm-comparison/pilot-datasets-ready',
    'pilot-datasets': '04-algorithm-comparison/pilot-datasets',
}

def relocate_metadata(value):
    if isinstance(value, dict):
        return {k: relocate_metadata(v) for k,v in value.items()}
    if isinstance(value, list):
        return [relocate_metadata(v) for v in value]
    if isinstance(value, str):
        for old,new in PREFIXES.items():
            if value == old or value.startswith(old+'/'):
                return '../../data-collected/'+new+value[len(old):]
        normalized = value.replace('\\','/')
        for old,new in {
            'BTL-IT3160/algorithm-comparison/results': '05-results/algorithm-comparison',
            'BTL-IT3160/du_an_xep_thoi_khoa_bieu/results': '05-results/application',
            'BTL-IT3160/du_an_xep_thoi_khoa_bieu/data': '03-application-data',
        }.items():
            prefix = WORKSPACE.as_posix()+'/'+old
            if normalized == prefix or normalized.startswith(prefix+'/'):
                return str(DATA/new)+normalized[len(prefix):]
    return value

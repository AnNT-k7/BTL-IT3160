"""Single data root for a workspace or a self-contained submission distribution."""
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent

def data_root():
    # Workspace layout, then the same data tree inside an extracted distribution.
    for parent in (APP_DIR.parent.parent, APP_DIR.parent):
        candidate = parent / 'data-collected'
        if (candidate / '08-cbctt-2026').is_dir():
            return candidate
    raise FileNotFoundError('Không tìm thấy data-collected/08-cbctt-2026 cạnh repository.')

DATA_ROOT = data_root()

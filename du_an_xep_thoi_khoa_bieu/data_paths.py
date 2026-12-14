"""Single data root for a workspace or a self-contained submission distribution."""
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent

def data_root():
    # Workspace layout, then the same data tree inside an extracted distribution.
    for parent in (APP_DIR.parent, APP_DIR.parent.parent):
        candidate = parent / 'data-collected'
        if (candidate / '03-application-data').is_dir():
            return candidate
    raise FileNotFoundError('Không tìm thấy data-collected/03-application-data cạnh repository.')

DATA_ROOT = data_root()

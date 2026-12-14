"""Pure workspace-state policy (migrated from the retired tests/test_navigation.py::PureStateTests).

The Streamlit widget-key draft case (``test_drafts_are_values_not_selections``) is replaced by
the React draft model tests in frontend/tests/drafts.test.tsx; the AppTest navigation flows
are replaced by backend/tests/test_flows.py and the browser suites (see
docs/MIGRATION-PARITY.md).
"""

from data_paths import DATA_ROOT
import unittest
from pathlib import Path

from backend.app.domain.state import (FRESH, REPAIR, STATUSES, describe_adjustment, run_config, settings_defaults,
                                      workspace_status)
from timetable_ai.core import load_directory

APP_DIR = Path(__file__).resolve().parents[1]


class PureStateTests(unittest.TestCase):
    def setUp(self):
        self.base = load_directory((DATA_ROOT / '03-application-data') / 'demo')

    def test_run_config_uses_the_single_default_table(self):
        defaults = settings_defaults(self.base)
        fresh = run_config(FRESH, self.base, {})
        self.assertEqual(fresh['settings'], ('enhanced', defaults['w_limit'], True, defaults['w_opt_limit']))
        self.assertEqual(fresh['weights'], {k: defaults[f'w_weight_{k}'] for k in fresh['weights']})
        repair = run_config(REPAIR, self.base, {'w_cost_day': 9.0})
        self.assertEqual(repair['costs'], {'day': 9.0, 'period': 2.0, 'room': 1.0})
        self.assertIsNone(run_config(FRESH, self.base, {'w_optimize': False})['extra'])

    def test_status_ready_means_runnable(self):
        self.assertEqual(workspace_status('INPUT_INVALID', has_result=True), 'INPUT_INVALID')
        self.assertEqual(workspace_status('READY', baseline=False), 'BASELINE')
        self.assertEqual(workspace_status('READY', drafts=True), 'DRAFTS')
        self.assertEqual(workspace_status('READY', has_result=True, stale=True), 'STALE')
        self.assertEqual(workspace_status('READY', has_result=True), 'RESULT')
        self.assertEqual(workspace_status('READY'), 'READY')
        self.assertTrue(set(STATUSES) >= {'NO_DATA', 'INPUT_INVALID', 'READY', 'RESULT', 'STALE', 'ERROR',
                                          'DRAFTS', 'BASELINE'})

    def test_describe_adjustment_is_structured(self):
        """Migrated from the retired tests/test_ui.py::UITests (pure case)."""
        problem = load_directory((DATA_ROOT / '03-application-data') / 'repair_demo')
        candidate = load_directory((DATA_ROOT / '03-application-data') / 'repair_demo')
        candidate.locked_sessions = {}
        self.assertEqual(describe_adjustment(problem, candidate)['unlock'], ['B'])


if __name__ == '__main__':
    unittest.main()

"""Pure presenter/state/upload/export checks on the backend domain modules.

Retired with the Streamlit UI (see docs/MIGRATION-PARITY.md): the Markdown escaping
cases (``md_escape``/``tm``) and the Markdown day blocks; the React app renders user
values as text nodes (backend/tests/test_flows.py::test_user_values_are_returned_as_plain_data)
and the narrow list is covered by frontend/tests/e2e/narrow-browser.mjs."""

from data_paths import DATA_ROOT
import csv
import io
import unittest
from dataclasses import replace
from pathlib import Path

from timetable_ai.core import InputError, Slot, explain_slot, export_csv, import_csv, load_directory, load_text, solve, \
    validate_schedule
from timetable_ai.repair import repair_schedule
from backend.app.domain import copytext as copy_module
from backend.app.domain import presenters as P
from backend.app.domain.copytext import t
from backend.app.domain.state import FRESH, REPAIR, numeric_proof_applicable
from backend.app.domain.uploads import MAX_FILE_BYTES, merge_batch

copy_module.set_strict(True)
DATA = (DATA_ROOT / '03-application-data')


def read(folder):
    return {p.name: p.read_text(encoding='utf-8') for p in (DATA / folder).iterdir() if p.is_file()}


class OutcomeTests(unittest.TestCase):
    def test_state_table(self):
        feasible = {'status': 'FEASIBLE', 'assignment': {'A': Slot('T2', 1, 'R')}, 'optimal': True}
        self.assertEqual(P.outcome_state(FRESH, None), 'NOT_RUN')
        self.assertEqual(P.outcome_state(FRESH, feasible, stale=True), 'STALE')
        self.assertEqual(P.outcome_state(FRESH, feasible), 'FEASIBLE_LOCAL')  # never optimal for fresh
        self.assertEqual(P.outcome_state(REPAIR, feasible), 'FEASIBLE_OPTIMAL')
        self.assertEqual(P.outcome_state(REPAIR, feasible, numeric_ok=False), 'FEASIBLE_INCUMBENT')
        self.assertEqual(P.outcome_state(REPAIR, {**feasible, 'optimal': False}), 'FEASIBLE_INCUMBENT')
        self.assertEqual(P.outcome_state(REPAIR, feasible, valid=False), 'INVALID_RESULT')
        self.assertEqual(P.outcome_state(REPAIR, {'status': 'UNSAT', 'assignment': None}), 'UNSAT')
        self.assertEqual(P.outcome_state(REPAIR, {'status': 'TIMEOUT', 'assignment': None}), 'TIMEOUT')
        self.assertEqual(P.outcome_state(FRESH, {'status': 'FEASIBLE', 'assignment': None}), 'INVALID_RESULT')

    def test_every_state_has_copy(self):
        for state in P.STATES:
            texts = P.outcome_copy(state)
            self.assertTrue(all(texts.values()), state)


class NumericApplicabilityTests(unittest.TestCase):
    def setUp(self):
        self.problem = load_directory(DATA / 'repair_demo')

    def test_small_integers_are_exact(self):
        self.assertTrue(numeric_proof_applicable(self.problem, {'day': 3, 'period': 2, 'room': 1}))
        self.assertTrue(numeric_proof_applicable(self.problem, {'day': 3.0, 'period': 2.0, 'room': 1.0}))

    def test_fractions_and_huge_values_are_not(self):
        self.assertFalse(numeric_proof_applicable(self.problem, {'day': 3, 'period': 2, 'room': 0.5}))
        self.assertFalse(numeric_proof_applicable(self.problem, {'day': 2.0 ** 60, 'period': 2, 'room': 1}))
        heavy = replace(self.problem, weights={**self.problem.weights, 'student_gaps': 2.0 ** 52})
        self.assertFalse(numeric_proof_applicable(heavy, {'day': 3, 'period': 2, 'room': 1}))
        fractional = replace(self.problem, weights={**self.problem.weights, 'late_periods': 0.1})
        self.assertFalse(numeric_proof_applicable(fractional, {'day': 3, 'period': 2, 'room': 1}))


class FormattingTests(unittest.TestCase):
    def test_proposal_text_has_no_tuple_repr(self):
        text = P.describe_proposal({'unlock': ['A'], 'open_room': [('R', 'T2', 1)],
                                    'open_availability': [('TA', 'T3', 2)]})
        self.assertNotIn("('", text)
        for part in ('A', 'R', 'T2', 'TA', 'T3'):
            self.assertIn(part, text)

    def test_locked_explanation_is_readable(self):
        problem = load_directory(DATA / 'repair_demo')
        reasons = explain_slot(problem, {}, 'B', Slot('T2', 3, 'R'))
        self.assertTrue(any('bị khóa tại T2 tiết 2 phòng R' in r for r in reasons))
        self.assertFalse(any('Slot(' in r for r in reasons))

    def test_copy_fallback_is_static(self):
        copy_module.set_strict(False)
        try:
            self.assertEqual(t('no.such.key'), copy_module.FALLBACK)
            self.assertEqual(t('error.system.message'), copy_module.FALLBACK)  # missing placeholder
            self.assertEqual(t('error.system.message', reference='E-1', extra='C:\\path'), copy_module.FALLBACK)
        finally:
            copy_module.set_strict(True)


class InputErrorTests(unittest.TestCase):
    def error_for(self, files):
        try:
            load_text(files)
        except InputError as exc:
            return P.input_error(exc, 'E-TEST')
        self.fail('expected InputError')

    def test_known_errors_map_to_allowlisted_copy_without_values(self):
        base = read('repair_demo')
        canary = 'CANARY=cmd|"/c calc"'
        cases = {
            'missing file': ({k: v for k, v in base.items() if k != 'rooms.csv'}, t('error.input.missing_file', filename='rooms.csv')),
            'bad integer': ({**base, 'rooms.csv': f'room_id,capacity,room_type\nR,{canary},normal\n'},
                            t('error.input.invalid', filename='rooms.csv', row='2', field='capacity')),
            'missing column': ({**base, 'rooms.csv': 'room_id,room_type\nR,normal\n'},
                               t('error.input.missing_field', filename='rooms.csv', field='capacity')),
            'duration': ({**base, 'sessions.csv': base['sessions.csv'].replace('10,1,normal', '10,3,normal', 1)},
                         t('error.input.duration', row='2')),
            'teacher coverage': ({**base, 'availability.csv': 'teacher_id,day,period,available\nTA,T2,1,true\n'},
                                 t('error.input.teacher_without_availability')),
            'config': ({**base, 'config.json': '{"days": "' + canary + '"'}, t('error.input.config')),
        }
        for name, (files, expected) in cases.items():
            with self.subTest(name):
                message = self.error_for(files)
                self.assertEqual(message, expected)
                self.assertNotIn('CANARY', message)

    def test_unknown_message_gets_reference_only(self):
        message = P.input_error(InputError('C:\\secret\\path: something odd'), 'E-REF')
        self.assertEqual(message, t('error.input.default', reference='E-REF'))
        self.assertNotIn('secret', message)


class UploadTests(unittest.TestCase):
    def test_merge_replaces_by_name_and_rejects_bad_files(self):
        cache, problems = merge_batch({}, [('rooms.csv', b'a'), ('sessions.csv', b'b')])
        self.assertEqual((cache, problems), ({'rooms.csv': 'a', 'sessions.csv': 'b'}, []))
        cache, problems = merge_batch(cache, [('rooms.csv', b'fixed'), ('dir/rooms.csv', b'x'), ('C:rooms.csv', b'x'),
                                              ('config.json', b'\xff\xfe\xfa'),
                                              ('availability.csv', b'x' * (MAX_FILE_BYTES + 1))])
        self.assertEqual(cache, {'rooms.csv': 'fixed', 'sessions.csv': 'b'})
        self.assertEqual(problems, [('unsupported', None), ('encoding', 'config.json'), ('oversize_file', 'availability.csv')])
        self.assertEqual(merge_batch({}, [('rooms.csv', b'a'), ('rooms.csv', b'b')]), ({}, [('duplicate_file', None)]))
        self.assertEqual(merge_batch({}, [('rooms.csv', b'a')] * 9)[1], [('too_many', None)])

    def test_total_size_limit(self):
        big = b'x' * MAX_FILE_BYTES
        names = ('sessions.csv', 'rooms.csv', 'availability.csv', 'config.json', 'preferences.csv')
        cache, problems = merge_batch({}, [(n, big) for n in names])
        self.assertEqual(len(cache), 4)
        self.assertEqual(problems, [('oversize_total', 'preferences.csv')])


class ExportTests(unittest.TestCase):
    def test_canonical_roundtrip_and_spreadsheet_safety(self):
        files = {'config.json': '{"days": ["@T2"], "periods_per_day": 3}',
                 'rooms.csv': 'room_id,capacity,room_type\n =SUM(A1),20,normal\n',
                 'sessions.csv': ('session_id,course_id,teacher_id,group_id,size,duration,room_type\n'
                                  '+S1,-C1,TA,G,10,1,normal\nS2,C2,TB,G,10,1,normal\n'),
                 'availability.csv': 'teacher_id,day,period,available\n'
                                     + ''.join(f'{t_},@T2,{p},true\n' for t_ in ('TA', 'TB') for p in (1, 2, 3))}
        problem = load_text(files)
        assignment = solve(problem, time_limit=5)['assignment']
        canonical = export_csv(problem, assignment)
        self.assertEqual(import_csv(canonical), assignment)  # exact IDs round-trip, nothing silently altered
        self.assertEqual(validate_schedule(problem, import_csv(canonical)), [])
        self.assertTrue(P.has_formula_risk(problem, assignment))
        safe = P.spreadsheet_csv(P.day_list(problem, P.schedule_records(problem, assignment)))
        cells = [cell for row in csv.reader(io.StringIO(safe.lstrip('\ufeff'))) for cell in row]
        self.assertIn("'+S1", cells)
        self.assertIn("'=SUM(A1)", cells)  # loader strips spaces; the formula is still neutralised
        self.assertFalse(any(P.formula_risk(cell) for cell in cells))

    def test_formula_risk_detection(self):
        for value in ('=1+1', '+1', '-1', '@x', ' =x', '\t=x', '\x01=x', '\tplain', '\rplain'):
            self.assertTrue(P.formula_risk(value), repr(value))
            self.assertFalse(P.formula_risk(P.spreadsheet_cell(value)))
        for value in ('S01', 'T2', 'a=b', 3):
            self.assertFalse(P.formula_risk(value))

    def test_user_report_has_no_internal_fields(self):
        problem = load_directory(DATA / 'repair_demo')
        previous = import_csv((DATA / 'repair_demo' / 'previous.csv').read_text(encoding='utf-8'))
        result = repair_schedule(problem, previous, 5)
        report = P.user_report(task=t('task.repair'), source=t('data.source.repair'), state='FEASIBLE_OPTIMAL',
                               quality_values=P.quality(problem, result['score']),
                               counts=P.change_counts(result['changes']), elapsed=0.1, sessions=2)
        for banned in ('objective', 'optimal', 'nodes', 'constraint_checks', 'FEASIBLE', 'timed_out', '{', 'Slot('):
            self.assertNotIn(banned, report)
        self.assertIn(t('outcome.FEASIBLE_OPTIMAL.title'), report)

    def test_user_report_download_content(self):
        """Migrated from the retired tests/test_exposure.py::ExposureTests (pure part)."""
        import json
        problem = load_directory(DATA / 'repair_demo')
        report = P.user_report(task=t('task.fresh'), source=t('data.source.demo'), state='FEASIBLE_LOCAL',
                               quality_values={'late': 1, 'gaps': 0, 'preference': 2, 'total': 3}, counts=None,
                               elapsed=0.25, sessions=len(problem.sessions))
        app_dir = Path(__file__).resolve().parents[1]
        banned = ('MRV', 'forward checking', 'constraint_checks', 'Slot(', "('", 'Traceback', 'timetable_ai', '.py',
                  'objective', str(app_dir), str(Path.home()), '{', '}', 'status', 'FEASIBLE')
        for token in banned:
            self.assertNotIn(token, report)
        json.dumps(report)  # plain text


if __name__ == '__main__':
    unittest.main()

"""Independent regression probes; assertions describe required behavior.

The Streamlit AppTest probes of this file were retired with the old UI and replaced by
HTTP/job-runner tests in backend/tests/test_flows.py (rejected replacements, template
bundle, rejected baseline, fractional-candidate gate, debug-environment leak); see
docs/MIGRATION-PARITY.md for the one-to-one map."""
import unittest

from timetable_ai.core import load_text


class IndependentSecurityTests(unittest.TestCase):
    def test_independent_units_and_current_cost_arithmetic(self):
        from timetable_ai.core import Slot, score, validate_schedule, export_csv, import_csv
        from timetable_ai.repair import change_summary
        files = {'config.json': '{"days":["D"],"periods_per_day":4,"late_periods":[1,2]}',
                 'rooms.csv': 'room_id,capacity,room_type\nR,20,n\n',
                 'sessions.csv': 'session_id,course_id,teacher_id,group_id,size,duration,room_type\nA,C,T,G,10,2,n\nB,C,T,G,10,1,n\n',
                 'availability.csv': 'teacher_id,day,period,available\n'+''.join(f'T,D,{p},true\n' for p in range(1,5)),
                 'preferences.csv': 'teacher_id,day,period,preference\nT,D,1,3\nT,D,2,5\nT,D,4,7\n'}
        problem = load_text(files)
        assignment = {'A': Slot('D',1,'R'), 'B': Slot('D',4,'R')}
        self.assertEqual(validate_schedule(problem, assignment), [])
        self.assertEqual(score(problem, assignment), {'late_periods':2,'student_gaps':1,'preference_penalty':15,'total':18})
        self.assertEqual(import_csv(export_csv(problem,assignment)),assignment)
        old = {'A':Slot('old',3,'other'),'removed':Slot('D',1,'R')}
        summary = change_summary(old,assignment,{'day':7,'period':11,'room':13})
        self.assertEqual((summary['changed_sessions'],summary['change_cost']),(1,31))
        self.assertEqual(sorted(r['cost'] for r in summary['rows']),[0,0,31])


if __name__ == '__main__':
    unittest.main()

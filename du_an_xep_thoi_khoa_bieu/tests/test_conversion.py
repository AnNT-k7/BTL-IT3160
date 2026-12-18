"""Dataset 10 conversion contracts; pandas/openpyxl are offline conversion dependencies."""
import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from timetable_ai.core import load_directory
from timetable_ai.encoding import build_catalog


@unittest.skipUnless(importlib.util.find_spec('pandas') and importlib.util.find_spec('openpyxl'),
                     'Dataset 10 conversion requires pandas and openpyxl')
class ConversionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from data_paths import DATA_ROOT
        path = DATA_ROOT / '10-tkb-20262-chuyen-doi' / 'chuyen_doi_tkb.py'
        spec = importlib.util.spec_from_file_location('dataset10_conversion', path)
        cls.conversion = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.conversion)

    def test_original_names_codes_and_subgroups_survive_csv_and_workbook(self):
        import pandas as pd
        from backend.app.domain.xlsx import workbook_to_files
        from timetable_ai.core import load_text

        rows = []
        for code, room in [('001234', 'D3-101'), ('001235', 'D9-201')]:
            rows.append({'Mã_lớp': code, 'cls': int(code), 'Mã_HP': 'IT3160', 'Tên_HP': 'Trí tuệ nhân tạo',
                         'Loại_lớp': 'LT+BT', 'Ghi_chú': 'CNTT-K71', 'Trường_Viện_Khoa': 'TCNTT',
                         'Buổi_số': '1', 's': 1, 'e': 3, 'day': 'T2', 'W': frozenset({1, 2, 3}),
                         'Tuần': '1-3', 'size': 30, 'tn': False, 'Phòng': room})
        parts = self.conversion.build(pd.DataFrame(rows), 'contract')
        sessions, rooms, availability, config, mapping, stats = parts
        self.assertEqual({s['session_id'] for s in sessions}, {'001234-B1a', '001234-B1b', '001235-B1a', '001235-B1b'})
        self.assertEqual({s['group_id'] for s in sessions}, {'CNTT-K71', 'CNTT-K71-2'})
        self.assertEqual({r['room_id'] for r in rooms}, {'D3-101', 'D9-201'})
        self.assertEqual(sum(s['duration'] for s in sessions), 6)
        for session in sessions:
            self.assertEqual(session['course_id'], 'IT3160')
            self.assertEqual(session['course_name'], 'Trí tuệ nhân tạo')
            self.assertIn(session['class_code'], ('001234', '001235'))
            self.assertEqual(session['class_type'], 'LT+BT')
            self.assertTrue(session['teacher_id'].startswith('GV-'))
        self.assertNotIn('mã trung tính', config['data_note'])
        self.conversion.validate_conversion(*parts[:4])
        with TemporaryDirectory() as folder:
            self.conversion.write_all(Path(folder), *parts[:5])
            csv_problem = load_directory(folder)
            workbook_problem = load_text(workbook_to_files((Path(folder) / 'du_lieu.xlsx').read_bytes()))
            self.assertEqual(csv_problem.sessions, workbook_problem.sessions)
            self.assertEqual(csv_problem.rooms, workbook_problem.rooms)
            build_catalog(csv_problem)


if __name__ == '__main__':
    unittest.main()

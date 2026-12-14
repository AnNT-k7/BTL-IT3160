"""Content-catalog contract: registry keys, placeholders, ownership and claims."""
import re
import string
import tomllib
import unittest
from pathlib import Path

from backend.app.domain.content_keys import CONTENT_FILES, REQUIRED
from backend.app.domain.copytext import CONTENT_DIR, load_files, placeholders
from backend.app.domain.interim import INTERIM

APP_DIR = Path(__file__).resolve().parents[1]
# Server-side code that reads the catalogs (the React app's keys are checked by backend/tests/test_copy.py).
SOURCES = sorted((APP_DIR / 'backend' / 'app').rglob('*.py'))
KEY_LITERAL = re.compile(r"""\b(?:t|tm)\(\s*['"]([A-Za-z_.]+)['"]""")


class CopyContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.content, cls.owners = load_files(CONTENT_DIR)

    def test_catalogs_exist_parse_and_have_no_duplicate_keys(self):
        for name in CONTENT_FILES:
            path = CONTENT_DIR / name
            self.assertTrue(path.is_file(), name)
            with path.open('rb') as stream:
                data = tomllib.load(stream)
            self.assertTrue(all(isinstance(v, str) for v in data.values()), name)
            raw_keys = re.findall(r'(?m)^\s*"([^"]+)"\s*=', path.read_text(encoding='utf-8'))
            self.assertEqual(len(raw_keys), len(set(raw_keys)), name)

    def test_keys_live_in_their_owner_catalog(self):
        for key, owner in self.owners.items():
            namespaces = CONTENT_FILES[owner]
            self.assertTrue(any(key == ns or key.startswith(ns + '.') for ns in namespaces), (key, owner))

    def test_required_keys_present_with_exact_placeholders(self):
        missing = sorted(set(REQUIRED) - set(self.content))
        self.assertEqual(missing, [], 'required copy missing from catalogs')
        for key, expected in REQUIRED.items():
            self.assertEqual(placeholders(self.content[key]), frozenset(expected), key)

    def test_interim_keys_match_catalog_once_delivered(self):
        for key, text in INTERIM.items():
            self.assertNotIn(key, REQUIRED)
            if key in self.content:
                self.assertEqual(placeholders(self.content[key]), placeholders(text), key)
            self.assertTrue(any(key.startswith(ns + '.') for nss in CONTENT_FILES.values() for ns in nss), key)

    def test_every_key_used_in_code_is_registered(self):
        used = set()
        for path in SOURCES:
            used |= set(KEY_LITERAL.findall(path.read_text(encoding='utf-8')))
        unknown = sorted(k for k in used if k not in REQUIRED and k not in INTERIM)
        self.assertEqual(unknown, [])

    def test_every_catalog_key_literal_in_code_is_registered(self):
        # Keys picked in conditional expressions or label tables (``t(a if x else b)``,
        # ``SCREEN_LABELS``) are not caught by KEY_LITERAL; any quoted catalog key in the
        # sources must still be registered with its placeholders.
        literal = re.compile(r"""['"]([a-z_]+(?:\.[A-Za-z_]+)+)['"]""")
        used = set()
        for path in SOURCES:
            used |= {k for k in literal.findall(path.read_text(encoding='utf-8')) if k in self.content}
        self.assertTrue(used)
        self.assertEqual(sorted(k for k in used if k not in REQUIRED and k not in INTERIM), [])

    def test_placeholders_are_plain_names(self):
        for key, text in list(self.content.items()) + list(INTERIM.items()):
            for _, field, spec, conversion in string.Formatter().parse(text):
                if field is not None:
                    self.assertTrue(field.isidentifier(), key)
                    self.assertFalse(spec or conversion, key)


    def test_no_overclaims_or_internal_terms(self):
        internal = (r'\bMRV\b', r'forward checking', r'\bbaseline\b', r'\benhanced\b', r'Traceback', r'Slot\(',
                    r'timetable_ai', r'\.py\b', r'chính thức của trường')
        claims = re.compile(r'tốt nhất|nhanh nhất|đảm bảo|bảo đảm|nhỏ nhất|ít xáo trộn nhất|tối ưu')
        negation = re.compile(r'\b(không|chưa)\b', re.IGNORECASE)
        texts = {**self.content, **INTERIM}
        for key, text in texts.items():
            for pattern in internal:
                self.assertIsNone(re.search(pattern, text), (key, pattern))
            # A superlative/guarantee may only appear negated ("chưa xác nhận ...", "không bảo đảm ...")
            # or in the state backed by the backend proof plus the numeric check.
            for sentence in re.split(r'[.;!?]', text):
                if claims.search(sentence) and not negation.search(sentence):
                    self.assertTrue(key.startswith(('outcome.FEASIBLE_OPTIMAL', 'settings.numeric_note')),
                                    (key, sentence))


if __name__ == '__main__':
    unittest.main()

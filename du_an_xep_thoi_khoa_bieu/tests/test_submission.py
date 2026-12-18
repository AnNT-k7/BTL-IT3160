import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from build_submission import ARCHIVE_ROOT, build_archive, extract_verified, audit_document_references, collect_sources


class SubmissionTests(unittest.TestCase):
    def test_shared_data_guides_resolve_inside_the_extracted_distribution(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'repo'
            app = root / 'du_an_xep_thoi_khoa_bieu'
            data = Path(temporary) / 'data-collected'
            app.mkdir(parents=True)
            (data / '08-cbctt-2026' / 'instances').mkdir(parents=True)
            (data / '08-cbctt-2026/source.json').write_text('{}', encoding='utf-8')
            (data / 'classify-explain.md').write_text('# Data classification', encoding='utf-8')
            (root / 'README.md').write_text('[classification](../data-collected/classify-explain.md)', encoding='utf-8')
            (app / 'README.md').write_text('[sample](../../data-collected/08-cbctt-2026/source.json) '
                                          '[classification](../../data-collected/classify-explain.md)', encoding='utf-8')
            files = collect_sources(root)
            self.assertIn('data-collected/classify-explain.md', files)
            self.assertIn(b'../data-collected/08-cbctt-2026/source.json', files['du_an_xep_thoi_khoa_bieu/README.md'])
            self.assertNotIn(b'../../data-collected/', files['du_an_xep_thoi_khoa_bieu/README.md'])
            self.assertEqual(audit_document_references(files)['unresolved'], [])

    def test_document_links_resolve_only_against_selected_members(self):
        files = {'README.md': b'[product](app/README.md) [course](../Documents/course.pdf)',
                 'app/README.md': b'[root](../README.md) [missing](missing.pdf)',
                 'Documents/course.pdf.txt': b'not the linked PDF'}
        report = audit_document_references(files)
        self.assertEqual({r['target'] for r in report['unresolved']}, {'../Documents/course.pdf', 'missing.pdf'})
        self.assertTrue(all(r['bundled'] for r in report['local_references'] if r['target'] in ('app/README.md', '../README.md')))

    def test_separate_distribution_links_are_reported_not_counted_as_bundled(self):
        report = audit_document_references({'README.md': b'[cmp](algorithm-comparison/README.md) [x](algorithm-comparisonX.md)'})
        self.assertEqual([r['target'] for r in report['separate_distribution_links']], ['algorithm-comparison/README.md'])
        self.assertFalse(report['separate_distribution_links'][0]['bundled'])
        self.assertEqual([r['target'] for r in report['unresolved']], ['algorithm-comparisonX.md'])

    def test_verifier_has_no_streamlit_skip_and_runs_the_product(self):
        import build_submission
        source = Path(build_submission.__file__).read_text(encoding='utf-8')
        self.assertNotIn('ui_skipped', source)
        self.assertNotIn('streamlit not installed', source)
        self.assertIn("not report['document_links']['pdf_scan_errors']", source)
        for marker in ('NO_STREAMLIT_PROBE', 'LAUNCH_PROBE', "'ci'", "'typecheck'", "'test'", "'build'"):
            self.assertIn(marker, source)
    def fixture(self, root):
        files = {'README.md': 'Vietnamese: Thời khóa biểu\n',
                 'coordination/DEMO.md': 'Demo instructions',
                 'du_an_xep_thoi_khoa_bieu/run_app.py': 'print("example")\n',
                 'du_an_xep_thoi_khoa_bieu/data/demo/config.json': '{}',
                 'du_an_xep_thoi_khoa_bieu/tests/test_example.py': 'pass',
                 'du_an_xep_thoi_khoa_bieu/results/measurements.csv': 'seed,status\n1,FEASIBLE\n',
                 '.git/config': 'private git config',
                 'du_an_xep_thoi_khoa_bieu/.venv/lib/cache.py': 'venv',
                 'du_an_xep_thoi_khoa_bieu/.env': 'TOKEN=hidden',
                 'du_an_xep_thoi_khoa_bieu/secrets.json': '{"secret":"hidden"}',
                 'du_an_xep_thoi_khoa_bieu/credentials.txt': 'hidden',
                 'du_an_xep_thoi_khoa_bieu/__pycache__/cache.py': 'cache',
                 'du_an_xep_thoi_khoa_bieu/results/submission_build/old.md': 'previous build'}
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')

    def test_reproducible_archive_excludes_private_runtime_and_prior_build_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'repo'
            self.fixture(root)
            first, second = Path(temporary) / 'first.zip', Path(temporary) / 'second.zip'
            manifest = build_archive(root, first)
            # Host timestamps cannot affect bytes of the deterministic archive.
            (root / 'README.md').touch()
            build_archive(root, second)
            self.assertEqual(hashlib.sha256(first.read_bytes()).digest(), hashlib.sha256(second.read_bytes()).digest())
            self.assertEqual(set(manifest['files']), {'README.md', 'coordination/DEMO.md',
                'du_an_xep_thoi_khoa_bieu/run_app.py', 'du_an_xep_thoi_khoa_bieu/data/demo/config.json',
                'du_an_xep_thoi_khoa_bieu/tests/test_example.py', 'du_an_xep_thoi_khoa_bieu/results/measurements.csv'})
            extracted = extract_verified(first, Path(temporary) / 'extracted')
            self.assertEqual((extracted / 'README.md').read_text(encoding='utf-8'), 'Vietnamese: Thời khóa biểu\n')

    def test_private_notes_coordination_and_retired_streamlit_config_stay_out(self):
        allowed = {'du_an_xep_thoi_khoa_bieu/content/input.vi.toml': '"app.title" = "x"\n',
                   'du_an_xep_thoi_khoa_bieu/content/results.vi.toml': '"outcome.x" = "y"\n',
                   'docs/ARCHITECTURE.md': 'public ARCHITECTURE', 'docs/BENCHMARK-LNS.md': 'public BENCHMARK'}
        canaries = {'private/INTERNAL-TECHNICAL-NOTES.md': 'CANARY private',
                    'du_an_xep_thoi_khoa_bieu/private/notes.md': 'CANARY nested private',
                    'docs/INTERNAL-TECHNICAL-NOTES.md': 'CANARY notes',
                    'coordination/website-redesign/STATUS.md': 'CANARY coordination',
                    'coordination/navigation-redesign/CONTRACTS.md': 'CANARY navigation coordination',
                    'coordination/navigation-redesign/evidence/notes.md': 'CANARY navigation evidence',
                    'coordination/react-fastapi-migration/STATUS.md': 'CANARY migration coordination',
                    'docs/history/streamlit-UX-REDESIGN.md': 'CANARY history',
                    'docs/content/RESULTS-CONTENT.md': 'CANARY content brief',
                    'docs/OTHER.md': 'CANARY unlisted doc',
                    'docs/UI-VALIDATION.md': 'CANARY retired doc',
                    'algorithm-comparison/README.md': 'CANARY separate distribution',
                    'du_an_xep_thoi_khoa_bieu/.streamlit/config.toml': '[server]\nCANARY = true\n',
                    'du_an_xep_thoi_khoa_bieu/.streamlit/secrets.toml': 'CANARY = "value"',
                    'du_an_xep_thoi_khoa_bieu/.streamlit/credentials.toml': 'CANARY',
                    'du_an_xep_thoi_khoa_bieu/content/draft.toml': 'CANARY',
                    'du_an_xep_thoi_khoa_bieu/other.toml': 'CANARY'}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'repo'
            self.fixture(root)
            for name, text in {**allowed, **canaries}.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding='utf-8')
            output = Path(temporary) / 'out.zip'
            manifest = build_archive(root, output)
            self.assertTrue(set(allowed) <= set(manifest['files']))
            self.assertFalse(set(canaries) & set(manifest['files']))
            with zipfile.ZipFile(output) as archive:
                self.assertFalse(any(b'CANARY' in archive.read(n) for n in archive.namelist()))

    def test_tampered_content_fails_source_hash_verification(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'repo'
            self.fixture(root)
            original, modified = Path(temporary) / 'original.zip', Path(temporary) / 'modified.zip'
            build_archive(root, original)
            with zipfile.ZipFile(original) as source, zipfile.ZipFile(modified, 'w') as target:
                for name in source.namelist():
                    content = b'tampered' if name == f'{ARCHIVE_ROOT}/README.md' else source.read(name)
                    target.writestr(name, content)
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                extract_verified(modified, Path(temporary) / 'extract')

    def test_path_traversal_is_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as temporary:
            archive = Path(temporary) / 'unsafe.zip'
            with zipfile.ZipFile(archive, 'w') as stream:
                stream.writestr(f'{ARCHIVE_ROOT}/../../outside.txt', 'bad')
            with self.assertRaisesRegex(ValueError, 'Unsafe archive path'):
                extract_verified(archive, Path(temporary) / 'extract')
            self.assertFalse((Path(temporary) / 'outside.txt').exists())

    def test_private_key_candidate_blocks_build(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'repo'
            self.fixture(root)
            (root / 'du_an_xep_thoi_khoa_bieu' / 'key.txt').write_text('-----BEGIN PRIVATE KEY-----')
            with self.assertRaisesRegex(ValueError, 'Private key marker'):
                build_archive(root, Path(temporary) / 'blocked.zip')

    def test_builder_source_literals_do_not_trigger_private_key_filter(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'repo'
            self.fixture(root)
            source = Path(__file__).resolve().parents[1] / 'build_submission.py'
            (root / 'du_an_xep_thoi_khoa_bieu' / 'build_submission.py').write_bytes(source.read_bytes())
            manifest = build_archive(root, Path(temporary) / 'tool.zip')
            self.assertIn('du_an_xep_thoi_khoa_bieu/build_submission.py', manifest['files'])

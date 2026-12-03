"""Batch failure isolation checks; fixtures do not certify Vitis AI or KV260."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('week4', Path(__file__).resolve().parents[1] / 'build_and_audit_models.py')
week4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(week4)


class BatchTests(unittest.TestCase):
    def test_package_a_batch_uses_train_calibration_for_every_split(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)

            def stage(command, log):
                log.touch()
                if log.stem in ('calib', 'test'):
                    args = dict(zip(command[3::2], command[4::2]))
                    self.assertEqual(args['--profile'], 'package-a')
                    self.assertEqual(args['--calib-data-split'], 'train')
                    self.assertEqual(args['--calib-samples'], '1000')
                    self.assertEqual(args['--calib_data'], out / 'calibration' / f'z_{log.parent.name}.npy')
                return 0

            result = {'classification': 'FIXTURE_NOT_A_MODEL', 'sha256': 'fixture'}
            with patch.object(week4, 'run_stage', side_effect=stage) as stages, \
                    patch.object(week4, 'inspect_model', return_value=result):
                week4.build_all(out, out, Path('fixture_arch'), None, 'package-a')
                self.assertEqual(stages.call_count, 30)

    def test_package_a_checks_pinned_manifest_and_every_file(self):
        with tempfile.TemporaryDirectory() as d:
            package = Path(d)
            golden = package / 'golden.npy'
            golden.write_bytes(b'golden fixture')
            manifest = package / 'manifest.json'
            manifest.write_text(json.dumps({'files': [
                {'path': golden.name, 'sha256': week4.sha(golden), 'file_size_bytes': golden.stat().st_size},
            ]}))
            with patch.object(week4, 'PACKAGE_A_MANIFEST_SHA', week4.sha(manifest)):
                self.assertEqual(week4.authenticate_package_a(package)['files'], 1)
                golden.write_bytes(b'broken fixture')
                with self.assertRaisesRegex(ValueError, 'file differs'):
                    week4.authenticate_package_a(package)
                golden.unlink()
                with self.assertRaisesRegex(ValueError, 'inventory differs'):
                    week4.authenticate_package_a(package)
                manifest.write_text('{}')
                with self.assertRaisesRegex(ValueError, 'manifest SHA-256'):
                    week4.authenticate_package_a(package)

    def test_failed_split_does_not_stop_next_split_or_compile_failed_split(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            calls = []

            def stage(command, log):
                calls.append(str(log.relative_to(out)))
                code = 7 if log.parent.name == 's2' and log.name == 'calib.log' else 0
                log.write_text('FIXTURE EXIT_CODE=%s\n' % code)
                return code

            result = {'classification': 'FIXTURE_NOT_A_MODEL', 'sha256': 'fixture'}
            with patch.object(week4, 'run_stage', side_effect=stage), \
                    patch.object(week4, 'inspect_model', return_value=result):
                rows = week4.build_all(out, Path('fixture_package'), Path('fixture_arch'), None)
            self.assertEqual(len(rows), 10)
            self.assertEqual(rows[2]['status'], 'FAIL')
            self.assertEqual(rows[2]['failed_stage'], 'calib')
            self.assertEqual(rows[3]['status'], 'PASS_HOST_ONLY')
            self.assertNotIn('logs/s2/compile.log', calls)
            self.assertIn('logs/s9/compile.log', calls)
            self.assertIn('PASS_HOST_ONLY=9 FAIL=1 TOTAL=10', (out / 'summary.txt').read_text())
            self.assertEqual(rows[2]['stages'][0]['exit_code'], 7)

    def test_missing_executable_is_logged_as_failure(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / 'missing.log'
            self.assertEqual(week4.run_stage(['/asi_nonexistent_executable'], log), 127)
            self.assertIn('EXIT_CODE=127', log.read_text())


if __name__ == '__main__':
    unittest.main()

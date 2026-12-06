import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('deploy', ROOT / 'scripts/deploy.py')
assert spec is not None and spec.loader is not None
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.target = json.loads((ROOT / 'roblox-target.json').read_text())
        self.place = {'path': 'universes/10781843820/places/87572859567710', 'root': True}
        self.universe = {'visibility': 'PRIVATE', 'user': 'users/3887472013', 'rootPlace': self.place['path']}

    def test_target_is_exact(self):
        d.validate_target(self.target, self.universe, self.place)
        for key, value in [('visibility', 'PUBLIC'), ('user', 'users/1'), ('rootPlace', 'other')]:
            universe = dict(self.universe, **{key: value})
            with self.assertRaises(d.RobloxError):
                d.validate_target(self.target, universe, self.place)
        with self.assertRaises(d.RobloxError):
            d.validate_target(self.target, self.universe, dict(self.place, root=False))

    def test_reject_non_place(self):
        for data in [b'', b'{}', b'<html>error</html>', b'PK\x03\x04']:
            with self.assertRaises(d.RobloxError):
                d.validate_place(data)
        self.assertEqual(d.validate_place(b'<roblox!fixture'), 'application/octet-stream')
        self.assertEqual(d.validate_place(b'<roblox version="4">'), 'application/xml')

    def test_reject_untrusted_cdn(self):
        for url in ['http://rbxcdn.com/a', 'https://evil.com/a', 'https://rbxcdn.com.evil.com/a', 'https://user:pass@rbxcdn.com/a']:
            with self.assertRaises(d.RobloxError):
                d.download_place(url)

    def test_gzip_cdn_download(self):
        import gzip
        import io
        from unittest.mock import MagicMock
        original = b'<roblox!fixture-content'
        for body in [original, gzip.compress(original)]:
            opener = MagicMock()
            opener.open.return_value = io.BytesIO(body)
            with patch.object(d.urllib.request, 'build_opener', return_value=opener):
                self.assertEqual(d.download_place('https://example.rbxcdn.com/place'), original)

    def test_corrupt_gzip_rejected(self):
        import io
        from unittest.mock import MagicMock
        opener = MagicMock()
        opener.open.return_value = io.BytesIO(b'\x1f\x8bbroken')
        with patch.object(d.urllib.request, 'build_opener', return_value=opener):
            with self.assertRaises((OSError, EOFError)):
                d.download_place('https://example.rbxcdn.com/place')

    def test_backup_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'original.rbxl'
            d.durable_write(path, b'original')
            with self.assertRaises(FileExistsError):
                d.durable_write(path, b'replacement')
            self.assertEqual(path.read_bytes(), b'original')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_scope_failure_never_uploads(self):
        calls = []
        def request(path, key, *args):
            calls.append((path, args))
            if 'asset-delivery' in path:
                raise d.RobloxError('HTTP 403')
            if path == '/assets/v1/assets/87572859567710':
                return {'assetId': '87572859567710', 'assetType': 'Place', 'revisionId': '1', 'isPublished': False}
            return self.place if '/places/' in path else self.universe
        with tempfile.TemporaryDirectory() as tmp, patch.object(d, 'request_json', side_effect=request):
            with self.assertRaises(d.RobloxError):
                d.deploy('fixture-only', Path(tmp))
        self.assertEqual(len(calls), 4)
        self.assertTrue(all(not args for _, args in calls))

    def test_saved_upload_is_identical_and_backed_up(self):
        original = b'<roblox!fixture-only-not-a-real-world'
        calls = []
        def request(path, key, *args):
            calls.append((path, args))
            if args:
                self.assertEqual(args[0], 'PATCH')
                self.assertIn(original, args[1])
                self.assertIn(b'"published": false', args[1])
                self.assertTrue(list(Path(tmp).glob('*.rbxl')))
                self.assertEqual(next(Path(tmp).glob('*.rbxl')).read_bytes(), original)
                return {'path': 'operations/test-operation'}
            if path.startswith('/assets/v1/operations/'):
                return {'done': True, 'response': {'revisionId': '2', 'isPublished': False}}
            if 'asset-delivery' in path:
                return {'location': 'https://example.rbxcdn.com/fixture'}
            if path == '/assets/v1/assets/87572859567710':
                return {'assetId': '87572859567710', 'assetType': 'Place', 'revisionId': '1', 'isPublished': False}
            return self.place if '/places/' in path else self.universe
        with tempfile.TemporaryDirectory() as tmp, patch.object(d, 'request_json', side_effect=request), patch.object(d, 'download_place', return_value=original):
            result = d.deploy('fixture-only', Path(tmp))
        self.assertEqual(result['response']['revisionId'], '2')
        self.assertEqual(sum(bool(args) for _, args in calls), 1)

    def test_race_stops_upload(self):
        def request(path, key, *args):
            self.assertFalse(args, 'must not upload after content changed')
            if 'asset-delivery' in path:
                return {'location': 'https://example.rbxcdn.com/fixture'}
            if path == '/assets/v1/assets/87572859567710':
                return {'assetId': '87572859567710', 'assetType': 'Place', 'revisionId': '1', 'isPublished': False}
            return self.place if '/places/' in path else self.universe
        with tempfile.TemporaryDirectory() as tmp, patch.object(d, 'request_json', side_effect=request), patch.object(d, 'download_place', side_effect=[b'<roblox!old', b'<roblox!new']):
            with self.assertRaisesRegex(d.RobloxError, 'changed during backup'):
                d.deploy('fixture-only', Path(tmp))

    def test_latest_revision_change_stops_upload(self):
        revision_reads = []
        def request(path, key, *args):
            self.assertFalse(args, 'must not upload after revision changed')
            if 'asset-delivery' in path:
                self.assertTrue(path.endswith('/version/1'))
                return {'location': 'https://example.rbxcdn.com/fixture'}
            if path == '/assets/v1/assets/87572859567710':
                revision_reads.append(1)
                return {'assetId': '87572859567710', 'assetType': 'Place',
                        'revisionId': str(len(revision_reads)), 'isPublished': False}
            return self.place if '/places/' in path else self.universe
        with tempfile.TemporaryDirectory() as tmp, patch.object(d, 'request_json', side_effect=request), patch.object(d, 'download_place', return_value=b'<roblox!original'):
            with self.assertRaisesRegex(d.RobloxError, 'Latest revision changed'):
                d.deploy('fixture-only', Path(tmp))

    def test_backup_failure_stops_upload(self):
        def request(path, key, *args):
            self.assertFalse(args, 'must not upload if backup could not be saved')
            if 'asset-delivery' in path:
                return {'location': 'https://example.rbxcdn.com/fixture'}
            if path == '/assets/v1/assets/87572859567710':
                return {'assetId': '87572859567710', 'assetType': 'Place', 'revisionId': '1'}
            return self.place if '/places/' in path else self.universe
        with tempfile.TemporaryDirectory() as tmp, patch.object(d, 'request_json', side_effect=request), patch.object(d, 'download_place', return_value=b'<roblox!original'), patch.object(d, 'durable_write', side_effect=OSError('fixture disk full')):
            with self.assertRaises(OSError):
                d.deploy('fixture-only', Path(tmp))

    def test_project_is_model_not_world(self):
        project = json.loads((ROOT / 'default.project.json').read_text())
        self.assertEqual(project['tree']['$className'], 'Folder')
        self.assertNotIn('Workspace', project['tree'])


if __name__ == '__main__':
    unittest.main()

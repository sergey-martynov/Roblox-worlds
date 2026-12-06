"""Offline source/XML checks and fake-backed deployment safety (no API calls)."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from scripts import check_world as c
from scripts import deploy_world as w

ROOT = Path(__file__).resolve().parents[1]


def element(node, expression):
    found = node.find(expression)
    assert found is not None, expression
    return found


def fixture(source_root):
    sources = {
        'shared/Config.luau': 'return {Title = "Lanternroot Hollow"}\n',
        'server/Main.server.luau': 'local world = Instance.new("Folder")\nworld.Name = "Lanternroot"\n',
        'client/Main.client.luau': 'local ui = Instance.new("ScreenGui")\nui.Name = "LanternrootUI"\n',
    }
    for name, source in sources.items():
        path = source_root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
    root = ET.Element('roblox', version='4')
    nodes = {}

    def instance(path, cls):
        if path in nodes:
            return nodes[path]
        parent = root if len(path) == 1 else instance(path[:-1], 'Folder')
        item = ET.SubElement(parent, 'Item', {'class': cls})
        props = ET.SubElement(item, 'Properties')
        ET.SubElement(props, 'string', name='Name').text = path[-1]
        nodes[path] = item
        return item

    for path, cls in c.REQUIRED.items():
        instance(path, cls)
    for path, (cls, source) in c.expected_scripts(source_root).items():
        item = instance(path, cls)
        ET.SubElement(element(item, 'Properties'), 'ProtectedString', name='Source').text = source
    return root


class WorldValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.sources = Path(self.temp.name) / 'sources'
        self.xml = fixture(self.sources)

    def check(self):
        return c.validate_world(ET.tostring(self.xml), self.sources)

    def test_valid_full_place_fixture(self):
        result = self.check()
        self.assertEqual(result['scripts'], 3)
        self.assertFalse(result['runtime_tested'])
        self.assertIsNone(self.xml.find(".//Item[@class='SpawnLocation']"))  # runtime spawn is allowed

    def test_reject_model_not_full_place(self):
        with self.assertRaises(c.WorldError):
            c.validate_world(b'<roblox version="4"><Item class="Folder"><Properties><string name="Name">Model</string></Properties></Item></roblox>', self.sources)

    def test_wrong_service_class(self):
        element(self.xml, ".//Item[@class='Terrain']").set('class', 'Folder')
        with self.assertRaisesRegex(c.WorldError, 'Missing/wrong service'):
            self.check()

    def test_missing_duplicate_and_extra_scripts(self):
        server = element(self.xml, ".//Item[@class='Script']")
        parent = next(node for node in self.xml.iter() if server in list(node))
        parent.remove(server)
        with self.assertRaisesRegex(c.WorldError, 'mismatch'):
            self.check()
        parent.append(server)
        parent.append(ET.fromstring(ET.tostring(server)))
        with self.assertRaisesRegex(c.WorldError, 'Duplicate'):
            self.check()
        element(parent[-1], "Properties/string[@name='Name']").text = 'Unexpected'
        with self.assertRaisesRegex(c.WorldError, 'mismatch'):
            self.check()

    def test_source_must_match_exactly(self):
        element(self.xml, './/ProtectedString').text = 'return {}'
        with self.assertRaisesRegex(c.WorldError, 'mismatch'):
            self.check()

    def test_empty_source_rejected(self):
        element(self.xml, './/ProtectedString').text = ''
        with self.assertRaisesRegex(c.WorldError, 'Empty'):
            self.check()

    def test_unsafe_sources_rejected_even_when_source_matches(self):
        for source in ['loadstring("x")()', 'getfenv()', 'require(123)', 'require("asset")',
                       'require(assetFromNetwork)', 'game:HttpGet("url")', 'local id = "rbxassetid://1"']:
            with self.subTest(source=source), self.assertRaises(c.WorldError):
                c.check_source(source)
        c.check_source('return require(script.Parent.Config)')
        c.check_source('return require(Shared:WaitForChild("Config"))')

    def test_xml_entities_and_malformed_rejected(self):
        for data in [b'not XML', b'<!DOCTYPE roblox><roblox version="4"/>', b'<roblox version="3"/>']:
            with self.assertRaises(c.WorldError):
                c.validate_world(data, self.sources)

    def test_external_content_rejected(self):
        props = element(self.xml, './/Properties')
        content = ET.SubElement(props, 'Content', name='Texture')
        ET.SubElement(content, 'url').text = 'rbxassetid://123'
        with self.assertRaisesRegex(c.WorldError, 'External Content'):
            self.check()

    def test_rojo_build_positive_fixture(self):
        project = json.loads((ROOT / 'world.project.json').read_text())
        tree = project['tree']
        tree['ReplicatedStorage']['LanternrootShared']['$path'] = str(self.sources / 'shared')
        tree['ServerScriptService']['LanternrootServer']['$path'] = str(self.sources / 'server')
        tree['StarterPlayer']['StarterPlayerScripts']['LanternrootClient']['$path'] = str(self.sources / 'client')
        project_path = Path(self.temp.name) / 'world.project.json'
        project_path.write_text(json.dumps(project))
        artifact = Path(self.temp.name) / 'fixture.rbxlx'
        subprocess.run([str(ROOT / '.tools/rojo'), 'build', str(project_path),
                        '--output', str(artifact)], cwd=ROOT, check=True, capture_output=True)
        self.assertEqual(c.validate_world(artifact.read_bytes(), self.sources)['scripts'], 3)

    def test_rojo_build_when_worker_sources_ready(self):
        if not all((ROOT / 'src/world' / name).is_file() for name in
                   ['server/Main.server.luau', 'client/Main.client.luau']):
            self.skipTest('Runtime worker entrypoints not yet present')
        artifact = Path(self.temp.name) / 'LanternrootHollow.rbxlx'
        subprocess.run([str(ROOT / '.tools/rojo'), 'build', str(ROOT / 'world.project.json'),
                        '--output', str(artifact)], cwd=ROOT, check=True, capture_output=True)
        result = c.validate_world(artifact.read_bytes())
        self.assertGreaterEqual(result['scripts'], 3)


class WorldDeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / 'backups'
        self.sources = Path(self.temp.name) / 'sources'
        self.data = ET.tostring(fixture(self.sources))
        self.artifact = Path(self.temp.name) / 'world.rbxlx'
        self.artifact.write_bytes(self.data)
        self.original = b'<roblox!exact-latest-private-original'
        self.target = json.loads((ROOT / 'roblox-target.json').read_text())
        self.u, self.p = self.target['universe_id'], self.target['place_id']
        self.place = {'path': 'universes/{}/places/{}'.format(self.u, self.p), 'root': True}
        self.universe = {'visibility': 'PRIVATE', 'user': 'users/' + self.target['owner_user_id'], 'rootPlace': self.place['path']}
        self.calls = []
        self.asset_reads = 0
        self.universe_reads = 0
        self.changed_revision = False
        self.changed_visibility = False
        self.changed_owner = False
        self.uncertain = False
        self.published = False
        self.validator = patch.object(w, 'validate_world', side_effect=lambda data: c.validate_world(data, self.sources))
        self.validator.start()
        self.addCleanup(self.validator.stop)

    def request(self, path, key, *args):
        self.calls.append((path, args))
        if args:
            self.assertEqual(args[0], 'PATCH')
            self.assertIn(self.data, args[1])
            self.assertIn(b'"published": ' + (b'true' if self.published else b'false'), args[1])
            self.assertNotIn(self.original, args[1])
            backups = list(self.directory.glob('*.rbxl'))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(), self.original)
            self.assertEqual(backups[0].stat().st_mode & 0o777, 0o600)
            self.assertTrue(list(self.directory.glob('intent-*.json')))
            if self.uncertain:
                raise OSError('fixture lost response')
            return {'path': 'operations/world-test'}
        if path.startswith('/assets/v1/operations/'):
            return {'done': True, 'response': {'revisionId': '8', 'isPublished': self.published}}
        if 'asset-delivery' in path:
            self.assertTrue(path.endswith('/version/7'))
            return {'location': 'https://example.rbxcdn.com/private'}
        if path.startswith('/assets/v1/assets/'):
            self.asset_reads += 1
            revision = '9' if self.changed_revision and self.asset_reads > 1 else '7'
            return {'assetId': self.p, 'assetType': 'Place', 'revisionId': revision, 'isPublished': False}
        if '/places/' in path:
            return self.place
        self.universe_reads += 1
        universe = dict(self.universe)
        if self.universe_reads > 1:
            if self.changed_visibility:
                universe['visibility'] = 'PUBLIC'
            if self.changed_owner:
                universe['user'] = 'users/1'
        return universe

    def run_deploy(self, **overrides):
        options = dict(confirm_universe=self.u, confirm_place=self.p, confirm_replace=True)
        options.update(overrides)
        with patch.object(w.safe, 'request_json', side_effect=self.request), \
                patch.object(w.safe, 'download_place', return_value=self.original):
            return w.deploy_world('fixture-not-a-key', self.artifact, self.directory, **options)

    def assert_no_mutation(self):
        self.assertFalse(any(args for _, args in self.calls))

    def test_saved_replaces_once_and_records_results(self):
        self.assertEqual(self.run_deploy()['response']['revisionId'], '8')
        self.assertEqual(sum(bool(args) for _, args in self.calls), 1)
        self.assertTrue(list(self.directory.glob('operation-*.json')))
        self.assertTrue(list(self.directory.glob('result-*.json')))

    def test_published_requires_separate_confirmation(self):
        with self.assertRaisesRegex(w.safe.RobloxError, 'confirm-published'):
            self.run_deploy(version_type='Published')
        self.assert_no_mutation()
        self.assertEqual(self.calls, [])
        self.published = True
        self.assertTrue(self.run_deploy(version_type='Published', confirm_published=True)['response']['isPublished'])

    def test_exact_replacement_confirmation_before_api(self):
        for options in [dict(confirm_replace=False), dict(confirm_universe='1'), dict(confirm_place='1')]:
            with self.assertRaises(w.safe.RobloxError):
                self.run_deploy(**options)
        self.assertEqual(self.calls, [])

    def test_invalid_artifact_before_api(self):
        self.artifact.write_bytes(b'<roblox version="4"/>')
        with self.assertRaises(c.WorldError):
            self.run_deploy()
        self.assertEqual(self.calls, [])

    def test_revision_visibility_owner_races_stop_upload(self):
        for flag in ['changed_revision', 'changed_visibility', 'changed_owner']:
            with self.subTest(flag=flag):
                self.asset_reads = self.universe_reads = 0
                setattr(self, flag, True)
                with self.assertRaises(w.safe.RobloxError):
                    self.run_deploy()
                setattr(self, flag, False)
        self.assert_no_mutation()

    def test_content_race_stops_upload(self):
        with patch.object(w.safe, 'request_json', side_effect=self.request), \
                patch.object(w.safe, 'download_place', side_effect=[self.original, b'<roblox!changed']):
            with self.assertRaisesRegex(w.safe.RobloxError, 'changed during backup'):
                w.deploy_world('fixture', self.artifact, self.directory, confirm_replace=True,
                               confirm_universe=self.u, confirm_place=self.p)
        self.assert_no_mutation()

    def test_backup_failure_stops_upload(self):
        with patch.object(w.safe, 'durable_write', side_effect=OSError('fixture disk full')):
            with self.assertRaises(OSError):
                self.run_deploy()
        self.assert_no_mutation()

    def test_uncertain_upload_never_retried(self):
        self.uncertain = True
        with self.assertRaisesRegex(w.safe.RobloxError, 'uncertain'):
            self.run_deploy()
        self.assertEqual(sum(bool(args) for _, args in self.calls), 1)
        self.assertTrue(list(self.directory.glob('intent-*.json')))
        self.assertFalse(list(self.directory.glob('operation-*.json')))


if __name__ == '__main__':
    unittest.main()

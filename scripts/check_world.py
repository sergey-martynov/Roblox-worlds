"""Offline structural/source checks, NOT a Roblox engine/runtime test."""
import argparse
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ARTIFACT = ROOT / 'build/LanternrootHollow.rbxlx'
MAPPINGS = {
    'shared': ('ReplicatedStorage', 'LanternrootShared'),
    'server': ('ServerScriptService', 'LanternrootServer'),
    'client': ('StarterPlayer', 'StarterPlayerScripts', 'LanternrootClient'),
}
SCRIPT_CLASSES = {'Script', 'LocalScript', 'ModuleScript'}
REQUIRED = {
    ('Workspace',): 'Workspace', ('Workspace', 'Terrain'): 'Terrain',
    ('Lighting',): 'Lighting', ('ReplicatedStorage',): 'ReplicatedStorage',
    ('ServerScriptService',): 'ServerScriptService', ('StarterPlayer',): 'StarterPlayer',
    ('StarterPlayer', 'StarterPlayerScripts'): 'StarterPlayerScripts',
}


class WorldError(ValueError):
    pass


def expected_scripts(source_root):
    """Rojo's ordinary .luau/.lua script naming; no generated/synthetic sources."""
    expected = {}
    for directory, prefix in MAPPINGS.items():
        base = source_root / directory
        if not base.is_dir():
            raise WorldError('Missing source directory: ' + str(base))
        for file in sorted(base.rglob('*')):
            if any(part in ('.validation', 'node_modules', '__pycache__') for part in file.relative_to(base).parts):
                continue
            if file.suffix not in ('.lua', '.luau'):
                continue
            name = file.stem
            cls = 'ModuleScript'
            for suffix, kind in [('.server', 'Script'), ('.client', 'LocalScript')]:
                if name.endswith(suffix):
                    name, cls = name[:-len(suffix)], kind
                    break
            relative = file.relative_to(base)
            path = prefix + relative.parts[:-1] + (name,)
            if name == 'init':
                path = path[:-1]
            if path in expected:
                raise WorldError('Duplicate script path: ' + '/'.join(path))
            expected[path] = (cls, file.read_text(encoding='utf-8').replace('\r\n', '\n'))
    for directory, kind in [('server', 'Script'), ('client', 'LocalScript')]:
        if MAPPINGS[directory] + ('Main',) not in expected or expected[MAPPINGS[directory] + ('Main',)][0] != kind:
            raise WorldError('Missing runtime Main entrypoint: ' + directory)
    if not any(path[:2] == MAPPINGS['shared'] for path in expected):
        raise WorldError('No shared modules')
    return expected


def check_source(source):
    if not source.strip():
        raise WorldError('Empty script source')
    # Conservative source gate, including comments/strings. This is not a Luau sandbox.
    if re.search(r'\b(loadstring|getfenv|setfenv|HttpGet|HttpGetAsync|GetObjects|InsertService|LoadAsset|RequestAsync|GetAsync|PostAsync)\b', source, re.I):
        raise WorldError('Forbidden dynamic code/network/asset API')
    if re.search(r'(rbxassetid://|rbxasset://|https?://|www\.roblox\.com)', source, re.I):
        raise WorldError('External asset or URL reference')
    # Only local hierarchy expressions: literals, IDs, computed/global expressions fail.
    # Exact artifact/source equality below is the primary reviewed-source boundary.
    for match in re.finditer(r'\brequire\s*\(', source):
        tail = source[match.end():]
        if not re.match(r'\s*(?:script|Shared|shared|ReplicatedStorage|sharedFolder|SharedFolder)\s*(?:\.|:)', tail):
            raise WorldError('Untrusted require expression')


def validate_world(data, source_root=ROOT / 'src/world'):
    if len(data) > 150_000_000:
        raise WorldError('World exceeds 150 MB limit')
    if re.search(br'<!\s*(DOCTYPE|ENTITY)', data, re.I):
        raise WorldError('XML declarations/entities are not allowed')
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise WorldError('Invalid world XML') from exc
    if root.tag != 'roblox' or root.get('version') != '4':
        raise WorldError('Expected Roblox XML version 4')
    expected = expected_scripts(Path(source_root))
    classes, scripts = {}, {}

    def visit(item, prefix):
        name = item.find("Properties/string[@name='Name']")
        if name is None or not name.text:
            raise WorldError('Instance without a Name')
        path = prefix + (name.text,)
        if path in classes:
            raise WorldError('Duplicate instance path: ' + '/'.join(path))
        cls = item.get('class')
        classes[path] = cls
        if cls in SCRIPT_CLASSES:
            sources = item.findall("Properties/*[@name='Source']")
            if len(sources) != 1 or sources[0].tag not in ('string', 'ProtectedString'):
                raise WorldError('Missing/ambiguous script Source')
            text = sources[0].text or ''
            check_source(text)
            scripts[path] = (cls, text.replace('\r\n', '\n'))
        for value in item.findall('Properties/Content'):
            if value.findtext('url', '').strip():
                raise WorldError('External Content asset reference')
        for value in item.findall('Properties/*'):
            if value.get('name') != 'Source' and re.search(
                    r'(rbxassetid://|rbxasset://|https?://)', ''.join(value.itertext()), re.I):
                raise WorldError('External property asset or URL reference')
        for child in item.findall('Item'):
            visit(child, path)

    # Rojo serializes DataModel as the XML document, not an Item class=DataModel.
    for item in root.findall('Item'):
        visit(item, ())
    for path, cls in REQUIRED.items():
        if classes.get(path) != cls:
            raise WorldError('Missing/wrong service: ' + '/'.join(path))
    for prefix in MAPPINGS.values():
        if prefix not in classes:
            raise WorldError('Missing script container: ' + '/'.join(prefix))
    if scripts != expected:
        missing = sorted('/'.join(p) for p in expected.keys() - scripts.keys())
        extra = sorted('/'.join(p) for p in scripts.keys() - expected.keys())
        changed = sorted('/'.join(p) for p in scripts.keys() & expected.keys() if scripts[p] != expected[p])
        raise WorldError('Script/source mismatch; missing={}, extra={}, changed={}'.format(missing, extra, changed))
    return {'instances': len(classes), 'scripts': len(scripts), 'runtime_tested': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifact', type=Path, nargs='?', default=DEFAULT_ARTIFACT)
    args = parser.parse_args()
    try:
        with args.artifact.open('rb') as stream:
            result = validate_world(stream.read(150_000_001))
    except (OSError, WorldError) as exc:
        parser.exit(1, 'World validation failed: ' + str(exc) + '\n')
    print('World XML/source validated: {} (not engine/runtime-tested)'.format(result))


if __name__ == '__main__':
    main()

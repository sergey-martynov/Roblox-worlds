"""Intentionally replace the confirmed PRIVATE root place with Lanternroot Hollow.

Saved is NOT Published. This module makes no requests until deploy_world() runs.
All network transport, origin checks, bounded gzip handling and durable file writes
are reused from deploy.py; its preservation-only deploy() is never called/changed.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import time
import urllib.error

try:
    from . import deploy as safe
    from .check_world import DEFAULT_ARTIFACT, WorldError, validate_world
except ImportError:  # Direct CLI execution.
    import deploy as safe
    from check_world import DEFAULT_ARTIFACT, WorldError, validate_world

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BACKUP_DIR = Path('/opt/data/roblox-backups')


def deploy_world(key, artifact=DEFAULT_ARTIFACT, directory=DEFAULT_BACKUP_DIR, *,
                 confirm_universe=None, confirm_place=None, confirm_replace=False,
                 version_type='Saved', confirm_published=False):
    target = json.loads((ROOT / 'roblox-target.json').read_text())
    u, p = target['universe_id'], target['place_id']
    if not confirm_replace or confirm_universe != u or confirm_place != p:
        raise safe.RobloxError('Full replacement requires --confirm-replace and exact --confirm-universe/--confirm-place')
    if version_type not in ('Saved', 'Published'):
        raise safe.RobloxError('Unsupported version type')
    if version_type == 'Published' and not confirm_published:
        raise safe.RobloxError('Published requires --confirm-published; Saved does not publish')
    if not key:
        raise safe.RobloxError('ROBLOX_KEY is required')
    with Path(artifact).open('rb') as stream:
        data = stream.read(150_000_001)
    validate_world(data)
    content_type = safe.validate_place(data)
    digest = hashlib.sha256(data).hexdigest()
    universe_path = '/cloud/v2/universes/' + u
    place_path = universe_path + '/places/' + p
    asset_path = '/assets/v1/assets/' + p

    def check_target():
        safe.validate_target(target, safe.request_json(universe_path, key),
                             safe.request_json(place_path, key))

    def current_asset():
        asset = safe.request_json(asset_path, key)
        revision = asset.get('revisionId', '')
        if (asset.get('assetId') != p or asset.get('assetType') != 'Place' or
                not isinstance(revision, str) or not re.fullmatch(r'[0-9]+', revision)):
            raise safe.RobloxError('Unexpected current asset revision or identity')
        return asset

    check_target()
    asset = current_asset()
    revision = asset['revisionId']
    delivery_path = '/asset-delivery-api/v1/assetId/' + p + '/version/' + revision
    original = safe.download_place(safe.request_json(delivery_path, key)['location'])
    original_type = safe.validate_place(original)
    original_digest = hashlib.sha256(original).hexdigest()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = directory / (p + '-' + stamp + '.rbxl' + ('x' if original_type == 'application/xml' else ''))
    safe.durable_write(backup, original)
    metadata = {
        'target': target, 'timestamp_utc': stamp, 'versionType': version_type,
        'original_revision': revision, 'original_isPublished': asset.get('isPublished'),
        'backup_file': backup.name, 'backup_sha256': original_digest, 'backup_bytes': len(original),
        'artifact_file': str(Path(artifact).resolve()), 'artifact_sha256': digest,
        'artifact_bytes': len(data), 'intentional_full_replacement': True,
    }

    def record(path, value):
        safe.durable_write(path, json.dumps(value, indent=2).encode())

    record(backup.with_suffix(backup.suffix + '.json'), metadata)
    print('Exact latest revision {} backed up: {} (SHA256 {})'.format(revision, backup, original_digest), flush=True)
    # Verify the pinned content again, then revision and private ownership immediately
    # before the single mutation. No conditional write API: a residual race remains.
    current = safe.download_place(safe.request_json(delivery_path, key)['location'])
    if hashlib.sha256(current).hexdigest() != original_digest:
        raise safe.RobloxError('Place changed during backup; refusing replacement')
    if current_asset()['revisionId'] != revision:
        raise safe.RobloxError('Latest revision changed during backup; refusing replacement')
    check_target()
    boundary = 'Lanternroot' + digest
    request = json.dumps({'assetId': int(p), 'assetType': 'Place', 'published': version_type == 'Published'})
    body = ('--' + boundary + '\r\nContent-Disposition: form-data; name="request"\r\n'
            'Content-Type: application/json\r\n\r\n' + request + '\r\n--' + boundary +
            '\r\nContent-Disposition: form-data; name="fileContent"; filename="LanternrootHollow.rbxlx"'
            '\r\nContent-Type: ' + content_type + '\r\n\r\n').encode() + data + ('\r\n--' + boundary + '--\r\n').encode()
    # Persist intent BEFORE the request, so even a lost response is recoverable evidence.
    record(directory / ('intent-' + stamp + '.json'), metadata)
    try:
        operation = safe.request_json(asset_path, key, 'PATCH', body,
                                      'multipart/form-data; boundary=' + boundary)
    except Exception as exc:
        raise safe.RobloxError('Upload outcome uncertain; inspect Dashboard and backup intent before any manual retry') from exc
    operation_path = operation.get('path', '')
    if not re.fullmatch(r'operations/[A-Za-z0-9_-]+', operation_path):
        raise safe.RobloxError('Unexpected upload response; inspect Dashboard before any retry')
    metadata['operation'] = operation_path
    record(directory / ('operation-' + stamp + '.json'), metadata)
    for _ in range(60):
        status = safe.request_json('/assets/v1/' + operation_path, key)
        if status.get('done'):
            record(directory / ('result-' + stamp + '.json'), status)
            if status.get('error'):
                raise safe.RobloxError('Operation failed; inspect private result JSON before retrying')
            result = status.get('response', {})
            if not result.get('revisionId') or result.get('isPublished', False) != (version_type == 'Published'):
                raise safe.RobloxError('Unexpected revision/publication state; inspect private result JSON')
            check_target()
            print(json.dumps({'versionType': version_type, 'revisionId': result['revisionId'],
                              'isPublished': result.get('isPublished', False), 'operation': operation_path,
                              'artifact_sha256': digest, 'backup_file': str(backup)}))
            return status
        time.sleep(5)
    raise safe.RobloxError('Polling timed out; inspect saved operation before any manual retry')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact', type=Path, default=DEFAULT_ARTIFACT)
    parser.add_argument('--backup-dir', type=Path, default=DEFAULT_BACKUP_DIR)
    parser.add_argument('--confirm-replace', action='store_true')
    parser.add_argument('--confirm-universe', required=True)
    parser.add_argument('--confirm-place', required=True)
    parser.add_argument('--version-type', choices=['Saved', 'Published'], default='Saved')
    parser.add_argument('--confirm-published', action='store_true')
    args = parser.parse_args()
    try:
        deploy_world(os.environ.get('ROBLOX_KEY', ''), args.artifact, args.backup_dir,
                     confirm_replace=args.confirm_replace, confirm_universe=args.confirm_universe,
                     confirm_place=args.confirm_place, version_type=args.version_type,
                     confirm_published=args.confirm_published)
    except (safe.RobloxError, WorldError, OSError, KeyError, ValueError) as exc:
        parser.exit(1, 'Deployment stopped: ' + str(exc) + '\n')


if __name__ == '__main__':
    main()

"""Fail-closed private-place deployment: back up and save identical existing bytes.

Intentionally cannot deploy a new template, model, or arbitrary local place file.
No third-party Python dependencies. Never forwards API credentials to CDN hosts.
"""
import argparse
import datetime
import hashlib
import gzip
import io
import json
import os
from pathlib import Path
import re
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
API = 'https://apis.roblox.com'


class RobloxError(RuntimeError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(path, key, method='GET', data=None, content_type=None):
    headers = {'x-api-key': key, 'Accept': 'application/json'}
    if content_type:
        headers['Content-Type'] = content_type
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=120) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        # Do not include arbitrary upstream bodies, signed URLs, or credentials.
        raise RobloxError('{} {} returned HTTP {}'.format(method, path, exc.code)) from None


def validate_target(target, universe, place):
    u, p = target['universe_id'], target['place_id']
    if target['required_visibility'] != 'PRIVATE':
        raise RobloxError('Only PRIVATE targets are supported')
    if universe.get('visibility') != 'PRIVATE':
        raise RobloxError('Refusing deployment: universe is not PRIVATE')
    if universe.get('user') != 'users/' + target['owner_user_id']:
        raise RobloxError('Unexpected universe owner')
    if universe.get('rootPlace') != 'universes/{}/places/{}'.format(u, p):
        raise RobloxError('Unexpected universe root place')
    if place.get('path') != 'universes/{}/places/{}'.format(u, p) or not place.get('root'):
        raise RobloxError('Unexpected place identity')


def validate_place(data):
    if not (data.startswith(b'<roblox!') or data.lstrip().startswith(b'<roblox ') or
            (data.lstrip().startswith(b'<?xml') and b'<roblox ' in data[:1024])):
        raise RobloxError('Downloaded content is not a recognized Roblox place')
    return 'application/octet-stream' if data.startswith(b'<roblox!') else 'application/xml'


def download_place(location):
    parsed = urllib.parse.urlparse(location)
    host = parsed.hostname or ''
    if parsed.scheme != 'https' or parsed.username or parsed.password or not any(
        host == suffix or host.endswith('.' + suffix) for suffix in ['roblox.com', 'rbxcdn.com']
    ):
        raise RobloxError('Unexpected asset download origin')
    # No API key in this separate unauthenticated request; redirects fail closed.
    with urllib.request.build_opener(NoRedirect).open(location, timeout=120) as response:
        data = response.read(150_000_001)
    if len(data) > 150_000_000:
        raise RobloxError('Place exceeds 150 MB safety limit')
    # Roblox may gzip CDN responses, including newly saved Assets revisions.
    # Bound decompressed bytes too; never upload the compressed transport wrapper.
    if data.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            data = stream.read(150_000_001)
        if len(data) > 150_000_000:
            raise RobloxError('Decompressed place exceeds 150 MB safety limit')
    return data


def durable_write(path, data):
    with path.open('xb') as stream:
        os.chmod(str(path), 0o600)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def deploy(key, directory, version_type='Saved'):
    if version_type not in ['Saved', 'Published']:
        raise RobloxError('Unsupported version type')
    target = json.loads((ROOT / 'roblox-target.json').read_text())
    u, p = target['universe_id'], target['place_id']
    universe_path = '/cloud/v2/universes/' + u
    place_path = universe_path + '/places/' + p

    def check():
        validate_target(target, request_json(universe_path, key), request_json(place_path, key))

    check()
    asset_path = '/assets/v1/assets/' + p
    asset = request_json(asset_path, key)
    revision = asset.get('revisionId', '')
    if asset.get('assetId') != p or asset.get('assetType') != 'Place' or not re.fullmatch(r'[0-9]+', revision):
        raise RobloxError('Unexpected current asset revision or identity')
    # Pin the exact latest revision, not the potentially older published delivery.
    delivery_path = '/asset-delivery-api/v1/assetId/' + p + '/version/' + revision
    delivery = request_json(delivery_path, key)
    data = download_place(delivery['location'])
    content_type = validate_place(data)
    digest = hashlib.sha256(data).hexdigest()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = directory / (p + '-' + stamp + '.rbxl' + ('x' if content_type == 'application/xml' else ''))
    durable_write(backup, data)
    metadata = {'target': target, 'sha256': digest, 'bytes': len(data), 'versionType': version_type,
                'original_revision': revision, 'original_isPublished': asset.get('isPublished'),
                'backup_file': backup.name, 'timestamp_utc': stamp}
    durable_write(backup.with_suffix(backup.suffix + '.json'), json.dumps(metadata, indent=2).encode())
    print('Backup written: {} ({} bytes, SHA256 {})'.format(backup, len(data), digest), flush=True)
    # Recheck visibility/identity and preservation bytes immediately before mutation.
    check()
    if request_json(asset_path, key).get('revisionId') != revision:
        raise RobloxError('Latest revision changed during backup; refusing stale upload')
    current = request_json(delivery_path, key)
    if hashlib.sha256(download_place(current['location'])).hexdigest() != digest:
        raise RobloxError('Place changed during backup; refusing to upload stale bytes')
    boundary = 'RobloxWorlds' + digest
    asset = json.dumps({'assetId': int(p), 'assetType': 'Place', 'published': version_type == 'Published'})
    body = ('--' + boundary + '\r\nContent-Disposition: form-data; name="request"\r\n'
            'Content-Type: application/json\r\n\r\n' + asset + '\r\n--' + boundary +
            '\r\nContent-Disposition: form-data; name="fileContent"; filename="' + backup.name +
            '"\r\nContent-Type: ' + content_type + '\r\n\r\n').encode() + data + ('\r\n--' + boundary + '--\r\n').encode()
    # Exactly one mutation attempt. Never automatically retry uncertain uploads.
    operation = request_json('/assets/v1/assets/' + p, key, 'PATCH', body, 'multipart/form-data; boundary=' + boundary)
    operation_path = operation.get('path', '')
    if not re.fullmatch(r'operations/[A-Za-z0-9_-]+', operation_path):
        raise RobloxError('Upload returned an unexpected operation path; inspect Dashboard before retry')
    metadata['operation'] = operation_path
    durable_write(directory / ('operation-' + stamp + '.json'), json.dumps(metadata, indent=2).encode())
    for _ in range(60):
        status = request_json('/assets/v1/' + operation_path, key)
        if status.get('done'):
            durable_write(directory / ('result-' + stamp + '.json'), json.dumps(status, indent=2).encode())
            if status.get('error'):
                raise RobloxError('Roblox operation failed; inspect private result JSON')
            result = status.get('response', {})
            if not result.get('revisionId') or result.get('isPublished', False) != (version_type == 'Published'):
                raise RobloxError('Unexpected revision or publication state; inspect result JSON')
            check()
            print(json.dumps({'versionType': version_type, 'revisionId': result['revisionId'],
                              'isPublished': result.get('isPublished', False), 'operation': operation_path,
                              'sha256': digest}))
            return status
        time.sleep(5)
    raise RobloxError('Operation polling timed out; inspect saved operation before retrying')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup-dir', type=Path, default=ROOT / 'backups')
    parser.add_argument('--version-type', choices=['Saved', 'Published'], default='Saved')
    parser.add_argument('--confirm-published', action='store_true')
    args = parser.parse_args()
    if args.version_type == 'Published' and not args.confirm_published:
        parser.error('Published requires --confirm-published')
    key = os.environ.get('ROBLOX_KEY', '')
    if not key:
        parser.error('ROBLOX_KEY is required')
    try:
        deploy(key, args.backup_dir, args.version_type)
    except (RobloxError, urllib.error.URLError, KeyError) as exc:
        raise SystemExit('Deployment stopped: ' + str(exc))


if __name__ == '__main__':
    main()

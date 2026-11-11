"""Upload a bounded snapshot of the latest export run and service logs."""
import json
import re
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import requests

from remote_control import DEFAULT_COMMAND_URL, build_headers, option, read_config


MAX_LOG_BYTES = 50 * 1024 * 1024
RUN_LOG = re.compile(r'^\d{8}_\d{6}_export\.log$')


def fetch_export_logs(app_dir, command_id, payload):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', str(command_id)):
        raise ValueError('Invalid log request id')
    root = Path(app_dir).resolve()
    directory = root / 'log'
    if directory.resolve() != directory:
        raise ValueError('Log directory must stay inside the application')
    if not directory.is_dir():
        raise FileNotFoundError('No logs available')

    runs = sorted(path.name for path in directory.iterdir() if RUN_LOG.fullmatch(path.name))
    names = ([runs[-1]] if runs else []) + [
        'errors.log', 'windows_service.log', 'native_service.log']
    missing = [] if runs else ['*_export.log']
    config = read_config(root)
    # Use the configured Helpdesk origin, never a URL supplied by a command.
    endpoint = urlsplit(option(config, 'REMOTE_CONTROL', 'command_url', DEFAULT_COMMAND_URL))
    if endpoint.scheme not in ('http', 'https') or not endpoint.hostname or endpoint.username or endpoint.password:
        raise ValueError('Invalid configured Helpdesk URL')
    upload_url = urlunsplit((endpoint.scheme, endpoint.netloc,
                            '/api/export-script/files/upload', '', ''))

    with tempfile.TemporaryFile() as snapshot:
        total = 0
        added = 0
        with zipfile.ZipFile(snapshot, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for name in names:
                path = directory / name
                if path.resolve() != path:
                    raise ValueError('Log links are not allowed')
                if not path.is_file():
                    missing.append(name)
                    continue
                with path.open('rb') as source:
                    content = source.read(MAX_LOG_BYTES - total + 1)
                total += len(content)
                if total > MAX_LOG_BYTES:
                    raise ValueError('Logs exceed the 50 MiB limit; no files uploaded')
                archive.writestr(name, content)
                added += 1
        if not added:
            raise FileNotFoundError('No logs available')
        snapshot.seek(0)
        response = requests.post(
            upload_url,
            data={'id': str(command_id),
                  'archive_kind': 'logs',
                  'point_id': payload.get('point_id') or payload.get('client') or '',
                  'missing': json.dumps(missing)},
            files={'archive': ('export_logs_{}.zip'.format(command_id), snapshot, 'application/zip')},
            headers=build_headers(config, root), timeout=120, allow_redirects=False,
        )
        if 300 <= response.status_code < 400:
            raise ValueError('Helpdesk log upload redirects are not allowed')
        response.raise_for_status()
    result = response.json()
    message = 'Logs uploaded: {} file(s), {} bytes'.format(added, total)
    if missing:
        message += '; missing: ' + ', '.join(missing)
    if result.get('archive_url'):
        message += '; ' + result['archive_url']
    return message

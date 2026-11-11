import io
import ast
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'service'))
from native import log_files


class LogFilesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.logs = self.root / 'log'
        self.logs.mkdir()
        (self.root / 'config.ini').write_text(
            '[REMOTE_CONTROL]\ncommand_url=https://helpdesk.test/api/export-script/command\n')

    def upload(self, **payload):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {'archive_url': '/agent/archive.zip'}
        def post(url, **kwargs):
            self.url = url
            self.data = kwargs['data']
            self.archive = kwargs['files']['archive'][1].read()
            self.assertFalse(kwargs['allow_redirects'])
            return response
        with patch.object(log_files, 'build_headers', return_value={'X-API-Key': 'test'}), \
                patch.object(log_files.requests, 'post', side_effect=post) as request:
            message = log_files.fetch_export_logs(self.root, 'command-1', payload)
        return message, request

    def test_latest_run_and_service_logs_only(self):
        for name in ['20261110_120000_export.log', '20261111_120000_export.log',
                     'errors.log', 'windows_service.log', 'native_service.log', 'secret.ini']:
            (self.logs / name).write_bytes(name.encode())
        message, request = self.upload(point_id='42', files=['secret.ini'],
                                       upload_url='https://attacker.test/upload')
        self.assertEqual(self.url, 'https://helpdesk.test/api/export-script/files/upload')
        self.assertEqual(self.data['point_id'], '42')
        with zipfile.ZipFile(io.BytesIO(self.archive)) as archive:
            self.assertEqual(set(archive.namelist()), {
                '20261111_120000_export.log', 'errors.log',
                'windows_service.log', 'native_service.log'})
            self.assertEqual(archive.read('errors.log'), b'errors.log')
        self.assertIn('/agent/archive.zip', message)
        request.assert_called_once()

    def test_empty_directory_reports_no_logs(self):
        with self.assertRaises(FileNotFoundError), patch.object(log_files.requests, 'post') as post:
            self.upload()
        post.assert_not_called()

    def test_missing_optional_logs_still_uploads_run(self):
        (self.logs / '20261111_120000_export.log').write_bytes(b'run')
        message, _ = self.upload()
        self.assertIn('missing', message.lower())

    def test_total_size_limit_prevents_upload(self):
        (self.logs / 'errors.log').write_bytes(b'12345')
        with patch.object(log_files, 'MAX_LOG_BYTES', 4), \
                patch.object(log_files.requests, 'post') as post:
            with self.assertRaises(ValueError):
                self.upload()
        post.assert_not_called()

    def test_invalid_command_id(self):
        with self.assertRaises(ValueError):
            log_files.fetch_export_logs(self.root, '../outside', {})

    def test_symlink_to_outside_is_not_read(self):
        secret = self.root / 'secret.txt'
        secret.write_bytes(b'secret')
        try:
            (self.logs / 'errors.log').symlink_to(secret)
        except OSError:
            original_resolve = Path.resolve
            def redirected(path, *args, **kwargs):
                if path == self.logs / 'errors.log':
                    return secret
                return original_resolve(path, *args, **kwargs)
            with patch.object(Path, 'resolve', redirected):
                with self.assertRaises(ValueError):
                    self.upload()
            return
        with self.assertRaises(ValueError):
            self.upload()

    def test_directory_link_rejected(self):
        original_resolve = Path.resolve
        def redirected(path, *args, **kwargs):
            if path == self.logs:
                return self.root / 'outside'
            return original_resolve(path, *args, **kwargs)
        with patch.object(Path, 'resolve', redirected):
            with self.assertRaises(ValueError):
                self.upload()

    def test_limit_is_shared_between_logs(self):
        (self.logs / 'errors.log').write_bytes(b'123')
        (self.logs / 'windows_service.log').write_bytes(b'456')
        with patch.object(log_files, 'MAX_LOG_BYTES', 5):
            with self.assertRaises(ValueError):
                self.upload()

    def test_redirect_and_http_failure_are_reported(self):
        (self.logs / 'errors.log').write_bytes(b'errors')
        with patch.object(log_files, 'build_headers', return_value={}), \
                patch.object(log_files.requests, 'post') as post:
            post.return_value.status_code = 302
            with self.assertRaises(ValueError):
                log_files.fetch_export_logs(self.root, 'command-1', {})
            post.return_value.status_code = 500
            post.return_value.raise_for_status.side_effect = log_files.requests.HTTPError('failed')
            with self.assertRaises(log_files.requests.HTTPError):
                log_files.fetch_export_logs(self.root, 'command-1', {})

    def test_python_service_handles_logs_without_export_or_update(self):
        service_path = Path(__file__).resolve().parents[1] / 'service/windows_service.py'
        tree = ast.parse(service_path.read_text(encoding='utf-8'))
        method = next(node for node in ast.walk(tree)
                      if isinstance(node, ast.FunctionDef) and node.name == '_check_remote_command')
        namespace = {
            'poll_command': Mock(return_value={'id': 'command-1', 'command': 'fetch_export_logs',
                                               'payload': {'point_id': '42'}}),
            'ack_command': Mock(), 'fetch_export_logs': Mock(return_value='uploaded'),
            'RemoteControlDisabled': type('RemoteControlDisabled', (Exception,), {}),
        }
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(service_path), 'exec'), namespace)
        service = SimpleNamespace(_read_app_dir=lambda: self.root,
                                  last_remote_command_id=None, logger=Mock(),
                                  _check_for_updates=Mock(), _run_export=Mock())
        self.assertTrue(namespace['_check_remote_command'](service))
        service._check_for_updates.assert_not_called()
        service._run_export.assert_not_called()
        namespace['ack_command'].assert_called_with(self.root, 'command-1', 'done', 'uploaded')


if __name__ == '__main__':
    unittest.main()

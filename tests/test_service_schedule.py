"""Exercise the real scheduler methods without pywin32 or real exports."""
import ast
import datetime
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


class Clock(datetime.datetime):
    current = datetime.datetime(2026, 11, 11, 10, 5)

    @classmethod
    def now(cls):
        return cls.fromisoformat(cls.current.isoformat())


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        Clock.current = datetime.datetime(2026, 11, 11, 10, 5)
        source = Path(__file__).resolve().parents[1] / 'service/windows_service.py'
        tree = ast.parse(source.read_text(encoding='utf-8-sig'))
        names = {'_run_due_exports', '_run_scheduled_export_attempt',
                 '_parse_state_datetime', '_iter_due_runs', '_matches_schedule',
                 '_schedule_retry', '_clear_retry_state', 'main'}
        methods = [node for node in ast.walk(tree)
                   if isinstance(node, ast.FunctionDef) and node.name in names]
        cls = ast.ClassDef(name='Scheduler', bases=[], keywords=[], body=methods, decorator_list=[])
        self.events = Mock(WAIT_OBJECT_0=0)
        self.namespace = {
            'datetime': SimpleNamespace(datetime=Clock, timedelta=datetime.timedelta),
            'apply_config_updates': Mock(return_value=[]),
            'poll_interval_seconds': Mock(return_value=300),
            'win32event': self.events, 'servicemanager': Mock(),
        }
        exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])),
                     str(source), 'exec'), self.namespace)
        self.service = self.namespace['Scheduler']()
        self.state = {'last_checked_at': '2026-11-11T09:55:00'}
        service = self.service
        service.logger = Mock()
        service._read_schedule = Mock(return_value=[{
            'line': '0 10 * * *', 'minutes': {0}, 'hours': {10},
            'days': set(range(1, 32)), 'months': set(range(1, 13)),
            'weekdays': set(range(7)),
        }])
        service._load_state = lambda: dict(self.state)
        def save_state(state):
            self.state.clear()
            self.state.update(state)
        service._save_state = save_state
        service._read_catch_up_hours = Mock(return_value=24)
        service._read_retry_interval_seconds = Mock(return_value=900)
        service._read_retry_max_attempts = Mock(return_value=0)
        service._read_app_dir = Mock(return_value=Path('unused'))
        service._check_for_updates = Mock(return_value=False)
        service._request_restart_after_update = Mock()
        service._run_export = Mock(return_value={'success': True})

    def test_missed_slot_runs_once_after_downtime(self):
        self.service._run_due_exports()
        self.assertEqual(self.state['last_run_at'], '2026-11-11T10:00:00')
        self.service._run_due_exports()
        self.service._run_export.assert_called_once()

    def test_exception_preserves_pending_slot_for_retry(self):
        self.service._run_export.side_effect = OSError('database unavailable')
        self.service._run_due_exports()
        self.assertEqual(self.state['failed_run_at'], '2026-11-11T10:00:00')
        self.assertEqual(self.state['next_retry_at'], '2026-11-11T10:20:00')
        self.assertNotIn('last_run_at', self.state)

    def test_config_exception_also_retries(self):
        self.namespace['apply_config_updates'].side_effect = OSError('network unavailable')
        self.service._run_due_exports()
        self.assertIn('next_retry_at', self.state)
        self.service._run_export.assert_not_called()

    def test_restart_checks_schedule_before_waiting(self):
        self.service.running = True
        self.service._svc_name_ = 'test-service'
        self.service.stop_event = object()
        self.service._check_remote_command = Mock(return_value=False)
        self.service._read_run_minute = Mock(return_value=31)
        self.service._seconds_until_next_activation = Mock(return_value=1500)
        def stop_on_wait(*args):
            self.assertIn('last_run_at', self.state)
            return 0
        self.events.WaitForSingleObject.side_effect = stop_on_wait
        self.service.main()

    def test_future_checkpoint_does_not_block_catchup(self):
        self.state['last_checked_at'] = '2026-11-12T12:00:00'
        self.service._run_due_exports()
        self.service._run_export.assert_called_once()

    def test_slots_outside_catchup_window_are_not_replayed(self):
        self.service._read_catch_up_hours.return_value = 0.01
        self.service._run_due_exports()
        self.service._run_export.assert_not_called()

    def test_retry_waits_then_completes_without_duplicate(self):
        self.service._run_export.side_effect = [OSError('temporary failure'), {'success': True}]
        self.service._run_due_exports()
        Clock.current = datetime.datetime(2026, 11, 11, 10, 19)
        self.service._run_due_exports()
        self.assertEqual(self.service._run_export.call_count, 1)
        Clock.current = datetime.datetime(2026, 11, 11, 10, 20)
        self.service._run_due_exports()
        self.assertEqual(self.state['last_run_at'], '2026-11-11T10:00:00')
        self.assertNotIn('next_retry_at', self.state)
        self.service._run_due_exports()
        self.assertEqual(self.service._run_export.call_count, 2)

    def test_reported_export_failure_also_stays_pending(self):
        self.service._run_export.return_value = {'success': False}
        self.service._run_due_exports()
        self.assertEqual(self.state['failed_run_at'], '2026-11-11T10:00:00')
        self.assertIn('next_retry_at', self.state)


if __name__ == '__main__':
    unittest.main()

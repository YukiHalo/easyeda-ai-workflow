"""Exercise the official CLI protocol with no EDA or external processes."""
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest import mock

import eda_cli as api


class OfficialCliTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ)
        self.env.start()
        self.addCleanup(self.env.stop)
        os.environ.pop('EDA_SESSION', None)
        os.environ.pop('EDA_CLI', None)
        api._binding.cache_clear()
        self.addCleanup(api._binding.cache_clear)

    def test_unicode_and_long_source_use_closed_temp_file_and_exact_result(self):
        code = "return " + json.dumps("示波器测量" * 12000, ensure_ascii=False) + ";"
        paths = []
        def launch(cmd, capture_output, timeout):
            self.assertEqual(cmd[1:6], ['invoke', '--session', 'test', '--timeout', '30000'])
            self.assertEqual(cmd[6], '--code-file')
            self.assertEqual(timeout, 40)
            path = Path(cmd[7])
            paths.append(path)
            source = path.read_text(encoding='utf-8')
            self.assertIn('getCurrentProjectInfo()', source[:220])
            self.assertIn(json.dumps('project-id'), source[:220])
            self.assertTrue(source.endswith(code))
            return subprocess.CompletedProcess(cmd, 0, '\r\n{"ok":true,"value":"信号 √"}\r\n'.encode(), b'')
        with mock.patch.object(api, 'executable', return_value='client'), \
             mock.patch.object(subprocess, 'run', side_effect=launch) as runner:
            self.assertEqual(api.Session('project-id', 'test').invoke(code, 30), '信号 √')
        self.assertFalse(paths[0].exists())
        runner.assert_called_once()

    def test_bad_exit_json_and_editor_failure_propagate_once_with_evidence(self):
        replies = [(1, b'{"ok":false,"error":{"code":"REQUEST_TIMEOUT"}}'),
                   (0, b'{"ok":false,"error":{"code":"SCOPE"}}'), (0, b'oops'),
                   (0, b'[]'), (1, b'{"ok":true,"value":true}')]
        for rc, stdout in replies:
            with self.subTest(rc=rc, stdout=stdout), \
                 mock.patch.object(api, 'executable', return_value='client'), \
                 mock.patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], rc, stdout, b'')) as run:
                with self.assertRaises(api.CliError) as raised:
                    api.Session('target', 'session').invoke('return 1')
                self.assertIsNotNone(raised.exception.detail)
                run.assert_called_once()

    def test_host_timeout_never_resubmits(self):
        with mock.patch.object(api, 'executable', return_value='client'), \
             mock.patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired('invoke', 2)) as run:
            with self.assertRaisesRegex(api.CliError, '可能仍在执行'):
                api.Session('target', 'session').invoke('return 1;', 2)
            run.assert_called_once()

    def test_discover_only_one_matching_project_and_explicit_selection(self):
        rows = [dict(sessionId=s, status='alive') for s in ('A', 'B')]
        rows.append(dict(sessionId='old', status='closed'))
        with mock.patch.object(api, 'sessions', return_value=rows), \
             mock.patch.object(api, '_invoke', side_effect=['different', 'target']) as invoke:
            self.assertEqual(api.Session.connect('target').session_id, 'B')
            self.assertEqual(invoke.call_count, 2)
        with mock.patch.object(api, 'sessions', return_value=rows), \
             mock.patch.object(api, '_invoke', return_value='target'):
            with self.assertRaisesRegex(api.CliError, '匹配工程的会话数为 2'):
                api.Session.connect('target')
        os.environ['EDA_SESSION'] = 'A'
        with mock.patch.object(api, 'sessions', side_effect=AssertionError('unexpected listing')), \
             mock.patch.object(api, '_invoke', side_effect=api.CliError('project scope drift')) as invoke:
            with self.assertRaisesRegex(api.CliError, 'scope drift'):
                api.Session.connect('target')
            self.assertEqual(invoke.call_args.args[0], 'A')
            self.assertIn("project scope drift", invoke.call_args.args[1])

    def test_bare_and_disappearing_windows_do_not_block_a_unique_match(self):
        rows = [dict(sessionId=s, status='alive') for s in ('blank', 'closing', 'target')]
        failures = [api.CliError('unavailable', {'error': {'code': code}})
                    for code in ('COMMAND_SPACE_NOT_READY', 'SESSION_NOT_FOUND')]
        with mock.patch.object(api, 'sessions', return_value=rows), \
             mock.patch.object(api, '_invoke', side_effect=failures + ['project-test']):
            self.assertEqual(api.Session.connect('project-test').session_id, 'target')
        with mock.patch.object(api, 'sessions', return_value=rows), \
             mock.patch.object(api, '_invoke', side_effect=api.CliError('timeout')):
            with self.assertRaisesRegex(api.CliError, 'EDA_SESSION'):
                api.Session.connect('project-test')

    def test_doctor_checks_the_endpoint_and_result_channel(self):
        for key in ('connected', 'versionMatch', 'resultChannel'):
            value = dict(connected=True, versionMatch=True, resultChannel=True)
            value[key] = False
            with mock.patch.object(api, '_run', return_value=value), self.assertRaises(api.CliError):
                api.doctor()

    def test_missing_project_identity_fails_before_launch(self):
        with mock.patch.object(api, '_run', side_effect=AssertionError('unexpected invocation')):
            with self.assertRaises(api.CliError):
                api.Session.connect(None)
            with self.assertRaises(api.CliError):
                api.Session('', 'A')

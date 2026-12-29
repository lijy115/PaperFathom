"""Loopback protocol, expiry, scope and mutation tests. No cloud connection."""
from contextlib import redirect_stdout, redirect_stderr
from http.client import HTTPConnection
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.error import HTTPError
import json
import threading
import unittest

from paperfathom import board, board_ui as ui


def row(key, parent=None, visibility='public'):
    return dict(id=key, type='reply' if parent else 'issue', parent=parent, issue_number=None if parent else 99,
                status=None if parent else 'pending', visibility=visibility, nickname='',
                content='https://example.org/', title='', created_at='t', updated_at='t',
                official=0, like_count=0, fingerprint='internal', proof='private')


class DataTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.call = Mock(return_value=dict(posts=[row(21), row(25, 21, 'review')], actions=[], revision=4))
        self.ui = ui.Dashboard(self.call, Path(tmp.name))
        self.data = self.ui.load()
        self.call.reset_mock()

    def test_complete_paging_and_redaction(self):
        self.call.side_effect = [dict(posts=[row(n) for n in range(1,101)], actions=[], revision=1),
                                 dict(posts=[row(101)], actions=[], revision=1)]
        result = self.ui.load()
        self.assertEqual(len(result['posts']), 101)
        self.assertEqual(self.call.call_args.args[0]['page'], 2)
        self.assertNotIn('fingerprint', json.dumps(result))
        self.assertNotIn('proof', json.dumps(result))
        self.assertIn('链接', self.data['posts'][1]['reason'])

    def test_partial_snapshot_never_used(self):
        self.call.side_effect = [dict(posts=[row(n) for n in range(100)], actions=[], revision=2),
                                 dict(posts=[], actions=[], revision=3)]
        with self.assertRaises(ui.Problem):
            self.ui.load()
        self.assertEqual(self.ui.revision, 4)

    def test_only_ids_and_supported_actions(self):
        for request in [dict(op='status', id=99, value='resolved'), dict(op='status', id=25, value='closed'),
                        dict(op='reply', id=25, content='hello'), dict(op='reply', id=21, content=' '),
                        dict(op='hide', ids=[21, 21]), dict(op='hide', ids=[]), dict(op='rotate'),
                        dict(op='delete', id=21, confirm=99), dict(op='delete', ids=[21, 25]),
                        dict(op='verify', name='../operator.pf'), dict(op='verify', name='operator.pf')]:
            with self.assertRaises(ui.Problem):
                self.ui.operation(dict(request, revision=4))
        self.call.assert_not_called()

    def test_hidden_parent_blocks_restore(self):
        self.ui.rows[21]['visibility'] = 'hidden'
        with self.assertRaises(ui.Problem):
            self.ui.operation(dict(op='restore', ids=[25], revision=4))
        self.call.assert_not_called()

    def test_edit_review_uses_the_proposal_without_allowing_rewrites(self):
        proposal = dict(row(21), pending_edit='资料 https://example.org/new', pending_at='v',
                        author_id='private-proof', owner_key='private-identifier')
        self.call.return_value = dict(posts=[proposal], actions=[], revision=5)
        loaded = self.ui.load()
        self.assertEqual(loaded['posts'][0]['pending_edit'], proposal['pending_edit'])
        self.assertIn('链接', loaded['posts'][0]['reason'])
        self.assertNotIn('private-', json.dumps(loaded))
        self.call.reset_mock()
        for op in ('approve_edit', 'reject_edit'):
            with self.assertRaises(ui.Problem):
                self.ui.operation(dict(op=op, revision=5, id=21, content='replacement'))
        with self.assertRaises(ui.Problem):
            self.ui.operation(dict(op='edit_official', revision=5, id=21, content='replacement'))
        self.call.assert_not_called()
        self.call.return_value = dict(ok=True)
        self.ui.operation(dict(op='approve_edit', revision=5, id=21))
        self.call.assert_called_once_with(payload=dict(action='approve_edit', revision=5, id=21))

    def test_deleted_author_content_never_returns_in_local_ui(self):
        deleted = dict(row(21), deleted_at='v', nickname='old name', content='old text',
                       pending_edit='pending proposal', title='old title')
        self.call.return_value = dict(posts=[deleted], actions=[], revision=5)
        exposed = self.ui.load()['posts'][0]
        self.assertEqual(exposed['deleted_at'], 'v')
        for key in ('content', 'title', 'nickname', 'pending_edit'):
            self.assertFalse(exposed[key])
        self.call.reset_mock()
        for op in ('approve_edit', 'reject_edit', 'reply', 'status', 'edit_official'):
            with self.assertRaises(ui.Problem):
                self.ui.operation(dict(op=op, revision=5, id=21, value='progress'))
        self.call.assert_not_called()

    def test_blocked_reply_proposal_can_be_rejected_not_published(self):
        self.ui.rows[21]['visibility'] = 'hidden'
        self.ui.rows[25].update(visibility='public', pending_edit='pending')
        with self.assertRaises(ui.Problem):
            self.ui.operation(dict(op='approve_edit', revision=4, id=25))
        self.call.return_value = dict(ok=True)
        self.ui.operation(dict(op='reject_edit', revision=4, id=25))
        self.call.assert_called_once_with(payload=dict(action='reject_edit', revision=4, id=25))

    def test_official_edit_allowed_only_once_and_only_for_official_replies(self):
        change = dict(op='edit_official', revision=4, id=25, content='更新')
        reply = self.ui.rows[25]
        reply.update(visibility='public', content='原文')
        with self.assertRaises(ui.Problem):
            self.ui.operation(change)
        reply.update(official=1, edit_count=1, edited_at='v')
        with self.assertRaises(ui.Problem):
            self.ui.operation(change)
        reply.update(edit_count=0, edited_at=None)
        for text in ('   ', ' 原文 ', '字'*1001):
            with self.assertRaises(ui.Problem):
                self.ui.operation(dict(change, content=text))
        self.call.assert_not_called()
        self.call.return_value = dict(ok=True)
        self.ui.operation(change)
        self.call.assert_called_once_with(payload=dict(action='edit_official', revision=4, id=25, content='更新'))

    def test_stale_write_and_replay(self):
        data = dict(op='status', id=21, value='resolved')
        with self.assertRaises(ui.Problem):
            self.ui.operation(dict(data, revision=3))
        self.call.return_value = dict(ok=True)
        self.ui.operation(dict(data, revision=4))
        with self.assertRaises(ui.Problem):
            self.ui.operation(dict(data, revision=4))
        self.call.assert_called_once_with(payload=dict(action='status', id=21, value='resolved', revision=4))

    def test_delete_needs_current_verified_archive(self):
        data = dict(op='delete', id=25, confirm=25, revision=4)
        with patch.object(board, 'backup', side_effect=ValueError):
            with self.assertRaises(ui.Problem):
                self.ui.operation(data)
        self.call.assert_not_called()
        with patch.object(self.ui, 'backup', return_value='example') as save:
            self.call.return_value = dict(ok=True)
            self.ui.operation(data)
            save.assert_called_once_with(4)
            self.call.assert_called_once_with(payload=dict(action='delete', id=25, revision=4))

    def test_audit_before_only_if_known(self):
        self.call.return_value = dict(posts=[], actions=[
            dict(id=1, post=25, action='visibility', value='public', created_at='u'),
            dict(id=2, post=21, action='delete', value='removed', created_at='v')], revision=6)
        with patch.object(board, 'save_private') as save:
            actions = self.ui.load()['actions']
            self.assertEqual(actions[0]['before'], 'review')
            self.assertEqual(actions[1]['issue_number'], 99)
            self.assertNotIn('content', json.dumps(save.call_args.args[1]))
            self.assertNotIn('content', json.dumps(actions))


class LoopbackTests(unittest.TestCase):
    def setUp(self):
        self.dashboard = Mock()
        self.dashboard.operation.return_value = {'posts': []}
        self.http = ui.Console(0, self.dashboard)
        self.code = self.http.code
        self.thread = threading.Thread(target=self.http.run)
        self.thread.start()

    def tearDown(self):
        self.http.stop.set()
        self.thread.join(3)
        self.http.server_close()

    def call(self, op='login', token=None, route='/api', method='POST', **extra):
        client = HTTPConnection(*self.http.server_address, timeout=4)
        headers = {'Origin': self.http.origin, 'Content-Type': 'application/json',
                   'X-PF-Session': token or self.code, **extra}
        client.request(method, route, json.dumps({'op': op}), headers)
        resp = client.getresponse()
        data = resp.read()
        self.assertIsNone(resp.getheader('Access-Control-Allow-Origin'))
        self.assertEqual(resp.getheader('Cache-Control'), 'no-store')
        self.assertIn("frame-ancestors 'none'", resp.getheader('Content-Security-Policy'))
        client.close()
        return resp.status, data

    def test_only_loopback_and_fixed_assets(self):
        self.assertEqual(self.http.server_address[0], '127.0.0.1')
        with self.assertRaises(OSError):
            ui.Console(self.http.server_port, self.dashboard)
        for route in ['/', '/admin.css', '/admin.js', '/mark.svg']:
            code, data = self.call(method='GET', route=route)
            self.assertEqual(code, 200)
            self.assertNotIn(self.code.encode(), data)
            self.assertNotIn(b'ADMIN_SECRET', data)
        for route in ['/api','/board.py','/../operator.pf','/data/','/admin.html','/admin.js?key=x']:
            self.assertEqual(self.call(method='GET',route=route)[0], 404)

    def test_reject_other_sites_and_hosts(self):
        for extra in [{'Host':'localhost'}, {'Origin':''}, {'Origin':'https://example.org'},
                      {'Sec-Fetch-Site':'cross-site'}, {'Content-Type':'text/plain'},
                      {'Content-Length':'98000'}, {'Transfer-Encoding':'chunked'}]:
            self.assertIn(self.call(**extra)[0], (403, 413, 415))
        self.assertEqual(self.call(method='OPTIONS')[0],501)
        self.dashboard.operation.assert_not_called()

    def test_once_and_logout(self):
        self.assertEqual(self.call('load')[0],401)
        key = json.loads(self.call()[1])['session']
        self.assertNotEqual(key, self.code)
        self.assertEqual(self.call()[0],401)
        self.assertEqual(self.call('load', key)[0],200)
        self.assertEqual(self.call('logout', key)[0],200)
        self.thread.join(2)
        self.assertFalse(self.thread.is_alive())
        self.assertIsNone(self.http.session)

    def test_timeout_and_remote_error_sanitization(self):
        key = json.loads(self.call()[1])['session']
        self.dashboard.operation.side_effect = OSError('sensitive value')
        status, data = self.call('load', key)
        self.assertEqual(status, 503)
        self.assertNotIn(b'sensitive value', data)
        self.http.expiry = 0
        with self.assertRaises(ui.Problem):
            self.http.transact(key, {'op':'load'})

    def test_operator_problems_are_local(self):
        output = StringIO()
        with redirect_stderr(output), patch.object(board,'load_private',side_effect=OSError('internal')):
            self.assertEqual(ui.serve(8766),1)
        self.assertNotIn('internal',output.getvalue())
        fake = dict(admin='k'*32, origin='example')
        with redirect_stderr(output), patch.object(board,'load_private',return_value=fake), \
                patch.object(board,'api',side_effect=HTTPError('example',403,'denied',{},None)):
            self.assertEqual(ui.serve(8766),1)
        self.assertIn('认证失败',output.getvalue())

    def test_automatic_launch_uses_one_time_capability(self):
        auth = dict(admin='a'*48,origin='example')
        with redirect_stdout(StringIO()) as output, patch.object(board,'load_private',return_value=auth), \
                patch.object(board,'api',side_effect=[dict(ok=True),dict(posts=[],revision=0)]), \
                patch.object(ui.webbrowser,'open',return_value=True) as launch, patch.object(ui.Console,'run'):
            with ui.Console(0,Mock()) as probe:
                port = probe.server_port
            self.assertEqual(ui.serve(port),0)
            address = launch.call_args.args[0]
            self.assertTrue(address.startswith(f'http://127.0.0.1:{port}/#'))
            self.assertNotIn(auth['admin'],address)
            self.assertNotIn(address.split('#')[1],output.getvalue())

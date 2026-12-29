"""Loopback-only operator console. Only the Python process talks to the remote API."""
import json
import re
import secrets
import socket
import sys
import threading
import time
import unicodedata
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError

from . import board

LOOPBACK = '127.0.0.1'
SESSION_TTL = 1800
LOGIN_TTL = 120
FILES = {route: (Path(__file__).with_name(name), mime) for route, name, mime in (
    ('/', 'admin.html', 'text/html'), ('/admin.js', 'admin.js', 'text/javascript'),
    ('/admin.css', 'admin.css', 'text/css'))}
FILES['/mark.svg'] = (board.ROOT / 'web' / 'mark.svg', 'image/svg+xml')
CSP = ("default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
LINK = re.compile(r'https?:|www\.|[a-z0-9-]+\.(?:com|org|net|cn|io|xyz)\b', re.I)
PUBLIC_FIELDS = ('id', 'type', 'parent', 'issue_number', 'nickname', 'title', 'content',
                 'status', 'visibility', 'official', 'created_at', 'updated_at', 'like_count')
EDIT_FIELDS = ('edited_at', 'deleted_at', 'pending_edit', 'pending_at')


class Problem(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def ensure(ok, message='请检查操作参数。', code=400):
    if not ok:
        raise Problem(code, message)


def current(revision, expected):
    ensure(type(revision) is int and revision == expected, '数据已变化，请刷新后重新核对。', 409)


def reason(row):
    if row.get('pending_edit'):
        text = row['pending_edit']
    elif row['visibility'] == 'review':
        text = ' '.join(row[k] for k in ('nickname', 'title', 'content'))
    else:
        return ''
    return '含链接或域名，符合当前审核规则' if LINK.search(text) else '原始审核原因未记录'


def display_row(row):
    # Older Workers do not supply edit metadata. Never relay ownership credentials.
    post = {k: row[k] for k in PUBLIC_FIELDS}
    post.update({k: row.get(k) for k in EDIT_FIELDS})
    post['edit_count'] = int(row.get('edit_count') or bool(post['edited_at']))
    if post['deleted_at']:
        post.update(nickname='', title='', content='', pending_edit=None, pending_at=None)
    post['reason'] = reason(post)
    return post


class Dashboard:
    """Fetch all pages at one revision. Do not pass credentials or vote proofs to JS."""
    def __init__(self, call, folder=board.PRIVATE):
        self.call = call
        self.folder = folder
        self.revision = None
        self.rows = {}
        self.verified = {}
        self.numbers = {}
        self.last_action = None
        self.evidence = folder / 'moderation.pf'
        self.notes = {}
        if self.evidence.is_file() and not self.evidence.is_symlink():
            try:
                self.notes = board.load_private(self.evidence)
            except Exception:
                # Do not overwrite an unreadable private record.
                self.evidence = None

    def archives(self):
        entries = []
        for path in sorted(self.folder.glob('board-*.pf'), reverse=True):
            match = board.ARCHIVE.fullmatch(path.name)
            if not match or path.is_symlink() or not path.is_file():
                continue
            try:
                dt = datetime.strptime(match[1], '%Y%m%dT%H%M%S%fZ').replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            stat = path.stat()
            entries.append(dict(name=path.name, size=stat.st_size, created_at=dt.isoformat(),
                                verified=self.verified.get((path.name, stat.st_mtime_ns))))
        return entries

    def verify(self, name):
        ensure(isinstance(name, str) and bool(board.ARCHIVE.fullmatch(name)))
        path = self.folder / name
        ensure(not path.is_symlink() and path.is_file(), '找不到该备份。', 404)
        key = name, path.stat().st_mtime_ns
        self.verified[key] = False
        try:
            counts = board.verify_backup(name, self.folder)
        except Exception:
            raise Problem(422, '备份验证失败，请保留文件并核对当前用户和备份完整性。') from None
        self.verified[key] = True
        return counts

    def backup(self, revision=None):
        try:
            name, _ = board.backup(self.call, self.folder, expected=revision)
        except ValueError:
            raise Problem(409, '备份未通过一致性检查，已中止操作。请刷新后重试。') from None
        except Exception:
            raise Problem(503, '未能完成加密备份，未执行删除。请检查网络、存储和 Windows 账户。') from None
        self.verified[name, (self.folder / name).stat().st_mtime_ns] = True
        return name

    def load(self):
        posts, actions = [], []
        for page in range(1, 10001):
            part = self.call({'view': 'dashboard', 'page': page})
            if page == 1:
                revision = part['revision']
            current(part['revision'], revision)
            posts.extend(display_row(row) for row in part['posts'])
            actions.extend({k: a[k] for k in ('id', 'post', 'action', 'value', 'created_at')}
                           for a in part['actions'])
            if max(len(part['posts']), len(part['actions'])) < 100:
                break
        else:
            raise Problem(503, '记录超过单次管理容量，未载入不完整数据。')
        previous, self.rows = self.rows, {p['id']: p for p in posts}
        self.numbers.update({p['id']: p['issue_number'] for p in posts if p['type'] == 'issue'})
        archives = self.archives()
        # Older audit rows do not carry a pre-change value. Only infer from
        # earlier mutations for the same record, never from its current state.
        prior, changed = {}, False
        for a in actions:
            key = a['post'], a['action']
            stamp = f"{a['id']}/{a['created_at']}/{a['post']}/{a['action']}"
            # D1 only stores the resulting value. Preserve observed transitions
            # and deleted issue numbers locally, without any message text.
            old, number = self.notes.get(stamp, [None, None])
            if self.last_action is not None and a['id'] > self.last_action:
                if a['action'] in ('visibility', 'status'):
                    old = previous.get(a['post'], {}).get(a['action'])
                number = self.numbers.get(a['post'])
                if old or number:
                    self.notes[stamp] = [old, number]
                    changed = True
            a.update(before=prior.get(key, old), issue_number=self.numbers.get(a['post'], number))
            if a['action'] in ('visibility', 'status'):
                prior[key] = a['value']
        self.last_action = actions[-1]['id'] if actions else 0
        if changed and self.evidence:
            try:
                board.save_private(self.evidence, self.notes)
            except (OSError, RuntimeError, ValueError):
                print('操作前状态仅在当前会话可用，请检查本地加密存储。', file=sys.stderr)
        for entry in archives:
            if entry['verified'] is None and entry is archives[0]:
                try:
                    self.verify(entry['name'])
                    entry['verified'] = True
                except Problem:
                    entry['verified'] = False
            actions.append(dict(id=entry['name'], post=None, issue_number=None, action='backup',
                                created_at=entry['created_at'], before=None, value=entry['name']))
        self.revision = revision
        return dict(posts=posts, actions=actions, backups=archives, revision=revision,
                    synced=datetime.now(timezone.utc).isoformat(), environment='production')

    def operation(self, data):
        op = data.get('op')
        if op == 'load':
            return self.load()
        if op == 'verify':
            counts = self.verify(data.get('name'))
            return {'message': f"已在独立内存库验证 {counts['posts']} 条内容，编号和关联完整。"}
        if op == 'backup':
            return {'message': '加密备份及恢复验证成功 · ' + self.backup()}
        current(data.get('revision'), self.revision)
        payload = {'action': op, 'revision': self.revision}
        if op in ('hide', 'restore'):
            ids = data.get('ids')
            ensure(isinstance(ids, list) and 1 <= len(ids) <= 50 and
                   all(type(k) is int and k in self.rows for k in ids) and len(set(ids)) == len(ids))
            target = 'public' if op == 'restore' else 'hidden'
            for key in ids:
                row = self.rows[key]
                ensure(row['visibility'] != target, '所选内容已处于目标状态。')
                if target == 'public' and row['type'] == 'reply':
                    parent = self.rows.get(row['parent'])
                    ensure(parent and parent['visibility'] == 'public', '请先恢复主帖，再公开其回复。', 409)
            payload.update(action='visibility', ids=ids, value=target)
            message = ('已公开' if target == 'public' else '已隐藏') + f' {len(ids)} 条内容。'
        else:
            key = data.get('id')
            ensure(type(key) is int and key in self.rows)
            row = self.rows[key]
            payload.update(id=key)
            if op != 'delete':
                ensure(not row['deleted_at'], '作者已删除原文，仅保留讨论。', 409)
            if op in ('approve_edit', 'edit_official'):
                parent = self.rows.get(row['parent'])
                ensure(row['visibility'] == 'public' and (row['parent'] is None or
                       (parent and parent['visibility'] == 'public')), '请先核对正文和主帖的公开状态。', 409)
                ensure(not row['edit_count'] and not row['edited_at'], '该内容已编辑。', 409)
            if op == 'reply':
                ensure(row['parent'] is None and row['visibility'] == 'public', '请回复已公开的主帖。')
                content = data.get('content')
                ensure(isinstance(content, str) and 1 <= len(content.strip()) <= 1000)
                payload.update(content=content.strip())
                message = '已发布官方回复。'
            elif op in ('approve_edit', 'reject_edit'):
                ensure(row['pending_edit'] and not row['official'], '没有待审核修改。', 409)
                ensure('content' not in data, '仅可接受或拒绝作者提交的修改。')
                message = '已通过修改，正文已更新。' if op == 'approve_edit' else '已拒绝修改，作者仍可再次提交。'
            elif op == 'edit_official':
                ensure(row['type'] == 'reply' and row['official'] == 1 and not row['pending_edit'],
                       '只能编辑官方回复。', 403)
                content = data.get('content')
                ensure(isinstance(content, str))
                text = unicodedata.normalize('NFKC', content.strip())
                ensure(1 <= len(text) <= 1000 and text != row['content'], '请填写与原文不同的回复。')
                payload.update(content=text)
                message = '已更新官方回复，此条不可再次编辑。'
            elif op == 'status':
                value = data.get('value')
                ensure(row['type'] == 'issue' and value in ('pending', 'progress', 'resolved', 'closed'))
                payload.update(value=value)
                message = '已更新 Issue 状态。'
            elif op == 'delete':
                ensure(type(data.get('confirm')) is int and data['confirm'] == key, '未确认删除。')
                name = self.backup(self.revision)
                message = '已永久删除，操作前备份为 ' + name
            else:
                raise Problem(400, '未知的管理操作。')
        # Never retry a mutation when an upstream response is lost.
        self.revision = None
        result = self.call(payload=payload)
        ensure(result.get('ok') is True or (op == 'reply' and result.get('id')), '操作结果未确认，请刷新。', 502)
        return {'message': message}


class Console(ThreadingHTTPServer):
    """One operator, one ephemeral browser session, serialized access to cloud state."""
    allow_reuse_address = False
    daemon_threads = False

    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, port, dashboard):
        self.dashboard = dashboard
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.code = secrets.token_urlsafe(32)
        self.session = None
        self.expiry = time.monotonic() + LOGIN_TTL
        self.timeout = 0.25
        super().__init__((LOOPBACK, port), Handler)
        self.host = f'{LOOPBACK}:{self.server_port}'
        self.origin = 'http://' + self.host

    def handle_error(self, *args):
        pass  # Never log request bodies, traceback paths or caller addresses.

    def shutdown_request(self, request):
        # A GET or rejected request may still have bytes in flight. On Windows
        # closing with unread bytes can reset TCP before the reply reaches the
        # client. Finish sending first, then discard at most one bounded chunk.
        try:
            request.shutdown(socket.SHUT_WR)
            request.settimeout(0.1)
            request.recv(16000)
        except OSError:
            pass
        finally:
            self.close_request(request)

    def transact(self, token, data):
        with self.lock:
            ensure(not self.stop.is_set() and time.monotonic() < self.expiry,
                   '管理会话已结束，请重新启动。', 401)
            login = data.get('op') == 'login'
            expected = self.code if login else self.session
            ensure(expected and token.isascii() and secrets.compare_digest(token, expected),
                   '本次授权无效或已使用，请重新启动管理中心。', 401)
            if login:
                self.code = None
                self.session = secrets.token_urlsafe(32)
                result = dict(session=self.session, ttl=SESSION_TTL)
            elif data.get('op') == 'logout':
                self.session = None
                self.stop.set()
                return {'message': '已退出管理。'}
            else:
                result = self.dashboard.operation(data)
            self.expiry = time.monotonic() + SESSION_TTL
            return result

    def run(self):
        try:
            while not self.stop.is_set() and time.monotonic() < self.expiry:
                self.handle_request()
        finally:
            self.stop.set()
            self.code = self.session = None


class Handler(BaseHTTPRequestHandler):
    timeout = 8

    def log_message(self, *args):
        pass

    def send_error(self, code, *args, **kwargs):
        self.send(code, {'error': '请求已拒绝。'})

    def send(self, code, contents, mime='application/json'):
        if not isinstance(contents, bytes):
            contents = json.dumps(contents, ensure_ascii=True).encode()
        self.send_response_only(code)
        for key, value in (
            ('Content-Type', mime + '; charset=utf-8'), ('Content-Length', str(len(contents))),
            ('Cache-Control', 'no-store'), ('Content-Security-Policy', CSP),
            ('Referrer-Policy', 'no-referrer'), ('X-Content-Type-Options', 'nosniff'),
            ('X-Frame-Options', 'DENY'), ('Cross-Origin-Resource-Policy', 'same-origin'),
            ('Cross-Origin-Opener-Policy', 'same-origin'), ('Connection', 'close')
        ):
            self.send_header(key, value)
        self.end_headers()
        self.close_connection = True
        self.wfile.write(contents)

    def dispatch(self):
        server = self.server
        ensure(self.headers.get_all('Host') == [server.host], '访问地址无效。', 403)
        ensure(self.headers.get('Sec-Fetch-Site', 'none') in ('none', 'same-origin'), '来源无效。', 403)
        ensure(self.headers.get_all('Origin') in (None, [server.origin]), '来源无效。', 403)
        if self.command == 'GET':
            ensure(self.path in FILES, '页面不存在。', 404)
            path, mime = FILES[self.path]
            ensure(not path.is_symlink(), '资源不可用。', 404)
            self.send(200, path.read_bytes(), mime)
            return
        ensure(self.path == '/api', '接口不存在。', 404)
        ensure(self.headers.get_all('Origin') == [server.origin], '请从本机管理页面操作。', 403)
        ensure(not self.headers.get_all('Transfer-Encoding') and
               len(self.headers.get_all('Content-Type', [])) == 1 and
               self.headers.get_content_type() == 'application/json', '请求格式错误。', 415)
        lengths = self.headers.get_all('Content-Length', [])
        ensure(len(lengths) == 1 and lengths[0].isdigit() and len(lengths[0]) <= 5 and
               0 < int(lengths[0]) <= 16000, '请求长度不合规。', 413)
        tokens = self.headers.get_all('X-PF-Session', [])
        ensure(len(tokens) == 1, '请先授权。', 401)
        raw = self.rfile.read(int(lengths[0]))
        ensure(len(raw) == int(lengths[0]))
        data = json.loads(raw.decode())
        ensure(isinstance(data, dict) and isinstance(data.get('op'), str))
        self.send(200, server.transact(tokens[0], data))

    def do_GET(self):
        try:
            self.dispatch()
        except Problem as exc:
            self.send(exc.code, {'error': str(exc)})
        except HTTPError as exc:
            message = {400: '请检查输入长度或敏感内容。', 403: '云端认证失败，请核对本机管理员凭据。',
                       404: '记录已不存在，请刷新。', 409: '记录已变化或回复重复，请刷新后核对。'}
            self.send(exc.code if exc.code in message else 502,
                      {'error': message.get(exc.code, '暂时无法确认操作结果，请刷新后核对。')})
        except (ValueError, RecursionError):
            self.send(400, {'error': '无法处理此请求，请检查输入。'})
        except Exception:
            self.send(503, {'error': '服务暂不可用，请检查网络并刷新核对，避免重复提交。'})

    do_POST = do_GET


def serve(port, launch=True):
    if not 1 <= port <= 65535:
        print('端口需在 1 至 65535 之间。', file=sys.stderr)
        return 2
    try:
        record = board.load_private(board.CREDENTIAL)
        auth = {k: record[k] for k in ('admin', 'origin')}
        del record
        if len(auth['admin']) < 32:
            raise ValueError()
    except Exception:
        print('未找到有效的管理员凭据。请使用配置凭据的 Windows 账户启动，原凭据未改动。', file=sys.stderr)
        return 1
    try:
        if not board.api(auth, health=True).get('ok'):
            raise ValueError()
        initial = board.api(auth, {'view': 'dashboard', 'page': 1})
        if not isinstance(initial.get('posts'), list) or 'revision' not in initial:
            raise ValueError()
        del initial
    except HTTPError as exc:
        print('管理员认证失败，请检查当前凭据。' if exc.code in (401, 403)
              else 'Worker 返回错误，请检查服务状态。', file=sys.stderr)
        return 1
    except Exception:
        print('无法连接管理接口，请检查网络、Worker 与数据库。', file=sys.stderr)
        return 1
    try:
        server = Console(port, Dashboard(lambda query=None, payload=None: board.api(auth, query, payload)))
    except OSError:
        print('端口不可用，请改用 board serve --port 指定其他端口。', file=sys.stderr)
        return 1
    with server:
        url = server.origin + '/'
        print('PaperFathom 管理中心 ·', url, '· Ctrl+C 停止', flush=True)
        try:
            if launch and not webbrowser.open(url + '#' + server.code):
                launch = False
            if not launch:
                if not sys.stdout.isatty():
                    print('请在交互终端运行 --no-browser，授权码不会写入重定向输出。', file=sys.stderr)
                    return 1
                print('一次性授权码（两分钟内有效，请勿分享）', server.code, flush=True)
            server.run()
        except KeyboardInterrupt:
            pass
        finally:
            auth.clear()
    print('管理服务已停止。')
    return 0

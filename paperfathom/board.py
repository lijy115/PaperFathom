"""Private operator client. Credentials and archives stay with the Windows user."""
import base64
import ctypes
import json
import os
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib import request, parse

from .classifier import ROOT

PRIVATE = ROOT / 'data' / 'private' / 'board'
CREDENTIAL = PRIVATE / 'operator.pf'
LEGACY_TABLES = ('posts', 'likes', 'actions', 'numbering', 'sqlite_sequence')
TABLES = (*LEGACY_TABLES, 'ownership')
VIEWS = ('list', 'issues', 'replies', 'hidden', 'review', 'log')


def protect(value, decrypt=False):
    """Use current-user DPAPI, never machine-wide protection."""
    if os.name != 'nt':
        raise RuntimeError('Windows DPAPI required')

    class Blob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_uint32), ('ptr', ctypes.c_void_p)]

    buf = ctypes.create_string_buffer(value)
    src = Blob(len(value), ctypes.addressof(buf))
    dst = Blob()
    lib = ctypes.windll.crypt32
    fn = lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise RuntimeError('credential operation failed')
    try:
        return ctypes.string_at(dst.ptr, dst.size)
    finally:
        ctypes.memset(dst.ptr, 0, dst.size)
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.ptr))


def load_private(path):
    return json.loads(protect(base64.b64decode(path.read_bytes(), validate=True), True))


def save_private(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError('private destination')
    partial = path.with_suffix('.pending')
    with partial.open('xb') as f:
        raw = json.dumps(obj, ensure_ascii=False).encode()
        f.write(base64.b64encode(protect(raw)))
    if load_private(partial) != obj:
        raise ValueError('encrypted record did not round trip')
    partial.replace(path)


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def api(auth, query=None, payload=None, *, health=False):
    origin = auth['origin']
    if not re.fullmatch(r'https://paperfathom-board\.[a-z0-9-]+\.workers\.dev', origin):
        raise ValueError('unexpected endpoint')
    headers = {'Content-Type': 'application/json', 'User-Agent': 'PaperFathom Operator/2.3.1'}
    if not health:
        headers['Authorization'] = 'Bearer ' + auth['admin']
    req = request.Request(origin + ('/health' if health else '/admin?' + parse.urlencode(query or {})),
                          headers=headers,
                          data=json.dumps(payload).encode() if payload is not None else None)
    with request.build_opener(NoRedirect()).open(req, timeout=25) as response:
        return json.load(response)


def export_pages(fetch):
    version = None
    tables = {}
    for table in TABLES:
        dest = tables[table] = []
        for page in range(1, 10001):
            part = fetch({'view': 'backup', 'table': table, 'page': page})
            if version is None:
                version = part['revision']
            if part['revision'] != version:
                raise ValueError('board changed during export')
            dest.extend(part['rows'])
            if len(part['rows']) < 100:
                break
        else:
            raise ValueError('export capacity reached')
    return {'format': 2, 'revision': version, 'tables': tables}


def restore_check(snapshot):
    """Rehearse in an isolated database. Keep the production database untouched."""
    included = {1: LEGACY_TABLES, 2: TABLES}.get(snapshot['format'])
    if not included or set(snapshot['tables']) != set(included):
        raise ValueError('snapshot format')
    schema = (ROOT / 'backend' / 'schema.sql').read_text(encoding='utf8')
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript(schema)
        triggers = db.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
        for t in triggers:
            db.execute('DROP TRIGGER "' + t[0] + '"')
        db.execute('DELETE FROM numbering')
        db.execute('PRAGMA defer_foreign_keys=ON')
        for table in included:
            if table == 'sqlite_sequence':
                db.execute("DELETE FROM sqlite_sequence WHERE name='posts'")
            cols = [c[1] for c in db.execute('PRAGMA table_info(' + table + ')')]
            marks = ','.join('?' for _ in cols)
            for row in snapshot['tables'][table]:
                if set(row) != set(cols):
                    raise ValueError('unexpected fields')
                db.execute('INSERT INTO ' + table + ' VALUES(' + marks + ')', tuple(row[c] for c in cols))
        db.execute('UPDATE board_revision SET revision=?', (snapshot['revision'],))
        db.commit()
        db.executescript(schema)
        for table in included:
            rows = [dict(row) for row in db.execute('SELECT * FROM ' + table + ' ORDER BY rowid')]
            if rows != snapshot['tables'][table]:
                raise ValueError('row mismatch')
        if db.execute("""SELECT 1 FROM ownership o JOIN posts p ON p.id=o.post WHERE
                        (o.deleted_at IS NOT NULL AND (p.content<>'' OR p.title<>'' OR p.nickname<>'' OR
                         p.fingerprint<>'' OR EXISTS(SELECT 1 FROM likes WHERE post=p.id))) OR
                        (o.owner IS NOT NULL AND p.official=1) OR
                        (o.owner IS NULL AND p.official=0 AND o.deleted_at IS NULL)""").fetchone():
            raise ValueError('inconsistent author record')
        counters = db.execute('SELECT value FROM numbering').fetchall()
        maximum = db.execute('SELECT coalesce(max(issue_number),0) FROM posts').fetchone()[0]
        if len(counters) != 1 or counters[0][0] < maximum:
            raise ValueError('issue counter')
        if db.execute('PRAGMA foreign_key_check').fetchone() or db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('invalid archive')
        return {k: len(v) for k, v in snapshot['tables'].items()}


ARCHIVE = re.compile(r'board-(\d{8}T\d{12}Z)\.pf')


def verify_backup(name, folder=PRIVATE):
    if not isinstance(name, str) or not ARCHIVE.fullmatch(name):
        raise ValueError('archive name')
    path = folder / name
    if path.is_symlink() or folder.is_symlink() or not path.is_file():
        raise ValueError('archive location')
    return restore_check(load_private(path))


def backup(fetch, folder=PRIVATE, *, expected=None):
    snapshot = export_pages(fetch)
    if expected is not None and snapshot['revision'] != expected:
        raise ValueError('board changed during export')
    restore_check(snapshot)
    name = datetime.now(timezone.utc).strftime('board-%Y%m%dT%H%M%S%fZ.pf')
    save_private(folder / name, snapshot)
    return name, verify_backup(name, folder)


def register(commands):
    p = commands.add_parser('board', help='private board administration')
    subs = p.add_subparsers(dest='operation', required=True)
    for view in VIEWS:
        subs.add_parser(view).add_argument('--page', type=int, default=1)
    for op in ('reply', 'status', 'hide', 'restore', 'delete'):
        m = subs.add_parser(op)
        m.add_argument('id', type=int)
        if op == 'status':
            m.add_argument('value', choices=('pending', 'progress', 'resolved', 'closed'))
        if op == 'delete':
            m.add_argument('--confirm', type=int, required=True)
    subs.add_parser('backup')
    subs.add_parser('verify-backup').add_argument('archive')
    subs.add_parser('rotate')
    serve = subs.add_parser('serve', help='open the local moderation dashboard on loopback')
    serve.add_argument('--port', type=int, default=8766)
    serve.add_argument('--no-browser', action='store_true', help='show a one-time code in the terminal')


def run(args):
    op = args.operation
    if op == 'serve':
        from .board_ui import serve
        return serve(args.port, not args.no_browser)
    if op == 'verify-backup':
        print(verify_backup(args.archive))
        return 0
    auth = load_private(CREDENTIAL)
    if op == 'backup':
        print(*backup(lambda q: api(auth, q)))
    elif op == 'rotate':
        rotate(auth)
    elif op in VIEWS:
        if args.page < 1:
            raise ValueError('page')
        rows = api(auth, {'view': op, 'page': args.page})
        for row in rows:
            print(json.dumps(row, ensure_ascii=False))
    else:
        if args.id < 1:
            raise ValueError('id')
        payload = {'id': args.id, 'action': op}
        if op == 'reply':
            payload['content'] = input('Official reply > ') if sys.stdin.isatty() else sys.stdin.read(5000)
        if op == 'status':
            payload['value'] = args.value
        if op in ('hide', 'restore'):
            payload.update(action='visibility', value='hidden' if op == 'hide' else 'public')
        if op == 'delete' and args.confirm != args.id:
            raise ValueError('confirmation mismatch')
        print(api(auth, payload=payload))
    return 0


def rotate(auth):
    """Keep the pending key recoverable even if publishing is interrupted."""
    import secrets
    import shutil
    from urllib.error import HTTPError
    cfg = ROOT / 'backend' / 'wrangler.private.toml'
    template = cfg.with_name('wrangler.toml').read_text('utf8')
    if not re.fullmatch(re.escape(template).replace('REPLACE_WITH_PROJECT_DATABASE_ID', '[a-f0-9-]{36}'),
                        cfg.read_text('utf8')):
        raise ValueError('check project binding')
    path = PRIVATE / 'rotation.pf'
    if path.exists():
        new = load_private(path)
        if new['origin'] != auth['origin']:
            raise ValueError('origin mismatch')
        try:
            api(new, {'view': 'log'})
        except HTTPError as exc:
            if exc.code != 403:
                raise
        else:
            path.replace(CREDENTIAL)
            print('Recovered rotation')
            return
    else:
        api(auth, {'view': 'log'})
        new = {**auth, 'admin': secrets.token_urlsafe(48)}
        save_private(path, new)
    wr = ROOT / 'build' / 'v24' / 'node_modules' / 'wrangler' / 'bin' / 'wrangler.js'
    cmd = ['node', str(wr)] if wr.exists() else [shutil.which('wrangler') or 'wrangler']
    result = subprocess.run(cmd + ['secret', 'put', 'ADMIN_SECRET', '--config', cfg.name],
                            cwd=cfg.parent, input=new['admin'].encode(), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=100)
    if result.returncode:
        raise RuntimeError('rotation pending')
    api(new, {'view': 'log'})
    path.replace(CREDENTIAL)
    print('Rotated')

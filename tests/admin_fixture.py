"""Run with python tests/admin_fixture.py chrome (or msedge) on a Windows test user."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paperfathom import board_ui


class Isolated(board_ui.Dashboard):
    def load(self):
        return dict(super().load(), environment='isolated')


class FixtureHandler(board_ui.Handler):
    def end_headers(self):
        self.send_header('X-PF-Fixture', 'isolated')
        super().end_headers()


def run(browser):
    # Child has an in-memory SQLite database and imports the real Worker module.
    with tempfile.TemporaryDirectory() as folder, subprocess.Popen(
            ['node', 'tests/board.mjs', '--admin-fixture'], encoding='utf8',
            stdin=subprocess.PIPE, stdout=subprocess.PIPE) as worker:
        def call(query=None, payload=None):
            worker.stdin.write(json.dumps(dict(query=query, payload=payload)) + '\n')
            worker.stdin.flush()
            code, result = json.loads(worker.stdout.readline())
            if code != 200:
                raise HTTPError('isolated', code, 'rejected', None, None)
            return result

        with board_ui.Console(0, Isolated(call, Path(folder))) as server:
            server.RequestHandlerClass = FixtureHandler
            service = threading.Thread(target=server.run)
            service.start()
            try:
                env = dict(os.environ, PF_TEST_PORT=str(server.server_port), PF_BROWSER=browser)
                return subprocess.run(['node', 'tests/admin.cjs'], env=env,
                                      text=True, input=server.code, timeout=200).returncode
            finally:
                server.stop.set()
                service.join()


if __name__ == '__main__':
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else 'chrome'))

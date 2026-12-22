"""Build a new Akis project with its own Makefile and exercise it on loopback."""
from contextlib import closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 5


def wait_port(process, port_file):
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        assert process.poll() is None, f'scaffold server exited: {process.returncode}'
        if port_file.exists():
            port = port_file.read_text().strip()
            if port:
                return int(port)
        time.sleep(0.01)
    raise AssertionError('scaffold server did not publish its port')


def expect(port, path, expected):
    with closing(HTTPConnection('127.0.0.1', port, timeout=TIMEOUT)) as conn:
        conn.request('GET', path)
        response = conn.getresponse()
        body = response.read()
        assert response.status == 200, (path, response.status, body)
        assert json.loads(body) == expected, (path, body)


def snapshot(project):
    return {
        path.relative_to(project): None if path.is_dir() else path.read_bytes()
        for path in project.rglob('*')
    }


def main(compiler):
    executable = shutil.which(compiler)
    if executable is None:
        sys.exit(f'Nili compiler not found: {compiler}')
    compiler = Path(executable).resolve()
    with tempfile.TemporaryDirectory(prefix='akis-scaffold-') as tmp:
        work = Path(tmp)
        env = os.environ.copy()
        for name in ('NILI', 'MAKEFLAGS', 'MAKEOVERRIDES', 'MFLAGS', 'GNUMAKEFLAGS', 'MAKEFILES'):
            env.pop(name, None)
        (work / 'bin').mkdir()
        (work / 'bin' / 'nili').symlink_to(compiler)
        env.update(HOME=tmp, TMPDIR=tmp, XDG_CACHE_HOME=str(work / 'cache'),
                   PATH=f'{work / "bin"}{os.pathsep}{env.get("PATH", os.defpath)}')

        project = work / 'Akis "café" 東京 🐈'
        generate = ['make', '-C', ROOT, 'new', f'DIR={project}']
        subprocess.run(generate, cwd=work, env=env, check=True, timeout=TIMEOUT)
        subprocess.run(['make', 'build'], cwd=project, env=env, check=True, timeout=60)

        port_file = work / 'bound port'
        with subprocess.Popen([project / 'build' / 'app', port_file], cwd=project, env=env) as process:
            try:
                port = wait_port(process, port_file)
                expect(port, '/health', {'status': 'ok', 'app': project.name})
                expect(port, '/hello/Ada%20Lovelace', {'hello': 'Ada Lovelace'})
            finally:
                if process.poll() is None:
                    process.kill()

        with (project / 'main.nili').open('a') as main_file:
            main_file.write('\n// User customization.\n')
        (project / 'public' / 'custom.txt').write_text('Keep this file.\n')
        before = snapshot(project)
        attempt = subprocess.run(generate, cwd=work, env=env, capture_output=True, timeout=TIMEOUT)
        assert attempt.returncode != 0, 'generator accepted an existing destination'
        assert snapshot(project) == before, 'generator changed an existing project'
    print('Akis scaffold passed (build, HTTP routes, overwrite refusal)')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(f'Usage: {sys.argv[0]} <nili executable>')
    main(sys.argv[1])

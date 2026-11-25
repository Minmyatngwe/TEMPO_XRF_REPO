#!/usr/bin/env python3
"""Use the existing verified SSH relay. No credentials are copied into this project."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.gpu-state.json'
DEFAULT_SSH = '/srv/cluster/.gpu-ssh/config'


def valid_name(value):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', value):
        raise ValueError('Use a simple name containing letters, numbers, underscore, dot or dash')
    return value


def connection(a):
    return ['ssh', '-F', str(Path(a.ssh_config).resolve()), a.host]


def remote_python(a, code, payload=None, capture=True):
    command = 'python3 -c ' + shlex.quote(code)
    result = subprocess.run(connection(a) + [command], input=payload,
                            stdout=subprocess.PIPE if capture else None, check=True)
    return result.stdout


def remote_state(a):
    state = json.loads(STATE.read_text())
    if state['host'] != a.host or state['ssh_config'] != str(Path(a.ssh_config).resolve()):
        raise ValueError('SSH destination differs from the last source synchronization')
    return state


def sync(a):
    files = {}
    for name in ('xrf_ai', 'tests', 'tools'):
        for path in sorted((ROOT / name).rglob('*')):
            if path.is_symlink():
                raise ValueError(f'Symlinks are not included: {path}')
            if path.is_file() and '__pycache__' not in path.parts and path.suffix in ('.py', '.json'):
                files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    for name in ('README.md', 'pyproject.toml'):
        path = ROOT / name
        if path.exists():
            files[name] = path.read_bytes()
    inventory = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    release_hash = hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, value in files.items():
            archive.writestr(name, value)
    root = PurePosixPath(a.remote_root)
    if not root.is_absolute() or '..' in root.parts:
        raise ValueError('Remote root must be an absolute path without traversal')
    release = str(root / 'releases' / release_hash[:16])
    code = f'''
import hashlib,io,json,pathlib,sys,zipfile
destination=pathlib.Path({release!r})
expected={inventory!r}
payload=sys.stdin.buffer.read()
with zipfile.ZipFile(io.BytesIO(payload)) as archive:
    if set(archive.namelist()) != set(expected): raise ValueError('Archive inventory mismatch')
    for name in archive.namelist():
        relative=pathlib.PurePosixPath(name)
        if relative.is_absolute() or '..' in relative.parts or '\\\\' in name: raise ValueError('Unsafe archive path')
        value=archive.read(name)
        if hashlib.sha256(value).hexdigest() != expected[name]: raise ValueError('Source checksum mismatch')
        target=destination/name
        if target.exists() and target.read_bytes() != value: raise ValueError('Existing release was modified')
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists(): target.write_bytes(value)
print(json.dumps({{'release':str(destination),'files':len(expected)}}))
'''
    response = json.loads(remote_python(a, code, buffer.getvalue()))
    state = {'host': a.host, 'ssh_config': str(Path(a.ssh_config).resolve()),
             'root': str(root), 'release': response['release'], 'release_sha256': release_hash}
    STATE.write_text(json.dumps(state, indent=2) + '\n')
    print(json.dumps({**state, 'files': response['files']}, indent=2))


def push(a):
    state = remote_state(a)
    path = Path(a.file).resolve()
    name = valid_name(a.name or path.name)
    value = path.read_bytes()
    digest = hashlib.sha256(value).hexdigest()
    destination = state['root'] + '/data/' + name
    code = f'''
import hashlib,json,os,pathlib,sys,tempfile
path=pathlib.Path({destination!r})
data=sys.stdin.buffer.read()
if hashlib.sha256(data).hexdigest() != {digest!r}: raise ValueError('Upload checksum mismatch')
path.parent.mkdir(parents=True,exist_ok=True)
if path.exists():
    if hashlib.sha256(path.read_bytes()).hexdigest() != {digest!r}: raise FileExistsError(path)
else:
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as handle:
        temporary=pathlib.Path(handle.name); handle.write(data)
    try:
        os.link(temporary,path)
    finally:
        temporary.unlink()
print(json.dumps({{'path':str(path),'sha256':{digest!r},'bytes':len(data)}}))
'''
    print(remote_python(a, code, value).decode(), end='')


def execute(a):
    state = remote_state(a)
    arguments = a.arguments[1:] if a.arguments[:1] == ['--'] else a.arguments
    if not arguments:
        raise ValueError('Provide the command arguments after --')
    if a.action == 'exec':
        command, cwd = arguments, state['release']
    else:
        command, cwd = ['python3', '-m', 'xrf_ai', *arguments], state['root']
    if a.action == 'start':
        name = valid_name(a.name)
        code = f'''
import json,os,pathlib,subprocess
root=pathlib.Path({state['root']!r})
jobs=root/'jobs'; jobs.mkdir(parents=True,exist_ok=True)
status=jobs/({name!r}+'.json')
log=jobs/({name!r}+'.log')
if status.exists() or log.exists(): raise FileExistsError('Job name already used')
env=dict(os.environ,PYTHONPATH={state['release']!r},XRF_WORKDIR=str(root))
with log.open('xb') as handle:
    process=subprocess.Popen(['python3','-u','-m','xrf_ai.remote_worker','--status',str(status),'--',*{arguments!r}],
        cwd=str(root),env=env,stdin=subprocess.DEVNULL,stdout=handle,stderr=subprocess.STDOUT,start_new_session=True)
print(json.dumps({{'job':{name!r},'pid':process.pid,'status_file':str(status),'log':str(log)}}))
'''
        print(remote_python(a, code).decode(), end='')
    else:
        code = f'''
import os,subprocess,sys
env=dict(os.environ,PYTHONPATH={state['release']!r},XRF_WORKDIR={state['root']!r})
sys.exit(subprocess.run({command!r},cwd={cwd!r},env=env).returncode)
'''
        remote_python(a, code, capture=False)


def status(a):
    state = remote_state(a)
    name = valid_name(a.name)
    code = f'''
import json,pathlib,subprocess
jobs=pathlib.Path({state['root']!r})/'jobs'
path=jobs/({name!r}+'.json')
if not path.exists(): raise FileNotFoundError('No worker status file; inspect the job log')
value=json.loads(path.read_text())
if value.get('status') == 'running':
    check=subprocess.run(['ps','-p',str(value['pid']),'-o','stat='],capture_output=True,text=True)
    if check.returncode or not check.stdout.strip() or check.stdout.strip().startswith('Z'):
        value['status']='interrupted_without_exit_record'
print(json.dumps(value,indent=2))
log=jobs/({name!r}+'.log')
if log.exists(): print(''.join(log.read_text(errors='replace').splitlines(keepends=True)[-20:]))
'''
    print(remote_python(a, code).decode(), end='')


def fetch(a):
    state = remote_state(a)
    relative = PurePosixPath(a.remote)
    if relative.is_absolute() or '..' in relative.parts:
        raise ValueError('Remote artifact path must be relative to the GPU project root')
    destination = (ROOT / a.destination).resolve()
    if ROOT not in destination.parents:
        raise ValueError('Retrieve artifacts inside the AI project')
    if destination.exists():
        raise FileExistsError(destination)
    code = f'''
import hashlib,io,json,pathlib,sys,zipfile
root=pathlib.Path({state['root']!r}).resolve()
source=(root/{str(relative)!r}).resolve()
source.relative_to(root)
buffer=io.BytesIO(); hashes={{}}
with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(source.rglob('*')):
        if path.is_symlink(): raise ValueError('Refusing symlink in artifact export')
        if path.is_file():
            value=path.read_bytes(); name=path.relative_to(source).as_posix()
            if name == 'TRANSFER_SHA256.json': raise ValueError('Reserved manifest filename')
            hashes[name]=hashlib.sha256(value).hexdigest(); archive.writestr(name,value)
    if not hashes: raise ValueError('No artifacts found')
    archive.writestr('TRANSFER_SHA256.json',json.dumps(hashes,sort_keys=True))
sys.stdout.buffer.write(buffer.getvalue())
'''
    payload = remote_python(a, code)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        hashes = json.loads(archive.read('TRANSFER_SHA256.json'))
        if set(archive.namelist()) != set(hashes) | {'TRANSFER_SHA256.json'}:
            raise ValueError('Artifact inventory mismatch')
        for name, digest in hashes.items():
            path = PurePosixPath(name)
            if path.is_absolute() or '..' in path.parts or '\\' in name:
                raise ValueError('Unsafe artifact name')
            if hashlib.sha256(archive.read(name)).hexdigest() != digest:
                raise ValueError('Artifact transfer checksum mismatch')
        destination.mkdir(parents=True, exist_ok=False)
        for name in archive.namelist():
            path = destination / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(name))
    print(json.dumps({'destination': str(destination), 'verified_files': len(hashes)}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ssh-config', default=DEFAULT_SSH)
    parser.add_argument('--host', default='xrf-gpu')
    sub = parser.add_subparsers(dest='action', required=True)
    p = sub.add_parser('sync')
    p.add_argument('--remote-root', default='/home/user/xrf_ai')
    p = sub.add_parser('push-data')
    p.add_argument('file')
    p.add_argument('--name')
    for name in ('run', 'exec', 'start'):
        p = sub.add_parser(name)
        if name == 'start':
            p.add_argument('--name', required=True)
        p.add_argument('arguments', nargs=argparse.REMAINDER)
    p = sub.add_parser('status')
    p.add_argument('--name', required=True)
    p = sub.add_parser('fetch')
    p.add_argument('--remote', required=True)
    p.add_argument('--destination', required=True)
    a = parser.parse_args()
    try:
        {'sync': sync, 'push-data': push, 'run': execute, 'exec': execute,
         'start': execute, 'status': status, 'fetch': fetch}[a.action](a)
    except subprocess.CalledProcessError as error:
        raise SystemExit(f'SSH/remote command failed with exit code {error.returncode}. '
                         'Check the relay and the remote error above.') from None


if __name__ == '__main__':
    main()

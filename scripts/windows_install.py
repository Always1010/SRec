"""Native Windows x64 preparation. All generated files stay in the workspace."""
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import zipfile

if __package__:
    from . import artifacts
else:
    import artifacts

CODE, ROOT = artifacts.CODE, artifacts.ROOT
RUNTIME = ROOT / 'runtime'
DOWNLOADS = RUNTIME / 'downloads'
BIN = ROOT / 'vendor/bin'
PYTHON = RUNTIME / 'venv/Scripts/python.exe'


def unpack_tools(downloads, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(downloads / 'ffmpeg.zip') as archive:
        for tool in ('ffmpeg.exe', 'ffprobe.exe'):
            member, = [n for n in archive.namelist() if n.endswith('/bin/' + tool)]
            with archive.open(member) as src, (dest / tool).open('wb') as out:
                shutil.copyfileobj(src, out)
    with zipfile.ZipFile(downloads / 'llama.zip') as archive:
        for name in archive.namelist():
            if name == 'llama-cli.exe' or name.endswith('.dll') or name.startswith('LICENSE'):
                archive.extract(name, dest)
    if not (dest / 'llama-cli.exe').is_file():
        raise SystemExit('未找到 llama-cli.exe')


def run(*args):
    subprocess.run(args, cwd=CODE, check=True)


def build_web():
    npm = shutil.which('npm.cmd')
    run(npm, '--prefix', 'frontend', 'ci', '--cache', RUNTIME / 'npm-cache', '--no-audit', '--no-fund')
    run(npm, '--prefix', 'frontend', 'run', 'build')
    # No symlink privileges needed. Publish the entry point after its assets.
    source = CODE / 'frontend/dist'
    current = ROOT / 'releases/current'
    shutil.copytree(source, current, dirs_exist_ok=True, ignore=shutil.ignore_patterns('index.html'))
    shutil.copyfile(source / 'index.html', current / 'index.next')
    (current / 'index.next').replace(current / 'index.html')


def install():
    artifacts.prepare()
    unpack_tools(DOWNLOADS, BIN)
    with tarfile.open(DOWNLOADS / 'whisper.tgz') as archive:
        archive.extractall(DOWNLOADS, filter='data')
    source = DOWNLOADS / 'whisper.cpp-1.9.6'
    build = source / 'build-win'
    run('cmake', '-S', source, '-B', build, '-G', 'Visual Studio 17 2022', '-A', 'x64',
        '-DWHISPER_BUILD_TESTS=OFF', '-DBUILD_SHARED_LIBS=OFF', '-DGGML_NATIVE=ON')
    run('cmake', '--build', build, '--config', 'Release', '--target', 'whisper-cli', '--parallel', '3')
    shutil.copyfile(build / 'bin/Release/whisper-cli.exe', BIN / 'whisper-cli.exe')
    for name, flag in [('ffmpeg', '-version'), ('ffprobe', '-version'),
                       ('whisper-cli', '--help'), ('llama-cli', '--version')]:
        subprocess.run([BIN / (name + '.exe'), flag], check=True, timeout=60,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run(sys.executable, '-I', '-m', 'venv', RUNTIME / 'venv')
    run(PYTHON, '-I', '-m', 'pip', 'install', '--cache-dir', RUNTIME / 'cache', '-r', 'deploy/requirements.lock')
    run(PYTHON, '-I', '-m', 'pip', 'check')
    run(PYTHON, '-X', 'utf8', '-c', 'import win32job, psutil, backend.worker')
    build_web()
    run(PYTHON, '-X', 'utf8', '-m', 'scripts.windows', 'start')

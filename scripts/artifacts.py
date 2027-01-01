"""Fetch pinned SRec dependencies without running installers or starting services."""
import argparse
import hashlib
from pathlib import Path
import platform
import secrets
import subprocess
import tempfile

CODE = Path(__file__).resolve().parents[1]
ROOT = CODE.parent
ENGINE = 'vendor/rust-srec-0.9.4/rust-srec'
FFMPEG = 'https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-12-25-12-42/ffmpeg-n8.1.4-49-gaa9f7a5289-'
LLAMA = 'https://github.com/ggml-org/llama.cpp/releases/download/b13710/llama-b13710-bin-'
RUST = 'https://github.com/hua0512/rust-srec/releases/download/rust-srec-v0.9.4/rust-srec-'
SHARED = {
    'runtime/downloads/whisper.tgz': 'https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v1.9.6',
    'models/ggml-base.bin': 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin',
    'models/qwen.gguf': 'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf',
}


def target():
    machine = platform.machine()
    if platform.system() == 'Windows' and machine.lower() in ('amd64', 'x86_64'):
        return 'windows-x64'
    if platform.system() == 'Linux':
        if machine == 'x86_64':
            return 'linux-x64'
        if machine == 'aarch64' and 'asimddp' in Path('/proc/cpuinfo').read_text().split():
            return 'linux-arm64'
    raise SystemExit('需要 Windows x64、Linux x86_64 或支持 dotprod 的 Linux ARM64')


def packages(name):
    if name == 'windows-x64':
        return {
            'runtime/downloads/ffmpeg.zip': FFMPEG + 'win64-gpl-8.1.zip',
            'runtime/downloads/llama.zip': LLAMA + 'win-cpu-x64.zip',
            ENGINE + '.exe': RUST + 'x86_64-pc-windows-msvc.exe',
        }
    arm = name == 'linux-arm64'
    return {
        'runtime/downloads/ffmpeg.tar.xz': FFMPEG + ('linuxarm64' if arm else 'linux64') + '-gpl-8.1.tar.xz',
        'runtime/downloads/llama.tgz': LLAMA + ('ubuntu-arm64' if arm else 'ubuntu-x64') + '.tar.gz',
        ENGINE: RUST + ('aarch64' if arm else 'x86_64') + '-unknown-linux-gnu',
    }


def fetch(path, url, expected):
    def verify(file):
        with file.open('rb') as src:
            if hashlib.file_digest(src, 'sha256').hexdigest() != expected:
                raise SystemExit(f'SHA-256 校验失败，请检查文件版本与架构：{path}')

    if path.exists():
        verify(path)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        part = Path(tmp) / 'download'
        subprocess.run(['curl', '-fLSs', '--retry', '3', '--connect-timeout', '20',
                        '--max-time', '2400', url, '-o', part], check=True)
        verify(part)
        part.chmod(0o700 if path.name.startswith('rust-srec') else 0o600)
        part.replace(path)


def prepare(engine_only=False):
    name = target()
    for group, urls in [('artifacts', SHARED), (name, packages(name))]:
        manifest = (CODE / 'deploy' / (group + '.sha256')).read_text(encoding='ascii')
        checks = {path: digest for digest, path in (line.split() for line in manifest.splitlines())}
        for path, url in urls.items():
            if not engine_only or path.startswith(ENGINE):
                fetch(ROOT / path, url, checks[path])

    state = ROOT / 'runtime/rust-srec'
    for directory in ('output', 'logs'):
        (state / directory).mkdir(parents=True, exist_ok=True, mode=0o700)
    config = state / 'engine.env'
    if not config.exists():
        if (state / 'engine.db').exists():
            raise SystemExit('请从备份恢复 engine.env，不能为已有库重建密钥')
        with config.open('x', encoding='ascii') as out:
            for key in ('JWT_SECRET', 'SESSION_SECRET'):
                print(f'{key}={secrets.token_hex(48)}', file=out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--engine-only', action='store_true')
    prepare(parser.parse_args().engine_only)

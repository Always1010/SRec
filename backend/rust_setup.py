"""Provision a dedicated loopback-only rust-srec installation. No public API route."""
import argparse
import os
from pathlib import Path
import secrets
import time

import httpx

from .common import RUNTIME
from .rust_engine import output_root

VERSION = '0.9.4'


def secret(path, value):
    with path.open('x', encoding='utf-8') as out:
        out.write(value + '\n')


def setup(root: Path, port: int):
    os.umask(0o077)
    password = root / 'admin.password'
    key = root / 'api.key'
    with httpx.Client(base_url=f'http://127.0.0.1:{port}/api', timeout=15, trust_env=False) as client:
        def request(method, path, **kw):
            r = client.request(method, path, **kw)
            r.raise_for_status()
            return r.json() if r.content else {}

        for _ in range(45):
            try:
                if request('GET', '/health/live').get('status') == 'alive':
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        else:
            raise SystemExit('rust-srec 启动超时，请检查本机服务')
        if request('GET', '/docs/openapi.json')['info']['version'] != VERSION:
            raise SystemExit('rust-srec 版本不符合预期')
        if not key.exists():
            if not password.exists():
                secret(password, secrets.token_urlsafe(36) + 'aA9!')
            pwd = password.read_text().strip()

            def login(value):
                token = request('POST', '/auth/login', json={'username': 'admin', 'password': value})
                client.headers['Authorization'] = 'Bearer ' + token['access_token']

            try:
                login(pwd)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code != 401:
                    raise
                initial = 'admin123!'
                login(initial)
                request('POST', '/auth/change-password', json={'current_password': initial, 'new_password': pwd})
                login(pwd)
            result = request('POST', '/auth/api-keys', json={'name': 'SRec', 'access_level': 'full'})
            secret(key, result['api_key'])
        client.headers['Authorization'] = 'Bearer ' + key.read_text().strip()
        config = request('GET', '/config/global')
        if any(config.get(k) for k in ('pipeline', 'paired_segment_pipeline', 'session_complete_pipeline')):
            raise SystemExit('发现已有工作流，请使用独立的 rust-srec 数据目录')
        # Preserve one original per segment. Only SRec edits and publishes recordings.
        values = dict(output_folder=str(output_root(root) / '{session_id}'),
                      output_filename_template='%Y%m%d-%H%M%S-%i', record_danmu=True,
                      auto_thumbnail=False, danmu_statistics='{"enabled":false}',
                      max_download_duration_secs=3600, min_segment_size_bytes=0,
                      max_concurrent_cpu_jobs=1, max_concurrent_io_jobs=1,
                      max_concurrent_uploads=1, streamer_check_delay_ms=45000,
                      output_retention_delete_files=False, output_retention_days=0,
                      gpu_health_probe_interval_secs=3600)
        config = request('PATCH', '/config/global', json=values)
        if any(config.get(k) != v for k, v in values.items()):
            raise SystemExit('引擎配置未完整生效，请检查版本和目录')
        print('已连接 rust-srec', VERSION)
        return config


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=RUNTIME / 'rust-srec')
    parser.add_argument('--port', type=int, default=12555)
    args = parser.parse_args()
    setup(args.root.resolve(), args.port)

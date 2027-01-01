#!/usr/bin/env python3
"""First installation only. Keep build and service management in the existing scripts."""
import argparse
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

CODE = Path(__file__).resolve().parents[1]
ROOT = CODE.parent
RUNTIME = ROOT / 'runtime'
OUTPUT = RUNTIME / 'rust-srec/output'
CONFIG = RUNTIME / 'service.env'
UNITS = ('rust-srec', 'live-study', 'bili-worker')


def networks(value):
    allowed = ['127.0.0.0/8']
    private = [ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')]
    for token in value.split(','):
        try:
            net = ipaddress.IPv4Network(token.strip())
        except ValueError:
            raise SystemExit(f'无效的 IPv4 网段 {token!r}，请使用网络地址，例如 192.168.10.0/24')
        if not net.is_loopback and not any(net.subnet_of(n) for n in private):
            raise SystemExit(f'管理后台免登录，请只允许可信内网网段，不能使用 {net}')
        if str(net) not in allowed:
            allowed.append(str(net))
    return ','.join(allowed)


def storage(value):
    path = Path(value)
    if not path.is_absolute() or not re.fullmatch(r'/[\w./-]+', str(path)) or path.resolve() != path:
        raise SystemExit(f'请使用不含空格、符号链接和 .. 的绝对路径：{path}')
    if path.is_relative_to('/tmp') or path.is_relative_to('/var/tmp'):
        raise SystemExit('服务使用独立的临时目录，请将录播存放在持久目录')
    return path


def check_storage(archive, output):
    if archive.is_relative_to(output) or output.is_relative_to(archive):
        raise SystemExit('原片与归档目录不能相同或互相包含')
    reserved = (CODE, ROOT / 'models', ROOT / 'releases', ROOT / 'vendor', RUNTIME)
    for path in (archive, output):
        default_output = path == output == OUTPUT
        if ROOT.is_relative_to(path) or (not default_output and any(path.is_relative_to(p) for p in reserved)):
            raise SystemExit(f'录播目录与程序或运行数据冲突：{path}')
        parent = next(p for p in (path, *path.parents) if p.exists())
        if not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
            raise SystemExit(f'ubuntu 无法写入 {parent}，请检查挂载点与目录权限')
        if path == archive and shutil.disk_usage(parent).free <= 50 * 2**30:
            print('注意：归档盘可用空间必须超过 50 GiB，处理队列才会运行。')


def check_host():
    if CODE.name != 'code' or not re.fullmatch(r'/[a-zA-Z0-9_./-]+', str(ROOT)):
        raise SystemExit('请将仓库克隆到工作区的 code/ 下，工作区路径仅用英文、数字、点、下划线和连字符')
    if pwd.getpwuid(os.getuid()).pw_name != 'ubuntu' or not os.access(ROOT, os.W_OK):
        raise SystemExit('请使用有工作区写权限和 sudo 权限的 ubuntu 用户，不要用 sudo 执行整个脚本')
    release = platform.freedesktop_os_release()
    if (release['ID'] != 'ubuntu' or release['VERSION_ID'] != '24.04' or platform.machine() != 'aarch64'
            or 'asimddp' not in Path('/proc/cpuinfo').read_text().split()):
        raise SystemExit('当前安装脚本需要 Ubuntu 24.04 ARM64 和支持 dotprod 的处理器')
    commands = 'git python3 node npm cmake g++ make curl tar xz sha256sum sudo systemctl hostname'
    missing = [cmd for cmd in commands.split() if not shutil.which(cmd)]
    if sys.version_info[:2] != (3, 12) or not importlib.util.find_spec('ensurepip'):
        missing.append('Python 3.12 + python3.12-venv')
    if missing:
        raise SystemExit('缺少部署依赖：' + '、'.join(missing))
    if not subprocess.check_output(['node', '--version'], text=True).startswith('v22.'):
        raise SystemExit('请使用 Node.js 22')
    subprocess.run(['git', 'rev-parse', '--verify', 'HEAD'], cwd=CODE, check=True, stdout=subprocess.DEVNULL)


def check_installation():
    for unit in (*UNITS, 'bili-study', 'bili-recorder'):
        state = subprocess.check_output(['systemctl', 'show', '--property=LoadState', '--value',
                                         unit + '.service'], text=True).strip()
        if state != 'not-found':
            raise SystemExit(f'已有 {unit}.service，已停止首次部署。请按部署指南维护或迁移现有服务。')
    for path in (RUNTIME / 'library.sqlite3', RUNTIME / 'rust-srec/engine.db', ROOT / 'releases/current'):
        if path.exists():
            raise SystemExit(f'已有安装数据 {path}，请按部署指南检查现有安装或继续未完成的安装')
    for host, port in [('0.0.0.0', 8787), ('127.0.0.1', 12555)]:
        with socket.socket() as sock:
            try:
                sock.bind((host, port))
            except OSError as exc:
                raise SystemExit(f'端口 {port} 不可用：{exc}')


def verify():
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(30):
        try:
            with client.open('http://127.0.0.1:8787/api/status', timeout=2) as response:
                status = json.load(response)
            if status['engine'] == 'rust-srec' and all(status[k] for k in ('recorder', 'whisper', 'model')):
                for unit in UNITS:
                    subprocess.run(['systemctl', 'is-active', '--quiet', unit + '.service'], check=True)
                return
        except (OSError, KeyError, ValueError, subprocess.CalledProcessError):
            pass
        time.sleep(1)
    raise SystemExit('服务已注册，但未通过启动检查。请运行 ./scripts/service.sh status 并查看服务日志。')


def main():
    parser = argparse.ArgumentParser(description='SRec 首次部署（Ubuntu 24.04 ARM64）')
    parser.add_argument('--check', action='store_true', help='只检查环境并显示路径，不下载、不写文件、不启动服务')
    parser.add_argument('--archive', default=str(ROOT / 'archive'), help='回放和资料目录，默认工作区/archive')
    parser.add_argument('--recordings', default=str(OUTPUT), help='原片目录，默认工作区/runtime/rust-srec/output')
    parser.add_argument('--networks', default='192.168.1.0/24,192.168.31.0/24', help='允许访问的 IPv4 内网网段，用逗号分隔')
    args = parser.parse_args()
    archive, output = storage(args.archive), storage(args.recordings)
    allowed = networks(args.networks)
    config = f'BILI_ARCHIVE={archive}\nSREC_OUTPUT={output}\nBILI_NETWORKS={allowed}\n'
    print(f'工作区 {ROOT}\n服务配置 {CONFIG}\n原片和弹幕 {output}\n回放和资料 {archive}\n允许访问 {allowed}', flush=True)
    check_storage(archive, output)
    check_host()
    check_installation()
    if CONFIG.is_symlink() or (CONFIG.exists() and CONFIG.read_text() != config):
        raise SystemExit(f'已有不同的配置 {CONFIG}，不会覆盖。请核对参数或按指南分步安装。')
    if args.check:
        print('部署前检查通过。尚未验证 sudo 授权和下载地址。')
        return

    subprocess.run(['sudo', '-v'], check=True)
    for path in (RUNTIME, archive, output):
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not CONFIG.exists():
        with CONFIG.open('x') as f:
            f.write(config)
    print('正在准备程序、模型和网站…', flush=True)
    subprocess.run(['./scripts/prepare.sh'], cwd=CODE, check=True)
    print('正在注册并启动服务…', flush=True)
    subprocess.run(['./scripts/service.sh', 'install'], cwd=CODE, check=True)
    verify()
    print('部署完成。本机访问 http://127.0.0.1:8787/')
    nets = [ipaddress.ip_network(n) for n in allowed.split(',')]
    addresses = [ip for ip in subprocess.check_output(['hostname', '-I'], text=True).split()
                 if any(ipaddress.ip_address(ip) in net for net in nets)]
    for ip in addresses:
        print(f'局域网访问 http://{ip}:8787/')
    if not addresses:
        print('当前没有匹配的内网地址，请按部署指南修改 BILI_NETWORKS。')


if __name__ == '__main__':
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f'部署未完成：{exc}。请按部署指南检查失败步骤。')

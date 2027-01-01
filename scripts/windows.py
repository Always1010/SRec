"""Manage a native, per-workspace SRec instance from the project's Windows venv."""
import argparse
import hashlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from . import artifacts, deploy
from .windows_install import BIN, CODE, PYTHON, ROOT, RUNTIME, build_web

STATE = RUNTIME / 'rust-srec'
LOG = RUNTIME / 'logs/windows.log'
NAME = 'SRec-' + hashlib.sha256(str(ROOT).casefold().encode()).hexdigest()[:16]


def assignments(file, expected):
    values = {}
    for line in file.read_text(encoding='utf-8-sig').splitlines():
        if not line or line.startswith('#'):
            continue
        key, _, value = line.partition('=')
        if key not in expected or not value or key in values:
            raise SystemExit(f'配置项无效或重复，请检查 {file}')
        values[key] = value
    if values.keys() != expected:
        raise SystemExit(f'配置项不完整，请检查 {file}')
    return values


def environment():
    config = assignments(deploy.CONFIG, {'BILI_ARCHIVE', 'SREC_OUTPUT', 'BILI_NETWORKS'})
    archive, output = map(deploy.storage, (config['BILI_ARCHIVE'], config['SREC_OUTPUT']))
    deploy.check_storage(archive, output)
    config['BILI_NETWORKS'] = deploy.networks(config['BILI_NETWORKS'])
    return dict(os.environ, **config, SREC_ENGINE='rust-srec', SREC_PORT='12555',
                BILI_ROOT=str(ROOT), PYTHONUTF8='1', OMP_NUM_THREADS='2')


def engine_environment(env):
    secrets = assignments(STATE / 'engine.env', {'JWT_SECRET', 'SESSION_SECRET'})
    return dict(env, **secrets, DATABASE_URL='sqlite://engine.db', OUTPUT_DIR=env['SREC_OUTPUT'],
                RUST_SREC_OUTPUT_ROOTS=env['SREC_OUTPUT'], LOG_DIR=str(STATE / 'logs'),
                API_BIND_ADDRESS='127.0.0.1', API_PORT='12555', RUST_LOG='warn',
                RUST_SREC_SHUTDOWN_TIMEOUT_SECS='30', PATH=str(BIN) + os.pathsep + env['PATH'])


def event(suffix, create=False):
    import win32event
    import pywintypes
    name = 'Global\\' + NAME + '-' + suffix
    if create:
        return win32event.CreateEvent(None, True, False, name)
    try:
        return win32event.OpenEvent(0x00100002, False, name)  # SYNCHRONIZE | EVENT_MODIFY_STATE
    except pywintypes.error as exc:
        if exc.winerror != 2:
            raise
        return None


def supervise():
    import win32api
    import win32event
    import win32job

    stop = event('stop', create=True)
    if win32api.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        raise SystemExit('该工作区已在运行')
    ready = event('ready', create=True)
    deploy.check_ports()
    env = environment()
    for key in ('BILI_ARCHIVE', 'SREC_OUTPUT'):
        Path(env[key]).mkdir(parents=True, exist_ok=True)

    # Descendants (including FFmpeg) must not outlive the supervisor after a crash.
    job = win32job.CreateJobObject(None, None)
    info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    info['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
    children = {}

    def spawn(name, command, cwd=CODE, settings=env):
        import win32con
        child = subprocess.Popen(command, cwd=cwd, env=settings, stdin=subprocess.DEVNULL,
                                 stdout=sys.stdout, stderr=sys.stderr)
        children[name] = child
        try:
            handle = win32api.OpenProcess(win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE,
                                          False, child.pid)
            win32job.AssignProcessToJobObject(job, handle)
        except Exception:
            child.kill()
            raise

    def check():
        for name, child in children.items():
            if child.poll() is not None:
                raise SystemExit(f'{name} 意外退出，退出码 {child.returncode}')

    try:
        spawn('rust-srec', [ROOT / (artifacts.ENGINE + '.exe')], STATE, engine_environment(env))
        subprocess.run([PYTHON, '-m', 'backend.rust_setup'], cwd=CODE, env=env, check=True, timeout=120)
        check()
        spawn('live-study', [PYTHON, '-m', 'uvicorn', 'backend.app:app', '--no-proxy-headers',
                             '--host', '0.0.0.0', '--port', '8787', '--no-access-log'])
        spawn('bili-worker', [PYTHON, '-m', 'backend.worker'])
        deploy.verify(check)
        win32event.SetEvent(ready)
        while win32event.WaitForSingleObject(stop, 1000) == win32event.WAIT_TIMEOUT:
            check()
    finally:
        win32event.ResetEvent(ready)
        # Only the private console created by start() receives Ctrl+C.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        if children:
            os.kill(0, signal.CTRL_C_EVENT)
            deadline = time.monotonic() + 40
            while any(p.poll() is None for p in children.values()) and time.monotonic() < deadline:
                time.sleep(.2)
        job.Close()


def start():
    import win32event
    if event('stop'):
        raise SystemExit('该工作区已启动，请先查看状态')
    LOG.parent.mkdir(parents=True, exist_ok=True)
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    with LOG.open('ab') as log:
        child = subprocess.Popen([PYTHON, '-X', 'utf8', '-m', 'scripts.windows', '_run'],
                                 cwd=CODE, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                 creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=startup,
                                 env=dict(os.environ, SREC_PRIVATE_CONSOLE='1'))
    for _ in range(240):
        if child.poll() is not None:
            raise SystemExit(f'启动失败，请检查 {LOG}')
        ready = event('ready')
        if ready and win32event.WaitForSingleObject(ready, 0) == 0:
            print('SRec 已启动。本机访问 http://127.0.0.1:8787/')
            return
        time.sleep(1)
    raise SystemExit(f'等待启动超时，请检查状态和 {LOG}')


def stop_instance():
    import win32event
    handle = event('stop')
    if handle is None:
        print('SRec 未运行')
        return
    win32event.SetEvent(handle)
    handle.Close()
    for _ in range(180):
        if not event('stop'):
            print('SRec 已停止')
            return
        time.sleep(1)
    raise SystemExit(f'尚未停止，请检查 {LOG}')


def autostart(enable):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Run',
                        0, winreg.KEY_SET_VALUE) as key:
        if enable:
            command = subprocess.list2cmdline([os.environ['ComSpec'], '/d', '/c', CODE / 'srec.cmd', 'start'])
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass
    print('已开启当前用户登录自启' if enable else '已关闭当前用户登录自启')


def main():
    if sys.platform != 'win32':
        raise SystemExit('该命令仅用于 Windows')
    import win32event
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['start', 'stop', 'status', 'enable', 'disable',
                                           'backup', 'reindex', 'build-web', '_run'])
    action = parser.parse_args().action
    if action == '_run':
        if os.environ.pop('SREC_PRIVATE_CONSOLE', '') != '1':
            raise SystemExit('请使用 srec.cmd start')
        supervise()
    elif action == 'start':
        start()
    elif action == 'stop':
        stop_instance()
    elif action == 'status':
        ready = event('ready')
        if ready and win32event.WaitForSingleObject(ready, 0) == 0:
            print('SRec 正在运行。本机访问 http://127.0.0.1:8787/')
        else:
            raise SystemExit('正在启动或停止' if event('stop') else 'SRec 未运行')
    elif action in ('enable', 'disable'):
        autostart(action == 'enable')
    elif action == 'build-web':
        build_web()
    else:
        subprocess.run([PYTHON, '-m', 'backend.maintenance', action], cwd=CODE, env=environment(), check=True)


if __name__ == '__main__':
    main()

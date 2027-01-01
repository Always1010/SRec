"""Migrate only subscriptions, keeping existing archives, IDs and rollback data in place."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3

from . import common, douyin, recorder, rust_engine as engine


def idle():
    with common.db() as c:
        if c.execute("SELECT 1 FROM jobs WHERE status IN ('collecting','running','queued')").fetchone():
            raise SystemExit('录制或处理任务尚未结束，请稍后切换')
    rooms = recorder.bili_rooms() + douyin.rooms()
    if any(r['live'] or r['recording'] for r in rooms):
        raise SystemExit('直播间正在开播或录制，请稍后切换')
    return rooms


def backup(folder):
    os.umask(0o077)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with common.db() as src, closing(sqlite3.connect(folder / 'library.sqlite3')) as dest:
        src.backup(dest)
        if dest.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise SystemExit('数据库备份校验失败')
    for src in common.REC.glob('config*.json'):
        shutil.copy2(src, folder / src.name)
    env = common.RUNTIME / 'service.env'
    if env.exists():
        shutil.copy2(env, folder / 'service.env')


def stage():
    common.init()
    rooms = idle()
    known = {(r['platform'], r['rid']): r for r in engine.bindings()}
    keys = {(r['platform'], str(r['room_id'])) for r in rooms}
    if set(known) - keys:
        raise SystemExit('新旧监控名单不一致，请核对后再切换')
    for r in rooms:
        platform, rid = r['platform'], str(r['room_id'])
        data = engine.probe(platform, rid)
        if data['is_live']:
            raise SystemExit('新引擎检测到正在开播，请稍后切换')
        previous = known.get((platform, rid))
        if previous:
            remote = engine.get('/streamers/' + previous['id'])
            engine._check(previous, remote)
            if remote['enabled']:
                raise SystemExit('已绑定房间仍在监控，暂停重复迁移')
            danmaku = previous['danmaku'] if platform == 'douyin' else r['danmaku']
            engine.edit(platform, rid, dict(quality='default' if r['inherit_quality'] else r['quality'],
                                            danmaku=bool(danmaku)))
            engine._update(previous, mode='staged', auto=r['auto'], offline=0, error='')
        else:
            engine.add(platform, rid, name=r['name'] or data.get('artist') or rid,
                       quality=None if r['inherit_quality'] else r['quality'], auto=r['auto'], staged=True,
                       danmaku=r['danmaku'] if platform == 'bilibili' else common.settings()['danmaku'])
    upstream = {r['id']: r for r in engine.items('/streamers')}
    expected = engine.bindings()
    if set(upstream) != {r['id'] for r in expected} or any(r['enabled'] for r in upstream.values()):
        raise SystemExit('引擎中存在额外监控或房间已启用，未切换')
    for row in expected:
        engine._check(row, upstream[row['id']])
    print(f'已核对 {len(expected)} 个监控，当前均未启用')


def check_rollback():
    if any(r['group'] == 'live' for r in engine.items('/streamers')) or any(engine.items('/sessions', active_only=True)):
        raise SystemExit('当前仍有直播或录制场次，暂不回退')
    with common.db() as c:
        if c.execute("SELECT 1 FROM jobs WHERE status IN ('running','collecting','queued')").fetchone():
            raise SystemExit('请等待处理队列结束后再回退')


def deactivate():
    # A later migration must never start two collectors for the same room.
    check_rollback()
    for row in engine.bindings():
        path = '/streamers/' + row['id']
        engine._check(row, engine.get(path))
        engine.request('PUT', path, body={'enabled': False})
        engine._update(row, mode='staged')


def activate():
    for row in engine.bindings():
        if row['mode'] != 'staged':
            continue
        path = '/streamers/' + row['id']
        engine._check(row, engine.get(path))
        engine.request('PUT', path, body={'enabled': bool(row['auto'])})
        engine._update(row, mode='normal')
    print('监控名单已启用')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['idle', 'backup', 'stage', 'activate', 'deactivate', 'check-rollback'])
    parser.add_argument('folder', type=Path, nargs='?')
    args = parser.parse_args()
    if args.action == 'backup':
        if not args.folder:
            parser.error('请指定备份目录')
        backup(args.folder)
    else:
        {'stage': stage, 'idle': idle, 'activate': activate, 'deactivate': deactivate, 'check-rollback': check_rollback}[args.action]()

"""Online SQLite backup and non-destructive library index repair."""
import argparse
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime

from .common import ARCHIVE, RUNTIME, TZ, db, init
from .library import publish, read_info

def backup():
    folder=RUNTIME/'backups'
    folder.mkdir(mode=0o700,exist_ok=True)
    output=folder/(datetime.now(TZ).strftime('%Y-%m-%d')+'.sqlite3')
    if output.exists(): return output
    temp=output.with_suffix('.partial')
    with db() as src, closing(sqlite3.connect(temp)) as dest:
        src.backup(dest,pages=256)
        if dest.execute('PRAGMA quick_check').fetchone()[0]!='ok':
            raise RuntimeError('数据库备份验证失败')
    temp.chmod(0o600)
    temp.replace(output)
    for old in sorted(folder.glob('????-??-??.sqlite3'))[:-7]:
        old.unlink()
    return output

def reindex():
    count=0
    for path in ARCHIVE.glob('*/*/场次.json'):
        folder=path.parent
        if any(f.resolve()!=f or not f.is_file() for f in
               (path,folder/'info.json',folder/'视频.mp4')):
            continue
        try:
            info=read_info(folder)
            materials=['视频.srt','文稿.md'] if info.get('transcribed',True) else []
            if info.get('summarized'):
                materials.append('总结.md')
            if any(f.resolve()!=f or not f.is_file() for f in (folder/name for name in materials)):
                continue
            meta=json.loads(path.read_text(encoding='utf-8'))
            if not re.fullmatch('[0-9a-f]{24}',meta['id']):
                raise ValueError('场次 ID 无效')
            with db() as c:
                existing=c.execute('SELECT folder,status FROM videos WHERE id=?',(meta['id'],)).fetchone()
            if existing and (ARCHIVE/existing[0]!=folder or existing[1]!='ready'):
                raise ValueError('路径冲突或任务未完成')
            publish(meta,folder,info,'ready')
            count+=1
        except (KeyError,ValueError,TypeError,sqlite3.Error,OSError) as error:
            print('跳过',folder,error)
    return count

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('action',choices=['backup','reindex'])
    args=cli.parse_args()
    init()
    print('备份',backup())
    if args.action=='reindex':
        print('已重建场次',reindex())

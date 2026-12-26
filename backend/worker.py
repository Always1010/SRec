"""Single low-priority consumer. Only this process cleans up validated sources."""
import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import time
from datetime import datetime
from pathlib import Path

from .common import ARCHIVE, BIN, MODELS, REC, RUNTIME, db, encode, init, now, settings
from .library import inside, publish, read_info
from .queue import scan
from fastapi import HTTPException
from .recorder import bili_rooms
from . import douyin

log=logging.getLogger('worker')

def clean(text):
    return re.sub(r'[\x00-\x1f<>:"/\\|?*]', '_', text).strip(' .')[:65] or '直播'

def claim():
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        task=c.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY updated_at LIMIT 1").fetchone()
        if not task: return None
        job=dict(task)
        if not job['folder']:
            stamp=datetime.fromisoformat(job['started_at']).strftime('%Y-%m-%d_%H-%M-%S')
            rel=clean(job['owner'])+'/'+clean(job['title'])+'_'+stamp
            if inside(ARCHIVE,rel).exists() or c.execute('SELECT 1 FROM jobs WHERE folder=?',(rel,)).fetchone():
                rel+='_'+job['id'][:8]
            job['folder']=rel
        c.execute("""UPDATE jobs SET folder=?,status='running',stage='准备处理',updated_at=?
            WHERE id=?""",(job['folder'],now(),job['id']))
    return job

def update(job,status,stage,progress,error=''):
    with db() as c:
        c.execute('UPDATE jobs SET status=?,stage=?,progress=?,error=?,updated_at=? WHERE id=?',
            (status,stage,progress,error,now(),job['id']))
        if status in ('failed','review'):
            c.execute("UPDATE videos SET status='failed' WHERE id=? AND status='processing'",(job['id'],))

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').digest()

def copy_atomic(source,dest):
    """Keep partially copied files out of the library and verify the full copy."""
    dest.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as tmp:
        tmpname=Path(tmp.name)
    try:
        shutil.copyfile(source,tmpname)
        if digest(tmpname)!=digest(source):
            raise IOError('归档校验失败')
        tmpname.chmod(0o644)
        tmpname.replace(dest)
    finally:
        tmpname.unlink(missing_ok=True)

def deliver(job,stage,folder,info,completed,delivered):
    if folder.is_symlink() or folder.parent.is_symlink():
        raise ValueError('归档目录不可为符号链接')
    folder.mkdir(parents=True,exist_ok=True)
    if (folder/'场次.json').exists():
        existing=json.loads(inside(folder,'场次.json').read_text())
        if existing['id']!=job['id']: raise ValueError('该场次目录已经被占用')
    meta={k:job[k] for k in ['id','title','owner','started_at','room_id']}
    (stage/'场次.json').write_text(encode(meta),encoding='utf-8')
    files=sorted(stage.rglob('*'),key=lambda p:p.name=='info.json')
    for path in files:
        if not path.is_file() or path.is_symlink(): continue
        rel=str(path.relative_to(stage))
        dest=inside(folder,rel)
        if dest!=folder/rel: raise ValueError('归档文件不能链接到其他路径')
        stat=path.stat()
        token=(stat.st_mtime_ns,stat.st_size)
        if delivered.get(rel)!=token or not dest.is_file():
            copy_atomic(path,dest)
            delivered[rel]=token
    if not (folder/'视频.mp4').stat().st_size or read_info(folder)['duration']!=info['duration']:
        raise ValueError('成品视频或元数据校验失败')
    publish(meta,folder,info,'ready' if completed else 'processing')

def execute(job):
    import processor
    key=job['id']
    cfg=settings()|dict(bin_dir=str(BIN),models_dir=str(MODELS))
    folder=ARCHIVE/job['folder']
    if inside(ARCHIVE,job['folder'])!=folder:
        raise ValueError('请检查归档目录')
    with db() as c:
        clips=c.execute('SELECT * FROM clips WHERE job_id=? ORDER BY path',(key,)).fetchall()
    sources=[inside(REC,r['path']) for r in clips]
    mode=job['mode']
    def ready_for_cleanup():
        for r,p in zip(clips,sources):
            if not p.exists(): continue
            if p!=REC/r['path'] or p.stat().st_size!=r['bytes'] or p.suffix!='.flv':
                return False
            if p.with_suffix('.xml').exists() and not (folder/'原始弹幕'/f'{sources.index(p)+1:04d}.xml').is_file():
                return False
        return True

    delivered={}
    with tempfile.TemporaryDirectory(prefix=key+'-',dir=RUNTIME/'processing') as tmp:
        stage=Path(tmp)/'output'
        stage.mkdir()
        if mode!='all':
            # A retry never touches the published files until it succeeds.
            for path in folder.rglob('*'):
                if path.is_file() and not path.is_symlink() and path.resolve()==path:
                    rel=path.relative_to(folder)
                    if path.name not in ('视频.mp4','视频.srt','info.json','文稿.md','总结.md','场次.json'):
                        continue
                    shutil.copyfile(path,stage/rel)
                    s=(stage/rel).stat()
                    delivered[str(rel)]=(s.st_mtime_ns,s.st_size)
            if mode=='summary': cfg['ai']=True
        state={'stage':None,'published':set()}
        def report(label,pct):
            if settings()['paused']:
                raise InterruptedError('任务暂停')
            if state['stage']!=(label,pct):
                update(job,'running',label,int(pct))
                state['stage']=(label,pct)
            if mode=='all' and pct in (55,80) and pct not in state['published']:
                deliver(job,stage,folder,read_info(stage),False,delivered)
                state['published'].add(pct)
        info=processor.process(sources,stage,cfg,report,mode=mode)
        deliver(job,stage,folder,info,True,delivered)
        required=['视频.mp4','弹幕.xml','视频.srt','文稿.md','info.json','场次.json','时间映射.json']
        if cfg['ai']: required.append('总结.md')
        if any(not inside(folder,f).stat().st_size for f in required):
            raise ValueError('归档缺少必要文件，保留原片')
        if digest(stage/'视频.mp4')!=digest(folder/'视频.mp4') or not ready_for_cleanup():
            raise processor.ReviewRequired('源文件变化或校验未通过，请检查归档')
        if any(p.exists() for p in sources):
            if (job['room_id'] in douyin.active() if job['room_id'] < 0 else
                    any(r['room_id']==job['room_id'] and r['recording'] for r in bili_rooms())):
                raise processor.ReviewRequired('主播已重新开播，暂时保留临时文件')
            for i,p in enumerate(sources,1):
                if not p.is_file(): continue
                xml=p.with_suffix('.xml')
                if xml.is_file() and digest(xml)!=digest(folder/'原始弹幕'/f'{i:04d}.xml'):
                    raise processor.ReviewRequired('原始弹幕与归档不匹配')
            for p in sources:
                p.unlink(missing_ok=True)
                p.with_suffix('.xml').unlink(missing_ok=True)
        update(job,'done','归档完成',100)

def main():
    from processor import ReviewRequired
    from .maintenance import backup
    logging.basicConfig(level=logging.WARNING)
    init()
    with db() as c:
        c.execute("UPDATE jobs SET status='queued',stage='恢复中' WHERE status='running'")
    next_backup=0
    while True:
        if time.monotonic()>=next_backup:
            next_backup=time.monotonic()+3600
            try:
                backup()
            except Exception:
                log.exception("备份失败，不影响录制和处理")
        try:
            try:
                active={r['room_id'] for r in bili_rooms() if r['recording']}
            except HTTPException:
                # Never finalize a Bilibili source when its recording state is unknown.
                scan(douyin.active(), douyin_only=True)
            else:
                scan(active | douyin.active())
            if not settings()['paused'] and shutil.disk_usage(ARCHIVE).free>50*2**30:
                job=claim()
                if job:
                    try:
                        execute(job)
                    except InterruptedError:
                        update(job,'queued','已暂停',0)
                    except ReviewRequired as e:
                        update(job,'review','需要检查',0,str(e)[:500])
                    except Exception as e:
                        log.exception("处理失败 %s",job['id'])
                        update(job,'failed','处理失败',0,str(e)[:500])
                    continue
        except Exception:
            log.exception("等待下一次队列扫描")
        time.sleep(15)

if __name__=='__main__':
    main()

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
from pathlib import Path, PureWindowsPath

from .common import ARCHIVE, BIN, MODELS, REC, RUNTIME, db, encode, init, may_remove_originals, now, settings
from .library import inside, publish, read_info
from .queue import scan
from fastapi import HTTPException
from .recorder import bili_rooms
from . import douyin
from . import rust_engine, rust_ingest

log=logging.getLogger('worker')

def clean(text):
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*]', '_', text).strip(' .')[:65].rstrip(' .') or '直播'
    if os.name == 'nt':
        # Leave room for the timestamp, metadata and staging filenames on NTFS.
        name = name.encode('utf-16-le')[:130].decode('utf-16-le', errors='ignore').rstrip(' .')
        if PureWindowsPath(name).is_reserved():
            name = '_' + name
    return name

def claim():
    engine='rust-srec' if rust_engine.enabled() else 'legacy'
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        task=c.execute("""SELECT * FROM jobs WHERE status='queued'
                         AND (engine=? OR mode IN ('subtitle','summary')) ORDER BY updated_at LIMIT 1""",
                       (engine,)).fetchone()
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
        existing=json.loads(inside(folder,'场次.json').read_text(encoding='utf-8'))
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
    if job.get('quality'):
        cfg['quality']=job['quality']
    folder=ARCHIVE/job['folder']
    if inside(ARCHIVE,job['folder'])!=folder:
        raise ValueError('请检查归档目录')
    with db() as c:
        clips=c.execute('SELECT * FROM clips WHERE job_id=? ORDER BY path',(key,)).fetchall()
    mode=job['mode']
    rust=job.get('engine','legacy')=='rust-srec'
    if mode!='all':
        # Published-video retries work across engine changes and never inspect,
        # connect to, or clean up either recorder's raw files.
        sources,xml_sources=[],[]
    elif rust:
        sources,xml_sources=rust_ingest.job_sources(key)
    else:
        sources=[inside(REC,r['path']) for r in clips]
        xml_sources=[p.with_suffix('.xml') if p.with_suffix('.xml').is_file() else None for p in sources]
    inputs = sources + [p for p in xml_sources if p]
    identities = {p:rust_ingest.fingerprint(p) for p in inputs}
    source_hashes = {str(p):digest(p) for p in inputs}

    delivered={}
    with tempfile.TemporaryDirectory(prefix=key+'-',dir=RUNTIME/'processing') as tmp:
        stage=Path(tmp)/'output'
        stage.mkdir()
        if rust and mode=='all':
            (stage/'来源.json').write_text(encode(dict(engine='rust-srec',
                segments=[dict(position=i,path=str(p),sha256=source_hashes[str(p)].hex(),
                    xml=str(xml) if xml else None,
                    xml_sha256=source_hashes[str(xml)].hex() if xml else None)
                    for i,(p,xml) in enumerate(zip(sources,xml_sources),1)])),encoding='utf-8')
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
            cfg.update(transcribe=True, ai=mode=='summary')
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
        info=(processor.process(sources,stage,cfg,report,mode=mode,xml_sources=xml_sources) if rust else
              processor.process(sources,stage,cfg,report,mode=mode))
        required=['视频.mp4','info.json']
        if cfg['transcribe']:
            required.extend(['视频.srt','文稿.md'])
            if cfg['ai']: required.append('总结.md')
        if any(not (stage/f).is_file() or not (stage/f).stat().st_size for f in required):
            raise ValueError('处理结果不完整，保留原片')
        deliver(job,stage,folder,info,True,delivered)
        required.extend(['弹幕.xml','场次.json','时间映射.json'])
        if any(not inside(folder,f).stat().st_size for f in required):
            raise ValueError('归档缺少必要文件，保留原片')
        if any(digest(stage/name)!=digest(folder/name) for name in required if (stage/name).is_file()):
            raise processor.ReviewRequired('归档文件校验失败，保留原片')
        if mode!='all':
            update(job,'done','学习资料已生成',100)
            return
        if rust:
            rust_ingest.job_sources(key)
            if digest(stage/'来源.json')!=digest(folder/'来源.json'):
                raise processor.ReviewRequired('来源清单归档校验失败，原片保留')
        else:
            for clip,source in zip(clips,sources,strict=True):
                if (source!=REC/clip['path'] or source.stat().st_size!=clip['bytes']
                        or source.suffix!='.flv' or source.with_suffix('.xml').exists() !=
                        (source.with_suffix('.xml') in identities)):
                    raise processor.ReviewRequired('录制分段或弹幕发生变化，原片保留')
        for i,xml in enumerate(xml_sources,1):
            if xml and digest(xml)!=digest(folder/'原始弹幕'/f'{i:04d}.xml'):
                raise processor.ReviewRequired('原始弹幕与归档不匹配，原片保留')
        if any(digest(path)!=source_hashes[str(path)] for path in inputs):
            raise processor.ReviewRequired('原片处理期间发生变化，原片保留')
    # All stages (including temporary workspace teardown) have succeeded.
    finish_archive(job, sources, identities, rust)


def finish_archive(job, sources, identities, rust):
    """Only remove verified video segments. Never recurse into an engine directory."""
    key = job['id']
    if job['keep_original'] or settings()['keep_original']:
        update(job,'done','归档完成（已保留原片）',100)
        return
    try:
        if rust:
            rust_ingest.confirm_cleanup(key, sources)
        elif (job['room_id'] in douyin.active() if job['room_id'] < 0 else
              any(r['room_id']==job['room_id'] and r['recording'] for r in bili_rooms())):
            raise ValueError('主播已重新开播')
        for path, identity in identities.items():
            if (path.resolve(strict=True)!=path or path.is_relative_to(ARCHIVE)
                    or rust_ingest.fingerprint(path)!=identity):
                raise ValueError('原片发生变化')
    except (HTTPException, OSError, ValueError, KeyError, TypeError):
        log.warning('场次 %s 无法安全清理，原片保留', key, exc_info=True)
        update(job,'review','归档完成，原片已保留',100,'无法确认录制状态或分段一致性，请检查原片')
        return

    # Commit the cleanup intent first. A crash must never cause this job to
    # restart from missing inputs or let a later scan collect replacement files.
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not may_remove_originals(c, job['started_at']):
            c.execute("UPDATE jobs SET status='done',stage='归档完成（已保留原片）',progress=100,updated_at=? WHERE id=?",
                      (now(),key))
            return
        changed = c.execute("""UPDATE jobs SET originals_removed=1,stage='归档完成，正在清理原片'
                               WHERE id=? AND status='running' AND mode='all' AND originals_removed=0
                               AND keep_original=0""", (key,))
        if not changed.rowcount:
            raise ValueError('任务状态已变化，停止清理')
    try:
        for path in sources:
            if path.resolve(strict=True)!=path or rust_ingest.fingerprint(path)!=identities[path]:
                raise ValueError('分段已变化')
            path.unlink()
    except (OSError, ValueError):
        log.warning('场次 %s 原片清理未完成', key, exc_info=True)
        update(job,'review','归档完成，原片清理中断',100,'请核对剩余原片，回放仍可使用')
        return
    update(job,'done','归档完成（已清理原片）',100)


def main():
    from processor import ReviewRequired
    from .maintenance import backup
    logging.basicConfig(level=logging.WARNING)
    init()
    with db() as c:
        c.execute("""UPDATE jobs SET status='review',stage='归档完成，原片清理中断',
                     error='请核对剩余原片，回放仍可使用',progress=100
                     WHERE status='running' AND originals_removed=1 AND mode='all'""")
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
                if rust_engine.enabled():
                    rust_ingest.scan()
                else:
                    try:
                        rooms=bili_rooms()
                        active={r['room_id'] for r in rooms if r['recording']}
                    except HTTPException:
                        # Never finalize a Bilibili source when its recording state is unknown.
                        scan(douyin.active(), douyin_only=True)
                    else:
                        scan(active | douyin.active(), qualities={r['room_id']:r['quality'] for r in rooms})
            except Exception:
                # Already accepted sources and published-video retries do not
                # depend on a recorder connection. Leave discovery to retry.
                log.exception('录制队列扫描失败，稍后自动补漏')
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

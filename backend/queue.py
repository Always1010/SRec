"""Idempotent event ingestion and recovery from missed file notifications."""
import hashlib
import re
import time
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from typing import Literal

from .common import REC, TZ, db, may_remove_originals, now, quality_name, settings
from .library import inside
from .recorder import Body

api=APIRouter()
# Built-in BililiveRecorder 2.x naming pattern, including its millisecond suffix.
PATTERN=re.compile(r"^(\d+)-([^/]+)/录制-\1-(\d{8}-\d{6}-\d{3})-(.*)\.flv$")

def job_key(session):
    return hashlib.sha256(session.encode()).hexdigest()[:24]

def register(path, session, rid, owner, title, started, closed):
    source=inside(REC,path)
    if source.suffix.lower()!='.flv' or source!=REC/path or len(Path(path).parts)!=2:
        raise HTTPException(400,'无效录制路径')
    key = job_key(session)
    stamp = time.time()
    size = source.stat().st_size if source.is_file() else 0
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        existing=c.execute('SELECT * FROM clips WHERE path=?',(path,)).fetchone()
        if existing:
            if closed and not existing['closed']:
                c.execute('UPDATE clips SET closed=1,stamp=?,bytes=? WHERE path=?',(stamp,size,path))
            return existing['job_id']
        prev=c.execute('SELECT * FROM jobs WHERE id=?',(key,)).fetchone()
        if prev and prev['status']!='collecting':
            # A truly late fragment should not change a completed timeline.
            key=job_key(session+path)
        c.execute("""INSERT OR IGNORE INTO jobs(id,room_id,title,owner,started_at,status,stage,
                     progress,updated_at,keep_original) VALUES(?,?,?,?,?,'collecting','正在录制',0,?,?)""",
                  (key,rid,title or '未命名直播',owner or str(rid),started,now(),not may_remove_originals(c,started)))
        c.execute("UPDATE jobs SET started_at=min(started_at,?),updated_at=? WHERE id=?",(started,now(),key))
        c.execute('INSERT INTO clips(path,job_id,closed,stamp,bytes) VALUES(?,?,?,?,?)',(path,key,closed,stamp,size))
    return key

@api.post('/internal/recorder')
def webhook(request:Request, event:dict):
    if request.client.host!='127.0.0.1':
        raise HTTPException(403)
    from . import rust_engine
    if rust_engine.enabled():
        raise HTTPException(409,'当前使用 rust-srec，旧引擎通知已停用')
    kind=event.get('EventType')
    if kind in ('FileOpening','FileClosed'):
        data=event['EventData']
        path=data['RelativePath'].replace('\\','/')
        found=PATTERN.fullmatch(path)
        started=(datetime.strptime(found[3],'%Y%m%d-%H%M%S-%f').replace(tzinfo=TZ).isoformat()
                 if found else event.get('EventTimestamp',now()))
        register(path,data['SessionId'],int(data['RoomId']),data.get('Name'),data.get('Title'),started,kind=='FileClosed')
    return {'ok':True}

def scan(active,quiet=100,*,douyin_only=False,qualities=None):
    """Wait for a full quiet window even after FileClosed; handle interrupted sessions."""
    default=settings()['quality']
    with db() as c:
        tracked={r['path']:r for r in c.execute("""SELECT clips.*,jobs.status,jobs.room_id
          FROM clips JOIN jobs ON jobs.id=clips.job_id""")}
    prior={}
    for source in ([] if douyin_only else sorted(REC.glob('*/*.flv'))):
        path=str(source.relative_to(REC))
        if source.is_symlink() or source.parent.is_symlink() or path in tracked:
            continue
        match=PATTERN.fullmatch(path)
        if not match: continue
        stat=source.stat()
        rid=int(match[1])
        if rid in active or time.time()-stat.st_mtime<quiet: continue
        dt=datetime.strptime(match[3],'%Y%m%d-%H%M%S-%f').replace(tzinfo=TZ)
        key='scan-'+path
        if rid in prior and abs(dt.timestamp()-prior[rid][0])<120:
            key=prior[rid][1]
        prior[rid]=(stat.st_mtime,key)
        register(path,key,rid,match[2],match[4],dt.isoformat(),True)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        for job in c.execute("SELECT id,room_id FROM jobs WHERE status='collecting' AND engine='legacy'").fetchall():
            if job['room_id'] in active or (douyin_only and job['room_id'] > 0): continue
            clips=c.execute("SELECT * FROM clips WHERE job_id=?",(job['id'],)).fetchall()
            if not clips: continue
            stable=True
            for clip in clips:
                path=inside(REC,clip['path'])
                if not path.exists():
                    stable=False
                    if time.time()-clip['stamp']>3600:
                        c.execute("UPDATE jobs SET status='failed',error='录制文件缺失',updated_at=? WHERE id=?",(now(),job['id']))
                    continue
                stat=path.stat()
                if stat.st_size!=clip['bytes']:
                    c.execute("UPDATE clips SET bytes=?,stamp=? WHERE path=?",(stat.st_size,time.time(),clip['path']))
                    stable=False
                if time.time()-max(clip['stamp'],stat.st_mtime)<quiet: stable=False
            if stable:
                rid=job['room_id']
                quality=(qualities or {}).get(rid,default)
                if rid < 0:
                    room=c.execute('SELECT quality FROM douyin_rooms WHERE id=?',(-rid,)).fetchone()
                    if room: quality=room['quality']
                c.execute("UPDATE jobs SET status='queued',stage='等待处理',quality=?,updated_at=? WHERE id=?",
                          (quality_name(quality),now(),job['id']))

@api.get('/api/jobs')
def jobs():
    with db() as c:
        return [dict(r, has_transcript=bool(r['has_transcript']), originals_removed=bool(r['originals_removed']))
                for r in c.execute("""SELECT j.id,j.title,j.owner,j.status,j.stage,j.progress,
         j.error,j.updated_at,j.originals_removed,v.id video_id,v.has_transcript FROM jobs j LEFT JOIN videos v ON v.id=j.id
         WHERE j.status!='collecting' ORDER BY j.updated_at DESC""")]

class Retry(Body):
    mode:Literal['all','subtitle','summary']='all'

@api.post('/api/jobs/{key}/retry')
def retry(key:str, data:Retry=Retry()):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        job=c.execute('SELECT * FROM jobs WHERE id=?',(key,)).fetchone()
        if not job: raise HTTPException(404,'任务不存在')
        if job['status'] not in ('done','failed','review'):
            raise HTTPException(409,'任务正在队列中')
        if data.mode=='all':
            if job['originals_removed']:
                raise HTTPException(409,'原片已清理，仍可从回放生成字幕、文稿和总结')
            from . import rust_engine
            current='rust-srec' if rust_engine.enabled() else 'legacy'
            if job['engine']!=current:
                raise HTTPException(409,'请先切换到该场次的录制引擎，再重新处理原视频；字幕和总结可直接重试')
            if job['engine']=='rust-srec':
                # Re-ingest the entire latest session after a quiet window. This
                # also recovers late persisted segments without editing an old
                # published timeline in place.
                c.execute("UPDATE rust_sessions SET snapshot='',stable_since=0,error='',checked_at=NULL WHERE job_id=?",(key,))
                c.execute('DELETE FROM rust_segments WHERE session_id IN (SELECT id FROM rust_sessions WHERE job_id=?)',(key,))
                c.execute("""UPDATE jobs SET status='collecting',stage='等待重新接入完整场次',
                  progress=0,error='',updated_at=?,mode='all' WHERE id=?""",(now(),key))
                return {'ok':True}
            else:
                sources=[inside(REC,r[0]) for r in c.execute('SELECT path FROM clips WHERE job_id=?',(key,))]
            if not sources or any(not p.is_file() for p in sources):
                raise HTTPException(409,'原视频已按归档策略清理，可单独重新生成字幕或总结')
        else:
            video=c.execute("SELECT has_transcript FROM videos WHERE id=?",(key,)).fetchone()
            if not video:
                raise HTTPException(409,'请先完成视频处理')
            if data.mode=='summary' and not video['has_transcript']:
                raise HTTPException(409,'请先生成字幕和文稿，再生成 AI 总结')
        c.execute("""UPDATE jobs SET status='queued',stage='等待重试',progress=0,error='',updated_at=?,
            mode=? WHERE id=?""",(now(),data.mode,key))
    return {'ok':True}

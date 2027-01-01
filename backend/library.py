"""Searchable library. Only explicitly named finished media are served."""
import json
import re
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import Field

from .common import db, ARCHIVE, encode, now
from .recorder import Body

api = APIRouter()
FILES = dict(video="视频.mp4", subtitle="视频.srt", transcript="文稿.md", summary="总结.md", xml="弹幕.xml")
COVER = "封面.jpg"
ARRAYS = ("chapters", "segments", "danmaku", "questions", "points", "thumbnails")

def inside(root:Path, name:str):
    dest = (root / name).resolve()
    if not dest.is_relative_to(root) or dest == root:
        raise HTTPException(404,"文件路径无效")
    return dest

def read_info(folder):
    return json.loads(inside(folder,'info.json').read_text(encoding='utf-8'))

def material_available(info, name):
    # Older archives have no stage flags. A new full render may supersede
    # files left from a different timeline; never offer those for download.
    if name in (FILES['subtitle'], FILES['transcript']):
        return info.get('transcribed', True)
    if name == FILES['summary']:
        return info.get('summarized', True)
    return True

def index_rows(vid, title, info):
    yield vid,'title',0,title
    yield vid,'summary',0,info.get('summary','')
    for tag in info.get('tags',[]):
        yield vid,'tag',0,tag
    for field,kind,keys in [
            ('chapters','chapter',('title','summary')),('questions','question',('question','answer')),
            ('points','summary',('text',)),('segments','segment',('text',)),('danmaku','danmaku',('text',))]:
        for entry in info.get(field,[]):
            yield vid,kind,entry['time'],' '.join(entry.get(k,'') for k in keys)

def publish(meta, folder, info, status):
    vid = meta['id']
    with db() as c:
        c.execute("""INSERT INTO videos(id,room_id,owner,title,started_at,folder,duration,tags,summary,status)
            VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET duration=excluded.duration,
            tags=excluded.tags,summary=excluded.summary,status=excluded.status,folder=excluded.folder""",
            (vid,meta['room_id'],meta['owner'],meta['title'],meta['started_at'],
             str(folder.relative_to(ARCHIVE)),info['duration'],encode(info.get('tags',[])),
             info.get('summary',''),status))
        has_text = material_available(info, FILES['transcript']) and (folder / FILES['transcript']).is_file()
        c.execute('UPDATE videos SET has_transcript=? WHERE id=?', (has_text, vid))
        c.execute('INSERT OR REPLACE INTO questions VALUES(?,?)',(vid,encode(info.get('questions',[]))))
        c.execute('DELETE FROM search WHERE video_id=?',(vid,))
        c.executemany('INSERT INTO search VALUES(?,?,?,?)',index_rows(vid,meta['title'],info))

def video_row(vid):
    with db() as c:
        row = c.execute('SELECT * FROM videos WHERE id=?',(vid,)).fetchone()
    if not row:
        raise HTTPException(404,'没有找到这场录播')
    return row

def url(vid, filename):
    return '/media/'+vid+'/'+quote(filename)

def summary(row):
    item = dict(row)
    item.pop("folder")
    item.update(has_transcript=bool(row['has_transcript']), tags=json.loads(row['tags']),favorite=bool(row['favorite']),
                cover=url(row['id'],COVER),src=url(row['id'],FILES['video']))
    return item

@api.get('/api/videos')
def videos():
    with db() as c:
        return [summary(r) for r in c.execute('SELECT * FROM videos ORDER BY started_at DESC')]

@api.get('/api/videos/{vid}')
def detail(vid:str):
    row = video_row(vid)
    folder = inside(ARCHIVE,row['folder'])
    try:
        info = read_info(folder)
    except (OSError,ValueError):
        raise HTTPException(409,'归档信息缺失，请检查共享目录')
    result = summary(row)
    result.update({k:info.get(k,[]) for k in ARRAYS})
    result['notes_md'] = info.get('notes_md','')
    result.update(width=info.get('width'), height=info.get('height'))
    result['files'] = {k:url(vid,v) if material_available(info,v) and inside(folder,v).is_file() else ''
                       for k,v in FILES.items()}
    for t in result['thumbnails']:
        t['src'] = url(vid,t['src'])
    return result

@api.api_route('/media/{vid}/{name:path}',methods=['HEAD','GET'])
def media(vid:str,name:str):
    folder = inside(ARCHIVE,video_row(vid)['folder'])
    if name not in (*FILES.values(),COVER) and not re.fullmatch(r'(?:thumbs/)?[\w-]+\.jpg',name):
        raise HTTPException(404)
    if name in (FILES['subtitle'], FILES['transcript'], FILES['summary']) and not material_available(read_info(folder),name):
        raise HTTPException(404)
    path = inside(folder,name)
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path,headers={'X-Content-Type-Options':'nosniff','Cache-Control':'private, no-cache'})

class Playback(Body):
    progress:float|None=Field(None,ge=0)
    favorite:bool|None=None

@api.patch('/api/videos/{vid}')
def playback(vid:str,data:Playback):
    item = video_row(vid)
    with db() as c:
        if data.progress is not None:
            c.execute('UPDATE videos SET progress=?,last_played=? WHERE id=?',
                      (min(item['duration'],data.progress),now(),vid))
        if data.favorite is not None:
            c.execute('UPDATE videos SET favorite=? WHERE id=?',(data.favorite,vid))
    return {'ok':True}

class Note(Body):
    video_id:str
    time:float=Field(ge=0)
    text:str=Field(min_length=1,max_length=4000)

@api.get('/api/notes')
def notes(video_id:str|None=None):
    with db() as c:
        return [dict(r) for r in c.execute("""SELECT n.*,v.title FROM notes n JOIN videos v ON v.id=n.video_id
          WHERE ? IS NULL OR video_id=? ORDER BY created_at DESC,n.rowid DESC""",(video_id,video_id))]

@api.post('/api/notes')
def add_note(data:Note):
    item = video_row(data.video_id)
    if not data.text.strip() or data.time > item['duration']+1:
        raise HTTPException(422,'笔记为空或时间超过视频长度')
    note = dict(id=uuid.uuid4().hex,video_id=data.video_id,time=data.time,text=data.text.strip(),created_at=now())
    with db() as c:
        c.execute('INSERT INTO notes VALUES(:id,:video_id,:time,:text,:created_at)',note)
    return note|{'title':item['title']}

@api.delete('/api/notes/{note_id}')
def delete_note(note_id:str):
    with db() as c:
        c.execute('DELETE FROM notes WHERE id=?',(note_id,))
    return {'ok':True}

@api.get('/api/questions')
def questions():
    with db() as c:
        rows = c.execute("""SELECT id,title,owner,items FROM videos JOIN questions
                            ON videos.id=questions.video_id ORDER BY started_at DESC""")
        return [q|dict(video_id=row['id'],title=row['title'],owner=row['owner'])
                for row in rows for q in json.loads(row['items'])]

@api.get('/api/search')
def search(q:str=Query(max_length=120),danmaku:bool=False):
    words = q.strip().split()[:6]
    if not words: return []
    # Trigram indexes Chinese/Latin phrases. Very short words need a substring scan.
    clauses,params=[],[]
    for word in words:
        if len(word)>=3:
            clauses.append('s.text MATCH ?')
            params.append('"'+word.replace('"','""')+'"')
        else:
            clauses.append('instr(lower(s.text),lower(?))>0')
            params.append(word)
    with db() as c:
        sql = """SELECT video_id,title,owner,time,text,kind FROM search s JOIN videos v ON v.id=s.video_id
        WHERE (? OR kind!='danmaku') AND """+' AND '.join(clauses)+"""
        ORDER BY started_at DESC,CASE kind WHEN 'title' THEN 0 WHEN 'danmaku' THEN 2 ELSE 1 END,time LIMIT 200"""
        found=[dict(r) for r in c.execute(sql,[danmaku]+params)]
        for row in c.execute("""SELECT video_id,title,owner,time,text,'note' kind FROM notes
            JOIN videos ON videos.id=notes.video_id ORDER BY created_at DESC"""):
            if all(w.casefold() in row['text'].casefold() for w in words):
                found.append(dict(row))
    return found

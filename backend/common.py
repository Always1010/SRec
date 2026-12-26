"""Deployment paths, persistent queue and library schema."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
ROOT = Path(os.getenv("BILI_ROOT", Path(__file__).resolve().parents[2])).resolve()
RUNTIME = ROOT / "runtime"
ARCHIVE = Path(os.getenv("BILI_ARCHIVE", "/data/share/直播录播")).resolve()
REC = RUNTIME / "recorder"
BIN = ROOT / "vendor/bin"
MODELS = ROOT / "models"
DEFAULT = dict(quality="80", danmaku=True, silence_db=-40, silence_seconds=8,
               padding=1, paused=False, speed=1, ai=True)

def now():
    return datetime.now(TZ).isoformat(timespec="seconds")

def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)

@contextmanager
def db():
    conn = sqlite3.connect(RUNTIME / "library.sqlite3", timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()

def init():
    for path in [REC, ARCHIVE, RUNTIME / "processing"]:
        path.mkdir(exist_ok=True, parents=True)
    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS douyin_rooms(
          id INTEGER PRIMARY KEY AUTOINCREMENT, web_id TEXT UNIQUE NOT NULL, uid TEXT UNIQUE NOT NULL,
          name TEXT NOT NULL, title TEXT, quality TEXT, auto INTEGER DEFAULT 1, live INTEGER DEFAULT 0,
          recording INTEGER DEFAULT 0, session TEXT, manual TEXT DEFAULT '', suppressed TEXT DEFAULT '',
          error TEXT DEFAULT '', checked TEXT);
        CREATE TABLE IF NOT EXISTS videos(
          id TEXT PRIMARY KEY,room_id INTEGER,owner TEXT,title TEXT,started_at TEXT,
          folder TEXT UNIQUE,duration REAL,tags TEXT,summary TEXT,status TEXT,
          progress REAL DEFAULT 0,last_played TEXT,favorite INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS questions(video_id TEXT PRIMARY KEY REFERENCES videos(id),items TEXT);
        CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY,
          video_id TEXT NOT NULL REFERENCES videos(id),time REAL,text TEXT,created_at TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(
          video_id UNINDEXED,kind UNINDEXED,time UNINDEXED,text,tokenize='trigram');
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,room_id INTEGER,title TEXT,
          owner TEXT,started_at TEXT,status TEXT,stage TEXT,progress INTEGER,
          error TEXT DEFAULT '',updated_at TEXT,mode TEXT DEFAULT 'all',folder TEXT);
        CREATE TABLE IF NOT EXISTS clips(path TEXT PRIMARY KEY,job_id TEXT NOT NULL
          REFERENCES jobs(id),closed INTEGER DEFAULT 0,stamp REAL, bytes INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS clips_job ON clips(job_id);
        """)

def settings():
    with db() as c:
        return DEFAULT | {r[0]:json.loads(r[1]) for r in c.execute("SELECT * FROM settings") if r[0] in DEFAULT}

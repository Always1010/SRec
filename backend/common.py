"""Deployment paths, persistent queue and library schema."""
import json
import os
import sqlite3
import time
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
OLD_QUALITY = {"80": "360p", "150": "480p", "250": "720p", "400": "1080p", "10000": "source"}
DEFAULT = dict(quality="360p", keep_original=False, cut_silence=True, transcribe=True,
               danmaku=True, silence_db=-40, silence_seconds=8,
               padding=1, paused=False, speed=1, ai=True)

def quality_name(value):
    if value in OLD_QUALITY.values():
        return value
    return OLD_QUALITY.get(str(value), DEFAULT['quality'])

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
        CREATE TABLE IF NOT EXISTS rust_rooms(
          id TEXT PRIMARY KEY, platform TEXT NOT NULL CHECK(platform IN ('bilibili','douyin')),
          rid TEXT NOT NULL, auto INTEGER NOT NULL, quality TEXT NOT NULL, danmaku INTEGER NOT NULL,
          mode TEXT NOT NULL, removed INTEGER DEFAULT 0, live INTEGER DEFAULT 0,
          offline INTEGER DEFAULT 0, title TEXT DEFAULT '', checked TEXT, error TEXT DEFAULT '');
        CREATE UNIQUE INDEX IF NOT EXISTS rust_binding ON rust_rooms(platform,rid) WHERE removed=0;
        CREATE TABLE IF NOT EXISTS rust_sessions(
          id TEXT PRIMARY KEY,job_id TEXT UNIQUE NOT NULL REFERENCES jobs(id),
          snapshot TEXT NOT NULL DEFAULT '',stable_since REAL NOT NULL DEFAULT 0,
          error TEXT NOT NULL DEFAULT '',checked_at TEXT);
        CREATE TABLE IF NOT EXISTS rust_segments(
          session_id TEXT NOT NULL REFERENCES rust_sessions(id),segment_id TEXT NOT NULL,
          segment_index INTEGER NOT NULL,path TEXT NOT NULL,xml_path TEXT,
          fingerprint TEXT NOT NULL,PRIMARY KEY(session_id,segment_id),
          UNIQUE(session_id,segment_index));
        """)
        # Preserve every legacy queue and archive entry when upgrading or rolling back.
        c.execute('BEGIN IMMEDIATE')
        columns = {
            'jobs': ["engine TEXT NOT NULL DEFAULT 'legacy'", 'quality TEXT',
                     'keep_original INTEGER NOT NULL DEFAULT 1',
                     'originals_removed INTEGER NOT NULL DEFAULT 0'],
            'rust_rooms': ['inherit_quality INTEGER NOT NULL DEFAULT 0',
                           'quality_pending INTEGER NOT NULL DEFAULT 0'],
            'douyin_rooms': ['inherit_quality INTEGER NOT NULL DEFAULT 0'],
            'videos': ['has_transcript INTEGER NOT NULL DEFAULT 0'],
        }
        for table, definitions in columns.items():
            names = {r['name'] for r in c.execute(f'PRAGMA table_info({table})')}
            for definition in definitions:
                if definition.split()[0] not in names:
                    c.execute(f'ALTER TABLE {table} ADD COLUMN {definition}')
                    if table == 'videos':
                        c.execute("""UPDATE videos SET has_transcript=1 WHERE id IN
                                     (SELECT video_id FROM search WHERE kind='segment')""")
        # A pre-upgrade room may have an explicit override equal to the old default.
        # Preserve it until the user chooses to follow the global setting.
        for table in ('rust_rooms', 'douyin_rooms'):
            c.executemany(f'UPDATE {table} SET quality=? WHERE quality=?',
                          [(new, old) for old, new in OLD_QUALITY.items()])
        row = c.execute("SELECT value FROM settings WHERE key='quality'").fetchone()
        if row:
            c.execute("UPDATE settings SET value=? WHERE key='quality'", (encode(quality_name(json.loads(row[0]))),))
        # Old sessions can first appear in a recovery scan long after an upgrade.
        c.execute("INSERT OR IGNORE INTO settings VALUES('cleanup_since',?)", (encode(time.time()),))

def settings():
    with db() as c:
        return DEFAULT | {r[0]:json.loads(r[1]) for r in c.execute("SELECT * FROM settings") if r[0] in DEFAULT}

def may_remove_originals(c, started):
    """Fail closed on unknown dates, including legacy webhook timestamps without a zone."""
    try:
        start = datetime.fromisoformat(started)
        values = dict(c.execute("SELECT key,value FROM settings WHERE key IN ('cleanup_since','keep_original')"))
        return (start.tzinfo is not None and json.loads(values.get('keep_original', 'false')) is False
                and 0 < float(values['cleanup_since']) <= start.timestamp() <= time.time())
    except (KeyError, ValueError, TypeError, OverflowError, OSError):
        return False

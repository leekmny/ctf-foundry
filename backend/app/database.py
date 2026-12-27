"""Local portal storage. Artifact bytes and submitted plaintext never enter SQLite."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

DDL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS challenges (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    track TEXT NOT NULL CHECK (track IN ('WEB', 'FORENSICS', 'REVERSING', 'CRYPTO')),
    security_domain TEXT NOT NULL CHECK (security_domain IN (
        'Input & Access Control Boundaries',
        'Data Integrity & Forensic Analysis',
        'Logic, Binary & Cryptographic Guarantees'
    )),
    tier TEXT NOT NULL CHECK (tier IN ('INTRO', 'INTERMEDIATE', 'ADVANCED')),
    summary TEXT NOT NULL,
    artifact_filename TEXT,
    sandbox_route TEXT,
    token_hash TEXT NOT NULL CHECK (length(token_hash)=64),
    concept_guide TEXT NOT NULL,
    display_order INTEGER NOT NULL,
    artifact_sha256 TEXT NOT NULL CHECK (length(artifact_sha256)=64),
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    challenge_id TEXT NOT NULL REFERENCES challenges(id) ON DELETE CASCADE,
    learner_name TEXT NOT NULL DEFAULT 'local-player',
    submitted_hash TEXT NOT NULL CHECK (length(submitted_hash)=64),
    is_correct INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
    submitted_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS learner_progress (
    challenge_id TEXT PRIMARY KEY REFERENCES challenges(id) ON DELETE CASCADE,
    completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
    guidance_viewed INTEGER NOT NULL DEFAULT 0,
    completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_submissions_chal ON submissions(challenge_id, submitted_at DESC);

CREATE TABLE IF NOT EXISTS factory_state (
    id INTEGER PRIMARY KEY CHECK (id=1),
    seed INTEGER NOT NULL CHECK (seed BETWEEN 0 AND 2147483647)
);

-- Keep the short global cooldown across a reset or a seed change.
CREATE TABLE IF NOT EXISTS submission_window (
    accepted_at REAL NOT NULL
);
"""


def local_path(name, default):
    value = os.getenv(name) or str(default)
    if value.replace("\\", "/").startswith("//"):
        raise ValueError("로컬 경로를 지정하세요.")
    return Path(os.path.abspath(value))


def db_path() -> Path:
    return local_path("CTFFOUNDRY_DB_PATH", ROOT / "data" / "ctffoundry.db")


def artifact_dir() -> Path:
    return local_path("CTFFOUNDRY_ARTIFACT_DIR", ROOT / "challenges" / "artifacts")


def init_db():
    target = db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(target, timeout=15)
    try:
        db.executescript(DDL)
    finally:
        db.close()


@contextmanager
def connection(*, write=False):
    db = sqlite3.connect(db_path(), timeout=15)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        with db:
            yield db
    finally:
        db.close()

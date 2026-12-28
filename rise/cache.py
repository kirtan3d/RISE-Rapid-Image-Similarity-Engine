"""
External bounded SQLite cache for perceptual features and AI embeddings.
Thread-safe reads via thread-local connections; serialized batched writes with LRU pruning.
"""

import os
import sqlite3
import threading
import time

import imagehash
import numpy as np

from . import config

_db_local = threading.local()
_cache_write_lock = threading.Lock()


def init_cache_db():
    with sqlite3.connect(config.CACHE_DB_PATH, timeout=10.0) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS image_features (
                path TEXT PRIMARY KEY,
                mtime_ns INTEGER NOT NULL,
                file_size INTEGER NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                fmt TEXT NOT NULL,
                phash_hex TEXT NOT NULL,
                hist_blob BLOB NOT NULL,
                last_accessed INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS image_embeddings (
                path TEXT NOT NULL,
                model_id TEXT NOT NULL,
                mtime_ns INTEGER NOT NULL,
                file_size INTEGER NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                fmt TEXT NOT NULL,
                emb_blob BLOB NOT NULL,
                last_accessed INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (path, model_id)
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_feat_lru ON image_features(last_accessed)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_emb_lru ON image_embeddings(last_accessed)")
        conn.commit()


def _get_read_conn() -> sqlite3.Connection:
    conn = getattr(_db_local, "conn", None)
    if conn is None or getattr(_db_local, "db_path", None) != config.CACHE_DB_PATH:
        conn = sqlite3.connect(config.CACHE_DB_PATH, timeout=10.0, check_same_thread=False)
        conn.execute("PRAGMA query_only=ON;")
        _db_local.conn = conn
        _db_local.db_path = config.CACHE_DB_PATH
    return conn


def lookup_features(path: str, mtime_ns: int, file_size: int):
    try:
        conn = _get_read_conn()
        row = conn.execute(
            """
            SELECT width, height, fmt, phash_hex, hist_blob
            FROM image_features
            WHERE path = ? AND mtime_ns = ? AND file_size = ?
            """,
            (path, mtime_ns, file_size),
        ).fetchone()
        if not row:
            return None
        width, height, fmt, phash_hex, hist_blob = row
        c_hash = imagehash.hex_to_hash(phash_hex)
        c_hists = np.frombuffer(hist_blob, dtype=np.float32).reshape(3, 64)
        return width, height, fmt, c_hash, c_hists
    except Exception:
        return None


def lookup_embedding(path: str, model_id: str, mtime_ns: int, file_size: int):
    try:
        conn = _get_read_conn()
        row = conn.execute(
            """
            SELECT width, height, fmt, emb_blob
            FROM image_embeddings
            WHERE path = ? AND model_id = ? AND mtime_ns = ? AND file_size = ?
            """,
            (path, model_id, mtime_ns, file_size),
        ).fetchone()
        if not row:
            return None
        width, height, fmt, emb_blob = row
        emb = np.frombuffer(emb_blob, dtype=np.float32).copy()
        return width, height, fmt, emb
    except Exception:
        return None


def prune_cache_locked(conn: sqlite3.Connection):
    """Enforce bounded entry count and disk footprint via LRU eviction."""
    feat_count = conn.execute("SELECT COUNT(*) FROM image_features").fetchone()[0]
    emb_count = conn.execute("SELECT COUNT(*) FROM image_embeddings").fetchone()[0]
    total_count = feat_count + emb_count

    if total_count > config.MAX_CACHE_ENTRIES:
        target = int(config.MAX_CACHE_ENTRIES * 0.85)
        excess = max(1, total_count - target)
        drop_emb = min(emb_count, round(excess * (emb_count / total_count))) if emb_count > 0 else 0
        drop_feat = min(feat_count, excess - drop_emb)
        if drop_emb > 0:
            conn.execute(
                """
                DELETE FROM image_embeddings
                WHERE rowid IN (
                    SELECT rowid FROM image_embeddings ORDER BY last_accessed ASC LIMIT ?
                )
                """,
                (drop_emb,),
            )
        if drop_feat > 0:
            conn.execute(
                """
                DELETE FROM image_features
                WHERE rowid IN (
                    SELECT rowid FROM image_features ORDER BY last_accessed ASC LIMIT ?
                )
                """,
                (drop_feat,),
            )
        conn.commit()

    db_size = os.path.getsize(config.CACHE_DB_PATH) if os.path.exists(config.CACHE_DB_PATH) else 0
    if db_size > config.MAX_CACHE_BYTES:
        conn.execute(
            """
            DELETE FROM image_embeddings
            WHERE rowid IN (
                SELECT rowid FROM image_embeddings ORDER BY last_accessed ASC
                LIMIT (SELECT MAX(1, COUNT(*) / 4) FROM image_embeddings)
            )
            """
        )
        conn.execute(
            """
            DELETE FROM image_features
            WHERE rowid IN (
                SELECT rowid FROM image_features ORDER BY last_accessed ASC
                LIMIT (SELECT MAX(1, COUNT(*) / 4) FROM image_features)
            )
            """
        )
        conn.commit()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        conn.execute("VACUUM")


def write_batch(feat_records: list, emb_records: list | None = None):
    emb_records = emb_records or []
    if not feat_records and not emb_records:
        return
    now_ts = int(time.time())
    with _cache_write_lock:
        try:
            with sqlite3.connect(config.CACHE_DB_PATH, timeout=10.0) as conn:
                if feat_records:
                    conn.executemany(
                        """
                        INSERT OR REPLACE INTO image_features
                        (path, mtime_ns, file_size, width, height, fmt, phash_hex, hist_blob, last_accessed)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [(*rec, now_ts) for rec in feat_records],
                    )
                if emb_records:
                    conn.executemany(
                        """
                        INSERT OR REPLACE INTO image_embeddings
                        (path, model_id, mtime_ns, file_size, width, height, fmt, emb_blob, last_accessed)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [(*rec, now_ts) for rec in emb_records],
                    )
                conn.commit()
                prune_cache_locked(conn)
        except Exception:
            pass


def get_stats() -> dict:
    try:
        with _cache_write_lock:
            with sqlite3.connect(config.CACHE_DB_PATH, timeout=10.0) as conn:
                feat_count = conn.execute("SELECT COUNT(*) FROM image_features").fetchone()[0]
                emb_count = conn.execute("SELECT COUNT(*) FROM image_embeddings").fetchone()[0]
        size_bytes = os.path.getsize(config.CACHE_DB_PATH) if os.path.exists(config.CACHE_DB_PATH) else 0
        wal_path = config.CACHE_DB_PATH + "-wal"
        if os.path.exists(wal_path):
            size_bytes += os.path.getsize(wal_path)
        return {
            "count": int(feat_count),
            "ai_count": int(emb_count),
            "size_bytes": int(size_bytes),
            "max_bytes": config.MAX_CACHE_BYTES,
            "location": str(config.CACHE_DIR),
        }
    except Exception:
        return {
            "count": 0,
            "ai_count": 0,
            "size_bytes": 0,
            "max_bytes": config.MAX_CACHE_BYTES,
            "location": str(config.CACHE_DIR),
        }


def clear_cache():
    with _cache_write_lock:
        with sqlite3.connect(config.CACHE_DB_PATH, timeout=10.0) as conn:
            conn.execute("DELETE FROM image_features")
            conn.execute("DELETE FROM image_embeddings")
            conn.commit()
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            conn.execute("VACUUM")

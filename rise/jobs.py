"""
Thread-safe SearchJob state, SSE formatting, and job registry lifecycle.
"""

import json
import threading
import time
from collections import deque

from . import config


def sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def format_hms(seconds: float) -> str:
    """Format a duration in seconds as zero-padded hh:mm:ss."""
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


class SearchJob:
    def __init__(
        self,
        search_id: str,
        directory: str,
        threshold: float,
        threads: int,
        mode: str,
        check_orientations: bool,
        use_cache: bool,
        query_thumb: str,
        query_meta: dict,
        query_text: str = "",
    ):
        self.search_id = search_id
        self.directory = directory
        self.threshold = threshold
        self.threads = threads
        self.mode = mode
        self.check_orientations = check_orientations
        self.use_cache = use_cache
        self.query_thumb = query_thumb
        self.query_meta = query_meta
        self.query_text = query_text

        self.status = "running"  # running | done | cancelled | error
        self.live_events = []
        self.logs = deque(maxlen=config.MAX_LOGS)
        self.results = []
        self.original_results = None
        self.total_scanned = 0
        self.total_files = 0
        self.cache_hits = 0
        self.error_count = 0
        self.elapsed = 0.0
        self.truncated = False

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self.cancel_flag = threading.Event()
        self.created_at = time.time()
        self.finished_at = None

    def push(self, event_name: str, data: dict, log_text: str = "", log_cls: str = ""):
        ts = time.strftime("%H:%M:%S")
        payload = dict(data)
        payload.setdefault("ts", ts)
        ev_str = sse_event(event_name, payload)
        with self._cond:
            if log_text:
                self.logs.append({"ts": ts, "text": log_text, "cls": log_cls})
            self.live_events.append(ev_str)
            self._cond.notify_all()

    def snapshot_and_cursor(self) -> tuple[dict, int, str]:
        with self._cond:
            snap = {
                "search_id": self.search_id,
                "status": self.status,
                "directory": self.directory,
                "threshold": self.threshold,
                "threads": self.threads,
                "mode": self.mode,
                "check_orientations": self.check_orientations,
                "use_cache": self.use_cache,
                "query_thumb": self.query_thumb,
                "query_meta": self.query_meta,
                "query_text": self.query_text,
                "total_files": self.total_files,
                "total_scanned": self.total_scanned,
                "matched_count": len(self.results),
                "cache_hits": self.cache_hits,
                "error_count": self.error_count,
                "elapsed": round(time.time() - self.created_at, 2) if self.status == "running" else self.elapsed,
                "truncated": self.truncated,
                "results": self.results[: config.MAX_RESULTS_CAP],
                "logs": list(self.logs),
            }
            return snap, len(self.live_events), self.status

    def finish(self, status: str, elapsed: float):
        with self._cond:
            self.status = status
            self.elapsed = elapsed
            self.finished_at = time.time()
            self._cond.notify_all()


_jobs: dict[str, SearchJob] = {}
_jobs_lock = threading.Lock()


def register_job(job: SearchJob):
    with _jobs_lock:
        _jobs[job.search_id] = job


def get_job(search_id: str) -> SearchJob | None:
    with _jobs_lock:
        return _jobs.get(search_id)


def job_exists(search_id: str) -> bool:
    with _jobs_lock:
        return search_id in _jobs


def cleanup_old_jobs():
    now = time.time()
    with _jobs_lock:
        stale = [
            sid
            for sid, job in _jobs.items()
            if job.status != "running" and (now - (job.finished_at or job.created_at)) > config.JOB_TTL
        ]
        for sid in stale:
            del _jobs[sid]

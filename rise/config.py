"""
Configuration, environment variables, and external OS cache directory resolution.
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "6243"))

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".gif",
    ".webp", ".tiff", ".tif", ".jfif", ".avif", ".heic", ".heif",
}
THUMB_SIZE = (240, 240)
JOB_TTL = 3600
MAX_LOGS = 400
MAX_RESULTS_CAP = 1500
AI_BATCH_SIZE = 32
AI_MODEL_ID = os.environ.get("AI_MODEL_ID", "openai/clip-vit-base-patch32")

MAX_CACHE_ENTRIES = int(os.environ.get("MAX_CACHE_ENTRIES", "50000"))
MAX_CACHE_BYTES = int(os.environ.get("MAX_CACHE_BYTES", str(250 * 1024 * 1024)))

SEARCH_MODES = {
    "balanced": (0.65, 0.35),
    "strict":   (0.85, 0.15),
    "color":    (0.35, 0.65),
}
ALL_MODES = {"balanced", "strict", "color", "semantic", "hybrid", "text"}


def get_app_cache_dir() -> Path:
    """Resolve external OS cache directory so the repository workspace stays clean."""
    override = os.environ.get("IMAGE_SEARCH_CACHE_DIR", "").strip()
    if override:
        p = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        p = base / "RISE"
    elif sys.platform == "darwin":
        p = Path.home() / "Library" / "Caches" / "RISE"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        p = base / "RISE"
    p.mkdir(parents=True, exist_ok=True)
    return p


CACHE_DIR = get_app_cache_dir()
CACHE_DB_PATH = str(CACHE_DIR / "image_cache.db")

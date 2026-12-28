"""
Image normalization, perceptual hashing, histogram computation, and score calibration.
"""

import base64
import io
import os
from pathlib import Path

import imagehash
import numpy as np
from PIL import Image

from . import config

# Optional format plugins (register silently if installed)
try:
    import pillow_heif

    pillow_heif.register_heif_opener()
    if hasattr(pillow_heif, "register_avif_opener"):
        pillow_heif.register_avif_opener()
except Exception:
    pass

try:
    import pillow_avif  # noqa: F401
except Exception:
    pass


def normalize_to_rgb(img: Image.Image) -> Image.Image:
    """Convert any image to RGB, compositing alpha/transparency onto solid white."""
    if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        return bg
    if img.mode != "RGB":
        return img.convert("RGB")
    return img


def compute_phash(rgb_img: Image.Image) -> imagehash.ImageHash:
    return imagehash.phash(rgb_img, hash_size=16)


def compute_rgb_hists(rgb_img: Image.Image) -> np.ndarray:
    resized = rgb_img.resize((128, 128), Image.Resampling.BILINEAR)
    arr = np.asarray(resized)
    hists = np.empty((3, 64), dtype=np.float32)
    for ch in range(3):
        h = np.histogram(arr[:, :, ch], bins=64, range=(0, 256))[0].astype(np.float32)
        h /= float(h.sum()) + 1e-10
        hists[ch] = h
    return hists


def precompute_query(query_img: Image.Image, check_orientations: bool) -> tuple:
    """Compute query pHash(es) and normalized RGB histograms once."""
    rgb = normalize_to_rgb(query_img)
    q_hists = compute_rgb_hists(rgb)

    if not check_orientations:
        q_hashes = [compute_phash(rgb)]
    else:
        variants = [
            rgb,
            rgb.transpose(Image.Transpose.ROTATE_90),
            rgb.transpose(Image.Transpose.ROTATE_180),
            rgb.transpose(Image.Transpose.ROTATE_270),
        ]
        q_hashes = []
        for v in variants:
            q_hashes.append(compute_phash(v))
            q_hashes.append(compute_phash(v.transpose(Image.Transpose.FLIP_LEFT_RIGHT)))

    return q_hashes, q_hists


def make_thumbnail_b64(rgb_img: Image.Image) -> str:
    try:
        thumb = rgb_img.copy()
        thumb.thumbnail(config.THUMB_SIZE, Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        thumb.save(buf, format="JPEG", quality=74, optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return ""


def calibrate_perceptual_scores(
    q_hashes: list,
    q_hists: np.ndarray,
    c_hash: imagehash.ImageHash,
    c_hists: np.ndarray,
    mode: str,
) -> tuple[float, float, float]:
    """Return calibrated (overall, structure, color) percentages in [0.0, 100.0]."""
    min_dist = min(qh - c_hash for qh in q_hashes)
    raw_hash = max(0.0, 1.0 - min_dist / 256.0)
    hash_cal = max(0.0, min(1.0, (raw_hash - 0.45) / 0.55)) ** 1.15

    h_sim = 0.0
    for ch in range(3):
        h_sim += float(np.sum(np.sqrt(c_hists[ch] * q_hists[ch])))
    h_sim /= 3.0
    color_cal = max(0.0, min(1.0, (h_sim - 0.40) / 0.60))

    w_hash, w_color = config.SEARCH_MODES.get(mode, config.SEARCH_MODES["balanced"])
    overall = round((hash_cal * w_hash + color_cal * w_color) * 100.0, 1)
    return overall, round(hash_cal * 100.0, 1), round(color_cal * 100.0, 1)


def calibrate_ai_score(raw_cos: float, is_text: bool) -> float:
    """Calibrate CLIP cosine similarity into an intuitive 0-100 percentage."""
    if is_text:
        cal = max(0.0, min(1.0, (raw_cos - 0.18) / 0.17))
    else:
        cal = max(0.0, min(1.0, (raw_cos - 0.50) / 0.46))
    return round(cal * 100.0, 1)


def clean_dir_path(raw: str) -> str:
    s = (raw or "").strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        s = s[1:-1].strip()
    return s


def collect_image_paths(root: str):
    for dirpath, _, filenames in os.walk(root):
        for fname in filenames:
            if Path(fname).suffix.lower() in config.IMAGE_EXTENSIONS:
                yield os.path.join(dirpath, fname)

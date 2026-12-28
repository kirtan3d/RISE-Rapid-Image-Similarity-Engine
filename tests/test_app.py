import io
import json
import os
import re
import sqlite3
import tempfile
import urllib.parse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Isolate cache DB to a temporary directory before importing rise/app
_TEST_CACHE_DIR = tempfile.mkdtemp(prefix="iss_test_cache_")
os.environ["IMAGE_SEARCH_CACHE_DIR"] = _TEST_CACHE_DIR

import app as entry  # noqa: E402
from rise import ai_engine, cache, config, image_ops  # noqa: E402


def _make_sample_image(color=(220, 40, 40), bg=(240, 240, 250)):
    img = Image.new("RGB", (128, 128), bg)
    draw = ImageDraw.Draw(img)
    draw.rectangle([10, 10, 70, 90], fill=color)
    draw.ellipse([50, 40, 118, 118], fill=(30, 120, 220))
    return img


def _image_bytes(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _parse_sse(raw: str):
    events = []
    for block in raw.strip().split("\n\n"):
        if block.startswith(":"):
            continue
        lines = block.splitlines()
        ev = next((ln[7:] for ln in lines if ln.startswith("event: ")), None)
        dt = next((ln[6:] for ln in lines if ln.startswith("data: ")), None)
        if ev and dt:
            events.append((ev, json.loads(dt)))
    return events


class _DeterministicFakeAI:
    model_id = "fake-clip-test"

    def device_label(self):
        return "cpu-test"

    def encode_images_batch(self, rgb_images):
        vecs = []
        for im in rgb_images:
            arr = np.asarray(im.resize((16, 16)), dtype=np.float32)
            v = np.zeros(512, dtype=np.float32)
            v[0] = float(arr[:, :, 0].mean()) / 255.0
            v[1] = float(arr[:, :, 1].mean()) / 255.0
            v[2] = float(arr[:, :, 2].mean()) / 255.0
            norm = np.linalg.norm(v) + 1e-10
            vecs.append(v / norm)
        return np.stack(vecs)

    def encode_text(self, text: str):
        v = np.zeros(512, dtype=np.float32)
        t = text.lower()
        if "red" in t:
            v[0], v[1], v[2] = 0.9, 0.1, 0.1
        elif "green" in t:
            v[0], v[1], v[2] = 0.1, 0.9, 0.1
        else:
            v[0], v[1], v[2] = 0.5, 0.5, 0.5
        return v / (np.linalg.norm(v) + 1e-10)


def test_cache_outside_workspace_and_assets():
    repo_root = Path(entry.__file__).resolve().parent
    assert Path(config.CACHE_DB_PATH).resolve().parent != repo_root

    client = entry.app.test_client()
    assert client.get("/").status_code == 200
    assert client.get("/static/css/main.css").status_code == 200
    assert client.get("/static/js/main.js").status_code == 200

    fav = client.get("/favicon.ico")
    assert fav.status_code == 200
    assert "svg" in fav.mimetype

    cfg = client.get("/api/config").get_json()
    assert cfg["cpu_count"] >= 1
    assert cfg["default_threads"] >= 2
    assert "compute" in cfg
    assert cfg["cache"]["location"] == _TEST_CACHE_DIR


def test_perceptual_search_orientation_alpha_and_security(tmp_path):
    client = entry.app.test_client()
    q = _make_sample_image()
    q_bytes = _image_bytes(q)

    p_same = tmp_path / "Mom's & exact.png"
    q.save(p_same)
    q.rotate(90, expand=True).save(tmp_path / "rotated90.jpg", quality=95)
    q.convert("RGBA").save(tmp_path / "transparent.png")

    other = Image.new("RGB", (128, 128), (15, 30, 15))
    ImageDraw.Draw(other).line([(0, 127), (127, 0)], fill=(250, 240, 10), width=12)
    other.save(tmp_path / "unrelated.png")

    (tmp_path / "broken.jpg").write_bytes(b"not-an-image")

    assert client.post("/api/validate_dir", json={"directory": f'"{tmp_path}"'}).get_json()["valid"] is True
    assert client.post("/api/search/start", data={"directory": str(tmp_path), "threshold": "bad", "image": (io.BytesIO(q_bytes), "q.png")}).status_code == 400
    assert client.post("/api/search/start", data={"directory": str(tmp_path), "image": (io.BytesIO(b"bad"), "b.png")}).status_code == 400

    res = client.post("/api/search/start", data={
        "directory": f'"{tmp_path}"',
        "threshold": "55",
        "threads": "2",
        "mode": "balanced",
        "check_orientations": "true",
        "use_cache": "true",
        "image": (io.BytesIO(q_bytes), "query.png"),
    })
    assert res.status_code == 200
    sid = res.get_json()["search_id"]

    events = _parse_sse(client.get(f"/api/search/stream/{sid}").data.decode("utf-8"))
    assert events[0][0] == "snapshot"
    done_ev = [dt for ev, dt in events if ev == "done"][0]
    assert done_ev["total_scanned"] == 5
    assert done_ev["error_count"] == 1
    assert {r["filename"] for r in done_ev["results"]} == {"Mom's & exact.png", "rotated90.jpg", "transparent.png"}

    assert client.get(f"/api/image?search_id={sid}&path={urllib.parse.quote(str(p_same))}").status_code == 200
    outside = r"C:\Windows\System32\drivers\etc\hosts" if os.name == "nt" else "/etc/passwd"
    assert client.get(f"/api/image?search_id={sid}&path={urllib.parse.quote(outside)}").status_code == 403


def test_ai_text_semantic_and_post_session_refine(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_engine, "ai_engine", _DeterministicFakeAI())
    client = entry.app.test_client()

    red_img = Image.new("RGB", (64, 64), (240, 20, 20))
    green_img = Image.new("RGB", (64, 64), (20, 240, 20))
    red_img.save(tmp_path / "crimson_car.png")
    green_img.save(tmp_path / "emerald_forest.png")

    res_text = client.post("/api/search/start", data={
        "directory": str(tmp_path),
        "threshold": "30",
        "threads": "2",
        "mode": "text",
        "query_text": "red car",
        "use_cache": "true",
    })
    assert res_text.status_code == 200
    sid_text = res_text.get_json()["search_id"]
    events = _parse_sse(client.get(f"/api/search/stream/{sid_text}").data.decode("utf-8"))
    done_text = [dt for ev, dt in events if ev == "done"][0]
    assert done_text["results"][0]["filename"] == "crimson_car.png"

    res_perc = client.post("/api/search/start", data={
        "directory": str(tmp_path),
        "threshold": "0",
        "threads": "2",
        "mode": "balanced",
        "image": (io.BytesIO(_image_bytes(red_img)), "q.png"),
    })
    sid_perc = res_perc.get_json()["search_id"]
    _parse_sse(client.get(f"/api/search/stream/{sid_perc}").data.decode("utf-8"))

    ref = client.post("/api/search/refine", data={
        "search_id": sid_perc,
        "refine_mode": "text",
        "query_text": "green forest",
    }).get_json()
    assert ref["ok"] is True
    assert ref["results"][0]["filename"] == "emerald_forest.png"

    reset = client.post("/api/search/refine", data={
        "search_id": sid_perc,
        "reset": "true",
    }).get_json()
    assert reset["ok"] is True
    assert reset["results"][0]["filename"] == "crimson_car.png"


def test_lru_cache_pruning(monkeypatch):
    monkeypatch.setattr(config, "MAX_CACHE_ENTRIES", 5)
    feats = [
        (f"/fake/img_{i}.png", 100 + i, 123, 64, 64, "PNG", "0" * 64, np.zeros((3, 64), dtype=np.float32).tobytes())
        for i in range(10)
    ]
    cache.write_batch(feats)
    with sqlite3.connect(config.CACHE_DB_PATH) as conn:
        count = conn.execute("SELECT COUNT(*) FROM image_features").fetchone()[0]
    assert count <= 5
    assert entry.app.test_client().post("/api/cache/clear").get_json()["ok"] is True


def test_image_ops_helpers():
    rgba = Image.new("RGBA", (32, 32), (255, 0, 0, 0))
    rgb = image_ops.normalize_to_rgb(rgba)
    assert rgb.mode == "RGB"
    assert rgb.getpixel((0, 0)) == (255, 255, 255)
    assert image_ops.clean_dir_path('  "D:\\Photos\\Vacation"  ') == r"D:\Photos\Vacation"


def test_frontend_and_repo_hygiene():
    root = Path(entry.__file__).resolve().parent
    emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
    text_files = [
        root / "app.py",
        root / "README.md",
        root / "templates" / "index.html",
        *root.glob("rise/**/*.py"),
        *root.glob("static/js/**/*.js"),
        *root.glob("static/css/**/*.css"),
    ]
    for fpath in text_files:
        content = fpath.read_text(encoding="utf-8")
        assert not emoji_re.findall(content), f"Emoji found in {fpath}"

    html = (root / "templates" / "index.html").read_text(encoding="utf-8")
    assert 'title="' not in html
    assert "<select" not in html
    assert not re.search(r"\b(alert|confirm|prompt)\s*\(", html)
    assert '<link rel="icon"' in html
    assert (root / "run.bat").exists()
    assert (root / "run.ps1").exists()
    assert (root / "run.sh").exists()
    assert (root / "run.command").exists()

    # Match Strategy layout: AI Hybrid | AI Semantic above Balanced | Duplicate | Color
    ai_idx = html.index('data-mode="hybrid"')
    sem_idx = html.index('data-mode="semantic"')
    bal_idx = html.index('data-mode="balanced"')
    dup_idx = html.index('data-mode="strict"')
    col_idx = html.index('data-mode="color"')
    assert ai_idx < sem_idx < bal_idx < dup_idx < col_idx

    # Ensure previewUrl bug is not present in main.js
    main_js = (root / "static" / "js" / "main.js").read_text(encoding="utf-8")
    assert "previewUrl: queryPreviewUrl" in main_js
    assert re.search(r"\{\s*queryType,\s*previewUrl,", main_js) is None
    assert "cfg.compute.gpu" in main_js and "setVisualMode('hybrid')" in main_js


def test_hms_formatting_and_sse_timestamps(tmp_path):
    from rise.jobs import format_hms

    assert format_hms(0) == "00:00:00"
    assert format_hms(5.9) == "00:00:05"
    assert format_hms(3661) == "01:01:01"

    client = entry.app.test_client()
    q = _make_sample_image()
    q.save(tmp_path / "sample.png")
    res = client.post("/api/search/start", data={
        "directory": str(tmp_path),
        "threshold": "50",
        "threads": "2",
        "mode": "balanced",
        "image": (io.BytesIO(_image_bytes(q)), "q.png"),
    })
    assert res.status_code == 200
    sid = res.get_json()["search_id"]
    events = _parse_sse(client.get(f"/api/search/stream/{sid}").data.decode("utf-8"))
    snap = events[0][1]
    assert snap["logs"], "Expected logs in snapshot"
    hms_re = re.compile(r"^\d{2}:\d{2}:\d{2}$")
    for log_entry in snap["logs"]:
        assert hms_re.match(log_entry["ts"])
    done_ev = [dt for ev, dt in events if ev == "done"][0]
    assert hms_re.match(done_ev["ts"])
    snap_after = entry.app.test_client().get(f"/api/search/stream/{sid}").data.decode("utf-8")
    final_snap = _parse_sse(snap_after)[0][1]
    assert any(re.search(r"\b\d{2}:\d{2}:\d{2}\b", log["text"]) for log in final_snap["logs"] if log["cls"] == "done")

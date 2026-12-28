"""
Background search workers:
- Bounded ThreadPoolExecutor for perceptual pHash + RGB histogram searches
- On-the-fly batched GPU/CPU CLIP workers for Semantic, Hybrid & Text-to-Image searches
- Post-session AI refinement across existing matched results
"""

import os
import time
import traceback
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

import numpy as np
from PIL import Image, ImageOps

from . import ai_engine as ai_mod
from . import cache, config, image_ops
from .jobs import SearchJob, format_hms


def _build_result_dict(
    path: str,
    score: float,
    hash_score,
    color_score,
    semantic_score,
    width: int,
    height: int,
    file_size: int,
    fmt: str,
    mtime_ns: int,
    thumbnail: str,
) -> dict:
    return {
        "path": path,
        "filename": os.path.basename(path),
        "directory": os.path.dirname(path),
        "score": score,
        "hash_score": hash_score,
        "color_score": color_score,
        "semantic_score": semantic_score,
        "width": width,
        "height": height,
        "file_size": file_size,
        "format": fmt,
        "mtime": int(mtime_ns // 1_000_000_000),
        "thumbnail": thumbnail,
    }


def analyze_candidate(
    q_hashes: list,
    q_hists: np.ndarray,
    candidate_path: str,
    threshold: float,
    mode: str,
    use_cache: bool,
    cancel_flag: threading.Event,
) -> dict:
    if cancel_flag.is_set():
        return {"cancelled": True}

    try:
        st = os.stat(candidate_path)
        mtime_ns = st.st_mtime_ns
        file_size = st.st_size
    except OSError as exc:
        return {"error": str(exc), "path": candidate_path}

    cached = cache.lookup_features(candidate_path, mtime_ns, file_size) if use_cache else None
    cache_hit = cached is not None
    rgb_img = None
    cache_record = None

    if cached is not None:
        width, height, fmt, c_hash, c_hists = cached
    else:
        try:
            with Image.open(candidate_path) as c_img:
                fmt = (c_img.format or Path(candidate_path).suffix.lstrip(".")).upper()
                c_img = ImageOps.exif_transpose(c_img)
                width, height = c_img.size
                rgb_img = image_ops.normalize_to_rgb(c_img)
        except Exception as exc:
            return {"error": str(exc), "path": candidate_path}

        c_hash = image_ops.compute_phash(rgb_img)
        c_hists = image_ops.compute_rgb_hists(rgb_img)
        if use_cache:
            cache_record = (
                candidate_path,
                mtime_ns,
                file_size,
                width,
                height,
                fmt,
                str(c_hash),
                c_hists.tobytes(),
            )

    score, hash_score, color_score = image_ops.calibrate_perceptual_scores(
        q_hashes, q_hists, c_hash, c_hists, mode
    )
    matched = score >= threshold
    thumb_b64 = ""
    if matched:
        if rgb_img is None:
            try:
                with Image.open(candidate_path) as c_img:
                    c_img = ImageOps.exif_transpose(c_img)
                    rgb_img = image_ops.normalize_to_rgb(c_img)
            except Exception:
                rgb_img = None
        if rgb_img is not None:
            thumb_b64 = image_ops.make_thumbnail_b64(rgb_img)

    return {
        "matched": matched,
        "cache_hit": cache_hit,
        "cache_record": cache_record,
        "result": _build_result_dict(
            candidate_path,
            score,
            hash_score,
            color_score,
            None,
            width,
            height,
            file_size,
            fmt,
            mtime_ns,
            thumb_b64,
        )
        if matched
        else None,
    }


def _decode_for_ai(
    candidate_path: str,
    model_id: str,
    need_perceptual: bool,
    use_cache: bool,
    cancel_flag: threading.Event,
) -> dict:
    if cancel_flag.is_set():
        return {"cancelled": True}

    try:
        st = os.stat(candidate_path)
        mtime_ns = st.st_mtime_ns
        file_size = st.st_size
    except OSError as exc:
        return {"error": str(exc), "path": candidate_path}

    emb_cached = cache.lookup_embedding(candidate_path, model_id, mtime_ns, file_size) if use_cache else None
    feat_cached = cache.lookup_features(candidate_path, mtime_ns, file_size) if (use_cache and need_perceptual) else None

    if emb_cached is not None and (not need_perceptual or feat_cached is not None):
        width, height, fmt, emb = emb_cached
        return {
            "path": candidate_path,
            "mtime_ns": mtime_ns,
            "file_size": file_size,
            "width": width,
            "height": height,
            "fmt": fmt,
            "emb": emb,
            "c_hash": feat_cached[3] if feat_cached else None,
            "c_hists": feat_cached[4] if feat_cached else None,
            "rgb_img": None,
            "cache_hit": True,
        }

    try:
        with Image.open(candidate_path) as c_img:
            fmt = (c_img.format or Path(candidate_path).suffix.lstrip(".")).upper()
            c_img = ImageOps.exif_transpose(c_img)
            width, height = c_img.size
            rgb_img = image_ops.normalize_to_rgb(c_img)
    except Exception as exc:
        return {"error": str(exc), "path": candidate_path}

    c_hash = None
    c_hists = None
    feat_record = None
    if need_perceptual:
        if feat_cached is not None:
            c_hash, c_hists = feat_cached[3], feat_cached[4]
        else:
            c_hash = image_ops.compute_phash(rgb_img)
            c_hists = image_ops.compute_rgb_hists(rgb_img)
            if use_cache:
                feat_record = (
                    candidate_path,
                    mtime_ns,
                    file_size,
                    width,
                    height,
                    fmt,
                    str(c_hash),
                    c_hists.tobytes(),
                )

    return {
        "path": candidate_path,
        "mtime_ns": mtime_ns,
        "file_size": file_size,
        "width": width,
        "height": height,
        "fmt": fmt,
        "emb": emb_cached[3] if emb_cached is not None else None,
        "c_hash": c_hash,
        "c_hists": c_hists,
        "rgb_img": rgb_img,
        "feat_record": feat_record,
        "cache_hit": emb_cached is not None,
    }


def _discover_candidates(job: SearchJob, t0: float) -> list[str] | None:
    job.push("phase", {"phase": "discover"}, "[PHASE] Discovering image files...", "phase")
    candidates = []
    dir_counts: dict[str, int] = {}
    last_dir = None

    for fpath in image_ops.collect_image_paths(job.directory):
        if job.cancel_flag.is_set():
            elapsed = round(time.time() - t0, 2)
            job.push("cancelled", {"elapsed": elapsed}, "[CANCEL] Search cancelled by user.", "cancel")
            job.finish("cancelled", elapsed)
            return None

        candidates.append(fpath)
        d = os.path.dirname(fpath)
        dir_counts[d] = dir_counts.get(d, 0) + 1

        if d != last_dir or dir_counts[d] % 25 == 0:
            last_dir = d
            job.push(
                "dir",
                {"directory": d, "found_so_far": len(candidates)},
                f"[DIR] {d} ({dir_counts[d]} image{'s' if dir_counts[d] != 1 else ''})",
                "dir",
            )

    total = len(candidates)
    with job._cond:
        job.total_files = total

    msg_found = (
        f"[FOUND] {total:,} image{'s' if total != 1 else ''} in "
        f"{len(dir_counts):,} director{'ies' if len(dir_counts) != 1 else 'y'}"
    )
    job.push("discover_done", {"total": total, "dirs": len(dir_counts)}, msg_found, "warn" if total == 0 else "")
    return candidates


def _finish_job_done(job: SearchJob, results: list, scanned: int, cache_hits: int, error_count: int, t0: float):
    results.sort(key=lambda r: r["score"], reverse=True)
    truncated = len(results) > config.MAX_RESULTS_CAP
    capped = results[: config.MAX_RESULTS_CAP]
    elapsed = round(time.time() - t0, 2)

    with job._cond:
        job.results = results
        job.truncated = truncated

    done_msg = f"[DONE] {len(results):,} match{'es' if len(results) != 1 else ''} in {format_hms(elapsed)}"
    if cache_hits:
        done_msg += f" ({cache_hits:,} cached)"
    if error_count:
        done_msg += f" | {error_count} skipped"

    job.push(
        "done",
        {
            "results": capped,
            "total_scanned": scanned,
            "total_matched": len(results),
            "cache_hits": cache_hits,
            "error_count": error_count,
            "truncated": truncated,
            "elapsed": elapsed,
        },
        done_msg,
        "done",
    )
    job.finish("done", elapsed)


def _run_perceptual_phase(job: SearchJob, query_img: Image.Image, candidates: list[str], t0: float):
    q_hashes, q_hists = image_ops.precompute_query(query_img, job.check_orientations)
    query_img.close()

    total = len(candidates)
    job.push("phase", {"phase": "compare"}, f"[PHASE] Comparing images ({job.threads} threads)...", "phase")

    results = []
    scanned = 0
    cache_hits = 0
    error_count = 0
    pending_feats = []
    last_emit = 0.0
    compare_t0 = time.time()

    max_in_flight = max(4, job.threads * 4)
    cand_iter = iter(candidates)

    with ThreadPoolExecutor(max_workers=job.threads) as executor:
        active_futures = set()

        def submit_next():
            while len(active_futures) < max_in_flight and not job.cancel_flag.is_set():
                try:
                    fp = next(cand_iter)
                except StopIteration:
                    break
                active_futures.add(
                    executor.submit(
                        analyze_candidate,
                        q_hashes,
                        q_hists,
                        fp,
                        job.threshold,
                        job.mode,
                        job.use_cache,
                        job.cancel_flag,
                    )
                )

        submit_next()

        while active_futures:
            if job.cancel_flag.is_set():
                executor.shutdown(wait=False, cancel_futures=True)
                cache.write_batch(pending_feats)
                elapsed = round(time.time() - t0, 2)
                with job._cond:
                    job.results = sorted(results, key=lambda r: r["score"], reverse=True)
                job.push("cancelled", {"elapsed": elapsed, "total_matched": len(results)}, "[CANCEL] Search cancelled by user.", "cancel")
                job.finish("cancelled", elapsed)
                return

            done_set, active_futures = wait(active_futures, return_when=FIRST_COMPLETED)
            for fut in done_set:
                try:
                    out = fut.result()
                except Exception as exc:
                    out = {"error": str(exc), "path": ""}

                if out.get("cancelled"):
                    continue

                scanned += 1
                if out.get("error"):
                    error_count += 1
                    if error_count <= 15:
                        job.push(
                            "warn",
                            {"path": out.get("path", ""), "error": out["error"]},
                            f"[WARN] Skipped unreadable file: {os.path.basename(out.get('path', ''))} ({out['error']})",
                            "warn",
                        )
                    continue

                if out.get("cache_hit"):
                    cache_hits += 1
                if out.get("cache_record"):
                    pending_feats.append(out["cache_record"])
                    if len(pending_feats) >= 64:
                        cache.write_batch(pending_feats)
                        pending_feats.clear()

                res = out.get("result")
                if res is not None:
                    results.append(res)
                    with job._cond:
                        job.results.append(res)
                    if len(results) <= config.MAX_RESULTS_CAP:
                        job.push("match", res, f"[MATCH] {res['score']}%  {res['path']}", "match")

            submit_next()

            with job._cond:
                job.total_scanned = scanned
                job.cache_hits = cache_hits
                job.error_count = error_count

            now = time.time()
            if now - last_emit >= 0.06 or scanned == total:
                last_emit = now
                pct = round(scanned / total * 100)
                dt = max(0.05, now - compare_t0)
                speed = round(scanned / dt, 1)
                eta = round((total - scanned) / speed) if speed > 0 else 0
                job.push(
                    "progress",
                    {
                        "scanned": scanned,
                        "total": total,
                        "matched": len(results),
                        "cache_hits": cache_hits,
                        "error_count": error_count,
                        "percent": pct,
                        "speed": speed,
                        "eta": eta,
                        "elapsed": round(now - t0, 2),
                    },
                )

    cache.write_batch(pending_feats)
    _finish_job_done(job, results, scanned, cache_hits, error_count, t0)


def _run_ai_phase(job: SearchJob, query_img: Image.Image | None, candidates: list[str], t0: float):
    is_text = job.mode == "text"
    need_perceptual = job.mode == "hybrid"
    engine = ai_mod.ai_engine

    job.push(
        "phase",
        {"phase": "ai_load"},
        f"[PHASE] Preparing AI model ({engine.model_id}) on {ai_mod.detect_compute_device()['backend']}...",
        "phase",
    )

    if is_text:
        q_emb = engine.encode_text(job.query_text)
        q_hashes, q_hists = None, None
    else:
        q_rgb = image_ops.normalize_to_rgb(query_img)
        q_emb = engine.encode_images_batch([q_rgb])[0]
        if need_perceptual:
            q_hashes, q_hists = image_ops.precompute_query(query_img, job.check_orientations)
        else:
            q_hashes, q_hists = None, None
        query_img.close()

    total = len(candidates)
    dev_label = engine.device_label()
    job.push(
        "phase",
        {"phase": "compare"},
        f"[PHASE] Running on-the-fly AI scan ({dev_label}, batch {config.AI_BATCH_SIZE})...",
        "phase",
    )

    results = []
    scanned = 0
    cache_hits = 0
    error_count = 0
    pending_feats = []
    pending_embs = []
    compare_t0 = time.time()
    last_emit = 0.0

    with ThreadPoolExecutor(max_workers=job.threads) as executor:
        for i in range(0, total, config.AI_BATCH_SIZE):
            if job.cancel_flag.is_set():
                cache.write_batch(pending_feats, pending_embs)
                elapsed = round(time.time() - t0, 2)
                with job._cond:
                    job.results = sorted(results, key=lambda r: r["score"], reverse=True)
                job.push("cancelled", {"elapsed": elapsed, "total_matched": len(results)}, "[CANCEL] Search cancelled by user.", "cancel")
                job.finish("cancelled", elapsed)
                return

            chunk = candidates[i : i + config.AI_BATCH_SIZE]
            decoded = list(
                executor.map(
                    lambda fp: _decode_for_ai(fp, engine.model_id, need_perceptual, job.use_cache, job.cancel_flag),
                    chunk,
                )
            )

            need_infer = []
            for item in decoded:
                if item.get("cancelled"):
                    continue
                scanned += 1
                if item.get("error"):
                    error_count += 1
                    if error_count <= 15:
                        job.push(
                            "warn",
                            {"path": item.get("path", ""), "error": item["error"]},
                            f"[WARN] Skipped unreadable file: {os.path.basename(item.get('path', ''))} ({item['error']})",
                            "warn",
                        )
                    continue
                if item.get("cache_hit"):
                    cache_hits += 1
                if item.get("feat_record"):
                    pending_feats.append(item["feat_record"])
                if item.get("emb") is None:
                    need_infer.append(item)

            if need_infer and not job.cancel_flag.is_set():
                batch_embs = engine.encode_images_batch([it["rgb_img"] for it in need_infer])
                for it, emb in zip(need_infer, batch_embs):
                    it["emb"] = emb
                    if job.use_cache:
                        pending_embs.append((
                            it["path"],
                            engine.model_id,
                            it["mtime_ns"],
                            it["file_size"],
                            it["width"],
                            it["height"],
                            it["fmt"],
                            emb.tobytes(),
                        ))

            for item in decoded:
                if item.get("cancelled") or item.get("error") or item.get("emb") is None:
                    continue
                raw_cos = float(np.dot(q_emb, item["emb"]))
                sem_score = image_ops.calibrate_ai_score(raw_cos, is_text)

                if need_perceptual and item.get("c_hash") is not None:
                    _, hash_score, color_score = image_ops.calibrate_perceptual_scores(
                        q_hashes, q_hists, item["c_hash"], item["c_hists"], "balanced"
                    )
                    score = round(0.45 * hash_score + 0.15 * color_score + 0.40 * sem_score, 1)
                else:
                    hash_score = None
                    color_score = None
                    score = sem_score

                if score >= job.threshold:
                    rgb_img = item.get("rgb_img")
                    if rgb_img is None:
                        try:
                            with Image.open(item["path"]) as c_img:
                                c_img = ImageOps.exif_transpose(c_img)
                                rgb_img = image_ops.normalize_to_rgb(c_img)
                        except Exception:
                            rgb_img = None
                    thumb_b64 = image_ops.make_thumbnail_b64(rgb_img) if rgb_img is not None else ""
                    res = _build_result_dict(
                        item["path"],
                        score,
                        hash_score,
                        color_score,
                        sem_score,
                        item["width"],
                        item["height"],
                        item["file_size"],
                        item["fmt"],
                        item["mtime_ns"],
                        thumb_b64,
                    )
                    results.append(res)
                    with job._cond:
                        job.results.append(res)
                    if len(results) <= config.MAX_RESULTS_CAP:
                        job.push("match", res, f"[MATCH] {res['score']}%  {res['path']}", "match")

                item["rgb_img"] = None

            if len(pending_feats) >= 64 or len(pending_embs) >= 64:
                cache.write_batch(pending_feats, pending_embs)
                pending_feats.clear()
                pending_embs.clear()

            with job._cond:
                job.total_scanned = scanned
                job.cache_hits = cache_hits
                job.error_count = error_count

            now = time.time()
            if now - last_emit >= 0.06 or scanned == total:
                last_emit = now
                pct = round(scanned / total * 100)
                dt = max(0.05, now - compare_t0)
                speed = round(scanned / dt, 1)
                eta = round((total - scanned) / speed) if speed > 0 else 0
                job.push(
                    "progress",
                    {
                        "scanned": scanned,
                        "total": total,
                        "matched": len(results),
                        "cache_hits": cache_hits,
                        "error_count": error_count,
                        "percent": pct,
                        "speed": speed,
                        "eta": eta,
                        "elapsed": round(now - t0, 2),
                    },
                )

    cache.write_batch(pending_feats, pending_embs)
    _finish_job_done(job, results, scanned, cache_hits, error_count, t0)


def run_search(job: SearchJob, query_img: Image.Image | None):
    t0 = time.time()
    try:
        label = f"text='{job.query_text}'" if job.mode == "text" else f"threshold {job.threshold}%"
        job.push(
            "start",
            {
                "search_id": job.search_id,
                "query_thumb": job.query_thumb,
                "query_meta": job.query_meta,
                "query_text": job.query_text,
                "mode": job.mode,
            },
            f"[START] Scanning {job.directory} [{job.threads} threads | {job.mode} | {label}]",
            "",
        )

        candidates = _discover_candidates(job, t0)
        if candidates is None:
            return
        if len(candidates) == 0:
            elapsed = round(time.time() - t0, 2)
            job.push(
                "done",
                {
                    "results": [],
                    "total_scanned": 0,
                    "total_matched": 0,
                    "cache_hits": 0,
                    "error_count": 0,
                    "truncated": False,
                    "elapsed": elapsed,
                },
                "[DONE] No images found in directory.",
                "done",
            )
            job.finish("done", elapsed)
            return

        if job.mode in ("semantic", "hybrid", "text"):
            _run_ai_phase(job, query_img, candidates, t0)
        else:
            _run_perceptual_phase(job, query_img, candidates, t0)

    except Exception as exc:
        traceback.print_exc()
        elapsed = round(time.time() - t0, 2)
        job.push("error", {"message": str(exc)}, f"[ERROR] {exc}", "error")
        job.finish("error", elapsed)


def refine_session_results(job: SearchJob, base_results: list[dict], q_emb: np.ndarray, is_text: bool) -> list[dict]:
    """Re-score an existing session's result set using AI embeddings."""
    engine = ai_mod.ai_engine
    pending_embs = []
    scored = []
    capped = base_results[: config.MAX_RESULTS_CAP]

    for i in range(0, len(capped), config.AI_BATCH_SIZE):
        chunk = capped[i : i + config.AI_BATCH_SIZE]
        need_infer = []
        chunk_embs = [None] * len(chunk)

        for idx_in_chunk, item in enumerate(chunk):
            p = item["path"]
            try:
                st = os.stat(p)
                cached = cache.lookup_embedding(p, engine.model_id, st.st_mtime_ns, st.st_size) if job.use_cache else None
                if cached is not None:
                    chunk_embs[idx_in_chunk] = cached[3]
                else:
                    with Image.open(p) as im:
                        im = ImageOps.exif_transpose(im)
                        rgb = image_ops.normalize_to_rgb(im)
                    need_infer.append((idx_in_chunk, item, st, rgb))
            except Exception:
                continue

        if need_infer:
            batch_vecs = engine.encode_images_batch([x[3] for x in need_infer])
            for (idx_in_chunk, item, st, _), vec in zip(need_infer, batch_vecs):
                chunk_embs[idx_in_chunk] = vec
                if job.use_cache:
                    pending_embs.append((
                        item["path"],
                        engine.model_id,
                        st.st_mtime_ns,
                        st.st_size,
                        item.get("width", 0),
                        item.get("height", 0),
                        item.get("format", "IMG"),
                        vec.tobytes(),
                    ))

        for item, emb in zip(chunk, chunk_embs):
            if emb is None:
                continue
            sem_score = image_ops.calibrate_ai_score(float(np.dot(q_emb, emb)), is_text)
            updated = dict(item)
            updated["semantic_score"] = sem_score
            updated["score"] = sem_score
            scored.append(updated)

    if pending_embs:
        cache.write_batch([], pending_embs)

    scored.sort(key=lambda r: r["score"], reverse=True)
    return scored

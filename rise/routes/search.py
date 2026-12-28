"""
Search, SSE streaming, post-session AI refinement, and scoped image serving routes.
"""

import base64
import io
import os
import re
import threading
import time
import uuid
from pathlib import Path

from flask import Blueprint, Response, jsonify, request, send_file, stream_with_context
from PIL import Image, ImageOps

from .. import ai_engine as ai_mod
from .. import config, image_ops, jobs, scanner

search_bp = Blueprint("search", __name__)


@search_bp.route("/api/search/start", methods=["POST"])
def search_start():
    image_file = request.files.get("image")
    local_query_path = image_ops.clean_dir_path(request.form.get("local_image_path", ""))
    query_text = (request.form.get("query_text", "") or "").strip()
    directory = image_ops.clean_dir_path(request.form.get("directory", ""))

    try:
        threshold = float(request.form.get("threshold", 60))
        threshold = max(0.0, min(100.0, threshold))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid confidence threshold."}), 400

    try:
        threads = int(request.form.get("threads", os.cpu_count() or 4))
        threads = max(1, min(threads, 32))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid thread count."}), 400

    mode = request.form.get("mode", "balanced").strip().lower()
    if mode not in config.ALL_MODES:
        mode = "balanced"

    check_orientations = request.form.get("check_orientations", "false").lower() == "true"
    use_cache = request.form.get("use_cache", "true").lower() != "false"

    if not directory:
        return jsonify({"error": "No search directory provided."}), 400
    if not os.path.isdir(directory):
        return jsonify({"error": f"Directory not found: {directory}"}), 400
    directory = os.path.abspath(directory)

    query_img = None
    query_thumb = ""
    query_meta = {"filename": "", "width": 0, "height": 0, "file_size": 0, "format": ""}

    if mode == "text":
        if not query_text:
            return jsonify({"error": "Please enter a text prompt for Text-to-Image search."}), 400
        query_meta = {"filename": f'Prompt: "{query_text}"', "width": 0, "height": 0, "file_size": 0, "format": "TEXT"}
    else:
        query_filename = ""
        query_size = 0
        if image_file and image_file.filename:
            query_bytes = image_file.read()
            query_filename = image_file.filename
            query_size = len(query_bytes)
        elif local_query_path and os.path.isfile(local_query_path):
            query_filename = os.path.basename(local_query_path)
            query_size = os.path.getsize(local_query_path)
            with open(local_query_path, "rb") as fh:
                query_bytes = fh.read()
        else:
            return jsonify({"error": "No query image provided."}), 400

        try:
            opened = Image.open(io.BytesIO(query_bytes))
            fmt = (opened.format or Path(query_filename).suffix.lstrip(".") or "IMG").upper()
            query_img = ImageOps.exif_transpose(opened)
            query_img.load()
            q_w, q_h = query_img.size
        except Exception as exc:
            return jsonify({"error": f"Could not read query image: {exc}"}), 400

        query_thumb = image_ops.make_thumbnail_b64(image_ops.normalize_to_rgb(query_img))
        query_meta = {
            "filename": query_filename,
            "width": q_w,
            "height": q_h,
            "file_size": query_size,
            "format": fmt,
        }

    jobs.cleanup_old_jobs()

    requested_id = request.form.get("search_id", "").strip()
    if not re.match(r"^[0-9a-f\-]{20,40}$", requested_id) or jobs.job_exists(requested_id):
        requested_id = str(uuid.uuid4())

    job = jobs.SearchJob(
        search_id=requested_id,
        directory=directory,
        threshold=threshold,
        threads=threads,
        mode=mode,
        check_orientations=check_orientations,
        use_cache=use_cache,
        query_thumb=query_thumb,
        query_meta=query_meta,
        query_text=query_text,
    )
    jobs.register_job(job)

    threading.Thread(
        target=scanner.run_search,
        args=(job, query_img),
        daemon=True,
    ).start()

    return jsonify({"search_id": requested_id})


@search_bp.route("/api/search/refine", methods=["POST"])
def search_refine():
    search_id = (request.form.get("search_id", "") or "").strip()
    refine_mode = (request.form.get("refine_mode", "text") or "text").strip().lower()
    prompt_text = (request.form.get("query_text", "") or "").strip()
    reset_original = request.form.get("reset", "false").lower() == "true"

    job = jobs.get_job(search_id)
    if not job:
        return jsonify({"error": "Search session not found or expired."}), 404
    if job.status == "running":
        return jsonify({"error": "Wait for the active search to finish before refining."}), 400

    with job._cond:
        if job.original_results is None:
            job.original_results = [dict(r) for r in job.results]
        base_results = [dict(r) for r in job.original_results]

    engine = ai_mod.ai_engine
    if reset_original:
        with job._cond:
            job.results = base_results
        return jsonify({
            "ok": True,
            "results": base_results[: config.MAX_RESULTS_CAP],
            "total": len(base_results),
            "device": engine.device_label(),
        })

    if not base_results:
        return jsonify({"ok": True, "results": [], "total": 0, "device": engine.device_label()})

    is_text = refine_mode == "text"
    if is_text:
        if not prompt_text:
            return jsonify({"error": "Enter a text prompt to refine results."}), 400
        q_emb = engine.encode_text(prompt_text)
    else:
        image_file = request.files.get("image")
        local_path = image_ops.clean_dir_path(request.form.get("local_image_path", ""))
        if image_file and image_file.filename:
            raw_bytes = image_file.read()
        elif local_path and os.path.isfile(local_path):
            with open(local_path, "rb") as fh:
                raw_bytes = fh.read()
        elif job.query_thumb:
            raw_bytes = base64.b64decode(job.query_thumb)
        else:
            return jsonify({"error": "Provide a query image or text prompt to refine."}), 400
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                rgb_q = image_ops.normalize_to_rgb(ImageOps.exif_transpose(img))
            q_emb = engine.encode_images_batch([rgb_q])[0]
        except Exception as exc:
            return jsonify({"error": f"Could not read query image: {exc}"}), 400

    t0 = time.time()
    scored = scanner.refine_session_results(job, base_results, q_emb, is_text)
    with job._cond:
        job.results = scored

    return jsonify({
        "ok": True,
        "results": scored,
        "total": len(scored),
        "elapsed": round(time.time() - t0, 2),
        "device": engine.device_label(),
    })


@search_bp.route("/api/search/stream/<search_id>", methods=["GET"])
def search_stream(search_id):
    job = jobs.get_job(search_id)
    if not job:
        def not_found():
            yield jobs.sse_event("error", {"message": "Search session not found or expired."})
        return Response(stream_with_context(not_found()), mimetype="text/event-stream")

    def generate():
        snap, idx, status = job.snapshot_and_cursor()
        yield jobs.sse_event("snapshot", snap)

        if status != "running" and idx >= len(job.live_events):
            return

        while True:
            with job._cond:
                job._cond.wait_for(
                    lambda: idx < len(job.live_events) or job.status != "running",
                    timeout=2.0,
                )
                batch = job.live_events[idx:]
                idx += len(batch)
                finished = job.status != "running"

            if batch:
                for ev in batch:
                    yield ev
            elif not finished:
                yield ": keepalive\n\n"

            if finished and idx >= len(job.live_events):
                break

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@search_bp.route("/api/search/cancel", methods=["POST"])
def search_cancel():
    search_id = (request.json or {}).get("search_id", "")
    job = jobs.get_job(search_id)
    if not job:
        return jsonify({"ok": False, "error": "Search not found."}), 404
    job.cancel_flag.set()
    return jsonify({"ok": True})


@search_bp.route("/api/search/status", methods=["GET"])
def search_status():
    search_id = request.args.get("search_id", "")
    job = jobs.get_job(search_id)
    if not job:
        return jsonify({"found": False})
    with job._cond:
        return jsonify({
            "found": True,
            "search_id": search_id,
            "status": job.status,
            "directory": job.directory,
            "total_scanned": job.total_scanned,
            "total_files": job.total_files,
            "matched": len(job.results),
            "query_meta": job.query_meta,
        })


@search_bp.route("/api/image", methods=["GET"])
def api_image():
    search_id = request.args.get("search_id", "")
    raw_path = request.args.get("path", "")
    job = jobs.get_job(search_id)
    if not job or not raw_path:
        return jsonify({"error": "Not found"}), 404

    abs_root = os.path.abspath(job.directory)
    abs_target = os.path.abspath(raw_path)
    try:
        if os.path.commonpath([abs_root, abs_target]) != abs_root:
            return jsonify({"error": "Forbidden"}), 403
    except ValueError:
        return jsonify({"error": "Forbidden"}), 403

    if Path(abs_target).suffix.lower() not in config.IMAGE_EXTENSIONS or not os.path.isfile(abs_target):
        return jsonify({"error": "File not found"}), 404

    return send_file(abs_target)

"""
System configuration, cache management, folder picker, and OS file manager endpoints.
"""

import os
import subprocess
import sys

from flask import Blueprint, jsonify, request
from PIL import Image

from .. import ai_engine as ai_mod
from .. import cache, config, image_ops

system_bp = Blueprint("system", __name__)


@system_bp.route("/api/config", methods=["GET"])
def api_config():
    cpu = os.cpu_count() or 4
    default_threads = max(2, min(16, cpu))
    return jsonify({
        "cpu_count": cpu,
        "default_threads": default_threads,
        "avif_supported": ".avif" in Image.registered_extensions(),
        "heic_supported": ".heic" in Image.registered_extensions(),
        "ai_model": config.AI_MODEL_ID,
        "compute": ai_mod.detect_compute_device(),
        "cache": cache.get_stats(),
    })


@system_bp.route("/api/cache/clear", methods=["POST"])
def api_cache_clear():
    cache.clear_cache()
    return jsonify({"ok": True, "cache": cache.get_stats()})


@system_bp.route("/api/browse_folder", methods=["POST"])
def api_browse_folder():
    initial_dir = image_ops.clean_dir_path((request.json or {}).get("initial_dir", ""))
    if initial_dir and not os.path.isdir(initial_dir):
        initial_dir = ""

    script = (
        "import sys, tkinter as tk; "
        "from tkinter import filedialog; "
        "r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True); "
        "d = filedialog.askdirectory(initialdir=sys.argv[1] if len(sys.argv)>1 and sys.argv[1] else None, "
        "title='RISE — Select Folder to Search'); "
        "r.destroy(); print(d or '')"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", script, initial_dir],
            capture_output=True,
            text=True,
            timeout=120,
        )
        chosen = proc.stdout.strip()
        if chosen:
            return jsonify({"ok": True, "path": os.path.normpath(chosen)})
        return jsonify({"ok": True, "cancelled": True})
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Folder picker unavailable: {exc}"}), 500


@system_bp.route("/api/validate_dir", methods=["POST"])
def api_validate_dir():
    raw = (request.json or {}).get("directory", "")
    directory = image_ops.clean_dir_path(raw)
    if not directory:
        return jsonify({"valid": False, "path": "", "error": "Enter a folder path."})
    if not os.path.isdir(directory):
        return jsonify({"valid": False, "path": directory, "error": "Folder does not exist."})
    return jsonify({"valid": True, "path": os.path.normpath(directory)})


@system_bp.route("/api/open_folder", methods=["POST"])
def open_folder():
    try:
        folder = image_ops.clean_dir_path((request.json or {}).get("folder", ""))
        if not os.path.isdir(folder):
            return jsonify({"ok": False, "error": "Not a valid directory"}), 400
        norm = os.path.normpath(folder)
        if sys.platform == "win32":
            os.startfile(norm)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", norm])
        else:
            subprocess.Popen(["xdg-open", norm])
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@system_bp.route("/api/open_file", methods=["POST"])
def open_file():
    try:
        path = image_ops.clean_dir_path((request.json or {}).get("path", ""))
        if not os.path.isfile(path):
            return jsonify({"ok": False, "error": "File not found"}), 400
        norm = os.path.normpath(path)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", norm])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", norm])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(norm)])
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500

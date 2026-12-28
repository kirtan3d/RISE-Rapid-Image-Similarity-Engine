"""
HTML page and favicon routes.
"""

from flask import Blueprint, Response, render_template

pages_bp = Blueprint("pages", __name__)


@pages_bp.route("/")
def index():
    return render_template("index.html")


@pages_bp.route("/favicon.ico")
def favicon():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#6c63ff"/><stop offset="100%" stop-color="#a78bfa"/>'
        "</linearGradient></defs>"
        '<rect width="64" height="64" rx="16" fill="url(#g)"/>'
        '<circle cx="28" cy="28" r="13" fill="none" stroke="#fff" stroke-width="4.5"/>'
        '<line x1="37.5" y1="37.5" x2="49" y2="49" stroke="#fff" stroke-width="5" stroke-linecap="round"/>'
        "</svg>"
    )
    return Response(svg, mimetype="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})

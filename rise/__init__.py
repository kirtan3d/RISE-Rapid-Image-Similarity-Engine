"""
RISE — Rapid Image Similarity Engine
Flask application factory.
"""

from flask import Flask
from flask_cors import CORS

from . import cache, config
from .routes import register_blueprints


def create_app() -> Flask:
    cache.init_cache_db()

    app = Flask(
        __name__,
        static_folder=str(config.STATIC_DIR),
        template_folder=str(config.TEMPLATES_DIR),
    )
    CORS(
        app,
        resources={
            r"/api/*": {
                "origins": [
                    f"http://127.0.0.1:{config.PORT}",
                    f"http://localhost:{config.PORT}",
                ]
            }
        },
    )
    register_blueprints(app)
    return app

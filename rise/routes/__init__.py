"""
Flask Blueprint registration.
"""

from flask import Flask

from .pages import pages_bp
from .search import search_bp
from .system import system_bp


def register_blueprints(app: Flask):
    app.register_blueprint(pages_bp)
    app.register_blueprint(system_bp)
    app.register_blueprint(search_bp)

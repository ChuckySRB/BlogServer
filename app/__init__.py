"""Flask application factory for the ChuckyLAB blog server."""

from __future__ import annotations

import logging

from flask import Flask
from flask_cors import CORS

from app import db
from app.config import Config


def create_app(config_object: type | None = None) -> Flask:
    logging.basicConfig(level=logging.INFO)
    app = Flask(__name__)
    app.config.from_object(config_object or Config)

    db.init_app(app)
    CORS(app, origins=app.config["ALLOWED_ORIGINS"])

    # Blueprint import is deferred so db.init_app runs first.
    from app.api import blogs_bp

    app.register_blueprint(blogs_bp, url_prefix="/api")

    with app.app_context():
        db.create_all()
        if app.config.get("SCAN_ON_STARTUP", True):
            from app.content import loader

            session = db.get_session()
            try:
                result = loader.scan(app.config["CONTENT_DIR"], session)
                app.logger.info("startup scan: %s", result.as_dict())
            except Exception:  # pragma: no cover - defensive
                app.logger.exception("startup scan failed")

    return app

import sqlite3
from pathlib import Path

from flask import Blueprint, current_app, jsonify


blueprint = Blueprint("health", __name__, url_prefix="/api")


@blueprint.get("/health")
def health():
    return jsonify(status="ok", service="certificate-backend")


@blueprint.get("/ready")
def ready():
    database_path = Path(current_app.config["DATABASE"])
    connection = None
    try:
        connection = sqlite3.connect(database_path.as_uri() + "?mode=ro", uri=True)
        connection.execute("SELECT id, username, password_hash, role, created_at FROM users LIMIT 0")
    except sqlite3.Error:
        return jsonify(status="not_ready", checks={"database": "unavailable"}), 503
    finally:
        if connection is not None:
            connection.close()
    return jsonify(status="ok", checks={"database": "ok"})

"""Single-operator login.

There is exactly one user, the person running the household's accounts. The
password is set once through /api/auth/setup, which needs the SETUP_KEY
environment variable so that a fresh install exposed to the internet can't be
claimed by whoever finds it first. The same key resets a forgotten password.
"""

import hmac
import os
import secrets
import threading
import time
from datetime import timedelta
from pathlib import Path

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from backend.db import _db_path, get_connection

auth_bp = Blueprint("auth", __name__)

MIN_PASSWORD_LENGTH = 10
MAX_FAILURES = 5
LOCKOUT_SECONDS = 300

_failures = {"count": 0, "locked_until": 0.0}
_failures_lock = threading.Lock()


def configure(app):
    app.secret_key = _secret_key()
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "1") != "0",
        SESSION_COOKIE_NAME="fa_session",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    )
    app.before_request(_require_login)
    app.register_blueprint(auth_bp)


def _secret_key():
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    # No key configured: keep a generated one beside the database so sessions
    # survive restarts and every gunicorn worker agrees on it.
    path = _db_path().parent / "secret_key"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        # Write to a temp file and rename so a second worker starting at the
        # same moment never reads a half-written key.
        tmp = path.with_name(f"secret_key.{os.getpid()}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
        try:
            os.link(tmp, path)
        except FileExistsError:
            pass
        finally:
            os.unlink(tmp)
    return Path(path).read_text().strip()


def _user_row(conn):
    return conn.execute("SELECT password_hash, session_gen FROM app_user WHERE id = 1").fetchone()


def _require_login():
    path = request.path
    if not path.startswith("/api/") or path.startswith("/api/auth/"):
        return None
    if not session.get("auth"):
        return jsonify({"error": "login required"}), 401
    conn = get_connection()
    row = _user_row(conn)
    conn.close()
    # Changing the password bumps session_gen, which signs out every other
    # browser still holding a session from before.
    if not row or session.get("gen") != row["session_gen"]:
        session.clear()
        return jsonify({"error": "login required"}), 401
    return None


def _start_session(gen):
    session.clear()
    session.permanent = True
    session["auth"] = True
    session["gen"] = gen


def _setup_key_ok(supplied):
    expected = os.environ.get("SETUP_KEY", "")
    return bool(expected) and hmac.compare_digest(str(supplied or ""), expected)


def _password_error(password):
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        return f"password must be at least {MIN_PASSWORD_LENGTH} characters"
    return None


@auth_bp.route("/api/auth/status", methods=["GET"])
def status():
    conn = get_connection()
    row = _user_row(conn)
    conn.close()
    authenticated = bool(row) and session.get("auth") and session.get("gen") == row["session_gen"]
    return jsonify({
        "setup_required": row is None,
        "setup_enabled": bool(os.environ.get("SETUP_KEY")),
        "authenticated": bool(authenticated),
    })


@auth_bp.route("/api/auth/setup", methods=["POST"])
def setup():
    """First-run password, or a reset of a forgotten one. Both need SETUP_KEY."""
    data = request.get_json(silent=True) or {}
    if not os.environ.get("SETUP_KEY"):
        return jsonify({"error": "set SETUP_KEY on the server to set or reset the password"}), 400
    if not _setup_key_ok(data.get("setup_key")):
        return jsonify({"error": "incorrect setup key"}), 403
    error = _password_error(data.get("password"))
    if error:
        return jsonify({"error": error}), 400

    conn = get_connection()
    row = _user_row(conn)
    gen = (row["session_gen"] + 1) if row else 1
    conn.execute(
        "INSERT INTO app_user (id, password_hash, session_gen) VALUES (1, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET password_hash = excluded.password_hash, session_gen = excluded.session_gen",
        (generate_password_hash(data["password"]), gen),
    )
    conn.commit()
    conn.close()
    _start_session(gen)
    return jsonify({"authenticated": True})


@auth_bp.route("/api/auth/login", methods=["POST"])
def login():
    with _failures_lock:
        if time.time() < _failures["locked_until"]:
            return jsonify({"error": "too many attempts, try again in a few minutes"}), 429

    password = (request.get_json(silent=True) or {}).get("password", "")
    conn = get_connection()
    row = _user_row(conn)
    conn.close()
    if row and isinstance(password, str) and check_password_hash(row["password_hash"], password):
        with _failures_lock:
            _failures["count"] = 0
        _start_session(row["session_gen"])
        return jsonify({"authenticated": True})

    with _failures_lock:
        _failures["count"] += 1
        if _failures["count"] >= MAX_FAILURES:
            _failures["count"] = 0
            _failures["locked_until"] = time.time() + LOCKOUT_SECONDS
    return jsonify({"error": "incorrect password"}), 401


@auth_bp.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return "", 204


@auth_bp.route("/api/auth/password", methods=["POST"])
def change_password():
    if not session.get("auth"):
        return jsonify({"error": "login required"}), 401
    data = request.get_json(silent=True) or {}
    conn = get_connection()
    row = _user_row(conn)
    if not row or session.get("gen") != row["session_gen"]:
        conn.close()
        return jsonify({"error": "login required"}), 401
    if not check_password_hash(row["password_hash"], str(data.get("current_password") or "")):
        conn.close()
        return jsonify({"error": "current password is incorrect"}), 403
    error = _password_error(data.get("new_password"))
    if error:
        conn.close()
        return jsonify({"error": error}), 400
    gen = row["session_gen"] + 1
    conn.execute(
        "UPDATE app_user SET password_hash = ?, session_gen = ? WHERE id = 1",
        (generate_password_hash(data["new_password"]), gen),
    )
    conn.commit()
    conn.close()
    _start_session(gen)
    return jsonify({"authenticated": True})

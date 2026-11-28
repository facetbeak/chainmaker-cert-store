import secrets
from functools import wraps

import bcrypt
from flask import Blueprint, g, jsonify, request, session

from .db import get_db


blueprint = Blueprint("auth", __name__, url_prefix="/api/auth")
ROLE_PERMISSIONS = {
    "query": ("certificate:query",),
    "uni": ("certificate:query", "certificate:issue"),
    "edu": ("certificate:query", "certificate:issue", "certificate:revoke", "certificate:list"),
}


def error_response(code, message):
    return jsonify(error={"code": code, "message": message}), code


def current_user():
    if "auth_user" not in g:
        user_id = session.get("user_id")
        g.auth_user = None
        if isinstance(user_id, int):
            g.auth_user = get_db().execute(
                "SELECT id, username, role FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if g.auth_user is None:
                session.clear()
    return g.auth_user


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def session_payload(user):
    identity = None
    if user is not None:
        identity = {
            "id": user["id"],
            "username": user["username"],
            "role": user["role"],
            "permissions": list(ROLE_PERMISSIONS.get(user["role"], ())),
        }
    return {"authenticated": identity is not None, "user": identity, "csrf_token": csrf_token()}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            return error_response(401, "请先登录。")
        return view(*args, **kwargs)
    return wrapped


def permission_required(permission):
    if permission not in {item for values in ROLE_PERMISSIONS.values() for item in values}:
        raise ValueError(f"未定义的权限：{permission}")

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if permission not in ROLE_PERMISSIONS.get(current_user()["role"], ()):
                return error_response(403, "当前账号无权执行此操作。")
            return view(*args, **kwargs)
        return wrapped
    return decorator


@blueprint.before_request
def protect_auth_requests():
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        expected = session.get("csrf_token")
        supplied = request.headers.get("X-CSRF-Token", "")
        if not isinstance(expected, str) or not secrets.compare_digest(
            supplied.encode("utf-8"), expected.encode("utf-8")
        ):
            return error_response(403, "请求校验失败，请刷新页面后重试。")


@blueprint.after_request
def prevent_auth_caching(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@blueprint.get("/session")
def get_session():
    return jsonify(session_payload(current_user()))


@blueprint.get("/me")
@login_required
def get_me():
    return jsonify(session_payload(current_user()))


@blueprint.post("/login")
def login():
    if not request.is_json:
        return error_response(415, "请使用 JSON 提交登录信息。")
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response(400, "登录信息格式错误。")
    username = payload.get("username")
    password = payload.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return error_response(400, "请输入用户名和密码。")
    username = username.strip()
    try:
        password_bytes = password.encode("utf-8")
    except UnicodeEncodeError:
        return error_response(400, "密码编码无效。")
    if not username or len(username) > 64 or not password_bytes or len(password_bytes) > 72:
        return error_response(400, "用户名或密码长度无效。")
    user = get_db().execute(
        "SELECT id, username, password_hash, role FROM users WHERE username = ?",
        (username,),
    ).fetchone()
    if user is None or not bcrypt.checkpw(password_bytes, user["password_hash"]):
        return error_response(401, "用户名或密码错误。")
    session.clear()
    session["user_id"] = user["id"]
    session.permanent = True
    return jsonify(session_payload(user))


@blueprint.post("/logout")
@login_required
def logout():
    session.clear()
    return jsonify(session_payload(None))

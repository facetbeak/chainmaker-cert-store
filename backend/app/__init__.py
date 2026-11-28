import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException


def create_app():
    project_dir = Path(__file__).resolve().parent.parent
    load_dotenv(project_dir / ".env")
    app = Flask(__name__, instance_path=str(project_dir / "instance"))
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        DATABASE=str(Path(os.environ.get(
            "DATABASE_PATH", str(project_dir / "instance" / "users.sqlite3")
        )).expanduser().resolve()),
        CMC_WORKDIR=os.environ.get("CMC_WORKDIR", ""),
        CMC_PATH=os.environ.get("CMC_PATH", ""),
        SDK_CONFIG_PATH=os.environ.get("SDK_CONFIG_PATH", ""),
        CHAIN_ID=os.environ.get("CHAIN_ID", "chain1"),
        CONTRACT_NAME=os.environ.get("CONTRACT_NAME", "cc71"),
        CHAIN_MODE=os.environ.get("CHAIN_MODE", "chainmaker"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        SESSION_REFRESH_EACH_REQUEST=False,
        MAX_CONTENT_LENGTH=1024 * 1024,
    )
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("请先在后端 .env 中配置随机生成的 SECRET_KEY。")

    app.json.ensure_ascii = False
    if app.config["CHAIN_MODE"] not in {"mock", "chainmaker"}:
        raise RuntimeError("CHAIN_MODE 仅支持 mock 或 chainmaker。")
    if app.config["CHAIN_MODE"] == "chainmaker" and app.config["CONTRACT_NAME"] != "cc71":
        raise RuntimeError("当前真实链业务合约须配置为 cc71。")

    from . import db
    from .health import blueprint
    from .auth import blueprint as auth_blueprint
    from .certificates import blueprint as certificate_blueprint

    db.init_app(app)
    app.register_blueprint(blueprint)
    app.register_blueprint(auth_blueprint)
    app.register_blueprint(certificate_blueprint)

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        return jsonify(error={"code": error.code, "message": error.name}), error.code

    @app.errorhandler(500)
    def handle_internal_error(error):
        return jsonify(error={"code": 500, "message": "服务器内部错误"}), 500

    return app
